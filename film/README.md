# The video
`out/master_16x9.mp4` (2:26, English, captions burned in and as `out/captions.srt`). A street at night: each house is a database, light on means awake.
Tested: same frame twice, loudness, flashes, contrast, words understood in the final mix (`out/verify.json`). Voice: `voice/gemini.py` with
Gemini 3.8 Flash TTS, directed line by line in `voice/lines.json`. 
Render: `node tools/render.mjs . --out out/master_16x9.mp4 --srt out/captions.srt`
