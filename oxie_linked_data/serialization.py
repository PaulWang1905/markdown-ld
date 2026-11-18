'''Serialize supported RDF graphs without Markdown, file access or RDF dependencies.'''
from typing import Iterable

from .statements import IriTriple


def serialize_turtle(triples: Iterable[IriTriple]) -> str:
    '''Return deterministic Turtle containing the distinct supplied IRI triples.

    Use full absolute IRIs, one triple per line, without prefix or base state.
    IriTriple validates HTTP(S) IRIs and excludes characters forbidden in Turtle
    IRI references. Preserve exact strings, including Unicode, percent escapes,
    case and ampersands; HTML escaping and URL normalization do not apply here.

    A graph contains each distinct triple once. Keep assertion occurrences and
    their provenance separately. Display labels and mere mentions do not create
    additional triples. Empty input returns an empty, valid Turtle document.
    The caller writes the returned text as UTF-8, normally to a .ttl file.
    Literals, blank nodes and other RDF terms await a broader statement model.
    '''
    graph = set()
    for triple in triples:
        if not isinstance(triple, IriTriple):
            raise TypeError('triples must contain IriTriple instances')
        graph.add((triple.subject, triple.predicate, triple.object))
    return ''.join(f'<{subject}> <{predicate}> <{object_}> .\n'
                   for subject, predicate, object_ in sorted(graph))
