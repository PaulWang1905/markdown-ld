'''Deterministic blank-node labels derived from graph structure, using the standard library.'''
from collections import Counter
from typing import Callable, Dict, Hashable, Iterable, List, Tuple

Quad = Tuple[Hashable, Hashable, Hashable, Hashable]
# Search steps allowed for one component whose indistinguishable blank nodes
# form a cycle among themselves. Ordinary RDF needs a few steps or none.
SEARCH_STEPS = 4096
_SEARCH_DEPTH = 200
# Edge target kinds: a named term by rank, a blank node, or a blank node that
# every automorphism fixes, by its colour rank.
_NAMED, _BLANK, _FIXED = 0, 1, 2


class _SearchLimit(Exception):
    '''A component needs more search than ``SEARCH_STEPS`` allows.'''


class _Equivalent(Exception):
    '''A leaf matched the first or best leaf, so its branch repeats an explored subtree.'''

    def __init__(self, depth: int):
        super().__init__(depth)
        self.depth = depth


def blank_node_labels(quads: Iterable[Quad], is_blank: Callable[[Hashable], bool],
                      spell: Callable[[Hashable], str], prefix: str = 'b') -> Dict[Hashable, str]:
    '''Label each blank node in ``(graph, subject, predicate, object)`` quads by its structure.

    ``spell`` writes every term that is not blank, including graph names and
    predicates, as a string that identifies it. Blank nodes linked to each
    other form a component. Each component receives a canonical numbering, and
    components are ordered by their canonical form, so isomorphic inputs get
    identical labels whatever their order or authored labels.

    Within a component, colour refinement ranks nodes by their edges and their
    neighbours' ranks. A node alone in its rank is fixed by every automorphism;
    tied nodes that only such nodes connect are labelled as separate parts.
    When tied nodes form no cycle among themselves, as in Turtle ``[ ]`` trees,
    they are interchangeable, so one is chosen at a time without search.
    Otherwise an individualization-refinement search orders leaves by the
    partitions along their path and then by certificate, cutting branches that
    rank worse or that discovered automorphisms make redundant. A component
    that needs more than ``SEARCH_STEPS`` steps takes the first choices
    instead; its labels stay valid and distinct but may follow input order.
    This is an export labelling strategy, not RDF Dataset Canonicalization.
    '''
    rows = []
    order: Dict[Hashable, None] = {}
    spellings: Dict[Hashable, str] = {}

    def spelled(term):
        if term not in spellings:
            spellings[term] = spell(term)
        return spellings[term]

    for graph, subject, predicate, obj in quads:
        context = (spelled(graph), spelled(predicate))
        for node, direction, other in ((subject, 0, obj), (obj, 1, subject)):
            if is_blank(node):
                order.setdefault(node)
                rows.append((node, direction, context, other))
    if not order:
        return {}
    contexts = {c: i for i, c in enumerate(sorted({row[2] for row in rows}))}
    named = {s: i for i, s in enumerate(sorted({spelled(row[3]) for row in rows if not is_blank(row[3])}))}
    edges: Dict[Hashable, List[tuple]] = {node: [] for node in order}
    parent = {node: node for node in order}
    for node, direction, context, other in rows:
        if is_blank(other):
            edges[node].append((direction, contexts[context], _BLANK, other))
            parent[_find(parent, node)] = _find(parent, other)
        else:
            edges[node].append((direction, contexts[context], _NAMED, named[spelled(other)]))
    components: Dict[Hashable, List[Hashable]] = {}
    for node in order:
        components.setdefault(_find(parent, node), []).append(node)
    # Isomorphic components have equal certificates, so their order is immaterial.
    ranked = sorted((_component_labels(nodes, edges) for nodes in components.values()), key=lambda item: item[0])
    labels = {}
    offset = 0
    for _, colour in ranked:
        labels.update((node, f'{prefix}{offset + rank}') for node, rank in colour.items())
        offset += len(colour)
    return labels


def _find(parent, node):
    while parent[node] != node:
        parent[node] = parent[parent[node]]
        node = parent[node]
    return node


def _component_labels(nodes, edges):
    '''Return a certificate and a canonical numbering for one connected component.'''

    def refine(colour):
        classes = len(set(colour.values()))
        while True:
            signatures = {n: (colour[n], tuple(sorted((d, c, kind, colour[v] if kind == _BLANK else v)
                                                      for d, c, kind, v in edges[n])))
                          for n in nodes}
            ranks = {s: i for i, s in enumerate(sorted(set(signatures.values())))}
            colour = {n: ranks[signatures[n]] for n in nodes}
            if len(ranks) == classes:
                return colour
            classes = len(ranks)

    def individualize(colour, node):
        colour = dict(colour)
        colour[node] = -1
        return refine(colour)

    def target(colour):
        cells: Dict[int, List[Hashable]] = {}
        for n in nodes:
            cells.setdefault(colour[n], []).append(n)
        tied = [c for c, members in cells.items() if len(members) > 1]
        return cells[min(tied)] if tied else None

    def certificate(colour):
        return tuple(sorted((colour[n], d, c, kind, colour[v] if kind == _BLANK else v)
                            for n in nodes for d, c, kind, v in edges[n]))

    def invariant(colour):
        '''Describe the partition by its cells and their equitable edge counts.'''
        sizes = Counter(colour.values())
        members = {}
        for n in nodes:
            members.setdefault(colour[n], n)
        return tuple((rank, sizes[rank], tuple(sorted((d, c, kind, colour[v] if kind == _BLANK else v)
                                                      for d, c, kind, v in edges[member])))
                     for rank, member in sorted(members.items()))

    colour = refine(dict.fromkeys(nodes, 0))
    while True:
        # Interchangeable twins can be numbered in any order. Doing so first
        # can fix nodes, such as twin hubs, that then split the component.
        cells: Dict[int, List[Hashable]] = {}
        for n in nodes:
            cells.setdefault(colour[n], []).append(n)
        twins = [cell for _, cell in sorted(cells.items()) if len(cell) > 1 and _twins(cell, edges)]
        if not twins:
            break
        colour = dict(colour)
        colour.update((n, offset - len(twins[0])) for offset, n in enumerate(twins[0]))
        colour = refine(colour)
    split = _split_at_fixed_nodes(nodes, edges, colour, certificate)
    if split is not None:
        return split
    if _tied_cycle(nodes, edges, colour):
        try:
            return _search(nodes, edges, colour, individualize, target, certificate, invariant)
        except _SearchLimit:
            pass
    # Refinement cells of a forest are its orbits, so any member may be chosen.
    while True:
        cell = target(colour)
        if cell is None:
            return certificate(colour), colour
        if _twins(cell, edges):
            # Interchangeable nodes can all be numbered at once, in any order.
            colour = dict(colour)
            colour.update((n, offset - len(cell)) for offset, n in enumerate(cell))
            colour = refine(colour)
        else:
            colour = individualize(colour, cell[0])


def _split_at_fixed_nodes(nodes, edges, colour, certificate):
    '''Label tied nodes in independent parts when fixed nodes are all that links them.

    A node alone in its refinement cell is fixed by every automorphism, so it
    acts like a named resource. If the remaining nodes fall into several parts
    joined only through fixed nodes, each part gets its own canonical numbering,
    and the parts are ordered by their canonical forms.
    '''
    sizes = Counter(colour.values())
    fixed = {n for n in nodes if sizes[colour[n]] == 1}
    tied = [n for n in nodes if n not in fixed]
    if not fixed or not tied:
        return None
    parent = {n: n for n in tied}
    for n in tied:
        for _, _, kind, other in edges[n]:
            if kind == _BLANK and other not in fixed:
                parent[_find(parent, n)] = _find(parent, other)
    groups: Dict[Hashable, List[Hashable]] = {}
    for n in tied:
        groups.setdefault(_find(parent, n), []).append(n)
    if len(groups) < 2:
        return None
    # Ranks of nodes fixed at this level come first; labels inherited from
    # an enclosing split move past them so the two never coincide.
    local = {n: [(d, c, _FIXED, colour[v]) if kind == _BLANK and v in fixed
                 else (d, c, kind, v + len(nodes)) if kind == _FIXED else (d, c, kind, v)
                 for d, c, kind, v in edges[n]] for n in tied}
    parts = sorted((_component_labels(group, local) for group in groups.values()), key=lambda item: item[0])
    numbering = {n: rank for rank, n in enumerate(sorted(fixed, key=colour.__getitem__))}
    for _, part in parts:
        base = len(numbering)
        numbering.update((n, base + rank) for n, rank in part.items())
    return certificate(numbering), numbering


def _twins(cell, edges):
    '''Whether the nodes have identical edges to the same neighbours, so any swap is an automorphism.'''
    if any(kind == _BLANK and other == n for n in cell for _, _, kind, other in edges[n]):
        return False
    return len({frozenset(Counter(edges[n]).items()) for n in cell}) == 1


def _tied_cycle(nodes, edges, colour):
    '''Whether nodes left tied by refinement are linked in a cycle among themselves.

    Nodes in singleton cells are fixed by every automorphism and act like named
    resources. If the remaining nodes form a forest, colour refinement finds
    exactly their orbits, even after further nodes are individualized.
    '''
    sizes = Counter(colour.values())
    tied = {n for n in nodes if sizes[colour[n]] > 1}
    parent = {n: n for n in tied}
    for n in tied:
        for direction, _, kind, other in edges[n]:
            if direction == 0 and kind == _BLANK and other in tied:
                a, b = _find(parent, n), _find(parent, other)
                if a == b:
                    return True
                parent[a] = b
    return False


def _search(nodes, edges, start, individualize, target, certificate, invariant):
    '''Return the smallest leaf of the individualization-refinement tree.

    Leaves are ordered by the invariants of the partitions along their path,
    then by certificate. A branch whose invariants already exceed the best
    path's is cut. Branches that a known automorphism maps onto explored ones
    are skipped, and a leaf equal to the first or best leaf abandons its branch.
    '''
    generators = []
    # Nodes with identical edges to the same neighbours and no edge to
    # themselves can be swapped; each swap is an automorphism.
    twins: Dict[frozenset, List[Hashable]] = {}
    for n in nodes:
        if not any(kind == _BLANK and other == n for _, _, kind, other in edges[n]):
            twins.setdefault(frozenset(Counter(edges[n]).items()), []).append(n)
    for group in twins.values():
        generators.extend({a: b, b: a} for a, b in zip(group, group[1:]))
    first = best = None
    steps = 0

    def orbits(path):
        parent = {n: n for n in nodes}
        for mapping in generators:
            if all(mapping.get(p, p) == p for p in path):
                for a, b in mapping.items():
                    ra, rb = _find(parent, a), _find(parent, b)
                    if ra != rb:
                        parent[ra] = rb
        return lambda node: _find(parent, node)

    def automorphism(reference, colour):
        by_rank = {rank: n for n, rank in colour.items()}
        return {n: by_rank[rank] for n, rank in reference.items() if by_rank[rank] != n}

    def divergence(reference, path):
        return next(i for i, (a, b) in enumerate(zip(reference, path)) if a != b)

    def worse(trace):
        '''Whether every leaf below a node with this trace ranks after the best leaf.'''
        for mine, theirs in zip(trace, best[0]):
            if mine != theirs:
                return mine > theirs
        return len(trace) > len(best[0])

    def visit(colour, path, trace):
        nonlocal first, best, steps
        cell = target(colour)
        if cell is None:
            leaf = (trace, certificate(colour), colour, path)
            if first is None:
                first = best = leaf
            elif leaf[1] == first[1]:
                generators.append(automorphism(first[2], colour))
                # The automorphism fixes the shared prefix and maps the first
                # path's subtree onto this branch, which can be abandoned.
                raise _Equivalent(divergence(first[3], path))
            elif leaf[1] == best[1]:
                generators.append(automorphism(best[2], colour))
                raise _Equivalent(divergence(best[3], path))
            elif leaf[:2] < best[:2]:
                best = leaf
            return
        if len(path) >= _SEARCH_DEPTH:
            raise _SearchLimit
        explored = []
        find, known = None, -1
        for node in cell:
            if explored:
                if known != len(generators):
                    find, known = orbits(path), len(generators)
                # A known automorphism fixing this path maps an explored node here.
                if any(find(node) == find(other) for other in explored):
                    continue
            explored.append(node)
            steps += 1
            if steps > SEARCH_STEPS:
                raise _SearchLimit
            child = individualize(colour, node)
            child_trace = trace + (invariant(child),)
            if best is not None and worse(child_trace):
                continue
            try:
                visit(child, path + (node,), child_trace)
            except _Equivalent as equivalent:
                if equivalent.depth < len(path):
                    raise

    visit(start, (), (invariant(start),))
    return best[1], best[2]
