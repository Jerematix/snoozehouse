// Snoozehouse. One world, seen by one camera, painted from t alone: a street at night, a house for each database. Light on means awake.
// Recorded runs: scale.json (see tools/scale_data.py) and the original overload and failover tests in data.json.
import { defineFilm, layer, css, html } from './lib/runtime.js';
import { prog, ease, lerp, clamp01, seeded, track } from './lib/motion.js';
import { buildCaptions, captionAt } from './lib/captions.js';
const C = { cream: '#f7f0e1', dim: '#aab3d0', on: '#ffc861', off: '#1b2342', red: '#ff8a6b', ink: '#161c33', body: '#46538a', edge: '#7685bd' };
const SANS = '"Instrument Sans"'; let D, g;
const GAP = { h1: .5, h2: 1.0, i1: 1.0, w1: .9, w2: 1.2, s1: 1.0, s2: 1.1, r1: 1.1, p1: 1.3, c1: .8, c2: 1.4, e1: 0 }, ORDER = Object.keys(GAP);
const HERO = 84, WILD = 12, col = (i) => i % 25, row = (i) => Math.floor(i / 25), HX = (i) => 192 + col(i) * 64, HY = (i) => 220 + row(i) * 140, TX = [760, 1160, 360, 1560], TY = 700;
const LOOK = [...Array(100).keys()].map((i) => { const r = seeded(900 + i); return { w: 42 + r() * 10, h: 44 + r() * 22, roof: 14 + r() * 12, kind: Math.floor(r() * 3), wall: ['#33406d', '#3f3a6b', '#2f4a68', '#4a3f66', '#38456f'][Math.floor(r() * 5)], top: ['#5a4a7c', '#4a5a8c', '#6b4d6d', '#3f5f80'][Math.floor(r() * 4)], ch: r() < .5 ? -1 : 1, z: r() }; }); LOOK[HERO] = { w: 50, h: 58, roof: 24, kind: 0, wall: '#3f3a6b', top: '#6b4d6d', ch: 1, z: .1 };
const fmt = (n) => Math.round(n).toString().replace(/\B(?=(\d{3})+$)/g, ',');
const a1 = (o, f) => { if (o <= .001) return; g.save(); g.globalAlpha *= clamp01(o); f(); g.restore(); };
const at_ = (x, y, s, f) => { g.save(); g.translate(x, y); g.scale(s, s); f(); g.restore(); };
function txt(s, x, y, { size = 34, w = 500, c = C.cream, al = 'left' } = {}) { g.font = `${w} ${size}px ${SANS}`; g.fillStyle = c; g.textAlign = al; g.textBaseline = 'alphabetic'; g.fillText(s, x, y); return g.measureText(s).width; }
function box(x, y, w, h, r, fill, stroke, lw = 2) { g.beginPath(); g.roundRect(x, y, Math.max(0, w), Math.max(0, h), Math.max(0, Math.min(r, w / 2, h / 2))); if (fill) { g.fillStyle = fill; g.fill(); } if (stroke) { g.strokeStyle = stroke; g.lineWidth = lw; g.stroke(); } }
const poly = (p, c) => { g.beginPath(); p.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.closePath(); g.fillStyle = c; g.fill(); }, wire = (p, c, lw) => { g.beginPath(); p.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.strokeStyle = c; g.lineWidth = lw; g.lineJoin = g.lineCap = 'round'; g.stroke(); }, dot = (x, y, r, c) => { g.beginPath(); g.arc(x, y, r, 0, 7); g.fillStyle = c; g.fill(); };
const rgb = (h) => (h[0] === '#' ? [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)) : h.match(/\d+/g).map(Number)), mix = (a, b, k) => { const x = rgb(a), y = rgb(b); return `rgb(${x.map((v, i) => Math.round(lerp(v, y[i], clamp01(k)))).join(',')})`; };
const pop = (k) => { k = clamp01(k); return k * (1 + .35 * Math.sin(Math.PI * k)); };
function disk(x, y, r, spin = 0, c = '#c9d2ee') { dot(x, y, r, c); dot(x, y, r * .78, mix(c, '#161c33', .18)); g.save(); g.translate(x, y); g.rotate(spin); g.beginPath(); g.arc(0, 0, r * .56, -.5, .5); g.strokeStyle = C.cream; g.lineWidth = r * .1; g.stroke(); g.restore(); dot(x, y, r * .3, C.on); dot(x, y, r * .11, C.ink); }
// an engine: a ClickHouse in a virtual machine of its own
function engine(x, y, s, run, t = 0) { box(x - s / 2, y - s / 2, s, s, s * .2, mix('#2a3358', C.on, run), mix(C.edge, '#fff1cf', run), s * .06); const c = mix('#8e9ccf', C.ink, run); for (let k = 0; k < 4; k++) { const h = s * (.26 + .3 * run * Math.abs(Math.sin(t * 7 + k * 1.3)) + .06 * k * (1 - run)); box(x - s * .3 + k * s * .165, y + s * .3 - h, s * .1, h, s * .03, c); } }
function bubble(x, y, r, s = '?', c = C.cream) { dot(x, y, r, c); poly([[x - r * .5, y + r * .7], [x + r * .25, y + r * .9], [x - r * .6, y + r * 1.45]], c); s && txt(s, x, y + r * .42, { size: r * 1.25, w: 700, c: C.ink, al: 'center' }); }
function zs(x, y, s, t, o) { for (let k = 0; k < 3; k++) { const f = (t * .28 + k / 3) % 1; a1(o * Math.sin(Math.PI * f), () => txt('z', x + (f * 16 + Math.sin(f * 7) * 2) * s, y - f * 26 * s, { size: (5 + f * 9) * s, w: 700, c: C.dim })); } }
function house(i, x, y, lit, t, { cellar = 0, rack = 0, wild = 0, z = 0, spin = 0, bare = 0 } = {}) {
  const L = LOOK[i], { w, h, roof } = L, b = wild * Math.sin(t * 24) * .8, X = x - w / 2 + b, Y = y - h, wall = mix(L.wall, '#6d5a78', lit * .55), top = mix(L.top, '#a5716a', lit * .4);
  a1(lit * .32, () => { g.beginPath(); g.ellipse(x, y + 1, w * .95, 6, 0, 0, 7); g.fillStyle = C.on; g.fill(); });
  box(x + L.ch * w * .24 - 4 + b, Y - roof * .95, 8, roof * .9, 1, top);
  if (L.kind === 0) poly([[X - 4, Y], [x + b, Y - roof], [X + w + 4, Y]], top); else if (L.kind === 1) poly([[X - 3, Y], [X + 6, Y - roof * .8], [X + w - 6, Y - roof * .8], [X + w + 3, Y]], top); else poly([[X - 3, Y], [X - 3, Y - roof * .35], [X + w + 3, Y - roof], [X + w + 3, Y]], top);
  box(X, Y, w, h, 1, wall); const n = Math.floor((h - 20) / 17);
  for (let r = 0; r < n; r++) for (const s of [-1, 1]) { const wx = x + b + s * w * .23 - 5.5, wy = Y + 6 + r * 17; box(wx, wy, 11, 12, 1.2, mix(C.off, C.on, lit)); a1(lit, () => { wire([[wx + 5.5, wy + .6], [wx + 5.5, wy + 11.4]], '#b9812e', .8); wire([[wx + .6, wy + 5.5], [wx + 10.4, wy + 5.5]], '#b9812e', .8); }); a1(1 - lit * 2, () => { g.beginPath(); g.arc(wx + 5.5, wy + 5, 3.4, .35, Math.PI - .35); g.strokeStyle = '#7f8bbb'; g.lineWidth = 1.1; g.lineCap = 'round'; g.stroke(); }); }
  box(x + b - 5, y - 15, 10, 15, 1.4, mix('#222b50', '#e39a4e', lit)); dot(x + b + 2.6, y - 7, .9, C.cream);
  a1(lit * .5, () => { for (let k = 0; k < 3; k++) { const f = (t * .5 + k / 3) % 1; a1(1 - f, () => dot(x + L.ch * w * .24 + f * 8, Y - roof - 2 - f * 20, 2 + f * 4, '#8d97bd')); } });
  z && zs(x + L.ch * w * .24, Y - roof, 1, t + L.z * 9, z * (1 - lit));
  a1(cellar, () => { box(x - 21, y + 3, 42, 28, 3, '#0f1530', '#4a578c', 1); a1(rack, () => { for (let k = 0; k < 3; k++) { box(x - 13, y + 7 + k * 7, 26, 5.4, 1, '#5d6ba6'); dot(x + 9, y + 9.7 + k * 7, 1.1, Math.sin(t * 9 + k * 2) > 0 ? C.on : '#8a6a35'); } }); a1((1 - rack) * (1 - bare), () => disk(x, y + 17, 10.5, spin)); });
}
function truck(k, x, t, o, { roll = 0, runs = () => 0, warm = 1, n = 18 } = {}) { a1(o, () => {
  const L = x - 180; box(L, TY, 330, 62, 7, C.body, C.edge, 1.5); poly([[L + 330, TY + 62], [L + 330, TY + 16], [L + 350, TY + 16], [L + 368, TY + 40], [L + 368, TY + 62]], C.edge); poly([[L + 336, TY + 38], [L + 336, TY + 22], [L + 348, TY + 22], [L + 358, TY + 38]], '#cfd8f5');
  for (const q of [40, 78, 290, 344]) { dot(L + q, TY + 66, 11, '#0d1226'); g.save(); g.translate(L + q, TY + 66); g.rotate(roll); wire([[-6, 0], [6, 0]], C.edge, 2); wire([[0, -6], [0, 6]], C.edge, 2); g.restore(); }
  for (let s = 0; s < n; s++) engine(...slot(k, s, x), 15, runs(s), t + s); a1(warm, () => { engine(x + 62, TY + 27, 34, .32 + .1 * Math.sin(t * 2.4)); txt('ClickHouse', x + 84, TY + 25, { size: 9.5, w: 600 }); txt('already warm', x + 84, TY + 37, { size: 8, w: 400, c: '#dbe2f7' }); });
}); }
const slot = (k, s, x = TX[k]) => [x - 162 + (s % 9) * 21, TY + 18 + Math.floor(s / 9) * 26];
const SKY = [[0, '#121930', '#26305a'], [5, '#141c36', '#38406f'], [7.5, '#3a4a7c', '#96698a'], [10, '#355a85', '#3f648d'], [16, '#355a85', '#3f648d'], [19, '#37406f', '#a0637a'], [21.5, '#151d38', '#333c6a'], [24, '#121930', '#26305a']];
function sky(h, W, H, bodies = 1) { h = ((h % 24) + 24) % 24; let i = 0; while (SKY[i + 1][0] < h) i++; const [a, b] = [SKY[i], SKY[i + 1]], k = (h - a[0]) / (b[0] - a[0]), gr = g.createLinearGradient(0, 0, 0, H * .8); gr.addColorStop(0, mix(a[1], b[1], k)); gr.addColorStop(1, mix(a[2], b[2], k)); g.fillStyle = gr; g.fillRect(0, 0, W, H);
  const night = clamp01(h < 12 ? (7.5 - h) / 2 : (h - 18.5) / 2), r = seeded(3); a1(night, () => { for (let s = 0; s < 90; s++) { const x = r() * W, y = r() * 560, q = r(); a1(.25 + q * .5, () => dot(x, y, .8 + q * 1.3, C.cream)); } });
  const arc = (f, c, moon) => { if (f <= 0 || f >= 1) return; const x = 70 + f * 900, y = 420 - Math.sin(Math.PI * f) * 330; a1(bodies * clamp01(Math.sin(Math.PI * f) * 4), () => dot(x, y, 34, c)); }; arc((h - 6.2) / 13, '#ffd98a'); arc(((h + 24 - 19) % 24) / 11.5, '#e9ecf7', 1); return night; }
// the logo: the two o's are eyes
function logo(cx, y, size, open) { g.font = `700 ${size}px ${SANS}`; const a = g.measureText('Sn').width, z = g.measureText('zehouse').width, e = size * .5, gap = size * .07, W = a + z + 2 * e + 3 * gap; let x = cx - W / 2; txt('Sn', x, y, { size, w: 700 }); x += a + gap; for (let k = 0; k < 2; k++) { box(x, y - e, e, e, e * .24, mix('#2a3358', C.on, open), mix(C.edge, C.on, open), size * .025); a1(1 - open * 1.6, () => { g.beginPath(); g.arc(x + e / 2, y - e * .58, e * .26, .3, Math.PI - .3); g.strokeStyle = C.cream; g.lineWidth = size * .04; g.lineCap = 'round'; g.stroke(); }); a1(open, () => { wire([[x + e / 2, y - e * .92], [x + e / 2, y - e * .08]], '#b9812e', size * .022); wire([[x + e * .08, y - e / 2], [x + e * .92, y - e / 2]], '#b9812e', size * .022); }); x += e + gap; } txt('zehouse', x, y, { size, w: 700 }); }
const head = (s, sub, o) => a1(o, () => { txt(s, 100, 110, { size: 56, w: 700 }); sub && txt(sub, 100, 156, { size: 28, w: 400, c: '#cdd5ec' }); });

// The map uses exactly twenty streets of fifty houses. Light marks a completed
// check, not simultaneous tenants. Frames are functions of time, never timers.
const mint = '#85e3cd';
function city(t, K, p, win) {
  const { S, E } = K, start = t < S.h2, end = t > S.e1-.5, back = t >= S.s2 && !end;
  const opacity = end ? p(S.e1-.48,.55) : start ? 1-p(S.h2-.8,.75,ease.inOut) : win(S.s1-.4,S.r1+.15,.7);
  if (!opacity) return;
  a1(opacity, () => {
    sky(2,1920,1080,0);
    const delivery = end ? 0 : start ? p(K.send, E.h1-K.send-.4,ease.inOut) : p(S.s1+.5, E.s1-S.s1-2,ease.inOut);
    const done = back ? Math.floor(1000*p(S.s2+.65,K.score-S.s2-1,ease.linear)) : 0;
    const rise = start ? p(.25,2,ease.inOut) : 1;
    const area = 20, w = 34, h = 31;
    for (let r=0;r<area;r++) {
      const y = 238+r*h+Math.floor(r/5)*11;
      box(96,y+2,1728,2,1,'#40527f');
      for (let c=0;c<50;c++) {
        const i = r*50+c, x = 119+c*w+Math.floor(c/10)*5;
        const k = clamp01((rise - (r+c)*.009)*3);
        if (!k) continue;
        const rank=D.test.checked[i], sent=D.test.sent[i]<Math.floor(1000*delivery);
        const ok=rank<done, spark=ok ? clamp01(1-(done-rank)/36)*(1-p(K.score,.4)) : 0;
        const wall=ok ? mix('#408778',mint,spark) : ['#485a8f','#65527f','#4b5482','#545484'][(i*7+r)%4];
        const dy=Math.round(24*(1-k)) - 3*spark, b=y+dy, a=b-14-(i%3);
        poly([[x-12,a],[x-1,a-8],[x+12,a]],ok ? mint : '#949aca');
        g.fillStyle=wall; g.fillRect(x-10,a,20,b-a);
        g.fillStyle=ok ? C.cream : '#131d3d';
        g.fillRect(x-7,a+3,5,5);g.fillRect(x+2,a+3,5,5);
        g.fillStyle=sent ? C.on : '#212c51';g.fillRect(x-2,b-5,4,5);
        if (ok) { g.fillStyle=mint; g.fillRect(x-10,b-2,20,2); }
      }
    }
    if (end) return;
    if (start) {
      const metric=(x,n,sub,a)=>a1(p(a,.55),()=>{
        const y=115+25*(1-p(a,.55)); txt(n,x,y,{size:79,w:700,c:C.on});
        txt(sub,x,y+47,{size:32,w:500}); });
      metric(104,'1,000','private databases',S.h1-.5);
      metric(715,fmt(D.test.rows),'synthetic events',K.billion-.2);
      metric(1480,String(D.test.workers),'spot workers',K.spot-.2);
      a1(p(K.send-.2,.4),()=>{txt('One new event per house',102,915,{size:40,w:600});txt((D.test.bytes/2**30).toFixed(1)+' GiB in data parts    ·    3 control VMs    ·    1 test client',1814,915,{size:30,al:'right',c:C.dim});});
    } else {
      head(back?'Did every house get the right delivery?':'A different marker for each house',
           back?'Gold means delivered. Green means the marker and total matched.':'A gold door means the gate confirmed the write.',1);
      const n=back?done:Math.floor(1000*delivery);
      txt(fmt(n)+' / 1,000',1816,124,{size:72,c:back?mint:C.on,w:700,al:'right'});
      if (!back) a1(p(E.s1-3,.45),()=>txt(D.test.delivery_s.toFixed(2)+' s for 1,000 writes     ·     '+D.test.open+' customer engines opened     ·     '+D.test.workers+' spot workers',960,916,{size:35,w:600,al:'center'}));
      else txt(done===1000?'Median '+D.test.median.toFixed(2)+' s      ·      p95 '+D.test.p95.toFixed(2)+' s      ·      5 queries at a time':'Checking in shuffled order',960,916,{size:36,c:done===1000?mint:C.cream,w:600,al:'center'});
    }
  });
}

function forkScene(t,K,p,win) {
  const {S,E}=K, d=D.test.fork, centre={al:'center'};
  a1(win(S.c1-.4,S.e1-.33,.6),()=>{
    const split=p(K.watch-.2,1.05,ease.inOut), extra=p(K.add,.65,ease.inOut), drop=p(K.drop,.65,ease.inOut), fresh=p(K.reopen,.7,ease.inOut);
    const l=960-split*438, r=960+split*438;
    const base=fmt(d.seed_rows), size=(d.active_part_bytes/2**30).toFixed(1);
    head('How do you fork a billion rows?', 'One committed disk version   /   '+size+' GiB in ClickHouse parts   /   Google Cloud Storage',1);
    const wireTo=(x,alpha)=>a1(alpha,()=>{
      wire([[x,511],[x,588],[960,588],[960,702]],C.edge,5);
      for(let j=0;j<4;j++) {
        let q=(t*.47+j*.25)%1;
        const xx=lerp(x,960,clamp01((q-.2)/.6));
        dot(xx,q<.2?511+q*385:q<.8?588:588+570*(q-.8),6,C.cream);
      }
    });
    wireTo(l,1);wireTo(r,split*(1-drop));
    const diskTop=(x,copy)=> {
      const a=copy?split*(1-drop):1, ink=copy?C.on:mint;
      a1(a,()=>{
        at_(x,395-(copy?drop*90:0),1,()=>{
          disk(0,-29,78,t*.65,copy?'#ffd88e':'#9ae6d8');
          txt(copy?'Private fork':fresh?'Reopened original':'Original',0,-145,{size:42,w:600,c:ink,...centre});
          txt(fmt(copy && extra>.5 ? d.private_fork.rows : d.seed_rows),0,99,{size:54,w:700,...centre});
          if(copy) a1(extra,()=>{box(72,-82,156,62,15,C.on);txt('+1 row',150,-39,{size:34,w:700,c:C.ink,...centre});});
        });
      });
    };
    diskTop(l,false);diskTop(r,true);
    a1(win(K.bucket-1,K.watch+.1),()=>txt('Copy the bucket?',1360,385,{size:43,c:C.on,w:600}));
    a1(split*(1-drop),()=>{
      const v=d.private_fork, segment=(x,label,value,color)=>{
        txt(label,x-8,919,{size:32,c:C.cream,al:'right',w:500});
        txt(value,x+8,919,{size:39,c:color,w:700});
      };
      segment(492,'Fork VM',v.fork_and_ready_ms+' ms',C.cream);
      segment(960,'Copy disk',v.disk_copy_ms+' ms',C.on);
      segment(1416,'Attach table',(v.attach_ms/1000).toFixed(2)+' s',C.cream);
    });
    a1(p(K.layer-.25,.4)*(1-drop),()=>{box(1316,621,368,64,14,extra>.5?C.on:'#283966',C.on,2);txt(extra>.5?'One private change':'New writable layer',1500,665,{size:32,c:extra>.5?C.ink:C.cream,w:600,...centre});});
    a1(fresh,()=>{txt('Extra rows in the original',r,332,{size:38,c:C.dim,...centre});txt(String(d.fresh_view.private_rows),r,483,{size:155,w:700,c:mint,...centre});});
    // A single row of blocks, no duplicated base on the right.
    box(312,702,1296,161,22,'#111932',C.edge,2);
    for(let i=0;i<16;i++){
      const x=346+i*77;box(x,732,68,66,8,['#5766a2','#5a7bba','#716198','#6e84bc'][i%4]);
      for(let j=0;j<3;j++) box(x+11,747+j*13,18+((j*9+i*7)%29),5,2,'#b7c8eb');
    }
    txt('Copy-on-write    /    Shared blocks in one virtax pool',960,840,{size:31,w:600,...centre});
  });
}

defineFilm({
  fonts: [400, 500, 600, 700].map((w) => `${w} 20px "Instrument Sans"`),
  build: async () => {
    D = await (await fetch('data.json')).json(); const V = await (await fetch('voice/en/timings.json')).json(); let t = 1.0; const S = {}, voice = [], beats = [];
    for (const id of ORDER) { S[id] = t; voice.push({ id, t, src: `voice/en/${id}.wav`, words: V[id].words, dur: V[id].dur }); t += V[id].dur + GAP[id]; }
    const nrm = (w) => w.toLowerCase().replace(/[^a-z]/g, ''), at = (id, w, n = 1) => { for (const [x, a] of V[id].words) if (nrm(x) === w && !--n) return S[id] + a; throw Error(`${id}: ${w}`); }, E = Object.fromEntries(ORDER.map((i) => [i, S[i] + V[i].dur]));
    D.test = await (await fetch('scale.json')).json();
    const K = { S, E, billion:at('h1','five'), spot:at('h1','two'), send:at('h1','send'), delivery:at('h2','arrives'),
      snooze:at('i1','snooze'), sign:at('i1','this'), gate:at('i1','gate'), disk:at('i1','disk'), ack:at('i1','confirms'),
      knocks:at('w1','knocks'), forks:at('w1','forks'), plugs:at('w1','plugs'), delta:at('w1','catches'), on:at('w1','on'),
      grouped:at('w2','grouped'), first:at('w2','first'), second:at('w2','second'), dozes:at('w2','dozes'), score:at('s2','thousand'),
      wild:at('r1','wild'), pile:at('r1','pile'), roll:at('r1','roll'), melts:at('r1','melts'), out:at('r1','roll',2),
      plug:at('p1','plug'), another:at('p1','another'), picks:at('p1','picks'), flow:at('p1','twentyfour'), lost:at('p1','lost'),
      watch:at('c1','watch'), bucket:at('c1','bucket'), layer:at('c1','changes'), add:at('c2','one'), drop:at('c2','threw'), reopen:at('c2','original'), ask:at('e1','ask') };
    const duration = Math.round((E.e1 + 4.2) * 60) / 60, st = { h1: E.h1, h2: E.h2, i1: E.i1 - .6, w1: E.w1 - .2, w2: K.second + 1, s1: E.s1 - 1, s2: K.score + .6, r1: K.melts, p1: E.p1, c1: E.c1, c2: E.c2, e1: E.e1 + 2 }; ORDER.forEach((id, i) => beats.push({ id, t: S[id], end: i < 11 ? S[ORDER[i + 1]] : duration, still: st[id], label: id }));
    const s = (x, name, gain = .6, o = {}) => ({ t: x, kind: 'sfx', name, gain, ...o }), cues = [s(K.snooze + .5, 'click1', .9), s(K.knocks - .35, 'knock', .9), s(K.forks, 'card-slide', .7), s(K.plugs + .35, 'click2', .8), s(K.on, 'click1', .9), s(K.ack,'check1',.5), s(K.first,'chip',.5), s(K.second,'check2',.5), s(K.score,'stamp',.6), s(K.dozes + .3, 'click2', .6), s(K.pile, 'chip', .5), s(K.roll, 'card-slide', .5), s(K.plug + .15, 'padlock', 1), s(K.picks, 'click1', .8), s(K.flow, 'check1', .6), s(K.lost + .2, 'stamp', .6), s(K.watch,'card-slide',.6), s(K.add,'pock',.6), s(K.drop,'card-slide',.5), s(K.reopen,'check3',.6), s(K.ask + .1, 'click1', .8)];
    for (let k = 0; k < 10; k++) cues.push(s(S.s1 + .3 + k * .62, k % 2 ? 'click2' : 'click1', .28));
    return { fps: 60, duration, beats, K, cues, voice, captions: buildCaptions(voice.map((v) => ({ t: v.t, words: v.words }))),
      audio: { bpm: 80, key: 'D', bedGain: .36, bedPluck: 'low', sections: [{ t: 0, level: 0 }, { t: K.sign, level: 1 }, { t: K.on, level: 2 }, { t: K.plug, level: 0 }, { t: K.flow, level: 2 }, { t: S.c1, level: 1 }, { t: S.e1, level: 0 }], motif: [], cues, voice: voice.map(({ src, t: x }) => ({ src, t: x })), duck: { db: -9 }, samples: Object.fromEntries([...new Set(cues.map((c_) => c_.name))].map((n) => [n, `sfx/${n}.wav`])) } };
  },
  paint: (t, TL, P) => {
    const cv = layer(P.stage, 'cv', 'canvas'); if (cv.width !== P.W) { cv.width = P.W; cv.height = P.H; } g = cv.getContext('2d'); g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1;
    const K = TL.K, S = K.S, E = K.E, p = (a, d = .6, e = ease.out) => prog(t, a, a + d, e), win = (a, b, d = .45) => Math.min(prog(t, a, a + d), 1 - prog(t, b - d, b, ease.inOut));
    // the camera: one path through the whole film
    const cam = track([[0, { x: 846, y: 612, z: 4.9 }], [S.i1 - .3, { x: 838, y: 612, z: 5.1 }], [S.i1 + 1.6, { x: 768, y: 628, z: 4.4 }], [S.w1 - .9, { x: 768, y: 628, z: 4.4 }], [S.w1 + 1.0, { x: 874, y: 678, z: 3.7 }], [S.s1 - 1.2, { x: 874, y: 678, z: 3.75 }], [S.s1 + .9, { x: 960, y: 478, z: 1.1 }], [S.r1 - .8, { x: 960, y: 478, z: 1.1 }], [S.r1 + .8, { x: 960, y: 425, z: 1.06 }], [S.p1 - 1.2, { x: 960, y: 425, z: 1.06 }], [S.p1 + 1.0, { x: 2520, y: 575, z: 2.15 }], [S.c1 - .5, { x: 2520, y: 575, z: 2.15 }], [S.c1 - .1, { x: 960, y: 478, z: 1 }], [S.e1 - .5, { x: 960, y: 500, z: 1.12 }], [TL.duration, { x: 960, y: 440, z: 1.0 }]], t);
    const night = sky(2, P.W, P.H, t < S.i1 ? 1 : 0), comp = t > S.c1 - .5 && t < S.e1 - .3;
    const lit = new Float32Array(100), runs = {};
    if (t<S.s1) lit[HERO]=p(K.on-.2,.4)*(1-p(K.dozes,.45));
    // the wild customer: processors asked for and machines there, as recorded
    const rt = t < K.melts ? lerp(44, 176, prog(t, K.wild - .4, K.melts, ease.linear)) : lerp(176, 262, prog(t, K.melts, K.out - .3, ease.linear)), want = track(D.scale.map((x) => [x[0], x[2]]), rt, ease.linear), wild = t > K.wild - .4 && t < S.p1 ? 1 : 0;
    if (wild) lit[WILD] = p(K.wild - .2, .3) * (1 - p(E.r1 + .2, .5));
    const TJ = D.scale.find((x) => x[1] === 3)[0], TJ4 = D.scale.find((x) => x[1] === 4)[0], when = (s) => K.wild - .4 + (s - 44) / 132 * (K.melts - K.wild + .4), in3 = p(when(TJ) - .9, 1.4), in4 = p(when(TJ4) - .7, 1.4), gone = p(K.out - .2, 1.5, ease.in);
    lit.forEach((v, i) => { if (v > .02 && (i !== HERO || t >= S.s1)) { const k = i % 2, s = (i * 7) % 18; runs[k * 18 + s] = Math.max(runs[k * 18 + s] || 0, v); } }); const busy = wild ? Math.min(72, want / 6) : 0;
    // ---- the world
    g.save(); g.translate(P.W / 2, P.H / 2); g.scale(cam.z, cam.z); g.translate(-cam.x, -cam.y);
    if (!comp) { const street = p(K.sign - .5, 1.4, ease.inOut);
      for (let r = 0; r < 4; r++) {
        const y = 220 + r * 140, ground = mix(['#1d2548', '#1a2242', '#171e3c', '#141a35'][r], '#33506f', (1 - night) * .55); a1(r < 3 ? street : 1, () => { g.fillStyle = ground; g.fillRect(-900, y - 2, 4600, r < 3 ? 150 : 1200); });
        if (t > S.s1 - 1.3) for (let i = r * 25; i < r * 25 + 25; i++) if (lit[i] > .05) { const [sx, sy] = slot(i % 2, (i * 7) % 18), gx = HX(i) + 32; a1(lit[i] * .75, () => wire([[HX(i), y + 1], [HX(i), y + 8], [gx, y + 8], [gx, 690], [sx, 690], [sx, sy - 7]], C.on, 1.6)); }
        for (let i = r * 25; i < r * 25 + 25; i++) if (i !== HERO) { const k = p(K.sign - .4 + Math.abs(col(i) - 9) * .09, .6) * (col(i) > 10 ? 1 - win(S.w1 - .5, S.s1 - .1, .8) : 1); if (k > 0) a1(k, () => house(i, HX(i), HY(i) + (1 - k) * 14, lit[i], t, { wild: i === WILD ? wild * clamp01(want / 200) : 0, z: cam.z > 2 ? (t > S.w1 && col(i) > 10 ? 0 : .9) : i % 4 === 1 ? .9 : 0 })); }
      }
      const wOn = t > S.w1 - 1 && t < S.s1 + 1, tr = p(S.w1 - .6, .8), plugK = p(K.plugs-.25,.65,ease.inOut), [sx, sy] = [768, TY + 31], cell = t < S.s1 + .3 ? 1 : 1 - p(S.s1 + .3, .5);
      a1(t < S.w1 - 1 ? 0 : 1, () => TX.forEach((x0, k) => { const o = k === 0 ? tr : k === 1 ? p(S.s1 - .9, .7) : wild ? 1 : 0, off = k === 2 ? -620 * (1 - in3 + gone) : k === 3 ? 620 * (1 - in4 + gone) : 0; const n0 = wild ? busy : 0; if (o) truck(k, x0 + off, t, o, { roll: off / 11, n: wOn && k === 0 && t < S.s1 - .8 ? 0 : 18, runs: (s) => Math.max(k < 2 ? runs[k * 18 + s] || 0 : 0, clamp01(n0 - (k * 18 + s))) }); }));
      house(HERO, 768, 640, lit[HERO], t, { cellar: cell, rack: 0, z: 1, spin: t * (.3 + lit[HERO] * 3) });
      if (wOn && t < S.s1 - .1) { // the fork, seen closely
        const live = 1 - p(K.dozes + .5, .6), f = p(K.forks, .8, ease.inOut); a1(f > 0 ? live : 0, () => { wire([[768, 672], [768, 672 + (sy - 13 - 672) * plugK]], C.on, 2.6); engine(lerp(TX[0] + 62, sx, f), lerp(TY + 27, sy, f) - Math.sin(Math.PI * f) * 22, 30, p(K.on - .2, .3), t); if (f > 0 && f < 1) a1(1 - f, () => engine(TX[0] + 62, TY + 27, 34 + f * 14, .5)); });
        const q = p(K.knocks - .9, .8, ease.inOut); a1(q * (1 - p(K.on + .3, .4)), () => bubble(lerp(900, 806, q), lerp(540, 612, q) + (t < K.forks ? Math.abs(Math.sin((t - K.knocks) * 9)) * -2.2 : 0), 10));
        a1(win(K.on + .4, K.dozes, .35), () => { bubble(808,612,11,null,C.on);txt('1B',808,615,{size:8,w:700,c:C.ink,al:'center'}); });
      }
      if (wild) { const n = Math.round(busy); for (let k = 0; k < n; k++) { const rr = Math.floor(k / 15), c0 = k % 15, side = c0 % 2 ? 1 : -1, x = HX(WILD) + side * Math.ceil(c0 / 2) * 25 + (rr % 2) * 12, y = 112 - rr * 25 + Math.sin(t * 5 + k) * 1.8; a1(clamp01(busy - k), () => bubble(x, y, 10)); } }
      // the gate: where new rows come in
      if (cam.x > 1500) {
        const B = 640, X = [2400, 2580, 2760], cut = p(K.plug + .15, .2), mv = p(K.another, 1.1, ease.inOut), on2 = p(K.picks + .1, .25); X.forEach((x, k) => { const o = k === 0 ? 1 - cut : k === 1 ? on2 : 0; a1(o * .3, () => { g.beginPath(); g.ellipse(x, B, 90, 9, 0, 0, 7); g.fillStyle = C.on; g.fill(); }); poly([[x - 68, B - 96], [x, B - 134], [x + 68, B - 96]], mix('#4a5a8c', '#a5716a', o * .6)); box(x - 58, B - 96, 116, 96, 2, mix('#38456f', '#6d5a78', o * .6)); box(x - 42, B - 80, 84, 46, 4, mix(C.off, C.on, o)); box(x - 42, B - 24, 84, 7, 3, C.ink); txt('new rows', x, B - 6, { size: 11, w: 600, al: 'center' });
          const py = B + 34, out = k === 0 ? cut * 20 : 0; wire([[x + 30, B], [x + 30, py], [x + 44 + out, py + out * .5]], C.edge, 3); box(x + 44 + out, py - 6 + out * .5, 12, 12, 2, C.cream); for (const q of [-3, 3]) box(x + 56 + out, py + q - 1 + out * .5, 7, 2, 1, C.cream); box(x + 63, py - 11, 14, 22, 3, '#0f1530', C.edge, 1.5); });
        const rate = 23.5839 / (K.flow - K.plug), dx = lerp(X[0], X[1], mv), dy = B - 57 - Math.sin(Math.PI * mv) * 90; disk(dx, dy, 17, t * (cut && !on2 ? 0 : 2)); 
        // rows: a stream into the first, a queue while nobody takes them, then into the second
        const door = (k) => [X[k] - 60, B - 21]; for (let k = 0; k < 90; k++) { const born = S.p1 - 1 + k * .17; if (t < born) continue; const arrive = born + 1.1, stuck = arrive > K.plug + .1 && arrive < K.flow, q = Math.max(0, Math.round((arrive - K.plug) / .17)), go = stuck ? K.flow + q * .045 : arrive, to = arrive < K.plug + .1 ? 0 : 1; if (t > go + (to ? .75 : 0)) continue; const u = clamp01((t - born) / 1.1), qx = X[0] - 118 - (q % 9) * 15, qy = B - 14 - Math.floor(q / 9) * 15, sx0 = 2020, sy0 = 575; let x, y;
          if (stuck || to) { const [x1, y1] = stuck ? [qx, qy] : [X[0] - 118, B - 40]; x = lerp(sx0, x1, u); y = lerp(sy0, y1, u * u); if (t > go) { const v = ease.inOut(clamp01((t - go) / .75)), [d0, d1] = door(1); x = lerp(x1, d0, v); y = lerp(y1, d1, v) - Math.sin(Math.PI * v) * 120; } } else { const [d0, d1] = door(0); x = lerp(sx0, d0, u); y = lerp(sy0, d1, u * u); }
          box(x - 5, y - 5, 10, 10, 2.5, C.on); }
      }
    }
    g.restore();
    // ---- words and numbers
    a1(win(S.h2-.25,S.i1-.2),()=>{
      box(1040,165,700,535,32,'#10183a','#35436c');
      txt('One sleeping customer',1100,251,{size:46,w:600});
      txt('02:00',1093,430,{size:150,w:700,c:C.on});
      const sent=p(K.delivery-.25,.85,ease.inOut), y=557;
      wire([[1110,y],[1650,y]],'#57699a',5);
      box(1100+482*sent,y-24,72,48,8,C.on);
      wire([[1106+482*sent,y-18],[1136+482*sent,y+3],[1166+482*sent,y-18]],C.ink,4);
      a1(p(K.delivery+.55,.4),()=>txt('1 incoming event',1100,642,{size:38,c:C.cream}));
    });
    a1(win(K.sign-.25,S.w1-.6),()=>logo(960,190,150,0));
    a1(win(K.gate-.5,S.w1-.5),()=>{
      box(1000,641,772,212,24,'#10183a','#485787');
      txt('Shared gate',1050,710,{size:39,w:600});
      const v=p(K.disk-1,1,ease.inOut);
      for(let j=0;j<7;j++) box(1050+52*j,750,44,55,7,'#4e6599');
      box(1050+364*v,750-75*Math.sin(v*Math.PI),44,55,7,C.on);
      a1(p(K.ack-.12,.4),()=>{txt('On disk',1510,710,{size:38,w:600,c:mint});txt('Confirmed',1510,796,{size:36,c:mint});});
    });
    a1(win(S.w1+.65,S.s1-.4),()=>box(1110,92,740,548,28,'#10183a','#485787',2));
    a1(win(S.w1+.75,S.w2-.08),()=>{
      txt('One query arrives',1160,186,{size:54,w:700});
      ['Fork warm ClickHouse','Attach a disk copy','Replay pending rows','Run the query'].forEach((line,i)=>{
        const k=p([K.forks,K.plugs,K.delta,K.on][i]-.25,.42);
        box(1160,243+89*i,47,47,12,mix('#35436c',C.on,k));
        txt(String(i+1),1183,277+89*i,{size:30,w:700,c:mix(C.dim,C.ink,k),al:'center'});
        txt(line,1235,281+89*i,{size:41,w:600,c:mix('#96a5cf',C.cream,k)});
      });
    });
    a1(win(S.w2-.1,S.s1-.42),()=>{
      txt('1 billion events + 1 marker',1150,159,{size:43,w:700});
      const rows=D.test.scan.runs[0].answer.split('\n').map(l=>l.split('\t')).filter(r=>r[0]!=='XX');
      txt('Country',1150,211,{size:26,c:C.dim});
      txt('Rows',1460,211,{size:26,c:C.dim,al:'right'});
      txt('Sum of amounts',1808,211,{size:26,c:C.dim,al:'right'});
      for(const [i,[code,n,amount]] of rows.entries()){
        const y=252+i*39,k=p(K.grouped+i*.1,.6);
        a1(k,()=>{
          txt(code,1152,y,{size:29,c:C.on,w:600});
          txt(fmt(n),1460,y,{size:29,al:'right',w:600});
          txt(fmt(amount),1808,y,{size:29,al:'right',w:600});
        });
      }
      for(const [i,label] of ['From asleep','Repeat'].entries()){
        const x=1150+345*i;
        a1(p((i?K.second:K.first)-.18,.35),()=>{
          txt(label,x,522,{size:30,c:C.dim});txt(D.test.scan.runs[i].seconds.toFixed(2)+' s',x,599,{size:66,c:C.on,w:700});
        });
      }
    });
    a1(win(K.wild - .3, S.p1 - .5), () => { txt('One customer goes wild', 100, 96, { size: 50, w: 700 }); txt('Separate 100-database run   /   time compressed', 100, 140, { size: 28, c: '#dfe5f5' }); const n = 2 + (t > when(TJ) + .2 ? 1 : 0) + (t > when(TJ4) + .3 ? 1 : 0) - (t > K.out + .8 ? 2 : 0); txt(`${n} machines`, 1820, 96, { size: 50, w: 700, c: C.on, al: 'right' }); txt(want < 2 ? 'nothing to do yet' : `${fmt(want)} processors asked for`, 1820, 140, { size: 28, c: '#dfe5f5', al: 'right' }); });
    { const pc = clamp01((t - K.plug - .15) / (K.flow - K.plug - .15)) * 23.6, c = D.check; a1(win(S.p1 + .3, S.c1 - .4), () => { txt('Someone pulls the plug', 100, 110, { size: 56, w: 700 }); txt('Separate failover test   /   clients retry   /   time compressed', 100, 156, { size: 28, w: 400, c: '#dfe5f5' }); a1(p(K.plug, .2), () => txt(`${pc.toFixed(1)} s`, 1820, 150, { size: 120, w: 700, c: pc < 23.6 ? C.red : C.on, al: 'right' })); a1(p(K.lost - 1.5, .3), () => { txt(`${fmt(c.sent)} rows sent`, 100, 290, { size: 46, w: 600 }); }); a1(p(K.lost - .1, .3), () => txt(`${fmt(c.after - c.before)} rows there`, 100, 350, { size: 46, w: 700, c: C.on })); }); }
    if (comp) forkScene(t,K,p,win);
    if (t<S.h2 || (t>S.s1-.4 && t<S.r1+.15) || t>S.e1-.5) city(t,K,p,win);
    if (t > S.e1 - .5) { const o = p(S.e1 - .3, .7), open = p(K.ask, .3); a1(o * .84, () => { g.fillStyle = '#121930'; g.fillRect(0, 0, P.W, P.H); }); a1(o, () => { logo(960, 500, 230, open); txt('ClickHouse that sleeps until you ask', 960, 610, { size: 54, w: 500, al: 'center' }); a1(p(E.e1 + .5, .7), () => txt('1,000 private databases. Two spot workers. Built on virtax.', 960, 700, { size: 32, w: 400, al: 'center', c: '#cdd5ec' })); }); }
    a1(1 - prog(t, 0, .8), () => { g.fillStyle = '#0d1226'; g.fillRect(0, 0, P.W, P.H); }); a1(p(TL.duration - .9, .8), () => { g.fillStyle = '#0d1226'; g.fillRect(0, 0, P.W, P.H); });
    const cap = captionAt(TL.captions, t), c = layer(P.stage, 'caption'); css(c, { left: '0', right: '0', bottom: '40px', textAlign: 'center', opacity: cap ? '1' : '0' });
    html(c, cap ? `<span style="display:inline-block;padding:10px 22px;border-radius:10px;background:#0b1022;color:#f7f0e1;font:500 32px/1.3 'Instrument Sans';white-space:pre-line">${cap.text}</span>` : '');
  },
});
