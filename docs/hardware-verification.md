# Cortex 实际验收

> Version scope and source status were recorded on 2026-12-20 in [the skill-wide version inventory](../skills/quadcortex-control/references/version-status.md). Apply its update reminder when a relevant version or source changes.

以连接的完整尺寸 Quad Cortex、CorOS 4.2.0、协议 4.2 做了实际 USB 写入和回读：

- 完整验收：**16/16 通过**，记录在 `data/hardware-verification/1797741569312516400/report.json`，当时离线回归为 20/20；脚本为 `tests/hardware_verify.py`。
- 定向回归：**9/9 通过**，记录在 `data/hardware-verification/1797752072988583700/report.json`，离线回归为 39/39；脚本为 `tests/hardware_regression_verify.py`。该脚本会在写入前保存完整快照，只写空槽或已存在且名称精确为 `SDK Hardware Verify` 的槽，并在每个用例后恢复和核对原始状态；它不是只读诊断工具。

测试前快照在同一运行目录的 `original.json` 与 `original.pb`。原始工作 preset 完整 protobuf 为 22,694 字节，SHA-256 为 `e4696b1d1d772cb6fc423f7b22367971c77cb2f04341aff0510926a9a6461a31`。

| 验证项 | 实际验证方式 |
| --- | --- |
| 快照恢复 | 导出、恢复并比较完整工作 preset |
| 单参数显示单位、按场景参数 | AMP GAIN 写入、读回，并恢复 |
| 原生场景旁路 | Flangerish 八场景旁路交替写入并读回 |
| 场景名称/颜色/复制 | 写入 H 标签与 ARGB；复制 A 到 H 后比较场景参数与旁路 |
| Cab | mic 1 position 写入并读回 |
| Expression | GAIN 分配 EXP2、范围 0.2–0.8，读回 |
| Expression bypass | EXP2、switch 模式、250 ms，读回 |
| STOMP 标签 | H 标签写入与读回 |
| Preset MIDI Out | H 的第 12 槽写入 CC Relative / channel 1 / CC22，读回完整字段 |
| Tempo 与节拍器 | preset 113 BPM 与 subdivision option 1 写入、读回 |
| 多行 routing / split | 第三行输入及拆分/合并点写入、读回 |
| 构建/保存/召回 | 第三行 Gain，八场景 PAN 与 bypass，明确输出关闭；保存至 position 255，再召回比较 |

每一项完成后恢复测试前工作状态；整轮结束另行核对原位置及场景。最终原位置为 My Presets 的线性位置 38、场景 A。测试预设 `SDK Hardware Verify` 保留于 My Presets 的线性位置 **255**，输出路由关闭，未覆盖用户原有预设。

## CorOS 4.2.0 定向回归

`tests/hardware_regression_verify.py` 的 9 个实际用例全部通过，且每个用例结束后都核对原始完整 protobuf、位置、场景、模式、全局设置和目录。此前一轮 `1797751355068028600` 的 8 个用例中 5 个通过、3 个失败，失败分别是 Factory→user 构建保存的元数据比较、同 Factory 指针的快照恢复、同 Factory 指针无 position 的 `restore_working`；当时状态也已恢复精确一致。本轮针对这三项修正后 9/9 通过，包括新增的未保存 Factory 内容 staging 限制用例：

| 用例 | 实际验证 |
| --- | --- |
| `build_disabled_outputs_save_recall_full_compare` | 从 Factory 槽 38 工作态构建并保存到用户槽 255，记录 `author_name`/`author_id`/`tags` 改写，输出四行全为 0，无活动 MIDI Out，召回后完整比较通过 |
| `direct_save_full_recalled_protobuf_compare` | 从已保存槽 255 直接保存并召回，完整 protobuf 归一化后一致 |
| `restore_snapshot_from_saved_pointer` | 从槽 255 调用 `restore(snapshot_path)`，恢复原始指针、场景与完整 protobuf |
| `restore_snapshot_at_same_factory_pointer` | 已在 Factory 槽 38 且存在未保存编辑时恢复快照，通过召回存储 Factory 预设完成精确恢复 |
| `restore_working_explicit_factory_pointer` | 显式传入 Factory 指针恢复完整原始内容 |
| `restore_working_without_position_preserves_pointer` | 同 Factory 指针省略 position，召回存储预设并保持指针不变，恢复完整原始内容 |
| `restore_working_unsaved_factory_staging_name_only` | 源内容与存储 Factory 不同，走 `RecallPreset` staging；仅 `name` 变为空，其余完整内容、场景、指针均保持/验证 |
| `split_equal_endpoints_5_5_on_unused_row` | 空第三行写入 `(5,5)` split，所有输出仍为 0 |
| `exception_path_restores_original` | 模拟异常清理后仍恢复精确原始状态 |

最终独立重读核对：Factory 槽 38、场景 0、模式 1（可选模式 `[0,1,2]`）、完整 protobuf 哈希 `e4696b1d1d772cb6fc423f7b22367971c77cb2f04341aff0510926a9a6461a31`，全局 I/O/MIDI/tuner 未变；My Presets 除槽 255 外无变化，槽 255 名称精确为 `SDK Hardware Verify`、可写、输出关闭。

## 电源命令实测（2026-12-20）

在同一台 CorOS 4.2.0 设备上，通过直连 `ExtendedQuadCortex.power()` 发送 `GeneralSettings.power_option` 命令（Web 后端已断开，`power` 不在 `/api/sdk` 白名单）：

- `reboot`（值 1）：发送前当前预设为 `RHCP John Universal`（My Presets 位置 64，场景 0，`power_option=WAKE_UP`），已保存快照 `data/snapshots/power-test-before.json`。发送后 0.4 秒起的预设读取失败（6.4 秒超时），USB 枚举消失；约 87 秒后设备重新枚举，预设、位置、场景与 `power_option=WAKE_UP` 均与重启前一致。
- `shutdown`（值 0）：发送后预设读取同样失败，USB 消失，32 秒内未重新枚举，设备实际处于关机状态；重新开机需要按机身电源键。
- `standby`（值 2）：发送后 0.5 秒读回 `power_option=STANDBY`，USB 会话保持，`status()` 仍返回原预设 `RHCP John Universal` 与场景 0；随后主机写入 `WAKE_UP`（值 3，`qc.power("wake_up")`），0.5 秒后读回 `power_option=WAKE_UP`，预设、位置、场景不变。
- 冷开机（`shutdown` 后按机身电源键）：约 25 秒后 USB 重新枚举，连接与预设就绪还需约 10 秒；关机状态必须按机身电源键才能恢复。

## 实测修正

1. MIDI Out 的包装层曾把已编码字段再交给要求语义消息的后端，现已修正。回归测试补足消息格式检查。
2. `RecallPreset UNDO` 恢复工作 preset 时可能省略文件名等元数据。恢复现在优先召回同位置同名的文件并比较完整内容；若原快照有未保存改动，仍回退到完整快照恢复，不能用磁盘文件代替未保存编辑。恢复过程中一次确认回复丢失，另一次读取确认内容已恢复；最终完整一轮恢复正常。
3. CorOS 4.2.0 的保存 CREATE 回执时间戳与最终文件目录时间戳可相差约 450–500 ms。退出 Cortex Control 后仍可复现。原先仅靠时间戳严格相等会把已落盘保存报为失败。现在仅在同一次保存已收到回执、name/key 相同、目录时间戳不早于回执时，召回目标槽并比较**完整 preset protobuf**，随后重读目录确认其没有变化。没有重新发送保存。内容不同、目录较旧或保存回执缺失仍然报错。回归测试覆盖内容被改、旧时间戳和成功路径。
4. CorOS 4.2.0 从 Factory 指针保存工作 preset 到用户槽时，会把 `author_name`、`author_id` 改写为本地用户，并清空 `tags`。保存/构建的完整比较现在仅对“来源为完整 Factory 本地指针、召回目标为不同目录的完整非 Factory 本地用户指针、且只有上述三个字段按观察方向变化（非空作者字符串替换为非空字符串，非空 tags 清空）”这一窄情形放行；其余全部 protobuf 字段仍严格比较，并在保存/构建结果中记录 `allowed_metadata_changes`。非 Factory 来源或不符合观察形状的元数据改动仍拒绝。
5. `restore_working` 在同 Factory 指针下原先直接走 `RecallPreset` staging，导致未保存编辑场景恢复后名称丢失。现在先召回存储的 Factory 预设，完整 protobuf 精确等于源内容才接受；若源内容确为不同的未保存 Factory 内容，则在召回比较后改用 staging 保留该未保存源内容。
6. `RecallPreset` 对未保存 Factory 内容 staging 时无法保留 preset 名称：工作 preset 的 `name` 变为空，其余字段保持。验证只在该 Factory staging 路径归一化 `name`，日期、哈希及其余字段仍严格检查；保存恢复路径把该限制记录为 `staged_factory_name_lost`，文档与离线测试均已注明。

## 验证边界

本轮验证了 USB 控制与存储状态，没有通过音频回放或人工听音评价声音。未执行断电重启、固件更新、Cloud、整机备份恢复、Capture 训练、物理踏板校准、Tuner 配置写入、全局 I/O 增益/48V 改动。测试中没有真实外部 MIDI 接收设备，Preset MIDI Out 的成功仅指设备内配置回读，不证明外部设备收到了 MIDI 字节。

Capture/IR 加载和不同插件模型没有逐一在硬件上验证；多行构建的实测使用 Gain 模型。全局 tempo MODE 切换仍未实现。
