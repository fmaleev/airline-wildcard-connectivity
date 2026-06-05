# Results — Airline Wildcard Connectivity

A research note on the *Wildcard Connectivity Problem* applied to real airline
networks (OpenFlights). All optimization is **exact** (Gurobi branch-and-cut);
figures and numbers are reproducible via the scripts in `openflights/`.

## Summary

Given an edge-colored graph (airports = vertices, airlines = colors), a
**wildcard** is a *universal route* every airline may use. The **wildcard
number** is the minimum number of universal routes so that each airline's own
routes plus the universal ones connect all hubs. We compute it exactly on US and
global alliance networks and find:

1. **Sharing is worth ~⅔ of the cost.** One universal route serves every carrier,
   so the shared optimum is far below the sum of what each carrier needs alone.
2. **Competition vs. specialization.** Competing carriers (US domestic) barely
   need integration; regionally-siloed alliances need 3× more — but recover most
   of it through sharing.
3. **Bottlenecks are fortress hubs, not small airports**, driven by carrier
   *coverage*, not size.
4. **Fewest routes ≠ cheapest.** Minimizing distance instead of count cuts total
   route length by 60%.
5. **It's the clustering, not the size.** The real alliance needs ~49% more routes
   (z = +7.7σ) than a random carrier assignment of the same network.

## 1. Problem and model

For a graph `G=(V,E)` with color map `c: E→C` and color classes `E_k`, choose a
wildcard set `W⊆E` minimizing `|W|` such that `(V, E_k ∪ W)` is connected for
every color `k`. As a binary program: `min Σ w_e` s.t. for every vertex subset
`S` that is a union of color-`k` components, `Σ_{e∈δ(S)} w_e ≥ 1`.

## 2. Method

Exact branch-and-cut: the exponential family of cut-set inequalities is separated
lazily; we add the aggregate "spanning" inequality `Σ_inter w ≥ m−1`, fix forced
bridges in presolve, decompose along biconnected blocks, separate fractional
Gomory–Hu cuts, and inject an in-tree rounding heuristic. Vertices are abstracted
to the busiest hubs so "span all hubs" is realistic. Data is OpenFlights
(pre-2015 snapshot; ODbL).

## 3. Results

### 3.1 The value of sharing (`scaling.png`)
Across a sweep over #carriers (3–8) and hub counts (30–90), the shared optimum
averages **~65% below** the sum-of-individual baseline, and the saving *grows*
with carriers (≈50% at 3 → ≈80% at 8): the shared cost is nearly flat in
#carriers while the unshared cost scales with both carriers and hubs. **Adding a
carrier is almost free to integrate via shared routes, but linearly expensive
without sharing.**

### 3.2 Competition vs. alliances (`alliance_compare.png`)
At a fixed 5 carriers × 80 hubs:

| Network | Shared optimum | Sum-of-individual | Saving |
|---|---:|---:|---:|
| US domestic (competing) | 23 | 34 | 32% |
| Star Alliance | 57 | 172 | 67% |
| oneworld | 69 | 216 | 68% |
| SkyTeam | 68 | 206 | 67% |

Competing US carriers overlap so heavily that their individual networks already
nearly span the hubs (baseline 34). Alliance carriers are regionally siloed
(baseline 170–220) but recover ~⅔ of that cost through sharing.

### 3.3 Integration-critical airports (`critical_map.png`)
Over an ensemble of 15 instances (3 alliances × 5 hub counts), the airports that
*most often* require a universal route are major **single-carrier fortress hubs**
— Boston, O'Hare, SFO, JFK (US), Beijing, Tokyo-Narita, Guangzhou (Asia),
Frankfurt (Europe). They concentrate in the **US and East Asia**
(single-flag-carrier markets); **Europe is well-covered** by overlapping carriers.

### 3.4 What drives criticality (`criticality_drivers.png`)
Criticality correlates with **carrier coverage (r = −0.62)** — how few carriers
serve an airport — and only weakly with **airport size (r = −0.21)**. Targeting
open-skies agreements at low-coverage fortress hubs would cut cost the most.

### 3.5 Cost-aware integration (`distance_tradeoff.png`)
Minimizing route *count* forces long intercontinental links (Star, 80 hubs: 57
routes, **144,252 km**, 2,531 km avg). Minimizing *distance* uses short regional
hops (62 routes, **58,334 km**, 941 km avg) — **60% less total distance for 5
more routes.** Fewest routes is not cheapest.

### 3.6 Carrier leverage and mergers (`carrier_leverage.png`)
Each alliance's integration cost is driven by a single **regionally-concentrated
carrier** — the most fragmented over the global hub set: **SAS** (Star, 44 links
alone), **S7 Airlines** (oneworld, 64), **Aeroflot** (SkyTeam, 61). A deep
codeshare/merger with a complementary major carrier collapses that requirement
(SAS + Air China: 44→9; S7 + British Airways: 64→19; Aeroflot + China Eastern:
61→16). Confirmed exactly: merging **SAS + Air China cuts Star from 57 to 47
universal routes (−18%)** — a single strategic partnership materially eases
integration.

### 3.7 Clustering vs. a null model (`null_model.png`)
Holding the route network fixed and randomly reassigning which carrier flies each
route (preserving per-carrier counts), the Star Alliance needs only **38 ± 2.4**
universal routes — versus **57** for the real alliance. Regional clustering raises
the integration cost by **+49% (z = +7.7σ over 12 randomizations)**: the cost is
driven by carriers' geographic specialization, not network size or density.

## 4. Limitations

- OpenFlights is a single **pre-2015** snapshot (US Airways / SAS-as-Star era).
- "Span all hubs for every carrier" is a strong requirement; per-carrier terminal
  (Steiner) sets are a natural extension.
- oneworld/SkyTeam (80 hubs) are strong best-incumbents — at a 300 s cap oneworld
  is within **1.5%** (68, bound 67) and SkyTeam within **7.4%** (68, bound 63);
  the cluster array (`sweep_array.slurm`) closes them. min-distance is a valid
  upper bound.

## 5. Reproducibility

`pip install -r requirements.txt`, then `cd openflights && PY=python3 bash
run_all.sh` (plus `critical_airports.py`, `criticality_drivers.py`,
`distance_analysis.py`, `carrier_leverage.py`, `null_model.py`). Raw data via
`openflights/download.sh`.
