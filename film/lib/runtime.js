// runtime.js — the render contract, page side.
//   window.seek(t)        paints the frame at time t (seconds). Every frame is a pure function of t.
//   window.TIMELINE       the one object that holds every beat, move and cue (build() returns it).
//   window.__seek(t)      seek + wait until every <img> is decoded and a frame has been produced (used by render.mjs).
//   window.__renderAudio  renders the sound offline (lib/audio.js) into a WAV that render.mjs reads in chunks.
//   window.__srt()        the captions as .srt — the same list that is burned into the frame.
//   window.__ready        true once fonts, images and the TIMELINE are ready.
// URL parameters: ?format=16x9|9x16|1x1 &motion=full|reduced &lang=en|de …
import { toSrt } from './captions.js';
import { renderMix } from './audio.js';

export const FORMATS = { '16x9': [1920, 1080], '9x16': [1080, 1920], '1x1': [1080, 1080] };

export function params() {
  const q = new URLSearchParams(location.search);
  const format = q.get('format') || '16x9';
  const [W, H] = FORMATS[format] || FORMATS['16x9'];
  return { format, W, H, motion: q.get('motion') || 'full', reduced: q.get('motion') === 'reduced', lang: q.get('lang') || 'en', q };
}

const nextFrame = () => new Promise((r) => { let done = false; const fin = () => { if (!done) { done = true; r(); } }; requestAnimationFrame(() => requestAnimationFrame(fin)); setTimeout(fin, 80); });
async function decodeAll() {
  await Promise.all([...document.images].map((img) => (img.complete && img.naturalWidth ? img.decode().catch(() => {}) : img.decode().catch(() => {}))));
}

/**
 * Define the film. `build(P)` returns the TIMELINE (it may load voice timings and so on); `paint(t, TL, P)` draws the
 * frame at t into `P.stage`. `fonts` lists the faces to load before the first frame, e.g. ['600 48px Inter'].
 */
export async function defineFilm({ build, paint, fonts = [], preload = [] }) {
  const P = params();
  document.documentElement.style.setProperty('--W', `${P.W}px`);
  document.documentElement.style.setProperty('--H', `${P.H}px`);
  const stage = document.getElementById('stage');
  Object.assign(stage.style, { width: `${P.W}px`, height: `${P.H}px`, position: 'relative', overflow: 'hidden' });
  P.stage = stage;
  await Promise.all(fonts.map((f) => document.fonts.load(f)));
  await document.fonts.ready;
  await Promise.all(preload.map((src) => new Promise((r) => { const i = new Image(); i.onload = i.onerror = () => r(); i.src = src; })));
  const TL = await build(P);
  window.TIMELINE = TL;
  window.seek = (t) => paint(Math.max(0, Math.min(TL.duration, t)), TL, P);
  window.__seek = async (t) => { await window.seek(t); await decodeAll(); await nextFrame(); return true; };
  window.__renderAudio = async () => {
    const { wav } = await renderMix({ ...(TL.audio || {}), duration: TL.duration, stem: P.q.get('stem') || undefined });
    window.__wav = wav;
    return wav.length;
  };
  window.__wavChunk = (i, size) => {
    const part = window.__wav.subarray(i * size, (i + 1) * size);
    let s = '';
    for (let k = 0; k < part.length; k += 0x8000) s += String.fromCharCode.apply(null, part.subarray(k, k + 0x8000));
    return btoa(s);
  };
  window.__srt = () => toSrt(TL.captions || []);
  await window.__seek(0);
  window.__ready = true;
}

/** A tiny DOM helper: an absolutely positioned element with inline style, reused across frames by key. */
export function layer(parent, key, tag = 'div') {
  parent.__layers = parent.__layers || {};
  let el = parent.__layers[key];
  if (!el) { el = document.createElement(tag); el.dataset.layer = key; el.style.position = 'absolute'; parent.appendChild(el); parent.__layers[key] = el; }
  return el;
}
/** Set innerHTML only when it changed (keeps <img> elements alive across frames). */
export function html(el, s) { if (el.__html !== s) { el.innerHTML = s; el.__html = s; } return el; }
export function css(el, style) { for (const k in style) { const v = style[k]; if (el.style[k] !== v) el.style[k] = v; } return el; }
