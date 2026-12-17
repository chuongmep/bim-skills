---
name: ai-voice-audio
description: "Uses open-source voice and audio AI for videos, tutorials and content - speech-to-text and subtitles with Whisper, text-to-speech voice-overs with Kokoro, F5-TTS and Coqui TTS, expressive speech and sound with Bark, voice conversion with RVC and voice cloning with OpenVoice, plus consent, disclosure (EU AI Act Art. 50), a licence column for code and model weights that flags non-commercial weights (F5-TTS, XTTS-v2), hardware, audio clean-up and quality checks. Use when the user transcribes recordings or meetings, makes subtitles, generates a voice-over, clones or converts a voice, or picks an audio AI model. Not for planning and editing the video itself (video-production) or turning transcripts into minutes (meeting-notes)."
license: MIT
compatibility: "Runs open-source models locally with Python; a CUDA GPU is strongly recommended."
---

# AI voice and audio

## 1. Consent and rules first

* Clone or convert only voices you have **written consent** for, for the stated use;
  never imitate a real person without it (staff, clients, public figures).
* Disclose synthetic voices where the platform, client or law requires it; keep the
  consent record with the project. In the EU, AI Act Art. 50 (applicable since
  2026-08-02) requires deployers to disclose deepfake audio and video, such as a cloned
  voice of a real person; check the current Commission guidance and local law. The 2026
  Digital Omnibus moved only the Art. 50(2) machine-marking duty for generative systems
  already on the market (to 2026-12-02); the deployer's deepfake disclosure is unchanged.
* Check the licence of the **code and the model weights separately**: several projects
  have permissive code but non-commercial weights. Check before commercial use.
* Do not upload confidential recordings or scripts to online services; the tools in the
  map run locally. Online TTS services (for example `edge-tts`, which uses Microsoft
  Edge's online Read Aloud service) are for non-confidential text only.

## 2. Tool map

Licences as read in December 2026; marked "check" where not re-verified. Licences change
between releases: read the model card of the exact checkpoint before commercial use.
Commercial marketing videos need commercial-use weights.

| Task | Tool | Code licence | Weights licence | Commercial voice-over? | Notes |
|---|---|---|---|---|---|
| Speech-to-text, subtitles, translation to English | Whisper (github.com/openai/whisper) | MIT | MIT | Yes | Many languages; txt, srt, vtt |
| TTS, preset voices, small and fast | Kokoro-82M (huggingface.co/hexgrad/Kokoro-82M) | Apache-2.0 | Apache-2.0 | Yes | No cloning; check language support for your market |
| TTS, zero-shot from a short reference clip | F5-TTS (github.com/SWivid/F5-TTS) | MIT | **CC-BY-NC-4.0** (official checkpoints) | **No** | Internal drafts only, unless you train your own weights on licensed data |
| TTS toolkit, many models, training | Coqui TTS fork (github.com/idiap/coqui-ai-TTS) | MPL-2.0 | Per model; **XTTS-v2 is Coqui Public Model License (non-commercial)** | XTTS-v2: **No** | Coqui the company closed (early 2024), so a commercial XTTS licence is likely unobtainable (check) |
| Expressive speech, laughs, sound effects | Bark (github.com/suno-ai/bark) | MIT | MIT | Yes | Little maintained since 2023; output varies per run |
| Voice conversion (your recording in another voice) | RVC (github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI) | MIT | Your trained voice model; base models: check | Yes with a consented, self-trained voice | Keeps timing and intonation of the source |
| Voice cloning with tone and style control | OpenVoice V2 (github.com/myshell-ai/OpenVoice) | MIT | MIT (V1 and V2 since 2024; check) | Yes (check) | Clone from a short clip; multilingual |

A GPU (CUDA) makes all of them practical; Whisper's smaller models and CPU-friendly
ports work for short files. Check each repo for current install steps and Python version.

## 3. Transcripts and subtitles (Whisper)

```
pip install -U openai-whisper          # also needs ffmpeg on PATH
whisper talk.mp4 --model medium --language vi --output_format srt
whisper talk.mp4 --model medium --task translate      # to English text
whisper talk.mp4 --model turbo --language vi --condition_on_previous_text False   # large-v3-turbo: faster
```

* Larger models are more accurate and slower; set `--language` instead of auto-detect.
* Check names, technical terms and numbers by hand; keep a glossary
  (`translation-glossary`).
* Whisper can invent or repeat text over silence and music. Check those sections; use a
  voice activity filter (faster-whisper `vad_filter`) or WhisperX, which also gives word
  timestamps and speaker labels (its diarization models have their own licence terms).
* Subtitle line length, timing and burn-in vs SRT/VTT: `video-production` section 4.

## 4. Voice-over workflow

1. Write the script for the ear: short sentences, numbers as spoken, acronyms spelled
   out or explained.
2. Record or pick a clean reference clip (quiet room, no music, steady level).
3. Generate per paragraph, not the whole script, so retakes are cheap.
4. Listen for mispronunciation, wrong stress and artefacts; fix the text (phonetic
   spelling, punctuation) and regenerate.
5. Clean up in the editor: noise reduction, EQ, compression, loudness normalisation to
   the platform's target (check current specs); keep the same voice settings across
   a series.

## 5. Quality checklist

* [ ] Consent and licences recorded (voice owner, code, weights, music)
* [ ] Transcript and subtitles proofread; terms match the glossary
* [ ] No clipped words, artefacts or sudden level changes
* [ ] Synthetic voice disclosed where required
* [ ] Source recordings and generated files stored with the project, not on personal accounts

## Pitfalls

* **Permissive code, non-commercial weights.** F5-TTS checkpoints are CC-BY-NC-4.0 and
  XTTS-v2 is under the Coqui Public Model License; check both licences (section 2).
* **Whisper over silence and music.** It can invent or repeat text there; use a VAD
  filter or WhisperX and check those sections.
* **Auto-detected language.** Short or mixed clips get the wrong language; set
  `--language`.
* **Cloning without consent.** Clone or convert only with written consent for the
  stated use, and disclose synthetic voices where required.
* **Online TTS for confidential text.** `edge-tts` sends text to an online service; use
  local models for client scripts.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
