//! One small process takes in the inserts of every database. No ClickHouse runs for it.
//!
//! A batch of JSON lines is turned into ClickHouse's own column layout, appended to one log on one durable disk, synced
//! together with whatever else arrived meanwhile, and answered. The rows wait in memory by database until a fork asks
//! for them (`/delta`, in ClickHouse's Native format, nothing left to parse) or a writer has put them in the database's
//! disk for good (`/commit`). After a crash the log brings back exactly what was not committed. A batch sent again under
//! the same `x-batch` name is taken once.
//!
//! It is also the front door. A customer's token opens that customer's database and no other. Questions go on to the
//! worker that leads (`gate.rs`), and what must outlive every worker is kept here.
mod gate;
use axum::{body::Bytes, extract::{DefaultBodyLimit, Query, State}, http::{HeaderMap, StatusCode}, middleware, response::{IntoResponse, Response}, routing::{get, post}, Router};
use serde::{de::{DeserializeSeed, IgnoredAny, MapAccess, Visitor}, Deserialize, Serialize};
use std::{collections::{HashMap, VecDeque}, fs::{self, File, OpenOptions}, io::Write, path::PathBuf, sync::{mpsc, Arc, Mutex}, time::{Instant, SystemTime, UNIX_EPOCH}};

const SEGMENT: u64 = 256 << 20;
const BLOCK_ROWS: usize = 1 << 20;

#[derive(Clone, Copy, PartialEq)]
enum Kind { U(usize), I(usize), F32, F64, Str, Date, Dec(usize, u32) }
#[derive(Clone)]
struct Col { name: String, ty: String, kind: Kind }
const HOLDS: usize = 384 << 20; // bytes that may wait for one database
const HOLDS_ALL: usize = 1800 << 20;
const NAMES: usize = 4096; // batch names remembered per database
fn col(line: &str) -> Result<Col, String> {
    let (name, ty) = line.trim().split_once(' ').ok_or(format!("no type in: {line}"))?;
    // LowCardinality is sent as what it holds; ClickHouse makes the dictionary when it inserts
    let ty = ty.trim().trim_start_matches("LowCardinality(").trim_end_matches(if ty.contains("LowCardinality(") { ")" } else { "" }).to_string();
    let kind = match ty.as_str() {
        "UInt8" | "Bool" => Kind::U(1), "UInt16" => Kind::U(2), "UInt32" => Kind::U(4), "UInt64" => Kind::U(8),
        "Int8" => Kind::I(1), "Int16" => Kind::I(2), "Int32" => Kind::I(4), "Int64" => Kind::I(8),
        "Float32" => Kind::F32, "Float64" => Kind::F64, "String" => Kind::Str, "DateTime" => Kind::Date,
        t if t.starts_with("Decimal(") => {
            let (p, s) = t[8..t.len() - 1].split_once(',').ok_or("Decimal(P, S)")?;
            let (p, s): (u32, u32) = (p.trim().parse().map_err(|_| "precision")?, s.trim().parse().map_err(|_| "scale")?);
            if p > 18 || s > p { return Err(format!("{t}: at most 18 digits here")); }
            Kind::Dec(if p <= 9 { 4 } else { 8 }, s)
        }
        t => return Err(format!("type {t} is not taken here")),
    };
    Ok(Col { name: name.into(), ty, kind })
}
fn varint(out: &mut Vec<u8>, mut n: u64) { while n >= 128 { out.push(n as u8 | 128); n >>= 7; } out.push(n as u8); }
fn text(out: &mut Vec<u8>, s: &str) { varint(out, s.len() as u64); out.extend_from_slice(s.as_bytes()); }

/// one JSON value into one column
struct Put<'a>(&'a mut Vec<u8>, Kind);
impl Put<'_> {
    fn int<E: serde::de::Error>(self, v: i128) -> Result<(), E> {
        let no = || E::custom("a number out of its type's range");
        let (n, signed) = match self.1 { Kind::U(n) => (n, false), Kind::I(n) => (n, true), Kind::Date => (4, false),
            Kind::Dec(n, s) => { let v = v.checked_mul(10i128.pow(s)).ok_or_else(no)?; if v.abs() >= 1i128 << (n * 8 - 1) { return Err(no()); } self.0.extend_from_slice(&v.to_le_bytes()[..n]); return Ok(()); }
            Kind::F32 => { self.0.extend_from_slice(&(v as f32).to_le_bytes()); return Ok(()); }
            Kind::F64 => { self.0.extend_from_slice(&(v as f64).to_le_bytes()); return Ok(()); }
            Kind::Str => { text(self.0, &v.to_string()); return Ok(()); } };
        let bits = n as u32 * 8;
        let fits = if signed { v >= -(1i128 << (bits - 1)) && v < 1i128 << (bits - 1) } else { v >= 0 && v < 1i128 << bits };
        if !fits { return Err(no()); }
        self.0.extend_from_slice(&v.to_le_bytes()[..n]); Ok(())
    }
}
impl<'de> DeserializeSeed<'de> for Put<'_> { type Value = (); fn deserialize<D: serde::Deserializer<'de>>(self, d: D) -> Result<(), D::Error> { d.deserialize_any(self) } }
impl<'de> Visitor<'de> for Put<'_> {
    type Value = ();
    fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result { f.write_str("a value of the column's type") }
    fn visit_u64<E: serde::de::Error>(self, v: u64) -> Result<(), E> { self.int(v as i128) }
    fn visit_i64<E: serde::de::Error>(self, v: i64) -> Result<(), E> { self.int(v as i128) }
    fn visit_bool<E: serde::de::Error>(self, v: bool) -> Result<(), E> { self.int(v as i128) }
    fn visit_unit<E: serde::de::Error>(self) -> Result<(), E> { zero(self.0, self.1); Ok(()) }
    fn visit_f64<E: serde::de::Error>(self, v: f64) -> Result<(), E> {
        match self.1 {
            Kind::F32 => self.0.extend_from_slice(&(v as f32).to_le_bytes()), Kind::F64 => self.0.extend_from_slice(&v.to_le_bytes()),
            Kind::Dec(n, s) => { let x = (v * 10f64.powi(s as i32)).round(); if x.abs() >= 2f64.powi(n as i32 * 8 - 1) { return Err(E::custom("a decimal out of range")); } self.0.extend_from_slice(&(x as i64).to_le_bytes()[..n]) }
            _ => return Err(E::custom("a fraction where the column holds none")),
        }
        Ok(())
    }
    fn visit_str<E: serde::de::Error>(self, v: &str) -> Result<(), E> {
        match self.1 {
            Kind::Str => { text(self.0, v); Ok(()) }
            Kind::Date if v.len() == 19 => { let s = date(v).ok_or_else(|| E::custom("a time must be YYYY-MM-DD hh:mm:ss, in UTC, or seconds"))?; self.int(s) }
            _ => match (v.parse::<i64>(), v.parse::<f64>()) { (Ok(i), _) => self.int(i as i128), (_, Ok(f)) => self.visit_f64(f), _ => Err(E::custom("text where the column holds a number")) },
        }
    }
}
fn date(v: &str) -> Option<i128> {
    let n = |a: usize, b: usize| v.get(a..b)?.parse::<i64>().ok();
    let (y, m, d, h, mi, s) = (n(0, 4)?, n(5, 7)?, n(8, 10)?, n(11, 13)?, n(14, 16)?, n(17, 19)?);
    if !(1..=12).contains(&m) || !(1..=31).contains(&d) || h > 23 || mi > 59 || s > 59 { return None; }
    let y2 = if m <= 2 { y - 1 } else { y }; let era = y2.div_euclid(400); let yoe = y2 - era * 400;
    let doy = (153 * (if m > 2 { m - 3 } else { m + 9 }) + 2) / 5 + d - 1; let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    Some(((era * 146097 + doe - 719468) * 86400 + h * 3600 + mi * 60 + s) as i128)
}
fn zero(out: &mut Vec<u8>, k: Kind) { let n = match k { Kind::U(n) | Kind::I(n) | Kind::Dec(n, _) => n, Kind::F32 | Kind::Date => 4, Kind::F64 => 8, Kind::Str => 1 }; out.extend_from_slice(&[0; 8][..n]); }
struct Row<'a>(&'a [Col], &'a mut [Vec<u8>], &'a mut [bool]);
struct Name<'a>(&'a [Col]);
impl<'de> DeserializeSeed<'de> for Name<'_> { type Value = Option<usize>; fn deserialize<D: serde::Deserializer<'de>>(self, d: D) -> Result<Self::Value, D::Error> { d.deserialize_str(self) } }
impl<'de> Visitor<'de> for Name<'_> { type Value = Option<usize>; fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result { f.write_str("a column's name") } fn visit_str<E>(self, v: &str) -> Result<Self::Value, E> { Ok(self.0.iter().position(|c| c.name == v)) } }
impl<'de> DeserializeSeed<'de> for Row<'_> { type Value = (); fn deserialize<D: serde::Deserializer<'de>>(self, d: D) -> Result<(), D::Error> { d.deserialize_map(self) } }
impl<'de> Visitor<'de> for Row<'_> {
    type Value = ();
    fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result { f.write_str("one row as a JSON object") }
    fn visit_map<A: MapAccess<'de>>(self, mut m: A) -> Result<(), A::Error> {
        self.2.fill(false);
        while let Some(k) = m.next_key_seed(Name(self.0))? {
            match k {
                Some(i) if self.2[i] => return Err(serde::de::Error::custom("a column twice in one row")),
                Some(i) => { m.next_value_seed(Put(&mut self.1[i], self.0[i].kind))?; self.2[i] = true; }
                None => { m.next_value::<IgnoredAny>()?; }
            }
        }
        for i in 0..self.0.len() { if !self.2[i] { zero(&mut self.1[i], self.0[i].kind); } }
        Ok(())
    }
}
fn parse(body: &[u8], cols: &[Col]) -> Result<(u32, Vec<Vec<u8>>), String> {
    let (mut out, mut seen, mut n) = (vec![Vec::new(); cols.len()], vec![false; cols.len()], 0u32);
    for line in body.split(|b| *b == b'\n').filter(|l| !l.iter().all(u8::is_ascii_whitespace)) {
        let mut d = serde_json::Deserializer::from_slice(line);
        Row(cols, &mut out, &mut seen).deserialize(&mut d).and_then(|_| d.end()).map_err(|e| format!("row {}: {e}", n + 1))?;
        n += 1;
    }
    Ok((n, out))
}

/// rows of one database, by column. ENDS says for each batch where it ends: its number, the rows, each column's bytes
struct Chunk { cols: Vec<Vec<u8>>, ends: Vec<(u64, u32, Box<[u32]>)>, since: Instant }
impl Chunk {
    fn rows(&self) -> usize { self.ends.last().map_or(0, |e| e.1 as usize) }
    fn last(&self) -> u64 { self.ends.last().map_or(0, |e| e.0) }
    /// how many batches, rows and bytes of each column belong to batches up to UPTO
    fn cut(&self, upto: u64) -> (usize, usize, Vec<usize>) { let i = self.ends.partition_point(|e| e.0 <= upto); if i == 0 { (0, 0, vec![0; self.cols.len()]) } else { let e = &self.ends[i - 1]; (i, e.1 as usize, e.2.iter().map(|x| *x as usize).collect()) } }
}
struct Db { cols: Arc<Vec<Col>>, chunks: VecDeque<Chunk>, taken: u64, names: HashMap<String, u64>, order: VecDeque<String> }
impl Db {
    fn new(cols: Vec<Col>) -> Db { Db { cols: Arc::new(cols), chunks: VecDeque::new(), taken: 0, names: HashMap::new(), order: VecDeque::new() } }
    fn remember(&mut self, id: String, seq: u64) { if id.is_empty() { return; } if self.order.len() >= NAMES { let o = self.order.pop_front().unwrap(); self.names.remove(&o); } self.names.insert(id.clone(), seq); self.order.push_back(id); }
    fn bytes(&self) -> usize { self.chunks.iter().flat_map(|c| &c.cols).map(Vec::len).sum() }
    fn add(&mut self, seq: u64, rows: u32, cols: Vec<Vec<u8>>) {
        self.taken += rows as u64;
        if self.chunks.back().is_none_or(|c| c.rows() >= BLOCK_ROWS || c.cols.iter().any(|x| x.len() > 1 << 30)) { self.chunks.push_back(Chunk { cols: vec![Vec::new(); cols.len()], ends: Vec::new(), since: Instant::now() }); }
        let c = self.chunks.back_mut().unwrap(); let n = c.rows() as u32 + rows;
        for (a, b) in c.cols.iter_mut().zip(&cols) { a.extend_from_slice(b); }
        let e = c.cols.iter().map(|x| x.len() as u32).collect(); c.ends.push((seq, n, e));
    }
    /// forget the batches up to UPTO
    fn trim(&mut self, upto: u64) {
        while self.chunks.front().is_some_and(|c| c.last() <= upto) { self.chunks.pop_front(); }
        if let Some(c) = self.chunks.front_mut() { let (i, n, at) = c.cut(upto); if i > 0 {
            for (x, a) in c.cols.iter_mut().zip(&at) { x.drain(..*a); } c.ends.drain(..i);
            for e in &mut c.ends { e.1 -= n as u32; for (x, a) in e.2.iter_mut().zip(&at) { *x -= *a as u32; } } c.since = Instant::now(); } }
    }
    /// what came after AFTER as Native blocks, the rows in it, and the last batch it holds
    fn since(&self, after: u64) -> (Vec<u8>, usize, u64) {
        let v: Vec<_> = self.chunks.iter().filter(|c| c.last() > after).map(|c| (c, c.cut(after))).collect();
        let (mut out, mut rows, mut upto, mut i) = (Vec::new(), 0, after, 0);
        while i < v.len() {
            let left = |j: usize| v[j].0.rows() - v[j].1 .1;
            let (mut j, mut n) = (i, 0); while j < v.len() && (j == i || n + left(j) <= BLOCK_ROWS) { n += left(j); j += 1; }
            varint(&mut out, self.cols.len() as u64); varint(&mut out, n as u64);
            for (k, c) in self.cols.iter().enumerate() { text(&mut out, &c.name); text(&mut out, &c.ty); for (x, at) in &v[i..j] { out.extend_from_slice(&x.cols[k][at.2[k]..]); } }
            rows += n; upto = v[j - 1].0.last(); i = j;
        }
        (out, rows, upto)
    }
}
#[derive(Default)]
struct Mem { dbs: HashMap<String, Db>, seq: u64 }
enum Rec { Rows { db: String, id: String, rows: u32, cols: Vec<Vec<u8>> }, Commit { db: String, upto: u64 } }
type Job = (Rec, tokio::sync::oneshot::Sender<u64>);
struct App { mem: Mutex<Mem>, log: mpsc::Sender<Job>, dir: PathBuf, key: String, syncs: std::sync::atomic::AtomicU64, gate: gate::Gate }

fn encode(out: &mut Vec<u8>, seq: u64, r: &Rec) {
    let at = out.len(); out.extend_from_slice(&[0; 8]); out.extend_from_slice(&seq.to_le_bytes());
    let name = |out: &mut Vec<u8>, k: u8, db: &str| { out.push(k); out.extend_from_slice(&(db.len() as u16).to_le_bytes()); out.extend_from_slice(db.as_bytes()); };
    match r {
        Rec::Rows { db, id, rows, cols } => { name(out, 0, db); out.push(id.len() as u8); out.extend_from_slice(id.as_bytes()); out.extend_from_slice(&rows.to_le_bytes()); out.extend_from_slice(&(cols.len() as u16).to_le_bytes()); for c in cols { out.extend_from_slice(&(c.len() as u32).to_le_bytes()); out.extend_from_slice(c); } }
        Rec::Commit { db, upto } => { name(out, 1, db); out.extend_from_slice(&upto.to_le_bytes()); }
    }
    let (len, crc) = ((out.len() - at - 8) as u32, crc32fast::hash(&out[at + 8..]));
    out[at..at + 4].copy_from_slice(&len.to_le_bytes()); out[at + 4..at + 8].copy_from_slice(&crc.to_le_bytes());
}
struct Rd<'a>(&'a [u8]);
impl<'a> Rd<'a> {
    fn take(&mut self, n: usize) -> Option<&'a [u8]> { if self.0.len() < n { return None; } let (a, b) = self.0.split_at(n); self.0 = b; Some(a) }
    fn n(&mut self, n: usize) -> Option<u64> { let mut x = [0; 8]; x[..n].copy_from_slice(self.take(n)?); Some(u64::from_le_bytes(x)) }
}
/// the next whole record, or nothing where a crash cut the log off
fn decode(r: &mut Rd) -> Option<(u64, Rec)> {
    let mut p = Rd(r.0); let (len, crc) = (p.n(4)? as usize, p.n(4)? as u32); let b = p.take(len)?; if crc32fast::hash(b) != crc { return None; }
    let mut b = Rd(b); let (seq, k, l) = (b.n(8)?, b.n(1)?, b.n(2)? as usize); let db = String::from_utf8(b.take(l)?.to_vec()).ok()?;
    let rec = if k == 0 { let l = b.n(1)? as usize; let id = String::from_utf8(b.take(l)?.to_vec()).ok()?; let rows = b.n(4)? as u32; let c = b.n(2)?; let mut cols = Vec::new(); for _ in 0..c { let l = b.n(4)? as usize; cols.push(b.take(l)?.to_vec()); } Rec::Rows { db, id, rows, cols } } else { Rec::Commit { db, upto: b.n(8)? } };
    r.0 = p.0; Some((seq, rec))
}
fn apply(m: &mut Mem, seq: u64, r: Rec) {
    m.seq = seq;
    match r {
        Rec::Rows { db, id, rows, cols } => if let Some(d) = m.dbs.get_mut(&db) { d.add(seq, rows, cols); d.remember(id, seq); },
        Rec::Commit { db, upto } => if let Some(d) = m.dbs.get_mut(&db) { d.trim(upto) },
    }
}
fn sync_dir(d: &PathBuf) { File::open(d).and_then(|f| f.sync_all()).expect("sync the directory"); }
fn segments(dir: &PathBuf) -> Vec<(u64, PathBuf)> {
    let mut v: Vec<_> = fs::read_dir(dir).unwrap().map(|e| e.expect("read the log's directory")).filter_map(|e| Some((e.file_name().to_str()?.strip_suffix(".log")?.parse().ok()?, e.path()))).collect(); v.sort(); v
}
/// the only writer of the log: takes all that waits, writes it at once, syncs once, then lets it be seen and answers
fn logger(app: Arc<App>, rx: mpsc::Receiver<Job>) {
    let open = |first: u64| { let f = OpenOptions::new().create(true).append(true).open(app.dir.join(format!("{first:020}.log"))).expect("open the log"); sync_dir(&app.dir); f };
    let mut seq = app.mem.lock().unwrap().seq; let mut f = open(seq + 1); let (mut size, mut buf) = (0u64, Vec::new());
    while let Ok(first) = rx.recv() {
        let mut jobs = vec![first]; let mut waiting = 0; while waiting < 4096 { match rx.try_recv() { Ok(j) => { jobs.push(j); waiting += 1 } Err(_) => break } }
        // a batch that is there already, or twice among these, is answered with the number it has
        let mut again = Vec::new();
        { let m = app.mem.lock().unwrap(); let mut here: HashMap<(String, String), usize> = HashMap::new(); let mut keep: Vec<Job> = Vec::new();
          for (r, tx) in jobs { if let Rec::Rows { db, id, .. } = &r { if !id.is_empty() {
              if let Some(s) = m.dbs.get(db).and_then(|d| d.names.get(id)) { let _ = tx.send(*s); continue; }
              if let Some(i) = here.get(&(db.clone(), id.clone())) { again.push((*i, tx)); continue; }
              here.insert((db.clone(), id.clone()), keep.len()); } } keep.push((r, tx)); }
          jobs = keep; }
        if jobs.is_empty() { continue; }
        buf.clear(); let from = seq; for (r, _) in &jobs { seq += 1; encode(&mut buf, seq, r); }
        // a log that cannot be written must not be answered for
        f.write_all(&buf).and_then(|_| f.sync_data()).expect("write the log"); size += buf.len() as u64; app.syncs.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let mut commit = false;
        { let mut m = app.mem.lock().unwrap(); let mut s = from; for (r, tx) in jobs { s += 1; commit |= matches!(r, Rec::Commit { .. }); apply(&mut m, s, r); let _ = tx.send(s); } }
        for (i, tx) in again { let _ = tx.send(from + 1 + i as u64); }
        if size > SEGMENT { f = open(seq + 1); size = 0; }
        if commit {
            // oldest first, a segment goes once nothing in it is still needed; so a commit never goes before what it commits
            let need = app.mem.lock().unwrap().dbs.values().filter_map(|d| d.chunks.front().and_then(|c| c.ends.first()).map(|e| e.0)).min().unwrap_or(seq + 1);
            let s = segments(&app.dir); for w in s.windows(2) { if w[1].0 <= need { let _ = fs::remove_file(&w[0].1); } else { break } }
        }
    }
}
#[derive(Deserialize)]
struct Q { db: String, #[serde(default)] after: u64, #[serde(default)] upto: u64 }
type Out = Result<Response, (StatusCode, String)>;
fn bad(s: impl ToString) -> (StatusCode, String) { (StatusCode::BAD_REQUEST, s.to_string() + "\n") }
fn gone(db: &str) -> (StatusCode, String) { (StatusCode::NOT_FOUND, format!("no database {db}\n")) }
async fn put(app: &App, r: Rec) -> Result<u64, (StatusCode, String)> {
    let (tx, rx) = tokio::sync::oneshot::channel(); app.log.send((r, tx)).map_err(bad)?;
    rx.await.map_err(|_| (StatusCode::INTERNAL_SERVER_ERROR, "the log is not written\n".into()))
}
async fn insert(State(app): State<Arc<App>>, Query(q): Query<Q>, h: HeaderMap, body: Bytes) -> Out {
    let id = h.get("x-batch").and_then(|v| v.to_str().ok()).unwrap_or("").to_string(); if id.len() > 200 { return Err(bad("x-batch: at most 200 characters")); }
    let cols = { let m = app.mem.lock().unwrap(); let d = m.dbs.get(&q.db).ok_or_else(|| gone(&q.db))?;
        // one customer who sends more than can be put away must not take the memory of the others
        if d.bytes() > HOLDS || m.dbs.values().map(Db::bytes).sum::<usize>() > HOLDS_ALL { return Err((StatusCode::TOO_MANY_REQUESTS, "too much is waiting to be put away, send it again later\n".into())); }
        d.cols.clone() };
    let (rows, cols) = parse(&body, &cols).map_err(bad)?; if rows == 0 { return Ok("0\n".into_response()); }
    let seq = put(&app, Rec::Rows { db: q.db, id, rows, cols }).await?; Ok(format!("{seq}\n").into_response())
}
async fn delta(State(app): State<Arc<App>>, Query(q): Query<Q>) -> Out {
    let (out, rows, upto) = app.mem.lock().unwrap().dbs.get(&q.db).ok_or_else(|| gone(&q.db))?.since(q.after);
    Ok(([("x-upto", upto.to_string()), ("x-rows", rows.to_string())], out).into_response())
}
async fn commit(State(app): State<Arc<App>>, Query(q): Query<Q>) -> Out { put(&app, Rec::Commit { db: q.db, upto: q.upto }).await?; Ok("ok\n".into_response()) }
/// POST /db?db=NAME with a line "name Type" for each column. Making it again as it is changes nothing.
async fn define(State(app): State<Arc<App>>, Query(q): Query<Q>, body: String) -> Out { make(&app, q.db, body)?; Ok("ok\n".into_response()) }
fn make(app: &App, name: String, body: String) -> Result<(), (StatusCode, String)> {
    if name.is_empty() || name.len() > 100 || !name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-') { return Err(bad("a name is letters, digits, _ and -")); }
    let cols = body.lines().filter(|l| !l.trim().is_empty()).map(col).collect::<Result<Vec<_>, _>>().map_err(bad)?;
    let mut m = app.mem.lock().unwrap();
    if let Some(d) = m.dbs.get(&name) { let same = d.cols.len() == cols.len() && d.cols.iter().zip(&cols).all(|(a, b)| a.name == b.name && a.ty == b.ty); return if same { Ok(()) } else { Err((StatusCode::CONFLICT, "it exists with other columns\n".into())) }; }
    let (tmp, to) = (app.dir.join("new.tmp"), app.dir.join(format!("{}.db", name)));
    let mut f = File::create(&tmp).map_err(bad)?; f.write_all(body.as_bytes()).and_then(|_| f.sync_all()).and_then(|_| fs::rename(&tmp, &to)).map_err(bad)?; sync_dir(&app.dir);
    m.dbs.insert(name, Db::new(cols)); Ok(())
}
#[derive(Serialize)]
struct Waits { bytes: usize, rows: usize, age_s: f64, taken: u64 }
async fn stats(State(app): State<Arc<App>>) -> Response {
    let rss = fs::read_to_string("/proc/self/statm").ok().and_then(|s| s.split(' ').nth(1)?.parse::<u64>().ok()).unwrap_or(0) * 4096;
    let cpu = fs::read_to_string("/proc/self/stat").ok().and_then(|s| { let v: Vec<f64> = s.rsplit(") ").next()?.split(' ').filter_map(|x| x.parse().ok()).collect(); Some((v.get(10)? + v.get(11)?) / 100.0) }).unwrap_or(0.0);
    let m = app.mem.lock().unwrap(); let dbs: HashMap<_, _> = m.dbs.iter().map(|(n, d)| (n.clone(), Waits { bytes: d.bytes(), rows: d.chunks.iter().map(Chunk::rows).sum(), age_s: d.chunks.front().map_or(0.0, |c| c.since.elapsed().as_secs_f64()), taken: d.taken })).collect();
    axum::Json(serde_json::json!({ "rss": rss, "cpu_s": cpu, "seq": m.seq, "syncs": app.syncs.load(std::sync::atomic::Ordering::Relaxed), "now": SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_secs_f64(), "dbs": dbs })).into_response()
}
#[tokio::main]
async fn main() {
    let a: Vec<String> = std::env::args().collect(); let (addr, dir) = (&a[1], PathBuf::from(&a[2]));
    let key = std::env::var("INGEST_KEY").expect("INGEST_KEY"); assert!(key.len() >= 16, "a longer INGEST_KEY"); fs::create_dir_all(&dir).unwrap();
    let mut m = Mem::default();
    for e in fs::read_dir(&dir).unwrap().map(|e| e.expect("read the log's directory")) { if let Some(n) = e.file_name().to_str().and_then(|n| n.strip_suffix(".db")) { let t = fs::read_to_string(e.path()).unwrap(); m.dbs.insert(n.into(), Db::new(t.lines().filter(|l| !l.trim().is_empty()).map(|l| col(l).unwrap()).collect())); } }
    let (t, mut n) = (Instant::now(), 0);
    for (first, p) in segments(&dir) { m.seq = m.seq.max(first - 1); let b = fs::read(&p).unwrap(); let mut r = Rd(&b); while let Some((s, x)) = decode(&mut r) { apply(&mut m, s, x); n += 1; } if !r.0.is_empty() { eprintln!("{} ends in {} bytes that were never answered for", p.display(), r.0.len()); } }
    println!("{} databases, {n} records brought back in {:?}", m.dbs.len(), t.elapsed());
    let (tx, rx) = mpsc::channel(); let app = Arc::new(App { mem: Mutex::new(m), log: tx, gate: gate::Gate::open(&dir), dir, key, syncs: Default::default() });
    let l = app.clone(); std::thread::spawn(move || logger(l, rx));
    let r = Router::new().route("/insert", post(insert)).route("/delta", get(delta)).route("/commit", post(commit)).route("/db", post(define)).route("/stats", get(stats))
        .route("/customer", post(gate::customer)).route("/beat", post(gate::beat)).route("/kv", get(gate::all)).route("/kv/:name", axum::routing::put(gate::keep)).route("/query", post(gate::query))
        .layer(middleware::from_fn_with_state(app.clone(), gate::guard)).route("/health", get(|| async { "ok\n" })).layer(DefaultBodyLimit::max(64 << 20)).with_state(app);
    axum::serve(tokio::net::TcpListener::bind(addr).await.unwrap(), r).await.unwrap();
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn columns() {
        let c: Vec<Col> = ["a UInt32", "b LowCardinality(String)", "c Decimal(10, 2)", "d DateTime"].iter().map(|l| col(l).unwrap()).collect();
        assert_eq!(c[1].ty, "String"); assert_eq!(c[2].ty, "Decimal(10, 2)");
        let (n, v) = parse(b"{\"b\":\"x\\\"y\",\"a\":7,\"c\":1.15,\"zz\":[1,{}],\"d\":\"2026-01-01 00:00:01\"}\n\n{\"c\":\"-2.5\",\"d\":5}\n", &c).unwrap();
        assert_eq!(n, 2); assert_eq!(v[0], [7, 0, 0, 0, 0, 0, 0, 0]); assert_eq!(v[1], [3, b'x', b'"', b'y', 0]);
        assert_eq!(v[2], [115i64.to_le_bytes(), (-250i64).to_le_bytes()].concat()); assert_eq!(v[3], [1767225601u32.to_le_bytes(), 5u32.to_le_bytes()].concat());
        for b in [&b"{\"a\":-1}"[..], b"{\"a\":4294967296}", b"{\"a\":1.5}", b"{\"a\":1,\"a\":2}", b"{\"a\":1} x", b"[1]", b"{\"a\":"] { assert!(parse(b, &c).is_err(), "{}", String::from_utf8_lossy(b)); }
    }
    #[test]
    fn any_batch_can_be_the_start() {
        let c = vec![col("a UInt8").unwrap(), col("s String").unwrap()]; let mut d = Db::new(c);
        for i in 1..=5u8 { d.add(i as u64 * 10, 1, vec![vec![i], vec![1, b'a' + i]]); }
        let tail = |d: &Db, after| { let (b, n, u) = d.since(after); (b, n, u) };
        let whole = tail(&d, 20); assert_eq!((whole.1, whole.2), (3, 50)); assert!(whole.0.windows(3).any(|w| w == [3, 4, 5]));
        assert_eq!(tail(&d, 50), (vec![], 0, 50)); d.trim(20); assert_eq!(tail(&d, 20), whole); assert_eq!(tail(&d, 0), whole);
        d.trim(35); assert_eq!(tail(&d, 30).1, 2); d.add(60, 1, vec![vec![6], vec![0]]); assert_eq!(tail(&d, 40).1, 2); d.trim(60); assert_eq!(d.bytes(), 0);
    }
    #[test]
    fn a_cut_log_ends_cleanly() {
        let mut b = Vec::new(); encode(&mut b, 1, &Rec::Rows { db: "x".into(), id: "b1".into(), rows: 1, cols: vec![vec![1, 2]] }); let whole = b.len(); encode(&mut b, 2, &Rec::Commit { db: "x".into(), upto: 1 });
        for cut in whole..b.len() { let mut r = Rd(&b[..cut]); assert!(decode(&mut r).is_some()); assert!(decode(&mut r).is_none()); assert_eq!(r.0.len(), cut - whole); }
        let mut r = Rd(&b); decode(&mut r); assert!(matches!(decode(&mut r), Some((2, Rec::Commit { upto: 1, .. }))));
    }
}
