"""Audit the measured rounds, summarize paired totals, and export a readable pair table."""
import csv
import itertools
import json
from pathlib import Path
from statistics import median, quantiles

import sys
here = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent / "run"
control,candidate = ("fixed","runtime") if here.name=="sizes" else ("exMARS","aMARS")
inputs = json.loads((here / "inputs.json").read_text())
names = [Path(p).name for p in inputs["warriors"]]
assert len(names) == len(set(names)) == 59
freq, cpu, *positions = map(int,(here/"run.txt").read_text().split())
assert len(positions) == 100 and positions[0] == 4000
assert all(100 <= p <= 7900 for p in positions)
pairs = list(itertools.combinations(range(len(names)), 2))
totals = [[0,0] for _ in range(3)]
by_order = [[0,0],[0,0]]
pair_times = {pair:[0,0] for pair in pairs}
outcomes = {}
seen = set()
with (here/"blocks.csv").open(newline="") as raw:
    rows = csv.DictReader(raw)
    for line in (here/"pairs.txt").read_text().splitlines():
        p,a,b,first = map(int,line.split())
        assert (p,a,b) not in seen and 0 <= p < 3 and a < b
        seen.add((p,a,b))
        result = ""
        for k in range(10):
            row = next(rows)
            order = first ^ (k%2)
            assert [int(row[x]) for x in ("pass","a","b","block","asm_first")] == [p,a,b,k,order]
            assert len(row["outcomes"]) == 10 and set(row["outcomes"]) <= set("ABT")
            result += row["outcomes"]
            for i,key in enumerate(("ex_ticks","asm_ticks")):
                ticks = int(row[key])
                assert ticks > 0
                totals[p][i] += ticks
                by_order[order][i] += ticks
                pair_times[a,b][i] += ticks
        assert outcomes.setdefault((a,b),result) == result
    assert next(rows,None) is None
assert len(seen)==3*len(pairs) and set(outcomes)==set(pairs)
def report(times):
    c, asm = times
    return {control+"_s":c/freq,candidate+"_s":asm/freq,"throughput_ratio":c/asm,
            "time_saved_pct":100*(1-asm/c)}
ratios = [c/a for c,a in pair_times.values()]
deciles = quantiles(ratios,n=10,method="inclusive")
passes = [report(t) for t in totals]
overall = report([sum(t) for t in zip(*totals)])
summary = dict(cpu=cpu,frequency=freq,warriors=len(names),pairs=len(pairs),passes=passes,
               rounds_per_engine=len(seen)*100,distinct_positions=len(set(positions)),
               pooled=overall,median_pass_ratio=median(r['throughput_ratio'] for r in passes),
               **{control+"_first":report(by_order[0]),candidate+"_first":report(by_order[1])},
               pairs_faster=sum(x>1 for x in ratios),pair_ratio_p10=deciles[0],
               pair_ratio_median=median(ratios),pair_ratio_p90=deciles[-1])
with (here/"pairs.csv").open("w",newline="") as f:
    w=csv.writer(f)
    w.writerow(["A","B","A wins per pass","B wins per pass","ties per pass",
                control+" seconds total",candidate+" seconds total","throughput ratio"])
    for a,b in pairs:
        s=outcomes[a,b]
        w.writerow([names[a],names[b],s.count("A"),s.count("B"),s.count("T"),
                    *list(report(pair_times[a,b]).values())[:3]])
(here/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
print(json.dumps(summary,indent=2))
