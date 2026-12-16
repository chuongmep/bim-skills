---
name: ai-voice-audio
description: Uses open-source voice and audio AI for videos, tutorials and content - speech-to-text and subtitles with Whisper, text-to-speech voice-overs with F5-TTS and Coqui TTS, expressive speech and sound with Bark, voice conversion with RVC and voice cloning with OpenVoice, plus consent, disclosure, licences of code and model weights, hardware, audio clean-up and quality checks. Use when the user transcribes recordings or meetings, makes subtitles, generates a voice-over, clones or converts a voice, or picks an audio AI model. Not for planning and editing the video itself (video-production) or turning transcripts into minutes (meeting-notes).
---

# AI voice and audio

## 1. Consent and rules first

* Clone or convert only voices you have **written consent** for, for the stated use;
  never imitate a real person without it (staff, clients, public figures).
* Disclose synthetic voices where the platform, client or law requires it; keep the
  consent record with the project.
* Check the licence of the **code and the model weights separately**: several projects
  have permissive code but non-commercial weights. Check before commercial use.
* Do not upload confidential recordings to online services; these tools run locally.

## 2. Tool map

| Task | Tool | Notes |
|---|---|---|
| Speech-to-text, subtitles, translation to English | Whisper (github.com/openai/whisper) | Many languages incl. Vietnamese; outputs txt, srt, vtt |
| Natural TTS, zero-shot from a short reference clip | F5-TTS (github.com/SWivid/F5-TTS) | Needs a clean reference clip and its transcript |
| TTS toolkit, many models, training | Coqui TTS (github.com/coqui-ai/TTS) | Original repo no longer maintained; use the fork github.com/idiap/coqui-ai-TTS |
| Expressive speech, laughs, music, sound effects | Bark (github.com/suno-ai/bark) | Output varies per run; generate several takes |
| Voice conversion (your recording in another voice) | RVC (github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI) | Keeps timing and intonation of the source; needs a trained voice model |
| Voice cloning with tone and style control | OpenVoice (github.com/myshell-ai/OpenVoice) | Clone from a short clip; multilingual |

A GPU (CUDA) makes all of them practical; Whisper's smaller models and CPU-friendly
ports work for short files. Check each repo for current install steps and Python version.

## 3. Transcripts and subtitles (Whisper)

```
pip install -U openai-whisper          # also needs ffmpeg on PATH
whisper talk.mp4 --model medium --language vi --output_format srt
whisper talk.mp4 --model medium --task translate      # to English text
```

* Larger models are more accurate and slower; set `--language` instead of auto-detect.
* Check names, technical terms and numbers by hand; keep a glossary
  (`translation-glossary`).
* Split subtitles to about two lines and readable durations; burn in for social video,
  ship SRT/VTT for players (`video-production`).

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

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
