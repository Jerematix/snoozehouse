cd ~/ch; ./clickhouse local --max_memory_usage 40G --multiquery -q "
DROP TABLE IF EXISTS s; DROP TABLE IF EXISTS r; DROP TABLE IF EXISTS h; DROP TABLE IF EXISTS d;
CREATE TABLE s ENGINE=Memory AS SELECT assumeNotNull(instance_id) i, assumeNotNull(arrival_timestamp) t, ifNull(execution_duration_ms,0)/1000 x, ifNull(mbytes_scanned,0) mb FROM file('sl.parquet') WHERE query_type='select' AND ifNull(was_cached,0)=0 AND ifNull(num_permanent_tables_accessed,0)>0;
CREATE TABLE r ENGINE=Memory AS SELECT i, n, m, row_number() OVER (ORDER BY n DESC, i) k FROM (SELECT assumeNotNull(instance_id) i, countIf(query_type='select' AND ifNull(was_cached,0)=0 AND ifNull(num_permanent_tables_accessed,0)>0) n, max(ifNull(mbytes_scanned,0)) m FROM file('sl.parquet') GROUP BY i);
CREATE TABLE h ENGINE=Memory AS SELECT i, toUInt32(intDiv(r.k,2)) AS num, m FROM r WHERE r.k%2=1;
SELECT 'days: selects of the 100, instances active', quantiles(0.1,0.5,0.9,1)(n), quantiles(0.1,0.5,0.9,1)(u) FROM (SELECT toDate(t) d, count() n, uniqExact(i) u FROM s WHERE i IN (SELECT i FROM h) GROUP BY d);
CREATE TABLE d ENGINE=Memory AS SELECT toDate(t) d, count() n, uniqExact(i) u FROM s WHERE i IN (SELECT i FROM h) AND toDayOfWeek(t)<6 GROUP BY d ORDER BY n LIMIT 1 OFFSET 32;
SELECT * FROM d;
SELECT 'per instance that day', groupArray(n), 'sec classes', sum(a), sum(b), sum(c) FROM (SELECT i, count() n, countIf(x<1) a, countIf(x>=1 AND x<10) b, countIf(x>=10) c FROM s WHERE i IN (SELECT i FROM h) AND toDate(t)=(SELECT d FROM d) GROUP BY i ORDER BY n DESC);
SELECT toUnixTimestamp64Milli(t)/1000 - toUnixTimestamp(toDateTime((SELECT d FROM d),'UTC')) sec, h.num db, round(x,2) x, round(mb) mb FROM s JOIN h USING i WHERE toDate(t)=(SELECT d FROM d) ORDER BY sec INTO OUTFILE 'trace.tsv' TRUNCATE FORMAT TSV;
SELECT num, round(m) FROM h ORDER BY num INTO OUTFILE 'sizes.tsv' TRUNCATE FORMAT TSV;
"; cut -f1 sizes.tsv | sort -u | wc -l; wc -l trace.tsv sizes.tsv; head -3 trace.tsv; cat sizes.tsv | tr '\n' ' '
