# Snoozehouse

[Watch the English film](out/master_16x9.mp4) (2:53, 1080p60) or [follow the recorded run](out/proof.mp4) (26 s, 1080p24, silent). [Captions](out/captions.srt) are also burned into the main video.

The main film uses one designed Gemini 3.8 Flash TTS voice. [Each scene](voice/lines.json) gets a short direction about the person the narrator is addressing and what to notice. The narrator speaks connected sentences without inline breathing or stress tags. We selected alternate takes for the walkthrough, readback, scaling, fork and sign-off and timed the animation to the spoken words. The render uses existing recordings and needs no API key.

See [the sources](SOURCES.md) for what was measured, what was animated and which runs are separate. From this directory use Python 3, Node 24, Chrome and FFmpeg to build both films locally.

```sh
python3 tools/scale_data.py
python3 ../demo/replay.py --film
node tools/render.mjs . --workers 6 --out out/master_16x9.mp4 --srt out/captions.srt
node tools/render.mjs proof.html --no-audio --workers 2 --fps 24 --out out/proof.mp4
node tools/verify.mjs . --master out/master_16x9.mp4 --tokens brand/tokens.json --report out/verify.json --t 88
```

The first command validates all six reports in [results/scale](../results/scale) and generates `scale.json`. The next validates the sequence of observations, SQL, marker, disk and machine changes in [the recording](../results/proof/cluster.ndjson) and combines it with the original keeper log excerpt in `trace.json`. The renderer also uses the older `data.json` for the separate autoscaling and failover sequences.

The [verification report](out/verify.json) includes a frame rendered twice, loudness, flashes and declared contrast pairs. We also decoded both videos in full, checked the 406 caption words against the script and transcribed the final mix locally with Whisper small.en. The last command above runs the standard checks without the extra local speech and subtitle checks.

Whisper small.en transcribed “virtax” as “Vertex” in the unprompted mix. It also chose that spelling for two alternative readings of the sign-off, including one explicitly split into two syllables. We kept the conversational take. Use the supplied captions for the brand spelling.
