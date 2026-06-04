#!/usr/bin/env python3
"""Convert OpenFlights routes into a Wildcard-Connectivity edge list.

Model: vertices = airports, colors = airlines, edge (u,v,airline) = that airline
flies u<->v. A 'wildcard' is a universal/open route every carrier may use; the
wildcard number is the minimum number of such routes so that EACH major carrier
can reach EVERY hub in the core network.

Default scope: US domestic, top-6 carriers, top hub airports, largest connected
component (so the instance is feasible). Tune the constants below.
"""
import csv
import sys
from collections import Counter, defaultdict

COUNTRY      = "United States"
N_AIRLINES   = 5        # number of carriers (colors)
N_AIRPORTS   = 50       # keep this many busiest airports
OUT          = "openflights_us.edges"


def load_airport_country(path):
    iata_country = {}
    with open(path, encoding="utf-8") as f:
        for row in csv.reader(f):
            if len(row) < 5:
                continue
            iata, country = row[4], row[3]
            if iata and iata != "\\N" and len(iata) == 3:
                iata_country[iata] = country
    return iata_country


def airline_names(path):
    names = {}
    with open(path, encoding="utf-8") as f:
        for row in csv.reader(f):
            if len(row) < 8:
                continue
            iata, name = row[3], row[1]
            if iata and iata != "\\N":
                names.setdefault(iata, name)
    return names


def load_routes(path, in_country):
    routes = []
    with open(path, encoding="utf-8") as f:
        for row in csv.reader(f):
            if len(row) < 9:
                continue
            airline, src, dst, codeshare, stops = row[0], row[2], row[4], row[6], row[7]
            if airline in ("", "\\N") or codeshare == "Y" or stops != "0":
                continue
            if src in in_country and dst in in_country and src != dst:
                routes.append((airline, src, dst))
    return routes


def main():
    iata_country = load_airport_country("airports.dat")
    names = airline_names("airlines.dat")
    in_country = {a for a, c in iata_country.items() if c == COUNTRY}
    routes = load_routes("routes.dat", in_country)
    print(f"{len(routes)} direct operated routes within {COUNTRY}")

    top_airlines = [a for a, _ in Counter(r[0] for r in routes).most_common(N_AIRLINES)]
    routes = [r for r in routes if r[0] in top_airlines]

    deg = Counter()
    for _, s, d in routes:
        deg[s] += 1
        deg[d] += 1
    top_airports = {a for a, _ in deg.most_common(N_AIRPORTS)}
    routes = [r for r in routes if r[1] in top_airports and r[2] in top_airports]

    # largest connected component of the union graph -> feasible vertex set
    adj = defaultdict(set)
    for _, s, d in routes:
        adj[s].add(d)
        adj[d].add(s)
    seen, comps = set(), []
    for start in list(adj):
        if start in seen:
            continue
        stack, comp = [start], []
        seen.add(start)
        while stack:
            u = stack.pop()
            comp.append(u)
            for w in adj[u]:
                if w not in seen:
                    seen.add(w)
                    stack.append(w)
        comps.append(comp)
    core = set(max(comps, key=len))
    routes = [r for r in routes if r[1] in core and r[2] in core]

    # dedup undirected per airline
    edges = set()
    for a, s, d in routes:
        u, v = (s, d) if s < d else (d, s)
        edges.add((u, v, a))

    with open(OUT, "w") as f:
        f.write("# OpenFlights US-domestic: airport airport airline\n")
        for u, v, a in sorted(edges):
            f.write(f"{u} {v} {a}\n")

    per_color = Counter(a for _, _, a in edges)
    print(f"\nWrote {OUT}")
    print(f"  airports (vertices): {len(core)}")
    print(f"  routes   (edges)   : {len(edges)}")
    print(f"  carriers (colors)  : {len(per_color)}")
    for a, n in per_color.most_common():
        print(f"    {a}  {names.get(a, a):<28} {n:>4} routes")


if __name__ == "__main__":
    sys.exit(main())
