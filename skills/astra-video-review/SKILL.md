---
name: astra-video-review
description: Review a finished short video with GPT-6.3 Astra. Use for an MP4, MOV, or WebM before publishing when the user wants a timestamped check of the first-3-second hook, pacing, subtitle readability, accidental information leakage, and whether the opening screen delivers its promise. Not for generating, editing, or transcribing video.
---

# Astra short-video review

Review the finished cut, not what it was meant to be. The script samples timestamped frames, measures audio, optionally transcribes speech, and asks GPT-6.3 Astra for a segment-by-segment issue list.

## Quick start

```bash
python3 scripts/review_video.py final.mp4
```

The report is written to `astra-review-<video-name>/astra-review.md`.

Useful options:

```bash
python3 scripts/review_video.py final.mp4 --frames 20 --transcribe
python3 scripts/review_video.py final.mp4 --dry-run   # extract evidence and prompt only
python3 scripts/review_video.py final.mp4 --model gpt-6.3-astra --out /tmp/review
```

## Requires

- Python 3.10+
- `ffmpeg` and `ffprobe`
- The `codex` CLI, signed in with access to GPT-6.3 Astra
- Optional: `whisper` for speech transcription

The script does not read API keys. It uses the existing Codex login and sends sampled frames plus the prompt to the configured model.

## Review contract

The report starts with one verdict: `SHIP`, `FIX`, `BLOCK`, or `UNKNOWN`.

It checks five items:

1. **First-3-second hook** - Is there a reason to keep watching in the first three seconds, visually and in text?
2. **Pacing** - Dead air, repeated beats, rushed cuts, or a segment that overstays its purpose.
3. **Subtitle readability** - Size, contrast, line length, wrapping, overlap, and on-screen duration.
4. **Information leakage** - Secrets, tokens, emails, private paths, personal data, or unintended spoilers.
5. **Promise delivered on the first screen** - Does the opening frame/text promise match what the video actually delivers?

Every issue must include a timecode or range, the evidence visible in a sampled frame or transcript, and a concrete fix. Unsampled moments are `UNKNOWN`, never invented.

## Output shape

```text
Verdict: FIX

| Timecode | Severity | Check | Evidence | Fix |
|---|---|---|---|---|
| 00:02-00:04 | high | hook | ... | ... |

Checklist: hook FAIL, pacing WARN, subtitles PASS, leakage PASS, promise WARN
Limits: audio reviewed from metrics only; no speech transcript
```

The script also writes `metadata.json`, `frames.tsv`, `audio.txt`, `prompt.md`, and the sampled `frames/` so a person can verify every finding.

## Limits

- Frames are samples, not every frame; fast flashes between samples may be missed.
- Without `--transcribe`, speech content and lip sync are not judged.
- Frames and transcript text go to the configured Astra endpoint. Do not run it on material that cannot leave the machine.
- A passing review is not a guarantee of platform performance or legal clearance.
