# Examples

`script.txt` in this folder is a small Arabic example script. To try it,
you need any short voice-over audio file. If you don't have one handy, you
can generate 9 seconds of test tone with ffmpeg:

```bash
ffmpeg -f lavfi -i "sine=frequency=440:duration=9" -q:a 5 voice.mp3
```

Then, from the project root:

```bash
python -m voice_motion --audio voice.mp3 --script examples/script.txt --output out.mp4
```

For a real video, replace `voice.mp3` with your own recording and edit
`script.txt` so each line matches what you say. Lines with a
`[start-end]` prefix appear at exactly those seconds; lines without one
share the remaining audio time in proportion to their length.
