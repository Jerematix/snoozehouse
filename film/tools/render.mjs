#!/usr/bin/env node
// render.mjs — the render contract, machine side. Zero npm dependencies: Chrome over the DevTools protocol (Node's
// built-in WebSocket), a tiny static server, ffmpeg.
//
//   node render.mjs <film-dir> --out out/master_16x9.mp4 [--format 16x9|9x16|1x1] [--motion full|reduced] [--lang en]
//                   [--fps 60] [--workers 6] [--crf 16] [--from 0] [--to <s>] [--no-audio] [--srt out/captions.srt]
//   node render.mjs <film-dir> --frame 12.5 --png out/f.png [--format …]     one frame (determinism checks)
//   node render.mjs <film-dir> --stills beats|t1,t2,… --stills-dir out/stills [--contact out/contact.png] [--width 390]
//   node render.mjs <film-dir> --audio-only out/mix.wav                        the sound, loudness-normalised
//   node render.mjs <film-dir> --timeline out/timeline.json                    the TIMELINE as JSON (with any of the above)
//
// The page is <film-dir>/film.html (or the file given). It must set window.__ready and implement window.__seek(t),
// window.TIMELINE (duration, fps, beats), window.__renderAudio / __wavChunk and window.__srt — lib/runtime.js does.
// Frames: t = n / fps, PNG screenshots piped to ffmpeg (libx264, crf 16, yuv420p). Audio: rendered offline in the page,
// then two-pass loudnorm to -16 LUFS integrated, true peak ≤ -1.5 dBTP (target -3.0: a peaky voice mix cannot stay in
// loudnorm's linear mode, and the dynamic mode plus AAC can overshoot by more than a decibel).
import { spawn, spawnSync } from 'node:child_process';
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const argv = process.argv.slice(2);
const opt = { _: [] };
for (let i = 0; i < argv.length; i++) {
  const a = argv[i];
  if (a.startsWith('--')) { const k = a.slice(2); const v = argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[++i] : true; opt[k] = v; } else opt._.push(a);
}
if (!opt._[0]) { console.error('usage: render.mjs <film-dir|film.html> --out out.mp4 [options]'); process.exit(2); }
const target = path.resolve(opt._[0]);
const ROOT = fs.statSync(target).isDirectory() ? target : path.dirname(target);
const PAGE = fs.statSync(target).isDirectory() ? 'film.html' : path.basename(target);
const FORMAT = opt.format || '16x9';
const SIZE = { '16x9': [1920, 1080], '9x16': [1080, 1920], '1x1': [1080, 1080] }[FORMAT];
if (!SIZE) { console.error(`unknown format ${FORMAT}`); process.exit(2); }
const FPS = Number(opt.fps || 60);
const QUERY = new URLSearchParams({ format: FORMAT, motion: opt.motion || 'full', lang: opt.lang || 'en', ...(opt.query ? Object.fromEntries(new URLSearchParams(opt.query)) : {}) }).toString();
const log = (...a) => console.error('[render]', ...a);

// ── static server ─────────────────────────────────────────────────────────────────────────────────────────────
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.svg': 'image/svg+xml', '.webp': 'image/webp', '.woff2': 'font/woff2', '.woff': 'font/woff', '.ttf': 'font/ttf', '.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.m4a': 'audio/mp4', '.ogg': 'audio/ogg' };
const server = http.createServer((req, res) => {
  const p = path.join(ROOT, decodeURIComponent(new URL(req.url, 'http://x').pathname));
  if (!p.startsWith(ROOT) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { 'Content-Type': MIME[path.extname(p).toLowerCase()] || 'application/octet-stream', 'Cache-Control': 'no-store' });
  fs.createReadStream(p).pipe(res);
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const URL_ = `http://127.0.0.1:${server.address().port}/${PAGE}?${QUERY}`;

// ── Chrome ────────────────────────────────────────────────────────────────────────────────────────────────────
const CHROME = process.env.CHROME_PATH || [
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Chromium.app/Contents/MacOS/Chromium',
  '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
].find((p) => fs.existsSync(p));
if (!CHROME) { console.error('no Chrome found — set CHROME_PATH'); process.exit(2); }
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'explainer-chrome-'));
const chrome = spawn(CHROME, [
  '--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check',
  '--hide-scrollbars', '--mute-audio', '--force-color-profile=srgb', '--font-render-hinting=none', '--disable-lcd-text',
  '--disable-gpu', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows',
  '--disable-features=Translate,MediaRouter', '--autoplay-policy=no-user-gesture-required', 'about:blank',
], { stdio: ['ignore', 'ignore', 'pipe'] });
const wsUrl = await new Promise((resolve, reject) => {
  let buf = '';
  chrome.stderr.on('data', (d) => { buf += d; const m = buf.match(/DevTools listening on (ws:\/\/\S+)/); if (m) resolve(m[1]); });
  chrome.on('exit', (c) => reject(new Error(`chrome exited ${c}: ${buf.slice(-400)}`)));
  setTimeout(() => reject(new Error('chrome did not start')), 20000);
});

// ── a minimal CDP client (flattened sessions over the browser socket) ─────────────────────────────────────────
const ws = new WebSocket(wsUrl);
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let seq = 0;
const pending = new Map();
ws.onmessage = (ev) => {
  const msg = JSON.parse(typeof ev.data === 'string' ? ev.data : Buffer.from(ev.data).toString());
  if (msg.id && pending.has(msg.id)) { const { res, rej } = pending.get(msg.id); pending.delete(msg.id); msg.error ? rej(new Error(`${msg.error.message} ${msg.error.data || ''}`)) : res(msg.result); }
  else if (msg.method === 'Runtime.exceptionThrown') log('page error:', msg.params.exceptionDetails?.exception?.description || msg.params.exceptionDetails?.text);
  else if (msg.method === 'Runtime.consoleAPICalled' && opt.verbose) log('console:', msg.params.args.map((a) => a.value ?? a.description).join(' '));
};
const send = (method, params = {}, sessionId) => new Promise((res, rej) => { const id = ++seq; pending.set(id, { res, rej }); ws.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) })); });

async function openPage() {
  const { targetId } = await send('Target.createTarget', { url: 'about:blank', newWindow: true });
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
  const s = (m, p) => send(m, p, sessionId);
  await s('Page.enable'); await s('Runtime.enable');
  await s('Emulation.setDeviceMetricsOverride', { width: SIZE[0], height: SIZE[1], deviceScaleFactor: 1, mobile: false });
  await s('Emulation.setFocusEmulationEnabled', { enabled: true }).catch(() => {});
  await s('Page.navigate', { url: URL_ });
  const t0 = Date.now();
  for (;;) {
    const r = await s('Runtime.evaluate', { expression: 'window.__ready === true', returnByValue: true });
    if (r.result.value === true) break;
    if (Date.now() - t0 > 60000) throw new Error('page not ready after 60 s (window.__ready)');
    await new Promise((x) => setTimeout(x, 100));
  }
  const evalv = async (expression) => {
    const r = await s('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  const shot = async (t) => {
    await evalv(`window.__seek(${t})`);
    const { data } = await s('Page.captureScreenshot', { format: 'png', optimizeForSpeed: true, fromSurface: true });
    return Buffer.from(data, 'base64');
  };
  return { s, evalv, shot, close: () => send('Target.closeTarget', { targetId }) };
}

const run = (cmd, args, input) => {
  const r = spawnSync(cmd, args, { input, maxBuffer: 1 << 30 });
  if (r.status !== 0) throw new Error(`${cmd} ${args.join(' ')}\n${r.stderr}`);
  return r;
};
const ffmpegSink = (out, width, height) => {
  const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'png', '-i', '-',
    '-c:v', 'libx264', '-preset', opt.preset || 'medium', '-crf', String(opt.crf || 16), '-pix_fmt', 'yuv420p', '-r', String(FPS), '-movflags', '+faststart', out], { stdio: ['pipe', 'inherit', 'inherit'] });
  const write = (buf) => new Promise((r) => (ff.stdin.write(buf) ? r() : ff.stdin.once('drain', r)));
  const end = () => new Promise((r, j) => { ff.on('close', (c) => (c === 0 ? r() : j(new Error(`ffmpeg exit ${c}`)))); ff.stdin.end(); });
  return { write, end };
};

let exitCode = 0;
try {
  const main = await openPage();
  const TL = await main.evalv('JSON.parse(JSON.stringify({duration: TIMELINE.duration, beats: TIMELINE.beats || []}))');
  const duration = Number(opt.to ?? TL.duration);
  const from = Number(opt.from ?? 0);

  if (opt.timeline) {
    // the TIMELINE as JSON (beats, moves, cues, voice placement, captions) — for the storyboard and for review
    fs.mkdirSync(path.dirname(path.resolve(opt.timeline)), { recursive: true });
    fs.writeFileSync(opt.timeline, JSON.stringify(await main.evalv('JSON.parse(JSON.stringify(window.TIMELINE, (k, v) => (k === "words" ? undefined : v)))'), null, 1));
    log(`timeline → ${opt.timeline}`);
  }
  if (opt.timeline && opt.frame === undefined && !opt.stills && !opt['audio-only'] && !opt.out) {
    // only the timeline was asked for
  } else if (opt.frame !== undefined) {
    // ── one frame ─────────────────────────────────────────────────────────────────────────────────────────────
    const png = await main.shot(Number(opt.frame));
    fs.mkdirSync(path.dirname(path.resolve(opt.png || 'frame.png')), { recursive: true });
    fs.writeFileSync(opt.png || 'frame.png', png);
    log(`frame ${opt.frame}s → ${opt.png || 'frame.png'}`);
  } else if (opt.stills) {
    // ── stills at every beat (or given times), plus a contact sheet ──────────────────────────────────────────
    const beats = opt.stills === 'beats' ? TL.beats.map((b) => ({ id: b.id, t: b.still ?? b.t, label: b.label || b.id })) : String(opt.stills).split(',').map((t, i) => ({ id: `t${i}`, t: Number(t), label: `${t}s` }));
    const dir = path.resolve(opt['stills-dir'] || 'out/stills');
    fs.mkdirSync(dir, { recursive: true });
    for (const f of fs.readdirSync(dir)) if (/^\d\d-.*\.png$|^stills\.json$/.test(f)) fs.rmSync(path.join(dir, f));   // no stale stills
    const files = [];
    for (const b of beats) {
      const f = path.join(dir, `${String(files.length).padStart(2, '0')}-${b.id}.png`);
      fs.writeFileSync(f, await main.shot(b.t));
      files.push({ ...b, f });
      if (opt.width) run('ffmpeg', ['-y', '-loglevel', 'error', '-i', f, '-vf', `scale=${opt.width}:-2:flags=lanczos`, f.replace(/\.png$/, `-${opt.width}w.png`)]);
    }
    fs.writeFileSync(path.join(dir, 'stills.json'), JSON.stringify(files.map(({ id, t, label, f }) => ({ id, t, label, file: path.basename(f) })), null, 1));
    if (opt.contact) await contactSheet(files, path.resolve(opt.contact));
    log(`${files.length} stills → ${dir}`);
  } else if (opt['audio-only']) {
    await renderAudio(main, path.resolve(opt['audio-only']), duration);
  } else {
    // ── the film ──────────────────────────────────────────────────────────────────────────────────────────────
    const out = path.resolve(opt.out || `out/master_${FORMAT}.mp4`);
    fs.mkdirSync(path.dirname(out), { recursive: true });
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'explainer-render-'));
    const n0 = Math.round(from * FPS), n1 = Math.round(duration * FPS);
    const W = Math.max(1, Math.min(Number(opt.workers || Math.max(2, Math.min(8, os.cpus().length - 2))), n1 - n0));
    const per = Math.ceil((n1 - n0) / W);
    const t0 = Date.now();
    let done = 0;
    const segs = await Promise.all([...Array(W)].map(async (_, w) => {
      const a = n0 + w * per, b = Math.min(n1, a + per);
      if (a >= b) return null;
      const page = w === 0 ? main : await openPage();
      const seg = path.join(tmp, `seg-${String(w).padStart(2, '0')}.mp4`);
      const sink = ffmpegSink(seg);
      for (let n = a; n < b; n++) {
        await sink.write(await page.shot(n / FPS));
        if (++done % (FPS * 2) === 0) log(`${done}/${n1 - n0} frames · ${((Date.now() - t0) / 1000).toFixed(0)} s`);
      }
      await sink.end();
      if (w !== 0) await page.close();
      return seg;
    }));
    const list = path.join(tmp, 'list.txt');
    fs.writeFileSync(list, segs.filter(Boolean).map((s) => `file '${s}'`).join('\n'));
    const video = path.join(tmp, 'video.mp4');
    run('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', list, '-c', 'copy', video]);
    if (opt['no-audio']) fs.copyFileSync(video, out);
    else {
      const wav = path.join(tmp, 'mix.wav');
      await renderAudio(main, wav, duration, from);
      run('ffmpeg', ['-y', '-loglevel', 'error', '-i', video, '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-shortest', '-movflags', '+faststart', out]);
    }
    if (opt.srt) { fs.mkdirSync(path.dirname(path.resolve(opt.srt)), { recursive: true }); fs.writeFileSync(opt.srt, await main.evalv('window.__srt()')); log(`captions → ${opt.srt}`); }
    log(`${out} · ${(n1 - n0)} frames at ${FPS} fps · ${W} workers · ${((Date.now() - t0) / 1000).toFixed(0)} s`);
    fs.rmSync(tmp, { recursive: true, force: true });
  }
} catch (e) {
  console.error(e.stack || e.message);
  exitCode = 1;
} finally {
  try { ws.close(); } catch {}
  const gone = new Promise((r) => { if (chrome.exitCode !== null) r(); else { chrome.once('exit', r); setTimeout(r, 3000); } });
  chrome.kill('SIGKILL');
  await gone;
  server.close();
  for (let i = 0; i < 5; i++) { try { fs.rmSync(profile, { recursive: true, force: true }); break; } catch { await new Promise((r) => setTimeout(r, 300)); } }
  process.exit(exitCode);
}

async function renderAudio(page, out, duration, from = 0) {
  const size = await page.evalv('window.__renderAudio()');
  const CH = 1 << 21;
  const parts = [];
  for (let i = 0; i * CH < size; i++) parts.push(Buffer.from(await page.evalv(`window.__wavChunk(${i}, ${CH})`), 'base64'));
  const raw = out.replace(/\.(wav|m4a)$/, '') + '.raw.wav';
  fs.writeFileSync(raw, Buffer.concat(parts));
  // two-pass loudnorm: -16 LUFS integrated, true peak target -3.0 (≤ -1.5 after AAC, with room for the dynamic mode)
  const pass1 = spawnSync('ffmpeg', ['-hide_banner', '-i', raw, '-ss', String(from), '-t', String(duration - from), '-af', 'loudnorm=I=-16:TP=-3.0:LRA=11:print_format=json', '-f', 'null', '-'], { encoding: 'utf8' });
  const m = JSON.parse(pass1.stderr.match(/\{\s*"input_i"[\s\S]*?\}/)[0]);
  // a hot voice can push loudnorm into its dynamic mode, whose limiter lets peaks through after AAC (-0.7 dBTP seen):
  // a brick-wall limiter at -4.5 dBFS after it (sharp transients like a stamp or a snap gain ~2.5 dB in AAC) keeps the true peak at or below -1.5 dBTP in the encoded file
  const af = `loudnorm=I=-16:TP=-3.0:LRA=11:measured_I=${m.input_i}:measured_TP=${m.input_tp}:measured_LRA=${m.input_lra}:measured_thresh=${m.input_thresh}:offset=${m.target_offset}:linear=true,aresample=48000,alimiter=limit=0.596:attack=1:release=60:level=false`;
  run('ffmpeg', ['-y', '-loglevel', 'error', '-i', raw, '-ss', String(from), '-t', String(duration - from), '-af', af, '-ar', '48000', out]);
  if (!process.env.KEEP_RAW_AUDIO) fs.rmSync(raw);
  log(`audio → ${out} (input ${m.input_i} LUFS, ${m.input_tp} dBTP)`);
}

async function contactSheet(files, out) {
  // composed in Chrome itself: a grid of stills with their beat id, time and label
  const cols = SIZE[0] >= SIZE[1] ? 4 : 6;
  const w = Math.round(1800 / cols) - 16;
  const h = Math.round(w * SIZE[1] / SIZE[0]);
  const cells = files.map((f) => `<figure><img src="data:image/png;base64,${fs.readFileSync(f.f).toString('base64')}"><figcaption><b>${f.id}</b> · ${Number(f.t).toFixed(2)} s · ${String(f.label).replace(/</g, '&lt;')}</figcaption></figure>`).join('');
  const page = `<!doctype html><meta charset=utf-8><style>body{margin:0;padding:24px;background:#f4f2ee;font:13px/1.35 -apple-system,Helvetica,Arial,sans-serif;color:#222;width:${1800}px}
  main{display:grid;grid-template-columns:repeat(${cols},${w}px);gap:16px}figure{margin:0}img{display:block;width:${w}px;height:${h}px;object-fit:cover;border-radius:6px;box-shadow:0 0 0 1px rgba(0,0,0,.08)}figcaption{margin-top:6px}</style><main>${cells}</main>`;
  const html = path.join(os.tmpdir(), `contact-${process.pid}.html`);
  fs.writeFileSync(html, page);
  const { targetId } = await send('Target.createTarget', { url: 'about:blank', newWindow: true });
  const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
  const rows = Math.ceil(files.length / cols);
  const height = 48 + rows * (h + 40);
  await send('Emulation.setDeviceMetricsOverride', { width: 1848, height, deviceScaleFactor: 1, mobile: false }, sessionId);
  await send('Page.enable', {}, sessionId);
  await send('Page.navigate', { url: `file://${html}` }, sessionId);
  await new Promise((r) => setTimeout(r, 1200));
  const { data } = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: { x: 0, y: 0, width: 1848, height, scale: 1 } }, sessionId);
  fs.writeFileSync(out, Buffer.from(data, 'base64'));
  fs.rmSync(html);
  log(`contact sheet → ${out}`);
}
