#!/bin/bash
# Big scaling sweep as a SLURM array: one cell (airlines x airports) per task.
#   sbatch sweep_array.slurm
#   # when done:
#   python aggregate.py && python plot_scaling.py
# 9 airline values x 10 airport values = 90 cells -> --array=0-89
#SBATCH --job-name=wild-sweep
#SBATCH --partition=cpu                  # <-- your CPU partition
#SBATCH --array=0-89
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=28               # threads per cell (many cells run at once)
#SBATCH --mem=120G
#SBATCH --time=06:00:00
#SBATCH --output=sweep_%A_%a.out

set -euo pipefail
# source ~/wildcard-venv/bin/activate            # <-- your env with gurobipy+scipy
export GRB_LICENSE_FILE="${GRB_LICENSE_FILE:-$HOME/gurobi.lic}"

AIRLINES=(2 3 4 5 6 7 8 9 10)
AIRPORTS=(20 40 60 80 100 120 140 160 180 200)
nP=${#AIRPORTS[@]}
i=$SLURM_ARRAY_TASK_ID
A=${AIRLINES[$((i / nP))]}
P=${AIRPORTS[$((i % nP))]}

echo "cell $i -> airlines=$A airports=$P"
python sweep_one.py --scope star --airlines "$A" --airports "$P" \
    --time-limit 18000 --threads "${SLURM_CPUS_PER_TASK}" --outdir results
