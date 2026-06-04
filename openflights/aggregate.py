#!/usr/bin/env python3
"""Combine results/cell_*.json from the SLURM array into results.csv."""
import csv
import glob
import json

rows = []
for fn in glob.glob("results/cell_*.json"):
    d = json.load(open(fn))
    if "wildcard_number" not in d:
        continue
    rows.append(dict(scope=d["scope"], airlines=d["airlines"], airports=d["airports"],
                     edges=d["edges"], wildcard=d["wildcard_number"],
                     baseline=d["baseline"], proven=int(d.get("proven_optimal", 0)),
                     seconds=round(d.get("solve_seconds", 0), 2)))
rows.sort(key=lambda r: (r["airlines"], r["airports"]))

with open("results.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print(f"wrote results.csv ({len(rows)} cells). Now: python plot_scaling.py")
