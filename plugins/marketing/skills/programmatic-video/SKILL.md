---
name: programmatic-video
description: "Makes videos and animated GIFs with code for data-driven or repeatable output - Remotion (React), Motion Canvas (TypeScript), Manim Community (Python), gifenc for fast GIF encoding and ffmpeg for trimming, scaling, H.264 encoding and palette GIFs, with a tool comparison, minimal Remotion and Manim workflows, templating one video per data row from JSON or CSV, rendering at scale, and quality checks. Use when the user wants product-update videos, animated charts, tutorials or social clips generated from data or templates, or needs to convert and encode video from scripts. Not for filmed or hand-edited videos (video-production) or web page animation (web-ui-components)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Rendering needs Node.js and a Remotion project (npx remotion)."
---

# Programmatic video

Use code when videos repeat (same template, new data) or must be reproducible. Filmed edits:
`video-production`; web UI animation (Motion, anime.js, Lottie): `web-ui-components`.

## 1. Choosing a tool

| Tool | Language | Best for | Output | Notes |
|---|---|---|---|---|
| [Remotion](https://github.com/remotion-dev/remotion) | React / TypeScript | Branded templates, data-driven social clips, product updates | MP4, WebM, GIF, stills | Agent skills: [remotion-dev/skills](https://github.com/remotion-dev/skills). Free for individuals and for companies with up to 3 people; companies with 4 or more need a Company License; freelancers or agencies you bring in count toward the headcount. Batch rendering falls under "Automators" (billed per render, monthly minimum): see section 5 |
| [Motion Canvas](https://github.com/motion-canvas/motion-canvas) | TypeScript | Animated explanations, diagrams synced to voice-over | Image sequence, video via exporter | Generator-based timeline, live editor |
| [Manim Community](https://github.com/ManimCommunity/manim) | Python | Maths and technical animations, equations, graphs | MP4, GIF, PNG | Needs ffmpeg; LaTeX for equations |
| [gifenc](https://github.com/mattdesl/gifenc) | JavaScript | Fast GIF encoding in browser or Node | GIF | Encoder only: you supply RGBA frames |
| ffmpeg | CLI | Convert, trim, scale, encode, GIFs | Any | Used under the hood by most tools |

## 2. Remotion workflow

`npx create-video@latest` → edit in `npx remotion studio` → render from the CLI.

```tsx
// src/Root.tsx  (registered in src/index.ts with registerRoot(Root))
import {Composition} from 'remotion';
import {Update} from './Update';
export const Root = () => (
  <Composition id="Update" component={Update} durationInFrames={150} fps={30}
    width={1080} height={1080} defaultProps={{title: 'Q3 update', value: 42}} />
);

// src/Update.tsx
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
export const Update: React.FC<{title: string; value: number}> = ({title, value}) => {
  const frame = useCurrentFrame();
  const opacity = interpolate(frame, [0, 20], [0, 1], {extrapolateRight: 'clamp'});
  const shown = Math.round(interpolate(frame, [20, 90], [0, value], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}));
  return (
    <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', background: '#fff', opacity}}>
      <h1>{title}</h1><h2>{shown}</h2>
    </AbsoluteFill>
  );
};
```

```bash
npx remotion render Update out/update.mp4 --props=./data/row-001.json
```

Animate only from `useCurrentFrame()` (no CSS transitions or timers); load fonts and images
with Remotion's helpers so frames render deterministically.

## 3. Manim workflow

```python
# scene.py
from manim import *

class Growth(Scene):
    def construct(self):
        title = Text("Growth")
        bars = VGroup(*[Rectangle(width=0.6, height=h) for h in (1, 2, 3)])
        bars.arrange(RIGHT, aligned_edge=DOWN)
        self.play(Write(title))
        self.play(title.animate.to_edge(UP), GrowFromEdge(bars, DOWN))
        self.wait()
```

```bash
manim -pql scene.py Growth          # quick low-quality preview
manim -qh scene.py Growth           # high quality MP4 (add --format=gif for a GIF)
```

## 4. gifenc and ffmpeg

```js
import {GIFEncoder, quantize, applyPalette} from 'gifenc';
const gif = GIFEncoder();
for (const {data, width, height} of frames) {   // data = RGBA Uint8Array / Uint8ClampedArray
  const palette = quantize(data, 256);
  gif.writeFrame(applyPalette(data, palette), width, height, {palette, delay: 50});
}
gif.finish(); const bytes = gif.bytes();        // write to file or Blob
```

```bash
ffmpeg -ss 00:00:05 -to 00:00:20 -i in.mp4 -c copy clip.mp4          # fast trim; cuts snap to keyframes (re-encode for exact cuts)
ffmpeg -i in.mp4 -vf "scale=1280:-2" small.mp4                        # scale, keep aspect, even height
ffmpeg -i in.mov -c:v libx264 -crf 20 -preset slow -pix_fmt yuv420p \
  -c:a aac -b:a 160k -movflags +faststart out.mp4                     # web-safe H.264 MP4
ffmpeg -i in.mp4 -vf "fps=12,scale=640:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" out.gif
```

## 5. Data-driven templating and scale

1. One template with typed props (title, numbers, image URL, colours, language).
2. Sheet or CSV → one JSON per row; validate types, text lengths and missing images.
3. Loop: render each row to `out/<id>.mp4`; log id, status, duration, errors; retry failures.
   [scripts/render_batch.py](scripts/render_batch.py) does steps 2-3 for Remotion (exit 1
   if any row fails; `--only-failed render-log.csv` re-runs only the failed and invalid
   rows and keeps the other log entries):

   ```bash
   uv run scripts/render_batch.py rows.csv --composition Update --required title \
     --max-length title=40 --numeric value --dry-run     # validate, write data/<id>.json
   uv run scripts/render_batch.py rows.csv --composition Update --required title \
     --max-length title=40 --numeric value               # render; log in render-log.csv
   uv run scripts/render_batch.py rows.csv --composition Update --required title \
     --max-length title=40 --numeric value --only-failed render-log.csv   # retry failures
   ```
4. Test the longest and shortest rows first; set max lengths or auto-fit text.
5. Render samples, review, then the batch. Parallelise per video across cores or machines;
   Remotion also has a Node API and cloud rendering (check current docs and costs).
6. Pin fonts, package versions and random seeds so re-renders match.

## 6. Quality checks

- [ ] H.264 + yuv420p plays everywhere; resolution, fps, duration and aspect per platform (`video-production`)
- [ ] Text fits and reads on a phone; spot-checked rows match the source data
- [ ] Audio levels, captions, and licences for fonts, music and images
- [ ] GIF size acceptable (lower fps, width or colours); prefer MP4 where allowed

## Pitfalls

* **CSS transitions and timers in Remotion.** Frames render out of order and flicker;
  animate only from `useCurrentFrame()`.
* **Remotion licence.** Companies with 4 or more people need a paid Company License;
  check the current terms before production use.
* **`-c copy` trims.** Cuts snap to keyframes; re-encode for exact cuts.
* **Players that refuse the file.** Encode H.264 with `-pix_fmt yuv420p` and an even
  height (`scale=1280:-2`).
* **Only typical rows tested.** Render the longest and shortest rows first; text
  overflow shows there.
* **gifenc is an encoder only.** It needs RGBA frames from another renderer.
