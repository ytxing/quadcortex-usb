# Quad Cortex USB

Control a Quad Cortex through the Python SDK, CLI or Grid Control web console. The project targets CorOS 4.2.0 and includes preset building, catalog search, DI recording and audio rendering.

[SDK API](skills/quadcortex-control/references/api-reference.md) · [Device guide](skills/quadcortex-control/references/device-use-guide.md) · [Plugin devices](skills/quadcortex-control/references/plugin-devices-reference.md) · [Tone tuning](skills/quadcortex-control/references/tone-tuning-evidence.md) · [Bass Factory presets](skills/quadcortex-control/references/bass-factory-reference.md) · [Hardware verification](docs/hardware-verification.md)

The API distinguishes working-preset edits from device-global settings. Preset edits affect the current working preset until saved. MIDI and I/O settings are global and can persist immediately. A `save` writes the current working preset to a device slot; `build` verifies the live grid, saves to the requested slot, then recalls and verifies it. Device writes are not automatic when entering the context manager.

## Install

Use Python 3.11 or later. From this checkout:

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -e .
```

Activate the environment with `.\.venv\Scripts\Activate.ps1` for the commands below. For DI recording and rendering, run `python -m pip install -r requirements.txt` from the repository root. It installs the editable project with the audio extra defined in `pyproject.toml`.

Windows needs a working HIDAPI native driver/DLL; Linux/macOS need the platform's HIDAPI access permissions. On Windows, the SDK uses a verified shared HID handle beside Cortex Control when one QC is connected. With multiple QCs connected, close Cortex Control and select a device ID. The project lock serializes direct USB sessions. When Grid Control already owns a real device, `quadcortex.connect()` and `qc-control` reuse its session through `qc_web_client.py`. Set `QC_WEB_PORT` to match a custom server port. For direct commands such as `qc --offline status`, disconnect Grid Control first. Here `--offline` uses the cached catalog. The status command still reads the device.

## Python API

```python
from quadcortex import DeviceCatalog, connect, connected_devices

print(connected_devices())
print([m["name"] for m in DeviceCatalog.search("Plexi")])

with connect() as qc:
    print(qc.status())
    print(qc.params(row=0, column=3))
    # Work stays in the active preset until explicitly saved.
    qc.set(row=0, column=3, param="GAIN", value=2.8)
    qc.set_scene(scene=2)
    qc.bypass(row=0, column=4,
              scenes=[True, True, False, True, True, True, False, True])
    # Use an empty slot after checking qc.slots() / the device directory.
    # qc.save(name="My Tone", position=120, folder="/media/p4/Presets/My Presets")
```

`value` is in the model catalog's display units. Use `{"raw": 0.5}` when the device publishes only a normalized wire value, `{"text": "..."}` for an exact string option, or `{"int": 1}` for an integer parameter. Coordinates and scene indexes are zero-based. `DeviceCatalog.model("Graphic-9")` raises on an ambiguous name; use its numeric ID.

The client also exposes `route`, `split`, `cab`, `expression`, `expression_bypass`, `scene_label`, `copy_scene`, `mode`, `tuner`, `configure_tuner`, `tempo_settings`, `tempo_option`, `io_settings`, `io`, `global_eq`, `stomp`, `midi_settings`, `midi_out`, `midi_cc`, `midi_pc`, `looper`, `telemetry`, `assets`, `list_directory`, `read_save_folder`, `set_lane_volume_scenes`, `snapshot`, `restore`, and `build`. Use `read_save_folder()` for the live slot table rather than treating a cached `list_directory()` listing as proof that a slot is empty. Build recipes can select factory/plugin models and on-device Capture/IR assets by their directory keys; the builder checks that assets exist before it clears the working grid. Tuner preferences are read-only by default because host Tuner writes can leave an invisible tuner session active; an explicit `configure_tuner(..., allow_hidden_engaged_state=True)` also requires closing the tuner on the device. Read each method's docstring and consult `docs/function-coverage-4.2.0.md` for limitations and verification status. Commands that alter global I/O or MIDI configuration are immediate global edits; `save` is unnecessary for those.

## Command line

```powershell
qc-control devices
qc-control models --args '{"query":"Plexi"}'
qc-control status
qc-control params --args '{"row":0,"column":3}'
qc-control set --args '{"row":0,"column":3,"param":"GAIN","value":2.8}'
qc-control midi_address --args '{"slot":"5G","setlist":1,"channel":1,"mini":false}'
qc --offline status
qc --offline search "Graphic-9"
```

`qc-control` takes one JSON object using `--args`; an `@path.json` value reads arguments from a file. `qc` exposes catalog, build and status commands; run `python qc_render.py --help` for the standalone audio renderer. `qc-control devices`, `models`, `convert`, and `midi_address` do not open the USB session.

Record your own dry DI takes from USB Input 1 with `python qc_record_di.py --session --guitar BlackCat --pickup neck`; see [docs/di-recording-plan.md](docs/di-recording-plan.md). Takes land in `data/di-own/` and can be rendered with `qc_render.py --di-dir data/di-own`.

For example, query block parameters with `qc-control params --args '{"row":0,"column":3}'`; edit a parameter with `qc-control set --args '{"row":0,"column":3,"param":"GAIN","value":2.8}'`; assign a scene bypass with `qc-control bypass --args '{"row":0,"column":5,"scenes":[true,true,false,true,true,true,false,true]}'`. Review any saved recipe and destination slot before calling `build`.

## Web 控制工作台（本地）

仓库附带一个本地网页工作台，使用 React + TypeScript + Vite + Mantine 构建前端，Python 后端复用现有 `quadcortex.connect()`。它在深色信号链工作台中展示当前预设的 4×8 模块、真实路由、当前场景参数、八场景切换和当前场景旁路，并提供明确标示的离线演示模式。

最简单的启动方式（在仓库根目录）：

```powershell
.\start-web.ps1
```

脚本按需构建 `web/dist`，启动 Python 后端并打开 [Grid Control](http://127.0.0.1:8765/)。建议使用 Node.js 22.12 以上版本和 pnpm。可用 `-Port 8766` 更改端口，`-NoOpen` 禁止自动打开浏览器，`-Rebuild` 强制构建。默认只监听本机。显式指定 `-BindAddress 0.0.0.0` 会将页面和设备控制接口开放到局域网。

- 页面会恢复后端已有的会话。未连接时，选择“离线演示”可在内存中试用，选择“连接设备”可读取真机。关闭标签页后，后端继续持有 USB。点击“断开”或按 Ctrl+C 停止服务可释放设备。
- 页面显示当前场景的参数和电平。滑条松开时提交，数字框失焦或按 Enter 时提交，枚举选择后立即提交。
- 每次真机会话中，首次通过页面切换场景、调整参数或切换旁路前，后端会将工作预设快照写入 `data/snapshots/`。单独切换场景不会标记“未保存”。网页没有保存按钮，复用会话的 SDK 可执行保存、构建和全局设置操作。
- 后端串行处理设备请求。POST 需要 JSON 和 `X-QC-Web: 1`，并检查浏览器发送的来源信息。网页写入已做模拟测试，真机验证范围见硬件记录。

开发时，在仓库根目录启动后端，另开终端进入 `web/` 执行前端命令。Vite 将 `/api` 代理到本机 8765 端口。

```powershell
python -m web.backend.server --port 8765

# Second terminal, from the repository root
cd web
pnpm install --frozen-lockfile
pnpm dev
```

接口定义见 [server.py](web/backend/server.py)。GET 提供会话、设备、预设、模块参数、模型目录和电平，POST 处理连接、断开、场景、参数、旁路和 SDK 调用。页面数据结构见 [normalize.py](web/backend/normalize.py)。

## Verification

The connected CorOS 4.2.0 unit passed a complete 16-case hardware acceptance run and a focused 9-case regression run covering Factory-to-user build saves, exact Factory restoration, and failure-safe cleanup. See [the hardware verification record](docs/hardware-verification.md) for the exact tested operations, restoration evidence, fixes and untested areas. This establishes USB control/storage behavior; audio quality and power-cycle persistence were not tested.

Run offline checks from the repository root with the Python environment active, Node.js 24 and frontend dependencies installed.

```powershell
python -m unittest discover -s tests
node --test tests/test_signal_wires.mjs
pnpm --dir web run build
```

Unit tests cover validation, model conversion, the 4.2 MIDI field layout, multi-row recipe preflight, live-state comparison, the narrow Factory-to-user metadata exception, Factory-pointer restore, and save/recall failure handling. Fake transport tests do not establish hardware support. The checked-in manual and function coverage record separate the features that were measured on the connected CorOS 4.2.0 unit from features only confirmed by source inspection or offline tests.

`docs/quad-cortex-manual-4.2.0.md` is the local manual copy. The neural DSP official device list is cached at `data/official-devices.json`; refresh with `qc sync`. Refreshing requires network access. This list catalogs published device/model names; it does not replace CorOS ModelRepo metadata supplied by the unit over USB.

## Agent skill

The reviewed skill is included in `skills/quadcortex-control`. Copy this directory to `~/.codex/skills/quadcortex-control` for Codex or `~/.agents/skills/quadcortex-control` for OpenCode. Open the SDK project as the working directory so its Python modules, data and documentation are available.
