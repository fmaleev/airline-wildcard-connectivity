#!/usr/bin/env python3
"""
Wildcard Connectivity Problem — Exact Branch-and-Cut Solver (real-graph edition)
================================================================================

PROBLEM
-------
Given an undirected, edge-colored graph G = (V, E) with color map c: E -> C, a
*wildcard* is an edge promoted to act as a universal bridge belonging to every
color class at once. For a wildcard set W ⊆ E and each color k define the
augmented color graph  H_k(W) = (V, E_k ∪ W),  E_k = {e : c(e)=k}.
W is feasible iff H_k(W) is connected for every k. We minimize |W|.

Binary model: w_e ∈ {0,1}, w_e = 1 ⟺ e ∈ W, min Σ_e w_e, subject to the
cut-set (moat) inequalities  Σ_{e∈δ(S)} w_e ≥ 1  for every S that is a union of
color-k connected components — separated lazily inside branch-and-cut.

WHAT THIS FILE ADDS over the synthetic benchmark
------------------------------------------------
  • Real graph input: edge-list files with ARBITRARY node/color labels, parallel
    edges, self-loops; transparent relabeling to a contiguous 0..n-1 space and
    back to original labels on output.
  • Exact presolve fixing: every BRIDGE of G is provably a forced wildcard (for
    |C| ≥ 2). We fix w_e = 1 for all bridges (Tarjan, multigraph-safe), which
    shrinks the model and lifts the dual bound immediately.
  • Reuse greedy warm start: O(E·C), guaranteed feasible on any connected G,
    and TIGHT because wildcards are shared across colors (bridges seeded in).
  • Tightened integer separation: all m component cuts + the aggregate spanning
    inequality Σ_inter w ≥ m-1 (strictly stronger than the per-component family).
  • OPTIONAL fractional separation (min-cut on the LP relaxation at MIPNODE) via
    user cuts — the single biggest bound improvement. Off by default; enable for
    medium/hard instances where the gap, not feasibility, is the bottleneck.
  • HPC-aware Gurobi configuration: thread count from the SLURM cpuset, soft
    memory limit, node-file spill to scratch, incumbent checkpointing (SolFiles),
    solve "modes" (prove / balanced / incumbent), and reproducible seeds for a
    parameter portfolio.

USAGE
-----
  # Solve a real graph (lines: "u v color", whitespace- or comma-separated):
  python wildcard_solver.py --input graph.edges --output solution.txt \
      --summary summary.json --time-limit 3600

  # Big EPYC node, balanced mode, fractional cuts at the root, spill to scratch:
  python wildcard_solver.py --input graph.edges --threads 224 \
      --mem-limit-gb 1800 --nodefile-start-gb 400 --nodefile-dir /scratch/$USER \
      --frac-cuts --frac-cut-nodes 1 --mode balanced

  # Synthetic benchmark (memory-efficient generation, no O(n^2) materialization):
  python wildcard_solver.py --synthetic 300 1500 --time-limit 300

NOTE: instances with |E| ≳ 2000 require a FULL Gurobi license (the size-limited
license caps the model at 2000 variables/constraints).
"""

import argparse
import json
import os
import random
import sys
import threading
import time
from collections import defaultdict

# Gurobi is imported lazily so the graph utilities (I/O, bridge presolve,
# warm start, verification, --validate) work with NO Gurobi install/license.
# Only the actual solve path requires gurobipy.
try:
    import gurobipy as gp
    from gurobipy import GRB
except ImportError:                     # pragma: no cover
    gp = None
    GRB = None


def _require_gurobi():
    if gp is None:
        raise SystemExit("gurobipy is required for solving. Install it and "
                         "configure a license (WLS env vars or gurobi.lic).")

COLOR_POOL = ("R", "G", "B", "Y", "O", "P")
INTEGRALITY_TOL = 0.5
FRAC_TOL = 1e-6          # violation tolerance for fractional cuts
POS_TOL = 1e-9           # treat LP value as positive above this


# ── UNION-FIND ────────────────────────────────────────────────────────────────
class DisjointSet:
    """Array-backed union-find (path-halving + union-by-rank). Allocated fresh
    per color, per callback invocation, so it holds no cross-call state and is
    safe under Gurobi's multi-threaded search."""
    __slots__ = ("parent", "rank")

    def __init__(self, n):
        self.parent = list(range(n))
        self.rank = [0] * n

    def find(self, x):
        parent = self.parent
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        rank = self.rank
        if rank[ra] < rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if rank[ra] == rank[rb]:
            rank[ra] += 1
        return True


# ── INSTANCE ──────────────────────────────────────────────────────────────────
class WildcardInstance:
    """Canonical instance data, fully decoupled from any module global.

    Parallel arrays indexed by edge id i:
        edge_pairs[i]    = (u, v)   endpoints in 0..num_vertices-1
        color_of_edge[i] = k        dense color id
    label_of[v] maps the internal id back to the original (input) vertex label.
    """

    def __init__(self, edge_pairs, edge_color, num_vertices, label_of=None, colors=None):
        self.edge_pairs = edge_pairs
        self.num_edges = len(edge_pairs)
        self.num_vertices = num_vertices
        self.label_of = label_of if label_of is not None else list(range(num_vertices))

        # `colors` lets a sub-instance carry the FULL color set even when some
        # color is absent from its edges (that color then forces a spanning tree
        # of wildcards inside the block — required for an exact decomposition).
        self.colors = sorted(set(edge_color)) if colors is None else list(colors)
        self.num_colors = len(self.colors)
        cid = {c: k for k, c in enumerate(self.colors)}
        self.color_of_edge = [cid[c] for c in edge_color]

        self.edges_by_color = [[] for _ in self.colors]
        for i, k in enumerate(self.color_of_edge):
            self.edges_by_color[k].append(i)

        # adjacency with edge ids (needed for multigraph-safe bridge finding)
        adj = [[] for _ in range(num_vertices)]
        for i, (u, v) in enumerate(edge_pairs):
            adj[u].append((v, i))
            adj[v].append((u, i))
        self.adjacency = adj

        # immutable per-color component templates (color edges only)
        self.comp_label = []
        self.num_comps = []
        for k in range(self.num_colors):
            label, count = self._color_components(k)
            self.comp_label.append(label)
            self.num_comps.append(count)

    def _color_components(self, k):
        n = self.num_vertices
        dsu = DisjointSet(n)
        ep = self.edge_pairs
        for i in self.edges_by_color[k]:
            u, v = ep[i]
            dsu.union(u, v)
        dense, label, count = {}, [0] * n, 0
        for v in range(n):
            r = dsu.find(v)
            d = dense.get(r)
            if d is None:
                d = count
                dense[r] = count
                count += 1
            label[v] = d
        return label, count


# ── INPUT ─────────────────────────────────────────────────────────────────────
def read_edge_list(path, delimiter=None, comment="#", header=False):
    """Parse 'u v color' rows (arbitrary tokens). Returns list of (u, v, color)."""
    raw = []
    first_data = True
    with open(path) as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith(comment):
                continue
            if header and first_data:
                first_data = False
                continue
            first_data = False
            parts = line.split(delimiter) if delimiter else line.split()
            if len(parts) < 3:
                raise ValueError(
                    f"{path}:{lineno}: expected 'u v color', got {line!r}")
            raw.append((parts[0], parts[1], parts[2]))
    if not raw:
        raise ValueError(f"{path}: no edges parsed")
    return raw


def build_instance_from_raw(raw, drop_selfloops=True):
    """Relabel arbitrary vertex labels to 0..n-1; keep parallel colored edges."""
    label_to_id = {}

    def gid(x):
        i = label_to_id.get(x)
        if i is None:
            i = len(label_to_id)
            label_to_id[x] = i
        return i

    edge_pairs, edge_color, skipped_self = [], [], 0
    for u, v, c in raw:
        ui, vi = gid(u), gid(v)
        if ui == vi:
            skipped_self += 1
            if drop_selfloops:
                continue
        edge_pairs.append((ui, vi))
        edge_color.append(c)

    label_of = [None] * len(label_to_id)
    for lab, i in label_to_id.items():
        label_of[i] = lab
    inst = WildcardInstance(edge_pairs, edge_color, len(label_to_id), label_of)
    return inst, skipped_self


def generate_synthetic(n, m, colors, seed):
    """Memory-efficient G(n, m): generate edges directly, never materialize the
    O(n^2) candidate set."""
    rng = random.Random(seed)
    max_edges = n * (n - 1) // 2
    if m > max_edges:
        raise ValueError(f"--synthetic asks for {m} edges; max is {max_edges} for n={n}")
    seen, edge_pairs = set(), []
    while len(edge_pairs) < m:
        u, v = rng.randrange(n), rng.randrange(n)
        if u == v:
            continue
        if u > v:
            u, v = v, u
        if (u, v) not in seen:
            seen.add((u, v))
            edge_pairs.append((u, v))
    edge_color = [rng.choice(colors) for _ in range(m)]
    return WildcardInstance(edge_pairs, edge_color, n, list(range(n)))


# ── LICENSING ─────────────────────────────────────────────────────────────────
def make_env(args, quiet=False):
    """Create a Gurobi Env. WLS credentials are read ONLY from environment
    variables (WLSACCESSID / WLSSECRET / LICENSEID) — never hardcoded here. A
    local gurobi.lic pointed to by GRB_LICENSE_FILE also works without --wls."""
    _require_gurobi()
    accessid = os.environ.get("WLSACCESSID")
    secret = os.environ.get("WLSSECRET")
    licenseid = os.environ.get("LICENSEID")
    use_wls = args.wls or all((accessid, secret, licenseid))
    env = gp.Env(empty=True)
    if use_wls:
        missing = [name for name, val in
                   (("WLSACCESSID", accessid), ("WLSSECRET", secret),
                    ("LICENSEID", licenseid)) if not val]
        if missing:
            raise SystemExit("WLS requested but missing env vars: " + ", ".join(missing))
        env.setParam("WLSACCESSID", accessid)
        env.setParam("WLSSECRET", secret)
        env.setParam("LICENSEID", int(licenseid))
        if not quiet:
            print(f"[info] Gurobi WLS license {licenseid} (accessid …{accessid[-4:]})")
    env.setParam("OutputFlag", 0 if quiet else 1)
    env.start()
    return env


def parse_solution_file(path, inst):
    """Read a 'u v color' solution (original labels) into a set of edge ids.
    Robust to reruns: matches on labels, not internal ids. Returns (ids, unmatched)."""
    label_to_id = {lab: i for i, lab in enumerate(inst.label_of)}
    color_to_k = {c: k for k, c in enumerate(inst.colors)}
    lut = defaultdict(list)
    for i, (u, v) in enumerate(inst.edge_pairs):
        a, b = (u, v) if u < v else (v, u)
        lut[(a, b, inst.color_of_edge[i])].append(i)
    chosen, unmatched = set(), 0
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 3:
                continue
            ul, vl, cl = parts[0], parts[1], parts[2]
            if ul not in label_to_id or vl not in label_to_id or cl not in color_to_k:
                unmatched += 1
                continue
            u, v = label_to_id[ul], label_to_id[vl]
            a, b = (u, v) if u < v else (v, u)
            cand = [i for i in lut[(a, b, color_to_k[cl])] if i not in chosen]
            if cand:
                chosen.add(cand[0])
            else:
                unmatched += 1
    return chosen, unmatched


# ── FEASIBILITY ───────────────────────────────────────────────────────────────
def base_graph_connected(inst):
    """Feasible ⟺ G connected (W = E gives H_k = G for every k)."""
    dsu = DisjointSet(inst.num_vertices)
    comps = inst.num_vertices
    for u, v in inst.edge_pairs:
        if dsu.union(u, v):
            comps -= 1
    return comps == 1


# ── PRESOLVE: forced wildcards = bridges of G ─────────────────────────────────
def find_bridges(inst):
    """Iterative, multigraph-safe Tarjan bridge finder.

    Every bridge is a FORCED wildcard when |C| ≥ 2: if e is the unique edge of a
    cut δ(A), then for any color k ≠ c(e) no color-k edge crosses δ(A), so the
    moat inequality reduces to w_e ≥ 1. Hence e ∈ W in every feasible solution.
    """
    n = inst.num_vertices
    adj = inst.adjacency
    disc = [-1] * n
    low = [0] * n
    bridges = set()
    timer = 0
    for start in range(n):
        if disc[start] != -1:
            continue
        disc[start] = low[start] = timer
        timer += 1
        stack = [(start, -1, iter(adj[start]))]   # (node, in_edge_id, nbr-iter)
        while stack:
            node, in_eid, it = stack[-1]
            pushed = False
            for nbr, eid in it:
                if eid == in_eid:        # never return along the same edge id
                    continue              # (distinct parallel edges have distinct ids)
                if disc[nbr] == -1:
                    disc[nbr] = low[nbr] = timer
                    timer += 1
                    stack.append((nbr, eid, iter(adj[nbr])))
                    pushed = True
                    break
                else:
                    if disc[nbr] < low[node]:
                        low[node] = disc[nbr]
            if not pushed:
                stack.pop()
                if stack:
                    parent = stack[-1][0]
                    if low[node] < low[parent]:
                        low[parent] = low[node]
                    if low[node] > disc[parent]:
                        bridges.add(in_eid)
    return bridges


# ── EXACT DECOMPOSITION ALONG BRIDGES ─────────────────────────────────────────
def two_edge_connected_blocks(inst, bridges):
    """Partition V into 2-edge-connected components by unioning over every
    NON-bridge edge. Returns a list of vertex-id lists (the blocks)."""
    dsu = DisjointSet(inst.num_vertices)
    for i, (u, v) in enumerate(inst.edge_pairs):
        if i not in bridges:
            dsu.union(u, v)
    groups = defaultdict(list)
    for v in range(inst.num_vertices):
        groups[dsu.find(v)].append(v)
    return list(groups.values())


def build_subinstance(inst, block_vertices, all_colors):
    """Build the sub-problem for one block. Internal (non-bridge) edges only;
    carries the FULL color set. Returns (sub_instance, orig_edge_ids) where
    orig_edge_ids[sub_i] is the edge id of sub-edge sub_i in `inst`."""
    remap = {v: j for j, v in enumerate(block_vertices)}
    in_block = remap.__contains__
    sub_pairs, sub_colors, orig_ids = [], [], []
    for i, (u, v) in enumerate(inst.edge_pairs):
        if in_block(u) and in_block(v):
            sub_pairs.append((remap[u], remap[v]))
            sub_colors.append(inst.colors[inst.color_of_edge[i]])
            orig_ids.append(i)
    label_of = [inst.label_of[v] for v in block_vertices]
    sub = WildcardInstance(sub_pairs, sub_colors, len(block_vertices),
                           label_of=label_of, colors=all_colors)
    return sub, orig_ids


def eliminate_redundant(inst, chosen, keep=frozenset()):
    """Greedily drop any wildcard whose removal keeps every color connected,
    producing a (locally) minimal feasible set. `keep` edges are never dropped.
    Applied to a warm start this strictly tightens the initial incumbent."""
    chosen = set(chosen)
    for e in list(chosen):
        if e in keep:
            continue
        chosen.discard(e)
        if not verify_solution(inst, chosen):
            chosen.add(e)                       # was load-bearing — restore
    return chosen


def round_lp_to_feasible(inst, rel, threshold):
    """Round an LP relaxation `rel` (one value per edge) to a FEASIBLE wildcard
    set: seed with edges above `threshold`, then complete each color preferring
    high-value edges. Guaranteed feasible on a connected graph. Used as the
    in-tree primal heuristic (and unit-testable without a solver)."""
    ep = inst.edge_pairs
    chosen = {i for i in range(inst.num_edges) if rel[i] > threshold}
    order = sorted(range(inst.num_edges), key=lambda i: -rel[i])   # prefer high LP value
    for k in sorted(range(inst.num_colors), key=lambda c: -inst.num_comps[c]):
        dsu = DisjointSet(inst.num_vertices)
        rem = inst.num_vertices
        for i in inst.edges_by_color[k]:
            u, v = ep[i]
            if dsu.union(u, v):
                rem -= 1
        for i in chosen:
            u, v = ep[i]
            if dsu.union(u, v):
                rem -= 1
        if rem > 1:
            for i in order:
                if i in chosen:
                    continue
                u, v = ep[i]
                if dsu.union(u, v):
                    chosen.add(i)
                    rem -= 1
                    if rem == 1:
                        break
    return chosen


def biconnected_blocks(inst):
    """Hopcroft–Tarjan biconnected components (multigraph-safe), iterative.

    The problem decomposes at *articulation vertices*, not just bridges: any path
    between the two sides of a cut-vertex must pass through it, so each color is
    connected iff every biconnected block is internally connected. Blocks
    partition the EDGES (an articulation vertex is shared across its blocks), so a
    finer — hence cheaper — exact split than 2-edge-connected components.

    Returns a list of blocks, each a list of edge ids. A 1-edge block is exactly
    a bridge.
    """
    n = inst.num_vertices
    adj = inst.adjacency
    disc = [-1] * n
    low = [0] * n
    timer = 0
    blocks = []
    edge_stack = []
    for root in range(n):
        if disc[root] != -1:
            continue
        disc[root] = low[root] = timer
        timer += 1
        stack = [(root, -1, iter(adj[root]))]
        while stack:
            node, in_eid, it = stack[-1]
            advanced = False
            for nbr, eid in it:
                if eid == in_eid:                 # never re-traverse the entry edge
                    continue
                if disc[nbr] == -1:               # tree edge
                    edge_stack.append(eid)
                    disc[nbr] = low[nbr] = timer
                    timer += 1
                    stack.append((nbr, eid, iter(adj[nbr])))
                    advanced = True
                    break
                elif disc[nbr] < disc[node]:      # back edge to an ancestor
                    edge_stack.append(eid)
                    if disc[nbr] < low[node]:
                        low[node] = disc[nbr]
                # disc[nbr] > disc[node]: pushed already from the deeper side -> skip
            if not advanced:
                stack.pop()
                if stack:
                    parent = stack[-1][0]
                    if low[node] < low[parent]:
                        low[parent] = low[node]
                    if low[node] >= disc[parent]:     # parent is articulation/root
                        comp = []
                        while True:
                            e = edge_stack.pop()
                            comp.append(e)
                            if e == in_eid:           # the tree edge (parent, node)
                                break
                        blocks.append(comp)
    return blocks


def build_subinstance_from_edges(inst, edge_ids, all_colors):
    """Sub-problem for one biconnected block, given its EDGE ids. Returns
    (sub_instance, orig_edge_ids) with orig_edge_ids[sub_i] = the id in `inst`."""
    verts = sorted({v for i in edge_ids for v in inst.edge_pairs[i]})
    remap = {v: j for j, v in enumerate(verts)}
    sub_pairs, sub_colors = [], []
    for i in edge_ids:
        u, v = inst.edge_pairs[i]
        sub_pairs.append((remap[u], remap[v]))
        sub_colors.append(inst.colors[inst.color_of_edge[i]])
    label_of = [inst.label_of[v] for v in verts]
    sub = WildcardInstance(sub_pairs, sub_colors, len(verts),
                           label_of=label_of, colors=all_colors)
    return sub, list(edge_ids)


def _block_worker(payload):
    """Top-level (picklable) worker: solve one block in its own Gurobi env."""
    sub, args, idx, budget, threads = payload
    env = make_env(args, quiet=True)
    try:
        warm = compute_warm_start(sub, args, set())
        return solve_instance(sub, args, env, set(), warm, label=f"block{idx}",
                              time_budget=budget, quiet=True, threads_override=threads)
    finally:
        env.dispose()


def solve_blocks_parallel(subs, args, n_jobs, deadline):
    """Solve independent blocks concurrently in separate processes. Each worker
    holds its own Gurobi env (one license session) and gets an even thread share.
    NOTE: n_jobs concurrent envs require that many WLS sessions on your license."""
    from concurrent.futures import ProcessPoolExecutor
    total = args.threads if (args.threads and args.threads > 0) else (os.cpu_count() or n_jobs)
    per = max(1, total // n_jobs)
    budget = None if deadline is None else max(1.0, deadline - time.time())
    payloads = [(sub, args, idx, budget, per) for idx, (sub, _) in enumerate(subs)]
    with ProcessPoolExecutor(max_workers=n_jobs) as ex:
        return list(ex.map(_block_worker, payloads))


# ── WARM START: reuse greedy (shares wildcards across colors) ─────────────────
def greedy_warm_start(inst, forced):
    """O((E + |W|)·C); feasible on any connected G; tight via cross-color reuse.
    Bridges (forced) are seeded so every later color inherits them for free."""
    n, ep, ncol = inst.num_vertices, inst.edge_pairs, inst.num_colors
    chosen = set(forced)
    # hardest colors first so easy ones inherit their bridges
    for k in sorted(range(ncol), key=lambda c: -inst.num_comps[c]):
        dsu, remaining = DisjointSet(n), n
        for i in inst.edges_by_color[k]:           # (a) color-k edges
            u, v = ep[i]
            if dsu.union(u, v):
                remaining -= 1
        for i in chosen:                            # (b) reuse every chosen wildcard
            u, v = ep[i]
            if dsu.union(u, v):
                remaining -= 1
        if remaining > 1:                           # (c) add fresh bridges if needed
            for i in range(inst.num_edges):
                if i in chosen:
                    continue
                u, v = ep[i]
                if dsu.union(u, v):
                    chosen.add(i)
                    remaining -= 1
                    if remaining == 1:
                        break
    return chosen


# ── SEPARATION (lazy integer cuts + optional fractional user cuts) ────────────
class Separator:
    def __init__(self, inst, wild_vars, use_aggregate, use_percomp, frac_cfg,
                 heur_cfg=None):
        self.inst = inst
        self.wv = wild_vars
        self.use_aggregate = use_aggregate
        self.use_percomp = use_percomp
        self.cut_count = 0
        self.frac_cut_count = 0
        self.heur_count = 0
        self._lock = threading.Lock()

        heur_cfg = heur_cfg or {"enabled": False}
        self.heur_enabled = heur_cfg.get("enabled", False)
        self.heur_nodes = heur_cfg.get("nodes", 0)
        self.heur_threshold = heur_cfg.get("threshold", 0.5)
        self.heur_stride = max(1, heur_cfg.get("stride", 20))   # run ~nodes/stride times
        self._next_heur = 0

        self.frac_enabled = frac_cfg["enabled"]
        self.frac_nodes = frac_cfg["nodes"]
        self.frac_max_super = frac_cfg["max_super"]
        self.frac_max_cuts = frac_cfg["max_cuts"]
        self._nx = None
        self._scipy = False
        if self.frac_enabled:
            backend = frac_cfg.get("backend", "auto")
            if backend in ("auto", "scipy"):
                try:
                    import numpy, scipy.sparse, scipy.sparse.csgraph  # noqa: F401
                    self._scipy = True
                except ImportError:
                    if backend == "scipy":
                        print("[warn] scipy unavailable; trying networkx", file=sys.stderr)
            if not self._scipy:
                try:
                    import networkx as nx
                    self._nx = nx
                except ImportError:
                    print("[warn] neither scipy nor networkx found; "
                          "fractional cuts disabled", file=sys.stderr)
                    self.frac_enabled = False
            if self.frac_enabled:
                print(f"[info] fractional cuts via "
                      f"{'scipy' if self._scipy else 'networkx'} max-flow")

    def __call__(self, model, where):
        if where == GRB.Callback.MIPSOL:
            self._separate_integer(model)
        elif where == GRB.Callback.MIPNODE:
            if model.cbGet(GRB.Callback.MIPNODE_STATUS) != GRB.OPTIMAL:
                return
            nodecnt = model.cbGet(GRB.Callback.MIPNODE_NODCNT)
            rel = None
            if self.frac_enabled and nodecnt <= self.frac_nodes:
                rel = model.cbGetNodeRel(self.wv)
                self._separate_fractional(model, rel)
            if (self.heur_enabled and nodecnt <= self.heur_nodes
                    and nodecnt >= self._next_heur):
                if rel is None:
                    rel = model.cbGetNodeRel(self.wv)
                self._run_heuristic(model, rel)
                self._next_heur = nodecnt + self.heur_stride   # throttle (avoid per-node cost)

    # -- in-tree primal heuristic: round the LP and inject a feasible incumbent --
    def _run_heuristic(self, model, rel):
        W = round_lp_to_feasible(self.inst, rel, self.heur_threshold)
        W = eliminate_redundant(self.inst, W)        # minimal -> tighter incumbent
        vals = [1.0 if i in W else 0.0 for i in range(self.inst.num_edges)]
        model.cbSetSolution(self.wv, vals)
        model.cbUseSolution()
        with self._lock:
            self.heur_count += 1

    # -- integer incumbents: lazy constraints (REQUIRED for correctness) --------
    def _separate_integer(self, model):
        inst, wv = self.inst, self.wv
        vals = model.cbGetSolution(wv)
        active_pairs = [inst.edge_pairs[i]
                        for i, val in enumerate(vals) if val > INTEGRALITY_TOL]
        ep, num_edges = inst.edge_pairs, inst.num_edges
        added = 0
        for k in range(inst.num_colors):
            label = inst.comp_label[k]
            m = inst.num_comps[k]
            dsu = DisjointSet(m)                       # DSU over color components
            for u, v in active_pairs:
                if dsu.union(label[u], label[v]):
                    m -= 1
            if m == 1:
                continue
            find = dsu.find
            inter, boundary = [], {}
            for i in range(num_edges):
                u, v = ep[i]
                ru, rv = find(label[u]), find(label[v])
                if ru != rv:                           # active wildcards auto-excluded
                    inter.append(i)
                    boundary.setdefault(ru, []).append(i)
                    boundary.setdefault(rv, []).append(i)
            if m == 2:
                model.cbLazy(gp.quicksum(wv[i] for i in inter) >= 1)
                added += 1
            else:
                emitted = False
                if self.use_aggregate:
                    model.cbLazy(gp.quicksum(wv[i] for i in inter) >= m - 1)
                    added += 1
                    emitted = True
                if self.use_percomp or not emitted:
                    for elist in boundary.values():
                        model.cbLazy(gp.quicksum(wv[i] for i in elist) >= 1)
                        added += 1
        if added:
            with self._lock:
                self.cut_count += added

    # -- fractional nodes: connectivity cuts via min-cut (OPTIONAL tightening) --
    # Every cut respects supernode boundaries, so S is always a union of color
    # components -> the inequality is ALWAYS valid, regardless of max-flow backend.
    def _separate_fractional(self, model, rel):
        inst, ep = self.inst, self.inst.edge_pairs
        added = 0
        for k in range(inst.num_colors):
            if added >= self.frac_max_cuts:
                break
            label = inst.comp_label[k]
            nsuper = inst.num_comps[k]
            if nsuper < 2 or nsuper > self.frac_max_super:
                continue
            cap = defaultdict(float)
            for i in range(inst.num_edges):
                su, sv = label[ep[i][0]], label[ep[i][1]]
                if su == sv:
                    continue
                w = rel[i]
                if w > POS_TOL:
                    cap[(su, sv) if su < sv else (sv, su)] += w
            budget = self.frac_max_cuts - added
            cut_sets = (self._mincut_scipy(cap, nsuper, budget) if self._scipy
                        else self._mincut_networkx(cap, nsuper, budget))
            for Sset in cut_sets:
                if self._emit_cut(model, Sset, label):
                    added += 1
                    if added >= self.frac_max_cuts:
                        break
        if added:
            with self._lock:
                self.frac_cut_count += added

    def _emit_cut(self, model, Sset, label):
        inst, ep = self.inst, self.inst.edge_pairs
        in_S = [label[v] in Sset for v in range(inst.num_vertices)]
        expr = gp.LinExpr()
        cross = 0
        for i in range(inst.num_edges):
            u, v = ep[i]
            if in_S[u] != in_S[v]:                  # full structural δ(S)
                expr.addTerms(1.0, self.wv[i])
                cross += 1
        if cross:
            model.cbCut(expr >= 1)
            return True
        return False

    def _mincut_networkx(self, cap, nsuper, budget):
        """Gomory–Hu separation: all globally-minimal cuts in one tree
        (nsuper-1 max-flows), strictly better cut quality than root-based."""
        nx = self._nx
        G = nx.Graph()
        G.add_nodes_from(range(nsuper))
        for (a, b), w in cap.items():
            G.add_edge(a, b, capacity=w)
        out = []
        # disconnected supernodes => value-0 cuts (strongly violated)
        comps = list(nx.connected_components(G))
        if len(comps) > 1:
            for comp in comps:
                if len(out) >= budget:
                    break
                out.append(set(comp))
            return out
        try:
            tree = nx.gomory_hu_tree(G, capacity="capacity")
        except Exception:
            return out
        for a, b, data in list(tree.edges(data=True)):
            if len(out) >= budget:
                break
            if data.get("weight", 0.0) < 1.0 - FRAC_TOL:
                tree.remove_edge(a, b)                # split the tree -> one cut side
                side = set(nx.node_connected_component(tree, a))
                tree.add_edge(a, b, **data)
                out.append(side)
        return out

    def _mincut_scipy(self, cap, nsuper, budget):
        import numpy as np
        from scipy.sparse import csr_matrix
        from scipy.sparse.csgraph import maximum_flow
        SCALE = 10 ** 6
        rows, cols, data = [], [], []
        for (a, b), w in cap.items():
            ic = int(w * SCALE)
            if ic <= 0:
                continue
            rows += [a, b]
            cols += [b, a]
            data += [ic, ic]
        if data:
            graph = csr_matrix((np.array(data, dtype=np.int64),
                                (np.array(rows), np.array(cols))),
                               shape=(nsuper, nsuper))
        else:
            graph = csr_matrix((nsuper, nsuper), dtype=np.int64)
        out = []
        for t in range(1, nsuper):
            if len(out) >= budget:
                break
            try:
                res = maximum_flow(graph, 0, t)
            except Exception:
                continue
            if res.flow_value < SCALE:              # min-cut value < 1
                out.append(self._residual_reachable(graph, res.flow))
        return out

    @staticmethod
    def _residual_reachable(graph, flow):
        residual = graph - flow                     # source side of the min cut
        residual.eliminate_zeros()
        indptr, indices, data = residual.indptr, residual.indices, residual.data
        n = graph.shape[0]
        seen = bytearray(n)
        seen[0] = 1
        stack = [0]
        while stack:
            u = stack.pop()
            for idx in range(indptr[u], indptr[u + 1]):
                if data[idx] > 0 and not seen[indices[idx]]:
                    seen[indices[idx]] = 1
                    stack.append(indices[idx])
        return {i for i in range(n) if seen[i]}


# ── VERIFICATION ──────────────────────────────────────────────────────────────
def verify_solution(inst, chosen):
    ep = inst.edge_pairs
    chosen = set(chosen)
    for k in range(inst.num_colors):
        d = DisjointSet(inst.num_vertices)
        comps = inst.num_vertices
        for i in inst.edges_by_color[k]:
            u, v = ep[i]
            if d.union(u, v):
                comps -= 1
        for i in chosen:
            u, v = ep[i]
            if d.union(u, v):
                comps -= 1
        if comps != 1:
            return False
    return True


# ── GUROBI CONFIG ─────────────────────────────────────────────────────────────
def configure_gurobi(model, args, frac_enabled):
    p = model.Params
    p.LazyConstraints = 1
    if frac_enabled:
        p.PreCrush = 1                       # let user cuts survive presolve
    p.Threads = args.threads
    p.Seed = args.seed
    if args.time_limit:
        p.TimeLimit = args.time_limit
    if args.mem_limit_gb:
        p.SoftMemLimit = args.mem_limit_gb   # graceful stop, returns best incumbent
    if args.nodefile_start_gb is not None:
        p.NodefileStart = args.nodefile_start_gb
    if args.nodefile_dir:
        p.NodefileDir = args.nodefile_dir
    if args.log_file:
        p.LogFile = args.log_file
    if args.sol_files:
        p.SolFiles = args.sol_files          # checkpoint every new incumbent
    if args.cuts is not None:
        p.Cuts = args.cuts

    mode = args.mode
    if mode == "prove":
        p.MIPFocus = 2                       # push the dual bound (prove optimality)
    elif mode == "incumbent":
        p.MIPFocus = 1                       # find good solutions fast
        p.Heuristics = 0.2
    else:                                    # balanced
        p.MIPFocus = 0

    for kv in args.gurobi_param or []:
        name, _, value = kv.partition("=")
        try:
            value = int(value)
        except ValueError:
            try:
                value = float(value)
            except ValueError:
                pass
        model.setParam(name, value)


# ── OUTPUT ────────────────────────────────────────────────────────────────────
def write_solution(path, inst, chosen):
    with open(path, "w") as f:
        f.write("# wildcard edges (original labels): u v color\n")
        for i in sorted(chosen):
            u, v = inst.edge_pairs[i]
            f.write(f"{inst.label_of[u]} {inst.label_of[v]} "
                    f"{inst.colors[inst.color_of_edge[i]]}\n")


def write_summary(path, payload):
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)


# ── DRIVER ────────────────────────────────────────────────────────────────────
def parse_args(argv):
    try:
        default_threads = len(os.sched_getaffinity(0))   # respects SLURM cpuset
    except AttributeError:
        default_threads = os.cpu_count() or 0

    ap = argparse.ArgumentParser(description="Exact Wildcard Connectivity solver.")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--input", help="edge-list file: 'u v color' per line")
    src.add_argument("--synthetic", nargs=2, type=int, metavar=("N", "M"),
                     help="generate a random G(N, M) instead of reading a file")

    ap.add_argument("--delimiter", default=None, help="field delimiter (default: whitespace)")
    ap.add_argument("--header", action="store_true", help="skip the first data row")
    ap.add_argument("--output", default="solution.txt", help="where to write chosen wildcards")
    ap.add_argument("--summary", default=None, help="optional JSON metrics file")

    ap.add_argument("--time-limit", type=float, default=None, help="seconds")
    ap.add_argument("--threads", type=int, default=default_threads,
                    help=f"Gurobi threads (default: detected {default_threads})")
    ap.add_argument("--mem-limit-gb", type=float, default=None,
                    help="SoftMemLimit (GB) — graceful stop before OOM")
    ap.add_argument("--nodefile-start-gb", type=float, default=None,
                    help="spill the B&B tree to disk above this many GB of RAM")
    ap.add_argument("--nodefile-dir", default=None, help="scratch dir for node files")
    ap.add_argument("--log-file", default=None, help="Gurobi log file")
    ap.add_argument("--sol-files", default=None,
                    help="prefix: write every improved incumbent to <prefix>_N.sol")
    ap.add_argument("--seed", type=int, default=0, help="Gurobi seed (vary for a portfolio)")
    ap.add_argument("--mode", choices=("prove", "balanced", "incumbent"),
                    default="balanced", help="prove optimality / balance / chase incumbents")
    ap.add_argument("--cuts", type=int, default=None, help="Gurobi Cuts level (e.g. 2)")
    ap.add_argument("--gurobi-param", action="append", default=None, metavar="NAME=VALUE",
                    help="extra Gurobi param (repeatable)")

    ap.add_argument("--no-decompose", dest="decompose", action="store_false",
                    help="disable exact biconnected decomposition (solve as a single MIP)")
    ap.add_argument("--block-jobs", type=int, default=1,
                    help="solve independent blocks in this many parallel processes "
                         "(each needs its own license session; threads are split)")
    ap.add_argument("--no-fix-bridges", dest="fix_bridges", action="store_false",
                    help="disable forced-wildcard (bridge) fixing")
    ap.add_argument("--no-warm-start", dest="warm_start", action="store_false",
                    help="disable the greedy MIP start")
    ap.add_argument("--no-aggregate-cut", dest="aggregate", action="store_false")
    ap.add_argument("--no-percomp-cut", dest="percomp", action="store_false")

    ap.add_argument("--wls", action="store_true",
                    help="force Gurobi WLS license from WLSACCESSID/WLSSECRET/LICENSEID env vars")
    ap.add_argument("--validate", metavar="SOLUTION",
                    help="check a solution file against --input and exit (no solve)")
    ap.add_argument("--start-from", metavar="SOLUTION",
                    help="seed the MIP start from a previous solution file (resume)")
    ap.add_argument("--maxflow", choices=("auto", "scipy", "networkx"), default="auto",
                    help="max-flow backend for fractional cuts (default: scipy if available)")

    ap.add_argument("--frac-cuts", action="store_true",
                    help="enable fractional min-cut user cuts (needs scipy or networkx)")
    ap.add_argument("--frac-cut-nodes", type=int, default=1,
                    help="separate fractionally only while node count <= this (default root-ish)")
    ap.add_argument("--frac-max-supernodes", type=int, default=800,
                    help="skip fractional separation for colors with more components")
    ap.add_argument("--frac-max-cuts", type=int, default=40,
                    help="max fractional cuts added per callback")

    ap.add_argument("--heuristic", action="store_true",
                    help="in-tree rounding heuristic: round the LP relaxation to a "
                         "feasible incumbent and inject it (cbSetSolution)")
    ap.add_argument("--heur-nodes", type=int, default=200,
                    help="run the heuristic only while node count <= this")
    ap.add_argument("--heur-threshold", type=float, default=0.5,
                    help="LP value above which an edge seeds the rounded solution")
    ap.add_argument("--heur-stride", type=int, default=20,
                    help="run the heuristic at most once per this many nodes (cost guard)")
    return ap.parse_args(argv)


def compute_warm_start(inst, args, forced):
    """Greedy warm start, then redundancy-eliminated to a minimal feasible set."""
    if not args.warm_start:
        return set(forced)
    warm = greedy_warm_start(inst, forced)
    return eliminate_redundant(inst, warm, keep=forced)


def solve_instance(inst, args, env, forced, warm, label, time_budget, quiet,
                   threads_override=None):
    """Solve ONE (sub-)instance. `forced`/`warm` are edge-id sets in inst's own
    index space. Returns a result dict; does not write files or print a banner."""
    _require_gurobi()
    model = gp.Model(label, env=env)
    configure_gurobi(model, args, args.frac_cuts)
    if threads_override is not None:
        model.Params.Threads = threads_override
    if quiet:
        model.Params.OutputFlag = 0
        if args.sol_files:
            model.Params.SolFiles = f"{args.sol_files}_{label}"
    if time_budget is not None:
        model.Params.TimeLimit = max(1.0, time_budget)

    wvars = model.addVars(inst.num_edges, vtype=GRB.BINARY, name="w")
    wild = [wvars[i] for i in range(inst.num_edges)]
    model.setObjective(gp.quicksum(wild), GRB.MINIMIZE)
    model.update()

    for i in forced:                              # exact: bridges in every solution
        wild[i].LB = 1.0
    if warm:
        model.NumStart = 1
        ws = set(warm)
        for i in range(inst.num_edges):
            wild[i].Start = 1.0 if i in ws else 0.0

    frac_cfg = {"enabled": args.frac_cuts, "nodes": args.frac_cut_nodes,
                "max_super": args.frac_max_supernodes, "max_cuts": args.frac_max_cuts,
                "backend": args.maxflow}
    heur_cfg = {"enabled": args.heuristic, "nodes": args.heur_nodes,
                "threshold": args.heur_threshold, "stride": args.heur_stride}
    sep = Separator(inst, wild, args.aggregate, args.percomp, frac_cfg, heur_cfg)
    model.optimize(sep)

    status = model.Status
    has_inc = model.SolCount > 0
    chosen = ([i for i in range(inst.num_edges) if wild[i].X > INTEGRALITY_TOL]
              if has_inc else [])
    return {
        "chosen": chosen,
        "status": int(status),
        "proven": status == GRB.OPTIMAL,
        "bound": model.ObjBound if (has_inc or status == GRB.OPTIMAL) else 0.0,
        "has_incumbent": has_inc,
        "lazy_cuts": sep.cut_count,
        "frac_cuts": sep.frac_cut_count,
        "heur_injected": sep.heur_count,
    }


_LICENSE_CHECKED = False


def preflight_license(args=None):
    """Acquire the license up front so an overnight job fails in ~1 second with a
    readable message instead of dying hours in (or after loading a huge graph)."""
    global _LICENSE_CHECKED
    if _LICENSE_CHECKED:
        return
    _require_gurobi()
    try:
        env = make_env(args, quiet=True) if args is not None else gp.Env()
        env.dispose()
    except gp.GurobiError as exc:
        raise SystemExit(f"[preflight] Gurobi license check FAILED: {exc}\n"
                         "  Fix licensing before running — check gurobi.lic / WLS "
                         "env vars / network reachability from this node, then retry.")
    _LICENSE_CHECKED = True
    print("[preflight] Gurobi license OK")


def main(argv=None):
    args = parse_args(argv)
    if not args.validate:
        preflight_license(args)          # one-line preflight: license or fail-fast
    t_load = time.time()

    if args.synthetic:
        n, m = args.synthetic
        inst = generate_synthetic(n, m, COLOR_POOL, args.seed)
        print(f"Generated synthetic G(n={n}, m={m})")
    else:
        raw = read_edge_list(args.input, args.delimiter, header=args.header)
        inst, skipped = build_instance_from_raw(raw)
        if skipped:
            print(f"[info] dropped {skipped} self-loop(s)")
        print(f"Loaded {args.input}")

    print(f"  |V|={inst.num_vertices}  |E|={inst.num_edges}  "
          f"|C|={inst.num_colors} {inst.colors}  "
          f"(parse {time.time() - t_load:.2f}s)")

    if args.validate:
        chosen, unmatched = parse_solution_file(args.validate, inst)
        connected = base_graph_connected(inst)
        ok = connected and verify_solution(inst, chosen)
        print(f"Validation of {args.validate}: {len(chosen)} wildcard edge(s), "
              f"{unmatched} unmatched line(s)")
        print(f"  -> {'FEASIBLE' if ok else 'INFEASIBLE'}"
              + ("" if connected else " (base graph disconnected)"))
        return 0 if ok else 1

    summary = {
        "input": args.input or f"synthetic({args.synthetic})",
        "n_vertices": inst.num_vertices, "n_edges": inst.num_edges,
        "n_colors": inst.num_colors,
    }

    if not base_graph_connected(inst):
        msg = "INFEASIBLE: base graph G is disconnected — no wildcard set can connect it."
        print(msg)
        summary["status"] = "infeasible_disconnected"
        if args.summary:
            write_summary(args.summary, summary)
        return 0

    forced = set()
    if args.fix_bridges and inst.num_colors >= 2:
        forced = find_bridges(inst)
        print(f"Presolve: {len(forced)} bridge(s) forced (lower bound ≥ {len(forced)})")
    summary["forced_wildcards"] = len(forced)

    env = make_env(args)
    t0 = time.time()
    deadline = None if args.time_limit is None else t0 + args.time_limit

    # Exact biconnected decomposition: the problem separates into independent
    # subproblems on the biconnected blocks (1-edge blocks are the forced bridges,
    # already in `forced`). Disabled for resume or when bridge-fixing is off.
    decompose = args.decompose and args.fix_bridges and not args.start_from
    global_chosen = set(forced)
    proven, bound, total_lazy, total_frac, total_heur = True, float(len(forced)), 0, 0, 0

    if decompose:
        nontrivial = [b for b in biconnected_blocks(inst) if len(b) > 1]
        nontrivial.sort(key=len, reverse=True)
        subs = [build_subinstance_from_edges(inst, blk, inst.colors) for blk in nontrivial]
        print(f"Decomposition: {len(forced)} bridge(s) + {len(subs)} biconnected "
              f"block(s); largest |E| = {[len(b) for b in nontrivial[:6]]}")

        n_jobs = max(1, args.block_jobs)
        if n_jobs > 1 and len(subs) > 1:
            print(f"  solving blocks in {n_jobs} parallel processes")
            results = solve_blocks_parallel(subs, args, n_jobs, deadline)
        else:
            results = []
            for idx, (sub, _) in enumerate(subs):
                warm = compute_warm_start(sub, args, set())
                # fair share of the REMAINING time; slack from quick blocks rolls
                # forward, so no single block can starve the rest.
                budget = (None if deadline is None
                          else max(1.0, (deadline - time.time()) / (len(subs) - idx)))
                results.append(solve_instance(sub, args, env, set(), warm,
                               label=f"block{idx}", time_budget=budget, quiet=True))

        for (sub, orig_ids), res in zip(subs, results):
            if res["has_incumbent"]:
                block_sol = res["chosen"]
            else:                                  # fallback: block's own warm start
                block_sol = list(compute_warm_start(sub, args, set()))
            for sid in block_sol:
                global_chosen.add(orig_ids[sid])
            proven = proven and res["proven"]
            bound += res["bound"]
            total_lazy += res["lazy_cuts"]
            total_frac += res["frac_cuts"]
            total_heur += res["heur_injected"]
            print(f"  block: |V|={sub.num_vertices:<5} |E|={sub.num_edges:<6} "
                  f"-> {len(block_sol)} wildcards  [{'opt' if res['proven'] else 'inc'}]")
    else:
        if args.start_from:
            warm, _ = parse_solution_file(args.start_from, inst)
            warm |= forced
            if verify_solution(inst, warm):
                print(f"Warm start: resumed from {args.start_from} ({len(warm)} edges)")
            else:
                print(f"[warn] {args.start_from} infeasible here; using greedy")
                warm = compute_warm_start(inst, args, forced)
        else:
            warm = compute_warm_start(inst, args, forced)
            print(f"Warm start: {len(warm)} edges (minimal greedy)")
        budget = None if deadline is None else deadline - time.time()
        res = solve_instance(inst, args, env, forced, warm,
                             label="wildcard_connectivity", time_budget=budget,
                             quiet=False)
        global_chosen = set(res["chosen"]) if res["has_incumbent"] else set(forced)
        proven, bound = res["proven"], res["bound"]
        total_lazy, total_frac = res["lazy_cuts"], res["frac_cuts"]
        total_heur = res["heur_injected"]

    elapsed = time.time() - t0

    bar = "═" * 64
    print("\n" + bar)
    chosen = sorted(global_chosen)
    ok = verify_solution(inst, chosen)
    gap = 0.0 if bound <= 0 else max(0.0, (len(chosen) - bound) / max(1e-9, len(chosen)))
    print("  " + ("PROVEN OPTIMAL" if proven else "BEST INCUMBENT (not proven optimal)"))
    print(f"  Wildcard Number  : {len(chosen)}")
    print(f"  Best bound       : {bound:.2f}   (gap {gap * 100:.2f}%)")
    print(f"  Cuts lazy/frac   : {total_lazy} / {total_frac}   "
          f"(heuristic incumbents injected: {total_heur})")
    print(f"  Solve time       : {elapsed:.3f}s  ({'decomposed' if decompose else 'monolithic'})")
    print(f"  Feasibility check: {'PASS' if ok else 'FAIL — investigate'}")
    write_solution(args.output, inst, chosen)
    print(f"  Solution written : {args.output}")
    print(bar + "\n")

    summary.update({
        "wildcard_number": len(chosen),
        "objective_bound": round(bound, 4),
        "mip_gap": round(gap, 6),
        "proven_optimal": bool(proven),
        "feasibility_check": "pass" if ok else "fail",
        "decomposed": bool(decompose),
        "solve_seconds": round(elapsed, 3),
        "lazy_cuts": total_lazy, "fractional_cuts": total_frac,
        "heuristic_injected": total_heur,
        "solution_file": args.output,
    })
    if args.summary:
        write_summary(args.summary, summary)
        print(f"Summary written: {args.summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
