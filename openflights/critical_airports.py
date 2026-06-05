#!/usr/bin/env python3
"""Which airports are structurally integration-critical?

Solve an ENSEMBLE of instances (3 alliances x a range of hub counts) and record,
for each airport, how often it is an endpoint of an optimal universal route. An
airport that recurs as a wildcard endpoint across many configurations is a robust
integration bottleneck. -> critical_airports.csv, critical_map.png
"""
import collections
import csv
import json
import os
import subprocess
import sys

sys.path.insert(0, "..")
import airnet                                  # noqa: E402

import matplotlib                              # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                # noqa: E402

SCOPES = ["star", "oneworld", "skyteam"]
CARRIERS = 5
HUBS = [40, 60, 80, 100, 120]
TIME_LIMIT = 30
SOLVER = os.path.join("..", "wildcard_solver.py")

meta = airnet.airport_meta(".")
endpoint = collections.Counter()              # #instances where airport is a wildcard endpoint
appear = collections.Counter()                # #instances where airport is in the hub set
n_inst = 0

for scope in SCOPES:
    for P in HUBS:
        edges, core, _, _ = airnet.build(scope, CARRIERS, P)
        if len(core) < 5:
            continue
        n_inst += 1
        for a in core:
            appear[a] += 1
        ef, of = "_ca.edges", "_ca_sol.txt"
        airnet.write_edges(edges, ef)
        subprocess.run([sys.executable, SOLVER, "--input", ef, "--frac-cuts", "--heuristic",
                        "--time-limit", str(TIME_LIMIT), "--output", of, "--summary", "_ca.json"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        eps = set()
        if os.path.exists(of):
            for line in open(of):
                if line.startswith("#") or not line.strip():
                    continue
                u, v, _ = line.split()
                eps.update((u, v))
        for a in eps:
            endpoint[a] += 1
        print(f"  {scope:9s} hubs={len(core):>3} -> {len(eps)} endpoint airports")
        for p in (ef, of, "_ca.json"):
            if os.path.exists(p):
                os.remove(p)

# ── rank: how often an airport needs a universal route across the ensemble ───
rank = sorted(endpoint, key=lambda a: (-endpoint[a], -appear[a]))
with open("critical_airports.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["rank", "iata", "city", "country", "needed_in_n", "present_in_n",
                "ratio", "instances_total"])
    for i, a in enumerate(rank, 1):
        m = meta.get(a, {})
        w.writerow([i, a, m.get("city", ""), m.get("country", ""), endpoint[a],
                    appear[a], round(endpoint[a] / appear[a], 2), n_inst])

print(f"\nEnsemble: {n_inst} instances. Top integration-critical airports:")
for a in rank[:15]:
    m = meta.get(a, {})
    print(f"  {a}  {m.get('city','')[:18]:<19} {m.get('country','')[:14]:<15} "
          f"needed in {endpoint[a]:>2}/{appear[a]:>2} instances")

# ── world map: airports colored & sized by how often they need bridging ──────
pts = [a for a in appear if a in meta and endpoint[a] > 0]
xs = [meta[a]["lon"] for a in pts]
ys = [meta[a]["lat"] for a in pts]
cc = [endpoint[a] for a in pts]
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(figsize=(16, 8))
ax.set_facecolor("#0b1021")
sc = ax.scatter(xs, ys, c=cc, cmap="inferno", s=[24 + endpoint[a] * 26 for a in pts],
                edgecolor="white", linewidth=0.4, zorder=3)
for a in rank[:12]:
    if a in meta:
        ax.annotate(a, (meta[a]["lon"], meta[a]["lat"]), xytext=(0, 8),
                    textcoords="offset points", ha="center", color="white",
                    fontsize=9, fontweight="bold", zorder=4)
cb = fig.colorbar(sc, ax=ax)
cb.set_label("# instances needing a universal route here")
ax.set_title("Integration-critical airports — where alliances most often need an "
             "open route\n(ensemble over Star / oneworld / SkyTeam x hub counts; "
             "OpenFlights)", color="white", fontweight="bold")
ax.set_xlabel("longitude")
ax.set_ylabel("latitude")
ax.tick_params(colors="white")
for s in ax.spines.values():
    s.set_color("white")
ax.xaxis.label.set_color("white")
ax.yaxis.label.set_color("white")
fig.tight_layout()
fig.savefig("critical_map.png", dpi=150, bbox_inches="tight", facecolor="white")
print("\nwrote critical_airports.csv + critical_map.png")
