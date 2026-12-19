'''Optional Turtle parsing, with no file or network access.'''
from .rdf_terms import BlankNode, RdfLiteral, RdfTriple


def parse_turtle(text, namespaces, base, scope, source, line):
    '''Read every Turtle statement in order with blank-node identity local to its fence.'''
    try:
        import pyoxigraph as ox
    except ImportError as error:
        raise ValueError(f'{source}:{line}: a markdown-ld fence requires the markdown-ld[rdf] extra') from error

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
        raise ValueError(f'{source}:{location}: invalid Turtle in markdown-ld fence: {message}') from error
    except ValueError as error:
        raise ValueError(f'{source}:{line}: invalid Turtle in markdown-ld fence: {error}') from error
