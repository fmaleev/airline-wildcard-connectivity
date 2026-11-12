# Airline Wildcard Connectivity

How many "open-skies" routes does it take to integrate an airline network? This repo treats that as an exact optimization problem, the Wildcard Connectivity Problem, and solves it on real airline data from OpenFlights with a Gurobi branch-and-cut solver.

There is a one-page poster in [openflights/poster.pdf](openflights/poster.pdf) and a longer write-up in [`RESULTS.md`](RESULTS.md).

![Scaling and value-of-sharing](openflights/scaling.png)

## The problem

Take an edge-colored graph `G = (V, E)`. Here the vertices are airports, the colors are airlines, and an edge `(u,v)` of color `k` means airline `k` flies between `u` and `v`. A wildcard is an edge promoted to a universal route that belongs to every airline at once, like an open-skies or interline segment that any carrier may use.

The wildcard number is the smallest set of universal routes `W ⊆ E` such that, for every airline `k`, that airline's own routes plus the universal routes, `(V, E_k ∪ W)`, connect all hubs.

I solve it exactly: minimize `Σ_e w_e` over binary variables, with connectivity enforced by cut-set inequalities that are separated lazily (branch-and-cut). The solver ([`wildcard_solver.py`](wildcard_solver.py)) adds a bridge presolve, an exact biconnected decomposition, Gomory-Hu and scipy fractional cuts, an in-tree rounding heuristic, and parallel block solving. The canonical solver and its tests live in the [Summer-Research](https://github.com/notnoobster/Summer-Research) repo.

## Main result: sharing is cheap

A wildcard serves all carriers at once, so the shared optimum is far below what it costs for every carrier to build its own links.

- US domestic, 5 major carriers, 50 hubs: 9 universal routes (proven optimal).
- Star Alliance, 5 carriers, 80 global hubs: 57 universal routes, against 172 if each carrier built its own. That is a 67% saving.
- Across the whole sweep the saving averages about 65% and grows with the number of carriers (about 50% at 3 carriers, about 80% at 8). The shared cost stays nearly flat as carriers are added, while the unshared cost grows with both carriers and hubs. Adding a carrier is almost free to integrate through shared routes and costs linearly more without sharing.

The optimizer puts universal routes at carrier-specific focus cities (Cincinnati, Memphis, Nashville, Houston-Hobby, Oakland), the airports that one carrier reaches and the others do not:

![US route map with the 9 universal routes](openflights/us_map.png)

## Competition versus alliances

Holding the setup fixed (top 5 carriers, 80 hubs), integration cost depends a lot on market structure:

| Network | Shared optimum | Sum of individual | Saving |
|---|---:|---:|---:|
| US domestic (competing) | 23 | 34 | 32% |
| Star Alliance | 57 | 172 | 67% |
| oneworld | 69\* | 216 | 68% |
| SkyTeam | 68\* | 206 | 67% |

![Alliance comparison](openflights/alliance_compare.png)

Competing US carriers overlap heavily, so their individual networks already nearly span the hubs (the baseline is only 34) and little extra is needed. Alliance carriers are regionally siloed (Asia, Europe, the Americas), so each needs many links on its own (baselines of 170 to 220). A universal route serves all of them, so about two thirds of that cost is recovered by sharing.

<sub>The US and Star Alliance values are proven optimal. The oneworld and SkyTeam values (\*) are the best solutions found within the time limit. With a longer 300 s limit oneworld tightens to 68 (gap 1.5%, bound 67) and SkyTeam's bound reaches 63 (gap 7.4%). The cluster sweep (`sweep_array.slurm`) is meant to close the remaining gaps.</sub>

## Which airports are hardest to integrate

I solved an ensemble of 15 instances (Star Alliance, oneworld and SkyTeam, each at five hub counts) and recorded how often each airport is an endpoint of an optimal universal route. The airports that need one most often are not the small ones:

![Integration-critical airports](openflights/critical_map.png)

They are large hubs dominated by a single carrier and not served by the others: Boston, Chicago-O'Hare, SFO and JFK in the US, Beijing, Tokyo-Narita and Guangzhou in Asia, and Frankfurt in Europe. Nearly every configuration needs a universal route at these airports. The bottlenecks cluster in the US and East Asia, where one flag carrier dominates. Europe stays low because its hubs are served by many overlapping carriers.

What matters is how many carriers serve an airport, not how big it is:

![Drivers of criticality](openflights/criticality_drivers.png)

Criticality correlates with how few carriers serve an airport (r = -0.62) and only weakly with airport size (r = -0.21). This suggests that an open-skies agreement aimed at the low-coverage hubs would reduce integration cost the most.

## Fewest routes is not the cheapest

The minimum number of universal routes is not necessarily the cheapest to operate. Minimizing total great-circle distance instead, on the Star Alliance 80-hub instance, gives a different answer:

![Cost-aware tradeoff](openflights/distance_tradeoff.png)

| Objective | Routes | Total km | Avg km/route |
|---|---:|---:|---:|
| minimize number of routes | 57 | 144,252 | 2,531 |
| minimize distance | 62 | 58,334 | 941 |

Minimizing the route count forces long intercontinental links (2,531 km on average). Minimizing distance uses short regional hops and cuts total distance by 60% for 5 more routes. A planner who cares about cost should optimize distance rather than count. This uses the same connectivity engine with a distance objective, and the minimum-distance result is a strong best-found solution, not a proven optimum.

## Carrier leverage

In each alliance, the cost is driven by one regionally concentrated carrier (red in the figure below), the one most fragmented across the global hub set:

![Carrier leverage](openflights/carrier_leverage.png)

These are SAS (Star Alliance), S7 Airlines (oneworld) and Aeroflot (SkyTeam), which need 44 to 64 self-connect links on their own. A deep codeshare or merger with a complementary major carrier collapses that requirement: SAS with Air China goes from 44 to 9, S7 with British Airways from 64 to 19, and Aeroflot with China Eastern from 61 to 16. Solved exactly, merging SAS and Air China cuts the Star Alliance from 57 to 47 universal routes (18% fewer), so a single partnership noticeably eases integration.

## Clustering, not size

Is the cost inherent to a 5-carrier, 80-hub network, or does it depend on how the carriers cluster? I held the route network fixed and randomly reassigned which carrier flies each route, keeping each carrier's route count:

![Null model](openflights/null_model.png)

The real Star Alliance needs 57 universal routes. Randomly assigned carriers need only 38 ± 2.4. Regional clustering makes integration 49% harder (z = +7.7σ over 12 randomizations), so the cost comes from the carriers' geographic specialization and not from the size or density of the network.

---

## Reproduce

```bash
pip install -r requirements.txt          # gurobipy (+license), scipy, networkx, matplotlib
cd openflights && bash download.sh       # fetch raw OpenFlights data (gitignored)

# build an instance (US domestic or Star Alliance worldwide)
python airnet.py --scope us   --airlines 5 --airports 50 --out us.edges
python airnet.py --scope star --airlines 5 --airports 80 --out star.edges

# solve exactly
python ../wildcard_solver.py --input us.edges --frac-cuts --heuristic \
    --output us_solution.txt --summary us_summary.json

# scaling sweep + figure, the poster map, and the alliance comparison
python sweep.py            # -> results.csv
python plot_scaling.py     # -> scaling.png
python map_us.py           # -> us_map.png
python compare_alliances.py  # US vs Star/oneworld/SkyTeam -> alliance_compare.png
python interpret_star.py   # why 57? per-carrier reach + wildcard breakdown
```

To run everything in one go (set `PY` to a Python with gurobipy):

```bash
cd openflights && PY=/usr/local/bin/python3 bash run_all.sh
```

### Large sweep on a cluster (Slurm)

```bash
sbatch sweep_array.slurm   # 9 carriers x 10 hub-counts = 90 cells, one per array task
python aggregate.py        # results/cell_*.json -> results.csv
python plot_scaling.py
```

Edit the partition and environment lines at the top of `sweep_array.slurm`. Each cell gets its own cores, and the cells spread across nodes.

## Layout

```
wildcard_solver.py          exact branch-and-cut solver (the engine)
openflights/
  airnet.py                 parameterized builder (us / star / oneworld / skyteam)
  build_openflights.py      US-domestic instance (standalone)
  build_star.py             Star Alliance worldwide instance (standalone)
  sweep.py                  local scaling sweep -> results.csv
  sweep_one.py + sweep_array.slurm + aggregate.py   cluster array sweep
  compare_alliances.py      US vs alliances -> alliance_compare.png
  critical_airports.py      ensemble -> integration-critical airports + critical_map.png
  criticality_drivers.py    why critical? coverage vs size -> criticality_drivers.png
  distance_analysis.py      cost-aware: fewest routes vs cheapest -> distance_tradeoff.png
  carrier_leverage.py       carrier leverage + best merger -> carrier_leverage.png
  null_model.py             clustering vs random null model -> null_model.png
  poster.py                 conference poster from all figures -> poster.pdf
  plot_scaling.py           scaling + value-of-sharing figure -> scaling.png
  map_us.py                 poster route map -> us_map.png
  run_all.sh                one-command end-to-end reproducer
  interpret.py / interpret_star.py   solution analysis
  results.csv, *.edges, *_solution.txt, *_summary.json, *.png   example outputs
  download.sh               fetch the raw data
```

## Notes and data

- Data: [OpenFlights](https://openflights.org/data), licensed under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/). The raw `*.dat` files are gitignored, and `openflights/download.sh` fetches them.
- The OpenFlights snapshot is from before 2015 (the era of US Airways and SAS as a Star Alliance member). It is real historical data, so read the results with that date in mind.
- Every carrier has to connect all hubs, which is a strong requirement. Restricting `V` to a set of hubs, as done here, keeps it realistic. Per-carrier terminal sets (a Steiner-tree version) would be a small extension of the solver.
