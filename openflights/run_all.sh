#!/bin/bash
# Reproduce the whole study end to end. Run from this openflights/ directory.
#   PY=/usr/local/bin/python3 bash run_all.sh
set -euo pipefail
PY="${PY:-python3}"
SOLVER=../wildcard_solver.py

[ -f routes.dat ] || bash download.sh

echo ">> building instances"
"$PY" airnet.py --scope us   --airlines 5 --airports 50 --out openflights_us.edges
"$PY" airnet.py --scope star --airlines 5 --airports 80 --out star_world.edges

echo ">> solving (exact)"
"$PY" "$SOLVER" --input openflights_us.edges --frac-cuts --heuristic \
    --output openflights_solution.txt --summary openflights_summary.json
"$PY" "$SOLVER" --input star_world.edges --frac-cuts --heuristic \
    --output star_solution.txt --summary star_summary.json

echo ">> scaling sweep + alliance comparison"
"$PY" sweep.py
"$PY" compare_alliances.py

echo ">> figures + interpretation"
"$PY" plot_scaling.py
"$PY" map_us.py
"$PY" interpret_star.py

echo ">> done -> scaling.png, us_map.png, alliance_compare.png, results.csv"
