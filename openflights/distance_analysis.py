#!/usr/bin/env python3
"""Cost-aware integration: fewest routes vs. cheapest total distance.

Planners pay for distance, not the raw number of open routes. We solve two exact
variants on one instance, reusing the solver's connectivity separation with a
different objective:
  (1) min #routes  -- fewest universal routes (forces long intercontinental links)
  (2) min distance -- cheapest total great-circle km (short regional hops)
-> distance_tradeoff.png, distance_results.csv
"""
import csv
import math
import sys

sys.path.insert(0, "..")
import airnet                                  # noqa: E402
import wildcard_solver as ws                   # noqa: E402
import gurobipy as gp                          # noqa: E402
from gurobipy import GRB                        # noqa: E402

import matplotlib                              # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                # noqa: E402

SCOPE, AIRLINES, AIRPORTS = "star", 5, 80


def haversine(a, b, meta):
    R = 6371.0
    la1, lo1 = math.radians(meta[a]["lat"]), math.radians(meta[a]["lon"])
    la2, lo2 = math.radians(meta[b]["lat"]), math.radians(meta[b]["lon"])
    h = (math.sin((la2 - la1) / 2) ** 2
         + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2)
    return 2 * R * math.asin(math.sqrt(h))


edges, core, meta, names = airnet.build(SCOPE, AIRLINES, AIRPORTS)
inst, _ = ws.build_instance_from_raw(list(edges))
dist = [haversine(u, v, meta) for (u, v, _) in edges]     # aligned with inst edges
forced = ws.find_bridges(inst) if inst.num_colors >= 2 else set()
warm = ws.greedy_warm_start(inst, forced)


def solve(objective):
    env = gp.Env(empty=True)
    env.setParam("OutputFlag", 0)
    env.start()
    m = gp.Model(env=env)
    m.Params.LazyConstraints = 1
    m.Params.TimeLimit = 120
    wv = m.addVars(inst.num_edges, vtype=GRB.BINARY)
    wl = [wv[i] for i in range(inst.num_edges)]
    m.setObjective(gp.quicksum(wl) if objective == "count" else gp.LinExpr(dist, wl),
                   GRB.MINIMIZE)
    for i in forced:
        wl[i].LB = 1.0
    m.NumStart = 1
    ws_set = set(warm)
    for i in range(inst.num_edges):
        wl[i].Start = 1.0 if i in ws_set else 0.0
    sep = ws.Separator(inst, wl, True, True,
                       {"enabled": False, "nodes": 0, "max_super": 0, "max_cuts": 0,
                        "backend": "auto"})
    m.optimize(sep)
    chosen = ([i for i in range(inst.num_edges) if wl[i].X > 0.5]
              if m.SolCount > 0 else list(warm))
    proven = m.Status == GRB.OPTIMAL
    m.dispose()
    env.dispose()
    return chosen, proven


print(f"Instance: {SCOPE} {AIRLINES} carriers, {len(core)} hubs, {inst.num_edges} routes")
rows = []
for name, obj in [("min #routes", "count"), ("min distance", "dist")]:
    ch, pv = solve(obj)
    n, d = len(ch), sum(dist[i] for i in ch)
    rows.append(dict(strategy=name, routes=n, total_km=round(d),
                     avg_km=round(d / n) if n else 0, proven=int(pv)))
    print(f"  {name:13s}: {n:>3} routes, {d:>9.0f} km total, "
          f"{d / n if n else 0:.0f} km/route  [{'opt' if pv else 'best-found'}]")

dc, dd = rows[0]["total_km"], rows[1]["total_km"]
save = 100 * (1 - dd / dc)
extra = rows[1]["routes"] - rows[0]["routes"]
print(f"\n  Optimizing distance instead of count: {save:.0f}% less total km for "
      f"{extra:+d} routes (short hops vs. long intercontinental links).")

with open("distance_results.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(figsize=(8, 6))
km = [r["total_km"] for r in rows]
bars = ax.bar(["minimize\n#routes", "minimize\ndistance"], km, color=["#7f8c8d", "#2471a3"])
for b, r in zip(bars, rows):
    ax.text(b.get_x() + b.get_width() / 2, b.get_height() + max(km) * 0.01,
            f"{r['routes']} routes\n{r['total_km']:,} km\n{r['avg_km']:,} km/route",
            ha="center", fontsize=10)
ax.set_ylabel("total distance of universal routes (km)")
ax.set_title(f"Fewest routes ≠ cheapest ({SCOPE.title()} Alliance, {len(core)} hubs)\n"
             f"optimizing distance cuts {save:.0f}% of total km for {extra:+d} routes",
             fontweight="bold")
ax.grid(axis="y", alpha=0.3)
fig.tight_layout()
fig.savefig("distance_tradeoff.png", dpi=150, bbox_inches="tight")
print("wrote distance_tradeoff.png + distance_results.csv")
