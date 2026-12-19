---
name: programmatic-video
description: "Makes videos and animated GIFs with code for data-driven or repeatable output - Remotion (React), Motion Canvas (TypeScript), Manim Community (Python), gifenc and ffmpeg for trimming, scaling, H.264 encoding, frame-rate conversion and palette GIFs; batch renders and personalised videos from CSV or JSON rows (bundle once, licence cost per render), and measured delivery checks with ffprobe and EBU R128 loudness. Use when the user wants product-update videos, animated charts, tutorials or social clips generated from data or templates, batch renders, needs to convert or encode video from scripts, or checks exported files against a spec. Not for filmed or hand-edited videos and platform specs (video-production) or web page animation (web-ui-components)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Rendering needs Node.js and a Remotion project; check_media.py needs ffmpeg and ffprobe on PATH."
---

# Programmatic video

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Use code when videos repeat (same template, new data) or must be reproducible. Filmed
edits and platform specs: `video-production`; web UI animation: `web-ui-components`.

## 1. Choosing a tool

| Tool | Language | Best for | Licence and status |
|---|---|---|---|
| [Remotion](https://github.com/remotion-dev/remotion) | React / TypeScript | Branded templates, data-driven clips | Free for individuals and companies of up to 3 people; 4+ need a Company License (see below). Agent skills: [remotion-dev/skills](https://github.com/remotion-dev/skills) |
| [Motion Canvas](https://github.com/motion-canvas/motion-canvas) | TypeScript | Explanations synced to voice-over | MIT; last stable v3.17.2 (2024-12), one alpha (2025-02): check activity before adopting; Revideo is a fork aimed at headless rendering |
| [Manim Community](https://github.com/ManimCommunity/manim) | Python | Maths and technical animation | MIT; needs ffmpeg; LaTeX only for `Tex`/`MathTex` (`Text` uses Pango) |
| [gifenc](https://github.com/mattdesl/gifenc) | JavaScript | Fast GIF encoding | Encoder only: you supply RGBA frames |
| ffmpeg | CLI | Convert, trim, scale, encode, GIFs | Used under the hood by most tools |

**Remotion licence cost** (remotion.dev/docs/license/pricing and /faq): freelancers or
agencies you bring in count toward the headcount. Company License options: *Automators*
for batch and automated rendering, $0.01 per render billed in 1,000-render steps with a
$100 monthly minimum; *Creators* for manual work, $25 per seat per month; Enterprise from
$500 per month. Remotion 5.0 makes telemetry required for Automators customers. Estimate
rows × re-renders × months before choosing Remotion for a batch product.
Last verified: 2026-12-17.

## 2. Remotion rules

`npx create-video@latest` → edit in `npx remotion studio` → render. The agent can write
components; these rules are what breaks renders:

* Animate only from `useCurrentFrame()` with `interpolate()`/`spring()`; CSS transitions,
  timers and `Math.random()` render differently per frame (use `random(seed)`).
* Load assets with `staticFile()`, `<Img>`, `<OffthreadVideo>`; wait for fonts and remote
  data with `delayRender()`/`continueRender()`. The default timeout is 30 s: on a timeout
  the row fails, which is better than a silent fallback font.
* Data-driven length: set `durationInFrames` (and size) from props with
  `calculateMetadata`, for example from the voice-over length; a fixed 150 frames cuts
  long rows.
* Rendering runs in headless Chromium: CSS and WebGL behave as in Chrome there.

## 3. Manim

```bash
manim -pql scene.py Growth          # quick low-quality preview
manim -qh scene.py Growth           # 1080p MP4 (add --format=gif for a GIF); 4K takes minutes per scene
```

## 4. ffmpeg and GIFs

```bash
ffmpeg -ss 00:00:05 -to 00:00:20 -i in.mp4 -c copy clip.mp4          # fast trim; cuts snap to keyframes
ffmpeg -i in.mp4 -vf "scale=1280:-2" small.mp4                        # scale, keep aspect, even height
ffmpeg -i in.mov -c:v libx264 -crf 20 -preset slow -pix_fmt yuv420p \
  -c:a aac -b:a 160k -movflags +faststart out.mp4                     # web-safe H.264 MP4
ffmpeg -i rec.mp4 -fps_mode cfr -r 30 -c:v libx264 -crf 18 -c:a aac cfr.mp4   # variable -> constant frame rate
ffmpeg -i in.mp4 -vf "fps=12,scale=640:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" out.gif
```

GIF has at most 256 colours per frame and no audio; above about 5-10 MB use MP4 or WebM
where the platform allows. gifenc: `quantize(data, 256)` → `applyPalette` → `writeFrame`
per RGBA frame, then `finish()`.

## 5. Batch rendering from data

1. One template with typed props (title, numbers, booleans, image URL, language).
2. Validate the sheet first; render the longest and shortest rows as samples; review.
3. Render the batch with [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/programmatic-video/scripts/render_batch.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/programmatic-video/scripts/render_batch.py): reads
   UTF-8/UTF-16/cp1252 CSV with comma, semicolon or tab, checks required columns, lengths
   in visible characters (after NFC), finite numbers and booleans, writes
   `data/<id>.json` (ids that differ only in case are duplicates), logs every row, keeps the
   full render output of a failed row in `out/<id>.log`, and exits 2 outside a Remotion project:

   ```bash
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/programmatic-video/scripts/render_batch.py rows.csv --composition Update --required title \
     --max-length title=40 --numeric value --boolean dark --dry-run       # validate only
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/programmatic-video/scripts/render_batch.py rows.csv --composition Update --project ../video \
     --required title --timeout 300 --render-arg=--crf=18                 # CLI render per row
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/programmatic-video/scripts/render_batch.py rows.csv --composition Update --only-failed render-log.csv
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/programmatic-video/scripts/render_batch.py rows.csv --composition Update \
     --emit-node-script ../video/render-dataset.mjs                        # bundle once (Node API)
   ```

   The CLI re-bundles the project for every row. Above a few dozen rows use
   `--emit-node-script`: it writes a script that calls `bundle()` once, then
   `selectComposition()` and `renderMedia()` per row. Write it into the project and run it
   there with `node`: imports resolve from the script's own folder (needs
   `@remotion/bundler` and `@remotion/renderer` at the same version as `remotion`).
   `--dry-run` and `--emit-node-script` log to `validate-log.csv`, renders to `render-log.csv`.
4. Render **one video at a time per machine**: `renderMedia` already uses all cores
   (Remotion's dataset-render guide advises against parallel renders on one machine).
   Scale out across machines or Remotion Lambda.
5. Pin fonts, package versions and seeds so re-renders match.

## 6. Delivery checks

Measure every output against the platform preset instead of eyeballing it:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/programmatic-video/scripts/check_media.py out/ --preset vertical --max-duration 180          # table
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/programmatic-video/scripts/check_media.py master.mp4 --preset web --format json > issues.json
```

[https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/programmatic-video/scripts/check_media.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/programmatic-video/scripts/check_media.py) uses ffprobe and the ffmpeg `ebur128`
filter: H.264, yuv420p, even dimensions, preset resolution, constant frame rate,
duration, AAC, file size, integrated loudness (default -15 ± 1 LUFS) and true peak
(≤ -1 dBTP); issues@1 JSON with stable `data.key`; exit 1 on any issue. Targets per
platform: `video-production`. Also spot-check rows against the source data.

## Limits

* `render_batch.py` drives the Remotion CLI or writes a Node script; it does not run
  Remotion Lambda, render in parallel or retry automatically.
* Remotion output is only as deterministic as the template: network fonts, remote
  images and browser APIs with time break repeatability.
* `check_media.py` measures specs, not quality: it cannot see bad framing, typos in the
  video or audio artefacts. A human reviews samples.
* Remotion licence prices and terms change; the figures above are dated.

## Pitfalls

* **Flicker or jumping elements.** CSS transitions or timers; animate from the frame.
* **Wrong font in some rows.** Font not loaded before the frame; use `delayRender`.
* **Row fails with "Could not find composition".** Wrong `--composition` id or
  `--project` folder; read `out/<id>.log`.
* **Player refuses the file.** Missing `-pix_fmt yuv420p` or an odd height.
* **`-c copy` trim starts on a frozen frame.** Cuts snap to keyframes; re-encode.
