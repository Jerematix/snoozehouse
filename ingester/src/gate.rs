//! Who may come in, who leads, and what must outlive the workers.
use super::*;
use axum::{extract::{Path, Request}, middleware::Next};
use sha2::{Digest, Sha256};
use std::time::Duration;

const LEASE: Duration = Duration::from_millis(3000);
struct Worker { addr: String, cores: u32, leaving: bool, seen: Instant }
#[derive(Default)]
struct Lead { epoch: u64, who: Option<String>, workers: HashMap<String, Worker>, kv: HashMap<String, String> }
pub struct Gate { lead: Mutex<Lead>, dir: PathBuf, since: Instant, http: reqwest::Client }
fn hex(b: &[u8]) -> String { b.iter().map(|x| format!("{x:02x}")).collect() }
fn random(n: usize) -> String { let mut b = vec![0; n]; getrandom::getrandom(&mut b).expect("randomness"); hex(&b) }
fn same(a: &[u8], b: &[u8]) -> bool { a.len() == b.len() && a.iter().zip(b).fold(0, |s, (x, y)| s | (x ^ y)) == 0 }
/// in one step, and on the disk before it is said to be there
fn write(dir: &PathBuf, name: &str, body: &str) -> std::io::Result<()> { let t = dir.join("new.tmp"); let mut f = File::create(&t)?; f.write_all(body.as_bytes())?; f.sync_all()?; fs::rename(&t, dir.join(name))?; File::open(dir)?.sync_all() }
impl Gate {
    pub fn open(dir: &PathBuf) -> Gate {
        let dir = dir.join("kept"); fs::create_dir_all(&dir).unwrap(); let mut l = Lead::default();
        for e in fs::read_dir(&dir).unwrap().map(|e| e.expect("read the log's directory")) { let n = e.file_name().to_string_lossy().to_string(); if n.ends_with(".tmp") { continue; } let t = fs::read_to_string(e.path()).unwrap(); if n == "epoch" { l.epoch = t.trim().parse().unwrap(); } else { l.kv.insert(n, t); } }
        Gate { lead: Mutex::new(l), dir, since: Instant::now(), http: reqwest::Client::builder().connect_timeout(Duration::from_secs(1)).pool_idle_timeout(Duration::from_secs(20)).build().unwrap() }
    }
    fn leader(&self) -> Option<String> { let l = self.lead.lock().unwrap(); l.who.as_ref().and_then(|w| l.workers.get(w)).filter(|w| w.seen.elapsed() < LEASE).map(|w| w.addr.clone()) }
}
#[derive(Deserialize)]
pub struct Beat { who: String, addr: String, cores: u32, #[serde(default)] epoch: u64, #[serde(default)] leaving: bool }
/// Every worker that is ready says so twice a second. The first to ask while nobody leads gets to lead, under a new number.
pub async fn beat(State(app): State<Arc<App>>, Query(b): Query<Beat>) -> Out {
    let g = &app.gate; let mut l = g.lead.lock().unwrap();
    l.workers.insert(b.who.clone(), Worker { addr: b.addr, cores: b.cores, leaving: b.leaving, seen: Instant::now() });
    l.workers.retain(|_, w| w.seen.elapsed() < LEASE);
    if l.who.as_ref().is_some_and(|w| !l.workers.contains_key(w) || l.workers[w].leaving && l.workers.values().any(|x| !x.leaving)) { l.who = None; }
    // after a restart here whoever led goes on, if it speaks up soon
    if l.who.is_none() && b.epoch == l.epoch && l.epoch > 0 && !b.leaving { l.who = Some(b.who.clone()); }
    if l.who.is_none() && !b.leaving && g.since.elapsed() > LEASE { write(&g.dir, "epoch", &(l.epoch + 1).to_string()).map_err(bad)?; l.epoch += 1; l.who = Some(b.who.clone()); println!("{} leads, number {}", b.who, l.epoch); }
    let w: HashMap<_, _> = l.workers.iter().map(|(n, w)| (n.clone(), serde_json::json!({ "addr": w.addr, "cores": w.cores, "leaving": w.leaving }))).collect();
    Ok(axum::Json(serde_json::json!({ "epoch": l.epoch, "leader": l.who, "workers": w })).into_response())
}
pub async fn all(State(app): State<Arc<App>>) -> Response { axum::Json(app.gate.lead.lock().unwrap().kv.clone()).into_response() }
/// A first open should fetch only this customer's metadata, even in a large catalog.
pub async fn one(State(app): State<Arc<App>>, Path(name): Path<String>) -> Response {
    match app.gate.lead.lock().unwrap().kv.get(&name) {
        Some(value) => value.clone().into_response(),
        None => StatusCode::NOT_FOUND.into_response(),
    }
}
#[derive(Deserialize)]
pub struct E { epoch: u64 }
/// only the one who leads now may change what is kept: one that was replaced and does not know it yet is refused
pub async fn keep(State(app): State<Arc<App>>, Path(name): Path<String>, Query(e): Query<E>, body: String) -> Out {
    let g = &app.gate; let mut l = g.lead.lock().unwrap(); check(&name)?;
    if name == "epoch" || name.starts_with("customer-") { return Err(bad("not a name for this")); }
    if e.epoch != l.epoch { return Err((StatusCode::CONFLICT, "another one leads by now\n".into())); }
    write(&g.dir, &name, &body).map_err(bad)?; l.kv.insert(name, body); Ok("ok\n".into_response())
}
fn check(n: &str) -> Result<(), (StatusCode, String)> { if n.is_empty() || n.len() > 100 || !n.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-') { Err(bad("a name is letters, digits, _ and -")) } else { Ok(()) } }
/// POST /customer?db=NAME: a line "name Type" per column, the last line "ORDER BY …". Answers the token, which is kept only as a hash.
/// The database's key is made here too: what is written of this customer to any disk or bucket is written with it.
pub async fn customer(State(app): State<Arc<App>>, Query(q): Query<Q>, body: String) -> Out {
    check(&q.db)?; let g = &app.gate; let (cols, order) = body.trim().rsplit_once("\nORDER BY ").ok_or_else(|| bad("the last line must be ORDER BY …"))?;
    if order.contains('\n') { return Err(bad("one line of ORDER BY")); }
    let known: Vec<_> = cols.lines().map(col).collect::<Result<_, _>>().map_err(bad)?; for o in order.split(',') { if !known.iter().any(|c| c.name == o.trim()) { return Err(bad(format!("no column {}", o.trim()))); } }
    for c in &known { check(&c.name)?; }
    let n = format!("customer-{}", q.db); if g.lead.lock().unwrap().kv.contains_key(&n) { return Err((StatusCode::CONFLICT, "it exists\n".into())); }
    make(&app, q.db.clone(), cols.into())?; let secret = random(24);
    let v = serde_json::json!({ "token": hex(&Sha256::digest(&secret)), "key": random(16), "columns": cols, "order": order }).to_string();
    let mut l = g.lead.lock().unwrap(); if l.kv.contains_key(&n) { return Err((StatusCode::CONFLICT, "it exists\n".into())); }
    write(&g.dir, &n, &v).map_err(bad)?; l.kv.insert(n, v); Ok(format!("{}.{secret}\n", q.db).into_response())
}
/// A question changes nothing, so it can be asked again: if the leader goes, the next one gets it.
pub async fn query(State(app): State<Arc<App>>, Query(q): Query<Q>, body: Bytes) -> Out {
    if !app.mem.lock().unwrap().dbs.contains_key(&q.db) { return Err(gone(&q.db)); }
    let end = Instant::now() + Duration::from_secs(120); let mut why = "nobody leads".to_string();
    loop {
        if let Some(a) = app.gate.leader() {
            // given up as soon as the one asked no longer leads: a machine that is gone does not say so
            let ask = async { let r = app.gate.http.post(format!("http://{a}:8900/query?db={}", q.db)).header("x-key", &app.key).body(body.clone()).send().await?; let (s, h) = (r.status(), r.headers().get("x-forkdb").cloned()); Ok::<_, reqwest::Error>((s, h, r.bytes().await?)) };
            let lost = async { loop { tokio::time::sleep(Duration::from_millis(250)).await; if app.gate.leader().as_deref() != Some(&a) { break; } } };
            tokio::select! {
                r = ask => match r {
                    Ok((s, h, b)) if s != reqwest::StatusCode::SERVICE_UNAVAILABLE => { let mut r = (StatusCode::from_u16(s.as_u16()).unwrap(), b).into_response(); if let Some(h) = h { r.headers_mut().insert("x-forkdb", axum::http::HeaderValue::from_bytes(h.as_bytes()).unwrap()); } return Ok(r); }
                    Ok((_, _, b)) => why = String::from_utf8_lossy(&b).trim().to_string(), Err(e) => why = e.to_string() },
                _ = lost => why = "the leader went".into(),
            }
        }
        if Instant::now() > end { return Err((StatusCode::SERVICE_UNAVAILABLE, format!("{why}\n"))); }
        tokio::time::sleep(Duration::from_millis(100)).await;
    }
}
/// The key of the house opens everything. A customer's token, NAME.SECRET, opens /insert and /query of that database, whatever ?db= says.
pub async fn guard(State(app): State<Arc<App>>, h: HeaderMap, mut r: Request, next: Next) -> Response {
    let k = h.get("x-key").or(h.get("authorization")).and_then(|v| v.to_str().ok()).unwrap_or("").trim_start_matches("Bearer ").to_string();
    if same(k.as_bytes(), app.key.as_bytes()) { return next.run(r).await; }
    if let Some((db, secret)) = k.split_once('.') {
        let v = app.gate.lead.lock().unwrap().kv.get(&format!("customer-{db}")).cloned();
        let ok = v.and_then(|v| serde_json::from_str::<serde_json::Value>(&v).ok()).is_some_and(|v| same(hex(&Sha256::digest(secret)).as_bytes(), v["token"].as_str().unwrap_or("").as_bytes()));
        let asked: Option<String> = r.uri().query().and_then(|q| q.split('&').find_map(|p| p.strip_prefix("db=")).map(Into::into));
        if ok && matches!(r.uri().path(), "/insert" | "/query") {
            if asked.is_some_and(|a| a != db) { return (StatusCode::FORBIDDEN, "this token is for another database\n").into_response(); }
            *r.uri_mut() = format!("{}?db={db}", r.uri().path()).parse().unwrap(); return next.run(r).await;
        }
    }
    (StatusCode::UNAUTHORIZED, "the key is missing or wrong\n").into_response()
}
