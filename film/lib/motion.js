// motion.js — easing and time helpers for a film whose every frame is a pure function of t.
// No springs, no overshoot: custom curves that settle (the motion language bans bounce).

export const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
export const lerp = (a, b, k) => a + (b - a) * k;

/** CSS-style cubic-bezier(x1, y1, x2, y2) as a function of progress 0..1. */
export function bezier(x1, y1, x2, y2) {
  const cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx;
  const cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by;
  const sx = (t) => ((ax * t + bx) * t + cx) * t;
  const sy = (t) => ((ay * t + by) * t + cy) * t;
  const dx = (t) => (3 * ax * t + 2 * bx) * t + cx;
  return (x) => {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    let t = x;
    for (let i = 0; i < 8; i++) { const e = sx(t) - x; const d = dx(t); if (Math.abs(e) < 1e-6 || !d) break; t -= e / d; }
    return sy(clamp01(t));
  };
}

export const ease = {
  /** arrives and settles: most entrances */
  out: bezier(0.16, 1, 0.3, 1),
  /** leaves and arrives: camera moves, objects travelling */
  inOut: bezier(0.65, 0, 0.35, 1),
  /** leaving: exits */
  in: bezier(0.55, 0, 0.9, 0.4),
  linear: (x) => x,
};

/** 0 → 1 between seconds a and b, eased, clamped. */
export const prog = (t, a, b, e = ease.out) => (b <= a ? (t >= b ? 1 : 0) : e(clamp01((t - a) / (b - a))));
/** a window: rises over [a, a+inDur], holds, falls over [b-outDur, b]. */
export const window_ = (t, a, b, inDur = 0.3, outDur = 0.3) => Math.min(prog(t, a, a + inDur), 1 - prog(t, b - outDur, b, ease.in));

/** Seeded randomness only (mulberry32): the same seed gives the same film. */
export function seeded(seed) {
  let s = seed >>> 0;
  return () => { s = (s + 0x6d2b79f5) >>> 0; let r = Math.imul(s ^ (s >>> 15), 1 | s); r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r; return ((r ^ (r >>> 14)) >>> 0) / 4294967296; };
}

/** Interpolate a keyframed value: keys = [[t, value], ...] sorted by t; values are numbers or objects of numbers. */
export function track(keys, t, e = ease.inOut) {
  if (t <= keys[0][0]) return keys[0][1];
  for (let i = 1; i < keys.length; i++) {
    const [t1, v1] = keys[i];
    if (t <= t1) {
      const [t0, v0] = keys[i - 1];
      const k = e(clamp01((t - t0) / (t1 - t0)));
      if (typeof v0 === 'number') return lerp(v0, v1, k);
      const out = {};
      for (const key of Object.keys(v0)) out[key] = lerp(v0[key], v1[key], k);
      return out;
    }
  }
  return keys[keys.length - 1][1];
}
