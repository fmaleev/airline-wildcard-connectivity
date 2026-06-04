#!/usr/bin/env python3
"""Poster map: 50 US hub airports, existing carrier routes (gray), and the 9
optimal universal 'wildcard' routes (crimson) -> us_map.png"""
import collections

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

import airnet

meta = airnet.airport_meta(".")

existing, deg = [], collections.Counter()
verts = set()
for line in open("openflights_us.edges"):
    if line.startswith("#") or not line.strip():
        continue
    u, v, _ = line.split()
    existing.append((u, v))
    deg[u] += 1
    deg[v] += 1
    verts.update((u, v))

wild = []
for line in open("openflights_solution.txt"):
    if line.startswith("#") or not line.strip():
        continue
    u, v, _ = line.split()
    wild.append((u, v))
wild_pts = {x for e in wild for x in e}

def xy(a):
    return meta[a]["lon"], meta[a]["lat"]

fig, ax = plt.subplots(figsize=(14, 8.5))
ax.set_facecolor("#f7f9fc")

# existing routes (faint gray)
for u, v in existing:
    if u in meta and v in meta:
        (x1, y1), (x2, y2) = xy(u), xy(v)
        ax.plot([x1, x2], [y1, y2], color="#b9c4d4", lw=0.45, alpha=0.55, zorder=1)

# the 9 universal routes (crimson, bold)
for u, v in wild:
    (x1, y1), (x2, y2) = xy(u), xy(v)
    ax.plot([x1, x2], [y1, y2], color="crimson", lw=2.4, alpha=0.92, zorder=4,
            solid_capstyle="round")

# airports (size by degree)
for a in verts:
    if a not in meta:
        continue
    x, y = xy(a)
    on_wc = a in wild_pts
    ax.scatter(x, y, s=24 + deg[a] * 2.2, color="crimson" if on_wc else "#23406e",
               edgecolor="white", lw=0.6, zorder=5 if on_wc else 3)
    ax.annotate(a, (x, y), xytext=(0, 5), textcoords="offset points",
                ha="center", fontsize=7.5 if on_wc else 6,
                fontweight="bold" if on_wc else "normal",
                color="crimson" if on_wc else "#5a6b85", zorder=6)

ax.set_title("Minimum open-skies routes to integrate 5 major US carriers\n"
             "9 universal routes (crimson) let every carrier reach all 50 hubs — "
             "proven optimal", fontsize=14, fontweight="bold")
ax.set_xlabel("longitude")
ax.set_ylabel("latitude")
ax.grid(alpha=0.2)
ax.legend(handles=[
    Line2D([0], [0], color="#b9c4d4", lw=2, label="existing carrier route"),
    Line2D([0], [0], color="crimson", lw=2.4, label="universal route (wildcard)"),
    Line2D([0], [0], marker="o", color="w", markerfacecolor="crimson",
           markersize=9, label="wildcard endpoint airport"),
], loc="lower left", frameon=True, fontsize=10)
fig.tight_layout()
fig.savefig("us_map.png", dpi=160, bbox_inches="tight")
print("wrote us_map.png")
