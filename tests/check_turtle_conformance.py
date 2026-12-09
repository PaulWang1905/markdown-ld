'''Run a local W3C RDF 1.1 Turtle manifest through Markdown compilation and export.'''
import argparse
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import rdflib
from rdflib import Graph, Literal, Namespace, RDF
from rdflib.compare import isomorphic

from oxie_linked_data.compiler import DocumentInput
from oxie_linked_data.markdown_output import compile_markdown
from oxie_linked_data.serialization import document_graph, serialize_jsonld, serialize_turtle


MF = Namespace('http://www.w3.org/2001/sw/DataAccess/tests/test-manifest#')
RDFT = Namespace('http://www.w3.org/ns/rdftest#')


def read_graph(data, fmt):
    graph = Graph().parse(data=data, format=fmt)
    # Canonical graph comparison in RDFLib can hash language tag case, even
    # though RDF language tags compare case-insensitively.
    for subject, predicate, obj in list(graph):
        if isinstance(obj, Literal) and obj.language and obj.language != obj.language.lower():
            graph.remove((subject, predicate, obj))
            graph.add((subject, predicate, Literal(str(obj), lang=obj.language.lower())))
    return graph


def fixture_path(directory, iri):
    return directory / unquote(urlsplit(str(iri)).path.rsplit('/', 1)[-1])


def check_case(manifest, case, directory, base):
    kind = manifest.value(case, RDF.type)
    action = fixture_path(directory, manifest.value(case, MF.action))
    # A longer delimiter keeps even Turtle strings containing Markdown fence
    # characters inside this one data block. Preserve the file's line endings.
    data = action.read_bytes().decode('utf-8')
    fence = '~~~'
    while fence in data:
        fence += '~'
    body = fence + 'oxie-rdf\n' + data + '\n' + fence
    doc = DocumentInput(action.name, body, 'LinkedData: {version: 1}', urljoin(base, action.name))
    negative = kind in (RDFT.TestTurtleNegativeSyntax, RDFT.TestTurtleNegativeEval)
    try:
        compiled, = compile_markdown([doc]).documents
    except ValueError as error:
        if negative and 'invalid oxie-rdf Turtle:' in str(error):
            return 'negative'
        raise
    if negative:
        raise AssertionError('accepted invalid Turtle')
    if kind == RDFT.TestTurtlePositiveSyntax:
        return 'positive'
    if kind != RDFT.TestTurtleEval:
        raise ValueError(f'unknown Turtle test type {kind}')
    expected_path = fixture_path(directory, manifest.value(case, MF.result))
    expected = read_graph(expected_path.read_bytes(), 'nt')
    facts = document_graph(compiled).assertions
    for fmt, serialize in (('turtle', serialize_turtle), ('json-ld', serialize_jsonld)):
        if not isomorphic(expected, read_graph(serialize(facts), fmt)):
            raise AssertionError(f'{fmt} differs from the expected N-Triples graph')
    return 'graph'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    path = parser.parse_args().manifest.resolve()
    manifest = Graph().parse(data=path.read_bytes(), format='turtle', publicID=path.as_uri())
    suite, = manifest.subjects(RDF.type, MF.Manifest)
    base, = manifest.objects(suite, MF.assumedTestBase)
    # Lexical spelling matters, including leading zeros in numeric literals.
    rdflib.NORMALIZE_LITERALS = False
    counts = Counter()
    cases = list(manifest.items(manifest.value(suite, MF.entries)))
    if not cases:
        raise ValueError('the manifest contains no tests')
    for case in cases:
        try:
            counts[check_case(manifest, case, path.parent, str(base))] += 1
        except (AssertionError, ValueError) as error:
            counts['failed'] += 1
            print(f'{case.split("#")[-1]}: {error}')
    print(f"{counts['graph']} graph comparisons, {counts['positive']} valid syntax cases, "
          f"{counts['negative']} rejected cases, {counts['failed']} failures")
    raise SystemExit(bool(counts['failed']))
