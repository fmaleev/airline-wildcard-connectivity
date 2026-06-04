#!/usr/bin/env python3
"""Star Alliance worldwide instance for the Wildcard Connectivity Problem.

Vertices = global hub airports, colors = the 5 largest Star Alliance carriers,
edge (u,v,airline) = that carrier flies u<->v. A wildcard is a universal/open
intercontinental route; the wildcard number is the minimum number of such routes
so EACH carrier alone can reach EVERY hub in the global core network.
"""
import csv
from collections import Counter, defaultdict

# Star Alliance members (IATA), ~OpenFlights vintage.
STAR_ALLIANCE = {
    "A3", "AC", "CA", "AI", "NZ", "NH", "OZ", "OS", "AV", "SN", "CM", "OU",
    "MS", "ET", "BR", "LO", "LH", "SK", "ZH", "SQ", "SA", "LX", "TP", "TG",
    "TK", "UA",
}
N_AIRLINES = 5         # 5 biggest Star Alliance carriers (colors)
N_AIRPORTS = 80        # global hubs to keep
OUT = "star_world.edges"


def airport_meta(path):
    meta = {}
    for r in csv.reader(open(path, encoding="utf-8")):
        if len(r) >= 5 and r[4] and r[4] != "\\N" and len(r[4]) == 3:
            meta[r[4]] = (r[2], r[3])      # IATA -> (city, country)
    return meta


def airline_names(path):
    names = {}
    for r in csv.reader(open(path, encoding="utf-8")):
        if len(r) >= 8 and r[3] and r[3] != "\\N":
            names.setdefault(r[3], r[1])
    return names


def main():
    meta = airport_meta("airports.dat")
    names = airline_names("airlines.dat")

    routes = []
    for r in csv.reader(open("routes.dat", encoding="utf-8")):
        if len(r) < 9:
            continue
        airline, src, dst, codeshare, stops = r[0], r[2], r[4], r[6], r[7]
        if airline in STAR_ALLIANCE and codeshare != "Y" and stops == "0" \
                and src in meta and dst in meta and src != dst:
            routes.append((airline, src, dst))
    print(f"{len(routes)} direct operated Star Alliance routes worldwide")

    top = [a for a, _ in Counter(r[0] for r in routes).most_common(N_AIRLINES)]
    routes = [r for r in routes if r[0] in top]

    deg = Counter()
    for _, s, d in routes:
        deg[s] += 1
        deg[d] += 1
    hubs = {a for a, _ in deg.most_common(N_AIRPORTS)}
    routes = [r for r in routes if r[1] in hubs and r[2] in hubs]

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

    edges = {((s, d) if s < d else (d, s)) + (a,) for a, s, d in routes}
    with open(OUT, "w") as f:
        f.write("# Star Alliance worldwide: airport airport airline\n")
        for u, v, a in sorted(edges):
            f.write(f"{u} {v} {a}\n")

    per = Counter(a for _, _, a in edges)
    print(f"\nWrote {OUT}")
    print(f"  airports (vertices): {len(core)}")
    print(f"  routes   (edges)   : {len(edges)}")
    print(f"  carriers (colors)  : {len(per)}")
    for a, n in per.most_common():
        print(f"    {a}  {names.get(a, a):<26} {n:>4} routes")


if __name__ == "__main__":
    main()
