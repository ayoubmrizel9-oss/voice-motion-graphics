"""Frame rendering with Pillow.

Arabic text shaping
-------------------
Correct Arabic rendering needs contextual letter shaping and bidirectional
reordering. Two paths are supported, in order of preference:

1. **libraqm** (Pillow built with raqm): Pillow shapes the text itself when
   ``direction="rtl"`` is passed. This is the best path.
2. **arabic_reshaper + python-bidi** (optional dependencies): the text is
   reshaped/reordered in Python first, then drawn left-to-right.

Words are always drawn one by one. That is safe for Arabic because letters
only join *within* a word, never across the space between words — and it is
what allows a highlighted keyword to be drawn in a different colour.

Animation per subtitle line: the text fades and slides in over the first
0.35 seconds, a soft gold ring pulses gently behind the text block, and a
thin progress bar at the bottom tracks overall playback. A subtle double
frame with diamond corners decorates every frame.
"""

from __future__ import annotations

import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, features

from .script import SubtitleLine, Word
from .theme import Theme

RAQM_AVAILABLE = features.check("raqm")

# Common font locations, best Arabic coverage first. Users can always pass
# --font explicitly (Tajawal / Cairo from Google Fonts are recommended).
_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoKufiArabic-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",  # macOS
    "C:/Windows/Fonts/arialbd.ttf",  # Windows
]


def find_font(explicit_path: str | None) -> str:
    """Resolve the font file to use, with a clear error if none is found."""
    if explicit_path:
        if not Path(explicit_path).is_file():
            raise FileNotFoundError(f"Font file not found: {explicit_path}")
        return explicit_path
    env_font = os.environ.get("VOICE_MOTION_FONT")
    if env_font and Path(env_font).is_file():
        return env_font
    for candidate in _FONT_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    raise FileNotFoundError(
        "No usable font found automatically. Download an Arabic font such as "
        "Tajawal or Cairo from Google Fonts (fonts.google.com) and pass it "
        "with --font /path/to/font.ttf"
    )


def _is_arabic(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" for ch in text)


def _shape_fallback(text: str) -> str:
    """Reshape Arabic text for Pillow builds without libraqm."""
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
    except ImportError:
        raise RuntimeError(
            "This Pillow build has no libraqm support, so Arabic shaping "
            "needs the optional fallback packages. Install them with:\n"
            "    pip install arabic-reshaper python-bidi\n"
            "or install a Pillow build with raqm support."
        ) from None
    return get_display(arabic_reshaper.reshape(text))


class TextRenderer:
    """Measures and draws subtitle lines, word by word, RTL or LTR."""

    def __init__(self, theme: Theme):
        self.theme = theme
        self.font_path = find_font(theme.font_path)
        self.font = ImageFont.truetype(self.font_path, theme.font_size)
        ascent, descent = self.font.getmetrics()
        self.line_height = int((ascent + descent) * 1.35)
        self.space_width = self._measure(" ")

    def _prepare(self, word: str) -> str:
        """Return the string as it should be handed to Pillow."""
        if RAQM_AVAILABLE or not _is_arabic(word):
            return word
        return _shape_fallback(word)

    def _measure(self, word: str) -> float:
        prepared = self._prepare(word)
        if RAQM_AVAILABLE and _is_arabic(word):
            return self.font.getlength(prepared, direction="rtl")
        return self.font.getlength(prepared)

    def wrap(self, words: list[Word], max_width: float) -> list[list[Word]]:
        """Greedy word wrap into visual rows no wider than *max_width*."""
        rows: list[list[Word]] = []
        current: list[Word] = []
        current_width = 0.0
        for word in words:
            word_width = self._measure(word.text)
            extra = word_width if not current else self.space_width + word_width
            if current and current_width + extra > max_width:
                rows.append(current)
                current, current_width = [word], word_width
            else:
                current.append(word)
                current_width += extra
        if current:
            rows.append(current)
        return rows

    def render_line_layer(self, line: SubtitleLine) -> Image.Image:
        """Render one subtitle line to a transparent RGBA layer.

        The layer is cached by the caller and composited per frame with
        varying alpha/offset for the fade/slide-in animation.
        """
        theme = self.theme
        max_width = theme.width * 0.84
        rows = self.wrap(line.words, max_width)
        rtl = _is_arabic(line.plain_text)

        row_widths = [
            sum(self._measure(w.text) for w in row)
            + self.space_width * max(0, len(row) - 1)
            for row in rows
        ]
        layer_w = int(max(row_widths)) + 8
        layer_h = self.line_height * len(rows) + 8
        layer = Image.new("RGBA", (layer_w, layer_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)

        content_width = max(row_widths)
        for row_index, (row, row_width) in enumerate(zip(rows, row_widths)):
            y = 4 + row_index * self.line_height
            if rtl:
                # Right-align rows: first word starts at the layer's right
                # edge; walk leftwards.
                x = 4 + content_width
                for word in row:
                    width = self._measure(word.text)
                    x -= width
                    self._draw_word(draw, word, x, y, rtl=True)
                    x -= self.space_width
            else:
                x = 4.0
                for word in row:
                    self._draw_word(draw, word, x, y, rtl=False)
                    x += self._measure(word.text) + self.space_width
        return layer

    def _draw_word(
        self, draw: ImageDraw.ImageDraw, word: Word, x: float, y: float, rtl: bool
    ) -> None:
        color = self.theme.accent_rgb if word.highlighted else self.theme.text_rgb
        prepared = self._prepare(word.text)
        kwargs = {}
        if RAQM_AVAILABLE and rtl and _is_arabic(word.text):
            kwargs["direction"] = "rtl"
        # Soft shadow first, then the word itself.
        draw.text((x + 2, y + 3), prepared, font=self.font, fill=(0, 0, 0, 160), **kwargs)
        draw.text((x, y), prepared, font=self.font, fill=color + (255,), **kwargs)


def _lerp_color(
    a: tuple[int, int, int], b: tuple[int, int, int], t: float
) -> tuple[int, int, int]:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))  # type: ignore[return-value]


def make_background(theme: Theme) -> Image.Image:
    """Static background: vertical gradient, centre glow, decorative frame."""
    width, height = theme.width, theme.height
    bg = Image.new("RGB", (width, height), theme.background_rgb)
    draw = ImageDraw.Draw(bg, "RGBA")

    # Vertical gradient: lighter at the centre band, darker at the edges.
    for y in range(height):
        t = 1.0 - abs(y - height / 2) / (height / 2)  # 1 at centre, 0 at edges
        color = _lerp_color(theme.background_rgb, theme.background_alt_rgb, t * 0.85)
        draw.line([(0, y), (width, y)], fill=color)

    # Soft radial glow behind where the text sits.
    cx, cy = width // 2, int(height * 0.52)
    for radius in range(560, 0, -16):
        alpha = int(11 * (1 - radius / 560))
        draw.ellipse(
            [cx - radius, cy - radius, cx + radius, cy + radius],
            fill=theme.accent_rgb + (alpha,),
        )

    # Decorative double frame with diamond corners.
    accent = theme.accent_rgb
    draw.rectangle([36, 36, width - 37, height - 37], outline=accent + (200,), width=3)
    draw.rectangle([54, 54, width - 55, height - 55], outline=accent + (90,), width=1)
    for cxr, cyr in [(36, 36), (width - 37, 36), (36, height - 37), (width - 37, height - 37)]:
        r = 14
        draw.polygon(
            [(cxr, cyr - r), (cxr + r, cyr), (cxr, cyr + r), (cxr - r, cyr)],
            fill=accent + (255,),
        )
    return bg


class FrameRenderer:
    """Composes full frames for a given timestamp."""

    FADE_SECONDS = 0.35

    def __init__(self, theme: Theme, lines: list[SubtitleLine], total_duration: float):
        self.theme = theme
        self.lines = lines
        self.total_duration = total_duration
        self.background = make_background(theme)
        self.text = TextRenderer(theme)
        self._layer_cache: dict[int, Image.Image] = {}
        self._logo: Image.Image | None = None
        if theme.logo_path:
            logo = Image.open(theme.logo_path).convert("RGBA")
            max_w = int(theme.width * 0.55)
            if logo.width > max_w:
                logo = logo.resize(
                    (max_w, int(logo.height * max_w / logo.width)), Image.LANCZOS
                )
            self._logo = logo

    def _line_at(self, t: float) -> tuple[int, SubtitleLine] | None:
        for index, line in enumerate(self.lines):
            if line.start is not None and line.end is not None and line.start <= t < line.end:
                return index, line
        return None

    def frame(self, t: float, audio_duration: float) -> Image.Image:
        """Render the frame at time *t* seconds (RGB, theme size)."""
        theme = self.theme
        img = self.background.copy()
        draw = ImageDraw.Draw(img, "RGBA")

        in_end_card = (
            self._logo is not None and t >= audio_duration
        )
        if in_end_card:
            self._draw_end_card(img, t - audio_duration)
        else:
            found = self._line_at(t)
            if found is not None:
                index, line = found
                self._draw_subtitle(img, draw, index, line, t)

        # Progress bar along the bottom, inside the frame.
        progress = min(1.0, t / self.total_duration) if self.total_duration else 0.0
        bar_y = theme.height - 92
        draw.rounded_rectangle(
            [90, bar_y, theme.width - 90, bar_y + 10], radius=5, fill=(255, 255, 255, 45)
        )
        if progress > 0:
            draw.rounded_rectangle(
                [90, bar_y, 90 + (theme.width - 180) * progress, bar_y + 10],
                radius=5,
                fill=theme.accent_rgb + (255,),
            )
        return img

    def _draw_subtitle(
        self,
        img: Image.Image,
        draw: ImageDraw.ImageDraw,
        index: int,
        line: SubtitleLine,
        t: float,
    ) -> None:
        theme = self.theme
        if index not in self._layer_cache:
            self._layer_cache[index] = self.text.render_line_layer(line)
        layer = self._layer_cache[index]

        # Fade + slide-in during the first FADE_SECONDS of the line.
        elapsed = t - (line.start or 0.0)
        fade = min(1.0, elapsed / self.FADE_SECONDS)
        ease = 1.0 - (1.0 - fade) ** 3
        y_offset = int((1.0 - ease) * 46)

        cx, cy = theme.width // 2, int(theme.height * 0.52)

        # Gently pulsing ring behind the text block.
        ring_r = max(layer.width, layer.height) // 2 + 90 + int(10 * math.sin(t * 2.2))
        draw.ellipse(
            [cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r],
            outline=theme.accent_rgb + (int(70 * ease),),
            width=3,
        )

        if ease < 1.0:
            alpha = layer.getchannel("A").point(lambda a: int(a * ease))
            layer = layer.copy()
            layer.putalpha(alpha)
        img.paste(
            layer,
            (cx - layer.width // 2, cy - layer.height // 2 + y_offset),
            layer,
        )

    def _draw_end_card(self, img: Image.Image, elapsed: float) -> None:
        assert self._logo is not None
        theme = self.theme
        fade = min(1.0, elapsed / 0.5)
        logo = self._logo
        if fade < 1.0:
            logo = logo.copy()
            logo.putalpha(logo.getchannel("A").point(lambda a: int(a * fade)))
        img.paste(
            logo,
            ((theme.width - logo.width) // 2, (theme.height - logo.height) // 2),
            logo,
        )
