// audio.js — the film's sound, rendered offline in the page (OfflineAudioContext): a tempo-locked procedural bed,
// one motif that returns on the key idea, soft UI cues on the actions that carry meaning, the voice on top, and the
// bed ducked under the voice. Deterministic: seeded noise, no Math.random, no real-time clock.
// Cues are procedural (tick, send, press, move, toggle, done, swell) or samples: list the files in `samples`
// ({name: url}, mono wav/mp3/ogg in the film folder) and give a cue `{t, kind: 'sfx', name, gain, semis, rate, pan,
// len}` — `semis` transposes (a tonal sample then plays in the film's key), `len` cuts it with a short fade.
// `motifSample: {name, base, notes, step}` plays the motif on a sample instead of the procedural bells: `base` is the
// sample's MIDI pitch, `notes` the semitones above the key's root, `step` the gap between notes in beats.
import { seeded } from './motion.js';

const NOTE = (n) => 440 * Math.pow(2, (n - 69) / 12);
const KEYS = { C: 60, D: 62, E: 64, F: 65, G: 67, A: 69, Bb: 70 };

/**
 * @param {object} o
 *   duration (s), sampleRate, bpm, key ('D' …), progression (scale degrees per bar, major key),
 *   voice: [{src, t, gain}], cues: [{t, kind, gain}], motif: [t…] (snapped to the beat grid),
 *   sections: [{t, level}] level 0 pad · 1 + pluck · 2 + pulse (the bed builds and resolves with the story),
 *   duck: {db, attack, release}, bedGain, seed, bedPluck ('low' | 'high' | 'off'), samples: {name: url},
 *   motifSample: {name, base, notes, step, gain}
 */
export async function renderMix(o) {
  const sr = o.sampleRate || 48000;
  const dur = o.duration;
  const ctx = new OfflineAudioContext(2, Math.ceil(dur * sr), sr);
  const rnd = seeded(o.seed || 7);
  const bpm = o.bpm || 92, beat = 60 / bpm, bar = 4 * beat;
  const root = KEYS[o.key || 'D'];
  const prog = o.progression || [1, 6, 4, 5];
  const levelAt = (t) => { let l = 0; for (const s of o.sections || [{ t: 0, level: 1 }]) if (t >= s.t) l = s.level; return l; };

  const master = ctx.createGain(); master.gain.value = 0.9; master.connect(ctx.destination);
  // `stem` ('bed' | 'cues' | 'voice'): render one bus alone, to check the balance (render.mjs --query stem=cues)
  const on = (k) => !o.stem || o.stem === k;
  const bed = ctx.createGain(); bed.gain.value = o.bedGain ?? 0.55; if (on('bed')) bed.connect(master);
  const cues = ctx.createGain(); cues.gain.value = 0.7; if (on('cues')) cues.connect(master);
  const voiceBus = ctx.createGain(); voiceBus.gain.value = 1; if (on('voice')) voiceBus.connect(master);

  // a gentle lowpass + a short stereo widen keeps the bed out of the voice's way
  const bedLP = ctx.createBiquadFilter(); bedLP.type = 'lowpass'; bedLP.frequency.value = 2200; bedLP.Q.value = 0.4; bedLP.connect(bed);
  const pluckLP = ctx.createBiquadFilter(); pluckLP.type = 'lowpass'; pluckLP.frequency.value = 700; pluckLP.Q.value = 0.5; pluckLP.connect(bed);

  const noise = ctx.createBuffer(1, sr * 2, sr);
  { const d = noise.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = rnd() * 2 - 1; }

  const triad = (deg) => {
    const steps = [0, 2, 4, 5, 7, 9, 11];
    const scale = (d) => root + steps[(d - 1) % 7] + 12 * Math.floor((d - 1) / 7);
    return [scale(deg), scale(deg + 2), scale(deg + 4)];
  };

  const env = (g, t, a, peak, d, sustain = 0) => {
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(peak, t + a);
    g.gain.setTargetAtTime(sustain, t + a, d / 3);
  };
  const tone = (out, f, t, len, { type = 'sine', gain = 0.1, a = 0.01, detune = 0, pan = 0 } = {}) => {
    const osc = ctx.createOscillator(); osc.type = type; osc.frequency.value = f; osc.detune.value = detune;
    const g = ctx.createGain(); env(g, t, a, gain, len);
    const p = ctx.createStereoPanner(); p.pan.value = pan;
    osc.connect(g).connect(p).connect(out); osc.start(t); osc.stop(t + len + 1);
  };
  const burst = (out, t, len, { gain = 0.1, type = 'bandpass', f = 3000, q = 1, f2 } = {}) => {
    const src = ctx.createBufferSource(); src.buffer = noise;
    const bq = ctx.createBiquadFilter(); bq.type = type; bq.frequency.setValueAtTime(f, t); if (f2) bq.frequency.exponentialRampToValueAtTime(f2, t + len); bq.Q.value = q;
    const g = ctx.createGain(); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(gain, t + Math.min(0.01, len / 3)); g.gain.exponentialRampToValueAtTime(0.0001, t + len);
    src.connect(bq).connect(g).connect(out); src.start(t, rnd() * 1.5); src.stop(t + len + 0.05);
  };

  // ── samples (decoded once; each cue plays a buffer source) ───────────────────────────────────────────────
  const buffers = {};
  for (const [name, src] of Object.entries(o.samples || {})) {
    buffers[name] = await fetch(src).then((r) => r.arrayBuffer()).then((ab) => ctx.decodeAudioData(ab));
  }
  const sfx = (name, t, { gain = 1, rate = 1, semis = 0, pan = 0, len } = {}) => {
    const buf = buffers[name]; if (!buf) return;
    const s = ctx.createBufferSource(); s.buffer = buf; s.playbackRate.value = rate * Math.pow(2, semis / 12);
    const g = ctx.createGain(); g.gain.setValueAtTime(gain, t);
    if (len) { g.gain.setValueAtTime(gain, t + len * 0.7); g.gain.linearRampToValueAtTime(0, t + len); }
    const p = ctx.createStereoPanner(); p.pan.value = pan;
    s.connect(g).connect(p).connect(cues); s.start(t); if (len) s.stop(t + len + 0.02);
  };

  // ── the bed ──────────────────────────────────────────────────────────────────────────────────────────────
  for (let b = 0, t = 0; t < dur; b++, t += bar) {
    const chord = triad(prog[b % prog.length]);
    const lvl = levelAt(t);
    // pad: each chord tone as two slightly detuned triangles, slow attack, overlapping release
    chord.forEach((n, i) => {
      for (const det of [-6, 6]) tone(bedLP, NOTE(n - 12), t, bar * 1.05, { type: 'triangle', gain: 0.022, a: 0.6, detune: det, pan: (i - 1) * 0.35 });
    });
    tone(bedLP, NOTE(chord[0] - 24), t, bar, { type: 'sine', gain: 0.05, a: 0.4 });
    for (let k = 0; k < 8; k++) {
      const tt = t + k * beat / 2;
      if (tt >= dur) break;
      const l = levelAt(tt);
      // pluck (`bedPluck`): 'low' (default) a muted quarter-note figure an octave under the chord — motion without
      // tinkle; 'high' the old eighth-note sine arpeggio an octave above (reads as little bells, and they never stop);
      // 'off' none
      const pl = o.bedPluck || 'low';
      if (l >= 1 && pl === 'high') tone(bedLP, NOTE(chord[[0, 1, 2, 1][k % 4]] + 12), tt, 0.35, { type: 'sine', gain: 0.022, a: 0.004, pan: k % 2 ? 0.25 : -0.25 });
      if (l >= 1 && pl === 'low' && k % 2 === 0) tone(pluckLP, NOTE(chord[[0, 2, 1, 2][(k / 2) % 4]] - 12), tt, 0.22, { type: 'triangle', gain: 0.05, a: 0.008, pan: k % 4 ? 0.15 : -0.15 });
      // pulse: a round low thump on 1 and 3, a breath of air on the off-beats
      if (l >= 2 && k % 4 === 0) {
        const osc = ctx.createOscillator(); osc.frequency.setValueAtTime(110, tt); osc.frequency.exponentialRampToValueAtTime(48, tt + 0.18);
        const g = ctx.createGain(); env(g, tt, 0.004, 0.16, 0.25); osc.connect(g).connect(bed); osc.start(tt); osc.stop(tt + 0.6);
      }
      if (l >= 2 && k % 2 === 1) burst(bed, tt, 0.06, { gain: 0.012, type: 'highpass', f: 7000 });
    }
    void lvl;
  }

  // ── the motif: three rising bell notes, snapped to the eighth-note grid ────────────────────────────────────
  const snap = (t) => Math.round(t / (beat / 2)) * (beat / 2);
  for (const m of o.motif || []) {
    const t0 = snap(m);
    const ms = o.motifSample;
    if (ms && buffers[ms.name]) {
      ms.notes.forEach((iv, i) => sfx(ms.name, t0 + i * beat * (ms.step ?? 0.25), { gain: ms.gain ?? 0.5, semis: root + iv - ms.base, pan: (i - (ms.notes.length - 1) / 2) * 0.15 }));
      continue;
    }
    [0, 4, 7].forEach((iv, i) => {
      const f = NOTE(root + 12 + iv);
      tone(cues, f, t0 + i * beat / 2, 1.4, { gain: 0.07, a: 0.003 });
      tone(cues, f * 2.01, t0 + i * beat / 2, 0.6, { gain: 0.018, a: 0.003 });
    });
  }

  // ── UI cues: soft, short, only where an action carries meaning ────────────────────────────────────────────
  for (const c of o.cues || []) {
    const g = c.gain ?? 1;
    switch (c.kind) {
      case 'tick': burst(cues, c.t, 0.03, { gain: 0.05 * g, f: 3200, q: 2 }); break;
      case 'send': tone(cues, 660, c.t, 0.12, { gain: 0.05 * g }); tone(cues, 990, c.t + 0.06, 0.16, { gain: 0.04 * g }); break;
      case 'press': burst(cues, c.t, 0.025, { gain: 0.08 * g, f: 2400, q: 1.5 }); tone(cues, 180, c.t, 0.12, { gain: 0.08 * g }); break;
      case 'move': burst(cues, c.t, 0.42, { gain: 0.045 * g, f: 600, f2: 2600, q: 0.8 }); break;
      case 'toggle': burst(cues, c.t, 0.02, { gain: 0.06 * g, f: 4000, q: 2 }); burst(cues, c.t + 0.07, 0.02, { gain: 0.05 * g, f: 3000, q: 2 }); break;
      case 'done': tone(cues, NOTE(root + 21), c.t, 0.5, { gain: 0.045 * g }); tone(cues, NOTE(root + 24), c.t + 0.09, 0.7, { gain: 0.045 * g }); break;
      case 'sfx': sfx(c.name, c.t, { gain: g, rate: c.rate, semis: c.semis, pan: c.pan, len: c.len }); break;
      case 'swell': triad(1).forEach((n) => tone(cues, NOTE(n), c.t, 2.4, { type: 'triangle', gain: 0.03 * g, a: 0.5 })); break;
      default: break;
    }
  }

  // ── voice, and the bed ducked under it ────────────────────────────────────────────────────────────────────
  const duck = { db: -10, attack: 0.12, release: 0.35, ...(o.duck || {}) };
  const low = (o.bedGain ?? 0.55) * Math.pow(10, duck.db / 20), high = o.bedGain ?? 0.55;
  const spans = [];
  for (const v of o.voice || []) {
    const buf = await fetch(v.src).then((r) => r.arrayBuffer()).then((ab) => ctx.decodeAudioData(ab));
    const s = ctx.createBufferSource(); s.buffer = buf;
    const g = ctx.createGain(); g.gain.value = v.gain ?? 1;
    s.connect(g).connect(voiceBus); s.start(v.t);
    spans.push([v.t, v.t + buf.duration]);
  }
  spans.sort((a, b) => a[0] - b[0]);
  const merged = [];
  for (const s of spans) { const last = merged[merged.length - 1]; if (last && s[0] <= last[1] + duck.release + duck.attack) last[1] = Math.max(last[1], s[1]); else merged.push([...s]); }
  bed.gain.setValueAtTime(high, 0);
  for (const [a, b] of merged) {
    bed.gain.setValueAtTime(high, Math.max(0, a - duck.attack));
    bed.gain.linearRampToValueAtTime(low, a);
    bed.gain.setValueAtTime(low, b);
    bed.gain.linearRampToValueAtTime(high, b + duck.release);
  }
  // fade the whole mix in and out
  master.gain.setValueAtTime(0, 0); master.gain.linearRampToValueAtTime(0.9, 0.4);
  master.gain.setValueAtTime(0.9, Math.max(0.5, dur - 1.2)); master.gain.linearRampToValueAtTime(0, dur);

  const rendered = await ctx.startRendering();
  return { wav: toWav(rendered), voiceSpans: merged };
}

function toWav(buffer) {
  const ch = buffer.numberOfChannels, sr = buffer.sampleRate, n = buffer.length;
  const data = new DataView(new ArrayBuffer(44 + n * ch * 2));
  const w = (o, s) => [...s].forEach((c, i) => data.setUint8(o + i, c.charCodeAt(0)));
  w(0, 'RIFF'); data.setUint32(4, 36 + n * ch * 2, true); w(8, 'WAVE'); w(12, 'fmt ');
  data.setUint32(16, 16, true); data.setUint16(20, 1, true); data.setUint16(22, ch, true); data.setUint32(24, sr, true);
  data.setUint32(28, sr * ch * 2, true); data.setUint16(32, ch * 2, true); data.setUint16(34, 16, true); w(36, 'data'); data.setUint32(40, n * ch * 2, true);
  const chans = [...Array(ch)].map((_, c) => buffer.getChannelData(c));
  let o = 44;
  for (let i = 0; i < n; i++) for (let c = 0; c < ch; c++) { const v = Math.max(-1, Math.min(1, chans[c][i])); data.setInt16(o, v < 0 ? v * 0x8000 : v * 0x7fff, true); o += 2; }
  return new Uint8Array(data.buffer);
}
