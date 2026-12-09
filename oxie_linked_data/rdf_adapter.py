'''Optional RDF parsers and dataset canonicalization, with no file or network access.'''
import json

from .rdf_terms import BlankNode, RdfLiteral, RdfTriple


def parse_turtle(text, namespaces, base, scope, source, line):
    '''Read every Turtle statement in order with blank-node identity local to its fence.'''
    try:
        import pyoxigraph as ox
    except ImportError as error:
        raise ValueError(f'{source}:{line}: oxie-rdf requires the oxield[rdf] extra') from error

    blanks = {}

    def term(node):
        if isinstance(node, ox.NamedNode):
            return node.value
        if isinstance(node, ox.BlankNode):
            if node not in blanks:
                blanks[node] = BlankNode(f'b{scope}_{len(blanks) + 1}')
            return blanks[node]
        if isinstance(node, ox.Literal):
            return RdfLiteral(node.value, node.language, None if node.language else node.datatype.value)
        raise ValueError('quoted triple terms are outside the RDF 1.1 profile')

    declarations = ''.join(f'@prefix {key}: <{iri}> .\n' for key, iri in namespaces.bindings.items())
    try:
        quads = ox.parse(input=declarations + text, format=ox.RdfFormat.TURTLE, base_iri=base)
        return tuple(RdfTriple(term(q.subject), q.predicate.value, term(q.object)) for q in quads)
    except SyntaxError as error:
        # Parser line numbers include the namespace declarations supplied above.
        location = line + max(1, (error.lineno or 1) - len(namespaces.bindings))
        message = error.msg.partition(': ')[2] or error.msg
        raise ValueError(f'{source}:{location}: invalid oxie-rdf Turtle: {message}') from error
    except ValueError as error:
        raise ValueError(f'{source}:{line}: invalid oxie-rdf Turtle: {error}') from error


def canonical_dataset_graphs(graphs):
    '''Canonicalize blank-node quads together, preserving document and graph scope.

    RDFLib canonicalizes a graph. Encode each distinct quad touching a blank
    node as a fresh row with four labelled fields, then decode the canonical
    rows. Blank nodes in the input occur only as field values. Rows therefore
    cannot collide with input terms. Quads containing only named resources and
    literals can pass straight through. This is an export labelling strategy,
    not an RDF dataset signing or hashing algorithm.
    '''
    try:
        from rdflib import BNode, Graph, Literal, URIRef
        from rdflib.compare import to_canonical_graph
    except ImportError as error:
        raise ValueError('dataset export with blank nodes requires the oxield[rdf] extra') from error

    fields = [URIRef('urn:oxield:quad:' + name) for name in ('graph', 'subject', 'predicate', 'object')]
    encoded = Graph()
    result = {name: [] for name in graphs}
    blanks = {}

    def encode(term, scope):
        if isinstance(term, BlankNode):
            key = (scope, term.identifier)
            if key not in blanks:
                blanks[key] = BNode()
            return blanks[key]
        if isinstance(term, RdfLiteral):
            # Encode exact lexical text, language and datatype as a plain ASCII
            # JSON string so RDFLib never normalizes datatypes such as xsd:token.
            return Literal(json.dumps([term.value, term.language, term.datatype]))
        return URIRef(term)

    def decode(term):
        if isinstance(term, BNode):
            return BlankNode(str(term))
        if isinstance(term, Literal):
            return RdfLiteral(*json.loads(str(term)))
        return str(term)

    for name, triples in graphs.items():
        scope = name.rsplit('#', 1)[0]
        seen = set()
        for triple in triples:
            if not isinstance(triple.subject, BlankNode) and not isinstance(triple.object, BlankNode):
                result[name].append(triple)
                continue
            values = (URIRef(name), encode(triple.subject, scope),
                      URIRef(triple.predicate), encode(triple.object, scope))
            if values in seen:
                continue
            seen.add(values)
            row = BNode()
            for prop, value in zip(fields, values):
                encoded.add((row, prop, value))
    canonical = to_canonical_graph(encoded)
    for row, name in canonical.subject_objects(fields[0]):
        subject, predicate, obj = (decode(canonical.value(row, prop)) for prop in fields[1:])
        result[str(name)].append(RdfTriple(subject, predicate, obj))
    return result
