# Historical renders: `final/` is rev 2, not the final rev 3

This directory was captured on 2026-12-20 at 22:54 local time (14:54 UTC), **before** the rev 3 rebuild of slot 65 at 23:13 local time (15:13 UTC). Its JSON files are kept unchanged as historical evidence:

- `summary.json` — **rev 2** saved slot 65 (pre-rev-3 Lane Output trims). Its targets (`A -22.40` through `H -21.53`) and measured neck values belong to rev 2; `headroom_bridge_open_strum_max.A.peak = -6.87 dBFS` is the rev 2 scene A peak. It is **not** the rev 3 verification result.
- `stomp-summary.json` — scene A toggle measurements on that same rev 2 saved preset (3 s `BlackCat_neck_dyn_medium.wav`, baseline −24.96 LUFS).
- `wav/` — the rev 2 WAVs for the two JSON files above.

The rev 3 final verification is in [`../rev3-final/summary.json`](../rev3-final/summary.json) and `data/builds/mayer/final-report.md`: eight scenes on `BlackCat_neck_dyn_medium.wav` (5 s) plus scene A on `BlackCat_bridge_open_strum_max.wav` (5 s, peak −13.41 dBFS, 0 clipped). Rev 3 scene targets were derived from the rev 4-untrimmed three-clip offsets plus rev 3 trims; only the neck clip and scene A max-strum render were measured on the saved rev 3 preset. Under BS.1770 gating, a dB trim is only approximately linear in integrated LUFS.
