"load.py ROWS: a large database, written in one go and put to sleep"
from engine import *
rows = int(sys.argv[1]); e = Engine(); db = Database(e, "big", load=False)
db.create("120G", [("events", "org UInt32, ts DateTime, user UInt64, country LowCardinality(String), page LowCardinality(String), ms UInt32, amount Decimal(10,2)", "org, ts")])
GEN = "INSERT INTO events SELECT number%50, toDateTime('2026-01-01')+intDiv(number,20), cityHash64(number)%2000000, ['DE','AT','CH','FR','US','GB'][1+cityHash64(number,1)%6], concat('/p/',toString(cityHash64(number,2)%300)), cityHash64(number,3)%3000, (cityHash64(number,4)%100000)/100 FROM numbers_mt({}, {})"
def work(m):
    step = 50_000_000
    for a in range(0, rows, step): t = time.time(); m.q(GEN.format(a, min(step, rows - a)), max_insert_threads=8); print(a + step, ms(t), "ms", flush=True)
    while int(m.q("SELECT count() FROM system.merges")): time.sleep(2)
    print(m.q("SELECT count(), formatReadableSize(sum(bytes_on_disk)) FROM system.parts WHERE active AND table='events'"), flush=True)
print(db.write(work, on="w2"), flush=True)
