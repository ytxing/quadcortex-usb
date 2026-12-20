# 自己的吉他 DI 基准素材：录音计划

> Version scope and source status were recorded on 2026-12-20 in [the skill-wide version inventory](../skills/quadcortex-control/references/version-status.md). Apply its update reminder when a relevant version or source changes.

目的：用自己的吉他、自己的弹奏手法录一组干声（DI），以后调音色时逐项回放对比，让每个调整都有听感依据，而不是凭印象。

使用前提：每次调音色或对比音色前，先问清用户用的是哪把琴，并核对 `rig.json` 和 `data/di-own/analysis.json`；没有记录在案（没录过 DI）的琴，先说明情况并询问是否要补录一组 DI 校准素材。

## 信号路径

- Quad Cortex USB 声卡把模拟 **INPUT 1** 以 **Dry Input 1**（USB 捕获通道 1）送到电脑，不经过当前预设的模块，和加载什么音色无关。
- 电脑端用 WASAPI 设备 `Quad Cortex (1+2)` 的通道 1 录制：48 kHz / 24-bit / 单声道 WAV，与 `data/tone3000-di` 同格式。
- 录音保存在 `data/di-own/wav/`，索引在 `data/di-own/manifest.json` 和 `data/di-own/analysis.json`。
- 已实测确认干湿分离：同一时刻抓 USB 1/2 和 USB 3/4（当前预设处理后的湿声），湿声峰值 -12.9 dBFS、crest 12.8 dB、500 Hz–2 kHz 仅占 6.5%；1/2 峰值 -19.0 dBFS、crest 16.6 dB、500 Hz–2 kHz 占 34.1%，是未处理的原始信号。
- 吉他插 INPUT 1 后无需改 Quad Cortex 的任何预设或全局设置。

## 录音前固定条件

1. 吉他直插 INPUT 1，线材、音量/音色旋钮位置记下来，整组素材期间不改。
2. 不加任何效果器、降噪、限制器；不要在电脑端做增益或归一化，保留真实输入电平。
3. 输入电平调到：正常偏重弹奏时峰值在 **-12 到 -6 dBFS**，任何段落都不削波（录音脚本会给出峰值并检测削波）。
4. 每次录音脚本先给 5 秒试弹电平表，再 3 秒倒数开始；中途按 Enter 可提前结束。
5. DI 取自模块链之前，不受当前预设里的噪声门、EQ 等影响；但 Windows 声音设置里该输入设备若开了"音频增强"，需要在系统里关掉。

## 弹奏手法清单（每项约 10–15 秒）

| id | 手法 | 怎么弹 | 用来判断的音色维度 |
|---|---|---|---|
| `sustain_decay` | 单音长音自然衰减 | 中力度拨一个单音，之后不再碰弦，等声音完全消失 | 噪声门 THRESHOLD / RELEASE、延音、压缩、Mixer/延迟/混响尾音 |
| `dyn_soft` | 单音短句 轻力度 | 一句 3–5 个音的单音短句，轻拨 | 低力度下的清音细节、拾音器动态、底噪 |
| `dyn_medium` | 同一短句 中力度 | 同一句，正常演奏力度 | 基准响度；和轻/重力度比较确定输入增益与压缩量 |
| `dyn_hard` | 同一短句 重力度 | 同一句，明显更重地拨弦 | 过载边界、前级余量、失真是否糊 |
| `clean_arpeggio` | 清音分解和弦 | 分解和弦或轻拨琶音，每个音听清 | 清音清晰度、中高频、合唱/延迟/混响的叠加 |
| `open_chords_strum` | 开放和弦扫弦 | 几个开放和弦上下扫，力度有强有弱 | 复音输入下的中频拥挤、低频浑浊、破音表现 |
| `power_chords` | 强力和弦 | 2–3 个低把位强力和弦，中重力度完整拨弦 | 低频紧实度、箱体与低频切点、过载/前级特性 |
| `palm_mute_chug` | 掌根闷音节奏 | 八分或十六分闷音节奏 | 噪声门开关速度、闷音的低频控制、瞬态紧实感 |
| `lead_bend_vibrato` | 主音推弦 + 揉弦 | 带半音/全音推弦的短句，长音加揉弦 | 主音中频、延音、压缩、失真下的高频毛刺 |
| `legato_run` | 击勾弦连奏 | 击弦/勾弦跑句，不用拨片逐个弹 | 压缩起音、连奏清晰度、增益动态 |
| `harmonics` | 泛音 | 自然泛音（12/7/5 品）和人工泛音各几个 | 高频延展、失真下泛音、压缩/激励 |
| `funk_staccato` | 短促切音 / 断奏 | 十六分短促切音，音间有干净停顿 | 噪声门、起音瞬态、清音/轻过载颗粒感 |

## 吉他 / 拾音器覆盖

`rig.json` 当前的两把琴：

- **BlackCat**（Telecaster）：`neck` = Lace Sensor Blue 单线圈；`bridge` = Lace Sensor Dually Red/Red 双线圈，可切单，切单档记为 `bridge_split`。
- **Fender Stratocaster**：拾音器规格未记录，按实际档位命名（如 `neck`、`neck_middle`、`middle`、`bridge_middle`、`bridge`）。

建议：每把琴至少录 **bridge 和 neck** 两个位置的完整 12 项；时间有限时 `sustain_decay`、`dyn_*`、`palm_mute_chug`、`lead_bend_vibrato`、`harmonics` 这几项对音色判断最关键，优先录。文件名自动为 `<吉他>_<拾音器>_<手法>.wav`。

额外参考素材用自定义文件名 + `--notes` 记录状态，例如音量旋钮参考 `BlackCat_bridge_vol8_dyn_medium.wav`、`BlackCat_neck_vol6_dyn_medium.wav`，满力度空弦扫弦 `BlackCat_bridge_open_strum_max.wav`。拾音器档位、切单、音量旋钮软件读不到，每次录音前要由人确认；电平与同档位历史录音明显矛盾时，先怀疑档位没切对并重录。

## 命令

```powershell
# 0. 带提示音的逐条录音（推荐；监听里三声短音 + 一声长音后开始弹，自动裁剪静音）
.\.venv\Scripts\python qc_record_di.py --cue --technique dyn_soft --guitar BlackCat --pickup neck
# 自定义参考条（音量旋钮 / 切单 / 一次扫弦测试）
.\.venv\Scripts\python qc_record_di.py --cue --name BlackCat_bridge_vol8_dyn_medium --guitar BlackCat --pickup bridge --notes "音量旋钮 8；dyn_medium 同句" --seconds 10

# 1. 键盘引导式录一整组（根据提示弹奏；s 跳过，q 退出，r 重录）
.\.venv\Scripts\python qc_record_di.py --session --guitar BlackCat --pickup neck

# 2. 换拾音器 / 换琴继续
.\.venv\Scripts\python qc_record_di.py --session --guitar BlackCat --pickup bridge
.\.venv\Scripts\python qc_record_di.py --session --guitar Strat --pickup neck_middle

# 3. 只补录指定手法；已存在的自动跳过
.\.venv\Scripts\python qc_record_di.py --session --guitar BlackCat --pickup neck --only palm_mute_chug,harmonics --skip-existing

# 4. 查看已录素材和电平
.\.venv\Scripts\python qc_record_di.py --list-takes

# 5. 单条自由录音（20 秒上限，0 表示按 Enter 结束）
.\.venv\Scripts\python qc_record_di.py --name my_riff --guitar BlackCat --pickup neck --notes "E5 riff"
```

带提示音模式：`--cue` 通过 Quad Cortex USB 1/2 回放（监听输出）响三声 880 Hz 短音、间隔 1 秒，第四声 1320 Hz 长音即开始；提示音不会串进 DI（实测提示音期间 DI 仍在约 -85 dBFS 底噪）。录完按 20 ms RMS 窗自动裁掉前导/尾部静音（保留衰减尾音到 -68 dBFS）；无信号（最响窗口低于 -55 dBFS）不保存。

## 后续怎么用

- 用调好的音色配方回放自己的 DI，对比修改前后（复用 `qc_render.py` 的 USB 5/6 回环渲染）：

```powershell
.\.venv\Scripts\python qc_render.py --recipe tones/cant-stop-blackcat.json --di-dir data/di-own --clips BlackCat_neck_palm_mute_chug.wav --seconds 10 --out data/renders-own
```

- 同一段 DI 分别渲染两版配方，比较 `summary.json` 里的 peak / rms / crest / 频段占比，再结合听感判断改动是否有效。
- 注意 `--restore` 要传当前加载的槽位（默认 `5G` 不通用），渲染后 `qc_render.py` 会把预设恢复到默认场景而不是原来的场景，需要用 `qc.switch_scene()` 切回；含箱体运行时参数（如 cab 的 `HPF`/`LPF`/`OUTPUT VOLUME`）的配方无法被 `qc_render.py` 的简易构建器加载。
- 增益档位测试配方 `tones/di-render-4gain.json`（A 清音 / B Edge / C DS-1 失真 / D Big Fuzz，E–H 重复做可重复性对照；提亮并把各档输出按使用角色设定：清音基准，Edge 略抬，失真高于清音，Fuzz 主音最响，不做响度拉平）。2026-12-20 实测结果在 `data/renders-own-matrix/summary-v4.json`：`BlackCat_bridge_dyn_medium.wav` 四档 RMS -33.25 / -31.55 / -30.49 / -28.04 dBFS，crest 17.1 / 13.5 / 13.9 / 13.1 dB，频谱重心 820 / 795 / 1577 / 1530 Hz，2–8 kHz 占比 8.0 / 10.8 / 37.9 / 39.7%，全部零削波。固定输出微调不能在所有拾音器/输入电平下给出同一套档位差：琴颈中力度时 Fuzz 比清音高 10.3 dB，满力度空弦扫弦时清音反比各失真档高 1.8–2.9 dB。
- 为保持比较公平：比较不同配方时用同一条 DI、同样时长；比较不同拾音器时看 `analysis.json` 里各自的 `active_rms_dbfs` 和峰值，必要时按 RMS 对齐再听。

## 块级增益与切换一致性（2026-12-20 补充）

调音色时先把每个单块（压缩、Capture、Fuzz、Chorus、Delay、Room、EQ）自身的增益/输出/混合调到合理位置，使它在同一场景里被 Stomp 开关打开或关闭时，整体响度变化尽量小（能做到时约 ≤1 LU）；不要靠各场景的最终 Graphic-9 OUTPUT 或总音量去掩盖某个单块过响或过弱。若调整该单块输出会让音色变差（例如 Capture VOLUME 改变后级功放驱动量、Fuzz 输出改变失真度），就把电平修正放到下一个中性环节（线性箱体前的功放 OUTPUT 等），并保持最终输出 trim 尽量平直。每个 Stomp 可切换的块都要用 own-DI 做 on/off 渲染对比（LUFS、有效 RMS，必要时看 centroid 与频段）。
