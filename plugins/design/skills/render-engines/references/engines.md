# Draft and final settings per engine

Setting names follow each vendor's documentation (December 2026). The values are
starting points (unverified across versions): render one view at both settings, compare,
then fix the preset for the whole set.

| Engine | Where | Draft | Final |
|---|---|---|---|
| V-Ray (3ds Max, Rhino, SketchUp, Revit) | Render settings > Image sampler: *Noise threshold* (lower is cleaner), optional time limit | 0.05-0.1, denoiser on | 0.01 or lower; 0.005 for large prints; denoiser checked on textures |
| Corona | Render setup: *Noise level limit* (%) and *Pass limit* | 8-10 %, low pass limit | 2-4 %, pass limit 0 (stop on noise) |
| Enscape | Visual Settings: *Rendering quality* preset; *Capture* for resolution; *Batch Rendering* to render saved views in one go | Draft/Medium, half resolution | High/Ultra at board resolution, batch over the named views |
| Twinmotion | Path tracer on/off, samples | Real-time (path tracer off) | Path tracer with enough samples that shadows are clean |
| Lumion | Photo/Movie mode output quality (stars) | 1-2 stars | 4 stars |
| D5 Render | Image/Video output: resolution and quality preset | Low preset | Highest preset; check the AI enhancer did not change materials |

Same set, same preset: never mix draft and final quality in one presentation.
