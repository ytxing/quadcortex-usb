# CorOS 4.2.0 功能核对

> Version scope and source status were recorded on 2026-12-20 in [the skill-wide version inventory](../skills/quadcortex-control/references/version-status.md). Apply its update reminder when a relevant version or source changes.

最新硬件验收见 [hardware-verification.md](hardware-verification.md)：本轮 16 项控制/存储实测通过，20 项离线回归通过。下表“本轮未实测”中与该验收清单重叠的旧说明，以验收记录为准；未列入硬件验收的功能仍不能外推为实测支持。

核对日期为 2026 年 12 月 20 日。依据为本地 `quad-cortex-manual-4.2.0.md`、本机已安装的 `pyquadcortex 0.40.0` 源码，以及当前项目的代码和已有实测记录。

“硬件实测”仅表示文中引用的本机记录；“代码实现”表示有参数校验和回读代码，但当前没有新硬件实测；“离线验证”表示测试使用的是合成 preset/fake transport，不证明设备支持。原始 protobuf 中有消息或库里有同名方法本身都不算硬件证据。

## 本次新增 SDK 能力

`quadcortex` 是公开 Python 包入口，`QuadCortex` 为 `ExtendedQuadCortex` 的别名，`connect()` 管理一次 USB 会话。`qc-control` 提供 JSON CLI；`qc` 保留目录、音色构建和渲染工具。离线 `unittest` 覆盖模型值转换、场景参数、bypass、MIDI Out 4.2 布局、多行构建校验、保存/回读以及保存前后的失败处理。

| 能力 | 当前接口 | 证据和限制 |
| --- | --- | --- |
| 读状态/模型/参数，单参数与场景参数编辑 | `status`, `params`, `set`, `set_scene` | 参数 raw/display 转换与回读代码已加入。通用测试使用离线对象；需按所用模型验证显示单位和音频效果。 |
| 原生场景 bypass、8 场景命名/颜色 | `bypass`, `scene_label` | bypass 在本机 4.2.0 上已有八场景实测记录；构建器保存后回读验证。scene label/color 当前有代码回读，未逐项在硬件上测过。 |
| 四行路由、split/merge、模型参数、混合场景配方 | `route`, `split`, `build` | 多行构建会先预检，然后备份 live preset、写入、保存到明确 slot 并召回验证；测试仅离线。任何目标 slot 写入均是明确调用 `build` 才发生。 |
| 箱体和用户/插件模型 | `cab`, `set`, `add_asset` | ModelRepo 继承解析保留命名参数、旋钮 taper 和运行时额外参数；某些块仍需从设备提供动态选项或文件 key。 |
| 表情踏板与 bypass | `expression`, `expression_bypass` | 有参数范围校验和 live state 回读；校准的开始/采样/保存流程仍需设备端人工完成。 |
| tuner、preset tempo/metronome | `tuner`, `tempo_settings`, `tempo_option`, `set_tempo_param`, `tempo` | tuner 与 tempo 参数代码已加入。TempoControl 指定参数的写入可回读；MODE 全局/预设切换和全局 BPM 写入仍未封装，不应把 `tempo()` 的 preset 行为当成 global tempo 控制。 |
| analog/USB/headphone/EXP I/O | `io_settings`, `io` | 参数分别写入并比较状态回读；当前未在本机逐字段验证。输入 phantom 48 V、校准和输出配对未封装。I/O edits 是设备全局即时设置。 |
| MIDI settings、CC/PC、looper、Preset MIDI Out | `midi_settings`, `midi_cc`, `midi_pc`, `looper`, `midi_out` | qc-mcp 4.2 后端提供 USB MIDI 通道匹配与发送保护；Preset MIDI Out 编辑先检查 4.2 布局/字段再校验回读。需要检查当前 MIDI over USB 和 MIDI Thru 设置。 |
| 设备列表和官网 device list | `connected_devices`, `DeviceCatalog.official_devices`, `DeviceCatalog.device_matches` | 本地官网缓存 703 条，与 USB ModelRepo 映射 651 项分开维护；官网记录是命名参考，不能代替当前设备目录。 |
| CPU、I/O、模型 telemetry | `telemetry`, `read` | 提供轮询/广播采样接口；没有阈值、削波或禁用块自动告警。 |

SDK 包将数据写到源码树 `data/`，或安装后当前 OS 的用户数据目录；可用 `QC_DATA_DIR` 覆盖。直接 USB 会话用进程锁串行化项目内调用，不能阻止其他程序打开设备。

## 直接影响调音色的缺口

| 功能 | 当前库和项目的实际状态 | 缺口与依据 |
| --- | --- | --- |
| 按场景切换块 bypass | 本机 4.2.0 实测可写，现已集成 `qc_extended_build` | 隐藏参数索引取实时块的 `len(params)`。Flangerish 索引 9、八场景写入及原状态恢复通过。builder 另做 save/recall 回读；本机实测记录未覆盖断电重启。 |
| 箱体完整编辑 | `cab(row,column,mic,position,distance,pan,microphone,level_raw)` 与运行时参数表 | ModelRepo 继承解析为常用箱体参数补出名称；当前连接设备返回 22 个运行时参数。常用项可按设备实际命名编辑，其余动态参数按索引编辑。SDK 本轮硬件验证只读。 |
| 参数真实单位与旋钮曲线 | 库提供 `Parameter.to_normalized` / `set_param(real=...)`，项目对部分旋钮使用测得的 raw 值 | 全设备的 dB、频率、时间、增益旋钮尚未逐项校准。库的线性范围转换无法替代实际 taper，当前配方中的校准值只适用于已测的控件。参数回读一致只能确认存储值，不能确认音频效果正确。 |
| 四行网格、并联、多输入输出 | `qc_extended_build` 支持四行坐标、路由和 split geometry | 核对目前覆盖指定行/口及拆分点；没有自动设计 sidechain/mixer 结构。离线测试使用合成数据，未在硬件上构建新 preset。 |
| 已购插件模型、Neural Capture、IR 的配方构建 | `build` 可选择目录里的模型、两代 Capture 与 IR | 预检资产 key 并在清空 live grid 前确认设备已有且名称不冲突；需要手工提供设备目录 key。代码已实现、测试离线。 |
| 常用设备参数预设 | `presets`, `load_device_preset`, `save_device_preset`, `load_settings_preset` | Virtual Device 和 Global EQ/I/O Settings preset 的列出/载入/保存入口存在。单个块参数保存与设备实际回读尚未在本机逐项实测；编辑、试用和删除工作流不完整。 |
| 对现有音色进行单参数微调 | `qc-control params/set/bypass/undo/save` | 参数 API 与 CLI 已提供；参数回读一致不证明声音符合预期。 |
| 构建中断后的恢复 | `snapshot`, `restore`, `build` | 新的多行构建在保存前错误时尝试恢复原工作 preset；保存请求发出后不会盲目恢复/重试，需检查 slot 状态。快照仅含当前 working preset，非整机备份。 |

## 手册其余功能与库的覆盖

| 手册功能与位置 | 已安装库 | 当前本地工具与尚缺内容 |
| --- | --- | --- |
| 场景参数、默认场景，第 3 章 576 行 | 有 `set_param_scene_mode`、`set_param(scene=...)`，保存时可设默认场景 | 配方已使用，已有保存后参数核对记录。 |
| 场景名称、颜色、复制、交换，第 3–4 章 | `scene_label`, `copy_scene` | 标签/颜色与复制/交换均有读回比较；复制/交换方法来源为本机 `pyquadcortex 0.40.0` 中已有硬件验证实现，本 SDK 包装尚未单独实测。 |
| STOMP、HYBRID、模式排序、Gig View，526–730 行 | `mode`, `stomp`, `stomp_label` | 当前模式、模式循环、主/次级 block 脚钉和标签有入口；Gig View 状态、排序和完整混合布局未封装。 |
| 表情踏板参数范围、反向、bypass，1197–1297 行 | `expression`, `expression_bypass` | 设置范围并读回参数；物理踏板校准的开始、端点采样、保存仍需要触屏流程。 |
| 输入增益、阻抗、Mic/Instrument、接地，732–830 行 | `io_settings`, `io(kind="in",...)` | 通用输入设置已提供；48V 幻象供电、输入静音没有通用字段支持。 |
| 输出增益、静音、接地、配对，732–830 行 | `io(kind="out",...)` | gain/mute/ground lift 包装完成；输出配对尚未暴露。 |
| USB 电平、耳机 USB 源、Dry/Wet，776–804 行 | `io(kind="usb",...)`, `io(kind="hp",...)` | 设置读回路径已加，字段/编号仍未逐项设备验证。 |
| Global EQ、Input Gate、Lane 输出，808–834、943–965 行 | 有 Global EQ、输入 gate、lane 音量/声像/静音/solo 的接口 | 构建配方没有表达这些专用节点。全局 EQ 的真实单位仍需转换和验证。 |
| 全局与预设 Tempo，464–524 行 | `tempo_settings`, `set_tempo_param`, `tempo_option`, `tempo` | Preset TempoControl 支持按 raw 值/选项编辑和回读。Global Tempo MODE/BPM 设置仍没有高层写入接口；`GlobalTempo` 用于读取状态。 |
| 节拍器，492–524 行 | `tempo_settings`, `tempo_option`, `set_tempo_param` | preset 内播放、音量、拍号、细分、音色、路由和每拍状态可用 raw value/选项编辑；全局模式与硬件效果未逐项验证。 |
| 调音器与 Live Tuner，422–462 行 | `tuner`, `configure_tuner`, `midi_cc(45,...)` | Tuner 读取可用。直接写入可能令 tuner 在设备屏幕上不可见地保持开启，所以需显式 `allow_hidden_engaged_state=True`；关闭需在设备屏幕操作。USB CC45 可开关可见 Tuner；本轮未发送 MIDI。 |
| Looper X，1299–1375 行 | `looper(action)` 发出手册 CC 49–56 操作 | MIDI 传送层检查 USB/Thru/通道；Looper 状态与音频操作未在本机实测。参数/布局仍要逐项配置。 |
| MIDI 通道、USB、Thru、时钟、忽略重复 PC，1873–1907 行 | `midi_settings` | CorOS 4.2 状态读回/更新入口已接入；当前连接只读实测显示 USB enabled、channel 1、Thru off。本轮未写入 MIDI 设置。 |
| Preset MIDI Out，1909–1977 行 | `midi_out(source,slot,message)` | 支持 4.2 CC Absolute/Toggle/Relative、PC、表达踏板和 preset-load 槽，并由后端按完整字段读回；需有 4.2 layout。 |
| USB MIDI 命令，第 8 章 | `midi_cc`, `midi_pc`, `looper`, `qc-control midi_address` | CC/PC/Tap/前后预设/Looper 能通过 CC 发送。CC65–68 原生 row bypass 控制尚未做高层封装。PC 地址计算也覆盖 Mini 与 full-size 位置。 |
| 主菜单分类、固定九个快捷方式、最近分类，1377–1409 行 | 当前库无完整接口 | 4.2 功能缺口。不要与模型目录的 `pin_model` 混淆，固定模型和固定菜单快捷方式是两项功能。 |
| CPU、削波、I/O 电平、被停用模块，967、1411–1421 行 | `telemetry`, `read("CompilerInhibitedModules")` | 支持采样和返回设备推送的状态；没有自动阈值判断/实时告警，且未硬件验证。 |
| 预设载入、另存、删除、移动，第 5 章 | 有主要操作 | 本机已有音色构建和保存后核对记录。`read_preset` 会载入预设，可能中断音频及重置场景，检查当前编辑状态需用 `read_current_preset`。 |
| 预设元数据、改名、Undo/Redo，第 4–5 章和 Control 快捷键 | `undo`, `save`, `scene_label`, `stomp_label` | Undo/Redo 和部分场景/脚钉标签、保存改名有接口。作者、描述性标签和整套元数据编辑仍不完整。 |
| Setlist、目录和批量管理，1426–1664 行 | `list_directory`, `save`, `build`, `assets` | 可读取设备目录并指定保存 folder/position；还缺 Setlist 新建/删除/复制、批量移动/收藏、Capture/IR 嵌套文件夹和链接管理。原 `qc slots/build` 命令仍固定使用 My Presets。 |
| Capture 与 IR 库，1488–1538 行 | 可列出并加载设备已有的 Capture / IR | 从电脑导入 WAV、管理库文件和传输文件的完整流程缺失。|
| 插件 XML 导入及附带 IR，2822–2848 行 | 无完整导入工作流 | 不能把桌面插件 XML 及其关联 IR 直接交给当前工具导入。 |
| 两代 Neural Capture 创建，1666–1812、2728–2820 行 | 有状态/对话消息与已有 Capture 加载 | 缺少校准、录制、训练、A/B、保存的完整工作流。第二代需要云端训练。`show_capture_dialog` 本身不能完成 Capture。 |
| 本地整机备份恢复，2850–2878 行 | schema 有 `LocalBackup`，没有完整客户端实现 | 当前快照只包含单个 preset，缺少全部 Presets、Captures、IR、Setlists 和配置的备份恢复。 |
| Cortex Cloud、账户、下载上传、云备份，2415–2425 行及第 5/11 章 | schema 有部分消息，库没有完整服务客户端 | 当前项目没有 Cloud 登录、检索、下载上传或云备份恢复。 |
| 插件许可证管理，1816–1866 行 | 可读目录中的插件条目；schema 有 `License` | 缺少账户关联、授权、安装和状态管理流程，目录里出现条目不能证明已授权。 |
| Wi-Fi、USB 网络共享、更新、重置、诊断，2427–2503、2880–2898 行 | `settings()` 可读部分全局字段；schema 有 Updater/Diagnostics 等消息 | 缺少完整网络配置、USB CorOS 更新、日志报告和恢复模式工作流。厂商规定的实际交互步骤仍需实现。 |
| 设备名、多设备及 Mini，2499–2503、2682–2724 行 | `connected_devices`, `connect(device_id=...)` | 可列出并选择已连接设备，QC/Mini 产品 ID 由 qc-mcp backend 区分。本 SDK 未实现改设备名；Windows 共享 Cortex Control 时只支持唯一连接设备。 |
| 设备列表随版本更新，第 12 章及原始需求 | `DeviceCatalog.official_devices(refresh=True)`, `device_matches()` | 已缓存 703 条官方记录、651 个本机模型；454 项名称匹配、197 项未匹配。更新只在调用时触发，目录不会自动重写设备的协议适配。 |

## 已有实测依据与验证边界

- `data/bypass-probe.json` 记录 CorOS 4.2.0、Flangerish 的隐藏参数索引 9、八场景值匹配及原状态恢复成功。此项测试未保存预设。
- 当前配方 `device_notes` 仍留有“bypass sceneMode 不可由 host 写入”的旧结论，与上述实测冲突。应按本次结果修正，且构建器需要接入原生 bypass 后再替换 MIX=0 的既有用法。
- `data/builds/cant-stop-blackcat-5G.json` 的 revision 4 记录 live 验证通过、保存后回读 `problems=[]`。这是该次配方的证据，不能外推到后续所有 revision 或所有设备类型。
- `data/renders/summary.json` 记录 revision 4 的 USB 音频回路结果。`qc_render.py` 固定音频设备编号 28/36、48 kHz，且采集后只保留左声道再导出双单声道，因此尚不能验证真正的立体声宽度和相位，也没有设备热插拔后的自动重新选端口。
- 最近的本地备份中，Cab 模型 12006 有 22 个运行时参数。这与目录的两个参数条目存在可复现差异，应使用运行时参数和命名选项完善箱体编辑。
- 本次 SDK 核对时，通过 Windows 共享 HID 与 Cortex Control 并行只读回读 CorOS 4.2.0、协议 4.2、当前 scene A、8 个块、Cab 的 22 个运行时参数、AMP OUTPUT 参数场景模式、IOSettings、MIDI settings 和 24 项 TempoControl。参数值、音频、场景编辑、I/O/MIDI 写入均未在这次核对中修改或实测。
- `client.py` 有 110 个公开方法。这个数量只用于确认代码范围，不能用来计算手册功能覆盖率。
- 手册 1480 行描述每 Bank 四个预设，当前库 `position_to_slot/slot_to_position` 采用每 Bank 八个 A–H。已有保存记录使用库自己的 `5G` 命名。屏幕显示名与线性位置的对应关系需进一步核对，未确认前不能把这两个命名体系等同。

## 对照位置

- 本地手册 `docs/quad-cortex-manual-4.2.0.md`。
- 已安装库 `.venv/Lib/site-packages/pyquadcortex/client.py`，重点为 `set_bypass`、`set_tempo_param`、`set_input_port`、`show_tuner`、`looper`、`show_capture_dialog`、`save_current_preset` 的方法体与说明。
- schema 位于 `.venv/Lib/site-packages/pyquadcortex/proto/ProductionAutomation_pb2.py`，本次通过描述符核对消息和字段，未把 schema 存在当成硬件支持结论。
- `qc_tool.py`、`qc_tone.py`、`qc_device.py`、`qc_render.py`、`qc_catalog.py`、`qc_bypass.py`。

这次核对依据为本地手册、源码和已有实测记录。表中未实测的条目保留为实现或验证缺口。
