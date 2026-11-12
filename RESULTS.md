# Results: Airline Wildcard Connectivity

A research note on the Wildcard Connectivity Problem applied to real airline networks (OpenFlights). All optimization is exact (Gurobi branch-and-cut), and the figures and numbers can be reproduced with the scripts in `openflights/`.

## Summary

Given an edge-colored graph (airports are vertices, airlines are colors), a wildcard is a universal route that every airline may use. The wildcard number is the smallest number of universal routes such that each airline's own routes plus the universal ones connect all hubs. I computed it exactly on US and global alliance networks and found:

1. Sharing is worth about two thirds of the cost. One universal route serves every carrier, so the shared optimum is far below the sum of what each carrier needs alone.
2. Competition and specialization behave differently. Competing carriers (US domestic) barely need integration. Regionally siloed alliances need about 3 times more, but recover most of it through sharing.
3. The bottlenecks are single-carrier hubs, not small airports, and they are driven by carrier coverage rather than size.
4. The fewest routes is not the cheapest. Minimizing distance instead of count cuts total route length by 60%.
5. The cost comes from clustering, not size. The real alliance needs about 49% more routes (z = +7.7σ) than a random carrier assignment of the same network.

## 1. Problem and model

For a graph `G=(V,E)` with color map `c: E→C` and color classes `E_k`, choose a wildcard set `W⊆E` of minimum size `|W|` such that `(V, E_k ∪ W)` is connected for every color `k`. As a binary program: `min Σ w_e`, subject to `Σ_{e∈δ(S)} w_e ≥ 1` for every vertex subset `S` that is a union of color-`k` components.

## 2. Method

Exact branch-and-cut. The exponential family of cut-set inequalities is separated lazily. I also add the aggregate spanning inequality `Σ_inter w ≥ m−1`, fix forced bridges in presolve, decompose along biconnected blocks, separate fractional Gomory-Hu cuts, and inject an in-tree rounding heuristic. Vertices are limited to the busiest hubs so that "connect all hubs" is realistic. The data is OpenFlights (a pre-2015 snapshot, ODbL license).

## 3. Results

### 3.1 The value of sharing (`scaling.png`)

Across a sweep over the number of carriers (3 to 8) and hub counts (30 to 90), the shared optimum averages about 65% below the sum-of-individual baseline, and the saving grows with the number of carriers (about 50% at 3, about 80% at 8). The shared cost is nearly flat in the number of carriers, while the unshared cost grows with both carriers and hubs. Adding a carrier is almost free to integrate through shared routes and costs linearly more without sharing.

### 3.2 Competition versus alliances (`alliance_compare.png`)

At a fixed 5 carriers and 80 hubs:

| Network | Shared optimum | Sum of individual | Saving |
|---|---:|---:|---:|
| US domestic (competing) | 23 | 34 | 32% |
| Star Alliance | 57 | 172 | 67% |
| oneworld | 69 | 216 | 68% |
| SkyTeam | 68 | 206 | 67% |

Competing US carriers overlap so heavily that their individual networks already nearly span the hubs (baseline 34). Alliance carriers are regionally siloed (baselines of 170 to 220) but recover about two thirds of that cost through sharing.

### 3.3 Integration-critical airports (`critical_map.png`)

Over an ensemble of 15 instances (3 alliances at 5 hub counts each), the airports that most often require a universal route are large single-carrier hubs: Boston, O'Hare, SFO and JFK in the US, Beijing, Tokyo-Narita and Guangzhou in Asia, and Frankfurt in Europe. They concentrate in the US and East Asia, where one flag carrier dominates. Europe is well covered by overlapping carriers.

### 3.4 What drives criticality (`criticality_drivers.png`)

Criticality correlates with carrier coverage (r = −0.62), meaning how few carriers serve an airport, and only weakly with airport size (r = −0.21). Aiming open-skies agreements at low-coverage hubs would cut cost the most.

### 3.5 Cost-aware integration (`distance_tradeoff.png`)

Minimizing the route count forces long intercontinental links (Star Alliance, 80 hubs: 57 routes, 144,252 km, 2,531 km on average). Minimizing distance uses short regional hops (62 routes, 58,334 km, 941 km on average), which is 60% less total distance for 5 more routes. The fewest routes is not the cheapest.

### 3.6 Carrier leverage and mergers (`carrier_leverage.png`)

Each alliance's integration cost is driven by one regionally concentrated carrier, the one most fragmented across the global hub set: SAS (Star Alliance, 44 links on its own), S7 Airlines (oneworld, 64) and Aeroflot (SkyTeam, 61). A deep codeshare or merger with a complementary major carrier collapses that requirement (SAS with Air China: 44→9; S7 with British Airways: 64→19; Aeroflot with China Eastern: 61→16). Solved exactly, merging SAS and Air China cuts the Star Alliance from 57 to 47 universal routes (−18%), so a single partnership noticeably eases integration.

### 3.7 Clustering versus a null model (`null_model.png`)

I held the route network fixed and randomly reassigned which carrier flies each route, preserving per-carrier counts. The Star Alliance then needs only 38 ± 2.4 universal routes, against 57 for the real alliance. Regional clustering raises the integration cost by 49% (z = +7.7σ over 12 randomizations), so the cost comes from the carriers' geographic specialization and not from network size or density.

## 4. Limitations

- OpenFlights is a single snapshot from before 2015 (the era of US Airways and SAS as a Star Alliance member).
- Requiring every carrier to connect all hubs is a strong condition. Per-carrier terminal sets (a Steiner-tree version) are a natural extension.
- The oneworld and SkyTeam results (80 hubs) are strong best-found solutions, not proven optima. At a 300 s cap oneworld is within 1.5% (68, bound 67) and SkyTeam within 7.4% (68, bound 63), and the cluster sweep (`sweep_array.slurm`) is meant to close them. The minimum-distance result is a valid upper bound.

## 5. Reproducing

Run `pip install -r requirements.txt`, then `cd openflights && PY=python3 bash run_all.sh`, plus `critical_airports.py`, `criticality_drivers.py`, `distance_analysis.py`, `carrier_leverage.py` and `null_model.py`. The raw data comes from `openflights/download.sh`.
