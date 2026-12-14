# voice-motion-graphics

> أداة بسيطة تحوّل تعليقك الصوتي وملف نصي فيه سطور الترجمة إلى فيديو
> عمودي (1080×1920) بحركات بسيطة: نص كبير وواضح، كلمات مفتاحية باللون
> الذهبي، وإطار مزخرف — مناسب للريلز والشورتس، ويدعم العربية بشكل صحيح.

Turn a voice-over recording plus a plain-text subtitle script into a
vertical motion-graphics video (1080×1920, 30 fps) — big clear subtitles,
gold-highlighted keywords, a gentle pulsing ring, a progress bar, and an
optional logo end card. Built for Arabic-first short-form video (Reels,
Shorts, TikTok), but works with any language.

## Features

- **Arabic-first subtitles** with correct letter shaping and right-to-left
  layout (via Pillow + libraqm, with an `arabic-reshaper`/`python-bidi`
  fallback for Pillow builds without raqm).
- **Keyword highlighting**: wrap a word in `*asterisks*` and it renders in
  the accent colour.
- **Flexible timing**: give exact `[start-end]` timings per line, or let
  the tool share the audio duration across lines in proportion to their
  length.
- **Themeable**: emerald green + gold by default; colours, font, and logo
  are configurable via a JSON config file or CLI flags.
- **Clean audio**: your voice-over is loudness-normalised (ffmpeg
  `loudnorm`) when supported; no music is ever added.

## Requirements

- Python 3.10+
- [ffmpeg](https://ffmpeg.org/download.html) (includes `ffprobe`) on your PATH
- Pillow (see `requirements.txt`)

## Install

```bash
git clone <this-repo-url>
cd voice-motion-graphics
pip install -r requirements.txt
```

### Fonts

No font is bundled. The tool auto-detects common system fonts (Noto Sans
Arabic, DejaVu Sans, Liberation Sans, Arial). For the best Arabic look,
download **Tajawal** or **Cairo** (free, OFL-licensed) from
[Google Fonts](https://fonts.google.com/?query=tajawal) and pass the bold
weight explicitly:

```bash
--font /path/to/Tajawal-Bold.ttf
```

## Usage

```bash
python -m voice_motion --audio voice.mp3 --script script.txt --output out.mp4
```

With a theme config and a logo end card:

```bash
python -m voice_motion --audio voice.mp3 --script script.txt --output out.mp4 \
    --config theme.json --logo logo.png
```

Run `python -m voice_motion --help` for all flags.

## Script format

One subtitle line per line of text. Blank lines and `#` comments are
ignored.

```text
# الكلمة بين نجمتين تظهر بالذهبي، والتوقيت اختياري
أهلا وسهلا بكم في *قناتنا*
اليوم سنتعلم شيئا *جديدا* ومفيدا
[6.0-9.0] شكرا لكم على *المشاهدة* والدعم
```

- `*word*` — highlight a keyword (several words and several highlights per
  line are fine).
- `[start-end]` — optional timing prefix in seconds. Untimed lines share
  the remaining time around timed lines in proportion to their character
  count, so longer lines stay on screen longer.

See [`examples/`](examples/) for a runnable example.

## Theme config

A JSON file; every key is optional, and CLI flags override it:

```json
{
  "background": "#06392b",
  "background_alt": "#0a4d3a",
  "accent": "#f4b942",
  "text_color": "#ffffff",
  "font_path": "/path/to/Tajawal-Bold.ttf",
  "font_size": 72,
  "logo_path": "logo.png",
  "end_card_seconds": 2.0,
  "fps": 30
}
```

When a logo is given, it fades in as an end card after the voice-over ends
(the audio is padded with silence for that duration).

## How it works

Frames are rendered with Pillow (gradient background, decorative frame,
word-by-word subtitle layout so highlighted words can be coloured without
breaking Arabic letter joining) and piped to ffmpeg, which encodes H.264
video and muxes your audio. Rendering 1080×1920 at 30 fps in pure Python
takes a while for long videos — this tool is aimed at short clips
(under ~2 minutes).

## Roadmap ideas

- Per-line icon/emoji or image slot above the subtitle
- Word-by-word karaoke-style highlighting synced to speech
- Automatic transcription + timing from the audio (e.g. Whisper)
- More animation presets (typewriter, bounce, underline sweep)
- Landscape (16:9) and square (1:1) output presets

Contributions and ideas are welcome — open an issue or a pull request.

## License

MIT — see [LICENSE](LICENSE).
