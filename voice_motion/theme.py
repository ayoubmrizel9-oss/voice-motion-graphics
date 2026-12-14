"""Visual theme and configuration.

The default theme is an emerald-green background with gold accents and white
subtitle text. Every value can be overridden from a JSON config file or CLI
flags (see ``cli.py``). Colours are ``#RRGGBB`` hex strings.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, fields
from pathlib import Path


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    """Convert ``"#RRGGBB"`` (or ``"RRGGBB"``) to an ``(r, g, b)`` tuple."""
    text = value.strip().lstrip("#")
    if len(text) != 6:
        raise ValueError(f"Invalid colour {value!r}: expected #RRGGBB")
    try:
        return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))
    except ValueError:
        raise ValueError(f"Invalid colour {value!r}: expected #RRGGBB") from None


@dataclass
class Theme:
    """All visual settings for one render."""

    width: int = 1080
    height: int = 1920
    fps: int = 30
    background: str = "#06392b"  # deep emerald green
    background_alt: str = "#0a4d3a"  # lighter emerald, for the radial glow
    accent: str = "#f4b942"  # gold: highlighted keywords, frame, ring
    text_color: str = "#ffffff"
    font_path: str | None = None  # None = auto-detect a system font
    font_size: int = 72
    logo_path: str | None = None  # optional end-card logo image
    end_card_seconds: float = 2.0

    @classmethod
    def from_config_file(cls, path: str | Path) -> "Theme":
        """Load a theme from a JSON file; unknown keys are an error.

        Example config::

            {
              "background": "#101820",
              "accent": "#ffd166",
              "font_path": "/path/to/Tajawal-Bold.ttf",
              "logo_path": "logo.png"
            }
        """
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"Config file {path} must contain a JSON object.")
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ValueError(
                f"Unknown config key(s) in {path}: {', '.join(unknown)}. "
                f"Valid keys: {', '.join(sorted(known))}"
            )
        return cls(**data)

    def apply_overrides(self, **overrides: object) -> "Theme":
        """Apply non-``None`` overrides (typically from CLI flags) in place."""
        for key, value in overrides.items():
            if value is not None:
                setattr(self, key, value)
        return self

    # -- resolved RGB colours -------------------------------------------------
    @property
    def background_rgb(self) -> tuple[int, int, int]:
        return hex_to_rgb(self.background)

    @property
    def background_alt_rgb(self) -> tuple[int, int, int]:
        return hex_to_rgb(self.background_alt)

    @property
    def accent_rgb(self) -> tuple[int, int, int]:
        return hex_to_rgb(self.accent)

    @property
    def text_rgb(self) -> tuple[int, int, int]:
        return hex_to_rgb(self.text_color)
