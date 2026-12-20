"""Local HTTP backend for Grid Control.

Safety properties:
* binds 127.0.0.1 by default; `--host 0.0.0.0` opts into LAN access, and every
  request must carry a Host header that is either the bound address or an IP
  literal on the bound port (DNS-rebinding guard);
* POST endpoints require JSON, the X-QC-Web header and, when a browser sends
  one, a same-origin Origin header (no CORS headers are emitted);
* SDK dispatch uses an explicit operation allowlist;
* one op lock owns and serializes the single USB session;
* real-device writes create one SDK snapshot per connected session first and
  are the only thing that marks the working preset dirty;
* connect only reads the current preset, scene and setlist pointer.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import math
import mimetypes
import os
import re
import sys
import threading
import time
import traceback
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

import quadcortex
from quadcortex import DeviceCatalog

from .demo_session import DemoSession
from .normalize import (
    SCENES,
    bypass_flags,
    catalog_item_summary,
    normalize_parameters,
    normalize_position,
    normalize_preset,
)

MAX_BODY = 64 * 1024
DEFAULT_PORT = 8765
DEFAULT_DIST = Path(__file__).resolve().parent.parent / "dist"
DEFAULT_DEVICE = "Quad Cortex"


class ApiError(Exception):
    def __init__(self, status: int, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _message(error: BaseException) -> str:
    text = str(error).strip() or error.__class__.__name__
    return text[:600]


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ApiError(422, f"{name} 必须是数字")
    number = float(value)
    if not math.isfinite(number):
        raise ApiError(422, f"{name} 必须是有限数字")
    return number


def _integer(value: Any, name: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ApiError(422, f"{name} 必须是 {low}..{high} 的整数")
    return value


def _expect_keys(payload: Any, allowed: set[str], required: set[str]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    extra = sorted(set(payload) - allowed)
    if extra:
        raise ApiError(400, f"不支持的字段：{', '.join(extra)}")
    missing = sorted(required - set(payload))
    if missing:
        raise ApiError(400, f"缺少字段：{', '.join(missing)}")
    return payload


_POSITION_KEYS = ("index", "folder_key", "is_factory", "is_downloads", "is_plugin",
                  "downloads_key", "plugin_key")
_TARGET_KEYS = {"scene", "row", "column", "model_id", "preset"}
_PRESET_TARGET_KEYS = {"name", "hash", "position"}


def _optional_string(value: Any, name: str, max_length: int = 512) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > max_length:
        raise ApiError(422, f"{name} 必须是字符串或 null")
    return value


def _parse_target(raw: Any, *, require_selection: bool,
                  row: int | None = None, column: int | None = None) -> dict[str, Any]:
    """Validate the page-observed write target sent with mutating requests."""
    target = _expect_keys(raw, _TARGET_KEYS, _TARGET_KEYS)
    scene = _integer(target["scene"], "target.scene", 0, 7)
    selected_values = (target["row"], target["column"], target["model_id"])
    if all(value is None for value in selected_values):
        if require_selection:
            raise ApiError(422, "target 必须包含页面选中的模块")
        target_row = target_column = model_id = None
    elif any(value is None for value in selected_values):
        raise ApiError(422, "target.row、target.column、target.model_id 必须同时提供或同时为 null")
    else:
        target_row = _integer(target["row"], "target.row", 0, 3)
        target_column = _integer(target["column"], "target.column", 0, 7)
        model_id = _integer(target["model_id"], "target.model_id", 1, 1_000_000_000)
        if require_selection and (target_row != row or target_column != column):
            raise ApiError(422, "target 的选中位置与操作位置不一致")
    raw_preset = _expect_keys(target["preset"], _PRESET_TARGET_KEYS, _PRESET_TARGET_KEYS)
    name = raw_preset["name"]
    if not isinstance(name, str) or not name.strip() or len(name) > 256:
        raise ApiError(422, "target.preset.name 必须是非空字符串")
    preset_hash = raw_preset["hash"]
    if preset_hash is not None:
        if type(preset_hash) is not int or not 0 <= preset_hash <= 0xFFFFFFFF:
            raise ApiError(422, "target.preset.hash 必须是 32 位无符号整数或 null")
    position = raw_preset["position"]
    if position is not None:
        position = _expect_keys(position, set(_POSITION_KEYS), set(_POSITION_KEYS))
        index = position["index"]
        if index is not None:
            _integer(index, "target.preset.position.index", 0, 65535)
        _optional_string(position["folder_key"], "target.preset.position.folder_key")
        for flag in ("is_factory", "is_downloads", "is_plugin"):
            if type(position[flag]) is not bool:
                raise ApiError(422, f"target.preset.position.{flag} 必须是布尔值")
        _optional_string(position["downloads_key"], "target.preset.position.downloads_key")
        _optional_string(position["plugin_key"], "target.preset.position.plugin_key")
        position = {key: position[key] for key in _POSITION_KEYS}
    return {
        "scene": scene,
        "row": target_row,
        "column": target_column,
        "model_id": model_id,
        "preset": {"name": name, "hash": preset_hash, "position": position},
    }


def _current_preset_identity(preset: Any, position: Any) -> dict[str, Any]:
    return {
        "name": str(getattr(preset, "name", "") or "未命名预设"),
        "hash": int(getattr(preset, "hash", 0) or 0) or None,
        "position": normalize_position(position),
    }


def _assert_target(target: dict[str, Any], preset: Any, scene: int, position: Any) -> None:
    """Compare page-observed preset/scene/model with the device readback.

    A mismatch is a conflict, not a transport failure: nothing is written and
    the session stays open so the page can refresh and let the user retry.
    """
    current = _current_preset_identity(preset, position)
    wanted = target["preset"]
    if current["position"] != wanted["position"]:
        raise ApiError(409, "目标已变化：预设位置已变更，已取消操作。", "target_changed")
    if current["name"] != wanted["name"]:
        raise ApiError(409, "目标已变化：预设名称已变更，已取消操作。", "target_changed")
    if current["hash"] != wanted["hash"]:
        raise ApiError(409, "目标已变化：预设版本已变更，已取消操作。", "target_changed")
    if scene != target["scene"]:
        raise ApiError(
            409,
            f"目标已变化：当前场景为 {SCENES[scene]}，页面预期为 {SCENES[target['scene']]}，已取消操作。",
            "target_changed",
        )
    if target["model_id"] is not None:
        try:
            model = preset.chains[target["row"]].models[target["column"]]
            actual_model = int(getattr(model, "hash", 0) or 0)
        except (IndexError, AttributeError, KeyError, TypeError):
            actual_model = 0
        if actual_model != target["model_id"]:
            raise ApiError(409, "目标已变化：所选模块已更换或不存在，已取消操作。",
                           "target_changed")


class DeviceSession:
    """Owns one ``quadcortex.connect()`` context manager for its whole lifetime."""

    mode = "device"

    def __init__(self, qc: Any, context_manager: Any) -> None:
        self.qc = qc
        self._cm = context_manager
        self._closed = False

    def preset(self) -> Any:
        return self.qc.preset()

    def scene(self) -> int:
        return self.qc.scene()

    def params(self, row: int, column: int) -> dict[str, Any]:
        return self.qc.params(row, column)

    def set(self, row: int, column: int, param: Any, value: Any, scene: int | None = None) -> dict[str, Any]:
        return self.qc.set(row, column, param, value, scene=scene)

    def bypass(self, row: int, column: int, scenes: list[bool]) -> dict[str, Any]:
        return self.qc.bypass(row, column, scenes)

    def set_scene(self, scene: int) -> dict[str, Any]:
        return self.qc.set_scene(scene)

    def snapshot(self) -> dict[str, Any]:
        return self.qc.snapshot()

    def position(self) -> Any:
        return self.qc.transport.get_setlist_position()

    def device_info(self) -> dict[str, Any]:
        transport = getattr(self.qc, "transport", None)
        return {
            "device_id": getattr(transport, "device_id", None),
            "name": getattr(transport, "custom_name", None) or DEFAULT_DEVICE,
            "firmware": getattr(transport, "firmware", None),
            "protocol": getattr(transport, "protocol_version", None),
        }

    def close(self, error: BaseException | None = None) -> None:
        if self._closed:
            return
        self._closed = True
        if error is None:
            self._cm.__exit__(None, None, None)
        else:
            self._cm.__exit__(type(error), error, error.__traceback__)

    # Live IOMeter telemetry. The device only streams frames while audio moves
    # and only after an explicit CREATE subscription (see .deps/qc-mcp/docs/METERS.md).
    def subscribe_meters(self) -> bool:
        transport = getattr(self.qc, "transport", None)
        if transport is None or not hasattr(transport, "send"):
            return False
        from qc_mcp import protocol as P
        message = P.message_class("IOMeter")()
        message.action = P.ACTION["CREATE"]
        message.request_id = transport.next_request_id()
        transport.send("IOMeter", message)
        return True

    def poll_meters(self, hold_s: float = 0.07) -> dict[str, float] | None:
        transport = getattr(self.qc, "transport", None)
        if transport is None or not hasattr(transport, "latest_broadcast"):
            return None
        frames = transport.latest_broadcast("IOMeter", hold_s=hold_s, settle_s=0.02)
        if not frames:
            return None
        last = frames[-1]
        fields: dict[str, float] = {}
        for field in last.DESCRIPTOR.fields:
            if field.type != field.TYPE_FLOAT:
                continue
            value = float(getattr(last, field.name))
            if math.isfinite(value):
                fields[field.name] = round(max(0.0, min(2.0, value)), 5)
        return fields

    def __enter__(self) -> "DeviceSession":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close(exc if isinstance(exc, BaseException) else None)


class GridControlApp:
    """Thread-safe single-session application object behind the HTTP routes."""

    def __init__(self, connect_fn: Any = None, devices_fn: Any = None) -> None:
        from qc_extended import connect_extended
        self._connect_fn = connect_fn or (lambda device_id=None: connect_extended(device_id, direct=True))
        self._devices_fn = devices_fn or quadcortex.connected_devices
        self._op = threading.Lock()
        self._state_lock = threading.Lock()
        self._session: Any = None
        self._state = "disconnected"
        self._mode: str | None = None
        self._error: str | None = None
        self._device: dict[str, Any] | None = None
        self._dirty = False
        self._snapshot_path: str | None = None
        self._connected_at: str | None = None
        self._block_values: dict[tuple[int, int], bytes] = {}
        self._block_revisions: dict[tuple[int, int], int] = {}
        self._meter_fields: dict[str, float] = {}
        self._meter_peaks: dict[str, float] = {}
        self._meter_seen: float | None = None
        self._meter_subscribed = False
        self._meter_thread: threading.Thread | None = None
        self._meter_stop = threading.Event()
        self._meter_sim_start: float | None = None

    # ------------------------------------------------------------------ state
    def session_view(self) -> dict[str, Any]:
        with self._state_lock:
            return {
                "state": self._state,
                "mode": self._mode,
                "error": self._error,
                "dirty": self._dirty,
                "snapshot_path": self._snapshot_path,
                "device": dict(self._device) if self._device else None,
                "connected_at": self._connected_at,
                "demo": self._mode == "demo",
            }

    def _set_state(self, **changes: Any) -> None:
        with self._state_lock:
            for key, value in changes.items():
                setattr(self, f"_{key}", value)

    def _require_session_locked(self) -> Any:
        with self._state_lock:
            state = self._state
            session = self._session
        if session is None or state != "connected":
            raise ApiError(409, "当前未连接")
        return session

    def _mark_error(self, message: str, *, keep_snapshot: bool, keep_dirty: bool) -> None:
        self._meter_stop.set()
        with self._state_lock:
            self._session = None
            self._state = "error"
            self._mode = None
            self._error = message
            self._device = None
            self._connected_at = None
            self._meter_fields = {}
            self._meter_peaks = {}
            self._meter_seen = None
            if not keep_snapshot:
                self._snapshot_path = None
            if not keep_dirty:
                self._dirty = False

    def _fail_session_locked(self, error: BaseException, prefix: str, *, uncertain: bool) -> ApiError:
        session = self._session
        if session is not None:
            try:
                session.close(error)
            except Exception:
                pass
        message = f"{prefix}：{_message(error)}"
        self._mark_error(message, keep_snapshot=True, keep_dirty=True)
        if uncertain:
            with self._state_lock:
                if self._snapshot_path is not None:
                    self._dirty = True
        return ApiError(502, f"{message}。会话已关闭，请重新连接")

    def _ensure_snapshot_locked(self, session: Any) -> None:
        if getattr(session, "mode", None) != "device":
            return
        with self._state_lock:
            if self._snapshot_path is not None:
                return
        result = session.snapshot()
        path = result.get("path") if isinstance(result, dict) else None
        if not isinstance(path, str) or not path.strip():
            raise RuntimeError("SDK snapshot() did not return a snapshot path")
        with self._state_lock:
            self._snapshot_path = path

    # ---------------------------------------------------------------- reading
    def _device_info(self, session: Any) -> dict[str, Any]:
        if getattr(session, "mode", None) == "demo":
            return {"device_id": "demo", "name": "离线演示", "firmware": None, "protocol": None}
        return session.device_info()

    def _position(self, session: Any) -> Any:
        if getattr(session, "mode", None) == "demo":
            return session.position
        return session.position()

    def _read_checked_target_locked(self, session: Any, target: dict[str, Any]) -> tuple[Any, int]:
        """Read preset identity, scene and position, then assert the page target."""
        try:
            preset = session.preset()
            scene = session.scene()
            position = self._position(session)
        except Exception as error:
            raise self._fail_session_locked(error, "核对写入目标失败", uncertain=False) from error
        _assert_target(target, preset, scene, position)
        return preset, scene

    def _preset_view_locked(self, session: Any, preset: Any, scene: int) -> dict[str, Any]:
        position = self._position(session)
        view = normalize_preset(preset, scene=scene, position=position, mode=session.mode)
        for row, chain in enumerate(preset.chains):
            for column, model in enumerate(chain.models):
                block = view['blocks'][row][column]
                if block is None:
                    continue
                key = (row, column)
                value = model.SerializeToString() + preset.bypass[row].colBypass[column].SerializeToString()
                if self._block_values.get(key) != value:
                    self._block_values[key] = value
                    self._block_revisions[key] = self._block_revisions.get(key, 0) + 1
                block['revision'] = self._block_revisions[key]
        return view

    def _read_preset_locked(self, session: Any) -> dict[str, Any]:
        preset = session.preset()
        scene = session.scene()
        return self._preset_view_locked(session, preset, scene)

    def _block_params_locked(self, session: Any, row: int, column: int) -> tuple[dict[str, Any], int, list[dict[str, Any]]]:
        try:
            raw = session.params(row, column)
            scene = session.scene()
            parameters = normalize_parameters(raw, scene)
        except ValueError as error:
            message = _message(error)
            if "No block" in message:
                raise ApiError(404, "该位置没有模块") from error
            raise ApiError(422, message) from error
        return raw, scene, parameters

    # -------------------------------------------------------------- lifecycle
    def connect(self, payload: Any) -> dict[str, Any]:
        body = _expect_keys(payload, {"mode", "device_id"}, {"mode"})
        mode = body["mode"]
        if mode not in {"device", "demo"}:
            raise ApiError(422, "mode 必须是 device 或 demo")
        device_id = body.get("device_id")
        if device_id is not None:
            if mode == "demo":
                raise ApiError(422, "演示模式不接受 device_id")
            if not isinstance(device_id, str) or not device_id.strip() or len(device_id) > 256:
                raise ApiError(422, "device_id 必须是非空字符串")
            device_id = device_id.strip()

        with self._op:
            with self._state_lock:
                if self._session is not None or self._state in {"connecting", "connected"}:
                    raise ApiError(409, "已有活动会话，请先断开连接")
                self._state = "connecting"
                self._mode = mode
                self._error = None
                self._device = None
                self._dirty = False
                self._snapshot_path = None
                self._connected_at = None

            session: Any = None
            try:
                if mode == "demo":
                    session = DemoSession()
                else:
                    context_manager = self._connect_fn(device_id)
                    qc = context_manager.__enter__()
                    session = DeviceSession(qc, context_manager)
                with self._state_lock:
                    self._session = session
                    self._device = self._device_info(session)
                preset = self._read_preset_locked(session)
                with self._state_lock:
                    self._state = "connected"
                    self._connected_at = _now()
                self._start_meters(session)
                return {"session": self.session_view(), "preset": preset}
            except BaseException as error:
                if session is not None:
                    try:
                        session.close(error)
                    except Exception:
                        pass
                message = f"连接失败：{_message(error)}"
                self._mark_error(message, keep_snapshot=False, keep_dirty=False)
                if isinstance(error, (KeyboardInterrupt, SystemExit)):
                    raise
                if isinstance(error, ApiError):
                    raise
                raise ApiError(502, message) from error

    def disconnect(self, payload: Any) -> dict[str, Any]:
        _expect_keys(payload, set(), set())
        return self._disconnect_locked()

    def _disconnect_locked(self) -> dict[str, Any]:
        with self._op:
            self._meter_stop.set()
            with self._state_lock:
                session = self._session
            close_error: BaseException | None = None
            if session is not None:
                try:
                    session.close()
                except BaseException as error:  # release failure is reported, not hidden
                    close_error = error
            if close_error is not None:
                self._mark_error(f"断开连接时释放会话失败：{_message(close_error)}",
                                 keep_snapshot=True, keep_dirty=True)
            else:
                with self._state_lock:
                    self._session = None
                    self._state = "disconnected"
                    self._mode = None
                    self._error = None
                    self._device = None
                    self._connected_at = None
                    self._dirty = False
                    self._snapshot_path = None
                    self._meter_fields = {}
                    self._meter_peaks = {}
                    self._meter_seen = None
                    self._meter_subscribed = False
                    self._meter_sim_start = None
            view = self.session_view()
        self._stop_meters(join=True)
        return view

    def shutdown(self) -> None:
        """Release any USB context manager held by this app (server shutdown)."""
        self._meter_stop.set()
        with self._op:
            with self._state_lock:
                session = self._session
            if session is not None:
                try:
                    session.close()
                finally:
                    with self._state_lock:
                        self._session = None
                        self._state = "disconnected"
                        self._mode = None
                        self._error = None
                        self._device = None
                        self._connected_at = None
                        self._dirty = False
                        self._snapshot_path = None
                        self._meter_fields = {}
                        self._meter_peaks = {}
                        self._meter_seen = None
                        self._meter_subscribed = False
        self._stop_meters(join=True)

    # ---------------------------------------------------------------- meters
    def _start_meters(self, session: Any) -> None:
        self._stop_meters(join=False)
        with self._state_lock:
            self._meter_fields = {}
            self._meter_peaks = {}
            self._meter_seen = None
            self._meter_sim_start = time.monotonic() if getattr(session, "mode", None) == "demo" else None
        stop = threading.Event()
        self._meter_stop = stop
        if getattr(session, "mode", None) == "demo":
            self._meter_subscribed = True
            return
        try:
            self._meter_subscribed = session.subscribe_meters()
        except Exception:
            self._meter_subscribed = False

        def loop() -> None:
            while not stop.is_set():
                with self._op:
                    if stop.is_set():
                        break
                    with self._state_lock:
                        same = self._session is session and self._state == "connected"
                    if not same:
                        break
                    try:
                        fields = session.poll_meters(hold_s=0.05)
                    except Exception:
                        fields = None
                if fields:
                    now = time.monotonic()
                    with self._state_lock:
                        self._meter_fields = fields
                        self._meter_seen = now
                        peaks = self._meter_peaks
                        for name, value in fields.items():
                            if value > peaks.get(name, 0.0):
                                peaks[name] = value
                stop.wait(0.005)

        thread = threading.Thread(target=loop, name="grid-control-meters", daemon=True)
        self._meter_thread = thread
        thread.start()

    def _stop_meters(self, *, join: bool = True) -> None:
        self._meter_stop.set()
        thread = self._meter_thread
        if join and thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.5)
        if thread is not None and not thread.is_alive():
            self._meter_thread = None

    def get_meters(self) -> dict[str, Any]:
        with self._state_lock:
            state = self._state
            mode = self._mode
            fields = dict(self._meter_fields)
            peaks = dict(self._meter_peaks)
            self._meter_peaks = {}
            seen = self._meter_seen
            subscribed = self._meter_subscribed
            sim_start = self._meter_sim_start
        if state != "connected":
            return {"active": False, "simulated": False, "subscribed": False,
                    "age_ms": None, "fields": {}, "peak": {}}
        if mode == "demo":
            t = max(0.0, time.monotonic() - (sim_start or time.monotonic()))

            def wave_at(at: float, base: float, amp: float, rate: float, phase: float) -> float:
                shape = 0.55 + 0.45 * math.sin(at * rate * 0.37 + phase)
                raw = base + amp * shape * math.sin(at * rate + phase)
                # A short transient every couple of seconds so peak hold is visible.
                if 0 <= (at + phase) % 2.6 < 0.12:
                    raw += 0.28
                return round(max(0.0, min(1.1, raw)), 5)

            sampler = {
                "input_1": (0.60, 0.30, 2.3, 0.4),
                "input_2": (0.52, 0.26, 1.9, 1.7),
                "xlr_1": (0.52, 0.28, 1.7, 2.4),
                "xlr_2": (0.49, 0.28, 1.9, 3.0),
                "out_3": (0.45, 0.22, 2.1, 0.9),
                "out_4": (0.43, 0.22, 2.3, 1.2),
                "send_1": (0.40, 0.20, 2.5, 0.2),
                "send_2": (0.38, 0.20, 2.7, 0.8),
            }
            live = {name: wave_at(t, *spec) for name, spec in sampler.items()}
            recent = {name: max(wave_at(t - offset, *spec) for offset in (0.0, 0.1, 0.2))
                      for name, spec in sampler.items()}
            return {
                "active": True, "simulated": True, "subscribed": True, "age_ms": 0,
                "fields": live, "peak": recent,
            }
        age_ms = None if seen is None else int((time.monotonic() - seen) * 1000)
        if age_ms is None or age_ms > 1000:
            peaks = {}
        return {"active": True, "simulated": False, "subscribed": subscribed,
                "age_ms": age_ms, "fields": fields, "peak": peaks}

    # ---------------------------------------------------------------- presets
    def sdk(self, payload: Any) -> dict[str, Any]:
        from qc_control import ACTIONS
        from qc_web_client import decode, encode
        body = _expect_keys(payload, {"method", "args", "kwargs", "session"},
                            {"method", "args", "kwargs", "session"})
        name = body['method']
        reads = {'status', 'params', 'preset', 'scene', 'read', 'telemetry', 'presets',
                 'assets', 'list_directory', 'read_save_folder', 'io_settings', 'tempo_settings',
                 'tuner', 'snapshot', 'metadata', 'model_repo', 'transport.require_setlist_position',
                 'transport.get_setlist_position', 'transport.read_state'}
        # Device power commands stay local-only: never expose them on the
        # network-facing SDK dispatch.
        allowed = (set(ACTIONS) - {'power'}) | reads | {'restore_working',
                                             'transport.recall_verified',
                                             'transport.confirm_scene', 'transport.add_block',
                                             'transport.delete_block', 'transport.unassign_stomp'}
        if not isinstance(name, str) or name not in allowed:
            raise ApiError(422, 'Unsupported SDK operation')
        if not isinstance(body['args'], list) or not isinstance(body['kwargs'], dict):
            raise ApiError(422, 'SDK args must be an array and kwargs an object')
        with self._op:
            session = self._require_session_locked()
            if session.mode != 'device' or body['session'] != self.session_view()['connected_at']:
                raise ApiError(409, 'Device session changed. Reconnect the SDK client.')
            qc = session.qc
            if name == 'metadata':
                t = qc.transport
                return {'result': {key: getattr(t, key) for key in
                        ('firmware', 'protocol_version', 'protocol_version_verified',
                         'device_id', 'custom_name', 'shared', 'riding', 'managed_direct', 'bridge')}}
            if name == 'model_repo':
                repo = qc.transport.read_message('ModelRepo', timeout_ms=15000)
                return {'result': encode(repo.model_repo_payload)}
            args, kwargs = decode(body['args']), decode(body['kwargs'])
            target = qc.transport if name.startswith('transport.') else qc
            method = getattr(target, name.removeprefix('transport.'))
            import inspect
            try:
                inspect.signature(method).bind(*args, **kwargs)
            except TypeError as error:
                raise ApiError(422, str(error)) from error
            # Scene selection and mode inspection change the device cursor, not
            # the working preset content. Keep the dirty flag for actual preset
            # mutations so a scene browse after save does not report unsaved DSP.
            mutation = name not in reads and name not in {'set_scene',
                                                          'transport.recall_verified',
                                                          'transport.confirm_scene'}
            if name in {'mode', 'midi_settings', 'global_eq', 'tempo'} and not args and not kwargs:
                mutation = False
            if mutation:
                self._ensure_snapshot_locked(session)
                self._set_state(dirty=True)
            result = method(*args, **kwargs)
            if name == 'save':
                self._set_state(dirty=False)
            elif name == 'transport.recall_verified':
                # This helper returns the complete recalled preset and is used
                # only after the save path has verified it. The working state
                # therefore matches the saved slot at the end of the call.
                self._set_state(dirty=False)
            return {'result': encode(result)}

    def get_preset(self) -> dict[str, Any]:
        with self._op:
            session = self._require_session_locked()
            try:
                return {"preset": self._read_preset_locked(session)}
            except ApiError:
                raise
            except Exception as error:
                raise self._fail_session_locked(error, "读取当前预设失败", uncertain=False) from error

    def get_params(self, row: int, column: int) -> dict[str, Any]:
        if type(row) is not int or not 0 <= row < 4 or type(column) is not int or not 0 <= column < 8:
            raise ApiError(422, "row 必须为 0..3，column 必须为 0..7")
        with self._op:
            session = self._require_session_locked()
            try:
                raw, scene, parameters = self._block_params_locked(session, row, column)
            except ApiError:
                raise
            except Exception as error:
                raise self._fail_session_locked(error, "读取模块参数失败", uncertain=False) from error
            return {
                "row": row,
                "column": column,
                "scene": scene,
                "model_id": raw.get("model_id"),
                "model": raw.get("name"),
                "parameters": parameters,
            }

    # ----------------------------------------------------------------- writes
    def set_scene(self, payload: Any) -> dict[str, Any]:
        body = _expect_keys(payload, {"scene", "target"}, {"scene", "target"})
        scene = _integer(body["scene"], "scene", 0, 7)
        target = _parse_target(body["target"], require_selection=False)
        with self._op:
            session = self._require_session_locked()
            # The page sends the preset and scene it was showing before the switch.
            self._read_checked_target_locked(session, target)
            try:
                self._ensure_snapshot_locked(session)
            except Exception as error:
                raise self._fail_session_locked(error, "创建快照失败，已取消切换场景", uncertain=False) from error
            try:
                # Re-check after a possible first-write snapshot so an external
                # scene/preset change during it cancels the write.
                self._read_checked_target_locked(session, target)
                session.set_scene(scene)
                preset = self._read_preset_locked(session)
                if preset["scene"] != scene:
                    raise RuntimeError("设备返回的场景与请求不一致")
            except ApiError:
                raise
            except Exception as error:
                raise self._fail_session_locked(error, "切换场景失败", uncertain=True) from error
            return {"preset": preset, "session": self.session_view()}

    def set_parameter(self, payload: Any) -> dict[str, Any]:
        body = _expect_keys(payload, {"row", "column", "param", "value", "target"},
                            {"row", "column", "param", "value", "target"})
        row = _integer(body["row"], "row", 0, 3)
        column = _integer(body["column"], "column", 0, 7)
        param = _integer(body["param"], "param", 0, 10000)
        target = _parse_target(body["target"], require_selection=True, row=row, column=column)
        raw_value = _expect_keys(body["value"], {"kind", "value"}, {"kind", "value"})
        kind = raw_value["kind"]
        amount = raw_value["value"]
        if kind not in {"display", "raw", "int", "option", "text_option"}:
            raise ApiError(422, "value.kind 必须是 display、raw、int、option 或 text_option")
        if kind in {"display", "raw"}:
            amount = _finite_number(amount, "value.value")
        elif kind in {"int", "option"}:
            if type(amount) is not int:
                raise ApiError(422, "value.value 必须是整数")
        else:
            if type(amount) is not int:
                raise ApiError(422, "value.value 必须是选项序号")

        with self._op:
            session = self._require_session_locked()
            # Verify preset/scene/model identity before reading parameters, so a
            # stale module target returns 409 even when the replacement model's
            # parameter type/count would fail validation with 422.
            self._read_checked_target_locked(session, target)
            try:
                raw, _scene, parameters = self._block_params_locked(session, row, column)
            except ApiError:
                raise
            except Exception as error:
                raise self._fail_session_locked(error, "读取模块参数失败", uncertain=False) from error
            view = next((item for item in parameters if item["id"] == param), None)
            if view is None:
                raise ApiError(422, f"模块 ({row}, {column}) 没有索引为 {param} 的参数")
            if not view["editable"]:
                raise ApiError(422, view.get("readonly_reason") or "该参数为只读参数")
            expected_kind = view["value_kind"]
            if kind != expected_kind:
                raise ApiError(422, f"参数 {view['name']} 需要 {expected_kind} 类型的值，而不是 {kind}")

            no_op = False
            if kind == "display":
                sdk_value: Any = float(amount)
                if not float(view["min"]) - 1e-9 <= sdk_value <= float(view["max"]) + 1e-9:
                    raise ApiError(422, f"{view['name']} 超出范围 {view['min']}..{view['max']}")
                no_op = view["current"] is not None and abs(float(amount) - float(view["current"])) <= 1e-9
            elif kind == "raw":
                sdk_value = {"raw": float(amount)}
                if not 0.0 <= float(amount) <= 1.0:
                    raise ApiError(422, "raw 值必须在 0..1 之间")
                no_op = view["current"] is not None and abs(float(amount) - float(view["current"])) <= 1e-9
            elif kind == "int":
                sdk_value = {"int": int(amount)}
                if not float(view["min"]) <= float(amount) <= float(view["max"]):
                    raise ApiError(422, f"{view['name']} 超出范围 {int(view['min'])}..{int(view['max'])}")
                no_op = view["current"] is not None and int(amount) == int(view["current"])
            else:
                options = view.get("options") or []
                if not 0 <= int(amount) < len(options):
                    raise ApiError(422, f"选项序号必须在 0..{len(options) - 1} 之间")
                if kind == "option":
                    sdk_value = {"int": int(amount)}
                else:
                    sdk_value = {"text": str(options[int(amount)]["label"])}
                no_op = view["current"] is not None and int(amount) == int(view["current"])

            if no_op:
                return {"parameters": parameters, "parameter": view, "session": self.session_view()}

            try:
                self._ensure_snapshot_locked(session)
            except Exception as error:
                raise self._fail_session_locked(error, "创建快照失败，已取消写入", uncertain=False) from error
            try:
                # Re-check after the snapshot (which may be the first write's
                # slow step) and use the freshly read scene for the SDK call.
                _preset_checked, checked_scene = self._read_checked_target_locked(session, target)
                session.set(row, column, param, sdk_value, scene=checked_scene)
                raw_after = session.params(row, column)
                scene_after = session.scene()
                parameters_after = normalize_parameters(raw_after, scene_after)
            except ApiError:
                raise
            except Exception as error:
                raise self._fail_session_locked(error, "写入参数失败", uncertain=True) from error
            with self._state_lock:
                self._dirty = True
            updated = next((item for item in parameters_after if item["id"] == param), None)
            return {"parameters": parameters_after, "parameter": updated, "session": self.session_view()}

    def set_bypass(self, payload: Any) -> dict[str, Any]:
        body = _expect_keys(payload, {"row", "column", "bypassed", "target"},
                            {"row", "column", "bypassed", "target"})
        row = _integer(body["row"], "row", 0, 3)
        column = _integer(body["column"], "column", 0, 7)
        bypassed = body["bypassed"]
        if type(bypassed) is not bool:
            raise ApiError(422, "bypassed 必须是布尔值")
        target = _parse_target(body["target"], require_selection=True, row=row, column=column)
        with self._op:
            session = self._require_session_locked()
            preset, scene = self._read_checked_target_locked(session, target)
            flags, _scene_mode = bypass_flags(preset, row, column)
            if flags[scene] == bypassed:
                try:
                    return {"preset": self._preset_view_locked(session, preset, scene),
                            "session": self.session_view()}
                except Exception as error:
                    raise self._fail_session_locked(error, "读取当前预设失败", uncertain=False) from error
            new_flags = list(flags)
            new_flags[scene] = bypassed
            try:
                self._ensure_snapshot_locked(session)
            except Exception as error:
                raise self._fail_session_locked(error, "创建快照失败，已取消写入", uncertain=False) from error
            try:
                _preset_checked, checked_scene = self._read_checked_target_locked(session, target)
                if checked_scene != scene:
                    raise RuntimeError("设备场景在核对后发生变化")
                session.bypass(row, column, new_flags)
                preset_after = self._read_preset_locked(session)
            except ApiError:
                raise
            except Exception as error:
                raise self._fail_session_locked(error, "写入旁路状态失败", uncertain=True) from error
            with self._state_lock:
                self._dirty = True
            return {"preset": preset_after, "session": self.session_view()}

    # ---------------------------------------------------------------- devices
    def list_devices(self) -> dict[str, Any]:
        try:
            devices = self._devices_fn() or []
            cleaned = [{
                "device_id": str(item.get("device_id") or ""),
                "model": str(item.get("model") or DEFAULT_DEVICE),
                "serial": item.get("serial"),
            } for item in devices if isinstance(item, dict)]
            return {"devices": cleaned, "error": None}
        except Exception as error:
            return {"devices": [], "error": _message(error)}

    # ---------------------------------------------------------------- catalog
    def get_catalog(self, query: str, category: str, limit: int) -> dict[str, Any]:
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ApiError(422, "limit 必须是 1..100 的整数")
        if len(query) > 80 or len(category) > 80:
            raise ApiError(422, "查询文本过长")
        with self._op:
            try:
                matches = DeviceCatalog.search(query=query.strip() or None,
                                               category=category.strip() or None)
                categories = DeviceCatalog.categories()
            except Exception as error:
                raise ApiError(500, f"读取模型目录失败：{_message(error)}") from error
        return {
            "items": [catalog_item_summary(item) for item in matches[:limit]],
            "total": len(matches),
            "limit": limit,
            "categories": [
                {"id": item[0], "name": item[1], "count": item[2]}
                for item in categories if isinstance(item, (list, tuple)) and len(item) >= 3
            ],
        }


# ---------------------------------------------------------------------- HTTP
class GridControlServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], handler: Any, app: GridControlApp,
                 dist: Path = DEFAULT_DIST, quiet: bool = False) -> None:
        super().__init__(address, handler)
        self.app = app
        self.dist = dist.resolve()
        self.quiet = quiet
        self.bind_host = address[0]


_PARAMS_ROUTE = re.compile(r"^/api/preset/blocks/(\d+)/(\d+)/params$")


class GridControlHandler(BaseHTTPRequestHandler):
    server_version = "GridControl/0.1"
    sys_version = ""

    @property
    def app(self) -> GridControlApp:
        return self.server.app  # type: ignore[attr-defined]

    def log_message(self, fmt: str, *args: Any) -> None:
        # Access logs are opt-in so the launcher console stays readable; real
        # server errors still print tracebacks from the request handlers.
        if getattr(self.server, "quiet", False) or os.environ.get("QC_WEB_LOG") != "1":
            return
        sys.stderr.write(f"[grid-control] {self.address_string()} {fmt % args}\n")

    # ------------------------------------------------------------- utilities
    def _allowed_hosts(self) -> set[str]:
        port = self.server.server_address[1]  # type: ignore[attr-defined]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        bind_host = getattr(self.server, "bind_host", "127.0.0.1")  # type: ignore[attr-defined]
        if bind_host not in {"127.0.0.1", "localhost"}:
            hosts.add(f"{bind_host}:{port}")
        return hosts

    def _host_allowed(self, host: str) -> bool:
        host = (host or "").strip().lower()
        if not host:
            return False
        if host in self._allowed_hosts():
            return True
        # LAN mode: accept any IP literal on the bound port. A DNS name is
        # rejected so a rebinding domain cannot reach the device API.
        bind_host = getattr(self.server, "bind_host", "127.0.0.1")  # type: ignore[attr-defined]
        if bind_host in {"127.0.0.1", "localhost"}:
            return False
        parsed = urlsplit(f"//{host}")
        try:
            port = parsed.port
        except ValueError:
            return False
        if port != self.server.server_address[1]:  # type: ignore[attr-defined]
            return False
        name = parsed.hostname or ""
        try:
            ipaddress.ip_address(name)
        except ValueError:
            return False
        return True

    def _check_host(self) -> bool:
        if self._host_allowed(self.headers.get("Host") or ""):
            return True
        self._send_json(403, {"error": "只接受本机地址访问"})
        return False

    def _send_bytes(self, status: int, body: bytes, content_type: str,
                    cache_control: str = "no-store", extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache_control)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8", "no-store", {
            "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
        })

    def _read_json_body(self) -> dict[str, Any]:
        # CSRF guards for every state-changing request. A cross-origin page
        # cannot attach X-QC-Web without a CORS preflight, which this server
        # never grants; Origin and Sec-Fetch-Site checks add browser-side proof.
        if (self.headers.get("X-QC-Web") or "") != "1":
            raise ApiError(403, "写入请求缺少 X-QC-Web 请求头")
        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise ApiError(415, "写入请求必须使用 application/json")
        origin = self.headers.get("Origin")
        if origin is not None:
            value = origin.strip().lower()
            if not value.startswith("http://") or not self._host_allowed(value[7:]):
                raise ApiError(403, "拒绝跨站写入请求")
        fetch_site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if fetch_site and fetch_site not in {"same-origin", "none"}:
            raise ApiError(403, "拒绝跨站写入请求")
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            raise ApiError(411, "缺少 Content-Length")
        try:
            length = int(raw_length)
        except ValueError as error:
            raise ApiError(400, "Content-Length 无效") from error
        if length < 0 or length > MAX_BODY:
            raise ApiError(413, "请求体过大")
        raw = self.rfile.read(length) if length else b""
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ApiError(400, "请求体不是有效的 JSON") from error
        if not isinstance(payload, dict):
            raise ApiError(400, "请求体必须是 JSON 对象")
        return payload

    # -------------------------------------------------------------- methods
    def do_GET(self) -> None:  # noqa: N802
        if not self._check_host():
            return
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            self._handle_api_get(path)
        else:
            self._serve_static(path)

    def do_HEAD(self) -> None:  # noqa: N802
        if not self._check_host():
            return
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            self._send_json(405, {"error": "该接口不支持 HEAD"})
        else:
            self._serve_static(path)

    def do_POST(self) -> None:  # noqa: N802
        if not self._check_host():
            return
        path = urlsplit(self.path).path
        if not path.startswith("/api/"):
            self._send_json(404, {"error": "未找到该接口"})
            return
        try:
            payload = self._read_json_body()
            if path == "/api/connect":
                result = self.app.connect(payload)
            elif path == "/api/disconnect":
                result = self.app.disconnect(payload)
            elif path == "/api/scene":
                result = self.app.set_scene(payload)
            elif path == "/api/param":
                result = self.app.set_parameter(payload)
            elif path == "/api/bypass":
                result = self.app.set_bypass(payload)
            elif path == "/api/sdk":
                result = self.app.sdk(payload)
            else:
                raise ApiError(404, "未找到该接口")
            self._send_json(200, result)
        except ApiError as error:
            payload: dict[str, Any] = {"error": error.message}
            if error.code:
                payload["code"] = error.code
            self._send_json(error.status, payload)
        except Exception as error:
            traceback.print_exc()
            self._send_json(500, {"error": f"服务器内部错误：{_message(error)}"})

    def _handle_api_get(self, path: str) -> None:
        try:
            if path == "/api/session":
                self._send_json(200, self.app.session_view())
            elif path == "/api/meters":
                self._send_json(200, self.app.get_meters())
            elif path == "/api/devices":
                self._send_json(200, self.app.list_devices())
            elif path == "/api/preset":
                self._send_json(200, self.app.get_preset())
            elif path == "/api/catalog":
                query = urlsplit(self.path).query
                from urllib.parse import parse_qs
                values = parse_qs(query, keep_blank_values=True)
                q = (values.get("q") or [""])[0]
                category = (values.get("category") or [""])[0]
                raw_limit = (values.get("limit") or ["60"])[0]
                try:
                    limit = int(raw_limit)
                except ValueError as error:
                    raise ApiError(422, "limit 必须是整数") from error
                self._send_json(200, self.app.get_catalog(q, category, limit))
            else:
                match = _PARAMS_ROUTE.fullmatch(path)
                if match:
                    self._send_json(200, self.app.get_params(int(match.group(1)), int(match.group(2))))
                else:
                    raise ApiError(404, "未找到该接口")
        except ApiError as error:
            payload: dict[str, Any] = {"error": error.message}
            if error.code:
                payload["code"] = error.code
            self._send_json(error.status, payload)
        except Exception as error:
            traceback.print_exc()
            self._send_json(500, {"error": f"服务器内部错误：{_message(error)}"})

    def _unsupported(self) -> None:
        if not self._check_host():
            return
        self._send_json(405, {"error": "不支持的请求方法"})

    do_PUT = _unsupported
    do_DELETE = _unsupported
    do_PATCH = _unsupported
    do_OPTIONS = _unsupported

    # --------------------------------------------------------------- static
    def _serve_static(self, raw_path: str) -> None:
        dist: Path = self.server.dist  # type: ignore[attr-defined]
        if not (dist / "index.html").is_file():
            self._send_bytes(503, "前端尚未构建。请先运行 web 构建（见 README）。".encode("utf-8"),
                             "text/plain; charset=utf-8")
            return
        path = unquote(raw_path)
        if "\x00" in path:
            self._send_bytes(400, b"Bad request", "text/plain; charset=utf-8")
            return
        relative = path.lstrip("/")
        candidate = (dist / relative).resolve() if relative else (dist / "index.html").resolve()
        try:
            candidate.relative_to(dist)
        except ValueError:
            self._send_bytes(404, b"Not found", "text/plain; charset=utf-8")
            return
        is_asset = False
        if not candidate.is_file():
            # SPA fallback for extension-less routes; missing files stay 404.
            if Path(relative).suffix:
                self._send_bytes(404, b"Not found", "text/plain; charset=utf-8")
                return
            candidate = (dist / "index.html").resolve()
        else:
            is_asset = relative.startswith("assets/")
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {"application/javascript", "application/json", "image/svg+xml"}:
            content_type += "; charset=utf-8"
        try:
            body = candidate.read_bytes()
        except OSError:
            self._send_bytes(404, b"Not found", "text/plain; charset=utf-8")
            return
        csp = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
               "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
               "object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self._send_bytes(
            200, body, content_type,
            "public, max-age=31536000, immutable" if is_asset else "no-cache",
            {"Content-Security-Policy": csp},
        )


def _lan_addresses() -> list[str]:
    """Best-effort list of this machine's non-loopback IPv4 addresses."""
    found: list[str] = []
    try:
        import socket

        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))  # no packet is sent for UDP connect
            found.append(probe.getsockname()[0])
    except OSError:
        pass
    try:
        import socket

        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(info[4][0])
    except OSError:
        pass
    return [ip for ip in dict.fromkeys(found) if not ip.startswith("127.")]


def create_server(port: int = DEFAULT_PORT, *, host: str = "127.0.0.1",
                  app: GridControlApp | None = None,
                  dist: Path = DEFAULT_DIST, quiet: bool = False) -> GridControlServer:
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("port must be 0..65535")
    if host not in {"127.0.0.1", "localhost", "0.0.0.0"}:
        try:
            ipaddress.ip_address(host)
        except ValueError as error:
            raise ValueError("host must be 127.0.0.1, 0.0.0.0 or an IP address") from error
    return GridControlServer((host, port), GridControlHandler, app or GridControlApp(),
                             dist=dist, quiet=quiet)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Grid Control web backend (127.0.0.1 by default, --host 0.0.0.0 for LAN)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("QC_WEB_PORT", DEFAULT_PORT)))
    parser.add_argument("--host", default=os.environ.get("QC_WEB_HOST", "127.0.0.1"),
                        help="bind address; 0.0.0.0 exposes the page to the LAN")
    parser.add_argument("--dist", type=Path, default=DEFAULT_DIST)
    parser.add_argument("--open", action="store_true", help="open the local URL in the default browser")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("--port must be 0..65535")
    app = GridControlApp()
    try:
        server = create_server(args.port, host=args.host, app=app, dist=args.dist, quiet=args.quiet)
    except OSError as error:
        print(f"无法监听 {args.host}:{args.port}：{error}", file=sys.stderr)
        return 1
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}/"
    print(f"Grid Control 已启动：{url}", flush=True)
    if args.host in {"127.0.0.1", "localhost"}:
        print("仅监听本机回环地址；按 Ctrl+C 退出并释放 USB 会话。", flush=True)
    else:
        for address in _lan_addresses():
            print(f"局域网访问：http://{address}:{port}/", flush=True)
        print("局域网内任何设备都能读写当前预设，按 Ctrl+C 退出并释放 USB 会话。", flush=True)
    if args.open:
        threading.Timer(0.45, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\n正在退出…", flush=True)
    finally:
        try:
            server.server_close()
        finally:
            app.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
