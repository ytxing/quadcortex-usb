"""Offline tests for the local Grid Control web backend and its safety boundaries.

These tests never open USB. Fake sessions reuse the demo protobuf grid to check
snapshot-before-write, connection lifecycle and HTTP/CSRF rules; hardware
behaviour still has to be verified separately.
"""

from __future__ import annotations

import http.client
import json
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from qc_extended import catalog
from qc_mcp import protocol as P

from web.backend.demo_session import DemoSession, make_demo_preset
from web.backend.normalize import (
    normalize_parameter,
    normalize_parameters,
    normalize_preset,
)
from web.backend.server import ApiError, GridControlApp, create_server


class FakeConnect:
    def __init__(self, qc):
        self.qc = qc
        self.entered = False
        self.exited = False
        self.exit_exception = None

    def __enter__(self):
        self.entered = True
        return self.qc

    def __exit__(self, exc_type, exc, tb):
        self.exited = True
        self.exit_exception = exc
        return False


class FakeDeviceQC:
    """A device-shaped QC that records every call but never touches USB."""

    def __init__(self, *, snapshot_error=None, delay=0.0, on_snapshot=None):
        self.demo = DemoSession()
        self.snapshot_error = snapshot_error
        self.delay = delay
        self.on_snapshot = on_snapshot
        self.events = []
        self.snapshot_calls = 0
        self.set_calls = []
        self.bypass_calls = []
        self.scene_calls = []
        self._activity_lock = threading.Lock()
        self._active = 0
        self.max_concurrent_writes = 0
        self.transport = SimpleNamespace(
            device_id="fake-qc-1",
            custom_name="Fake QC",
            firmware="4.2.0",
            protocol_version="test",
            get_setlist_position=self._position,
        )

    def _position(self):
        return dict(self.demo.position)

    def preset(self):
        return self.demo.preset()

    def scene(self):
        return self.demo.scene()

    def params(self, row, column):
        return self.demo.params(row, column)

    def set_scene(self, scene):
        self.events.append("set_scene")
        self.scene_calls.append(scene)
        return self.demo.set_scene(scene)

    def set(self, row, column, param, value, scene=None):
        with self._activity_lock:
            self._active += 1
            self.max_concurrent_writes = max(self.max_concurrent_writes, self._active)
        try:
            if self.delay:
                time.sleep(self.delay)
            self.events.append("set")
            self.set_calls.append((row, column, param, value, scene))
            return self.demo.set(row, column, param, value, scene=scene)
        finally:
            with self._activity_lock:
                self._active -= 1

    def bypass(self, row, column, scenes):
        self.events.append("bypass")
        self.bypass_calls.append((row, column, list(scenes)))
        return self.demo.bypass(row, column, scenes)

    def snapshot(self):
        self.events.append("snapshot")
        self.snapshot_calls += 1
        if self.snapshot_error is not None:
            raise self.snapshot_error
        if self.on_snapshot is not None:
            self.on_snapshot(self)
        return {"path": f"/tmp/fake-snapshot-{self.snapshot_calls}.json",
                "scope": "working preset, not a whole-device backup"}


def make_target(preset, row=None, column=None, scene=None, model_id=None):
    """Build the page-observed write target from a normalized PresetView."""
    if row is not None and column is not None and model_id is None:
        block = preset["blocks"][row][column]
        model_id = block["model_id"] if block else None
    return {
        "scene": preset["scene"] if scene is None else scene,
        "row": row,
        "column": column,
        "model_id": model_id,
        "preset": {
            "name": preset["name"],
            "hash": preset["hash"],
            "position": preset["position"],
        },
    }


class DeviceFlowTests(unittest.TestCase):
    def test_sdk_shares_device_and_rejects_private_methods_and_stale_sessions(self):
        from qc_web_client import decode
        qc = FakeDeviceQC()
        app, contexts = self.make_app(qc)
        connected = self.connect_device(app)
        payload = {'method': 'preset', 'args': [], 'kwargs': {},
                   'session': connected['session']['connected_at']}
        result = decode(app.sdk(payload)['result'])
        self.assertEqual(result, qc.preset())
        self.assertEqual(len(contexts), 1)
        with self.assertRaises(ApiError):
            app.sdk(payload | {'method': '__getattribute__'})
        with self.assertRaises(ApiError):
            app.sdk(payload | {'session': 'previous-session'})
        app.sdk(payload | {'method': 'set', 'args': [0, 1, 0, 4.2]})
        self.assertEqual(qc.snapshot_calls, 1)
        self.assertTrue(app.session_view()['dirty'])
        self.assertAlmostEqual(app.get_params(0, 1)['parameters'][0]['current'], 4.2)
        app.disconnect({})

    def test_sdk_exposes_read_save_folder_as_a_read(self):
        from qc_web_client import decode
        qc = FakeDeviceQC()
        records = [{"index": i, "name": "", "key": "", "is_readonly": False} for i in range(256)]
        qc.read_save_folder = Mock(return_value=records)
        app, _ = self.make_app(qc)
        connected = self.connect_device(app)
        payload = {'method': 'read_save_folder', 'args': ['/media/p4/Presets/My Presets'],
                   'kwargs': {}, 'session': connected['session']['connected_at']}
        result = decode(app.sdk(payload)['result'])
        self.assertEqual(result, records)
        qc.read_save_folder.assert_called_once_with('/media/p4/Presets/My Presets')
        self.assertEqual(qc.snapshot_calls, 0)
        self.assertFalse(app.session_view()['dirty'])
        with self.assertRaises(ApiError):
            app.sdk(payload | {'method': 'transport._read_save_folder'})
        app.disconnect({})

    def test_sdk_rejects_device_power_command(self):
        qc = FakeDeviceQC()
        app, _ = self.make_app(qc)
        connected = self.connect_device(app)
        payload = {'method': 'power', 'args': ['shutdown'], 'kwargs': {},
                   'session': connected['session']['connected_at']}
        with self.assertRaises(ApiError) as caught:
            app.sdk(payload)
        self.assertIn('Unsupported SDK operation', caught.exception.message)
        app.disconnect({})

    def test_sdk_exposes_set_lane_volume_scenes_as_mutation(self):
        from qc_web_client import decode
        qc = FakeDeviceQC()
        values = [0.557308, 0.468846, 0.595962, 0.4725, 0.543269, 0.493077, 0.541923, 0.580769]
        qc.set_lane_volume_scenes = Mock(side_effect=lambda **kwargs: qc.events.append('lane') or values)
        app, _ = self.make_app(qc)
        connected = self.connect_device(app)
        pointer = dict(qc.demo.position)
        payload = {'method': 'set_lane_volume_scenes', 'args': [], 'kwargs': {
            'row': 2, 'changes': {'0': 0.557308, '1': 0.468846}, 'expected': pointer},
            'session': connected['session']['connected_at']}
        result = decode(app.sdk(payload)['result'])
        self.assertEqual(result, values)
        qc.set_lane_volume_scenes.assert_called_once_with(
            row=2, changes={'0': 0.557308, '1': 0.468846}, expected=pointer)
        self.assertEqual(qc.snapshot_calls, 1)
        self.assertEqual(qc.events, ['snapshot', 'lane'])
        self.assertTrue(app.session_view()['dirty'])
        with self.assertRaises(ApiError) as caught:
            app.sdk(payload | {'session': 'previous-session'})
        self.assertEqual(caught.exception.status, 409)
        with self.assertRaises(ApiError):
            app.sdk(payload | {'method': 'transport.set_lane_volume_scenes'})
        qc.set_lane_volume_scenes.assert_called_once()
        app.disconnect({})

    def test_remote_transport_reports_unexposed_methods(self):
        from qc_web_client import RemoteTransport
        client = SimpleNamespace(metadata={'firmware': '4.2.0', 'device_id': 'dev'})
        transport = RemoteTransport(client)
        self.assertEqual(transport.firmware, '4.2.0')
        with self.assertRaisesRegex(AttributeError, 'not exposed'):
            transport._read_save_folder
        with self.assertRaisesRegex(AttributeError, 'not exposed'):
            transport.set_lane_volume_scenes

    def test_module_revision_tracks_parameter_changes_only(self):
        qc = FakeDeviceQC()
        app, _ = self.make_app(qc)
        before = self.connect_device(app)['preset']
        same = app.get_preset()['preset']
        self.assertEqual(before['blocks'][0][1]['revision'], same['blocks'][0][1]['revision'])
        qc.set(0, 1, 0, 4.2)
        after = app.get_preset()['preset']
        self.assertGreater(after['blocks'][0][1]['revision'], before['blocks'][0][1]['revision'])
        self.assertEqual(after['blocks'][0][2]['revision'], before['blocks'][0][2]['revision'])
        app.disconnect({})

    def make_app(self, qc):
        contexts = []

        def factory(device_id):
            context = FakeConnect(qc)
            contexts.append((device_id, context))
            return context

        return GridControlApp(connect_fn=factory), contexts

    def connect_device(self, app):
        return app.connect({"mode": "device", "device_id": "fake-qc-1"})

    def test_connect_is_read_only_and_snapshot_runs_once_before_first_write(self):
        qc = FakeDeviceQC()
        app, contexts = self.make_app(qc)
        result = self.connect_device(app)

        self.assertEqual(result["session"]["state"], "connected")
        self.assertEqual(result["session"]["mode"], "device")
        self.assertFalse(result["session"]["demo"])
        self.assertFalse(result["session"]["dirty"])
        self.assertEqual(qc.snapshot_calls, 0)
        self.assertEqual(qc.set_calls, [])
        self.assertEqual(qc.bypass_calls, [])
        self.assertEqual(qc.scene_calls, [])
        self.assertEqual(qc.demo.scene(), 0)
        self.assertEqual(len(contexts), 1)
        self.assertTrue(contexts[0][1].entered)
        self.assertFalse(contexts[0][1].exited)
        self.assertEqual(contexts[0][0], "fake-qc-1")

        preset = result["preset"]
        self.assertEqual(preset["mode"], "device")
        self.assertEqual(len(preset["blocks"]), 4)
        self.assertTrue(all(len(row) == 8 for row in preset["blocks"]))
        self.assertEqual(preset["block_count"], 8)
        self.assertEqual(preset["routing"][0]["input_id"], 1)
        self.assertEqual(preset["routing"][0]["output_id"], 19)
        self.assertIsNone(preset["hash"])
        target_drive = make_target(preset, 0, 1)
        target_amp = make_target(preset, 0, 2)

        qc.events.clear()
        edited = app.set_parameter({
            "row": 0, "column": 1, "param": 0,
            "value": {"kind": "display", "value": 7.25},
            "target": target_drive,
        })
        self.assertEqual(qc.events, ["snapshot", "set"])
        self.assertEqual(qc.snapshot_calls, 1)
        self.assertEqual(qc.set_calls[0], (0, 1, 0, 7.25, 0))
        self.assertTrue(edited["session"]["dirty"])
        self.assertEqual(edited["session"]["snapshot_path"], "/tmp/fake-snapshot-1.json")

        # A second edit in the same connection must not snapshot again.
        app.set_parameter({"row": 0, "column": 1, "param": 1,
                           "value": {"kind": "display", "value": 6.0},
                           "target": target_drive})
        self.assertEqual(qc.snapshot_calls, 1)
        app.set_bypass({"row": 0, "column": 2, "bypassed": True, "target": target_amp})
        self.assertEqual(qc.snapshot_calls, 1)
        self.assertEqual(qc.bypass_calls[-1], (0, 2, [True, False, False, False, False, False, False, False]))

        session = app.disconnect({})
        self.assertEqual(session["state"], "disconnected")
        self.assertTrue(contexts[0][1].exited)
        self.assertIsNone(contexts[0][1].exit_exception)
        self.assertGreater(app.get_catalog("", "", 1)["total"], 100)

    def test_scene_switch_snapshots_but_does_not_mark_preset_dirty(self):
        qc = FakeDeviceQC()
        app, contexts = self.make_app(qc)
        initial = self.connect_device(app)
        target = make_target(initial["preset"], 0, 1)
        result = app.set_scene({"scene": 2, "target": target})
        self.assertEqual(result["preset"]["scene"], 2)
        self.assertEqual(qc.events.count("snapshot"), 1)
        self.assertEqual(qc.scene_calls, [2])
        self.assertFalse(result["session"]["dirty"])
        self.assertEqual(result["session"]["snapshot_path"], "/tmp/fake-snapshot-1.json")
        params = app.get_params(0, 1)
        self.assertEqual(params["scene"], 2)
        self.assertEqual(params["parameters"][0]["current"], 6.4)
        app.disconnect({})
        self.assertTrue(contexts[0][1].exited)

    def test_snapshot_failure_aborts_write_and_closes_context(self):
        qc = FakeDeviceQC(snapshot_error=RuntimeError("disk full"))
        app, contexts = self.make_app(qc)
        initial = self.connect_device(app)
        target = make_target(initial["preset"], 0, 1)

        with self.assertRaises(ApiError) as caught:
            app.set_parameter({"row": 0, "column": 1, "param": 0,
                               "value": {"kind": "display", "value": 7.0},
                               "target": target})
        self.assertEqual(caught.exception.status, 502)
        self.assertIn("已取消写入", caught.exception.message)
        self.assertEqual(qc.set_calls, [])
        self.assertTrue(contexts[0][1].exited)
        session = app.session_view()
        self.assertEqual(session["state"], "error")
        self.assertFalse(session["dirty"])
        self.assertIsNone(session["snapshot_path"])
        self.assertIn("disk full", session["error"])
        with self.assertRaises(ApiError) as blocked:
            app.get_preset()
        self.assertEqual(blocked.exception.status, 409)

    def test_failed_write_after_snapshot_marks_session_error_and_keeps_snapshot(self):
        qc = FakeDeviceQC()
        app, contexts = self.make_app(qc)
        initial = self.connect_device(app)
        target = make_target(initial["preset"], 0, 1)
        original_set = qc.set

        def failing_set(*args, **kwargs):
            raise RuntimeError("readback timed out")

        qc.set = failing_set
        try:
            with self.assertRaises(ApiError) as caught:
                app.set_parameter({"row": 0, "column": 1, "param": 0,
                                   "value": {"kind": "display", "value": 7.0},
                                   "target": target})
        finally:
            qc.set = original_set
        self.assertEqual(caught.exception.status, 502)
        self.assertTrue(contexts[0][1].exited)
        self.assertIs(contexts[0][1].exit_exception, caught.exception.__cause__)
        session = app.session_view()
        self.assertEqual(session["state"], "error")
        self.assertTrue(session["dirty"])
        self.assertEqual(session["snapshot_path"], "/tmp/fake-snapshot-1.json")

    def test_shutdown_releases_connect_context(self):
        qc = FakeDeviceQC()
        app, contexts = self.make_app(qc)
        self.connect_device(app)
        app.shutdown()
        self.assertTrue(contexts[0][1].exited)
        self.assertEqual(app.session_view()["state"], "disconnected")

    def test_concurrent_writes_are_serialized_and_share_one_snapshot(self):
        qc = FakeDeviceQC(delay=0.03)
        app, _contexts = self.make_app(qc)
        initial = self.connect_device(app)
        target = make_target(initial["preset"], 0, 1)

        def write(value):
            return app.set_parameter({"row": 0, "column": 1, "param": 0,
                                      "value": {"kind": "display", "value": value},
                                      "target": target})

        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(write, [5.0, 5.2, 5.4, 5.6, 5.8]))
        self.assertTrue(all(result["parameter"]["current"] is not None for result in results))
        self.assertEqual(qc.snapshot_calls, 1)
        self.assertEqual(qc.max_concurrent_writes, 1)
        self.assertEqual(len(qc.set_calls), 5)
        app.disconnect({})

    def assert_target_conflict(self, app, qc, call, *, snapshot_calls=0):
        with self.assertRaises(ApiError) as caught:
            call()
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(caught.exception.code, "target_changed")
        self.assertIn("目标已变化", caught.exception.message)
        self.assertEqual(app.session_view()["state"], "connected")
        self.assertFalse(app.session_view()["dirty"])
        self.assertEqual(qc.set_calls, [])
        self.assertEqual(qc.bypass_calls, [])
        self.assertEqual(qc.scene_calls, [])
        self.assertEqual(qc.snapshot_calls, snapshot_calls)
        return caught.exception

    def test_stale_scene_target_blocks_param_and_bypass_without_write(self):
        qc = FakeDeviceQC()
        app, _contexts = self.make_app(qc)
        initial = self.connect_device(app)
        base = initial["preset"]
        param_target = make_target(base, 0, 1)   # Myth Drive GAIN, scene A
        bypass_target = make_target(base, 0, 4)  # Tape Delay, scene A

        # Simulate an external footswitch while the page still shows scene A.
        qc.demo._scene = 1
        error = self.assert_target_conflict(app, qc, lambda: app.set_parameter({
            "row": 0, "column": 1, "param": 0,
            "value": {"kind": "display", "value": 7.0},
            "target": param_target,
        }))
        self.assertIn("当前场景为 B", error.message)
        self.assertIn("页面预期为 A", error.message)

        error = self.assert_target_conflict(app, qc, lambda: app.set_bypass({
            "row": 0, "column": 4, "bypassed": False, "target": bypass_target,
        }))
        self.assertIn("当前场景为 B", error.message)
        self.assertEqual(qc.demo.scene(), 1)
        self.assertAlmostEqual(qc.demo.params(0, 1)["parameters"][0]["stored"][0], 0.28, places=5)
        self.assertEqual(qc.demo.preset().bypass[0].colBypass[4].sceneBypass[0].bypass, True)

    def test_stale_preset_target_blocks_param_bypass_and_scene_switch(self):
        qc = FakeDeviceQC()
        app, _contexts = self.make_app(qc)
        initial = self.connect_device(app)
        base = initial["preset"]
        param_target = make_target(base, 0, 1)
        bypass_target = make_target(base, 0, 4)
        scene_target = make_target(base, 0, 1)

        # External recall of another preset (different slot/name/hash).
        qc.demo.preset().name = "Recalled Preset"
        qc.demo.preset().hash = 12345
        qc.demo.position["position"] = 99

        for call in (
            lambda: app.set_parameter({"row": 0, "column": 1, "param": 0,
                                       "value": {"kind": "display", "value": 7.0},
                                       "target": param_target}),
            lambda: app.set_bypass({"row": 0, "column": 4, "bypassed": False,
                                    "target": bypass_target}),
            lambda: app.set_scene({"scene": 2, "target": scene_target}),
        ):
            error = self.assert_target_conflict(app, qc, call)
            self.assertTrue("位置" in error.message or "名称" in error.message, error.message)
        self.assertEqual(qc.demo.scene(), 0)

    def test_same_slot_model_change_blocks_param_bypass_and_scene_switch(self):
        qc = FakeDeviceQC()
        app, _contexts = self.make_app(qc)
        initial = self.connect_device(app)
        base = initial["preset"]
        param_target = make_target(base, 0, 1)   # expected Myth Drive (id 1)
        bypass_target = make_target(base, 0, 1)
        scene_target = make_target(base, 0, 1)
        self.assertEqual(param_target["model_id"], 1)

        # Same slot, same name/hash/position, but the selected block was replaced.
        qc.demo.preset().chains[0].models[1].hash = 1093

        for call in (
            lambda: app.set_parameter({"row": 0, "column": 1, "param": 0,
                                       "value": {"kind": "display", "value": 7.0},
                                       "target": param_target}),
            lambda: app.set_bypass({"row": 0, "column": 1, "bypassed": False,
                                    "target": bypass_target}),
            lambda: app.set_scene({"scene": 2, "target": scene_target}),
        ):
            error = self.assert_target_conflict(app, qc, call)
            self.assertIn("模块", error.message)
        self.assertEqual(qc.demo.scene(), 0)

    def test_stale_drive_replaced_by_cab_returns_409_before_param_validation(self):
        qc = FakeDeviceQC()
        app, _contexts = self.make_app(qc)
        initial = self.connect_device(app)
        base = initial["preset"]
        # Page saw Myth Drive (id 1, param 0 = float GAIN). The same slot is
        # replaced externally by a cab model (id 12006) whose param 0 is a
        # switch option and which has a different parameter count. Reading
        # params before checking the target would raise 422 kind mismatch.
        target = make_target(base, 0, 1)
        self.assertEqual(target["model_id"], 1)
        cab_model = DemoSession().preset().chains[0].models[3]  # 412 Brit 60B GB 71 (M), 21 params
        self.assertEqual(int(cab_model.hash), 12006)
        self.assertEqual(len(cab_model.params), 21)
        qc.demo.preset().chains[0].models[1].CopyFrom(cab_model)
        self.assertEqual(qc.demo.preset().chains[0].models[1].hash, 12006)
        self.assertEqual(len(qc.demo.preset().chains[0].models[1].params), 21)

        # Use the old Drive's display-kind GAIN value; this must be rejected
        # as stale target (409) before any parameter validation or write.
        error = self.assert_target_conflict(app, qc, lambda: app.set_parameter({
            "row": 0, "column": 1, "param": 0,
            "value": {"kind": "display", "value": 7.0},
            "target": target,
        }))
        self.assertIn("模块", error.message)
        self.assertEqual(qc.demo.preset().chains[0].models[1].hash, 12006)
        self.assertEqual(len(qc.demo.preset().chains[0].models[1].params), 21)
        self.assertEqual(qc.demo.scene(), 0)
        self.assertIsNone(app.session_view()["snapshot_path"])

    def test_external_change_during_snapshot_cancels_write_after_recheck(self):
        def external_scene_change(qc):
            qc.demo._scene = 1

        qc = FakeDeviceQC(on_snapshot=external_scene_change)
        app, _contexts = self.make_app(qc)
        initial = self.connect_device(app)
        target = make_target(initial["preset"], 0, 1)
        with self.assertRaises(ApiError) as caught:
            app.set_parameter({"row": 0, "column": 1, "param": 0,
                               "value": {"kind": "display", "value": 7.0},
                               "target": target})
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(caught.exception.code, "target_changed")
        self.assertEqual(qc.snapshot_calls, 1)
        self.assertEqual(qc.set_calls, [])
        self.assertEqual(app.session_view()["state"], "connected")
        self.assertFalse(app.session_view()["dirty"])
        self.assertEqual(app.session_view()["snapshot_path"], "/tmp/fake-snapshot-1.json")
        self.assertAlmostEqual(qc.demo.params(0, 1)["parameters"][0]["stored"][0], 0.28, places=5)

    def test_missing_or_mismatched_target_is_rejected_before_write(self):
        qc = FakeDeviceQC()
        app, _contexts = self.make_app(qc)
        initial = self.connect_device(app)
        base = initial["preset"]
        good = make_target(base, 0, 1)
        for target in (
            None,
            {**good, "row": 0, "column": 2},
            {**good, "scene": 9},
            {**good, "preset": {**good["preset"], "name": ""}},
        ):
            payload = {"row": 0, "column": 1, "param": 0, "value": {"kind": "display", "value": 7.0}}
            if target is not None:
                payload["target"] = target
            with self.assertRaises(ApiError) as caught:
                app.set_parameter(payload)
            self.assertIn(caught.exception.status, {400, 422})
        for payload in (
            {"scene": 1},
            {"row": 0, "column": 1, "bypassed": True},
        ):
            method = app.set_scene if "scene" in payload else app.set_bypass
            with self.assertRaises(ApiError) as caught:
                method(payload)
            self.assertEqual(caught.exception.status, 400)
        self.assertEqual(qc.snapshot_calls, 0)
        self.assertEqual(qc.set_calls, [])
        self.assertEqual(qc.bypass_calls, [])
        self.assertEqual(qc.scene_calls, [])
        self.assertEqual(app.session_view()["state"], "connected")

    def test_device_errors_on_read_close_session(self):
        qc = FakeDeviceQC()
        app, contexts = self.make_app(qc)
        self.connect_device(app)
        original = qc.preset

        def broken():
            raise RuntimeError("USB read failed")

        qc.preset = broken
        try:
            with self.assertRaises(ApiError) as caught:
                app.get_preset()
        finally:
            qc.preset = original
        self.assertEqual(caught.exception.status, 502)
        self.assertTrue(contexts[0][1].exited)
        self.assertEqual(app.session_view()["state"], "error")


class DemoFlowTests(unittest.TestCase):
    def test_demo_preset_shape_and_scene_semantics(self):
        app = GridControlApp()
        result = app.connect({"mode": "demo"})
        session = result["session"]
        preset = result["preset"]
        self.assertTrue(session["demo"])
        self.assertEqual(session["mode"], "demo")
        self.assertEqual(session["state"], "connected")
        self.assertEqual(preset["name"], "DEMO · BlackCat Studio")
        self.assertEqual(preset["scene"], 0)
        self.assertEqual(preset["tempo"], 120.0)
        self.assertEqual(preset["block_count"], 8)
        self.assertEqual(len(preset["blocks"]), 4)
        self.assertTrue(all(len(row) == 8 for row in preset["blocks"]))
        self.assertEqual(len(preset["scene_labels"]), 8)
        self.assertEqual(len(preset["routing"]), 4)
        self.assertTrue(preset["routing"][0]["active"])
        self.assertEqual((preset["routing"][0]["input"], preset["routing"][0]["output"]),
                         ("Input 1", "Multi Out"))
        self.assertTrue(all(not row["active"] for row in preset["routing"][1:]))
        self.assertEqual(preset["blocks"][0][1]["bypass"], True)
        self.assertEqual(preset["blocks"][0][4]["bypass"], True)
        self.assertEqual(preset["blocks"][0][2]["bypass"], False)
        self.assertIsNone(preset["hash"])

        # Scene C: overdrive enabled, gain 6.4; display comes from stored[2].
        app.set_scene({"scene": 2, "target": make_target(preset, 0, 1)})
        params = app.get_params(0, 1)
        gain = params["parameters"][0]
        self.assertEqual(params["scene"], 2)
        self.assertEqual(gain["current"], 6.4)
        self.assertEqual(gain["scene_values"], [2.8, 5.6, 6.4, 4.8, 3.6, 6.8, 3.2, 5.2])
        target_c = make_target(preset, 0, 1, scene=2)

        updated = app.set_parameter({"row": 0, "column": 1, "param": 0,
                                     "value": {"kind": "display", "value": 7.25},
                                     "target": target_c})
        self.assertEqual(updated["parameter"]["current"], 7.25)
        self.assertTrue(updated["parameter"]["scene_mode"])
        self.assertEqual(updated["parameter"]["scene_values"][2], 7.25)
        self.assertEqual(updated["parameter"]["scene_values"][0], 2.8)
        self.assertTrue(updated["session"]["dirty"])
        self.assertIsNone(updated["session"]["snapshot_path"])

        # Bypass changes only scene C for Tape Delay (active in C before edit).
        before = app.get_preset()["preset"]["blocks"][0][4]
        self.assertFalse(before["bypass"])
        after = app.set_bypass({"row": 0, "column": 4, "bypassed": True,
                                "target": make_target(preset, 0, 4, scene=2)})
        delay = after["preset"]["blocks"][0][4]
        self.assertTrue(delay["bypass"])
        self.assertEqual(delay["bypass_scenes"], [True, False, True, False, True, False, True, False])
        app.set_scene({"scene": 1, "target": make_target(preset, 0, 4, scene=2)})
        self.assertEqual(app.get_params(0, 4)["parameters"][5]["current"], 1)
        self.assertFalse(app.get_preset()["preset"]["blocks"][0][4]["bypass"])

        # Wrong value kind is rejected without closing the session.
        with self.assertRaises(ApiError) as caught:
            app.set_parameter({"row": 0, "column": 1, "param": 0,
                               "value": {"kind": "raw", "value": 0.5},
                               "target": make_target(preset, 0, 1, scene=1)})
        self.assertEqual(caught.exception.status, 422)
        self.assertEqual(app.session_view()["state"], "connected")

        # Text options are only editable when the device supplies runtime options.
        raw = app.get_params(0, 4)
        ping_pong = next(p for p in raw["parameters"] if p["name"] == "PING PONG")
        self.assertEqual(ping_pong["type"], "options")
        self.assertEqual([o["label"] for o in ping_pong["options"]], ["Off", "On"])

        app.disconnect({})
        fresh = app.connect({"mode": "demo"})
        self.assertFalse(fresh["session"]["dirty"])
        fresh_delay = fresh["preset"]["blocks"][0][4]
        self.assertEqual(fresh_delay["bypass_scenes"], [True, False, False, False, True, False, True, False])
        app.disconnect({})

    def test_demo_enum_raw_and_readonly_controls(self):
        app = GridControlApp()
        initial = app.connect({"mode": "demo"})
        preset = initial["preset"]
        # Enum edit: PING PONG On (1) -> Off (0) at scene A.
        before = app.get_params(0, 4)["parameters"][5]
        self.assertEqual(before["current"], 1)
        result = app.set_parameter({"row": 0, "column": 4, "param": 5,
                                    "value": {"kind": "option", "value": 0},
                                    "target": make_target(preset, 0, 4)})
        self.assertEqual(result["parameter"]["current"], 0)
        # Raw edit: cab LEVEL has no display range, so it is exposed as raw 0..1.
        cab = app.get_params(0, 3)["parameters"]
        raw_param = next(p for p in cab if p["value_kind"] == "raw")
        self.assertIsNotNone(raw_param["min"])
        self.assertEqual((raw_param["min"], raw_param["max"]), (0.0, 1.0))
        changed = app.set_parameter({"row": 0, "column": 3, "param": raw_param["id"],
                                     "value": {"kind": "raw", "value": 0.25},
                                     "target": make_target(preset, 0, 3)})
        updated = next(p for p in changed["parameters"] if p["id"] == raw_param["id"])
        self.assertEqual(updated["current"], 0.25)
        # Read-only GR meter is shown but cannot be edited.
        comp = app.get_params(0, 0)["parameters"]
        meter = next(p for p in comp if p["type"] == "readonly")
        self.assertFalse(meter["editable"])
        with self.assertRaises(ApiError) as caught:
            app.set_parameter({"row": 0, "column": 0, "param": meter["id"],
                               "value": {"kind": "display", "value": 0.1},
                               "target": make_target(preset, 0, 0)})
        self.assertEqual(caught.exception.status, 422)
        self.assertIn("只读", caught.exception.message)
        app.disconnect({})


class NormalizationTests(unittest.TestCase):
    def raw_params(self, scene_mode=True, stored0=2.8, stored_other=6.4):
        base = {"type": "float", "min": "0", "max": "10", "units": "", "skew": None,
                "step_names": None, "hidden": False}
        # GAIN's display range is 0..10, so protobuf stored values are normalized.
        norm0, norm_other = stored0 / 10.0, stored_other / 10.0
        stored = [norm0] + [norm_other] * 7
        return {"model_id": 1, "name": "Myth Drive", "bypass_param_index": 3, "parameters": [{
            "index": 0, **base, "name": "GAIN", "scene_mode": scene_mode,
            "stored": stored, "runtime_options": [],
            # Deliberately wrong for scene B-H: this is what qc.params() computes
            # from stored[0]. The normalizer must ignore it.
            "display": catalog.to_display(1, 0, norm0),
        }]}

    def test_parameter_display_uses_requested_scene_not_sdk_display(self):
        payload = self.raw_params()
        scene_a = normalize_parameters(payload, 0)[0]
        scene_c = normalize_parameters(payload, 2)[0]
        self.assertEqual(scene_a["current"], 2.8)
        self.assertEqual(scene_c["current"], 6.4)
        self.assertNotEqual(scene_c["current"], payload["parameters"][0]["display"])
        self.assertEqual(scene_c["scene_values"], [2.8, 6.4, 6.4, 6.4, 6.4, 6.4, 6.4, 6.4])
        self.assertEqual(scene_c["value_kind"], "display")
        self.assertEqual(scene_c["min"], 0.0)
        self.assertEqual(scene_c["max"], 10.0)

    def test_real_catalog_mixed_case_types_are_normalized_after_lowercasing(self):
        cases = [
            # model_id, index, expected kind, expected option count (None = continuous)
            (50, 2, "options", 6),       # rotarySwitch ATTACK
            (1166, 1, "options", 3),     # comboBox MODE
            (8036, 5, "options", 2),     # toggleButton FREEZE
            (30002, 25, "options", 2),   # horizSwitch SUB (no step names -> Off/On)
            (30002, 0, "continuous", None),  # verticalSlider 8vb
            (6013, 9, "continuous", None),   # floatWithLed TRIG THRESHOLD
        ]
        for model_id, index, expected_kind, option_count in cases:
            model = catalog.lookup(model_id)
            spec = model["params"][index]
            raw = {
                "index": index, **spec, "scene_mode": False,
                "stored": [0.5] * 8, "runtime_options": [],
            }
            view = normalize_parameter(model_id, raw, 0)
            label = f"{model_id}:{index} ({spec['type']})"
            self.assertEqual(view["type"], expected_kind, label)
            self.assertTrue(view["editable"], label)
            if option_count is not None:
                self.assertEqual(view["value_kind"], "option", label)
                self.assertEqual(len(view["options"]), option_count, label)
                self.assertEqual(view["current"], round(0.5 * (option_count - 1)), label)
                self.assertEqual(view["options"][0]["value"], 0, label)
            else:
                self.assertEqual(view["value_kind"], "display", label)
                self.assertIsNotNone(view["current"], label)
        # Explicit numeric values for the two continuous mixed-case types.
        organ = normalize_parameter(30002, {
            "index": 0, **catalog.lookup(30002)["params"][0], "scene_mode": False,
            "stored": [0.5] * 8, "runtime_options": [],
        }, 0)
        self.assertEqual(organ["current"], 50.0)
        delay = normalize_parameter(6013, {
            "index": 9, **catalog.lookup(6013)["params"][9], "scene_mode": False,
            "stored": [0.5] * 8, "runtime_options": [],
        }, 0)
        self.assertEqual(delay["current"], -20.0)

    def test_non_scene_parameter_reads_stored_zero_for_every_scene(self):
        payload = self.raw_params(scene_mode=False, stored0=2.8, stored_other=9.0)
        scene_c = normalize_parameters(payload, 2)[0]
        self.assertEqual(scene_c["current"], 2.8)
        self.assertEqual(scene_c["scene_values"], [2.8] * 8)

    def test_skewed_display_conversion_uses_current_scene_raw(self):
        session = DemoSession()
        drive_raw = session.params(0, 1)
        scene_b = normalize_parameters(drive_raw, 1)[0]  # Myth Drive GAIN is scene-mode
        self.assertEqual(scene_b["current"], 5.6)
        output_raw = next(p for p in session.params(0, 2)["parameters"] if p["name"] == "OUTPUT")
        stored = output_raw["stored"]
        expected_b = catalog.to_display(1093, output_raw["index"], stored[1])
        output_b = normalize_parameter(1093, output_raw, 1)
        self.assertAlmostEqual(output_b["current"], round(expected_b, 6), places=6)
        self.assertEqual(output_b["unit"], "dB")
        self.assertAlmostEqual(output_b["current"], -1.5, places=3)

    def test_parameters_without_display_range_fall_back_to_raw(self):
        session = DemoSession()
        raw = next(p for p in session.params(0, 3)["parameters"] if p["name"] == "LEVEL")
        view = normalize_parameter(12006, raw, 0)
        self.assertEqual(view["value_kind"], "raw")
        self.assertEqual((view["min"], view["max"], view["unit"]), (0.0, 1.0, ""))
        self.assertEqual(view["current"], 0.5)

    def test_enum_int_readonly_and_text_option_shapes(self):
        enum_raw = {
            "index": 5, "name": "PING PONG", "type": "switch", "min": "0", "max": "1",
            "units": "", "skew": None, "step_names": "Off,On", "hidden": None,
            "scene_mode": True, "stored": [0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0],
            "runtime_options": [],
        }
        enum = normalize_parameter(6004, enum_raw, 1)
        self.assertEqual(enum["type"], "options")
        self.assertEqual(enum["value_kind"], "option")
        self.assertEqual(enum["current"], 1)
        self.assertEqual(enum["options"], [{"label": "Off", "value": 0}, {"label": "On", "value": 1}])
        self.assertEqual(enum["scene_values"], [0, 1, 0, 1, 0, 1, 0, 1])

        int_spec = catalog.lookup(1165)["params"][11]
        self.assertEqual(int_spec["type"], "int")
        int_raw = {"index": 11, "name": "DELAY", "type": "int", "min": int_spec["min"],
                   "max": int_spec["max"], "units": int_spec.get("units"), "skew": None,
                   "step_names": None, "hidden": None, "scene_mode": False,
                   "stored": [12] * 8, "runtime_options": []}
        integer = normalize_parameter(1165, int_raw, 3)
        self.assertEqual(integer["type"], "continuous")
        self.assertEqual(integer["value_kind"], "int")
        self.assertEqual(integer["current"], 12)
        self.assertEqual((integer["min"], integer["max"]), (0.0, 64.0))
        self.assertEqual(integer["scene_values"], [12] * 8)

        meter_raw = {"index": 6, "name": "GAIN REDUCTION", "type": "grMeter",
                     "min": "-50", "max": "0", "units": "dB", "scene_mode": False,
                     "stored": [0.25] * 8, "runtime_options": []}
        meter = normalize_parameter(5005, meter_raw, 0)
        self.assertEqual(meter["type"], "readonly")
        self.assertFalse(meter["editable"])
        self.assertEqual(meter["current"], 0.25)

        text_raw = {"index": 1, "name": "ir selector", "type": "string", "min": "0", "max": "999",
                    "units": "", "scene_mode": True, "stored": ["A", "B", "A", "B", "A", "B", "A", "B"],
                    "runtime_options": ["A", "B"]}
        text_options = normalize_parameter(12006, text_raw, 1)
        self.assertEqual(text_options["type"], "options")
        self.assertEqual(text_options["value_kind"], "text_option")
        self.assertEqual(text_options["current"], 1)
        no_options = normalize_parameter(12006, {**text_raw, "runtime_options": [], "stored": ["A"] * 8}, 0)
        self.assertEqual(no_options["type"], "readonly")
        self.assertEqual(no_options["current"], "A")

        # Live presets can expose runtime parameters without a catalog definition.
        missing = normalize_parameter(5005, {
            "index": 7, "stored": [0.0] * 8, "scene_mode": False, "runtime_options": [],
        }, 0)
        self.assertEqual(missing["type"], "readonly")
        self.assertTrue(missing["hidden"])
        self.assertEqual(missing["name"], "运行时参数 7")
        self.assertIn("运行时参数", missing["readonly_reason"])
        self.assertFalse(missing["editable"])

    def test_preset_normalizes_4x8_blocks_routing_bypass_and_split(self):
        p = P.message_class("Grid")().preset
        p.name = "Shape Test"
        p.default_scene = 3
        p.scene_labels.extend(["Intro", "Verse", "", "", "", "", "", ""])
        for row in range(4):
            chain = p.chains.add(row=row, in_portid=1 if row == 0 else (7 if row == 2 else 0),
                                 out_portid=19 if row in (0, 2) else 0)
            bypass_row = p.bypass.add(row=row)
            for column in range(8):
                model = chain.models.add(column=column)
                cell_bypass = bypass_row.colBypass.add(column=column)
                if row == 0 and column == 0:
                    model.hash = 1
                    cell_bypass.sceneMode = True
                    for flag in [False, True, False, False, True, False, True, False]:
                        cell_bypass.sceneBypass.add(bypass=flag)
                elif row == 0 and column == 1:
                    model.hash = 999999  # unknown to the bundled catalog
                    cell_bypass.sceneBypass.add()
                else:
                    cell_bypass.sceneBypass.add()
            if row == 2:
                chain.split_control_points.add(split=2, mix=5)
        p.tempoProgramData.add().hash = 25000
        p.tempoProgramData[0].params.add(index=0).param_values.add().float_value = 0.35

        view = normalize_preset(p, scene=4, position={"folder_key": "factory", "position": 38,
                                                       "is_factory": True}, mode="device")
        self.assertEqual(view["name"], "Shape Test")
        self.assertEqual(view["scene"], 4)
        self.assertEqual(view["default_scene"], 3)
        self.assertEqual(view["scene_labels"][0:3], ["Intro", "Verse", ""])
        self.assertEqual(len(view["blocks"]), 4)
        self.assertTrue(all(len(row) == 8 for row in view["blocks"]))
        self.assertEqual(view["block_count"], 2)
        first = view["blocks"][0][0]
        self.assertEqual(first["model"], "Myth Drive")
        self.assertEqual(first["category"], "Guitar Overdrive")
        self.assertTrue(first["scene_mode"])
        self.assertTrue(first["bypass"])
        self.assertEqual(first["bypass_scenes"], [False, True, False, False, True, False, True, False])
        unknown = view["blocks"][0][1]
        self.assertEqual(unknown["model"], "Unknown Model #999999")
        self.assertEqual(unknown["category"], "未知类别")
        self.assertIsNone(view["blocks"][1][0])
        self.assertEqual(view["tempo"], 110.0)
        self.assertEqual(view["position"]["index"], 38)
        self.assertTrue(view["position"]["is_factory"])
        self.assertEqual(view["routing"][0]["input"], "Input 1")
        self.assertEqual(view["routing"][0]["output"], "Multi Out")
        self.assertEqual(view["routing"][2]["input"], "Prev Row")
        self.assertTrue(view["routing"][2]["active"])
        self.assertEqual(view["routing"][2]["incoming_from"], [])
        self.assertEqual((view["routing"][2]["split_start"], view["routing"][2]["split_end"]), (2, 5))
        self.assertFalse(view["routing"][2]["split_branch"])
        self.assertFalse(view["routing"][1]["active"])
        self.assertEqual(view["routing"][1]["input"], "未指定")
        self.assertFalse(view["routing"][1]["has_blocks"])

    def test_next_row_feed_and_split_branch_follow_sdk_routing_fields(self):
        # Mirrors the real "Swiss Knife" shape: row 1 outputs Next Row 3 (16)
        # and has split/mix points; row 3 has in_portid=0 yet outputs Multi Out
        # and carries blocks; row 2 is the split branch controlled by row 1.
        p = P.message_class("Grid")().preset
        p.name = "Routing Shape"
        for index, (in_port, out_port) in enumerate([(1, 16), (0, 0), (0, 19), (0, 0)]):
            chain = p.chains.add(row=index, in_portid=in_port, out_portid=out_port)
            bypass_row = p.bypass.add(row=index)
            for column in range(8):
                model = chain.models.add(column=column)
                bypass_row.colBypass.add(column=column).sceneBypass.add()
                if (index, column) in {(0, 0), (0, 1), (1, 7), (2, 0), (2, 3)}:
                    model.hash = 1
        p.chains[0].split_control_points.add(split=7, mix=7)
        view = normalize_preset(p, scene=0, position=None, mode="device")
        first, branch, fed, last = view["routing"]
        self.assertTrue(first["active"])
        self.assertEqual(first["output_id"], 16)
        self.assertEqual(first["output"], "Next Row 3")
        self.assertEqual((first["split_start"], first["split_end"]), (7, 7))
        self.assertEqual(first["incoming_from"], [])

        self.assertFalse(branch["active"])
        self.assertTrue(branch["has_blocks"])
        self.assertTrue(branch["split_branch"])
        self.assertEqual(branch["input_id"], 0)
        self.assertEqual(branch["incoming_from"], [])

        self.assertTrue(fed["active"])
        self.assertEqual(fed["input_id"], 0)
        self.assertEqual(fed["input"], "未指定")
        self.assertEqual(fed["incoming_from"], [0])
        self.assertEqual(fed["output"], "Multi Out")
        self.assertTrue(fed["has_blocks"])
        self.assertFalse(fed["split_branch"])
        self.assertEqual(view["blocks"][1][7]["model"], "Myth Drive")
        self.assertEqual(view["blocks"][2][3]["model"], "Myth Drive")
        self.assertEqual(view["block_count"], 5)

        self.assertFalse(last["active"])
        self.assertFalse(last["has_blocks"])
        self.assertFalse(last["split_branch"])

    def test_io_levels_only_cover_active_routed_rows(self):
        p = P.message_class("Grid")().preset
        routes = [(1, 16), (0, 0), (0, 19), (2, 0)]
        for index, (in_port, out_port) in enumerate(routes):
            chain = p.chains.add(row=index, in_portid=in_port, out_portid=out_port)
            bypass_row = p.bypass.add(row=index)
            for column in range(8):
                chain.models.add(column=column)
                bypass_row.colBypass.add(column=column).sceneBypass.add()
            input_control = chain.input_control.add()
            input_control.hash = 28000
            for param_index, raw in {0: 0.3, 1: 1.0, 3: 0.3}.items():
                param = input_control.params.add(index=param_index)
                for _ in range(8):
                    param.param_values.add().float_value = raw
            output_control = chain.output_control.add()
            output_control.hash = 23000
            for param_index, raw in {0: 0.7692308, 1: 0.5, 2: 0.0, 3: 0.0}.items():
                param = output_control.params.add(index=param_index)
                for _ in range(8):
                    param.param_values.add().float_value = raw

        view = normalize_preset(p, scene=0, position=None, mode="device")
        levels = view["io_levels"]
        self.assertEqual([(e["row"], e["port"]) for e in levels["inputs"]], [(0, "Input 1")])
        self.assertEqual([(e["row"], e["port"]) for e in levels["outputs"]], [(2, "Multi Out")])
        gain = levels["inputs"][0]
        self.assertAlmostEqual(gain["gain_db"], -9.6, places=2)
        self.assertEqual((gain["gain_min"], gain["gain_max"]), (-24.0, 24.0))
        self.assertTrue(gain["gate_bypass"])
        volume = levels["outputs"][0]
        self.assertAlmostEqual(volume["volume_db"], 0.0, places=2)
        self.assertEqual((volume["volume_min"], volume["volume_max"]), (-40.0, 12.0))
        self.assertFalse(volume["mute"])
        self.assertFalse(volume["solo"])

        demo = normalize_preset(make_demo_preset(), scene=0, position=None, mode="demo")
        self.assertEqual([(e["row"], e["port"]) for e in demo["io_levels"]["inputs"]], [(0, "Input 1")])
        self.assertEqual([(e["row"], e["port"]) for e in demo["io_levels"]["outputs"]], [(0, "Multi Out")])
        self.assertAlmostEqual(demo["io_levels"]["inputs"][0]["gain_db"], -6.0, places=2)
        self.assertAlmostEqual(demo["io_levels"]["outputs"][0]["volume_db"], -1.5, places=2)

    def capture_preset(self, model_id, values, *, param_index=5):
        p = P.message_class("Grid")().preset
        p.name = "Capture Shape"
        for row in range(4):
            chain = p.chains.add(row=row, in_portid=1 if row == 0 else 0, out_portid=19 if row == 0 else 0)
            for column in range(8):
                model = chain.models.add(column=column)
                if row == 0 and column == 0:
                    model.hash = model_id
                    param = model.params.add(index=param_index)
                    for value in values:
                        if isinstance(value, str):
                            param.param_values.add().string_value = value
                        elif isinstance(value, (int, float)) and not isinstance(value, bool):
                            param.param_values.add().float_value = float(value)
                        else:
                            param.param_values.add()
        return p

    def capture_view(self, model_id, values, **kwargs):
        view = normalize_preset(self.capture_preset(model_id, values, **kwargs),
                                scene=0, position=None, mode="device")
        return view["blocks"][0][0]

    def test_capture_blocks_use_device_capture_name_from_asset_ref(self):
        key = "a1" * 32
        v2 = self.capture_view(14001, [key + "Boss DS 2 Frusciante"])
        self.assertEqual(v2["model"], "Boss DS 2 Frusciante")
        self.assertEqual(v2["model_id"], 14001)
        self.assertEqual(v2["category"], "Neural Capture")

        v1 = self.capture_view(14000, ["A1" * 32 + "Eltron Custom"] * 8)
        self.assertEqual(v1["model"], "Eltron Custom")
        self.assertEqual(v1["model_id"], 14000)

    def test_capture_malformed_or_unsafe_refs_keep_catalog_name(self):
        key = "0123456789abcdef" * 4
        cases = [
            [],
            [""],
            [key[:63] + "Zoss DS 2 Frusciante"],
            ["z" * 64 + "Boss DS 2 Frusciante"],
            [key],
            [key + "   "],
            [key + " Boss DS 2 Frusciante"],
            [key + "Boss DS 2 Frusciante "],
            [key + "Boss\nDS 2"],
            [key + "Boss\tDS 2"],
            [key + "Boss\u0007DS 2"],
            [key + "Boss\u200bDS 2"],
            [key + "Boss DS 2 Frusciante" * 6],
            [key + "Boss DS 2 Frusciante", key + "Different Capture"],
            [12.5],
        ]
        for values in cases:
            with self.subTest(values=values):
                block = self.capture_view(14001, values)
                self.assertEqual(block["model"], "Capture 2")
        self.assertEqual(self.capture_view(14000, [key + "Bad\nName"])["model"], "Eltron 30")
        self.assertEqual(self.capture_view(14001, [key + "Boss DS 2 Frusciante"], param_index=4)["model"],
                         "Capture 2")

    def test_non_capture_blocks_never_use_capture_ref_as_name(self):
        key = "0123456789abcdef" * 4
        block = self.capture_view(1, [key + "Boss DS 2 Frusciante"])
        self.assertEqual(block["model"], "Myth Drive")
        self.assertEqual(block["category"], "Guitar Overdrive")

    def test_malformed_preset_is_rejected(self):
        p = P.message_class("Grid")().preset
        p.chains.add()
        with self.assertRaises(RuntimeError):
            normalize_preset(p, scene=0, position=None, mode="device")
        with self.assertRaises(ValueError):
            normalize_preset(make_demo_preset(), scene=8, position=None, mode="demo")


class HTTPBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        dist = Path(cls.tmp.name)
        (dist / "assets").mkdir()
        (dist / "index.html").write_text("<!doctype html><title>Grid Control Test</title>", encoding="utf-8")
        (dist / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
        cls.app = GridControlApp(devices_fn=lambda: [{"device_id": "fake-1", "model": "Quad Cortex", "serial": "SN"}])
        cls.server = create_server(0, app=cls.app, dist=dist, quiet=True)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        cls.app.shutdown()
        cls.tmp.cleanup()

    def request(self, method, path, body=None, headers=None, raw_body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        base_headers = {"Host": f"127.0.0.1:{self.port}"}
        if headers:
            base_headers.update(headers)
        payload = raw_body
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            base_headers.setdefault("Content-Type", "application/json")
            base_headers.setdefault("X-QC-Web", "1")
        try:
            connection.request(method, path, body=payload, headers=base_headers)
            response = connection.getresponse()
            raw = response.read()
            parsed = json.loads(raw.decode("utf-8")) if raw and "json" in (response.getheader("Content-Type") or "") else raw.decode("utf-8", "replace")
            return response.status, dict(response.getheaders()), parsed
        finally:
            connection.close()

    def write_headers(self):
        return {"Content-Type": "application/json", "X-QC-Web": "1"}

    def clear_session(self):
        status, _, _ = self.request("POST", "/api/disconnect", body={}, headers=self.write_headers())
        self.assertEqual(status, 200)

    def test_static_assets_have_local_csp_and_no_cors(self):
        status, headers, text = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("Grid Control Test", text)
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.assertEqual(headers["Cache-Control"], "no-cache")
        status, headers, _ = self.request("GET", "/assets/app.js")
        self.assertEqual(status, 200)
        self.assertIn("immutable", headers["Cache-Control"])
        status, _, _ = self.request("GET", "/../pyproject.toml")
        self.assertEqual(status, 404)
        status, _, payload = self.request("GET", "/api/session")
        self.assertEqual(status, 200)
        self.assertIn(payload["state"], {"disconnected", "error", "connected"})

    def test_host_header_must_be_local(self):
        self.clear_session()
        status, _, payload = self.request("GET", "/api/session", headers={"Host": "evil.example"})
        self.assertEqual(status, 403)
        self.assertIn("error", payload)
        status, _, _ = self.request("GET", "/", headers={"Host": f"evil.example:{self.port}"})
        self.assertEqual(status, 403)
        # localhost on the bound port is accepted for the same origin.
        status, _, _ = self.request("GET", "/api/session", headers={"Host": f"localhost:{self.port}"})
        self.assertEqual(status, 200)

    def test_lan_mode_accepts_ip_hosts_and_rejects_dns_names(self):
        server = create_server(0, host="0.0.0.0", app=self.app, dist=Path(self.tmp.name), quiet=True)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()

        def get(path, host):
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                connection.request("GET", path, headers={"Host": host})
                response = connection.getresponse()
                response.read()
                return response.status
            finally:
                connection.close()

        try:
            self.assertEqual(get("/", f"192.168.31.205:{port}"), 200)
            self.assertEqual(get("/api/session", f"192.168.31.205:{port}"), 200)
            self.assertEqual(get("/", f"evil.example:{port}"), 403)
            self.assertEqual(get("/", f"192.168.31.205:{port + 1}"), 403)
            self.assertEqual(get("/", f"localhost:{port}"), 200)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_meters_endpoint_follows_session(self):
        self.clear_session()
        status, _, payload = self.request("GET", "/api/meters")
        self.assertEqual(status, 200)
        self.assertFalse(payload["active"])
        self.assertEqual(payload["fields"], {})
        status, _, _ = self.request("POST", "/api/connect", body={"mode": "demo"},
                                    headers=self.write_headers())
        self.assertEqual(status, 200)
        try:
            status, _, payload = self.request("GET", "/api/meters")
            self.assertEqual(status, 200)
            self.assertTrue(payload["active"])
            self.assertTrue(payload["simulated"])
            self.assertIn("input_1", payload["fields"])
            self.assertIn("xlr_1", payload["fields"])
            self.assertIn("input_1", payload["peak"])
            self.assertIn("xlr_1", payload["peak"])
        finally:
            self.clear_session()
        status, _, payload = self.request("GET", "/api/meters")
        self.assertFalse(payload["active"])

    def test_device_session_subscribes_to_iometer_and_reads_frames(self):
        from types import SimpleNamespace
        from pyquadcortex.proto import ProductionAutomation_pb2 as pa
        from web.backend.server import DeviceSession

        frame = pa.IOMeterMessage(input_1=0.85, xlr_1=0.7, xlr_1_limiter=1.0, hp_limiter_active=True)

        class FakeTransport:
            def __init__(self):
                self.sent = []
                self.hold = None

            def next_request_id(self):
                return 42

            def send(self, command, message):
                self.sent.append((command, message))

            def latest_broadcast(self, command, hold_s=1.0, settle_s=0.25):
                self.hold = (command, hold_s)
                return [frame]

        transport = FakeTransport()
        session = DeviceSession(SimpleNamespace(transport=transport), None)
        self.assertTrue(session.subscribe_meters())
        self.assertEqual(len(transport.sent), 1)
        command, message = transport.sent[0]
        self.assertEqual(command, "IOMeter")
        self.assertEqual(message.action, pa.MessageAction.CREATE)
        self.assertEqual(message.request_id, 42)
        fields = session.poll_meters()
        self.assertEqual(fields["input_1"], 0.85)
        self.assertEqual(fields["xlr_1"], 0.7)
        self.assertNotIn("action", fields)
        self.assertNotIn("hp_limiter_active", fields)
        self.assertEqual(transport.hold[0], "IOMeter")

    def test_writes_require_csrf_headers_and_same_origin(self):
        self.clear_session()
        body = {"mode": "demo"}
        # Missing X-QC-Web (send a raw body so the helper does not add the header).
        status, _, _ = self.request("POST", "/api/connect", raw_body=json.dumps(body).encode("utf-8"),
                                    headers={"Content-Type": "application/json"})
        self.assertEqual(status, 403)
        # Wrong content type
        status, _, _ = self.request("POST", "/api/connect", body=body,
                                    headers={"Content-Type": "text/plain", "X-QC-Web": "1"})
        self.assertEqual(status, 415)
        # Cross-origin Origin
        status, _, _ = self.request("POST", "/api/connect", body=body,
                                    headers={**self.write_headers(), "Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        # Null / opaque Origin
        status, _, _ = self.request("POST", "/api/connect", body=body,
                                    headers={**self.write_headers(), "Origin": "null"})
        self.assertEqual(status, 403)
        # Cross-site fetch metadata
        status, _, _ = self.request("POST", "/api/connect", body=body,
                                    headers={**self.write_headers(), "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 403)
        # Same-host different port is still cross-origin.
        status, _, _ = self.request("POST", "/api/connect", body=body,
                                    headers={**self.write_headers(), "Origin": f"http://127.0.0.1:{self.port + 1}"})
        self.assertEqual(status, 403)
        # Nothing above should have connected.
        status, _, session = self.request("GET", "/api/session")
        self.assertEqual(session["state"], "disconnected")

        status, headers, connected = self.request(
            "POST", "/api/connect", body=body,
            headers={**self.write_headers(), "Origin": f"http://127.0.0.1:{self.port}",
                     "Sec-Fetch-Site": "same-origin"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(connected["session"]["state"], "connected")
        self.assertTrue(connected["session"]["demo"])
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.clear_session()

    def test_explicit_api_only_and_payload_validation(self):
        self.clear_session()
        # No generic SDK dispatch or undeclared operation routes.
        for path in ("/api/exec", "/api/call", "/api/set", "/api/save", "/api/build"):
            status, _, _ = self.request("POST", path, body={}, headers=self.write_headers())
            self.assertEqual(status, 404, path)
            status, _, _ = self.request("GET", path)
            self.assertEqual(status, 404, path)
        # Unknown fields are rejected, not silently forwarded.
        status, _, payload = self.request("POST", "/api/connect",
                                          body={"mode": "demo", "method": "set"},
                                          headers=self.write_headers())
        self.assertEqual(status, 400)
        self.assertIn("method", payload["error"])
        # Malformed JSON and oversized bodies fail before reaching the app.
        status, _, _ = self.request("POST", "/api/connect", raw_body=b"{bad",
                                    headers=self.write_headers())
        self.assertEqual(status, 400)
        status, _, _ = self.request("POST", "/api/connect", raw_body=b"{}" + b" " * (70 * 1024),
                                    headers=self.write_headers())
        self.assertEqual(status, 413)
        status, _, _ = self.request("PUT", "/api/connect", body={}, headers=self.write_headers())
        self.assertEqual(status, 405)
        status, _, _ = self.request("OPTIONS", "/api/connect")
        self.assertEqual(status, 405)
        # Disconnected reads/writes are rejected with 409 (send a well-formed target).
        dummy_target = {"scene": 0, "row": None, "column": None, "model_id": None,
                        "preset": {"name": "x", "hash": None, "position": None}}
        status, _, _ = self.request("GET", "/api/preset")
        self.assertEqual(status, 409)
        status, _, _ = self.request("POST", "/api/scene",
                                    body={"scene": 1, "target": dummy_target},
                                    headers=self.write_headers())
        self.assertEqual(status, 409)

    def test_demo_http_lifecycle_and_shape(self):
        self.clear_session()
        status, _, payload = self.request("POST", "/api/connect", body={"mode": "demo"},
                                          headers=self.write_headers())
        self.assertEqual(status, 200)
        preset = payload["preset"]
        self.assertEqual(preset["scene"], 0)
        self.assertEqual(len(preset["blocks"]), 4)
        self.assertTrue(all(len(row) == 8 for row in preset["blocks"]))
        self.assertEqual(len(preset["routing"]), 4)

        status, _, params = self.request("GET", "/api/preset/blocks/0/1/params")
        self.assertEqual(status, 200)
        self.assertEqual(params["scene"], 0)
        self.assertEqual(params["parameters"][0]["name"], "GAIN")
        self.assertEqual(params["parameters"][0]["current"], 2.8)

        scene_target = make_target(preset, 0, 1)
        status, _, scene = self.request("POST", "/api/scene",
                                        body={"scene": 2, "target": scene_target},
                                        headers=self.write_headers())
        self.assertEqual(status, 200)
        self.assertEqual(scene["preset"]["scene"], 2)
        status, _, params_c = self.request("GET", "/api/preset/blocks/0/1/params")
        self.assertEqual(params_c["parameters"][0]["current"], 6.4)
        target_c = make_target(preset, 0, 1, scene=2)

        # Invalid kind and extra keys are rejected without changing state.
        status, _, _ = self.request("POST", "/api/param",
                                    body={"row": 0, "column": 1, "param": 0,
                                          "value": {"kind": "raw", "value": 0.5},
                                          "target": target_c},
                                    headers=self.write_headers())
        self.assertEqual(status, 422)
        status, _, _ = self.request("POST", "/api/param",
                                    body={"row": 0, "column": 1, "param": 0,
                                          "value": {"kind": "display", "value": 7.0}, "scene": 1,
                                          "target": target_c},
                                    headers=self.write_headers())
        self.assertEqual(status, 400)
        status, _, payload = self.request("POST", "/api/param",
                                          body={"row": 0, "column": 1, "param": 0,
                                                "value": {"kind": "display", "value": 7.25},
                                                "target": target_c},
                                          headers=self.write_headers())
        self.assertEqual(status, 200)
        self.assertEqual(payload["parameter"]["current"], 7.25)
        self.assertTrue(payload["session"]["dirty"])
        self.assertIsNone(payload["session"]["snapshot_path"])

        status, _, payload = self.request("POST", "/api/bypass",
                                          body={"row": 0, "column": 4, "bypassed": True,
                                                "target": make_target(preset, 0, 4, scene=2)},
                                          headers=self.write_headers())
        self.assertEqual(status, 200)
        self.assertTrue(payload["preset"]["blocks"][0][4]["bypass"])
        self.assertEqual(payload["preset"]["blocks"][0][4]["bypass_scenes"],
                         [True, False, True, False, True, False, True, False])
        # Scene switches do not overwrite each other's bypass values.
        self.request("POST", "/api/scene",
                     body={"scene": 1, "target": make_target(preset, 0, 4, scene=2)},
                     headers=self.write_headers())
        status, _, preset_b = self.request("GET", "/api/preset")
        self.assertFalse(preset_b["preset"]["blocks"][0][4]["bypass"])

        status, _, empty = self.request("GET", "/api/preset/blocks/1/0/params")
        self.assertEqual(status, 404)
        self.assertIn("没有模块", empty["error"])
        status, _, bad = self.request("POST", "/api/param",
                                      body={"row": 9, "column": 0, "param": 0,
                                            "value": {"kind": "display", "value": 1},
                                            "target": make_target(preset, 0, 1, scene=1)},
                                      headers=self.write_headers())
        self.assertEqual(status, 422)

        status, _, catalog_payload = self.request("GET", "/api/catalog?q=Plexi&limit=2")
        self.assertEqual(status, 200)
        self.assertEqual(len(catalog_payload["items"]), 2)
        self.assertGreater(catalog_payload["total"], 2)

        status, _, session = self.request("POST", "/api/disconnect", body={}, headers=self.write_headers())
        self.assertEqual(status, 200)
        self.assertEqual(session["state"], "disconnected")
        status, _, _ = self.request("POST", "/api/disconnect", body={}, headers=self.write_headers())
        self.assertEqual(status, 200)
        self.request("POST", "/api/disconnect", body={}, headers=self.write_headers())

    def test_http_stale_scene_target_returns_409_without_write(self):
        self.clear_session()
        status, _, connected = self.request("POST", "/api/connect", body={"mode": "demo"},
                                            headers=self.write_headers())
        self.assertEqual(status, 200)
        base = connected["preset"]
        page_target = make_target(base, 0, 1)  # page observed scene A
        # External programme change: scene switches to B behind the page's back.
        status, _, _ = self.request("POST", "/api/scene",
                                    body={"scene": 1, "target": page_target},
                                    headers=self.write_headers())
        self.assertEqual(status, 200)

        # A parameter edit built from the stale scene A view must not touch scene B.
        status, _, conflict = self.request("POST", "/api/param",
                                           body={"row": 0, "column": 1, "param": 0,
                                                 "value": {"kind": "display", "value": 7.0},
                                                 "target": page_target},
                                           headers=self.write_headers())
        self.assertEqual(status, 409)
        self.assertEqual(conflict["code"], "target_changed")
        self.assertIn("当前场景为 B", conflict["error"])
        self.assertIn("页面预期为 A", conflict["error"])
        # Bypass and scene switch with the same stale target are rejected too.
        status, _, conflict = self.request("POST", "/api/bypass",
                                           body={"row": 0, "column": 4, "bypassed": False,
                                                 "target": make_target(base, 0, 4)},
                                           headers=self.write_headers())
        self.assertEqual(status, 409)
        self.assertEqual(conflict["code"], "target_changed")
        status, _, conflict = self.request("POST", "/api/scene",
                                           body={"scene": 2, "target": page_target},
                                           headers=self.write_headers())
        self.assertEqual(status, 409)
        self.assertEqual(conflict["code"], "target_changed")
        # Nothing was written or snapshotted, and scene B still holds its value.
        status, _, params = self.request("GET", "/api/preset/blocks/0/1/params")
        self.assertEqual(params["scene"], 1)
        self.assertEqual(params["parameters"][0]["current"], 5.6)
        self.assertEqual(params["parameters"][0]["scene_values"][0], 2.8)
        status, _, session = self.request("GET", "/api/session")
        self.assertEqual(session["state"], "connected")
        self.assertFalse(session["dirty"])
        self.assertIsNone(session["snapshot_path"])
        self.clear_session()


if __name__ == "__main__":
    unittest.main()
