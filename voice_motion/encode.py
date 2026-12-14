"""Encoding frames + audio to MP4 with ffmpeg.

Frames are rendered in Python and piped to ffmpeg as raw video; the original
voice-over is muxed in unchanged except for loudness normalisation
(``loudnorm``) when ffmpeg supports it. No music is ever added. If the
loudnorm pass fails for any reason, encoding is retried with the audio
copied through a plain AAC encode.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

from PIL import Image

from .theme import Theme


class FFmpegError(RuntimeError):
    """Raised when ffmpeg/ffprobe is missing or encoding fails."""


def require_ffmpeg() -> None:
    """Fail early with install guidance if ffmpeg tools are missing."""
    missing = [tool for tool in ("ffmpeg", "ffprobe") if shutil.which(tool) is None]
    if missing:
        raise FFmpegError(
            f"Missing required tool(s): {', '.join(missing)}. "
            "Install ffmpeg from https://ffmpeg.org/download.html "
            "(macOS: `brew install ffmpeg`, Debian/Ubuntu: "
            "`sudo apt install ffmpeg`, Windows: `winget install ffmpeg`)."
        )


def probe_duration(audio_path: str | Path) -> float:
    """Return the duration of an audio file in seconds, via ffprobe."""
    require_ffmpeg()
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise FFmpegError(
            f"ffprobe could not read {audio_path}:\n{result.stderr.strip()}"
        )
    try:
        return float(result.stdout.strip())
    except ValueError:
        raise FFmpegError(
            f"Could not determine the duration of {audio_path}. "
            "Is it a valid audio file?"
        ) from None


def _encode_once(
    frames_factory: Callable[[], Iterator[Image.Image]],
    *,
    theme: Theme,
    audio_path: Path,
    output_path: Path,
    total_duration: float,
    audio_pad_seconds: float,
    use_loudnorm: bool,
) -> subprocess.CompletedProcess:
    audio_filters = []
    if use_loudnorm:
        # Single-pass EBU R128 normalisation, a good default for voice.
        audio_filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
    if audio_pad_seconds > 0:
        audio_filters.append(f"apad=pad_dur={audio_pad_seconds:.3f}")

    command = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{theme.width}x{theme.height}",
        "-r", str(theme.fps),
        "-i", "pipe:0",
        "-i", str(audio_path),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "medium",
        "-crf", "18",
        "-c:a", "aac",
        "-b:a", "192k",
        "-t", f"{total_duration:.3f}",
        "-movflags", "+faststart",
    ]
    if audio_filters:
        command += ["-af", ",".join(audio_filters)]
    command.append(str(output_path))

    process = subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    assert process.stdin is not None
    try:
        for frame in frames_factory():
            process.stdin.write(frame.tobytes())
    except BrokenPipeError:
        pass  # ffmpeg died; its stderr below explains why
    finally:
        try:
            process.stdin.close()
        except BrokenPipeError:
            pass
    stderr = process.stderr.read().decode("utf-8", errors="replace") if process.stderr else ""
    process.wait()
    return subprocess.CompletedProcess(command, process.returncode, stderr=stderr)


def encode_video(
    frames_factory: Callable[[], Iterator[Image.Image]],
    *,
    theme: Theme,
    audio_path: str | Path,
    output_path: str | Path,
    total_duration: float,
    audio_pad_seconds: float = 0.0,
) -> None:
    """Encode frames from *frames_factory* plus *audio_path* to *output_path*.

    *frames_factory* is a callable returning a fresh frame iterator, so the
    encode can be retried (without loudnorm) if the first attempt fails.
    """
    require_ffmpeg()
    audio_path, output_path = Path(audio_path), Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    result = _encode_once(
        frames_factory,
        theme=theme,
        audio_path=audio_path,
        output_path=output_path,
        total_duration=total_duration,
        audio_pad_seconds=audio_pad_seconds,
        use_loudnorm=True,
    )
    if result.returncode != 0:
        # Retry once without loudnorm (older/minimal ffmpeg builds).
        result = _encode_once(
            frames_factory,
            theme=theme,
            audio_path=audio_path,
            output_path=output_path,
            total_duration=total_duration,
            audio_pad_seconds=audio_pad_seconds,
            use_loudnorm=False,
        )
    if result.returncode != 0:
        tail = "\n".join((result.stderr or "").strip().splitlines()[-15:])
        raise FFmpegError(f"ffmpeg failed to encode {output_path}:\n{tail}")
