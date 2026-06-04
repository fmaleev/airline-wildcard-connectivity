#!/usr/bin/env python3
"""Why 57? Show how regionally siloed each carrier is over the global hub set."""
import csv
import collections

meta = {}
for r in csv.reader(open("airports.dat", encoding="utf-8")):
    if len(r) >= 5 and r[4] and r[4] != "\\N":
        meta[r[4]] = (r[2], r[3])          # IATA -> (city, country)

# load instance
edges = collections.defaultdict(list)      # color -> list of (u,v)
verts = set()
for line in open("star_world.edges"):
    if line.startswith("#") or not line.strip():
        continue
    u, v, a = line.split()
    edges[a].append((u, v))
    verts.update((u, v))
n = len(verts)


def components(edge_list, nodes):
    parent = {x: x for x in nodes}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for u, v in edge_list:
        parent[find(u)] = find(v)
    return len({find(x) for x in nodes})


print(f"Global hub set: {n} airports\n")
print("Per-carrier reach over the 80 hubs (own routes only):")
for a in sorted(edges):
    touched = {x for e in edges[a] for x in e}
    comps = components(edges[a], verts)        # components incl. unreached hubs
    print(f"  {a}: serves {len(touched):>2}/{n} hubs  ->  {comps} components "
          f"(needs ~{comps - 1} links to self-connect)")

# wildcards by country pair
print("\nThe 57 universal routes, by country pair (top):")
pairs = collections.Counter()
for line in open("star_solution.txt"):
    if line.startswith("#") or not line.strip():
        continue
    u, v, _ = line.split()
    cu = meta.get(u, ("", "?"))[1]
    cv = meta.get(v, ("", "?"))[1]
    pairs[tuple(sorted((cu, cv)))] += 1
for (a, b), c in pairs.most_common(12):
    print(f"  {c:>2}  {a} <-> {b}")
