---
name: video-production
description: "Plans and makes marketing and explainer videos - brief, script and storyboard, recording (screen capture, interviews, audio first), editing, review rounds to picture lock, captions with measurable rules (lines, characters per line, reading speed, timing) and a subtitle checker, loudness and export specs per platform including 9:16 cut-downs and Shorts, verification of the exported files, thumbnails, accessibility, and rights for music, people and AI footage. Use when the user plans, scripts, records, edits, captions or exports a promo, demo, tutorial, testimonial or social video, makes cut-downs or thumbnails, or checks subtitles. Not for videos built from code or data (programmatic-video), AI transcription and voice-overs (ai-voice-audio), or architectural flythroughs (render-engines)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Video production

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Brief → script → storyboard → record → edit → review → export → verify → publish.

## 1. Brief

Decide before anything is filmed: one goal and KPI (completion, clicks, leads), audience
and where they watch, platforms and aspect ratios (16:9 website and YouTube, 9:16
short-form, 1:1 or 4:5 feeds), length, deliverables (master, cut-downs, thumbnail,
captions file), review owners and dates. Assume many watch muted: captions and on-screen
text carry the message.

## 2. Script and storyboard

* Two columns: **visual** | **audio** (voice-over, dialogue, music, on-screen text).
* Spoken pace is about 130-160 words per minute: a 60 s video holds about 150 words.
* Storyboard one frame per shot; shot list with number, subject, framing, audio, done.

## 3. Recording

* **Audio first**: lav or close mic, quiet room, 30 s of room tone, headphones. Viewers
  forgive average picture, not bad sound.
* Screen demos: clean desktop and test data, notifications off, large cursor, record at
  the delivery resolution or higher.
* Screen and phone recordings are often **variable frame rate**: convert to constant
  before editing or audio drifts (command: `programmatic-video` section 4).
* Lock exposure and white balance; soft key light; two angles for interviews.

## 4. Editing and review

* Structure: hook (first seconds) → value (problem, solution, proof) → call to action.
* Review rounds with named approvers: rough cut (structure) → fine cut (timing) →
  **picture lock** → captions, grade, mix. Changes after picture lock cost a re-export of
  every cut-down; get sign-off in writing.
* Export the master once, then make cut-downs from the master, not per platform from the
  timeline, so fixes propagate.
* Music licensed for the use (commercial, platform, duration), terms kept on file; duck
  under speech. Brand intro, lower thirds and end card from `illustrator`/`photoshop`.

## 5. Captions (the one home for subtitle rules)

| Rule | Value |
|---|---|
| Lines per caption | at most 2 |
| Characters per line | at most 42 |
| On screen | 5/6 s to 7 s |
| Reading speed | ≤ 17 characters per second for marketing; Netflix's English guide allows 20 (adult) and 17 (children's) |
| Gap between captions | At least 2 frames (Netflix, which also closes gaps under half a second to 2); this skill also accepts 0 for back-to-back captions. Never across a shot cut by a few frames |

Netflix English Timed Text Style Guide, last verified 2026-12-17; timing guidelines 2026-12-19.

The line and speed limits are for Latin script. For Chinese, Japanese and Korean use the
language's own guide, for example Netflix Simplified Chinese (adult programmes): 16 characters
per line, 9 per second: `--max-cpl 16 --max-cps 9`. Last verified: 2026-12-19
(partnerhelp.netflixstudios.com, article 215986007).

Split at phrase boundaries; burnt-in for feeds, SRT/VTT sidecar for YouTube and websites
(searchable, toggleable). Generate with `ai-voice-audio`; proofread against the glossary
(`translation-glossary`). Check every file before delivery:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/video-production/scripts/subtitle_check.py talk.srt --fps 25 --glossary terms.csv   # --format json for issues@1
```

[https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/video-production/scripts/subtitle_check.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/video-production/scripts/subtitle_check.py) reads SRT and WebVTT (UTF-8,
UTF-16, cp1252) and flags lines, characters per line, duration, reading speed, overlaps,
short gaps, unreadable timing lines, text outside a cue and glossary terms (CSV
with `term` and optional `variants`); exit 1 on issues.
Whisper output usually fails reading speed and line length: re-split before burning in.

## 6. Loudness and export

Loudness lives here; `ai-voice-audio` and `programmatic-video` point to it.

* Mix to -14 to -16 LUFS integrated, true peak ≤ -1 dBTP, for online platforms. YouTube
  publishes no loudness target; third-party measurements show it turns loud uploads down
  to about -14 LUFS and does not raise quiet ones (unverified with YouTube; checked
  2026-12-17, productionadvice.co.uk/youtube-loudness). Broadcast and events have their
  own specs: ask for them.

| Use | Container / codec | Resolution | Frame rate | Bitrate guide |
|---|---|---|---|---|
| Website, YouTube | MP4, H.264, AAC | 1920x1080 or 3840x2160 | As recorded, constant | ~8-16 Mbps at 1080p |
| Vertical short-form | MP4, H.264, AAC | 1080x1920 | 30 | ~6-10 Mbps |
| Feed square / 4:5 | MP4, H.264, AAC | 1080x1080 / 1080x1350 | 30 | ~6-10 Mbps |
| Archive master | ProRes or high-bitrate H.264/H.265 | Native | Native | High |

* YouTube counts square or vertical uploads of up to 3 minutes as Shorts (uploads since
  2024-10-15), so a 2-3 minute 9:16 cut-down is a Short.
  Last verified: 2026-12-17 (support.google.com/youtube/answer/15424877).
* 9:16 safe zone: keep text and faces out of roughly the top 15% and bottom 20-25%,
  where platform buttons and captions sit (an estimate; check each platform's current
  overlay).
* Do not upscale. **Verify every deliverable** with `programmatic-video`'s
  `check_media.py` (codec, pixel format, resolution, constant frame rate, duration,
  loudness, true peak) before upload; it exits 1 on any deviation.

## 7. Thumbnail, publishing and accessibility

* Thumbnail: one subject, a few large words, readable at small size; test it at phone size.
* Title and description with the viewers' search terms; chapters for long videos; tagged
  links (UTM: `marketing-plan`); post copy from `content-marketing`.
* Captions on everything; key visuals described in the voice-over or an audio-described
  version; no rapid flashing; transcript on the web page.

## 8. Rights and AI footage

* Releases from everyone recognisable on camera; permission to film on site; client
  approval for projects, logos and staff.
* Generative video (for example Google Veo or Runway; OpenAI announced the end of Sora,
  app and API, on 2026-03-24): check the product still exists, read the plan's
  commercial-use and ownership terms, avoid real people and brands, keep prompt and
  output records, disclose where required (deepfakes: `ai-voice-audio` section 1).
  AI stills of buildings: `ai-render`. AEC flythroughs: `render-engines`, edited here.

## Limits

* The agent cannot judge picture or sound quality by eye or ear; it checks measurable
  specs (codec, frame rate, loudness, caption timing). Final review is human.
* Platform specs, overlays, music licences and AI-video terms change; the values here are
  starting points with dates, not current limits.
* `subtitle_check.py` checks form, not meaning: a mistranslated caption that fits the
  rules passes.

## Pitfalls

* **Audio drifts out of sync in the edit.** Variable frame rate source; convert first.
* **Captions flash or overlap after re-timing.** Run `subtitle_check.py` after every edit.
* **A fix after picture lock reaches only one cut-down.** Re-export cut-downs from the master.
* **Text hidden under the platform buttons.** Keep inside the 9:16 safe zone.

## Resources

Screen recording tools: [references/resources.md](references/resources.md); read it when
choosing a recorder for software demos.
