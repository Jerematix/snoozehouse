# Where each number comes from
The street, houses and lorries are illustrations. The numbers are recorded or, for the euros, estimated.
- 146 questions, 32 minutes: database c005 in `../src/day.tsv`, taken from Redset (Amazon, Redshift Serverless). Needed = from a question until 15 s after the last one.
- Never more than 3 awake, all asleep 70 % of the day: computed from the same day and the same 15 s, not measured. In the picture lights linger for up to 13 minutes more so that one can see them.
- 220 million rows in 2.22 s, 29 million rows by country in 0.12 s: `../results/demo-ask.json`. The 2.22 s run in real time; when the engine and the disk arrive within them is drawn, not measured. The 0.12 s is the second question, right after one that took 0.68 s.
- 100 woken, 78 in under a second (median 0.78 s, slowest 4.35 s): `data.json`, `woken`. Which house belongs to which database is shuffled.
- Machines coming, processors asked for: `../results/chaos-after-fixes.json`, time shortened. The machines leaving is drawn at another speed.
- 23.6 s without the gate, 193,500 sent and there: `../results/demo-power.json`, time shortened.
- Euros per customer and month: `../src/costs.py`, an estimate from list prices with 100 customers, averages over small and large ones. Snoozehouse 7 to 10, a server each 56, a pair each 128. One server shared by all 100 would cost about as much as Snoozehouse (see the README).
