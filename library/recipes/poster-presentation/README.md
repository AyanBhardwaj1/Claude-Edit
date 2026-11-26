# Recipe: poster (or slide) presentation with a webcam beside it

Made for the SDS 321 final project video (approved by the user, 2026-11-26): a 1920x1080 video with the poster on the
left (Ken Burns zooms to each section as it's discussed), the speaker's webcam cropped 300x400 on the face in the right
column, research cards and number badges cued to the words, a cutaway slot above the webcam, captions from what was
actually said, and faint music ducked under the voice. Lessons from it: `.claude/skills/edit-reel/lessons.md`
("SDS 321 poster video").

Run from the project folder (`projects/<name>/`), with the takes in `raw/` and `work/transcript.json` made by
`editor transcribe` (all takes, in order) + `editor retext` (corrected text) + `editor plan --max-gap 0.4`:

1. `python3 faces.py`: median face box per take -> work/build/faces.json (alt2 cascade + equalizeHist: glasses-proof)
2. `python3 build_av.py`: each take's segments, a pause after each take (live webcam: ping-pong of the silent second
   after it), 6-frame dissolves -> face.mp4 (300x400), voice_raw.wav, timeline.json (every word's output time).
   INTRO / GAP / OUTRO set the length: reach a target length with pauses, never by slowing speech.
3. `./master_voice.sh`: voice to -16 LUFS (light denoise, de-ess, gentle compression, 2-pass loudnorm)
4. `python3 compose.py --poster poster.png --music song.mp3 --out out/final.mp4` (`--stills 10,45` for check frames)

What's specific to a video (edit it for the next one): the cue phrases, card files and badge texts in compose.py
(`card(...)`, `badge(...)`, `zooms`), the section rects in work/build/sections.json (normalized [x, y, w, h] on the
poster), the take list and `tails` in build_av.py. `placeholder_poster.py` draws a labelled stand-in while the real
poster is missing. Rules kept: the face visible in every frame, a card never covers the section being discussed (it
sits in the opposite corner and the section moves to the other half), no card in the last 3 s, music ~21 dB under the
voice.
