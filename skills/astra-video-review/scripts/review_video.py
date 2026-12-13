#!/usr/bin/env python3
"""Review a finished short video with timestamped frames and GPT-6.3 Astra."""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

VIDEO_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
FIRST_WINDOW = 3.0


class ReviewError(RuntimeError):
    pass


def run(cmd: list[str], *, cwd: Path | None = None, timeout: int | None = None, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            cmd,
            cwd=cwd,
            input=input_text,
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise ReviewError(f"missing command: {cmd[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ReviewError(f"command timed out after {timeout}s: {' '.join(cmd[:4])}") from exc


def require_tool(name: str) -> None:
    if not shutil.which(name):
        raise ReviewError(f"required command not found: {name}")


def probe(video: Path) -> dict:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration,size,bit_rate:stream=index,codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
        "-of",
        "json",
        str(video),
    ]
    result = run(cmd, timeout=60)
    if result.returncode != 0:
        raise ReviewError(f"ffprobe failed: {result.stderr.strip()}")
    data = json.loads(result.stdout)
    duration = float(data.get("format", {}).get("duration") or 0)
    if not math.isfinite(duration) or duration <= 0:
        raise ReviewError("could not determine a positive video duration")
    data["duration_seconds"] = duration
    return data


def sample_timestamps(duration: float, count: int) -> list[float]:
    count = max(6, count)
    end = max(duration - 0.05, 0.0)
    # Very short clips have no useful "rest of video" window; spread all samples.
    if duration <= FIRST_WINDOW + 1.0:
        step = end / max(count - 1, 1)
        stamps = [i * step for i in range(count)]
    else:
        dense = [t for t in (0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0) if t < duration]
        remaining = max(count - len(dense), 1)
        start = FIRST_WINDOW
        if remaining == 1:
            tail = [end]
        else:
            step = (end - start) / (remaining - 1)
            tail = [start + i * step for i in range(remaining)]
        stamps = dense + tail
    unique: list[float] = []
    for stamp in sorted(stamps):
        stamp = round(min(max(stamp, 0.0), end), 3)
        if not unique or abs(stamp - unique[-1]) >= 0.001:
            unique.append(stamp)
    return unique


def extract_frames(video: Path, outdir: Path, stamps: list[float]) -> list[tuple[float, Path]]:
    frames_dir = outdir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    frames: list[tuple[float, Path]] = []
    for stamp in stamps:
        target = frames_dir / f"frame_{stamp:09.3f}.jpg"
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{stamp:.3f}",
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-vf",
            "scale='min(1080,iw)':-2",
            "-q:v",
            "2",
            str(target),
        ]
        result = run(cmd, timeout=120)
        if result.returncode == 0 and target.exists() and target.stat().st_size:
            frames.append((stamp, target))
        else:
            print(f"warning: could not extract frame at {stamp:.3f}s: {result.stderr.strip()}", file=sys.stderr)
    if not frames:
        raise ReviewError("no frames could be extracted")
    with (outdir / "frames.tsv").open("w", encoding="utf-8") as fh:
        for stamp, path in frames:
            fh.write(f"{stamp:.3f}\t{path}\n")
    return frames


def audio_metrics(video: Path, outdir: Path) -> str:
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-nostats",
        "-i",
        str(video),
        "-vn",
        "-af",
        "silencedetect=noise=-35dB:d=0.5,volumedetect",
        "-f",
        "null",
        "-",
    ]
    result = run(cmd, timeout=180)
    text = result.stderr
    lines = []
    for key in ("mean_volume", "max_volume", "silence_start", "silence_end", "silence_duration"):
        for match in re.finditer(rf"{key}:\s*([^\n]+)", text):
            lines.append(f"{key}: {match.group(1).strip()}")
    if not lines:
        lines.append("No audio metrics were reported (the file may have no audio stream).")
    output = "\n".join(lines) + "\n"
    (outdir / "audio.txt").write_text(output, encoding="utf-8")
    return output


def extract_audio(video: Path, outdir: Path) -> Path:
    target = outdir / "audio.wav"
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", str(target)]
    result = run(cmd, timeout=180)
    if result.returncode != 0 or not target.exists():
        raise ReviewError(f"could not extract audio: {result.stderr.strip()}")
    return target


def transcribe(audio: Path, outdir: Path, model: str) -> str:
    if not shutil.which("whisper"):
        return "UNKNOWN: whisper is not installed; speech was not transcribed.\n"
    cmd = [
        "whisper",
        str(audio),
        "--model",
        model,
        "--output_dir",
        str(outdir),
        "--output_format",
        "txt",
        "--fp16",
        "False",
        "--verbose",
        "False",
    ]
    result = run(cmd, timeout=900)
    txt = outdir / f"{audio.stem}.txt"
    if result.returncode != 0 or not txt.exists():
        return f"UNKNOWN: whisper failed; speech was not transcribed.\n{result.stderr.strip()}\n"
    return txt.read_text(encoding="utf-8", errors="replace")


def prompt_text(video: Path, metadata: dict, frames: list[tuple[float, Path]], audio: str, transcript: str | None) -> str:
    streams = metadata.get("streams", [])
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
    duration = metadata["duration_seconds"]
    frame_lines = "\n".join(f"- {stamp:.3f}s: {path.name}" for stamp, path in frames)
    transcript_block = transcript.strip() if transcript else "UNKNOWN: no speech transcript was requested or available."
    return f"""You are GPT-6.3 Astra, reviewing a finished short video before publication.

Video: {video.name}
Duration: {duration:.3f}s
Video stream: {video_stream.get('codec_name', 'unknown')} {video_stream.get('width', '?')}x{video_stream.get('height', '?')} at {video_stream.get('r_frame_rate', '?')} fps
Audio streams: {len(audio_streams)}

The attached images are timestamped samples, not every frame. Do not claim an event that is not visible in a sample or supported by the transcript. If a check needs evidence between samples, write UNKNOWN.

Sampled frames:
{frame_lines}

Audio measurements:
{audio}

Speech transcript:
{transcript_block}

Review these five checks:
1. first-3-second hook: is there a visual and textual reason to keep watching?
2. pacing: dead air, repeated beats, rushed cuts, or a segment that overstays its purpose.
3. subtitle readability: size, contrast, line length, wrapping, overlap, and on-screen duration.
4. information leakage: secrets, tokens, emails, private paths, personal data, or unintended spoilers.
5. promise delivered on the first screen: does the opening promise match what the video actually delivers?

Return Markdown in this exact shape:

# Astra video review: {video.name}

Verdict: SHIP | FIX | BLOCK | UNKNOWN

## Checklist
| Check | Result | Evidence | Fix |
|---|---|---|---|
| hook | PASS/WARN/FAIL/UNKNOWN | timecode + what is visible/heard | concrete action |
| pacing | ... | ... | ... |
| subtitles | ... | ... | ... |
| leakage | ... | ... | ... |
| promise | ... | ... | ... |

## Timestamped issues
| Timecode | Severity | Check | Evidence | Fix |
|---|---|---|---|---|
| MM:SS.mmm-MM:SS.mmm | blocker/high/medium/low | ... | ... | ... |

Rules:
- Use a timecode or range on every issue.
- Prefer the 3-8 highest-impact issues; do not manufacture problems.
- A checkpoint with no sampled evidence is UNKNOWN, not PASS.
- Separate what you can see in a frame from what you infer from the transcript or audio metrics.
- Do not propose a different story or a full re-edit; propose the smallest fix that protects the viewer's understanding.
"""


def invoke_astra(prompt: str, frames: list[tuple[float, Path]], outdir: Path, model: str, codex_bin: str, timeout: int) -> Path:
    cmd = [codex_bin, "--ask-for-approval", "never", "exec", "--skip-git-repo-check", "--sandbox", "read-only", "-m", model]
    for _, frame in frames:
        cmd.extend(["-i", str(frame)])
    result = run(cmd, cwd=outdir, timeout=timeout, input_text=prompt)
    (outdir / "codex-stderr.log").write_text(result.stderr, encoding="utf-8")
    if result.returncode != 0:
        tail = "\n".join(result.stderr.strip().splitlines()[-20:])
        raise ReviewError(f"codex/Astra failed with exit {result.returncode}:\n{tail}")
    report = outdir / "astra-review.md"
    report.write_text(result.stdout.strip() + "\n", encoding="utf-8")
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="finished video file")
    parser.add_argument("--out", type=Path, help="output directory (default: ./astra-review-<video-name>)")
    parser.add_argument("--frames", type=int, default=18, help="number of timestamped frames to sample (default: 18)")
    parser.add_argument("--model", default="gpt-6.3-astra", help="Codex model name (default: gpt-6.3-astra)")
    parser.add_argument("--codex", default="codex", help="Codex executable (default: codex)")
    parser.add_argument("--transcribe", action="store_true", help="transcribe speech with whisper when available")
    parser.add_argument("--whisper-model", default="base", help="whisper model name (default: base)")
    parser.add_argument("--timeout", type=int, default=900, help="Astra timeout in seconds (default: 900)")
    parser.add_argument("--dry-run", action="store_true", help="extract evidence and write prompt.md; do not call Astra")
    parser.add_argument("--force", action="store_true", help="reuse and overwrite an existing output directory")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    video = args.video.expanduser().resolve()
    if not video.is_file():
        raise ReviewError(f"video not found: {video}")
    if video.suffix.lower() not in VIDEO_SUFFIXES:
        raise ReviewError(f"unsupported video suffix: {video.suffix}")
    require_tool("ffprobe")
    require_tool("ffmpeg")
    codex_bin = args.codex
    if not args.dry_run:
        if "/" in codex_bin:
            codex_path = Path(codex_bin).expanduser().resolve()
            if not codex_path.is_file():
                raise ReviewError(f"codex executable not found: {codex_path}")
            codex_bin = str(codex_path)
        else:
            require_tool(codex_bin)

    outdir = args.out.expanduser().resolve() if args.out else (Path.cwd() / f"astra-review-{video.stem}")
    if outdir.exists() and not outdir.is_dir():
        raise ReviewError(f"output path is not a directory: {outdir}")
    if outdir.exists() and any(outdir.iterdir()):
        if not args.force:
            raise ReviewError(f"output directory is not empty: {outdir} (use --force to overwrite)")
        for child in outdir.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
    outdir.mkdir(parents=True, exist_ok=True)

    metadata = probe(video)
    (outdir / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    stamps = sample_timestamps(metadata["duration_seconds"], args.frames)
    frames = extract_frames(video, outdir, stamps)
    audio = audio_metrics(video, outdir)

    transcript = None
    if args.transcribe:
        try:
            transcript = transcribe(extract_audio(video, outdir), outdir, args.whisper_model)
        except ReviewError as exc:
            transcript = f"UNKNOWN: {exc}"

    prompt = prompt_text(video, metadata, frames, audio, transcript)
    (outdir / "prompt.md").write_text(prompt, encoding="utf-8")
    if args.dry_run:
        print(f"dry run: {len(frames)} frames and prompt written to {outdir}")
        return 0

    report = invoke_astra(prompt, frames, outdir, args.model, codex_bin, args.timeout)
    print(report)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ReviewError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
