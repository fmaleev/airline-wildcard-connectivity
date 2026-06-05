#!/usr/bin/env python3
"""Null model: how much does regional clustering raise the integration cost?

Keep the underlying route network fixed but randomly reassign which carrier flies
each route (preserving each carrier's route count). Real alliance carriers cluster
regionally; a random assignment spreads each carrier globally. Comparing the real
wildcard number to the null distribution isolates the cost of clustering.
-> null_model.png
"""
import random
import statistics
import sys

sys.path.insert(0, "..")
import airnet                                  # noqa: E402
import wildcard_solver as ws                   # noqa: E402
import gurobipy as gp                          # noqa: E402
from gurobipy import GRB                        # noqa: E402

import matplotlib                              # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                # noqa: E402

SCOPE, AIRLINES, AIRPORTS, N_NULL = "star", 5, 80, 12

edges, core, meta, names = airnet.build(SCOPE, AIRLINES, AIRPORTS)
pairs = [(u, v) for (u, v, _) in edges]
cols = [c for (_, _, c) in edges]


def solve_count(edge_list):
    inst, _ = ws.build_instance_from_raw(list(edge_list))
    forced = ws.find_bridges(inst) if inst.num_colors >= 2 else set()
    warm = ws.greedy_warm_start(inst, forced)
    env = gp.Env(empty=True)
    env.setParam("OutputFlag", 0)
    env.start()
    m = gp.Model(env=env)
    m.Params.LazyConstraints = 1
    m.Params.TimeLimit = 90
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
    m.dispose()
    env.dispose()
    return n


real = solve_count(edges)
print(f"real {SCOPE} ({len(core)} hubs): {real} universal routes")
nulls = []
for s in range(N_NULL):
    cs = cols[:]
    random.Random(100 + s).shuffle(cs)                # preserve per-carrier counts
    shuffled = [(pairs[i][0], pairs[i][1], cs[i]) for i in range(len(pairs))]
    nulls.append(solve_count(shuffled))
    print(f"  null {s + 1:>2}: {nulls[-1]}")

mu, sd = statistics.mean(nulls), statistics.pstdev(nulls)
z = (real - mu) / sd if sd else 0.0
pct = 100 * (real - mu) / mu if mu else 0.0
print(f"\nreal={real}  null mean={mu:.1f} ± {sd:.1f}  z={z:+.1f}")
print(f"Regional clustering makes integration {real - mu:.0f} routes ({pct:+.0f}%) "
      f"harder than a random carrier assignment.")

plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(figsize=(8, 5.5))
lo, hi = min(nulls + [real]), max(nulls + [real])
ax.hist(nulls, bins=range(lo, hi + 2), color="#7f8c8d", edgecolor="white",
        label="random carrier assignment")
ax.axvline(real, color="crimson", lw=2.5, label=f"real alliance = {real}")
ax.set_xlabel("wildcard number (universal routes needed)")
ax.set_ylabel("# randomizations")
ax.set_title(f"Regional clustering vs. random ({SCOPE.title()} Alliance, {len(core)} hubs)\n"
             f"real needs {real - mu:.0f} more routes ({z:+.1f}σ) than randomly-assigned carriers",
             fontweight="bold")
ax.legend(frameon=False)
fig.tight_layout()
fig.savefig("null_model.png", dpi=150, bbox_inches="tight")
print("wrote null_model.png")
