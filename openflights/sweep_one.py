#!/usr/bin/env python3
"""Solve ONE sweep cell and write results/cell_<scope>_<A>_<P>.json.
Used by sweep_array.slurm (one SLURM array task per cell). Run from the dir that
holds airnet.py, with wildcard_solver.py one level up (../)."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import airnet                                  # noqa: E402
import wildcard_solver as ws                   # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", default="star")
    ap.add_argument("--airlines", type=int, required=True)
    ap.add_argument("--airports", type=int, required=True)
    ap.add_argument("--time-limit", type=float, default=600)
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--outdir", default="results")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    edges, core, _, _ = airnet.build(a.scope, a.airlines, a.airports)
    inst, _ = ws.build_instance_from_raw(list(edges))
    base = sum(inst.num_comps[k] - 1 for k in range(inst.num_colors))

    ef = os.path.join(a.outdir, f"_{a.scope}_{a.airlines}_{a.airports}.edges")
    sf = os.path.join(a.outdir, f"cell_{a.scope}_{a.airlines}_{a.airports}.json")
    airnet.write_edges(edges, ef)

    argv = ["--input", ef, "--frac-cuts", "--heuristic",
            "--time-limit", str(a.time_limit), "--summary", sf, "--output", os.devnull]
    if a.threads:
        argv += ["--threads", str(a.threads)]
    ws.main(argv)

    d = json.load(open(sf))
    d.update(scope=a.scope, airlines=a.airlines, airports=inst.num_vertices,
             edges=inst.num_edges, baseline=base)
    json.dump(d, open(sf, "w"), indent=2)
    os.remove(ef)
    print(f"cell scope={a.scope} A={a.airlines} P={a.airports}: "
          f"wildcard={d.get('wildcard_number')} baseline={base}")


if __name__ == "__main__":
    sys.exit(main())
