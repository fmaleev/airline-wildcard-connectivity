#!/usr/bin/env python3
"""Scaling + value-of-sharing figures from results.csv -> scaling.png"""
import csv
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

rows = list(csv.DictReader(open("results.csv")))
for r in rows:
    for k in ("airlines", "airports", "edges", "wildcard", "baseline", "proven"):
        r[k] = int(r[k])
    r["seconds"] = float(r["seconds"])

plt.rcParams.update({"font.size": 11, "axes.grid": True, "grid.alpha": 0.3,
                     "axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(1, 3, figsize=(16, 5))
scope = rows[0]["scope"].upper()
fig.suptitle(f"Wildcard Connectivity — exact scaling on {scope} airline network "
             f"(OpenFlights)", fontsize=15, fontweight="bold")

# ── Panel A: wildcard number vs #hubs, one line per #carriers ────────────────
by_air = defaultdict(list)
for r in rows:
    by_air[r["airlines"]].append(r)
cmap = plt.cm.viridis
for i, A in enumerate(sorted(by_air)):
    pts = sorted(by_air[A], key=lambda r: r["airports"])
    color = cmap(i / max(1, len(by_air) - 1))
    ax[0].plot([p["airports"] for p in pts], [p["wildcard"] for p in pts],
               "-o", color=color, label=f"{A} carriers", lw=2, ms=7)
    for p in pts:                              # open marker = not proven
        if not p["proven"]:
            ax[0].plot(p["airports"], p["wildcard"], "o", mfc="white",
                       mec=color, ms=7)
ax[0].set_xlabel("hubs in core network |V|")
ax[0].set_ylabel("minimum universal routes  (wildcard number)")
ax[0].set_title("Integration cost grows with size & #carriers")
ax[0].legend(title="layers", frameon=False)

# ── Panel B: value of sharing — shared optimum vs sum-of-individual ──────────
xs = [r["baseline"] for r in rows]
ys = [r["wildcard"] for r in rows]
cs = [r["airlines"] for r in rows]
hi = max(xs) * 1.05
ax[1].plot([0, hi], [0, hi], "--", color="0.6", label="no sharing (y = x)")
sc = ax[1].scatter(xs, ys, c=cs, cmap="plasma", s=70, zorder=3, edgecolor="k", lw=0.4)
ax[1].set_xlim(0, hi)
ax[1].set_ylim(0, hi)
ax[1].set_xlabel("sum of per-carrier links needed alone")
ax[1].set_ylabel("shared optimum (wildcard number)")
ax[1].set_title("Sharing collapses the cost\n(every point far below the diagonal)")
cb = fig.colorbar(sc, ax=ax[1]); cb.set_label("#carriers")
mean_save = sum(1 - y / x for x, y in zip(xs, ys) if x) / sum(1 for x in xs if x)
ax[1].text(0.05 * hi, 0.9 * hi, f"avg savings ≈ {mean_save*100:.0f}%",
           fontsize=12, fontweight="bold", color="crimson")

# ── Panel C: exact solve time vs instance size ──────────────────────────────
ax[2].scatter([r["edges"] for r in rows], [r["seconds"] for r in rows],
              c=cs, cmap="plasma", s=70, edgecolor="k", lw=0.4)
ax[2].set_xlabel("routes in instance |E|")
ax[2].set_ylabel("exact solve time (s)")
ax[2].set_title("Exact solve time")
ax[2].set_yscale("log")

fig.tight_layout(rect=[0, 0, 1, 0.95])
fig.savefig("scaling.png", dpi=150, bbox_inches="tight")
print("wrote scaling.png")
