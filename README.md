# Airline Wildcard Connectivity

**How many "open-skies" routes does it take to integrate an airline network?**
An exact (Gurobi branch-and-cut) study of the *Wildcard Connectivity Problem* on
real airline data from OpenFlights.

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

# scaling sweep + figure, and the poster map
python sweep.py          # -> results.csv
python plot_scaling.py   # -> scaling.png
python map_us.py         # -> us_map.png
python interpret_star.py # why 57? per-carrier reach + wildcard breakdown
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
  airnet.py                 parameterized instance builder (us / star, any size)
  build_openflights.py      US-domestic instance (standalone)
  build_star.py             Star Alliance worldwide instance (standalone)
  sweep.py                  local scaling sweep -> results.csv
  sweep_one.py + sweep_array.slurm + aggregate.py   cluster array sweep
  plot_scaling.py           scaling + value-of-sharing figure -> scaling.png
  map_us.py                 poster route map -> us_map.png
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
