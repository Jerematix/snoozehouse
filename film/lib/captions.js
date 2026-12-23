// captions.js — captions from the voice's word timings: burned into the frame and shipped as .srt.
// A caption is at most two lines of at most `maxChars` characters and stays up at least `minDur` seconds. When a
// caption has to end, it ends at the last phrase boundary that keeps it at least half a line long: a dash, colon or
// sentence end first, else a comma, else before a conjunction. Captions of one voice line that follow each other
// closely touch, so the plate does not blink. The same list feeds the burn-in and the .srt.

const STRONG_END = /[;:.!?…—–]$/;
const CONJ = /^(and|or|but|with|und|oder|aber|mit|et|ou|y|o)$/i;

/**
 * @param {Array<{t:number, words:Array<[string, number, number]>}>} lines  voice lines placed on the film clock:
 *        t = where the line starts in the film, words = [word, start, end] in seconds from the start of the line.
 */
export function buildCaptions(lines, { maxChars = 42, maxLines = 2, minDur = 1.0, gap = 0.05, join = 0.4 } = {}) {
  const out = [];
  const text = (ws) => ws.map((w) => w[0]).join(' ');
  const fits = (ws) => { const l = wrap(text(ws), maxChars).split('\n'); return l.length <= maxLines && l.every((x) => x.length <= maxChars); };
  for (const line of lines) {
    let cur = [];
    const emit = (ws) => { if (ws.length) out.push({ start: line.t + ws[0][1], end: line.t + ws[ws.length - 1][2], text: wrap(text(ws), maxChars), lineT: line.t }); };
    for (const w of line.words) {
      if (cur.length && !fits([...cur, w])) {
        // end at the last phrase boundary that leaves this caption at least half a line long: a dash, colon or
        // sentence end first, then a comma (commas also sit inside lists), then before a conjunction
        const ok = (i) => text(cur.slice(0, i)).length >= maxChars * 0.5;
        const last = (test) => { for (let i = cur.length - 1; i >= 1; i--) if (test(i) && ok(i)) return i; return 0; };
        const cut = last((i) => STRONG_END.test(cur[i - 1][0])) || last((i) => /,$/.test(cur[i - 1][0]))
          || last((i) => CONJ.test(cur[i][0])) || cur.length;
        emit(cur.slice(0, cut));
        cur = cur.slice(cut);
      }
      cur.push(w);
      if (/[.!?…]$/.test(w[0]) && text(cur).length >= maxChars * 0.5) { emit(cur); cur = []; }
    }
    emit(cur);
  }
  // timing: never shorter than minDur, never overlapping the next; a short gap within a line is closed
  for (let i = 0; i < out.length; i++) {
    const next = out[i + 1];
    out[i].end = Math.max(out[i].end, out[i].start + minDur);
    if (next && out[i].end > next.start - gap) out[i].end = Math.max(out[i].start + 0.3, next.start - gap);
    if (next && next.lineT === out[i].lineT && next.start - out[i].end < join) out[i].end = next.start;
  }
  return out.map(({ start, end, text: tx }) => ({ start, end, text: tx }));
}

/** Wrap into at most two lines of at most maxChars, balanced, preferring a break after punctuation. */
export function wrap(text, maxChars) {
  if (text.length <= maxChars) return text;
  const words = text.split(/ (?=[^—–])/);   // a dash stays with the word before it
  let best = null;
  for (let i = 1; i < words.length; i++) {
    const a = words.slice(0, i).join(' '), b = words.slice(i).join(' ');
    if (a.length > maxChars) break;
    const score = Math.max(a.length, b.length) + (/[,;:—–-]$/.test(a) ? -6 : 0) + (/[.!?]$/.test(a) ? -8 : 0);
    if (!best || score < best.score) best = { score, text: `${a}\n${b}` };
  }
  return best ? best.text : text;
}

const ts = (s) => {
  const ms = Math.round(s * 1000);
  const p = (n, w = 2) => String(n).padStart(w, '0');
  return `${p(Math.floor(ms / 3600000))}:${p(Math.floor(ms / 60000) % 60)}:${p(Math.floor(ms / 1000) % 60)},${p(ms % 1000, 3)}`;
};
export const toSrt = (caps) => caps.map((c, i) => `${i + 1}\n${ts(c.start)} --> ${ts(c.end)}\n${c.text}\n`).join('\n');

/** The caption on screen at t, or null. */
export const captionAt = (caps, t) => caps.find((c) => t >= c.start && t < c.end) || null;
