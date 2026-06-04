#!/usr/bin/env python3
"""Parameterized OpenFlights instance builder for the Wildcard Connectivity Problem.

Scopes:
  us    -- US-domestic, colors = busiest carriers
  star  -- Star Alliance worldwide, colors = busiest member carriers

  python airnet.py --scope star --airlines 5 --airports 80 --out star.edges
"""
import argparse
import csv
from collections import Counter, defaultdict

STAR_ALLIANCE = {
    "A3", "AC", "CA", "AI", "NZ", "NH", "OZ", "OS", "AV", "SN", "CM", "OU",
    "MS", "ET", "BR", "LO", "LH", "SK", "ZH", "SQ", "SA", "LX", "TP", "TG",
    "TK", "UA",
}
ONEWORLD = {
    "AA", "BA", "CX", "AY", "IB", "JL", "LA", "MH", "QF", "QR", "RJ", "S7",
    "UL", "AB",
}
SKYTEAM = {
    "SU", "AR", "AM", "UX", "AF", "AZ", "CI", "MU", "CZ", "OK", "DL", "GA",
    "KQ", "KL", "KE", "ME", "SV", "RO", "VN", "MF",
}
ALLIANCES = {"star": STAR_ALLIANCE, "oneworld": ONEWORLD, "skyteam": SKYTEAM}


def airport_meta(data_dir="."):
    meta = {}
    for r in csv.reader(open(f"{data_dir}/airports.dat", encoding="utf-8")):
        if len(r) >= 8 and r[4] and r[4] != "\\N" and len(r[4]) == 3:
            try:
                lat, lon = float(r[6]), float(r[7])
            except ValueError:
                continue
            meta[r[4]] = {"city": r[2], "country": r[3], "lat": lat, "lon": lon}
    return meta


def airline_names(data_dir="."):
    names = {}
    for r in csv.reader(open(f"{data_dir}/airlines.dat", encoding="utf-8")):
        if len(r) >= 8 and r[3] and r[3] != "\\N":
            names.setdefault(r[3], r[1])
    return names


def _routes(scope, meta, data_dir="."):
    out = []
    for r in csv.reader(open(f"{data_dir}/routes.dat", encoding="utf-8")):
        if len(r) < 9:
            continue
        airline, src, dst, codeshare, stops = r[0], r[2], r[4], r[6], r[7]
        if codeshare == "Y" or stops != "0" or src not in meta or dst not in meta or src == dst:
            continue
        if scope in ALLIANCES:
            if airline not in ALLIANCES[scope]:
                continue
        elif scope == "us":
            if not (meta[src]["country"] == "United States"
                    and meta[dst]["country"] == "United States"
                    and airline not in ("", "\\N")):
                continue
        out.append((airline, src, dst))
    return out


def build(scope, n_airlines, n_airports, data_dir="."):
    """Return (edges, vertices, meta, names). edges = sorted [(u, v, airline)]."""
    meta = airport_meta(data_dir)
    routes = _routes(scope, meta, data_dir)

    top = [a for a, _ in Counter(r[0] for r in routes).most_common(n_airlines)]
    routes = [r for r in routes if r[0] in top]

    deg = Counter()
    for _, s, d in routes:
        deg[s] += 1
        deg[d] += 1
    hubs = {a for a, _ in deg.most_common(n_airports)}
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
    core = set(max(comps, key=len)) if comps else set()
    routes = [r for r in routes if r[1] in core and r[2] in core]

    edges = sorted({((s, d) if s < d else (d, s)) + (a,) for a, s, d in routes})
    return edges, core, meta, airline_names(data_dir)


def write_edges(edges, path):
    with open(path, "w") as f:
        f.write("# airport airport airline\n")
        for u, v, a in edges:
            f.write(f"{u} {v} {a}\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", choices=("us", "star", "oneworld", "skyteam"),
                    default="star")
    ap.add_argument("--airlines", type=int, default=5)
    ap.add_argument("--airports", type=int, default=80)
    ap.add_argument("--out", default="instance.edges")
    a = ap.parse_args()
    edges, core, _, _ = build(a.scope, a.airlines, a.airports)
    write_edges(edges, a.out)
    print(f"{a.out}: {len(core)} airports, {len(edges)} routes, "
          f"{len({e[2] for e in edges})} carriers")


if __name__ == "__main__":
    main()
