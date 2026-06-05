# Airline Wildcard Connectivity

**How many "open-skies" routes does it take to integrate an airline network?**
An exact (Gurobi branch-and-cut) study of the *Wildcard Connectivity Problem* on
real airline data from OpenFlights.

📄 **[One-page research poster (PDF)](openflights/poster.pdf)**  ·  full writeup in [`RESULTS.md`](RESULTS.md)

![Scaling and value-of-sharing](openflights/scaling.png)

---

## The problem

Take an edge-colored graph `G = (V, E)` — here **vertices = airports**, **colors =
airlines**, and an edge `(u,v)` colored `k` means *airline k flies u↔v*. A
**wildcard** is an edge promoted to a *universal route* that belongs to **every**
airline at once (an open-skies / interline segment any carrier may use).

> **Wildcard number** = the minimum number of universal routes `W ⊆ E` such that,
> for every airline `k`, that airline's own routes plus the universal routes,
> `(V, E_k ∪ W)`, connect all hubs.

It's solved **exactly** — minimum `Σ_e w_e` over binaries, with connectivity
enforced by lazily separated cut-set inequalities (branch-and-cut). The engine
([`wildcard_solver.py`](wildcard_solver.py)) adds bridge presolve, exact
biconnected decomposition, Gomory–Hu / scipy fractional cuts, an in-tree rounding
heuristic, and parallel block solving. (Canonical solver + tests live in the
[Summer-Research](https://github.com/notnoobster/Summer-Research) repo.)

## The headline finding — the value of *sharing*

A wildcard serves all carriers at once, so the shared optimum is far below the
cost of every carrier building its own links:

- **US domestic, 5 major carriers, 50 hubs → 9 universal routes** (proven optimal).
- **Star Alliance, 5 carriers, 80 global hubs → 57 universal routes**, vs **172** if
  each carrier built its own — a **67% saving**.
- Across the sweep, savings **average ~65% and grow with the number of carriers**
  (≈50% at 3 → ≈80% at 8): the *shared* cost is nearly flat in #carriers while the
  *unshared* cost scales with both #carriers and #hubs. **Adding a carrier is almost
  free to integrate via shared routes, but linearly expensive without sharing.**

The optimizer targets carrier-specific focus cities — Cincinnati, Memphis,
Nashville, Houston-Hobby, Oakland — the airports each carrier reaches but the
others don't:

![US route map with the 9 universal routes](openflights/us_map.png)

## Competition vs. alliances

Holding the setup fixed (top-5 carriers, 80 hubs), integration cost differs
sharply by market structure:

| Network | Shared optimum | Sum-of-individual | Saving |
|---|---:|---:|---:|
| **US domestic** (competing) | **23** | 34 | 32% |
| **Star Alliance** | 57 | 172 | 67% |
| **oneworld** | 69\* | 216 | 68% |
| **SkyTeam** | 68\* | 206 | 67% |

![Alliance comparison](openflights/alliance_compare.png)

**Competition produces redundancy; alliances produce specialization.** Competing
US carriers overlap heavily, so their *individual* networks already nearly span
the hubs (baseline just 34) and little augmentation is needed at all. Alliance
carriers are regionally siloed (Asia / Europe / Americas), so each needs many
links alone (baseline 170–220) — but because a universal route serves all of
them, **~⅔ of that cost is recovered by sharing.**

<sub>US and Star are proven optimal; \*oneworld/SkyTeam are best incumbents — at a
longer 300 s limit oneworld tightens to **68** (gap 1.5%, bound 67) and SkyTeam's
bound reaches 63 (gap 7.4%); the cluster array (`sweep_array.slurm`) closes them.</sub>

## Where integration is hardest — critical airports

Solving an **ensemble** of 15 instances (Star / oneworld / SkyTeam × five hub
counts) and recording how often each airport is an endpoint of an optimal
universal route reveals the structural bottlenecks — and they're **not** the
small airports:

![Integration-critical airports](openflights/critical_map.png)

The most integration-critical airports are major **single-carrier fortress hubs**
— Boston, Chicago-O'Hare, SFO, JFK (US), Beijing, Tokyo-Narita, Guangzhou (Asia),
Frankfurt (Europe) — each dominated by one carrier and unserved by the others, so
they need a universal route in *almost every* configuration. The bottlenecks
concentrate in the **US and East Asia** (single-flag-carrier markets); **Europe
stays dim** because its hubs are served by many overlapping carriers.

**Why?** It's carrier *coverage*, not airport size:

![Drivers of criticality](openflights/criticality_drivers.png)

Criticality correlates with how few carriers serve an airport
(**r = −0.62**) and barely with airport size (**r = −0.21**). An open-skies
agreement targeted at the low-coverage fortress hubs would cut integration cost
the most.

## Cost-aware integration: fewest routes ≠ cheapest

The minimum *number* of universal routes is not the cheapest to operate.
Minimizing **total distance** instead (great-circle km) on the Star Alliance /
80-hub instance tells a different story:

![Cost-aware tradeoff](openflights/distance_tradeoff.png)

| Objective | Routes | Total km | Avg km/route |
|---|---:|---:|---:|
| minimize #routes | 57 | 144,252 | 2,531 |
| minimize distance | 62 | 58,334 | 941 |

Minimizing route *count* forces long intercontinental links (2,531 km average);
optimizing *distance* uses short regional hops — **60% less total distance for
just 5 more routes.** A cost-conscious planner should optimize distance, not
count. (Same connectivity engine, distance objective; min-distance is a strong
best-incumbent upper bound.)

## Carrier leverage — one merger moves the needle

Each alliance's cost is driven by a single **regionally-concentrated carrier**
(red below) — the one most fragmented over the global hub set:

![Carrier leverage](openflights/carrier_leverage.png)

The drivers are **SAS** (Star), **S7 Airlines** (oneworld), and **Aeroflot**
(SkyTeam) — each needs 44–64 self-connect links alone. A deep codeshare/merger
with a complementary major carrier collapses that requirement (SAS+Air China:
44→9, S7+British Airways: 64→19, Aeroflot+China Eastern: 61→16). Confirmed
exactly: **merging SAS + Air China cuts Star from 57 to 47 universal routes
(−18%)** — one strategic partnership materially eases integration.

## It's the clustering, not the size

Is the cost inherent to a 5-carrier / 80-hub network, or specific to *how*
carriers cluster? Holding the route network fixed and randomly reassigning which
carrier flies each route (preserving each carrier's route count):

![Null model](openflights/null_model.png)

The real Star Alliance needs **57** universal routes; randomly-assigned carriers
need only **38 ± 2.4**. Regional clustering makes integration **+49% harder
(z = +7.7σ)** — the cost is driven by carriers' geographic specialization, not by
the network's size or density.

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

…or reproduce everything in one go (set `PY` to a Python with gurobipy):

```bash
cd openflights && PY=/usr/local/bin/python3 bash run_all.sh
```

### Big sweep on a cluster (SLURM)
```bash
sbatch sweep_array.slurm   # 9 carriers x 10 hub-counts = 90 cells, one per array task
python aggregate.py        # results/cell_*.json -> results.csv
python plot_scaling.py
```
Edit the partition/env lines at the top of `sweep_array.slurm`. Each cell gets its
own cores and they fan out across nodes.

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

## Notes & data

- **Data:** [OpenFlights](https://openflights.org/data), licensed under the
  [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/). The
  raw `*.dat` files are gitignored; `openflights/download.sh` fetches them.
- The OpenFlights snapshot is **pre-2015** (US Airways and SAS-as-Star-member era) —
  real historical data; note the vintage in any writeup.
- "Span all hubs for each carrier" is the chosen semantics; restricting `V` to a hub
  set (as done here) keeps it realistic. Per-carrier *terminal* sets (Steiner) are a
  small solver extension.
