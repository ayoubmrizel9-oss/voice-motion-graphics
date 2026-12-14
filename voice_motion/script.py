"""Parsing of the subtitle script file.

Script format
-------------
One subtitle line per line of text. Blank lines and lines starting with
``#`` are ignored. Two optional features per line:

* Keyword highlight: wrap a word in asterisks, e.g. ``*النور*``, and it is
  rendered in the theme's accent (gold) colour. Several words may be
  highlighted on the same line.
* Explicit timing: prefix the line with ``[start-end]`` in seconds, e.g.
  ``[0.0-3.5] أول سطر``. Lines without a timing prefix share the audio
  duration automatically (see :func:`assign_timings`).

Example::

    # تعليق — يتم تجاهله
    [0.0-3.0] مرحبا بكم في *قناتنا*
    هذا سطر بدون توقيت
    [6.5-9.0] شكرا على *المشاهدة*
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_TIMING_RE = re.compile(r"^\[\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*\]\s*(.*)$")
_HIGHLIGHT_RE = re.compile(r"\*([^*]+)\*")


@dataclass
class Word:
    """A single word of a subtitle line, with its highlight flag."""

    text: str
    highlighted: bool = False


@dataclass
class SubtitleLine:
    """One subtitle line: its words and its time window in seconds."""

    words: list[Word]
    start: float | None = None
    end: float | None = None

    @property
    def plain_text(self) -> str:
        """The line as plain text, without highlight markup."""
        return " ".join(word.text for word in self.words)

    @property
    def weight(self) -> int:
        """Relative weight used to share untimed duration (character count)."""
        return max(1, len(self.plain_text))


def _parse_words(text: str) -> list[Word]:
    """Split *text* into words, honouring ``*highlight*`` markup.

    Markup may cover several words: ``*كلمتان معا*`` highlights both.
    """
    words: list[Word] = []
    pos = 0
    for match in _HIGHLIGHT_RE.finditer(text):
        for token in text[pos : match.start()].split():
            words.append(Word(token, highlighted=False))
        for token in match.group(1).split():
            words.append(Word(token, highlighted=True))
        pos = match.end()
    for token in text[pos:].split():
        words.append(Word(token, highlighted=False))
    return words


def parse_script(text: str) -> list[SubtitleLine]:
    """Parse script file contents into a list of :class:`SubtitleLine`.

    Raises :class:`ValueError` if the script contains no subtitle lines or a
    timing prefix is invalid (end before start).
    """
    lines: list[SubtitleLine] = []
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        start = end = None
        match = _TIMING_RE.match(stripped)
        if match:
            start, end = float(match.group(1)), float(match.group(2))
            if end <= start:
                raise ValueError(
                    f"Invalid timing [{start}-{end}] in line: {raw!r} "
                    "(end must be after start)"
                )
            stripped = match.group(3).strip()
        words = _parse_words(stripped)
        if words:
            lines.append(SubtitleLine(words=words, start=start, end=end))
    if not lines:
        raise ValueError("The script contains no subtitle lines.")
    return lines


def assign_timings(lines: list[SubtitleLine], audio_duration: float) -> None:
    """Give every line a concrete ``start``/``end`` window, in place.

    Lines with explicit timings keep them. Untimed lines share the remaining
    time in proportion to their character count: a line twice as long gets
    roughly twice the screen time. Untimed lines are placed in the gaps
    around timed ones in script order — the simple, predictable rule is:

    * If no line is timed, the whole audio is shared by weight.
    * If some lines are timed, untimed lines before the first timed line
      share ``[0, first_start]``, untimed lines after the last timed line
      share ``[last_end, audio_duration]``, and untimed lines between two
      timed lines share the gap between them. A gap with no room falls back
      to a minimal 0.1s slot per line so nothing disappears.
    """
    if audio_duration <= 0:
        raise ValueError(f"Audio duration must be positive, got {audio_duration}")

    def share(group: list[SubtitleLine], lo: float, hi: float) -> None:
        if not group:
            return
        if hi - lo < 0.1 * len(group):
            hi = lo + 0.1 * len(group)
        total_weight = sum(line.weight for line in group)
        cursor = lo
        for line in group:
            span = (hi - lo) * line.weight / total_weight
            line.start, line.end = cursor, cursor + span
            cursor += span

    timed_indexes = [i for i, line in enumerate(lines) if line.start is not None]
    if not timed_indexes:
        share(lines, 0.0, audio_duration)
        return

    first, last = timed_indexes[0], timed_indexes[-1]
    share(lines[:first], 0.0, lines[first].start or 0.0)
    share(lines[last + 1 :], lines[last].end or audio_duration, audio_duration)
    # Untimed runs between consecutive timed lines share their gap.
    for a, b in zip(timed_indexes, timed_indexes[1:]):
        if b - a > 1:
            share(lines[a + 1 : b], lines[a].end or 0.0, lines[b].start or 0.0)
