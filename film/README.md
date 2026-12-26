# Snoozehouse

[Watch the English film](out/master_16x9.mp4) (2:42, 1080p60). Captions appear in the video and in [captions.srt](out/captions.srt). The voice uses Gemini 3.8 Flash TTS, directed line by line in [lines.json](voice/lines.json). Rendering reuses the recorded voice and timing files.

Read [the sources](SOURCES.md) for what was measured, what was animated and which runs are separate. From this directory, rebuild the data, render and check the result with

```sh
python3 tools/scale_data.py
node tools/render.mjs . --out out/master_16x9.mp4 --srt out/captions.srt
node tools/verify.mjs . --master out/master_16x9.mp4 --tokens brand/tokens.json --report out/verify.json --t 137
```

The first command validates all six reports in [results/scale](../results/scale) and generates `scale.json`. A missing marker, a write visible in the original, a changed worker count or inconsistent scan results stop the build. The renderer also uses the older `data.json` for the separate autoscaling and failover sequences.

The [delivered file](out/verify.json) passed the frame, loudness, flash and declared contrast checks. We also decoded the full MP4, matched the 305 caption words to the script and checked the final mix locally with Whisper small.en. The local transcription had 97.9% ordered word similarity after stripping punctuation. The standard verification command above runs the visual and loudness checks without sending audio to a transcription service.
