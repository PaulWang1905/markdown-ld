'''Structural blank-node labels: identical output for isomorphic input in any order.'''
import random
import unittest
from unittest.mock import patch

import markdown_ld.canonical as canonical
from markdown_ld.rdf_terms import BlankNode, RdfTriple
from markdown_ld.serialization import DocumentGraph, serialize_dataset


LINK = 'https://example.org/link'
PAGE = 'https://example.org/page'


def dataset(pairs, seed, undirected=True):
    '''Serialize blank-node edges with shuffled labels and triple order.'''
    rng = random.Random(seed)
    nodes = sorted({node for pair in pairs for node in pair})
    names = [f'n{i}' for i in range(len(nodes))]
    rng.shuffle(names)
    label = dict(zip(nodes, names))
    rows = [*pairs, *((b, a) for a, b in pairs)] if undirected else list(pairs)
    triples = [RdfTriple(BlankNode(label[a]), LINK, BlankNode(label[b])) for a, b in rows]
    rng.shuffle(triples)
    return serialize_dataset([DocumentGraph(PAGE, (), tuple(triples))])


def frucht():
    '''A 3-regular graph with no symmetry, which colour refinement cannot split.'''
    lcf = (-5, -2, -4, 2, 5, -2, 2, 5, -2, -5, 4, 2)
    edges = {frozenset((i, (i + 1) % 12)) for i in range(12)}
    edges |= {frozenset((i, (i + step) % 12)) for i, step in enumerate(lcf)}
    return [tuple(sorted(edge)) for edge in edges]


class TestCanonicalLabels(unittest.TestCase):
    def test_regular_graphs_that_refinement_cannot_split_have_one_output(self):
        triangles_and_hexagon = [(0, 1), (1, 2), (2, 0), (3, 4), (4, 5), (5, 3),
                                 *((6 + i, 6 + (i + 1) % 6) for i in range(6))]
        for name, pairs in (('frucht', frucht()), ('two triangles and a hexagon', triangles_and_hexagon)):
            with self.subTest(graph=name):
                self.assertEqual(len({dataset(pairs, seed) for seed in range(8)}), 1)

    def test_symmetric_families_are_canonical(self):
        rng = random.Random(7)
        for case in range(36):
            n = rng.randint(4, 12)
            if case % 2:
                steps = rng.sample(range(1, n // 2 + 1), rng.randint(1, min(3, n // 2)))
                pairs = sorted({(i, (i + s) % n) for i in range(n) for s in steps})
            else:
                sizes = [rng.randint(2, 6) for _ in range(rng.randint(2, 3))]
                offsets = [sum(sizes[:k]) for k in range(len(sizes))]
                pairs = [(o + i, o + (i + 1) % size) for o, size in zip(offsets, sizes) for i in range(size)]
            undirected = case % 3 == 0
            with self.subTest(case=case, pairs=pairs, undirected=undirected):
                self.assertEqual(len({dataset(pairs, case * 5 + k, undirected) for k in range(4)}), 1)

    def test_cycles_joined_by_a_shared_blank_hub_have_one_output(self):
        # Refinement cannot tell triangle nodes from hexagon nodes; the hub is
        # fixed, so each cycle is labelled as its own part.
        member, nxt = 'https://example.org/member', 'https://example.org/next'
        cycles = [3] * 10 + [6] * 3
        nodes = [(i, j) for i, size in enumerate(cycles) for j in range(size)]
        rows = [*(('hub', member, node) for node in nodes),
                *(((i, j), nxt, (i, (j + 1) % size)) for i, size in enumerate(cycles) for j in range(size))]
        outputs = set()
        for seed in range(6):
            rng = random.Random(seed)
            names = {node: f'n{k}' for k, node in enumerate(rng.sample(['hub', *nodes], len(nodes) + 1))}
            triples = [RdfTriple(BlankNode(names[s]), p, BlankNode(names[o])) for s, p, o in rows]
            rng.shuffle(triples)
            outputs.add(serialize_dataset([DocumentGraph(PAGE, (), tuple(triples))]))
        self.assertEqual(len(outputs), 1)

    def test_nested_parts_and_twin_hubs_have_one_output(self):
        def outputs(rows, runs):
            nodes = sorted({x for s, _, o in rows for x in (s, o)}, key=str)
            found = set()
            for seed in range(runs):
                rng = random.Random(seed)
                names = dict(zip(nodes, rng.sample([f'n{i}' for i in range(len(nodes))], len(nodes))))
                triples = [RdfTriple(BlankNode(names[s]), 'https://example.org/' + p, BlankNode(names[o]))
                           for s, p, o in rows]
                rng.shuffle(triples)
                found.add(serialize_dataset([DocumentGraph(PAGE, (), tuple(triples))]))
            return len(found)

        # Nodes fixed in an outer split and in an inner one must stay distinct.
        nested = []
        for c in 'ab':
            nested += [('F', 'g', c + 'x1'), ('F', 'g', c + 'y1'),
                       *((c + 'G', 'h', c + v) for v in ('x1', 'y1', 'x2', 'y2')),
                       (c + 'G', 'g', c + 'x2'), (c + 'G', 'g', c + 'y2'),
                       (c + 'x1', 'p', c + 'y1'), (c + 'y1', 'p', c + 'x1'),
                       (c + 'x2', 'p', c + 'y2'), (c + 'y2', 'p', c + 'x2')]
        # Two interchangeable hubs over cycles that refinement cannot tell apart.
        sizes = [6] * 4 + [3] * 8
        ring = [(i, j) for i, size in enumerate(sizes) for j in range(size)]
        hubs = [(hub, 's', node) for hub in ('h1', 'h2') for node in ring]
        hubs += [((i, j), 'next', (i, (j + 1) % size)) for i, size in enumerate(sizes) for j in range(size)]
        for name, rows, runs in (('nested parts', nested, 40), ('twin hubs', hubs, 8)):
            with self.subTest(graph=name):
                self.assertEqual(outputs(rows, runs), 1)

    def test_search_limit_falls_back_to_distinct_labels(self):
        nodes = [('node', i) for i in range(12)]
        quads = [(None, nodes[a], LINK, nodes[b]) for x, y in frucht() for a, b in ((x, y), (y, x))]
        with patch.object(canonical, 'SEARCH_STEPS', 1):
            labels = canonical.blank_node_labels(quads, lambda term: isinstance(term, tuple), str)
        self.assertEqual(sorted(labels.values(), key=lambda label: int(label[1:])), [f'b{i}' for i in range(12)])

    def test_many_identical_components_and_forests_need_no_search(self):
        # One blank hub with 3,000 identical blank leaves is numbered in one step.
        legs = [(0, i) for i in range(1, 3001)]
        with patch.object(canonical, '_search', side_effect=AssertionError('unexpected search')):
            self.assertEqual(dataset(legs, 1, undirected=False), dataset(legs, 2, undirected=False))
