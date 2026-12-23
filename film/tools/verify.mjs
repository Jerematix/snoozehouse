#!/usr/bin/env node
// verify.mjs — run the checks instead of claiming them. Writes a JSON report and prints a Markdown table.
//
//   node verify.mjs <film-dir> --master out/master_16x9.mp4 [--t 12.5] [--format 16x9] [--tokens brand/tokens.json]
//                   [--script voice/lines.json] [--report out/verify.json] [--no-determinism]
//
// determinism   one frame rendered twice in two fresh browsers: pixel hashes must be identical
// loudness      integrated loudness -16 ±1 LUFS, true peak ≤ -1.5 dBTP (ffmpeg ebur128, peak=true)
// flashes       at most 3 general flashes in any one-second window (WCAG 2.3.1: opposing luminance changes ≥ 10 %)
// contrast      every text/ground pair declared in tokens.json ≥ 4.5:1 (large text ≥ 3:1 when marked "large")
// audio-only    with OPENAI_API_KEY (or OPENAI_ENV, a file that holds it): transcribe the final mix and compare it to the
//               voice script — the voice must survive the bed
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const argv = process.argv.slice(2);
const opt = { _: [] };
for (let i = 0; i < argv.length; i++) { const a = argv[i]; if (a.startsWith('--')) { const k = a.slice(2); opt[k] = argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[++i] : true; } else opt._.push(a); }
const DIR = path.resolve(opt._[0] || '.');
const report = { when: new Date().toISOString(), checks: [] };
const add = (name, pass, detail) => { report.checks.push({ name, pass, detail }); console.error(`${pass ? 'PASS' : 'FAIL'}  ${name}  ${detail}`); };
const sh = (cmd, args, o = {}) => spawnSync(cmd, args, { encoding: 'utf8', maxBuffer: 1 << 30, ...o });

// ── determinism ────────────────────────────────────────────────────────────────────────────────────────────────
if (!opt['no-determinism']) {
  const t = opt.t ?? '12.5';
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'verify-'));
  const hashes = [0, 1].map((k) => {
    const png = path.join(tmp, `f${k}.png`);
    const r = sh('node', [path.join(HERE, 'render.mjs'), DIR, '--frame', String(t), '--png', png, '--format', opt.format || '16x9', ...(opt.lang ? ['--lang', opt.lang] : [])]);
    if (r.status !== 0) return `error: ${r.stderr.slice(-300)}`;
    const m = sh('ffmpeg', ['-v', 'error', '-i', png, '-f', 'framemd5', '-']).stdout.trim().split('\n').pop();
    return m.split(',').pop().trim();
  });
  add('determinism', hashes[0] === hashes[1] && !hashes[0].startsWith('error'), `frame ${t}s: ${hashes[0]} / ${hashes[1]}`);
  fs.rmSync(tmp, { recursive: true, force: true });
}

if (opt.master) {
  const master = path.resolve(opt.master);
  // ── loudness ────────────────────────────────────────────────────────────────────────────────────────────────
  const e = sh('ffmpeg', ['-hide_banner', '-nostats', '-i', master, '-af', 'ebur128=peak=true', '-f', 'null', '-']).stderr;
  const I = Number((e.match(/I:\s+(-?[\d.]+) LUFS/g) || []).pop()?.match(/-?[\d.]+/)[0]);
  const TP = Number((e.match(/Peak:\s+(-?[\d.]+) dBFS/g) || []).pop()?.match(/-?[\d.]+/)[0]);
  add('loudness', Math.abs(I + 16) <= 1 && TP <= -1.5, `${I} LUFS integrated, true peak ${TP} dBTP (target -16 ±1, ≤ -1.5)`);

  // ── flashes (WCAG general flash, on the mean relative luminance of a 32×18 thumbnail) ─────────────────────────
  const fps = 60;
  const raw = sh('ffmpeg', ['-v', 'error', '-i', master, '-vf', `fps=${fps},scale=32:18:flags=area,format=rgb24`, '-f', 'rawvideo', '-'], { encoding: 'buffer' }).stdout;
  const px = 32 * 18;
  const lin = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
  const L = [];
  for (let o = 0; o + px * 3 <= raw.length; o += px * 3) { let s = 0; for (let i = 0; i < px; i++) s += 0.2126 * lin(raw[o + 3 * i]) + 0.7152 * lin(raw[o + 3 * i + 1]) + 0.0722 * lin(raw[o + 3 * i + 2]); L.push(s / px); }
  // transitions: monotonic runs whose total change ≥ 0.1 with the darker side < 0.8
  const trans = [];
  let start = 0, dir = 0;
  for (let i = 1; i < L.length; i++) {
    const d = Math.sign(L[i] - L[i - 1]);
    if (d && dir && d !== dir) { if (Math.abs(L[i - 1] - L[start]) >= 0.1 && Math.min(L[i - 1], L[start]) < 0.8) trans.push(i - 1); start = i - 1; }
    if (d) dir = d;
  }
  let worst = 0;
  for (let i = 0; i < trans.length; i++) { let j = i; while (j < trans.length && trans[j] - trans[i] < fps) j++; worst = Math.max(worst, Math.floor((j - i) / 2)); }
  add('flashes', worst <= 3, `max ${worst} flash(es) in any second (${trans.length} large luminance transitions in ${(L.length / fps).toFixed(1)} s)`);

  // ── audio-only: does the voice survive the bed? ──────────────────────────────────────────────────────────────
  if (opt.script) {
    let key = process.env.OPENAI_API_KEY;
    const envf = process.env.OPENAI_ENV || '';
    if (!key && fs.existsSync(envf)) key = (fs.readFileSync(envf, 'utf8').match(/^OPENAI_API_KEY=["']?([^"'\n]+)/m) || [])[1];
    if (!key) add('audio-only', false, 'no OPENAI_API_KEY — listen to it yourself');
    else {
      const mp3 = path.join(os.tmpdir(), `mix-${process.pid}.mp3`);
      sh('ffmpeg', ['-y', '-v', 'error', '-i', master, '-vn', '-ac', '1', '-b:a', '64k', mp3]);
      const form = new FormData();
      form.append('model', 'whisper-1');
      form.append('file', new Blob([fs.readFileSync(mp3)]), 'mix.mp3');
      const lang = opt.lang || 'en';
      form.append('language', lang);
      const r = await fetch('https://api.openai.com/v1/audio/transcriptions', { method: 'POST', headers: { Authorization: `Bearer ${key}` }, body: form }).then((x) => x.json());
      const norm = (s) => s.toLowerCase().replace(/\[[^\]]*\]/g, ' ').replace(/[^\p{L}\p{N} ]+/gu, ' ').split(/\s+/).filter(Boolean);
      const lines = JSON.parse(fs.readFileSync(path.resolve(DIR, opt.script), 'utf8'));
      const want = norm(lines.map((l) => (l.text?.[lang] ?? l.text)).join(' '));
      const got = norm(r.text || '');
      const set = new Set(got);
      const hit = want.filter((w) => set.has(w)).length / Math.max(1, want.length);
      add('audio-only', hit >= 0.9, `${(hit * 100).toFixed(0)} % of the script's words heard in the final mix`);
      report.transcript = r.text;
      fs.rmSync(mp3, { force: true });
    }
  }
}

// ── contrast ─────────────────────────────────────────────────────────────────────────────────────────────────
if (opt.tokens) {
  const tk = JSON.parse(fs.readFileSync(path.resolve(DIR, opt.tokens), 'utf8'));
  const rgb = (h) => { h = h.replace('#', ''); if (h.length === 3) h = [...h].map((c) => c + c).join(''); return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)); };
  const lum = (h) => { const [r, g, b] = rgb(h).map((c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  for (const p of tk.pairs || []) {
    const [fg, bg, kind] = p;
    const r = ratio(tk.color[fg] || fg, tk.color[bg] || bg);
    const min = kind === 'large' ? 3 : 4.5;
    add(`contrast ${fg} on ${bg}`, r >= min, `${r.toFixed(2)}:1 (min ${min}:1)`);
  }
}

const out = path.resolve(opt.report || path.join(DIR, 'out/verify.json'));
fs.mkdirSync(path.dirname(out), { recursive: true });
fs.writeFileSync(out, JSON.stringify(report, null, 1));
console.log(['| check | result | detail |', '|---|---|---|', ...report.checks.map((c) => `| ${c.name} | ${c.pass ? 'pass' : '**fail**'} | ${c.detail} |`)].join('\n'));
process.exit(report.checks.every((c) => c.pass) ? 0 : 1);
