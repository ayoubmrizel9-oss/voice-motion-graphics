"""Command-line interface.

Usage::

    python -m voice_motion --audio voice.mp3 --script script.txt --output out.mp4

Optional: ``--config theme.json`` for theme colours/font/logo, plus flags
that override individual config values. Run with ``--help`` for all options.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterator
from pathlib import Path

from PIL import Image

from .encode import FFmpegError, encode_video, probe_duration
from .render import FrameRenderer
from .script import assign_timings, parse_script
from .theme import Theme


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="voice-motion",
        description=(
            "Turn a voice-over + subtitle script into a vertical "
            "motion-graphics video (1080x1920, Arabic-first subtitles)."
        ),
    )
    parser.add_argument("--audio", required=True, help="Voice-over audio file (mp3/wav/m4a/...)")
    parser.add_argument("--script", required=True, help="Subtitle script text file (UTF-8)")
    parser.add_argument("--output", required=True, help="Output MP4 path")
    parser.add_argument("--config", help="JSON theme config file (colours, font, logo, ...)")
    parser.add_argument("--font", dest="font_path", help="Path to a .ttf/.otf font (e.g. Tajawal-Bold)")
    parser.add_argument("--font-size", type=int, help="Subtitle font size in px (default 72)")
    parser.add_argument("--background", help="Background colour #RRGGBB")
    parser.add_argument("--background-alt", help="Centre-glow colour #RRGGBB")
    parser.add_argument("--accent", help="Accent/gold colour #RRGGBB (highlighted keywords)")
    parser.add_argument("--text-color", help="Subtitle text colour #RRGGBB")
    parser.add_argument("--logo", dest="logo_path", help="Logo image for the end card")
    parser.add_argument(
        "--end-card-seconds", type=float,
        help="End-card duration when a logo is given (default 2.0)",
    )
    parser.add_argument("--fps", type=int, help="Frames per second (default 30)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        theme = Theme.from_config_file(args.config) if args.config else Theme()
        theme.apply_overrides(
            font_path=args.font_path,
            font_size=args.font_size,
            background=args.background,
            background_alt=args.background_alt,
            accent=args.accent,
            text_color=args.text_color,
            logo_path=args.logo_path,
            end_card_seconds=args.end_card_seconds,
            fps=args.fps,
        )

        audio_path = Path(args.audio)
        if not audio_path.is_file():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")
        script_path = Path(args.script)
        if not script_path.is_file():
            raise FileNotFoundError(f"Script file not found: {script_path}")
        if theme.logo_path and not Path(theme.logo_path).is_file():
            raise FileNotFoundError(f"Logo file not found: {theme.logo_path}")

        lines = parse_script(script_path.read_text(encoding="utf-8"))
        audio_duration = probe_duration(audio_path)
        assign_timings(lines, audio_duration)

        end_card = theme.end_card_seconds if theme.logo_path else 0.0
        total_duration = audio_duration + end_card
        renderer = FrameRenderer(theme, lines, total_duration)
        frame_count = int(round(total_duration * theme.fps))

        def frames() -> Iterator[Image.Image]:
            for i in range(frame_count):
                yield renderer.frame(i / theme.fps, audio_duration)

        print(
            f"Rendering {frame_count} frames "
            f"({theme.width}x{theme.height} @ {theme.fps}fps, "
            f"{total_duration:.1f}s, {len(lines)} subtitle lines)..."
        )
        encode_video(
            frames,
            theme=theme,
            audio_path=audio_path,
            output_path=args.output,
            total_duration=total_duration,
            audio_pad_seconds=end_card,
        )
    except (FileNotFoundError, ValueError, FFmpegError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Done: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
