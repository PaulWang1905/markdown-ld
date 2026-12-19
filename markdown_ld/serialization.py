'''Deterministic RDF graph and dataset serialization without file or network access.'''
import json
from dataclasses import dataclass
from itertools import chain
from typing import Iterable, Tuple, Union

from .canonical import blank_node_labels
from .namespaces import _http_iri
from .rdf_terms import BlankNode, RdfLiteral, RdfTriple
from .statements import IriTriple


Triple = Union[IriTriple, RdfTriple]
_MENTIONS = 'https://schema.org/mentions'
_DERIVED = 'http://www.w3.org/ns/prov#wasDerivedFrom'
_ENTITY = 'http://www.w3.org/ns/prov#Entity'
_TYPE = 'http://www.w3.org/1999/02/22-rdf-syntax-ns#type'


def _term(value):
    if isinstance(value, BlankNode):
        return '_:' + value.identifier
    if isinstance(value, RdfLiteral):
        text = json.dumps(value.value, ensure_ascii=False)
        if value.language:
            return text + '@' + value.language
        if value.datatype:
            return text + '^^<' + value.datatype + '>'
        return text
    return '<' + value + '>'


def serialize_turtle(triples: Iterable[Triple]) -> str:
    '''Return sorted, distinct triples as UTF-8-ready Turtle, preserving lexical values.'''
    rows = set()
    for triple in triples:
        if not isinstance(triple, (IriTriple, RdfTriple)):
            raise TypeError('triples must contain IriTriple or RdfTriple instances')
        rows.add((triple.subject, triple.predicate, triple.object))

    def order(row):
        # The original IRI-only contract sorted the three raw strings.
        return tuple((0, value) if isinstance(value, str) else (1, _term(value)) for value in row)

    return ''.join(f'{_term(s)} {_term(p)} {_term(o)} .\n' for s, p, o in sorted(rows, key=order))


def _identifier(term):
    return '_:' + term.identifier if isinstance(term, BlankNode) else term


def _json_nodes(triples):
    nodes = {}
    for triple in triples:
        if not isinstance(triple, (IriTriple, RdfTriple)):
            raise TypeError('triples must contain IriTriple or RdfTriple instances')
        properties = nodes.setdefault(_identifier(triple.subject), {})
        values = properties.setdefault(triple.predicate, {})
        obj = triple.object
        if isinstance(obj, RdfLiteral):
            value = {'@value': obj.value}
            if obj.language:
                value['@language'] = obj.language
            if obj.datatype:
                value['@type'] = obj.datatype
        else:
            value = {'@id': _identifier(obj)}
        values[_term(obj)] = value
    result = []
    for subject, properties in sorted(nodes.items()):
        node = {'@id': subject}
        for prop, values in sorted(properties.items()):
            node[prop] = [value for _, value in sorted(values.items())]
        result.append(node)
    return result


def serialize_jsonld(triples: Iterable[Triple]) -> str:
    '''Serialize a single RDF graph as expanded JSON-LD without external contexts.'''
    return json.dumps(_json_nodes(triples), ensure_ascii=False, indent=2) + '\n'


def _unique_triples(triples):
    rows = {}
    for triple in triples:
        if not isinstance(triple, (IriTriple, RdfTriple)):
            raise TypeError('triples must contain IriTriple or RdfTriple instances')
        rows.setdefault((triple.subject, triple.predicate, triple.object), triple)
    return tuple(rows.values())


@dataclass(frozen=True)
class DocumentGraph:
    '''Two named graphs for a published document. Occurrences stay on the compilation.'''

    iri: str
    mentions: Tuple[Triple, ...]
    assertions: Tuple[Triple, ...]

    def __post_init__(self):
        _http_iri(self.iri)
        if '#' in self.iri:
            raise ValueError('canonical document IRI must have no fragment for named graph export')
        object.__setattr__(self, 'mentions', _unique_triples(self.mentions))
        object.__setattr__(self, 'assertions', _unique_triples(self.assertions))

    @property
    def triples(self):
        return _unique_triples(chain(self.mentions, self.assertions))


def document_graph(document, *, iri=None) -> DocumentGraph:
    '''Build graph content from a compiled document and its host-supplied public identity.'''
    identity = iri if iri is not None else document.original.canonical_iri
    if identity is None:
        raise ValueError('graph export requires a canonical document IRI')
    _http_iri(identity)
    mentions = (IriTriple(identity, _MENTIONS, item.mention.iri)
                for item in document.mentions if item.role == 'entity')
    return DocumentGraph(identity, tuple(mentions), tuple(a.triple for a in document.assertions))


def _label_dataset_blank_nodes(graphs):
    '''Relabel blank nodes across named graphs by structure, keeping each document's scope.

    Equal authored labels in different documents stay distinct, while one
    document's assertions and mentions graphs share its blank nodes. The new
    labels do not depend on authored labels, fence order or document order.
    '''
    def scoped(term, name):
        return ('blank', name.rsplit('#', 1)[0], term.identifier) if isinstance(term, BlankNode) else term

    quads = [(name, scoped(t.subject, name), t.predicate, scoped(t.object, name))
             for name, triples in graphs.items() for t in triples
             if isinstance(t.subject, BlankNode) or isinstance(t.object, BlankNode)]
    if not quads:
        return graphs
    labels = blank_node_labels(quads, lambda term: isinstance(term, tuple), _term)

    def label(term, name):
        return BlankNode(labels[scoped(term, name)]) if isinstance(term, BlankNode) else term

    return {name: tuple(RdfTriple(label(t.subject, name), t.predicate, label(t.object, name))
                        if isinstance(t.subject, BlankNode) or isinstance(t.object, BlankNode) else t
                        for t in triples)
            for name, triples in graphs.items()}


def serialize_dataset(documents: Iterable[DocumentGraph]) -> str:
    '''Serialize named assertions and mentions with explicit provenance in dataset JSON-LD.'''
    graphs = {}
    for document in documents:
        if not isinstance(document, DocumentGraph):
            raise TypeError('documents must contain DocumentGraph instances')
        claims = document.iri + '#assertions'
        if claims in graphs:
            raise ValueError(f'duplicate canonical document IRI {document.iri!r}')
        graphs[claims] = document.assertions
        graphs[document.iri + '#mentions'] = document.mentions
    graphs = _label_dataset_blank_nodes(graphs)
    nodes = [{'@id': name, '@type': [_ENTITY], _DERIVED: [{'@id': name.rsplit('#', 1)[0]}],
              '@graph': _json_nodes(triples)} for name, triples in sorted(graphs.items())]
    return json.dumps(nodes, ensure_ascii=False, indent=2) + '\n'
