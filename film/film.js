// Snoozehouse. One world, seen by one camera, painted from t alone: a street at night, a house for each database. Light on means awake.
// Recorded runs: trace.json (demo/replay.py), scale.json (see tools/scale_data.py) and the original overload and failover tests in data.json.
import { defineFilm, layer, css, html } from './lib/runtime.js';
import { prog, ease, lerp, clamp01, seeded, track } from './lib/motion.js';
import { buildCaptions, captionAt } from './lib/captions.js';
const C = { cream: '#f7f0e1', dim: '#aab3d0', on: '#ffc861', off: '#1b2342', red: '#ff8a6b', ink: '#161c33', body: '#46538a', edge: '#7685bd' };
const SANS = '"Instrument Sans"'; let D, g;
const GAP = { h1: .6, h2: .56, i1: .78, w1: .77, w2: .7, w3: .95, s1: .72, s2: 1.0, scan: .85, r1: .72, p1: .95, c1: 1.8, e1: 0 }, ORDER = Object.keys(GAP);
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
  const opacity = end ? p(S.e1-.48,.55) : start ? 1-p(S.h2-.8,.75,ease.inOut) : win(S.s1-.4,S.scan+.15,.7);
  if (!opacity) return;
  a1(opacity, () => {
    sky(2,1920,1080,0);
    const delivery = end || start ? 0 : p(S.s1+.5, E.s1-S.s1-2,ease.inOut);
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
      a1(p(K.billion-.2,.4),()=>{txt('Snoozehouse    /    built on virtax',102,915,{size:40,w:600});txt((D.test.bytes/2**30).toFixed(1)+' GiB in data parts    ·    3 control VMs    ·    1 test client',1814,915,{size:30,al:'right',c:C.dim});});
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

const panel = '#101833', stroke = '#41517e';
function mono(text,x,y,size,c=C.cream,al='left') {
  g.font = '500 '+size+'px ui-monospace, Menlo, Consolas, monospace';
  g.textAlign=al; g.textBaseline='alphabetic'; g.fillStyle=c; g.fillText(text,x,y);
}
function surface(label,sub){
  sky(2,1920,1080,0);
  head(label,sub,1);
}

// The recorder polls vx and asks the customer API. The playback clock follows
// the narration, while the times on the left are always the recorder's own.
function traceScene(t,K,p,win) {
  const {S}=K;
  a1(win(S.w2-.55,S.s1-.18,.48),()=>{
    const [start,seed,idle,send,ack,still,q,a,m,gone,q2,b,n,done]=D.trace.events;
    const id=s=>s.slice(0,12);
    const first=K.request+(a.ms-q.ms)/1000, retire=K.retire;
    const again=K.again+(b.ms-q2.ms)/1000;
    const marker=String(send.marker);
    surface('One number. Two virtax VMs.', 'Recorded cluster run   /   '+start.utc.slice(0,10)+'   /   separate test   /   edited for time');
    mono('gcp/record.sh',1818,106,32,mint,'right');
    box(100,204,1092,672,28,'#0a1126',stroke,2);
    txt('Cluster log',150,274,{size:41,w:600});
    mono(start.db,1140,271,31,C.dim,'right');
    wire([[150,309],[1140,309]],stroke,2);
    const lines=[
      [S.w2+.1,seed,'seed',fmt(seed.rows)+' rows'],
      [K.point,seed,'vx point',id(seed.point)],
      [K.point+.48,idle,'vx disk','0 attached to this database'],
      [K.send,send,'insert','user = '+marker,C.on],
      [K.acknowledge,ack,'gate','write confirmed',mint],
      [K.acknowledge+.28,still,'vx disk','0 attached to this database'],
      [K.request,q,'query','count()  ·  marker'],
      [first,a,'result',a.tsv.split('\t').join('   '),C.on],
      [first+.18,m,'vx machine',id(m.machine)+'  on  '+m.on,mint],
      [first+.44,m,'vx disk',id(m.disk)+'  attached'],
      [retire,gone,'retired',id(gone.machine)+'  removed',C.dim],
      [K.again,q2,'query','same SQL'],
      [again,b,'result',b.tsv.split('\t').join('   '),C.on],
      [again+.18,n,'vx machine',id(n.machine)+'  on  '+n.on,mint],
      [again+.38,done,'verified','same marker, new machine',mint],
    ];
    const shown=lines.filter(r=>t>=r[0]);
    const scroll=shown.slice(8).reduce((sum,r)=>sum+p(r[0],.17),0);
    g.save();g.beginPath();g.rect(122,323,1050,518);g.clip();
    shown.forEach(([at,e,source,detail,c],i)=>{
      const y=376+63*(i-scroll);
      a1(p(at,.18),()=>{
        mono((e.ms/1000).toFixed(2)+'s',152,y,27,C.dim);
        mono(source,306,y,29,'#9dacdf');
        mono(detail,568,y,30,c);
      });
    });
    g.restore();
    box(1220,204,600,672,28,panel,stroke,2);
    const num=t>=K.send, active=t>=first+.18 && t<retire, second=t>=again+.18, right={al:'center'};
    txt(num?'Your marker':'Starting rows',1520,307,{size:38,c:C.dim,...right});
    txt(num?marker:fmt(seed.rows),1520,427,{size:num?102:88,w:700,c:num?C.on:C.cream,...right});
    wire([[1276,485],[1764,485]],stroke,2);
    if(t<first+.18) {
      txt(t>=K.request?'Opening database':t<K.acknowledge?'Customer at rest':'Saved at the gate',1520,610,{size:45,w:600,c:mint,...right});
      txt(t>=K.request?'Query in flight':'No customer VM attached',1520,688,{size:35,...right});
      txt(idle.workers.length+' spot workers available',1520,784,{size:30,c:C.dim,...right});
    } else {
      const row=(y,v,machine,quiet)=>{
        txt(v.worker+'   /   '+(quiet?'retired':'running'),1276,y,{size:32,c:quiet?C.dim:mint});
        mono(id(machine.machine),1276,y+48,33,quiet?C.dim:C.cream);
        mono(v.tsv.split('\t')[2],1760,y+48,34,C.on,'right');
      };
      row(560,a,m,!active);
      if(second) row(722,b,n,false);
      else if(active) {
        const f=p(first,retire-first,ease.linear);
        txt('Idle timeout    15 s',1276,725,{size:31,c:C.dim});
        box(1276,755,486,12,6,stroke); box(1276,755,486*f,12,6,mint);
      } else txt('Waiting for the next query',1276,740,{size:34,c:C.dim});
    }
    mono(t<K.request?'vx machine list --json    /    vx disk list --json':q.sql,960,927,31,C.cream,'center');
  });
}

function scanScene(t,K,p,win) {
  a1(win(K.S.scan-.48,K.S.r1+.15,.52),()=>{
    const [cold,repeat]=D.test.scan.runs;
    surface('Where did the time go?','1,000,000,000 events + 1 marker   /   '+cold.worker+'   /   same result on both runs');
    box(100,212,1720,126,22,panel,stroke,2);
    mono(D.test.scan.sql,146,288,30,C.cream);
    const lead=K.grouped, bar=(y,label,run,from)=>{
      const f=p(from,1.14,ease.inOut), width=1230, scale=width/cold.seconds, x=110;
      txt(label,x,y-37,{size:43,w:600});
      txt(run.seconds.toFixed(2)+' s',1804,y+59,{size:73,w:700,c:C.on,al:'right'});
      box(x,y,width,72,12,'#293660');
      const opened=run.open_ms/1000, query=run.query_ms/1000;
      if(opened) box(x,y,scale*opened*f,72,9,'#94a9ef');
      box(x+scale*opened*f,y,scale*query*f,72,9,mint);
    };
    a1(p(lead,.5),()=>bar(481,'From a sleeping database',cold,lead));
    a1(p(K.first,.45),()=>{
      box(112,590,25,25,6,'#94a9ef');txt('Open '+(cold.open_ms/1000).toFixed(2)+' s',156,613,{size:32});
      box(515,590,25,25,6,mint);txt('Query '+(cold.query_ms/1000).toFixed(2)+' s',559,613,{size:32});
      txt('Replay '+cold.fetch_ms+' ms',1000,613,{size:32,c:C.dim});
    });
    a1(p(K.second,.42),()=>bar(760,'Immediate repeat',repeat,K.second));
    txt('Client wall time includes replay and transport.',110,907,{size:30,c:C.dim});
  });
}

function forkScene(t,K,p,win){
  a1(win(K.S.c1-.55,K.S.e1-.32,.45),()=>{
    const d=D.test.fork, centre={al:'center'};
    surface('Try a migration on a private fork.','One billion rows   /   test change: one extra row');
    box(175,250,1570,600,32,panel,stroke,2);
    const close=p(K.drop,.65), split=p(K.branch-.4,.65,ease.inOut);
    const card=(x,copy)=>{
      const color=copy?C.on:mint;
      disk(x,437,88,t*.56,copy?'#ffd88e':'#9ae6d8');
      txt(copy?'Private fork':'Original',x,334,{size:42,w:600,c:color,...centre});
      txt(fmt(copy && t>K.add?d.private_fork.rows:d.seed_rows),x,627,{size:65,w:700,...centre});
      txt(copy?(t>K.add?'+1 test row':'Ready to experiment'):'Committed version',x,720,{size:39,c:color,...centre});
    };
    card(960-393*split,false);
    a1(split*(1-close),()=>card(960+393*split,true));
    a1(close,()=>{
      txt('Changes discarded',1346,461,{size:48,w:600,...centre});
      txt(String(d.fresh_view.private_rows),1346,626,{size:122,c:mint,w:700,...centre});
      txt('extra rows in the original',1346,720,{size:36,c:mint,...centre});
    });
  });
}

defineFilm({
  fonts: [400, 500, 600, 700].map((w) => `${w} 20px "Instrument Sans"`),
  build: async () => {
    D = await (await fetch('data.json')).json(); const V = await (await fetch('voice/en/timings.json')).json(); let t = 1.0; const S = {}, voice = [], beats = [];
    for (const id of ORDER) { S[id] = t; voice.push({ id, t, src: `voice/en/${id}.wav`, words: V[id].words, dur: V[id].dur }); t += V[id].dur + GAP[id]; }
    const nrm = (w) => w.toLowerCase().replace(/[^a-z]/g, ''), at = (id, w, n = 1) => { for (const [x, a] of V[id].words) if (nrm(x) === w && !--n) return S[id] + a; throw Error(`${id}: ${w}`); }, E = Object.fromEntries(ORDER.map((i) => [i, S[i] + V[i].dur]));
    D.test = await (await fetch('scale.json')).json();
    D.trace = await (await fetch('trace.json')).json();
    const K = { S, E, billion:at('h1','five'), spot:at('h1','two'), delivery:at('h2','sends'),
      snooze:at('i1','sleep'), sign:at('i1','snoozehouse'), gate:at('i1','gate'), disk:at('i1','disk'), ack:at('i1','confirms'),
      capture:at('w1','capture'), knocks:at('w1','query'), forks:at('w1','forks'), plugs:at('w1','plugs'), delta:at('w1','replay'), on:at('w1','query',2), dozes:S.w2+.45,
      point:at('w2','million'), send:at('w2','sending'), acknowledge:at('w2','confirmed'),
      request:at('w3','ask'), retire:at('w3','goes'), again:at('w3','again'),
      score:at('s2','thousand'), grouped:at('scan','grouping'), first:at('scan','forty'), second:at('scan','again'),
      wild:at('r1','busy'), pile:at('r1','add'), roll:at('r1','joining'), melts:E.r1-1.6, out:E.r1+1,
      plug:at('p1','plug'), another:at('p1','another'), picks:at('p1','picked'), flow:at('p1','twenty')+.3, lost:at('p1','every'),
      branch:at('c1','fork'), add:at('c1','try')-.18, drop:at('c1','throw'), ask:at('e1','ask') };
    const duration = Math.round((E.e1 + 3.1) * 60) / 60;
    const st = { h1:E.h1, h2:E.h2-.3, i1:E.i1-.5, w1:E.w1-.1, w2:K.acknowledge+.85, w3:E.w3-.2, s1:E.s1-1, s2:K.score+.35, scan:E.scan-.2, r1:E.r1-.45, p1:E.p1-.2, c1:K.drop-.07, e1:E.e1+1 };
    ORDER.forEach((id, i) => beats.push({ id, t:S[id], end:S[ORDER[i+1]] ?? duration, still:st[id], label:id }));
    const s = (t,name,gain=.45) => ({t,kind:'sfx',name,gain});
    const cues = [s(K.snooze+.5,'click1'), s(K.ack,'check1'), s(K.knocks-.35,'knock',.62), s(K.forks,'card-slide'), s(K.plugs+.35,'click2'), s(K.on,'click1'),
      s(K.acknowledge,'check1'), s(K.retire,'click2'), s(K.again+.45,'chip'), s(K.score,'stamp'), s(K.second,'check2'),
      s(K.pile,'chip'), s(K.roll,'card-slide'), s(K.plug+.15,'padlock',.78), s(K.picks,'click1'), s(K.flow,'check1'), s(K.lost+.2,'stamp'),
      s(K.branch,'card-slide'), s(K.add,'pock'), s(K.drop,'card-slide'), s(K.ask+.1,'click1',.58)];
    for (let k = 0; k < 10; k++) cues.push(s(S.s1 + .3 + k * .62, k % 2 ? 'click2' : 'click1', .28));
    return { fps: 60, duration, beats, K, cues, voice, captions: buildCaptions(voice.map((v) => ({ t: v.t, words: v.words }))),
      audio: { bpm: 80, key: 'D', bedGain: .27, bedPluck: 'low', sections: [{ t: 0, level: 0 }, { t: K.sign, level: 1 }, { t: K.on, level: 2 }, { t: K.plug, level: 0 }, { t: K.flow, level: 2 }, { t: S.c1, level: 1 }, { t: S.e1, level: 0 }], motif: [], cues, voice: voice.map(({ src, t: x }) => ({ src, t: x })), duck: { db: -9 }, samples: Object.fromEntries([...new Set(cues.map((c_) => c_.name))].map((n) => [n, `sfx/${n}.wav`])) } };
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
        for (let i = r * 25; i < r * 25 + 25; i++) if (i !== HERO) { const k = p(K.sign - .4 + Math.abs(col(i) - 9) * .09, .6) * (col(i) > 10 ? 1 - win(S.w1 - .5, S.s1 - .1, .8) : 1); if (k > 0) a1(k, () => house(i, HX(i), HY(i) + (1 - k) * 14, lit[i], t, { wild: i === WILD ? wild * clamp01(want / 200) : 0, z: (1 - win(K.sign-.5,S.w1-.36)) * (cam.z > 2 ? (t > S.w1 && col(i) > 10 ? 0 : .9) : i % 4 === 1 ? .9 : 0) })); }
      }
      const wOn = t > S.w1 - 1 && t < S.s1 + 1, tr = p(S.w1 - .6, .8), plugK = p(K.plugs-.25,.65,ease.inOut), [sx, sy] = [768, TY + 31], cell = t < S.s1 + .3 ? 1 : 1 - p(S.s1 + .3, .5);
      a1(t < S.w1 - 1 ? 0 : 1, () => TX.forEach((x0, k) => { const o = k === 0 ? tr : k === 1 ? p(S.s1 - .9, .7) : wild ? 1 : 0, off = k === 2 ? -620 * (1 - in3 + gone) : k === 3 ? 620 * (1 - in4 + gone) : 0; const n0 = wild ? busy : 0; if (o) truck(k, x0 + off, t, o, { roll: off / 11, n: wOn && k === 0 && t < S.s1 - .8 ? 0 : 18, runs: (s) => Math.max(k < 2 ? runs[k * 18 + s] || 0 : 0, clamp01(n0 - (k * 18 + s))) }); }));
      house(HERO, 768, 640, lit[HERO], t, { cellar: cell, rack: 0, z: 1-win(K.sign-.5,S.w1-.36), spin: t * (.3 + lit[HERO] * 3) });
      if (wOn && t < S.s1 - .1) { // the fork, seen closely
        const live = 1 - p(K.dozes + .5, .6), f = p(K.forks, .8, ease.inOut); a1(f > 0 ? live : 0, () => { wire([[768, 672], [768, 672 + (sy - 13 - 672) * plugK]], C.on, 2.6); engine(lerp(TX[0] + 62, sx, f), lerp(TY + 27, sy, f) - Math.sin(Math.PI * f) * 22, 30, p(K.on - .2, .3), t); if (f > 0 && f < 1) a1(1 - f, () => engine(TX[0] + 62, TY + 27, 34 + f * 14, .5)); });
        const q = p(K.knocks - .9, .8, ease.inOut); a1(q * (1 - p(K.on + .3, .4)), () => bubble(lerp(900, 806, q), lerp(540, 612, q) + (t < K.forks ? Math.abs(Math.sin((t - K.knocks) * 9)) * -2.2 : 0), 10));
        a1(win(K.on + .4, K.dozes, .35), () => { bubble(808,612,11,null,C.on);txt('✓',808,615,{size:8,w:700,c:C.ink,al:'center'}); });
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
    a1(win(K.sign-.25,S.w1-.6),()=>{ logo(960,180,150,0); txt('Built on virtax',960,254,{size:44,c:mint,w:600,al:'center'}); });
    a1(win(K.gate-.5,S.w1-.5),()=>{
      box(1000,641,772,212,24,'#10183a','#485787');
      txt('Shared gate',1050,710,{size:39,w:600});
      const v=p(K.disk-1,1,ease.inOut);
      for(let j=0;j<7;j++) box(1050+52*j,750,44,55,7,'#4e6599');
      box(1050+364*v,750-75*Math.sin(v*Math.PI),44,55,7,C.on);
      a1(p(K.ack-.12,.4),()=>{txt('On disk',1510,710,{size:38,w:600,c:mint});txt('Confirmed',1510,796,{size:36,c:mint});});
    });
    a1(win(S.w1+.2,S.w2-.2),()=>{
      box(1062,92,782,736,28,panel,stroke,2);
      txt('Built on virtax',1118,190,{size:62,c:mint,w:700});
      const steps=[
        [K.capture,'Capture warm ClickHouse','vx machine capture'],
        [K.forks,'Fork the empty engine','vx machine create … --point …'],
        [K.plugs,'Attach a private copy','vx disk copy  +  vx machine plug'],
        [K.delta,'Replay and query','Snoozehouse  →  ClickHouse']
      ];
      steps.forEach(([at,line,cmd],i)=>{
        const k=p(at-.25,.42), y=260+143*i;
        box(1118,y,47,47,12,mix('#35436c',C.on,k));
        txt(String(i+1),1141,y+34,{size:30,w:700,c:mix(C.dim,C.ink,k),al:'center'});
        txt(line,1193,y+38,{size:42,w:600,c:mix('#96a5cf',C.cream,k)});
        mono(cmd,1193,y+92,29,mix('#93a1c9',mint,k));
      });
    });
    a1(win(K.pile-.2,S.p1-.18),()=>{
      box(283,374,1354,336,26,'#0a1126',stroke,2);
      txt('Cluster log    /    autoscaler',338,436,{size:35,w:600,c:C.dim});
      [0,1,4,5].forEach((index,i)=>{
        const reveal=[K.pile,K.pile+.46,when(TJ),when(TJ4)][i];
        a1(p(reveal,.24),()=>mono(D.trace.keeper[index],338,502+55*i,35,i<2?C.cream:mint));
      });
    });
    a1(win(K.wild - .65, S.p1 - .5), () => { txt('More workers for virtax forks', 100, 96, { size: 50, w: 700 }); txt('Separate 100-database run   /   time compressed', 100, 140, { size: 28, c: '#dfe5f5' }); const n = 2 + (t >= when(TJ) ? 1 : 0) + (t >= when(TJ4) ? 1 : 0); txt(`${n} spot workers`, 1820, 96, { size: 50, w: 700, c: C.on, al: 'right' }); txt(want < 2 ? 'nothing to do yet' : `${fmt(want)} processors asked for`, 1820, 140, { size: 28, c: '#dfe5f5', al: 'right' }); });
    { const pc = clamp01((t - K.plug - .15) / (K.flow - K.plug - .15)) * 23.6, c = D.check; a1(win(S.p1 + .3, S.c1 - .4), () => { txt('Someone pulls the plug', 100, 110, { size: 56, w: 700 }); txt('Separate failover test   /   clients retry   /   time compressed', 100, 156, { size: 28, w: 400, c: '#dfe5f5' }); a1(p(K.plug, .2), () => txt(`${pc.toFixed(1)} s`, 1820, 150, { size: 120, w: 700, c: pc < 23.6 ? C.red : C.on, al: 'right' })); a1(p(K.lost - 1.5, .3), () => { txt(`${fmt(c.sent)} rows sent`, 100, 290, { size: 46, w: 600 }); }); a1(p(K.lost - .1, .3), () => txt(`${fmt(c.after - c.before)} rows there`, 100, 350, { size: 46, w: 700, c: C.on })); }); }
    if (comp) forkScene(t,K,p,win);
    if (t<S.h2 || (t>S.s1-.4 && t<S.scan+.15) || t>S.e1-.5) city(t,K,p,win);
    if(t>=S.w2-.55 && t<S.s1) traceScene(t,K,p,win);
    if(t>S.scan-.49 && t<S.r1+.16) scanScene(t,K,p,win);
    if (t > S.e1 - .5) { const o = p(S.e1 - .3, .7), open = p(K.ask, .3); a1(o * .84, () => { g.fillStyle = '#121930'; g.fillRect(0, 0, P.W, P.H); }); a1(o, () => { logo(960, 500, 230, open); txt('ClickHouse that sleeps until you ask', 960, 610, { size: 54, w: 500, al: 'center' }); a1(p(K.ask + .45, .55), () => txt('Built on virtax', 960, 726, { size: 65, w: 700, al: 'center', c: mint })); }); }
    a1(1 - prog(t, 0, .8), () => { g.fillStyle = '#0d1226'; g.fillRect(0, 0, P.W, P.H); }); a1(p(TL.duration - .9, .8), () => { g.fillStyle = '#0d1226'; g.fillRect(0, 0, P.W, P.H); });
    const cap = captionAt(TL.captions, t), c = layer(P.stage, 'caption'); css(c, { left: '0', right: '0', bottom: '40px', textAlign: 'center', opacity: cap ? '1' : '0' });
    html(c, cap ? `<span style="display:inline-block;padding:10px 22px;border-radius:10px;background:#0b1022;color:#f7f0e1;font:500 32px/1.3 'Instrument Sans';white-space:pre-line">${cap.text}</span>` : '');
  },
});
