---
name: video-production
description: "Plans and makes marketing and explainer videos - brief (goal, audience, platform, length, aspect ratio), script and storyboard, shot list, recording (screen capture for software demos, B-roll, interviews, audio first), editing (hook, value, call to action, pacing, captions burnt-in or SRT, licensed music, brand intro and outro), export settings per platform, thumbnails, accessibility, and AI tools with disclosure and rights checks. Use when the user plans, scripts, records, edits or exports a promo, demo, tutorial, testimonial or social video. Not for videos built from code or data (programmatic-video), AI voice and subtitles in depth (ai-voice-audio), or architectural flythroughs (render-engines)."
license: MIT
---

# Video production

Brief → script → storyboard → shots → record → edit → export → publish and measure.

## 1. Brief

| Item | Decide |
|---|---|
| Goal | One action or takeaway for the viewer; KPI (views, completion, clicks, leads) |
| Audience | Who, what they know, where they watch (feed, website, event screen) |
| Platform | Website, LinkedIn, YouTube, short-form social, event, sales follow-up |
| Length | As short as the message allows; short-form for feeds, longer for tutorials |
| Aspect ratio | 16:9 (website, YouTube, screens), 9:16 (stories, short-form), 1:1 or 4:5 (feeds) |
| Sound | Assume many watch muted: captions and on-screen text carry the message |
| Deliverables | Master plus cut-downs per platform, thumbnail, captions file |

## 2. Script and storyboard

* Two columns: **visual** | **audio** (voice-over, dialogue, music, text on screen).
* Spoken pace is roughly 130-160 words per minute; read it aloud with a timer.
* Storyboard: one frame per shot (sketch, screenshot or reference), shot type, duration.
* Shot list: number, location, subject, framing, movement, audio, props, done.

## 3. Recording

| Type | Tips |
|---|---|
| Screen recording (software demos) | Clean desktop and test data, hide notifications, large cursor, high resolution; OBS or Camtasia for capture |
| Interviews | Eye-line slightly off camera, two angles if possible, quiet room, questions that need full-sentence answers |
| B-roll | People working, details, context shots; 5-10 s each, steady, many options |
| Presenter to camera | Teleprompter or bullet cues, eye level, soft front light |

**Audio matters most**: lav or close mic, quiet room, record room tone, monitor with
headphones. Viewers forgive average picture, not bad sound. Light with a soft key, fill
and background separation; lock exposure and white balance.

## 4. Editing

Editors: DaVinci Resolve, Premiere Pro, CapCut, Camtasia; check current licences.

* **Structure**: hook (first seconds) → value (problem, solution, proof) → call to action.
* **Pacing**: cut dead air and repeats, change shot every few seconds in short-form, keep
  demos at viewer speed with zooms on the part that matters.
* **Captions** (the one home for subtitle rules): at most 2 lines, about 42 characters
  per line, each on screen about 1-7 s, split at phrase boundaries; burnt-in (always
  visible, for feeds) or SRT/VTT sidecar (searchable, toggleable, for YouTube and
  websites). Proofread names and terms against the glossary (`translation-glossary`).
  Generate them with `ai-voice-audio`.
* **Music**: licensed for the use (commercial, platform, duration) or royalty-free with
  terms kept on file; duck under speech.
* **Brand**: short intro or logo sting, lower thirds, consistent fonts and colours, end
  card with call to action. Templates from `illustrator` or `photoshop`.
* Colour: correct first (exposure, white balance), then grade lightly; match shots.

## 5. Export

Typical starting values; **check current platform specs** before upload.

| Use | Container / codec | Resolution | Frame rate | Bitrate guide |
|---|---|---|---|---|
| Website, YouTube | MP4, H.264, AAC | 1920x1080 or 3840x2160 | Same as recorded (24/25/30) | ~8-16 Mbps at 1080p |
| Vertical short-form | MP4, H.264, AAC | 1080x1920 | 30 | ~6-10 Mbps |
| Feed square / 4:5 | MP4, H.264, AAC | 1080x1080 / 1080x1350 | 30 | ~6-10 Mbps |
| Archive master | ProRes or high-bitrate H.264/H.265 | Native | Native | High |

Keep frame rate constant; do not upscale; audio around -14 to -16 LUFS for online
platforms (check the platform's loudness target). Batch conversions: `programmatic-video` (ffmpeg).

## 6. Thumbnail and publishing

* Thumbnail: one clear subject, few large words, readable at small size, brand colours.
* Title and description with the search terms viewers use; chapters for long videos.
* Tagged links (UTM, see `marketing-plan`); post copy from `content-marketing`.

## 7. Accessibility

Captions on everything; describe key visuals in voice-over or provide audio description;
no rapid flashing; sufficient text contrast and on-screen time; transcript on the web page.

## 8. AI tools and rights

* AI voice-over, transcription, subtitles and voice cloning: see `ai-voice-audio`.
* Generative video (for example Google Veo or Runway; OpenAI announced the end of Sora,
  app and API, on 2026-03-24, so check the product and its terms still exist):
  read the plan's commercial-use and ownership terms, avoid real people and brands,
  keep the prompt and output record, and disclose where the platform or law requires it
  (EU AI Act Art. 50 for deepfakes; see `ai-voice-audio`). AI stills of buildings:
  `ai-render`.
* Releases signed by everyone recognisable on camera; permission to film on site; client
  approval for their projects, logos and staff.
* AEC/BIM: model flythroughs and walkthroughs come from `render-engines`; edit them here.

## Pitfalls

* **Bad sound.** Viewers forgive average picture, not bad audio; use a close mic and
  record room tone.
* **No captions.** Many watch muted; captions and on-screen text carry the message.
* **Variable frame rate or upscaling.** Keep the recorded frame rate constant and export
  at native resolution or lower.
* **Unlicensed music and AI footage.** Check commercial-use terms and keep them on file.
* **No releases.** Everyone recognisable on camera signs a release; filming on site and
  client projects need permission.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
