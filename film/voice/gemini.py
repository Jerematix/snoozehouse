"""gemini.py: the voice of the film. Use a single designed voice and one short style direction per scene.
GEMINI_ENV names the file that holds the key; it is read here and never printed. Words are timed by listening to the result."""
import base64, difflib, json, os, pathlib, re, subprocess, sys, urllib.request, urllib.error
H = pathlib.Path(__file__).parent; OUT = H / "en"; OUT.mkdir(exist_ok=True)
KEY = next(l.split("=", 1)[1].strip().strip("\"'") for l in open(os.path.expanduser(os.environ["GEMINI_ENV"])) if l.startswith("GOOGLE_GEMINI_API_KEY="))
def call(path, body):
    r = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/" + path, json.dumps(body).encode(), {"x-goog-api-key": KEY, "Content-Type": "application/json"})
    try: return json.load(urllib.request.urlopen(r, timeout=180))
    except urllib.error.HTTPError as e: sys.exit(f"{path}: {e.code} {e.read().decode()[:600]}")
M = "gemini-3.8-flash-tts"; vf = H / "voice-id.txt"
if sys.argv[1] == "design":
    v = call("voices", {"store": True, "voice": {"model": M, "type": "prompted", "display_name": "Film narrator", "gender": "male", "language_code": "en-GB", "prompted": {"input": "A relaxed, curious documentary narrator in his late 30s with a warm, slightly husky low voice and a light, neutral British accent. He sounds like a sharp engineer telling a friend about something he is quietly proud of: conversational, dry humour, close to the microphone, never like an advert."}}})
    vf.write_text(v["id"]); (H / "sample.wav").write_bytes(base64.b64decode(v["sample_audio"]["data"])); print("voice made"); sys.exit()
lines = json.loads((H / "lines.json").read_text()); only = set(sys.argv[2:]); T = json.loads((OUT / "timings.json").read_text()) if (OUT / "timings.json").exists() else {}
T = {line["id"]: T[line["id"]] for line in lines if line["id"] in T}
import numpy as np; from faster_whisper import WhisperModel
W = WhisperModel("small.en", compute_type="int8"); sound = lambda f: np.frombuffer(subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", f, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"]), np.float32); norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())
for l in lines:
    if only and l["id"] not in only: continue
    part = {"type": "text", "text": l["say"]} | ({"annotations": [{"type": "speech_metadata", "style": l["style"]}]} if l.get("style") else {})
    d = call("interactions", {"model": M, "input": [{"type": "user_input", "content": [part]}], "response_format": {"type": "audio"}, "generation_config": {"speech_config": [{"voice": vf.read_text()}]}})
    a = [c for s in d["steps"] if s["type"] == "model_output" for c in s["content"] if c["type"] == "audio"][-1]["data"]; raw = OUT / "raw.wav"; raw.write_bytes(base64.b64decode(a)); f = OUT / f"{l['id']}.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-af", "silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse,loudnorm=I=-18:TP=-2,aresample=48000", f], check=True)
    heard = [(w.word.strip(), w.start, w.end) for s in W.transcribe(sound(f), word_timestamps=True, initial_prompt=l["text"]["en"])[0] for w in s.words]; dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))
    want = l["text"]["en"].split(); at = [None] * len(want)
    for i, j, n in difflib.SequenceMatcher(None, [norm(w) for w in want], [norm(h[0]) for h in heard], False).get_matching_blocks():
        for k in range(n): at[i + k] = heard[j + k][1:]
    for i in range(len(want)):  # words written differently than heard share the gap they are in
        if at[i] is None:
            j = next((k for k in range(i, len(want)) if at[k]), None); a0 = at[i - 1][1] if i else 0.0; b0 = at[j][0] if j is not None else dur; n = (j if j is not None else len(want)) - i; at[i] = (a0, a0 + max(.05, (b0 - a0) / n))
    T[l["id"]] = {"dur": dur, "words": [[w, round(a, 3), round(b, 3)] for w, (a, b) in zip(want, at)]}
    print(l["id"], round(dur, 2), "heard:", " ".join(h[0] for h in heard), flush=True)
(OUT / "raw.wav").unlink(missing_ok=True); (OUT / "timings.json").write_text(json.dumps(T))
