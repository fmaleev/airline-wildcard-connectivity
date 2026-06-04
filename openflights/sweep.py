#!/usr/bin/env python3
"""Scaling sweep: build instances across #carriers x #hubs, solve each, log to CSV.

For every cell we record the exact wildcard number AND the 'sum-of-individual'
baseline (what each carrier would need on its own) — the value-of-sharing gap.

  python sweep.py                 # local demo grid
Set the grid + SCOPE below; the SLURM array (sweep_array.slurm) runs the big one.
"""
import csv
import json
import os
import subprocess
import sys

sys.path.insert(0, "..")
import airnet                                  # noqa: E402
import wildcard_solver as ws                   # noqa: E402

SCOPE      = "star"
AIRLINES   = [3, 5, 8]
AIRPORTS   = [30, 50, 70, 90]
TIME_LIMIT = 20
SOLVER     = os.path.join("..", "wildcard_solver.py")
OUTCSV     = "results.csv"


def baseline_links(edges):
    """Sum over carriers of (components - 1): links each carrier needs alone."""
    inst, _ = ws.build_instance_from_raw(list(edges))
    return inst, sum(inst.num_comps[k] - 1 for k in range(inst.num_colors))


def main():
    rows = []
    for A in AIRLINES:
        for P in AIRPORTS:
            edges, core, _, _ = airnet.build(SCOPE, A, P)
            if len(core) < 3 or not edges:
                continue
            inst, base = baseline_links(edges)
            ef, sf = f"_sw_{A}_{P}.edges", f"_sw_{A}_{P}.json"
            airnet.write_edges(edges, ef)
            r = subprocess.run(
                [sys.executable, SOLVER, "--input", ef, "--frac-cuts", "--heuristic",
                 "--time-limit", str(TIME_LIMIT), "--summary", sf, "--output", os.devnull],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if r.returncode != 0 or not os.path.exists(sf):
                print(f"  A={A} P={P}: solve failed; skipping")
                continue
            d = json.load(open(sf))
            if "wildcard_number" not in d:
                continue
            rows.append(dict(scope=SCOPE, airlines=A, airports=inst.num_vertices,
                             edges=inst.num_edges, wildcard=d["wildcard_number"],
                             baseline=base, proven=int(d["proven_optimal"]),
                             seconds=d["solve_seconds"]))
            print(f"  A={A} hubs={inst.num_vertices:>3} E={inst.num_edges:>4} -> "
                  f"wildcard={d['wildcard_number']:>3}  baseline={base:>3}  "
                  f"({'opt' if d['proven_optimal'] else 'inc'}, {d['solve_seconds']:.1f}s)")
            for p in (ef, sf):
                os.remove(p)

    with open(OUTCSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"\nwrote {OUTCSV} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
