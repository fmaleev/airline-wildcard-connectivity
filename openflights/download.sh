#!/bin/bash
# Fetch the raw OpenFlights data (gitignored). Source: https://openflights.org/data
# Licensed under the Open Database License (ODbL). Run from this openflights/ dir.
set -euo pipefail
base="https://raw.githubusercontent.com/jpatokal/openflights/master/data"
for f in routes.dat airports.dat airlines.dat; do
  curl -sSL "$base/$f" -o "$f" && echo "downloaded $f ($(wc -l < "$f") lines)"
done
