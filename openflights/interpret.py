#!/usr/bin/env python3
"""Interpret the wildcard solution: city names + how many carriers already fly each."""
import csv
import collections

city = {}
for r in csv.reader(open("airports.dat", encoding="utf-8")):
    if len(r) >= 5 and r[4] and r[4] != "\\N":
        city[r[4]] = r[2]

served = collections.defaultdict(set)
for line in open("openflights_us.edges"):
    if line.startswith("#") or not line.strip():
        continue
    u, v, a = line.split()
    served[frozenset((u, v))].add(a)

print("Universal routes chosen (and how many of the 5 carriers already fly them):")
for line in open("openflights_solution.txt"):
    if line.startswith("#") or not line.strip():
        continue
    u, v, _ = line.split()
    car = sorted(served.get(frozenset((u, v)), set()))
    print(f"  {u}-{v:<4} {city.get(u, u)[:16]:<17}- {city.get(v, v)[:16]:<17}"
          f"  flown by {len(car)}/5  {car}")
