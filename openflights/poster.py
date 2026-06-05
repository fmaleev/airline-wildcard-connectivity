#!/usr/bin/env python3
"""Build a conference-style research poster (PDF) from the project's figures.
-> poster.pdf   (40 x 26 in landscape)
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.image as mpimg
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

FIGW, FIGH = 40.0, 26.0
NAVY, ACCENT, INK = "#15233b", "#c0392b", "#1b2733"

fig = plt.figure(figsize=(FIGW, FIGH), facecolor="white")

# ── title banner ─────────────────────────────────────────────────────────────
ban = fig.add_axes([0, 0.905, 1, 0.095])
ban.axis("off")
ban.add_patch(FancyBboxPatch((0, 0), 1, 1, boxstyle="square,pad=0",
                             transform=ban.transAxes, facecolor=NAVY, edgecolor="none"))
ban.text(0.5, 0.62, "Wildcard Connectivity: how many open-skies routes integrate "
         "an airline network?", color="white", ha="center", va="center",
         fontsize=46, fontweight="bold", transform=ban.transAxes)
ban.text(0.5, 0.22, "An exact branch-and-cut study on OpenFlights data   ·   "
         "Summer Research   ·   github.com/notnoobster/airline-wildcard-connectivity",
         color="#cdd6e5", ha="center", va="center", fontsize=24, transform=ban.transAxes)

# ── grid geometry (3 x 3) ────────────────────────────────────────────────────
COL_L = [0.015, 0.3444, 0.6738]
COL_W = 0.3144
ROW_B = [0.625, 0.335, 0.045]
ROW_H = 0.27


def cell(c, r):
    return COL_L[c], ROW_B[r], COL_W, ROW_H


def header(c, r, tag):
    x = COL_L[c] + COL_W / 2
    y = ROW_B[r] + ROW_H - 0.004
    fig.text(x, y, tag, ha="center", va="top", fontsize=27, fontweight="bold", color=NAVY)


def place_image(c, r, tag, path):
    header(c, r, tag)
    bl, bb, bw, bh = COL_L[c], ROW_B[r], COL_W, ROW_H - 0.032   # reserve top for header
    img = mpimg.imread(path)
    H, W = img.shape[0], img.shape[1]
    asp = (W / H) * (FIGH / FIGW)                # image aspect in figure-fraction coords
    if asp >= bw / bh:                           # width-limited
        w, h = bw, bw / asp
    else:                                        # height-limited
        w, h = bh * asp, bh
    ax = fig.add_axes([bl + (bw - w) / 2, bb + (bh - h) / 2, w, h])
    ax.imshow(img)
    ax.axis("off")


def textbox(c, r, title, lines, face="#eef2f7"):
    bl, bb, bw, bh = cell(c, r)
    ax = fig.add_axes([bl, bb, bw, bh])
    ax.axis("off")
    ax.add_patch(FancyBboxPatch((0.005, 0.005), 0.99, 0.99, boxstyle="round,pad=0.01,rounding_size=0.03",
                                transform=ax.transAxes, facecolor=face, edgecolor=NAVY, linewidth=2))
    ax.text(0.5, 0.95, title, ha="center", va="top", fontsize=28, fontweight="bold",
            color=NAVY, transform=ax.transAxes)
    ax.text(0.06, 0.83, "\n".join(lines), ha="left", va="top", fontsize=22,
            color=INK, transform=ax.transAxes, linespacing=1.5)


# ── content ──────────────────────────────────────────────────────────────────
textbox(0, 0, "The problem & method", [
    "Airports = vertices, airlines = colors. A",
    "wildcard is a universal route every carrier",
    "may use. Minimize the number so each",
    "airline's routes + wildcards connect all hubs.",
    "",
    "Exact branch-and-cut (Gurobi): lazy cut-set",
    "inequalities + aggregate spanning cut, bridge",
    "presolve, biconnected decomposition, Gomory–",
    "Hu fractional cuts, rounding heuristic.",
    "Data: OpenFlights (ODbL).",
])
place_image(0, 1, "Worked example · US domestic", "us_map.png")
textbox(0, 2, "Key takeaways", [
    "• Sharing saves ~65% vs per-carrier links —",
    "   one route serves every carrier at once.",
    "• Competition (US: 23) integrates cheaply;",
    "   alliances (57–68) cost 3× but recover ⅔.",
    "• Bottlenecks are single-carrier fortress hubs,",
    "   set by coverage (r = −0.62), not size (−0.21).",
    "• One merger (SAS+Air China) cuts Star 57→47.",
    "• Clustering makes it +49% harder than random",
    "   (z = +7.7σ): geography, not size, drives cost.",
], face="#fbeeec")

place_image(1, 0, "1 · The value of sharing", "scaling.png")
place_image(1, 1, "2 · Competition vs. alliances", "alliance_compare.png")
place_image(1, 2, "5 · Cost-aware: fewest ≠ cheapest", "distance_tradeoff.png")

place_image(2, 0, "3 · Integration-critical airports", "critical_map.png")
place_image(2, 1, "6 · Carrier leverage & mergers", "carrier_leverage.png")
place_image(2, 2, "7 · Clustering vs. a null model", "null_model.png")

fig.text(0.5, 0.018, "Exact optima via Gurobi branch-and-cut · figures reproducible "
         "from openflights/ · data: OpenFlights (ODbL), pre-2015 snapshot",
         ha="center", va="center", fontsize=20, color="#5a6b85")

fig.savefig("poster.pdf", bbox_inches=None)
fig.savefig("poster.png", dpi=120, bbox_inches=None)
print("wrote poster.pdf + poster.png")
