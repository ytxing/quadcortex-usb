# Version scope and reference inventory

Recorded on 2026-12-20. This inventory covers the entire `quadcortex-control` skill. Source timestamps below retain their original UTC timezone. Local package versions describe this working checkout. Unreleased source changes also need review when package version numbers stay the same.

## Recorded components and sources

| Component or source | Recorded version or observation | Evidence and scope |
|---|---|---|
| Quad Cortex / CorOS | 4.2.0, protocol 4.2 | `docs/hardware-verification.md`, retained hardware reports and the connected-device reads during the 2026-12-20 web verification |
| Cortex Control | 4.2.0 | Local application identified itself as Quad Cortex Control v4.2.0 during the 2026-12-20 UI inspection |
| Local Python SDK | `quadcortex-usb` 0.1.0 | `pyproject.toml` and local `.venv` package metadata, with current working-tree extensions |
| USB/backend dependencies | `pyquadcortex` 0.40.0, `qc-mcp` 0.6.0 | Installed package metadata. `pyproject.toml` pins `qc-mcp` source revision `00132d284c34e5ef472a2559d7c14201005e9982` |
| User manual | Quad Cortex User Manual 4.2.0 | Archived `docs/quad-cortex-manual-4.2.0.md` and `.html` |
| Device ModelRepo cache | CorOS 4.2.0, schema 1, 651 models | `data/device-models.json`, `checked_at` 2026-12-19T19:32:04+00:00. Use a fresh live lookup for task-specific IDs and parameters |
| Published device-list cache | Schema 1, 703 records, latest listed CorOS 4.2.0 | `data/official-devices.json`, `checked_at` 2026-12-19T20:15:41+00:00. `latest_listed_coros` records the versions mentioned by catalog entries. The page has no recorded release version |
| Factory Library | Observed under CorOS 4.2.0, directory with 256 entries | Historical reference notes and directory cache. Raw exports supporting the structural survey are unavailable |
| User/imported presets, Captures and IRs | Per-file and per-device observations | `data/reference-presets/`, backups and the live directory. A shared library release version is unknown |
| Virtual Device Presets | CorOS 4.2.0 / protocol 4.2, two Factory entry loads checked on 2026-12-20 | `data/builds/virtual-device-preset-probe.json`. The reference records the tested models, entry IDs, restoration and remaining limits |
| Recording and rendering | `sounddevice` 0.5.6, NumPy 2.5.5, local `qc_record_di.py` and `qc_render.py` | 32 own-DI takes, 48 kHz / 24-bit mono, zero clipped samples, and the dated four-scene render matrix. Listening quality and full rendering workflow remain unverified |
| Web console | Local package 0.1.0, React 19.3.1, Mantine 9.9.1, Vite 8.4.4 | `web/package.json`, `web/pnpm-lock.yaml` and the production build. Browser demo and device reads verified on 2026-12-20. Hardware writes through the web interface remain unverified |

## Every skill reference and its evidence

| Reference | Version scope and evidence to revisit | Corresponding workspace material |
|---|---|---|
| `groundtruth.md` | CorOS 4.2.0 source hierarchy, source dates and evidence qualifications | Manual, catalog caches, retained device and hardware records |
| `api-reference.md` | Local SDK 0.1.0 with CorOS 4.2.0 / protocol 4.2, including working-tree API extensions | `docs/api-reference.md`, `qc_extended.py`, `qc_extended_build.py`, public package and CLI |
| `device-use-guide.md` | Manual 4.2.0 category/routing semantics, live model metadata and qualified Factory precedent | `docs/device-use-guide.md` |
| `factory-reference.md` | CorOS 4.2.0 historical Factory survey, with structural details awaiting fresh per-slot verification | `docs/factory-preset-reference.md`, directory cache and future retained exports |
| `bass-factory-reference.md` | Same Factory survey and evidence limits, applied to bass examples | `docs/bass-factory-reference.md` |
| `workflows.md` | CorOS 4.2.0 operating guidance derived from qualified Factory observations | SDK behavior, factory references and hardware verification records |
| `preset-reference.md` | Individual user/imported export provenance and compatibility, with release version unknown | `data/reference-presets/` and task-specific backups |
| `virtual-device-presets.md` | Manual 4.2.0 and the two-entry hardware probe dated 2026-12-20 | `data/builds/virtual-device-preset-probe.json`, module-preset SDK methods and Scene/Stomp checks |
| `own-di-recording.md` | Manual 4.2.0 USB channel meanings and dated live recording evidence | `docs/di-recording-plan.md`, `qc_record_di.py`, `qc_render.py`, current `data/di-own` index |
| `tone-tuning-evidence.md` | Dated own-DI render evidence 2026-12-20: preset loudness anchors (RHCP John Universal ≈ −26 LUFS; John Mayer plugin reference renders), John Mayer Universal slot 65 rev 3 balance targets/measurements (rev 3 measured neck and scene A strum; targets derived from rev 4 offsets), rev 2 scene-A toggle deltas, plugin preset library layout and Lane Output trims, evidence-first render selection rules with dominance/inheritance conditions | `docs/qc-tone-tuning-flow.md` (pointer), `data/builds/mayer/`, `data/renders-mayer/`, `tones/mayer-universal.json`, `tones/rhcp-john-universal.json` |
| `version-status.md` | This component and reference inventory, recorded 2026-12-20 | Skill entrypoint, all reference files, installed copies and matching documentation |


## Record review summary

The retained hardware records contain the 16-case acceptance run, an earlier failed/intermediate regression sequence, and the corrected 9-case regression run. Only the final 16/16 and 9/9 runs are current acceptance evidence. Earlier failures are retained as repair history. All final runs report exact restoration of preset content and pointer, scene and global state.

The own-DI index contains 32 takes across the recorded BlackCat pickup and technique combinations. The render matrix uses tones/di-render-4gain.json and records four scene roles without clipping. The matrix shows output order depends on pickup and playing dynamics, so scene trims are recipe-specific.

2026-12-20 John Mayer X / slot 65 session evidence added to `references/tone-tuning-evidence.md`: 21 plugin models and a 132-file read-only plugin preset survey (32 authored by John Mayer, 53 Neural DSP guitar presets, 47 artist presets; the directory itself lists 398 entries, of which only the surveyed subset is evidence); plugin presets carry per-preset row-2 `output_control` VOLUME trims (−8.0…+0.3 dB observed); John Mayer Universal at slot 65 (9B) rev 3 checked with own-DI renders — RHCP John Universal (slot 64) anchor ≈ −26 LUFS. Rev 3 scene targets clean −26.5 / edge −26.0 / leads −25.3 LUFS (mean −26.0, spread 1.2 LU). Rev 3 was then measured as a complete 8-scene × 3-clip matrix (`data/renders-mayer/rev3-full-matrix/summary.json`: 8 neck `dyn_medium` rows reused from `rev3-final` + 16 new bridge `dyn_medium` and neck `lead_bend_vibrato` renders, 5 s): 3-clip means A −26.60, B −26.52, C −26.58, D −25.48, E −25.34, F −25.33, G −25.26, H −26.41 LUFS; preset mean −25.94 LUFS, scene spread 1.34 LU, 0 clipped samples, max peak −14.06 dBFS across 24 renders; seven scenes within 0.10 LU of target, D 0.52 LU above its −26.0 target (rev 4-untrimmed + trim linear expectation −25.69). Scene A on bridge open-strum max measured peak −13.41 dBFS / 0 clipped; other scenes were not rendered on that clip in rev 3. Scene-A toggle deltas were measured on the rev 2 saved preset. Lane Output VOLUME scene-mode trims `-11.02/-15.62/-9.01/-15.43/-11.75/-14.36/-11.82/-9.80 dB` verified after save/recall and read back exactly in the rev3 full-matrix run; saved slot 65 restored to scene A with complete protobuf equality and no save. The review also recorded why the first pass over-rendered (196 renders, 6 builds) and adopted the evidence-first render policy: render by claim, reuse one render across metrics, conditional worst-case dominance, conditional source-parameter inheritance, cached anchors, delta re-tests, and freeze-before-calibrate. No firmware, manual, package or ModelRepo revision newer than the recorded CorOS 4.2.0 / SDK 0.1.0 inventory was observed.

The Virtual Device Preset evidence covers two Factory module loads and restoration. The web evidence covers simulated HTTP/browser behavior, production build and read-only device integration. It does not cover real-device writes through the browser.

The skill has been updated with these scopes. No firmware, manual, package or ModelRepo revision newer than the recorded CorOS 4.2.0 / SDK 0.1.0 inventory was observed in these records. Historical references to a numbered tone revision are descriptive archive names, not a second project version.

The review also includes `docs/function-coverage-4.2.0.md`, `docs/hardware-verification.md`, the archived manual, README web guidance and the relevant verification scripts. Historical results retain their original firmware and tested-operation scope. Broader compatibility requires corresponding evidence.

## Detecting updates and maintaining copies

During ordinary work, compare available device/app versions, package metadata, source revisions and reference/catalog metadata with the recorded values. For unversioned sources, use their recorded dates, provenance and actual content or behavior changes. A fresh fetch timestamp alone establishes a fetch date. An unavailable source leaves its current upstream status unknown.

On discovering an update or an older-device mismatch, tell the user which recorded value differs and ask whether to review and update the entire skill and its references. Include SDK, manual, model metadata, all preset references, performance controls, audio workflows, web behavior and verification coverage in that offer. Continue unaffected authorized work. Review approval authorizes the documentation review within the user's scope. Device writes and other consequential actions retain their existing authorization requirements.

After an approved review, record the versions actually checked and update affected instructions, examples and verification qualifications together. Keep the repository skill and the installed `~/.agents/skills/quadcortex-control/` and `~/.codex/skills/quadcortex-control/` copies synchronized. Update paired documentation for changed references. Preserve newer unrelated local edits when synchronizing.

