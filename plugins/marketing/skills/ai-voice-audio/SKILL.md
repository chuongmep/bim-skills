---
name: ai-voice-audio
description: "Uses open-source voice and audio AI locally - speech-to-text and subtitles with Whisper or WhisperX, text-to-speech voice-overs (Kokoro, F5-TTS, Coqui TTS, Bark), voice conversion (RVC) and voice cloning (OpenVoice, Chatterbox), with model choice by hardware and accuracy, code versus weights licences, consent and EU AI Act Art. 50 disclosure. Use when the user transcribes recordings or meetings, makes subtitles, generates a voice-over, clones or converts a voice, or picks an audio AI model. Not for loudness targets, subtitle rules or editing the video (video-production), or turning transcripts into minutes (meeting-notes)."
license: MIT
compatibility: "Runs open-source models locally with Python; a CUDA GPU is strongly recommended."
---

# AI voice and audio

## 1. Consent, disclosure and licences

* Clone or convert only voices you have **written consent** for, for the stated use and
  term; never imitate a real person without it (staff, clients, public figures). Keep the
  consent record with the project.
* EU AI Act: a deployer who publishes a deepfake (for example a cloned voice of a real
  person) must disclose it (Art. 50(4)); providers of generative systems must mark output
  as machine-generated (Art. 50(2)). Both apply now: the transition for generative systems
  already on the market ended on 2026-12-02 (Regulation (EU) 2026/1744). Read the Commission
  guidance and the rules where the content is published.
  Last verified: 2026-12-19 (Official Journal text of Regulation (EU) 2026/1744).
* Licences: check **code and model weights separately** (section 2): several projects
  have permissive code and non-commercial weights.
* Confidential recordings and scripts stay local. Online TTS (for example `edge-tts`,
  which calls Microsoft Edge's Read Aloud service) is for non-confidential text only.

## 2. Tool map

Licences as read on 2026-12-17 (OpenVoice, Chatterbox: 2026-12-19); "check" marks entries
not re-verified then. Read the model card of the exact checkpoint before commercial use.

| Task | Tool | Code | Weights | Commercial voice-over? | Notes |
|---|---|---|---|---|---|
| Speech-to-text, subtitles, translation into English | Whisper (github.com/openai/whisper) | MIT | MIT | Yes | Segment timestamps; txt, srt, vtt |
| Word timing, speaker labels | WhisperX (github.com/m-bain/whisperX) | BSD-2-Clause | Whisper + alignment models; diarization: pyannote speaker-diarization-community-1 (CC-BY-4.0, gated) | Yes, with attribution (check) | Forced alignment for tight captions |
| TTS, preset voices, small and fast | Kokoro-82M (huggingface.co/hexgrad/Kokoro-82M) | Apache-2.0 | Apache-2.0 | Yes | v1.0: 8 languages, 54 voices; no cloning |
| TTS, zero-shot from a short clip | F5-TTS (github.com/SWivid/F5-TTS) | MIT | **CC-BY-NC-4.0** | **No** | Internal drafts only |
| TTS toolkit, many models | Coqui TTS fork (github.com/idiap/coqui-ai-TTS) | MPL-2.0 | Per model; **XTTS-v2: Coqui Public Model License (non-commercial)** | XTTS-v2: **No** | Coqui the company closed in early 2024; a commercial XTTS licence is likely unobtainable (check) |
| Expressive speech, laughs, effects | Bark (github.com/suno-ai/bark) | MIT | MIT | Yes | README unchanged since 2023; short clips per call, output varies per run |
| Voice conversion | RVC (github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI) | MIT | Your trained voice; base models: check | With a consented, self-trained voice | Keeps timing and intonation of the source |
| Cloning with tone and style control | OpenVoice V2 (github.com/myshell-ai/OpenVoice) | MIT | MIT | Yes, with consent | Multilingual |
| Cloning from a short clip | Chatterbox (huggingface.co/ResembleAI/chatterbox) | MIT | MIT | Yes, with consent | English and 23-language variants; check the card of the exact checkpoint |

## 3. Transcripts and subtitles (Whisper)

```
pip install -U openai-whisper          # also needs ffmpeg on PATH
whisper talk.mp4 --model medium --language de --output_format srt
whisper talk.mp4 --model medium --task translate     # into English only
whisper talk.mp4 --model turbo --language de --condition_on_previous_text False
```

Choose the model by hardware and job (openai-whisper README, last verified 2026-12-17):

| Model | VRAM | Speed vs large | Use |
|---|---|---|---|
| tiny / base | ~1 GB | ~10x / ~7x | Drafts, search indexes |
| small | ~2 GB | ~4x | Clear speech, CPU |
| medium | ~5 GB | ~2x | Translation, accents |
| large | ~10 GB | 1x | Hardest audio, translation |
| turbo (large-v3-turbo) | ~6 GB | ~8x | Default for transcription; **not trained for translation**: with `--task translate` it returns the source language |

* On CPU use faster-whisper (int8) or whisper.cpp (`references/resources.md`); expect
  slower than real time for medium and above.
* Set `--language`: detection guesses from the first 30 s and fails on short or mixed clips.
* Accuracy: measure word error rate (WER) on a 2-3 minute hand-corrected sample before
  trusting a model on a new accent, domain or mic. Above about 10% WER, budget a full
  manual pass (a working rule, not a standard).
* Timestamps are per segment; `--word_timestamps True` drifts by up to a few hundred ms.
  When captions must hit cuts or highlight words, use WhisperX forced alignment.
* Speaker labels: Whisper has none. WhisperX diarization uses a pyannote model that is
  gated on Hugging Face: accept its user agreement and pass `--hf_token` before the first run.
* Proofread names, terms and numbers against the project glossary (`translation-glossary`).
* Subtitle line length, reading speed and the `subtitle_check.py` script: `video-production`.

## 4. Voice-over workflow

1. Script for the ear; keep a **pronunciation lexicon** per project (phonetic respellings
   of brand names, acronyms, product names) and reuse it on every regeneration.
2. Reference clip for cloning: 10-30 s, quiet room, no music, steady level. A clone copies
   the room and mic: denoising the output does not fix a noisy reference.
3. Generate per paragraph so retakes are cheap; keep seed and settings per series.
4. Listen for mispronunciation, wrong stress and artefacts; fix the text and regenerate.
5. Clean up (noise reduction, EQ, compression), then normalise to the target in
   `video-production` and measure it there (`check_media.py`).

## 5. Quality checklist

* [ ] Consent and licences recorded (voice owner, code, weights, music)
* [ ] WER sample checked for new speakers or domains; transcript proofread against the glossary
* [ ] No clipped words, artefacts or level jumps; loudness measured (not judged by ear)
* [ ] Synthetic voice disclosed where required
* [ ] Sources and generated files stored with the project, not on personal accounts

## Limits

* Whisper does not handle overlapping speakers, heavy music beds or very short clips
  (< 2 s) reliably, and can invent or repeat text over silence; it gives no confidence a
  reviewer can trust per word.
* Local open TTS does not match the best commercial voices on long-form prosody and
  emotion; expect retakes per paragraph, and Bark output changes between runs.
* Consent cannot be added after the fact, and retraining does not clean weights trained
  on unlicensed data.
* Nothing here watermarks or detects synthetic audio; Art. 50(2) marking is the provider's
  duty and these tools do not do it.
* The agent cannot listen: quality judgments need a human ear; only levels can be measured.

## Pitfalls

* **Translation comes back untranslated.** You used `turbo`; switch to `medium` or `large`.
* **Repeated lines over music or silence.** Use a VAD filter (faster-whisper `vad_filter`)
  or WhisperX and check those sections; `--condition_on_previous_text False` limits loops.
* **WhisperX diarization fails with 401/403.** Accept the pyannote model terms on Hugging
  Face and pass a token.
* **Brand names mispronounced in every take.** Add them to the lexicon as respellings.
* **"Free" model in a paid video.** F5-TTS and XTTS-v2 weights are non-commercial.

## Resources

Speech-to-text and TTS repositories (whisper.cpp, Vosk, edge-tts):
[references/resources.md](references/resources.md); read it when choosing a CPU-only or
offline engine.
