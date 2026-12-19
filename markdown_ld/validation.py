'''Optional offline SHACL Core validation of explicitly supplied RDF and shapes.'''
import re
from dataclasses import dataclass
from typing import Iterable, Optional

from .canonical import blank_node_labels
from .namespaces import NamespaceMap
from .rdf_adapter import parse_turtle
from .rdf_terms import BlankNode, RdfLiteral, RdfTriple
from .serialization import Triple
from .statements import IriTriple


@dataclass(frozen=True)
class ShaclReport:
    '''A conformance decision, human-readable details and the RDF validation report.

    ``turtle`` is the report graph as sorted N-Triples with structural blank
    node labels, identical across runs. ``text`` is pySHACL's summary for
    people; the order of its results can vary between runs.
    '''

    conforms: bool
    text: str
    turtle: str


def validate_shacl(triples: Iterable[Triple], shapes: str, *, base_iri: Optional[str] = None,
                   source: str = 'shapes') -> ShaclReport:
    '''Validate one graph against caller-supplied Turtle. Neither argument is a location.'''
    try:
        from pyshacl import validate
        from pyshacl.errors import ReportableRuntimeError, ValidationFailure
        from rdflib import BNode, Graph, Literal, URIRef
        from rdflib.namespace import OWL, RDF, SH
        import pyoxigraph
    except ImportError as error:
        raise ValueError('SHACL validation requires the markdown-ld[shacl] extra') from error

    if not isinstance(shapes, str):
        raise TypeError('shapes must be a Turtle string')

    def term(value, scope):
        if isinstance(value, RdfLiteral):
            return Literal(value.value, lang=value.language, datatype=value.datatype, normalize=False)
        if isinstance(value, BlankNode):
            return BNode(scope + value.identifier)
        return URIRef(value)

    def graph(rows, scope):
        result = Graph()
        for row in rows:
            if not isinstance(row, (IriTriple, RdfTriple)):
                raise TypeError('data must contain RDF triples')
            result.add((term(row.subject, scope), URIRef(row.predicate), term(row.object, scope)))
        return result

    rules = graph(parse_turtle(shapes, NamespaceMap(), base_iri, 'shapes', source, 0), 'shapes_')
    # Core shapes operate on the supplied graph. Reject executable extensions
    # and imports before the engine sees them, including custom targets.
    extensions = {SH.sparql, SH.select, SH.ask, SH.construct, SH.js, SH.rule, SH.target, SH.validator,
                  SH.nodeValidator, SH.propertyValidator, SH.jsLibrary, SH.jsLibraryURL, OWL.imports}
    for _, predicate, obj in rules:
        if predicate in extensions or (predicate == RDF.type and obj == SH.ConstraintComponent):
            raise ValueError(f'{source}: only local SHACL Core shapes are supported ({predicate})')
    try:
        conforms, report, details = validate(graph(triples, 'data_'), shacl_graph=rules, inference='none',
                                             meta_shacl=True, advanced=False, js=False, do_owl_imports=False)
    except (ReportableRuntimeError, re.error) as error:
        # pySHACL compiles sh:pattern with Python's re module during validation.
        raise ValueError(f'{source}: invalid SHACL shapes: {error}') from error
    if isinstance(report, ValidationFailure):
        raise ValueError(f'{source}: SHACL validation failed: {report}')
    labels = blank_node_labels(((None, s, p, o) for s, p, o in report), lambda node: isinstance(node, BNode),
                               lambda node: '' if node is None else node.n3())
    relabelled = Graph()
    for s, p, o in report:
        relabelled.add((BNode(labels[s]) if isinstance(s, BNode) else s, p,
                        BNode(labels[o]) if isinstance(o, BNode) else o))
    nt = relabelled.serialize(format='nt')
    # N-Triples statements end only on LF/CRLF; str.splitlines() also splits on
    # Unicode separators such as U+2028 inside quoted literals.
    rows = sorted(line for line in nt.replace('\r\n', '\n').split('\n') if line)
    return ShaclReport(bool(conforms), details, '\n'.join(rows) + ('\n' if rows else ''))
