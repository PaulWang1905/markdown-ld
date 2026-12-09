'''Small host example: read explicit inputs, compile them, and write demo output.'''
import argparse
import json
import re
import shutil
from dataclasses import asdict, replace
from io import BytesIO
from pathlib import Path
from typing import Mapping, Tuple
from urllib.parse import quote, urlsplit
from uuid import uuid4

from entity_pages import entity_pages

from oxie_linked_data.compiler import DocumentInput
from oxie_linked_data.markdown_output import MarkdownCompilation, compile_markdown
from oxie_linked_data.python_markdown_source import EXPANDED_PROFILE, OUTPUT_PROFILE
from oxie_linked_data.rdf_terms import BlankNode, RdfLiteral
from oxie_linked_data.serialization import document_graph, serialize_dataset, serialize_jsonld, serialize_turtle
from oxie_linked_data.workspace import Workspace, load_workspace


HERE = Path(__file__).resolve().parent
BASIC_INPUTS = (
    'basic/01-garden.md',
    'basic/02-reference-notes.md',
    'basic/03-ordinary.md',
    'basic/04-luna.md',
)
PLAYGROUND_INPUTS = (
    'playground/01-registered-phrases.md',
    'playground/02-marked-predicates.md',
    'playground/03-layouts.md',
    'playground/04-references-and-labels.md',
    'playground/05-french-display.md',
    'playground/06-local-configuration.md',
    'playground/07-unasserted-sentences.md',
    'playground/08-ordinary-document.md',
    'playground/09-late-definitions.md',
    'playground/10-explicit-disambiguation.md',
)
# Explicit file lists keep discovery and site-generator policy out of the library.
SUITES = {
    'basic': ('basic/workspace.yaml', BASIC_INPUTS),
    'garden-rdf': (None, ('garden-rdf/garden.md',)),
    'playground': ('playground/workspace.yaml', PLAYGROUND_INPUTS),
    'references': ('playground/workspace.yaml', (
        'playground/04-references-and-labels.md',
        'playground/05-french-display.md',
        'playground/09-late-definitions.md',
    )),
    'standalone': (None, ('standalone/self-contained.md',)),
    'articles': ('articles/workspace.yaml', (
        'articles/01-seven-samurai.md',
        'articles/02-the-magnificent-seven.md',
        'articles/03-yojimbo.md',
        'articles/04-a-fistful-of-dollars.md',
    )),
    'turning-points': ('archive/turning-points/workspace.yaml', (
        'archive/turning-points/01-haiti-the-price-of-recognition.md',
        'archive/turning-points/02-the-petition-that-counted.md',
        'archive/turning-points/03-apollo-the-alarm-that-did-not-end-the-mission.md',
        'archive/turning-points/04-the-web-became-everyones-project.md',
    )),
    'harbour-mill': ('archive/harbour-mill/workspace.yaml', (
        'archive/harbour-mill/01-a-map-comes-home.md',
        'archive/harbour-mill/02-before-the-repair-cafe-opens.md',
        'archive/harbour-mill/03-reading-the-river.md',
        'archive/harbour-mill/04-cedar-room.md',
    )),
}
# Keep CLI names stable while grouping the refusal fixtures by concern.
FAILURE_GROUPS = {
    'metadata': ('duplicate-yaml-key', 'yaml-alias'),
    'semantics': (
        'invalid-statement', 'ambiguous-relation', 'conflicting-label',
        'conflicting-roles', 'duplicate-role', 'unknown-prefix',
        'predicate-without-mode', 'predicate-in-heading', 'unregistered-wording',
        'wrong-predicate', 'non-english-statements', 'unsupported-phrase',
    ),
    'markdown': (
        'unsupported-source', 'raw-html', 'math', 'strikethrough',
        'triple-emphasis', 'class-attribute', 'nested-list',
    ),
}
FAILURES = {name: f'failures/{group}/{name}.md'
            for group, names in FAILURE_GROUPS.items() for name in names}


def read_document(name: str) -> DocumentInput:
    '''Split the demo's YAML front matter without changing its body or header.'''
    with (HERE / name).open(encoding='utf-8', newline='') as stream:
        text = stream.read()
    lines = re.findall(r'[^\r\n]*(?:\r\n|[\r\n])|[^\r\n]+$', text)
    # Delimiters start a line; an indented --- belongs to a YAML block scalar.
    if not lines or lines[0].rstrip(' \t\r\n') != '---':
        return DocumentInput(name, text)
    for index in range(1, len(lines)):
        if lines[index].rstrip(' \t\r\n') == '---':
            return DocumentInput(name, ''.join(lines[index + 1:]), ''.join(lines[1:index]))
    raise ValueError(f'{name}: YAML front matter has no closing delimiter')


def publish(output: Path, payloads: Mapping[str, str]) -> None:
    '''Replace one suite's output directory only after every file is written.

    Files go to a sibling staging directory first, so a failed write leaves the
    previous set intact and readers never see new and old files side by side.
    Files that the latest compilation no longer produces are removed.
    '''
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = output.with_name(f'.{output.name}.{uuid4().hex}.tmp')
    previous = staging.with_name(staging.name + '-previous')
    staging.mkdir()
    try:
        for name, content in payloads.items():
            destination = staging / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open('w', encoding='utf-8', newline='') as stream:
                stream.write(content)
        if output.exists():
            output.rename(previous)
        try:
            staging.rename(output)
        except OSError:
            if previous.exists():
                previous.rename(output)
            raise
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    shutil.rmtree(previous, ignore_errors=True)


def json_text(value) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + '\n'


def serialize_article_dataset(batch: MarkdownCompilation, workspace: Workspace,
                              catalogue: Path) -> Tuple[str, int]:
    '''Publish the film catalogue, declared names and sourced Markdown claims as one graph.'''
    try:
        from rdflib import BNode, Graph, Literal, Namespace, URIRef
        from rdflib.namespace import DCAT, DCTERMS, PROV, RDF, RDFS
        from rdflib.plugins.serializers.turtle import TurtleSerializer
    except ModuleNotFoundError as error:
        raise ValueError('The articles dataset requires RDFLib. Run uv sync from the repository root.') from error

    def rdf_term(term):
        if isinstance(term, BlankNode):
            return BNode(term.identifier)
        if isinstance(term, RdfLiteral):
            return Literal(term.value, lang=term.language, datatype=term.datatype, normalize=False)
        return URIRef(term)

    graph = Graph(bind_namespaces='none')
    graph.parse(catalogue, format='turtle')
    programme = Namespace('https://example.org/oxield/')
    schema = Namespace('https://schema.org/')
    labels = list(workspace.labels)
    for document in batch.documents:
        note = (URIRef(document.original.canonical_iri) if document.original.canonical_iri
                else programme[quote(document.source, safe='/')])
        graph.add((programme['film-programme'], DCTERMS.source, note))
        graph.add((note, RDF.type, schema.Article))
        graph.add((note, DCTERMS.identifier, Literal(document.source)))
        metadata = document.analysis.metadata
        if metadata is not None:
            labels.extend(metadata.labels)
            if metadata.subject:
                graph.add((note, schema.about, URIRef(metadata.subject)))
            if metadata.title_label:
                title = metadata.title_label
                graph.add((note, DCTERMS.title, Literal(title.text, lang=title.language)))

        for occurrence in document.assertions:
            triple = occurrence.triple
            subject, predicate, obj = map(rdf_term, (triple.subject, triple.predicate, triple.object))
            graph.add((subject, predicate, obj))
            claim = URIRef(f'{note}#assertion-{occurrence.ordinal}')
            graph.add((claim, RDF.type, RDF.Statement))
            graph.add((claim, RDF.subject, subject))
            graph.add((claim, RDF.predicate, predicate))
            graph.add((claim, RDF.object, obj))
            graph.add((claim, PROV.wasDerivedFrom, note))

    for label in labels:
        graph.add((URIRef(label.iri), RDFS.label, Literal(label.text, lang=label.language)))

    writer = TurtleSerializer(graph)
    writer.topClasses = [DCAT.Dataset, schema.Movie, schema.Person, schema.Article]
    stream = BytesIO()
    writer.serialize(stream, encoding='utf-8')
    return stream.getvalue().decode('utf-8'), len(graph)


def published_inputs(names, public_base):
    docs = tuple(read_document(name) for name in names)
    if public_base is None:
        return docs
    base = urlsplit(public_base)
    if base.scheme not in ('http', 'https') or not base.netloc or '?' in public_base or '#' in public_base:
        raise ValueError('--public-base requires an absolute HTTP(S) directory URL without a query or fragment')
    filenames = [Path(doc.source).with_suffix('.html').name for doc in docs]
    if len(set(filenames)) != len(filenames):
        raise ValueError('included pages have colliding published routes')
    return tuple(replace(doc, canonical_iri=public_base.rstrip('/')+'/'+quote(name))
                 for doc, name in zip(docs, filenames))


def public_graph_files(batch):
    payloads = {}
    graphs = []
    for doc in batch.documents:
        if doc.analysis.metadata is None:
            continue
        graph = document_graph(doc)
        graphs.append(graph)
        prefix = 'linked-data/documents/' + Path(doc.source).stem
        payloads[prefix + '.jsonld'] = serialize_jsonld(graph.triples)
        payloads[prefix + '.ttl'] = serialize_turtle(graph.triples)
    payloads['linked-data/dataset.jsonld'] = serialize_dataset(graphs)
    return payloads


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    available = [key for key, (_, paths) in SUITES.items() if all((HERE / name).is_file() for name in paths)]
    parser.add_argument('--suite', choices=available, default='basic',
                        help='choose an explicit example batch (default: basic)')
    parser.add_argument('--fail', choices=[key for key, path in FAILURES.items() if (HERE / path).is_file()],
                        help='append a deliberately failing input; existing output stays untouched')
    parser.add_argument('--public-base', help='public page directory URL, enabling RDF document and dataset sidecars')
    parser.add_argument('--entity-pages', action='store_true', help='publish entity pages and anchored article Markdown')
    parser.add_argument('--profile', choices=(OUTPUT_PROFILE, EXPANDED_PROFILE), default=OUTPUT_PROFILE)
    parser.add_argument('--shapes', type=Path, help='check the asserted graph against this local SHACL Core Turtle file')
    options = parser.parse_args()
    workspace_name, inputs = SUITES[options.suite]
    names = (*inputs, FAILURES[options.fail]) if options.fail else inputs
    try:
        workspace = (load_workspace((HERE / workspace_name).read_text(encoding='utf-8'),
                                    source=workspace_name) if workspace_name else None)
        if options.entity_pages and not options.public_base:
            raise ValueError('--entity-pages requires --public-base')
        batch = compile_markdown(published_inputs(names, options.public_base), workspace=workspace,
                                 profile=options.profile)
        public_files = public_graph_files(batch) if options.public_base else {}
        # Prose emits IriTriple and Turtle emits RdfTriple; deduplicate by RDF terms.
        triples = tuple({(item.triple.subject, item.triple.predicate, item.triple.object): item.triple
                         for item in batch.assertions}.values())
        bodies = {doc.source: doc.markdown_with_anchors() if options.entity_pages else doc.markdown
                  for doc in batch.documents}
        if options.entity_pages:
            import yaml
            titles = {doc.source: (yaml.safe_load(doc.metadata) or {}).get('Title')
                      for doc in batch.documents if doc.analysis.metadata is not None}
            language = workspace.language if workspace else next(
                (d.analysis.metadata.language for d in batch.documents
                 if d.analysis.metadata and d.analysis.metadata.language), None)
            public_files.update(entity_pages(batch, options.public_base, language=language, titles=titles))
        if options.shapes:
            from oxie_linked_data.validation import validate_shacl
            shapes = options.shapes.resolve()
            report = validate_shacl(triples, shapes.read_text(encoding='utf-8'),
                                    base_iri=shapes.as_uri(), source=str(options.shapes))
            if not report.conforms:
                raise ValueError(report.text)
            public_files['validation.ttl'] = report.turtle
        if options.suite == 'articles':
            turtle, total = serialize_article_dataset(batch, workspace, HERE / 'articles/catalogue.ttl')
            counts = [f'Distinct asserted relationships: {len(triples)}', f'RDF triples in graph.ttl: {total}']
        else:
            turtle = serialize_turtle(triples)
            counts = [f'Distinct triples: {len(triples)}']
    except (OSError, ValueError, SyntaxError) as error:
        print(f'Compilation failed: {error}')
        print('No output files were written. Any previous output is unchanged.')
        return 1

    # All file handling belongs to this example host, outside the core library.
    # Build every payload before writing the demo's generated output files.
    payloads = dict(public_files)
    mentions = []
    diagnostics = []
    summary = [f'Output profile: {batch.profile}', f'Documents: {len(batch.documents)}',
               f'Assertion occurrences: {len(batch.assertions)}', *counts, '']
    for document in batch.documents:
        target = 'markdown/' + Path(document.source).name
        header = document.metadata
        prepared = bodies[document.source]
        if header:
            prepared = '---\n' + header + ('' if header.endswith('\n') else '\n') + '---\n' + prepared
        payloads[target] = prepared
        summary.append(f'{document.source} -> {target}')
        summary.append(f'  {len(document.mentions)} mentions; {len(document.assertions)} assertions; '
                       f'{len(document.diagnostics)} diagnostics')
        mentions.append({'source': document.source, 'mentions': [
            {**{k: v for k, v in asdict(item).items() if k != 'authored_anchor' or v is not None},
             'authored': document.original.body[item.start:item.end]}
            for item in document.mentions]})
        diagnostics.extend({'type': type(item).__name__, **asdict(item)} for item in document.diagnostics)
    summary.extend(('', 'Assertions (repeated triples retain their separate occurrences):'))
    for item in batch.assertions:
        triple = item.triple
        summary.extend((f'  {item.source}, occurrence {item.ordinal}',
                        f'    subject:   {triple.subject}',
                        f'    predicate: {triple.predicate}',
                        f'    object:    {triple.object}'))
    summary.extend(('', f'Diagnostics: {len(diagnostics)}'))
    for item in diagnostics:
        message = item.get('message', '')
        if item['type'] == 'PrefixOverride':
            message = (f'prefix {item["prefix"]!r}: {item["inherited"]} -> '
                       f'{item["replacement"]} in this document')
        summary.append(f'  {item["source"]}: {item.get("code", item["type"])}: {message}')
    payloads['graph.ttl'] = turtle
    payloads['assertions.json'] = json_text([asdict(item) for item in batch.assertions])
    payloads['mentions.json'] = json_text(mentions)
    payloads['diagnostics.json'] = json_text(diagnostics)
    summary.extend(('', 'RDF graph: graph.ttl (Turtle)',
                    'Occurrence provenance: assertions.json'))
    if options.suite == 'articles':
        summary.extend(('Dataset catalogue: articles/catalogue.ttl',
                        'SPARQL queries: articles/remake-scores.rq, articles/release-calendar.rq'))
    payloads['summary.txt'] = '\n'.join(summary) + '\n'
    if options.suite in ('playground', 'references'):
        payloads['markdown/diagram.svg'] = (HERE / 'playground/diagram.svg').read_text(encoding='utf-8')

    output = HERE / 'output' / options.suite
    try:
        publish(output, payloads)
    except (OSError, ValueError) as error:
        print(f'Writing output failed: {error}')
        print('Any previous output is unchanged.')
        return 1
    print(payloads['summary.txt'])
    print(f'Open the prepared Markdown and data in: {output}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
