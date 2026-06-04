#!/usr/bin/env python3
"""Compare integration cost across alliances (and the competitive US market).

For each scope we build a comparable instance (top-5 carriers, top-N hubs),
compute the shared optimum (wildcard number) and the sum-of-individual baseline,
and report the saving from sharing. -> alliance_compare.png, alliance_results.csv
"""
import csv
import json
import os
import subprocess
import sys

sys.path.insert(0, "..")
import airnet                                  # noqa: E402
import wildcard_solver as ws                   # noqa: E402

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                # noqa: E402

SCOPES = [("us", "US domestic\n(competing)"), ("star", "Star\nAlliance"),
          ("oneworld", "oneworld"), ("skyteam", "SkyTeam")]
AIRLINES, AIRPORTS, TIME_LIMIT = 5, 80, 150
SOLVER = os.path.join("..", "wildcard_solver.py")

rows = []
for scope, label in SCOPES:
    edges, core, _, names = airnet.build(scope, AIRLINES, AIRPORTS)
    inst, _ = ws.build_instance_from_raw(list(edges))
    base = sum(inst.num_comps[k] - 1 for k in range(inst.num_colors))
    carriers = [names.get(c, c) for c in inst.colors]
    ef, sf = f"_cmp_{scope}.edges", f"_cmp_{scope}.json"
    airnet.write_edges(edges, ef)
    subprocess.run([sys.executable, SOLVER, "--input", ef, "--frac-cuts", "--heuristic",
                    "--time-limit", str(TIME_LIMIT), "--summary", sf, "--output", os.devnull],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    d = json.load(open(sf))
    w = d["wildcard_number"]
    rows.append(dict(scope=scope, label=label, hubs=inst.num_vertices, edges=inst.num_edges,
                     wildcard=w, baseline=base, proven=int(d["proven_optimal"]),
                     saving=round(100 * (1 - w / base), 1) if base else 0,
                     carriers="; ".join(inst.colors)))
    print(f"{scope:9s} hubs={inst.num_vertices} edges={inst.num_edges} "
          f"wildcard={w} baseline={base} saving={rows[-1]['saving']}%  {inst.colors}")
    for p in (ef, sf):
        os.remove(p)

with open("alliance_results.csv", "w", newline="") as f:
    wtr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    wtr.writeheader()
    wtr.writerows(rows)

# ── figure: shared optimum vs sum-of-individual, per alliance ────────────────
plt.rcParams.update({"font.size": 11, "axes.spines.top": False,
                     "axes.spines.right": False})
fig, ax = plt.subplots(figsize=(10, 6))
x = range(len(rows))
ax.bar([i - 0.2 for i in x], [r["baseline"] for r in rows], 0.4,
       label="sum of per-carrier links (no sharing)", color="#c0392b")
ax.bar([i + 0.2 for i in x], [r["wildcard"] for r in rows], 0.4,
       label="shared optimum (wildcard number)", color="#2471a3")
for i, r in enumerate(rows):
    ax.text(i, r["baseline"] + 3, f"−{r['saving']:.0f}%", ha="center",
            fontweight="bold", color="#c0392b")
    ax.text(i + 0.2, r["wildcard"] + 1, str(r["wildcard"]), ha="center", fontsize=9)
ax.set_xticks(list(x))
ax.set_xticklabels([r["label"] for r in rows])
ax.set_ylabel("universal routes needed")
ax.set_title(f"Cost to integrate 5 carriers over {AIRPORTS} hubs — "
             f"competition vs. alliances\n(OpenFlights; sharing saving labeled)",
             fontweight="bold")
ax.legend(frameon=False)
ax.grid(axis="y", alpha=0.3)
fig.tight_layout()
fig.savefig("alliance_compare.png", dpi=150, bbox_inches="tight")
print("\nwrote alliance_compare.png + alliance_results.csv")
