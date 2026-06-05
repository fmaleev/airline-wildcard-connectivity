#!/usr/bin/env python3
"""What makes an airport integration-critical — coverage or size?

Reuses the ensemble's criticality (critical_airports.csv) and re-derives, per
airport, its average carrier coverage and degree across the same instances (no
solving needed). Result: criticality is driven by how few carriers serve an
airport, NOT by its size. -> criticality_drivers.png
"""
import collections
import csv
import math
import sys

sys.path.insert(0, "..")
import airnet                                  # noqa: E402

import matplotlib                              # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                # noqa: E402

SCOPES, CARRIERS, HUBS = ["star", "oneworld", "skyteam"], 5, [40, 60, 80, 100, 120]

crit = {}
for r in csv.DictReader(open("critical_airports.csv")):
    crit[r["iata"]] = (int(r["needed_in_n"]), int(r["present_in_n"]))

cov_sum, cov_cnt, deg_sum = collections.Counter(), collections.Counter(), collections.Counter()
for scope in SCOPES:
    for P in HUBS:
        edges, core, _, _ = airnet.build(scope, CARRIERS, P)
        if len(core) < 5:
            continue
        carriers_at = collections.defaultdict(set)
        deg = collections.Counter()
        for u, v, c in edges:
            carriers_at[u].add(c)
            carriers_at[v].add(c)
            deg[u] += 1
            deg[v] += 1
        ncol = len({c for _, _, c in edges})
        for a in core:
            cov_sum[a] += len(carriers_at[a]) / ncol
            cov_cnt[a] += 1
            deg_sum[a] += deg[a]

rows = []
for a, (need, pres) in crit.items():
    if pres < 3:
        continue
    rows.append((a, need / pres, cov_sum[a] / cov_cnt[a], deg_sum[a] / cov_cnt[a]))


def pearson(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return cov / (sx * sy) if sx and sy else 0.0


crit_v = [r[1] for r in rows]
cov_v = [r[2] for r in rows]
deg_v = [r[3] for r in rows]
r_cov, r_deg = pearson(cov_v, crit_v), pearson(deg_v, crit_v)
print(f"airports analyzed: {len(rows)}")
print(f"corr(criticality, carrier-coverage) = {r_cov:+.2f}")
print(f"corr(criticality, degree/size)      = {r_deg:+.2f}")

plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(1, 2, figsize=(13, 5.5))
ax[0].scatter(cov_v, crit_v, c=deg_v, cmap="viridis", s=42, edgecolor="k", lw=0.3)
ax[0].set_xlabel("avg carrier coverage\n(fraction of the alliance's carriers serving it)")
ax[0].set_ylabel("criticality\n(fraction of instances needing a universal route)")
ax[0].set_title(f"Coverage predicts criticality   (r = {r_cov:+.2f})")
ax[1].scatter(deg_v, crit_v, c=cov_v, cmap="plasma", s=42, edgecolor="k", lw=0.3)
ax[1].set_xlabel("avg airport degree (size)")
ax[1].set_ylabel("criticality")
ax[1].set_title(f"Airport size does not   (r = {r_deg:+.2f})")
fig.suptitle("Integration bottlenecks are airports served by FEW carriers — not the "
             "smallest airports", fontweight="bold")
fig.tight_layout()
fig.savefig("criticality_drivers.png", dpi=150, bbox_inches="tight")
print("wrote criticality_drivers.png")
