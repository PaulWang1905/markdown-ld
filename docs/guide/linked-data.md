# Export linked data

A compilation keeps two views of the facts: every **occurrence**, each time an
author stated a fact, and the **graph**, which holds each distinct fact once.
This page shows how to serialize the graph and how to trace any fact back to
the Markdown that stated it.

| You need | Use |
| --- | --- |
| Every statement of a fact, including repeats, with its location | `document.assertion_sources` |
| The passages that mention one resource | `batch.backlinks(iri)` |
| A graph of all stated facts in the batch | `serialize_turtle` or `serialize_jsonld` on `batch.assertions` |
| Everything one page states or mentions | `document_graph(document)` |
| A dataset you can query by page and by origin | `serialize_dataset` with one graph per page |

The examples compile one page that states the same fact twice, in two forms:

```python
from markdown_ld.compiler import DocumentInput
from markdown_ld.markdown_output import compile_markdown
from markdown_ld.workspace import load_workspace

workspace = load_workspace('''
version: 1
language: en
prefixes:
  "": "https://example.org/animals#"
  ont: "https://example.org/vocab#"
terms:
  ":felix": {labels: {en: Felix}}
  ":garden": {labels: {en: "the garden"}}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in]}
''', source='workspace.yaml')

first = ':felix is in :garden.'
second = '[Felix](:felix) [is in](ont:locatedIn){.predicate} :garden.'
page = DocumentInput(
    'observations.md',
    first + '\n\n' + second,
    'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}',
    canonical_iri='https://example.org/notes/observations.html',
)
batch = compile_markdown([page], workspace=workspace)
observations = batch.documents[0]
```

The `canonical_iri` is the address where the page will be published. It is
needed for page graphs, backlinks and relative IRIs in Turtle blocks, and must
not contain a fragment.

## Serialize the facts

`serialize_turtle` writes each distinct triple once, with full IRIs, in a
stable order. Write the string to a `.ttl` file as UTF-8:

```python
from markdown_ld.serialization import serialize_jsonld, serialize_turtle

facts = [item.triple for item in batch.assertions]
assert len(facts) == 2   # two occurrences of one fact
assert serialize_turtle(facts) == (
    '<https://example.org/animals#felix> <https://example.org/vocab#locatedIn> '
    '<https://example.org/animals#garden> .\n'
)
jsonld = serialize_jsonld(facts)   # expanded JSON-LD that needs no remote context
```

Both serializers are deterministic. They need no extra, and they keep literal
values, language tags, datatypes and blank nodes from Turtle blocks.

## Build a page graph

`document_graph` collects what one page states and what it mentions. Each
distinct resource referenced in the prose gets a `https://schema.org/mentions`
edge from the page:

```python
from markdown_ld.serialization import document_graph

graph = document_graph(observations)
assert graph.iri == 'https://example.org/notes/observations.html'
assert len(graph.assertions) == 1        # the fact, once
assert len(graph.mentions) == 2          # mentions of Felix and the garden
embedded = serialize_jsonld(graph.triples)   # for a <script type="application/ld+json"> block
```

Mentions are kept apart from assertions because a mention is not a claim about
the resource. A page with no `canonical_iri` can pass one with
`document_graph(document, iri=…)`.

## Publish a dataset

`serialize_dataset` takes one page graph per page and writes JSON-LD with
named graphs. Each page gets an `#assertions` graph for its facts and a
`#mentions` graph for generated edges, and the default graph records which page
each came from with `prov:wasDerivedFrom`:

```python
import json

from markdown_ld.serialization import serialize_dataset

dataset = json.loads(serialize_dataset([graph]))
assert [node['@id'] for node in dataset] == [
    'https://example.org/notes/observations.html#assertions',
    'https://example.org/notes/observations.html#mentions',
]
```

Blank nodes are kept separate per page and labelled from the graph's
structure, so the output does not change when you reorder pages, blocks or
statements.

## Trace a fact to its Markdown

Each occurrence records its character range and line in the original body and
the form that stated it:

```python
rows = [(row.line, row.syntax, observations.original.body[row.start:row.end])
        for row in observations.assertion_sources]
assert rows == [(1, 'registered', first), (3, 'marked', second)]
```

Ranges are half-open Unicode character offsets into the body you supplied, and
lines count from one. If the file has a YAML header, add its lines to get a
line in the file. Every triple from one Turtle block shares the block's range
and has the syntax `turtle`. An annotated sentence has `rdfa`.

To check later that a saved range still points at the same text, store
`observations.provenance` with it. It holds SHA-256 digests of the body,
header, workspace and assertion configuration, and the parser versions:

```python
record = observations.provenance
assert len(record.body_digest) == 64
assert record.workspace_digest == workspace.content_digest
```

## Link back from a resource

`backlinks` finds every visible mention of one resource across the batch, in
reading order. Each link carries the source range and, for a page with a
`canonical_iri`, an address that includes the occurrence's fragment ID:

```python
links = batch.backlinks('https://example.org/animals#felix')
assert [link.document.original.body[link.mention.start:link.mention.end] for link in links] == [
    ':felix', '[Felix](:felix)']
assert links[0].href == 'https://example.org/notes/observations.html#markdown-ld-mention-1'
```

Publish the page with [`markdown_with_anchors()`](markdown-output.md#publish-fragment-targets)
or with [anchored HTML](html.md) so that these fragments exist.
