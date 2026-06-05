#!/usr/bin/env python3
"""Which carrier drives each alliance's integration cost — and which merger helps?

Leverage: a carrier's self-connect requirement (components - 1 over the hub set)
is its lower-bound contribution to the wildcard number; the most-fragmented
carrier drives the cost. Merger: combining the driver with a complementary
carrier (union of their routes) shrinks that requirement. We confirm the merger
effect with an exact solve. -> carrier_leverage.png
"""
import sys

sys.path.insert(0, "..")
import airnet                                  # noqa: E402
import wildcard_solver as ws                   # noqa: E402
import gurobipy as gp                          # noqa: E402
from gurobipy import GRB                        # noqa: E402

import matplotlib                              # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                # noqa: E402

SCOPES, AIRLINES, AIRPORTS = ["star", "oneworld", "skyteam"], 5, 80


def components(edges, core, colors_subset):
    idx = {v: i for i, v in enumerate(core)}
    dsu = ws.DisjointSet(len(core))
    cnt = len(core)
    for u, v, c in edges:
        if c in colors_subset and u in idx and v in idx:
            if dsu.union(idx[u], idx[v]):
                cnt -= 1
    return cnt


def solve_count(edge_list):
    inst, _ = ws.build_instance_from_raw(list(edge_list))
    forced = ws.find_bridges(inst) if inst.num_colors >= 2 else set()
    warm = ws.greedy_warm_start(inst, forced)
    env = gp.Env(empty=True)
    env.setParam("OutputFlag", 0)
    env.start()
    m = gp.Model(env=env)
    m.Params.LazyConstraints = 1
    m.Params.TimeLimit = 120
    wv = m.addVars(inst.num_edges, vtype=GRB.BINARY)
    wl = [wv[i] for i in range(inst.num_edges)]
    m.setObjective(gp.quicksum(wl), GRB.MINIMIZE)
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
    n = (sum(1 for i in range(inst.num_edges) if wl[i].X > 0.5)
         if m.SolCount > 0 else len(warm))
    proven = m.Status == GRB.OPTIMAL
    m.dispose()
    env.dispose()
    return n, proven


names = airnet.airline_names(".")
leverage = {}      # scope -> [(carrier, frag)]
drivers = {}       # scope -> driver carrier
best_merge = {}    # scope -> (partner, frag_before, frag_after)
star_edges = None

for scope in SCOPES:
    edges, core, _, _ = airnet.build(scope, AIRLINES, AIRPORTS)
    if scope == "star":
        star_edges = (edges, core)
    cols = sorted({c for _, _, c in edges})
    frag = {c: components(edges, core, {c}) - 1 for c in cols}
    leverage[scope] = sorted(frag.items(), key=lambda kv: -kv[1])
    d = leverage[scope][0][0]
    drivers[scope] = d
    # which partner most reduces the driver's fragmentation when merged?
    synergy = [(p, frag[d] - (components(edges, core, {d, p}) - 1)) for p in cols if p != d]
    p, drop = max(synergy, key=lambda kv: kv[1])
    best_merge[scope] = (p, frag[d], frag[d] - drop)
    print(f"{scope:9s} driver={d} ({names.get(d, d)}) frag={frag[d]}  "
          f"best merger += {p} ({names.get(p, p)}) -> driver frag {frag[d]}->{frag[d]-drop}")

# ── confirm the merger effect with an exact solve on Star ────────────────────
edges, core = star_edges
d, (p, _, _) = drivers["star"], best_merge["star"]
w5, pv5 = solve_count(edges)
merged = [(u, v, d if c == p else c) for (u, v, c) in edges]      # p folded into d
w4, pv4 = solve_count(merged)
print(f"\nStar exact: 5 carriers -> {w5} universal routes; "
      f"merge {d}+{p} -> {w4} ({w5 - w4} fewer).")

# ── figure: per-carrier fragmentation by alliance, driver highlighted ────────
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
fig, axes = plt.subplots(1, 3, figsize=(15, 5), sharey=True)
for ax, scope in zip(axes, SCOPES):
    items = leverage[scope]
    cars = [c for c, _ in items]
    vals = [v for _, v in items]
    colors = ["#c0392b" if c == drivers[scope] else "#5d8aa8" for c in cars]
    ax.bar(cars, vals, color=colors)
    ax.set_title(f"{scope}  (driver: {drivers[scope]})")
    ax.set_xlabel("carrier")
    ax.tick_params(axis="x", rotation=0)
axes[0].set_ylabel("self-connect links needed\n(fragmentation over 80 hubs)")
fig.suptitle("Which carrier drives each alliance's integration cost — and the "
             f"merger that relieves it (Star: {d}+{p} cuts {w5}→{w4} routes)",
             fontweight="bold")
fig.tight_layout(rect=[0, 0, 1, 0.94])
fig.savefig("carrier_leverage.png", dpi=150, bbox_inches="tight")
print("wrote carrier_leverage.png")
