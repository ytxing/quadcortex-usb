# Plugin devices reference

> Source status recorded on 2026-12-21 in [the skill-wide version inventory](version-status.md). Apply its update reminder when a relevant source changes.

This reference covers the 12 Neural DSP plugins whose devices are published for Quad Cortex. It combines the official device list, the official plugin product pages, the manual, and the installed plugin models on the connected unit. Use it to build candidate lists and understand each plugin's official scope; use the live ModelRepo for exact model IDs and parameter metadata.

## Source layers

| Source | What it establishes | What it does not establish |
|---|---|---|
| Official device list `https://neuraldsp.com/device-list`, cached in `data/official-devices.json` | Published plugin device names, categories, required plugin, `added_in_coros`, and plugin page URL. Checked 2026-12-21: page returned 703 records with the same content hash as the 2026-12-19 cache; the **Plugin devices** section contains 150 records across 12 plugins | Numeric model IDs, runtime parameters, or whether a particular unit can currently load a device |
| Official plugin pages listed below, fetched 2026-12-21 | Official tagline, product positioning, and feature names. Pages state compatibility with Quad Cortex and Quad Cortex mini and direct the user to purchase a license and log in to their Neural DSP account on the device to unlock it | Exact device inventory on the unit, licenses actually held, or host-writable parameter values |
| Manual 4.2.0, section 07 Plugin Compatibility | License behavior: logging into the Neural DSP account verifies linked iLok licenses and unlocks plugin devices; one license can activate up to three Quad Cortex and three Quad Cortex mini units per account; unowned plugins remain locked in the Virtual Device List and cannot be loaded onto The Grid; plugin presets require a perpetual license | Which plugins a given account owns |
| Live ModelRepo (`data/device-models.json` cache, CorOS 4.2.0, 2026-12-19) | Models installed on the connected unit, including plugin models. The SDK describes the ModelRepo as listing every model installed on that unit, including purchased plugin models. The cache has 176 non-hidden plugin models across 12 `plugin_id` values (181 including hidden) | A license/unlocked flag; presence alone is not proof that a block loads |
| Live directory (`qc.list_directory(refresh=True)`, cached 2026-12-20) | Read-only plugin preset libraries under `/opt/neuraldsp/Plugins/<plugin name>/...` for all 12 plugins listed here | That every listed preset file was inspected |

## Candidate-list rule

Build candidate devices from the live ModelRepo, not from built-in Factory models alone. Include both:

- Factory models (`is_factory: true`), and
- the user's installed plugin models (`is_factory: false`; group by `plugin_id`, which may span more than one `sku`, and cross-check the plugin preset libraries under `/opt/neuraldsp/Plugins/<plugin>/...`).

The SDK defines `is_factory` as false for plugin content, so filtering on `is_factory` silently drops every plugin device. Search `DeviceCatalog.search()` or `qc-control models` by category/name, then read the live ModelRepo or cached `data/device-models.json` for numeric IDs and parameters. Because the cached catalog carries no license flag, verify actual loadability with a live readback/build; a plugin model that cannot be loaded may be unowned or locked.

Official plugin devices live in the **Plugins** category on the device, organized by plugin folder, and require the corresponding plugin license (device-list header: “To use these devices, a license for the corresponding plugin is required.”).

## Supported plugins at a glance

All 12 plugins are published in the official device list and all 12 plugin libraries appear in the connected unit's directory cache. “Models” counts non-hidden ModelRepo models on the cached unit. Official device counts and ModelRepo counts differ because the official list groups some variants (for example mono/stereo cab records) while the ModelRepo lists separate models; use the live ModelRepo for exact IDs.

| Official plugin (`required_plugin`) | Official page | Official tagline | CorOS since | Official plugin devices | ModelRepo models | Device categories (published) |
|---|---|---|---|---:|---:|---|
| Archetype: Cory Wong X | https://neuraldsp.com/plugins/archetype-cory-wong | “Designed to offer a wide variety of options for players in search of the perfect clean and edge-of-break-up tones.” | 3.2.0 | 15 | 18 | Compressor, Delay, Filter, Guitar amps, Guitar cabinets, Guitar overdrive, Modulation, Reverb, Wah |
| Archetype: Gojira X | https://neuraldsp.com/plugins/archetype-gojira | “Packed with all the coveted tones by one of metal’s most crushing guitarists - Gojira’s Joe Duplantier.” | 3.0.0 | 15 | 18 | Delay, Guitar amps, Guitar cabinets, Guitar overdrive, Modulation, Pitch, Reverb |
| Archetype: John Mayer X | https://neuraldsp.com/plugins/archetype-john-mayer | “John Mayer’s iconic tone, in one definitive plugin.” | 4.1.0 | 18 | 21 | Compressor, Delay, Filter, Guitar amps, Guitar cabinets, Guitar overdrive, Modulation, Reverb |
| Archetype: Misha Mansoor X | https://neuraldsp.com/plugins/archetype-misha-mansoor | “The ultimate toolkit for modern metal guitar, as innovative and uncompromising as Misha himself.” | 4.1.0 | 16 | 19 | Compressor, Delay, Guitar amps, Guitar cabinets, Guitar overdrive, Modulation, Pitch, Reverb |
| Archetype: Nolly X | https://neuraldsp.com/plugins/archetype-nolly | “The purest distillation of Nolly’s custom-modded guitar amp collection, captured with 100% accuracy.” | 3.2.0 | 15 | 19 | Compressor, Delay, EQ, Guitar amps, Guitar cabinets, Guitar overdrive, Reverb |
| Archetype: Petrucci X | https://neuraldsp.com/plugins/archetype-petrucci | “Classy and remarkable, just like the man himself.” | 4.1.0 | 16 | 17 | Compressor, Delay, Guitar amps, Guitar cabinets, Guitar overdrive, Modulation, Reverb, Utility, Wah |
| Archetype: Plini X | https://neuraldsp.com/plugins/archetype-plini | “A truly versatile plugin, elegantly developed with the artist who inspired it.” | 3.0.0 | 11 | 12 | Compressor, Delay, Guitar amps, Guitar cabinets, Guitar overdrive, Modulation, Pitch, Reverb |
| Archetype: Rabea X | https://neuraldsp.com/plugins/archetype-rabea | “Bringing world-class synth sounds to the modern guitarist.” | 4.1.0 | 12 | 15 | Compressor, Delay, Guitar amps, Guitar cabinets, Guitar overdrive, Pitch, Reverb |
| Archetype: Tim Henson X | https://neuraldsp.com/plugins/archetype-tim-henson | “As Tim eloquently put it: this one f**ks.” | 4.1.0 | 15 | 17 | Compressor, Delay, Guitar amps, Guitar cabinets, Guitar overdrive, Modulation, Reverb |
| Fortin Nameless Suite X | https://neuraldsp.com/plugins/fortin-nameless-suite | “Precisely engineered brutality. A legendary amplifier replicated in a beautiful plugin.” | 3.1.0 | 7 | 8 | Delay, Guitar amps, Guitar cabinets, Guitar overdrive, Reverb, Utility |
| Parallax X | https://neuraldsp.com/plugins/parallax | “Everything you need to design the ultimate bass tone.” | 3.2.0 | 2 | 3 | Bass cabinets, Bass overdrive |
| Soldano SLO-100 X | https://neuraldsp.com/plugins/soldano-slo-100 | “The legendary amplifier that originated American high-gain tone.” | 3.1.0 | 8 | 9 | Compressor, Delay, Guitar amps, Guitar cabinets, Guitar overdrive, Modulation, Reverb |

## Official plugin descriptions and published device inventory

Each entry summarizes the official plugin page (fetched 2026-12-21) and lists the plugin devices published in the official device list. Summaries are paraphrases; the quoted tagline is the official page's own wording. Model names below are the official published names; the live ModelRepo may use different names or IDs (for example `John Mayer Halfman OD` vs. published `Halfman OD`).

### Archetype: Cory Wong X

- Official page: https://neuraldsp.com/plugins/archetype-cory-wong
- Tagline: “Designed to offer a wide variety of options for players in search of the perfect clean and edge-of-break-up tones.”
- Official summary: clean and edge-of-breakup focus; includes wah, envelope filter, compressor, boost, overdrive, three amps (D.I. Funk Console, The Clean Machine, The Amp Snob), cabsim with IRs and six virtual microphones plus room reverb, modulation, delay, and the Wash/Wash Shimmer reverbs.
- Connected unit: plugin_id `9`, plugin library `/opt/neuraldsp/Plugins/Archetype: Cory Wong X/...` present; 18 non-hidden ModelRepo models.

Published plugin devices: 15 records, added in CorOS 3.2.0.

- **Compressor:** Cory Wong The 4th Position Compressor
- **Delay:** Cory Wong Delay-y-y
- **Filter:** Cory Wong The Postal Service
- **Guitar amps:** Cory Wong D.I. Funk Console; Cory Wong The Amp Snob; Cory Wong The Clean Machine
- **Guitar cabinets:** Cory Wong Cab 1 (M) & (ST); Cory Wong Cab 2 (M) & (ST); Cory Wong Cab 3 (M) & (ST)
- **Guitar overdrive:** Cory Wong The Big Rig Overdrive; Cory Wong The Tuber
- **Modulation:** Cory Wong The 80s
- **Reverb:** Cory Wong The Wash; Cory Wong The Wash Shimmer
- **Wah:** Cory Wong Wah

### Archetype: Gojira X

- Official page: https://neuraldsp.com/plugins/archetype-gojira
- Tagline: “Packed with all the coveted tones by one of metal’s most crushing guitarists - Gojira’s Joe Duplantier.”
- Official summary: Gojira tones spanning clean to extreme high gain; pitch effects WOW (MIDI-programmable pitch shifter, three modes) and OCT (polyphonic octaver with -1 and -2 octaves); OD, DRT distortion, PHSR phaser and CHR chorus; Clean, Rust and Hot amps with per-amp 9-band graphic EQ; cabsim with Nolly IRs and six microphones; delay and reverb including shimmer.
- Connected unit: plugin_id `10`, plugin library `/opt/neuraldsp/Plugins/Archetype: Gojira X/...` present; 18 non-hidden ModelRepo models.

Published plugin devices: 15 records, added in CorOS 3.0.0.

- **Delay:** Gojira DLY (ST)
- **Guitar amps:** Gojira CLN; Gojira HOT; Gojira RST
- **Guitar cabinets:** Gojira Cab 1 (M) & (ST); Gojira Cab 2 (M) & (ST); Gojira Cab 3 (M) & (ST)
- **Guitar overdrive:** Gojira DRT; Gojira OD
- **Modulation:** Gojira CHR; Gojira PHSR
- **Pitch:** Gojira OCT; Gojira WOW
- **Reverb:** Gojira REV; Gojira REV Shimmer

### Archetype: John Mayer X

- Official page: https://neuraldsp.com/plugins/archetype-john-mayer
- Tagline: “John Mayer’s iconic tone, in one definitive plugin.”
- Official summary: amps Smooth Operator, Headroom Hero, Signature 83 and Three-In-One (three amplifiers routed in parallel); pre effects Justa Boost, Antelope Filter, Halfman OD, Tealbreaker and Millipede Delay; Gravity Tank (spring reverb plus harmonic tremolo), Spring Reverb, Harmonic Tremolo; cabinet section with studio IRs and IR loader; post effects Dream Delay and Studio Verb (Concert Hall/Plate); 4-band semi-parametric EQ and compressor.
- Connected unit: plugin_id `21`, plugin library `/opt/neuraldsp/Plugins/Archetype: John Mayer X/...` present; 21 non-hidden ModelRepo models. See also `tone-tuning-evidence.md` for the surveyed plugin preset library and measured references.

Published plugin devices: 18 records, added in CorOS 4.1.0.

- **Compressor:** Compressor
- **Delay:** Dream Delay (ST); Millipede Delay
- **Filter:** Antelope Filter
- **Guitar amps:** Headroom Hero; Signature 83; Smooth Operator; Three-In-One
- **Guitar cabinets:** Headroom Hero Cab; Signature 83 Cab; Smooth Operator Cab
- **Guitar overdrive:** Halfman OD; Justa Boost; Tealbreaker
- **Modulation:** Harmonic Tremolo
- **Reverb:** Spring Reverb; Studio Verb Hall; Studio Verb Plate

### Archetype: Misha Mansoor X

- Official page: https://neuraldsp.com/plugins/archetype-misha-mansoor
- Tagline: “The ultimate toolkit for modern metal guitar, as innovative and uncompromising as Misha himself.”
- Official summary: modern metal toolkit with experimental effects: Laser (ring modulator/pitch shifter textures, 19 presets, Pedal and Envelope modes), Glitch (granular pedal, four modes, tempo sync, Chaos macro); Horizon Devices Compressor, Tape Echo, Dual Octaver, Horizon Devices Precision Drive, Chaos; Clean, Rhythm and Lead amps; cabsim with room mics and EQ; Modulator, Stereo Delay, Reverb and Reverb Shimmer; global lock, transpose and doubler.
- Connected unit: plugin_id `20`, plugin library `/opt/neuraldsp/Plugins/Archetype: Misha Mansoor X/...` present; 19 non-hidden ModelRepo models.

Published plugin devices: 16 records, added in CorOS 4.1.0.

- **Compressor:** Horizon Devices® Compressor™
- **Delay:** Stereo Delay; Tape Echo
- **Guitar amps:** Clean Amp; Lead Amp; Rhythm Amp
- **Guitar cabinets:** Cab 1; Cab 2; Cab 3
- **Guitar overdrive:** Chaos; Horizon Devices® Precision Drive™
- **Modulation:** Modulator
- **Pitch:** Dual Octaver; Laser
- **Reverb:** Reverb; Reverb Shimmer

### Archetype: Nolly X

- Official page: https://neuraldsp.com/plugins/archetype-nolly
- Tagline: “The purest distillation of Nolly’s custom-modded guitar amp collection, captured with 100% accuracy.”
- Official summary: four modified tube amps (Clean, Crunch, Rhythm, Lead); two overdrive/booster pedals, compressor and pre delay; cabsim with Nolly IRs (640 IRs cited on the page) and four new speaker options; Graphic-9 EQ; delay and reverb.
- Connected unit: plugin_id `5`, plugin library `/opt/neuraldsp/Plugins/Archetype: Nolly X/...` present; 19 non-hidden ModelRepo models.

Published plugin devices: 15 records, added in CorOS 3.2.0.

- **Compressor:** Nolly Compressor
- **Delay:** Nolly Delay-1 (M); Nolly Delay-2
- **EQ:** Nolly Graphic-9
- **Guitar amps:** Nolly Clean; Nolly Crunch; Nolly Lead; Nolly Rhythm
- **Guitar cabinets:** Nolly Cab 1 (M) & (ST); Nolly Cab 2 (M) & (ST); Nolly Cab 3 (M) & (ST); Nolly Cab 4 (M) & (ST)
- **Guitar overdrive:** Nolly Overdrive-1; Nolly Overdrive-2
- **Reverb:** Nolly Reverb

### Archetype: Petrucci X

- Official page: https://neuraldsp.com/plugins/archetype-petrucci
- Tagline: “Classy and remarkable, just like the man himself.”
- Official summary: wah and compressor; overdrive, phaser/vibe, chorus and flanger; four amps (Piezo for piezo/acoustic-style tones, Clean, Rhythm, Lead); cabsim with room mics and IR loader; 4-band semi-parametric EQ with HPF/LPF; Volume utility; delay and reverb including Reverb Shimmer.
- Connected unit: plugin_id `13`, plugin library `/opt/neuraldsp/Plugins/Archetype: Petrucci X/...` present; 17 non-hidden ModelRepo models.

Published plugin devices: 16 records, added in CorOS 4.1.0.

- **Compressor:** Compressor
- **Delay:** Delay
- **Guitar amps:** Clean; Lead; Piezo; Rhythm
- **Guitar cabinets:** Cab
- **Guitar overdrive:** Overdrive
- **Modulation:** Chorus 1; Chorus 2; Flanger; Phaser
- **Reverb:** Reverb; Reverb Shimmer
- **Utility:** Volume
- **Wah:** Wah

### Archetype: Plini X

- Official page: https://neuraldsp.com/plugins/archetype-plini
- Tagline: “A truly versatile plugin, elegantly developed with the artist who inspired it.”
- Official summary: versatile progressive/fusion/metal voicings; Clean, Crunch and Lead amps; bus-style compressor, octaver, drive/boost with fuzz switch, pre delay and stereo delay, chorus, reverb; cabsim with IRs, six virtual microphones and IR loader.
- Connected unit: plugin_id `3`, plugin library `/opt/neuraldsp/Plugins/Archetype: Plini X/...` present; 12 non-hidden ModelRepo models.

Published plugin devices: 11 records, added in CorOS 3.0.0.

- **Compressor:** Plini Comp
- **Delay:** Plini Delay (ST); Plini Pre Delay (M)
- **Guitar amps:** Plini Clean; Plini Crunch; Plini Lead
- **Guitar cabinets:** Plini Cab (M) & (ST)
- **Guitar overdrive:** Plini Drive
- **Modulation:** Plini Chorus
- **Pitch:** Plini Octaver
- **Reverb:** Plini Reverb

### Archetype: Rabea X

- Official page: https://neuraldsp.com/plugins/archetype-rabea
- Tagline: “Bringing world-class synth sounds to the modern guitarist.”
- Official summary: Overlord subtractive monosynth with guitar tracking, dual oscillators, ladder-style filter, arpeggiator, Pre/Post placement, noise options and Glide; dual compressor, octaver, fuzz and overdrive; Clean, Crunch and Lead amps; cabsim with room mics and EQ; Atlas Delay and Aeons Reverb.
- Connected unit: plugin_id `15` (ModelRepo splits its 15 non-hidden models across `sku` `32` and `30`), plugin library `/opt/neuraldsp/Plugins/Archetype: Rabea X/...` present.

Published plugin devices: 12 records, added in CorOS 4.1.0.

- **Compressor:** Twin Blade Dual Compressor
- **Delay:** Atlas Delay
- **Guitar amps:** Clean Amp; Crunch Amp; Lead Amp
- **Guitar cabinets:** Cab 1; Cab 2; Cab 3
- **Guitar overdrive:** Colossus Fuzz; Paragon Overdrive
- **Pitch:** Chaos Bed Octaver
- **Reverb:** Aeons Reverb

### Archetype: Tim Henson X

- Official page: https://neuraldsp.com/plugins/archetype-tim-henson
- Tagline: “As Tim eloquently put it: this one f**ks.”
- Official summary: Multivoicer adding up to four pitch-shifted voices with a voicing library (root, modes, chords, harmonization/arpeggiation) and MIDI mode; boost, compressor and overdrive; Acoustic, Crunch Ch1/Ch2 and Lead amps; cabsim with room mics and EQ; chorus, three delays, reverb and Reverb Shimmer.
- Connected unit: plugin_id `12`, plugin library `/opt/neuraldsp/Plugins/Archetype: Tim Henson X/...` present; 17 non-hidden ModelRepo models.

Published plugin devices: 15 records, added in CorOS 4.1.0.

- **Compressor:** Compressor
- **Delay:** Diffusion Delay; Modern Delay; Vintage Digital Delay
- **Guitar amps:** Acoustic Amp; Crunch Amp Ch1; Crunch Amp Ch2; Lead Amp
- **Guitar cabinets:** Cab 1; Cab 2
- **Guitar overdrive:** Boost; Overdrive
- **Modulation:** Chorus
- **Reverb:** Reverb; Reverb Shimmer

### Fortin Nameless Suite X

- Official page: https://neuraldsp.com/plugins/fortin-nameless-suite
- Tagline: “Precisely engineered brutality. A legendary amplifier replicated in a beautiful plugin.”
- Official summary: Fortin Nameless single-channel high-gain amplifier; Nameless Zuul noise gate, Nameless Hexdrive and Nameless Grind; cabsim with IRs, six microphones and IR loader; 9-band graphic EQ with HPF/LPF; delay and reverb; transpose and doubler.
- Connected unit: plugin_id `1`, plugin library `/opt/neuraldsp/Plugins/Fortin Nameless Suite X/...` present; 8 non-hidden ModelRepo models.

Published plugin devices: 7 records, added in CorOS 3.1.0.

- **Delay:** Nameless Delay
- **Guitar amps:** Fortin® Nameless
- **Guitar cabinets:** Nameless Cab (M) & (S)
- **Guitar overdrive:** Nameless Grind; Nameless Hexdrive
- **Reverb:** Nameless Reverb
- **Utility:** Nameless Zuul

### Parallax X

- Official page: https://neuraldsp.com/plugins/parallax
- Tagline: “Everything you need to design the ultimate bass tone.”
- Official summary: bass parallel processing in one plugin: low-band compression, separate mid and high distortion, six-band graphic EQ, cabsim with six virtual microphones, transpose; designed so low end stays clean while mid/high bands carry distortion.
- Connected unit: plugin_id `4`, plugin library `/opt/neuraldsp/Plugins/Parallax X/...` present; 3 non-hidden ModelRepo models.

Published plugin devices: 2 records, added in CorOS 3.2.0.

- **Bass cabinets:** Parallax Cab (M) & (ST)
- **Bass overdrive:** Parallax

### Soldano SLO-100 X

- Official page: https://neuraldsp.com/plugins/soldano-slo-100
- Tagline: “The legendary amplifier that originated American high-gain tone.”
- Official summary: Soldano SLO-100 amplifier model; companion compressor, boost (OD1), overdrive (OD2) and vintage chorus algorithms; 9-band graphic EQ with HPF/LPF; cabsim with Nolly IRs, six microphones and IR loader; delay and reverb; transpose and doubler.
- Connected unit: plugin_id `11`, plugin library `/opt/neuraldsp/Plugins/Soldano SLO-100 X/...` present; 9 non-hidden ModelRepo models.

Published plugin devices: 8 records, added in CorOS 3.1.0.

- **Compressor:** SLO-100 Compressor
- **Delay:** SLO-100 Delay
- **Guitar amps:** Soldano® SLO-100®
- **Guitar cabinets:** SLO-100 Cab (M) & (ST)
- **Guitar overdrive:** SLO-100 Overdrive-1; SLO-100 Overdrive-2
- **Modulation:** SLO-100 Chorus
- **Reverb:** SLO-100 Reverb

## Using plugin devices in a task

- Search both official names and live ModelRepo names: published names such as `Halfman OD` may appear as `John Mayer Halfman OD` in the ModelRepo. Resolve the live numeric ID from the ModelRepo when a name is ambiguous.
- Inspect a plugin model's live parameter metadata; do not carry over settings from the desktop plugin or assume the device block exposes the same control surface.
- Plugin preset libraries under `/opt/neuraldsp/Plugins/<plugin>/...` are read-only precedent (see `tone-tuning-evidence.md` and `api-reference.md` for staging keys); they do not replace live model metadata.
- For plugin models, Virtual Device Presets currently return only a single `Neural DSP® Default` entry (observed for Archetype: John Mayer X; check one representative model before iterating).
- A plugin device published in the official list or present in the cached ModelRepo still needs a live readback/build check before claiming it works on the connected unit; the cached data has no license state.
