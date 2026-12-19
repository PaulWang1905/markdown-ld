# Markdown-LD

Markdown-LD is a Python library that compiles annotated Markdown and optional
shared definitions into ordinary Markdown and structured linked-data
assertions. Any regular Markdown renderer or static site generator can display
the prepared documents. An HTML rendering API is also available.

For example, `:felix is in :garden.` can become `Felix is in the garden.`
and produce a location triple when the identifiers, display labels, and relation
phrase are configured. Entity mentions alone do not create a relationship.

Markdown-LD is experimental. The supported syntax and API limits are described below.

## Install

```bash
python -m pip install markdown-ld
```

The import package is `markdown_ld`. Markdown-LD requires Python 3.9 or newer
and depends on Python-Markdown, PyYAML and markdown-it-py. Optional extras add
these features:

| Extra | Installs | Needed for |
| --- | --- | --- |
| `rdf` | PyOxigraph | Turtle in `markdown-ld` fences |
| `markdown` | PyMdown Extensions | The `portable-markdown-v2` output profile |
| `shacl` | pySHACL, RDFLib and PyOxigraph | `validate_shacl` |

Install all three with `python -m pip install 'markdown-ld[rdf,markdown,shacl]'`.

## Compile Markdown and linked data

Start an interactive Python session and paste the example below. The later
Python examples use the same session.

A workspace defines namespaces, shared display labels, and the relation phrases
that may assert a triple. A document enables linked data in its header. Matching registered phrases or
marked predicate links also requires a sentence mode.

```python
from markdown_ld.compiler import DocumentInput
from markdown_ld.markdown_output import compile_markdown
from markdown_ld.workspace import load_workspace

workspace = load_workspace('''version: 1
language: en
prefixes: {"": "https://example.org/#", ont: "https://example.org/vocab#"}
terms:
  ":felix": {labels: {en: Felix}}
  ":garden": {labels: {en: "the garden"}}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in]}
''', source='workspace.yaml')

document = DocumentInput(
    'cats.md',
    ':felix is in :garden.',
    'Title: Cats\nLinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}',
)
batch = compile_markdown([document], workspace=workspace)
result = batch.documents[0]

assert result.markdown == 'Felix is in the garden.'
assert result.metadata == 'Title: Cats\n'
triple = result.assertions[0].triple
assert triple.subject == 'https://example.org/#felix'
assert triple.predicate == 'https://example.org/vocab#locatedIn'
assert triple.object == 'https://example.org/#garden'
```

Here, the workspace maps `is in` to `ont:locatedIn`. “Felix” and “the
garden” are display labels. The expanded IRIs identify the resources.

`DocumentInput` takes a source identifier, Markdown body, optional raw YAML
header string, and optional public `canonical_iri`. Your application reads files and separates the header from the
body. Markdown-LD processes the supplied strings and returns results without reading
or writing files. A workspace on its own does not enable document semantics.

Each compiled document contains prepared `markdown`, a separate `metadata`
header with `LinkedData` removed, original statement analysis, semantic mentions,
diagnostics, and body edits. Unrelated metadata and authored Markdown outside
the consumed syntax are retained. `result.original` keeps the input snapshot.
The host owns front-matter delimiters, output files, and website generation.

Assertions are structured Python records with provenance. Use `serialize_turtle`
to turn their triples into standard RDF text. Display text is never fed back
into statement analysis. A fatal error returns no partial batch.

## Share labels across documents

An entity's name can be declared in another included document, even after the
document that uses it. Compile the complete set of inputs together.
Using the workspace and document metadata from the example above:

```python
claim = DocumentInput('luna.md', ':luna is in :garden.', document.metadata)
names = DocumentInput(
    'names.md',
    '',
    'Title: Luna\nLinkedData: {version: 1, subject: ":luna"}',
)

batch = compile_markdown([claim, names], workspace=workspace)
assert batch.documents[0].markdown == 'Luna is in the garden.'
```

The catalogue combines workspace labels, document declarations, bound titles,
explicit SKOS preferred labels, RDFS labels and eligible authored link text. Missing labels retain the authored identifier;
conflicting preferred labels raise an error. Explicit link wording stays as
written. Display substitutions never change the triple's identifiers.

The compiler collects labels, validates every original document, and rewrites
only source ranges it can verify. Semantic links keep their authored wording,
with absolute IRI destinations; consumed `.entity`, `.predicate` and `.ordinary`
markers are removed. Protected code and examples remain authored text.

## Export an RDF graph

The compiler keeps individual occurrences as well as the facts they express.

| Output you need | Input to use |
| --- | --- |
| Every time an author states a fact, including repetitions | Read `result.assertion_sources`. Each record carries the occurrence and its location in the original body. |
| Every passage that mentions a particular entity | Call `batch.backlinks(expanded_iri)` for the authored source ranges and links to anchored HTML. |
| A graph of the facts the authors stated across a batch | Pass the triples from `batch.assertions` to `serialize_turtle` or `serialize_jsonld`. |
| Everything one page states or mentions | Call `document_graph(result)` with the page's canonical IRI on the input, then serialize `graph.triples`. |
| A dataset you can query by page and by origin of a fact | Pass one `DocumentGraph` per page to `serialize_dataset`. Each page needs a distinct canonical IRI. |

[Turtle](https://www.w3.org/TR/turtle/) is a standard RDF serialization. Export
the assertions from the batch above:

```python
from markdown_ld.serialization import serialize_turtle

turtle = serialize_turtle(item.triple for item in batch.assertions)
assert turtle == (
    '<https://example.org/#luna> <https://example.org/vocab#locatedIn> '
    '<https://example.org/#garden> .\n'
)
```

Write the returned string to a `.ttl` file using UTF-8.

The serializer uses full absolute IRIs, retains their exact spelling and writes
each distinct triple once in deterministic order. `batch.assertions` still
contains every original occurrence and its provenance. The document graph also exports
entity mentions. Display labels become graph facts only when explicitly asserted.

### A complete document graph

The following example uses the RDF extra. Its four authored triples and two
entity mentions make the six-triple garden graph.

```python
from markdown_ld.serialization import document_graph, serialize_dataset, serialize_jsonld

garden = DocumentInput(
    'garden.md',
    'There is a [cat](:felix) in the [garden](:garden).\n\n'
    '```markdown-ld\n'
    ':felix a ont:Cat ; ont:locatedIn :garden ; '
    '<http://www.w3.org/2000/01/rdf-schema#label> "Felix"@en .\n'
    ':garden a ont:Place .\n```',
    'LinkedData: {version: 1}',
    canonical_iri='https://example.org/post/garden.html',
)
article = compile_markdown([garden], workspace=workspace).documents[0]
graph = document_graph(article)
assert (len(article.assertions), len(graph.assertions), len(graph.mentions)) == (4, 4, 2)
assert 'markdown-ld' not in article.markdown
garden_jsonld = serialize_jsonld(graph.triples)
garden_turtle = serialize_turtle(graph.triples)
dataset_jsonld = serialize_dataset([graph])
```

Each `markdown-ld` fence starts with its document's namespace bindings and public
base IRI. A fence can also declare its own Turtle base or prefixes. Relative
IRIs require a base. The parser uses the supplied text offline. Language tags,
typed literals, numeric lexical forms, lists and fence-scoped blank nodes
survive export. Every emission retains an occurrence, including repeated
facts. Plain `turtle` fences and marked blocks inside code examples stay visible.

`document_graph` accepts a published HTTP(S) document IRI without a fragment,
from the input or its `iri=` keyword. Supply `canonical_iri` at compilation
time when a Turtle fence uses relative IRIs that need the page as their base.
The graph builder's `iri=` keyword sets the identity of the exported page
after parsing. Each distinct entity referenced in the prose gets a
`https://schema.org/mentions` edge from that page. A predicate link in a
sentence supplies the relationship and has its own source occurrence.
`serialize_dataset` puts authored facts in `#assertions`, generated edges in
`#mentions`, and their `prov:wasDerivedFrom` statements in the default graph.
It scopes blank nodes to their document, then labels them from the
surrounding graph structure, so the output does not depend on authored labels,
fence order or document order. A blank-node structure too symmetric for a
bounded search still gets valid, distinct labels, which may then follow input
order. All JSON-LD output uses expanded identifiers and needs no remote context.

## Markdown output profile

The initial `portable-markdown-v1` profile supports paragraphs, headings,
lists (including explicit nested items indented four columns per level),
emphasis, tables, inline code, fenced/indented code, inline
links, full, collapsed and shortcut reference links, and dot role markers in layouts that can be
mapped reliably. Generated label punctuation is encoded as character references
so it remains plain text when another Markdown processor reads it.

For example, `[Felix][cat]` can refer to a single-line definition
`[cat]: :felix "Cat title"` earlier or later in the document. Put definitions
together in a separate paragraph. The compiler expands the definition once
and records a source range for each semantic use. If an image or an
`.ordinary` link shares the definition, the compiler expands the semantic
uses inline so the other uses keep their original destination and title.
Both `[Felix][]` and `[Felix]` can use the definition `[Felix]: :felix`.

This profile uses Python-Markdown with `fenced_code`, `tables` and `attr_list`.
It does not accept arbitrary extension settings. Active documents with raw HTML,
multiline, missing or duplicate reference definitions, math delimiters, strikethrough, triple emphasis,
free-standing attribute lists, `class=` link attributes, or ambiguous source
layouts raise `MarkdownOutputError`. Other bracket forms and unescaped `<`, `$`,
or braces in prose are also refused by this conservative scanner. Flow-style
metadata roots and YAML anchors are refused; aliases retain the metadata
loader's rejection. These are explicit export
limits, not new restrictions on the existing HTML APIs. Documents without
LinkedData activation pass through unchanged.

With the `markdown` extra installed, select `portable-markdown-v2` to use nested list
continuations, triple emphasis, strikethrough, inline and display math, terminal
footnote definitions, multiline reference titles and link roles in a lowercase
`class=` attribute. Math and code keep their authored text. Footnote definitions
go after the main text so occurrence ranges stay in reading order. A footnote
defined inside another footnote's text raises `MarkdownFootnoteError`, because
Python-Markdown cannot render it. The same source-range and rendering checks
apply to both profiles.

```python
marked_up = DocumentInput('note.md', '~~:felix~~ and $:garden$.', document.metadata)
expanded = compile_markdown([marked_up], workspace=workspace, profile='portable-markdown-v2')
assert expanded.documents[0].markdown == '~~Felix~~ and $:garden$.'
assert len(expanded.documents[0].mentions) == 1
```

## Trace a fact back to its Markdown

A registered phrase takes its predicate from the workspace. A marked sentence
names the predicate on a link and uses wording registered for that predicate.
The example below expresses the same fact both ways. The document graph has
one authored fact, and an editor can still take its reader to either sentence.

```python
from markdown_ld.serialization import document_graph

first = ':felix is in :garden.'
second = '[Felix](:felix) [is in](ont:locatedIn){.predicate} :garden.'
observations = DocumentInput(
    'observations.md', first + '\n\n' + second, document.metadata,
    canonical_iri='https://example.org/page/observations.html',
)
observations_batch = compile_markdown([observations], workspace=workspace)
page = observations_batch.documents[0]
assert len(document_graph(page).assertions) == 1
assert [
    (row.line, row.syntax, page.original.body[row.start:row.end])
    for row in page.assertion_sources
] == [(1, 'registered', first), (3, 'marked', second)]

links = observations_batch.backlinks('https://example.org/#felix')
assert [link.document.original.body[link.mention.start:link.mention.end]
        for link in links] == [':felix', '[Felix](:felix)']
assert links[0].href == observations.canonical_iri + '#' + links[0].mention.anchor
```

Backlinks match the exact expanded IRI of a visible entity mention across the
supplied documents. Repeated mentions yield separate links in reading order.
Publish with `render_statements(..., anchors=True)` to make their fragments
navigable. A local document without a canonical IRI still has its complete
source range and returns `None` for `href`. To look up the source of a
predicate or a fact stated inside a Turtle fence, use the assertion records.

Give a semantic link a durable target with `[Felix](:felix){#first-cat}`.
For an explicitly annotated sentence, put `#resting` or `id="resting"` beside
`about`, `property` and `resource`. The occurrence exposes `authored_anchor`.
Backlinks prefer that ID, so inserting an earlier mention leaves the public
address intact. Generated occurrence IDs count within one compilation. Each
authored ID must be unique in its document; a repeated ID raises
`rendering.AnchorError`. For a Markdown-based host, publish
`page.markdown_with_anchors()` to include fragment targets in the prepared
article. The method checks that each generated target survives rendering.

Slice the original Python string with `[start:end]`. The start is inclusive,
the end is exclusive, and both count Unicode characters from the beginning of
the body. The line number starts at one. Include the header and its delimiters
when translating a body line to a line in a complete file. A whole-sentence
annotation has syntax `rdfa`. All triples emitted by one Turtle fence have
syntax `turtle` and share its source range. Each has its own
`occurrence.ordinal` within the document.

Store the body and header alongside their `page.provenance.body_digest` and
`metadata_digest` if your application saves positions for later use. These
SHA-256 digests identify the input strings. The record also includes
`workspace_digest`, `configuration_digest` and `parser_versions` so a
maintainer can check which workspace and parsing rules produced the facts.
Documents with linked data disabled pass through with `provenance=None`.

## Validate the asserted graph

With the `shacl` extra installed, pass Turtle shapes directly to
`validate_shacl`. The example checks that Felix has at least one location.
A failed constraint returns `conforms=False` with a human-readable report and
a Turtle report. The Turtle report is identical across runs; the order of
results in the readable report can vary.
Malformed shapes raise `ValueError`. pySHACL also writes their details to
stderr; set `logging.getLogger('pyshacl-validate').disabled = True` to
silence it. Supply `base_iri` when the shapes use
relative IRIs. This adapter uses local SHACL Core shapes and disables imports,
inference and executable extensions. [W3C SHACL Core](https://www.w3.org/TR/shacl/#core-components)

```python
from markdown_ld.validation import validate_shacl

shapes = '''@prefix sh: <http://www.w3.org/ns/shacl#> .
<urn:location-check> a sh:NodeShape ; sh:targetNode <https://example.org/#felix> ;
    sh:property [ sh:path <https://example.org/vocab#locatedIn> ; sh:minCount 1 ] .'''
report = validate_shacl((row.triple for row in observations_batch.assertions), shapes)
assert report.conforms and 'ValidationReport' in report.turtle
assert not validate_shacl([], shapes).conforms
```

## Render HTML directly

The existing HTML renderer remains available, including caller-selected Markdown
extensions:

```python
from markdown_ld.rendering import render_statements

rendered = render_statements(document, workspace=workspace)
assert rendered.html == '<p><span>Felix</span> is in <span>the garden</span>.</p>'
```

An author can declare subject, predicate and object on one complete sentence.
This form uses the document or workspace language `en` and works without a
phrase registry. The initial boundary validator accepts simple English
declarative clauses such as “Felix is in the garden”, “The garden contains
Felix” and “In the garden, Felix is resting”, each with its terminal period.
The three attributes supply all roles. Nested statement annotations, missing
roles, fragments and multiple sentences raise an error.
If the wording contains a negation word such as *not*, *never*, *no*, *nobody*
or *nothing*, the explicit attributes still assert the triple and the compiler
emits an `rdfa_wording` diagnostic. For example, marking “Felix is not in the
garden.” with a positive location property would still publish a positive
location. Leave a denial in ordinary prose when that positive fact would be
wrong. The attributes assert wherever the span appears, including inside a
block quote, while registered and marked sentences inside a quote never assert.

```python
explicit = DocumentInput(
    'observation.md',
    '[In the garden, Felix is resting.]'
    '{about=":felix" property="ont:locatedIn" resource=":garden"}',
    'LinkedData: {version: 1}',
)
assert compile_markdown([explicit], workspace=workspace).documents[0].markdown == 'In the garden, Felix is resting.'
html = render_statements(explicit, workspace=workspace, rdfa=True, anchors=True).html
assert 'property="https://example.org/vocab#locatedIn"' in html
```

Authored RDFa spans retain their expanded attributes in HTML. Passing
`rdfa=True` also emits RDFa for accepted registered and marked sentences.
With `anchors=True`, each visible prose assertion and semantic reference gets
a fragment identifier matching its compiled source record's `anchor` property.
Use the same Markdown profile and workspace for both calls. IDs are local to
a compilation and can change after edits. Turtle occurrences point to the
consumed source fence.

## Display references throughout a document

The statement renderer also labels bare references in ordinary prose, emphasis,
headings, quotes, lists, and tables. For example, using the workspace above:

```python
notes = DocumentInput('notes.md', 'Notes about **:felix**.', document.metadata)
displayed = render_statements(notes, workspace=workspace)
assert displayed.html == '<p>Notes about <strong><span>Felix</span></strong>.</p>'
assert displayed.assertions == ()
assert displayed.reference_labels[0].label.text == 'Felix'
```

Rejected sentence candidates can display labels too; changing their display
does not make them assertions. Code, math, escapes, URLs, attributes, images,
and authored link wording retain the reference parser's protections.

Accepted statements still use the stricter controlled label rules. A label such
as `Dr. Felix` displays in ordinary prose, but retains the authored identifier
with a diagnostic inside an accepted statement. Generated labels are plain text,
never Markdown or input to sentence analysis.

## API overview

| Function | Purpose |
| --- | --- |
| `markdown_output.compile_markdown` | Compile a batch into ordinary Markdown, retained metadata, mentions, assertions, diagnostics and a shared catalogue using the selected export profile. |
| `validation.validate_shacl` | Validate supplied triples against local Turtle shapes and return a conformance decision and a report. |
| `serialization.serialize_turtle`, `serialize_jsonld` | Serialize a single graph of IRI, literal and blank-node RDF terms. |
| `serialization.document_graph`, `serialize_dataset` | Build a document graph and export multiple documents as named JSON-LD graphs with provenance. |
| `preparation.prepare_catalog` | Collect shared labels and per-document collection diagnostics from supplied inputs. |
| `compiler.compile_references` | Render a batch of reference-only documents using shared labels. Sentence modes are rejected. |
| `analysis.analyze_statements` | Return sentence candidates, assertion occurrences, and diagnostics without HTML. |
| `rendering.render_statements` | Render one document and return its statement analysis and applied display labels. |

These modules live under `markdown_ld`. Rebuild the catalogue from the
current inputs after documents change; collection does not retain earlier state.
Malformed explicit markup and invalid configuration raise errors. Diagnostics
describe unsupported unmarked input and display fallbacks.

`render_statements` retains controlled statement choices in `result.labels`.
Other automatic choices appear in `result.reference_labels`, with the original
identifier, expanded IRI, selected text, and declaration sources. Their ordinals
count bare occurrences in parsed tree order, including accepted statement slots;
they are not Markdown source offsets or a complete list of semantic links.
Its `result.mentions` additionally provides all parsed semantic bare references
and links in tree order, with final bare display choices. These mention ordinals
count both kinds of reference and are not source offsets.

## Supported syntax and limits

- Sentence extraction supports the English phrases `advised`, `assembled`,
  `co-authored`, `describes`, `features`, `founded`, `has cinematography by`,
  `has music by`, `is based on`, `is in`, `is located in`, `issued`,
  `presented`, `proclaimed`, `signed`, `was directed by`, `was edited by`,
  `was followed by`, `was published by`, `was written by` and `worked at`.
  Each phrase requires a configured predicate and a complete `subject relation object.`
  sentence in a paragraph or list item, with semantic references for the subject
  and object. The final ASCII period must immediately follow the object reference
  and be followed by whitespace or the end of the container.
- Ordinary sentences can share a paragraph with claims. Under the
  `controlled-periods-v2` boundary profile, a period after a word, followed by
  whitespace, also ends a sentence. A period after a single letter or a common
  abbreviation such as `Dr.`, `Mr.`, `No.` or `etc.` is refused, so
  `Mr. :felix is in :garden.` never yields a claim. A capitalised word
  matches the list in any case (`Cf.`, `Ibid.`), and an all-capital word must
  be a personal title or rank (`MR.`, `SGT.`), so `CA.` and `NO.` end
  sentences. An all-lowercase word must be a listed lowercase form, so `no.`
  and `sat.` still end sentences. `al` counts only in `et al.`, so `Al.` ends
  one too. The list
  cannot cover every abbreviation, and a neighbouring sentence is never read as
  a qualifier: `:felix is in :garden. Allegedly.` still asserts the location.
  Write a doubted or negated relationship as ordinary prose, not as a
  supported claim sentence. Prose may use commas,
  semicolons, colons, dashes and apostrophes inside words. Questions,
  exclamations, ellipses, quotes and brackets make the paragraph unsupported.
  Every sentence keeps its whole text: `:felix is in :garden today.` is
  rejected, not shortened. Sentences without references do not count as
  candidates, so editing them leaves claim ordinals unchanged. Unmarked
  refusals become diagnostics; refusals in a paragraph with a `.predicate`
  marker are errors.
- The `registered_phrases` mode uses configured phrase mappings. The `marked`
  mode requires a predicate link marked with `.predicate`; that wording must
  still match a configured phrase. Neither mode interprets arbitrary natural
  language or infers missing predicates.
- The HTML statement renderer handles one document. Supply a catalogue from
  `prepare_catalog` for labels from other documents or authored body links. This
  lower-level preparation collects names without validating sentence grammar;
  `compile_markdown` additionally validates and prepares the complete batch.
- Sentence roles resolve to HTTP(S) IRIs. Turtle fences accept absolute RDF IRIs
  with other schemes, typed and language-tagged literals, and blank nodes.
  `rdf_terms.RdfTriple`, `RdfLiteral` and `BlankNode` are available for callers
  building RDF in Python. The original `statements.IriTriple` API retains its
  HTTP(S) validation.
- In the HTML renderer, raw HTML blocks stay exactly as written. A paragraph,
  list item, table cell or heading that contains inline raw HTML states no
  facts and keeps its bare references as written, with a `raw_html`
  diagnostic; the rest of the document is processed normally, including RDFa
  and anchors. A marked predicate or an RDFa sentence beside inline raw HTML
  is an error rather than being dropped. The portable Markdown profiles
  reject raw HTML.
- The HTML APIs take `tab_length`, the columns of one indentation level, so a
  host that converts with a non-default value (Oxie uses 2) has nested lists
  read the way it renders them. The portable profiles always use 4.
- Removing a `markdown-ld` fence keeps the surrounding lists, quotes and
  paragraphs as CommonMark reads them. The compiler checks this, and when a
  removal would merge or move neighbouring blocks, such as two lists the
  fence separated, it stops and names the fence. When a fence opens a list
  item, the item's next line moves onto the marker line; if that line is
  indented further or is a rule, the compiler asks you to restructure the item.

## Development

From a checkout of the source repository, install the locked development
environment with [uv](https://docs.astral.sh/uv/) and run the offline tests:

```bash
uv sync --locked
.venv/bin/python -m unittest discover -s tests
```

The development environment includes all three extras. To use pip instead,
run `python -m pip install -e '.[test]'`.

The user guide in `docs/` is built with Zensical. Preview it with
`uv sync --group docs` and `.venv/bin/zensical serve`; its examples run as
part of the test suite.

The repository and source distribution include two example collections and
their runner. Run the basic collection with
`.venv/bin/python examples/markdown_pipeline/run.py`. It writes prepared
Markdown, Turtle and provenance to `examples/markdown_pipeline/output/basic/`.

The `garden-rdf` suite builds the six-triple garden article with public
Turtle, JSON-LD and named dataset files. With `--entity-pages`, it also
publishes a catalogue and one page per named entity that is mentioned in prose
or used as the subject or object of an assertion. Each page lists every
occurrence, including repeated mentions. Statements from a Turtle fence link
to the article and show the authored line number. The article Markdown,
catalogue and graph files are built together, and a failing shapes check
leaves the previous publication in place.

```bash
.venv/bin/python examples/markdown_pipeline/run.py --suite garden-rdf \
  --public-base https://example.org/page/ --entity-pages \
  --shapes examples/markdown_pipeline/garden-rdf/shapes.ttl
```

`examples/markdown_pipeline/build_oxie.py` shows a downstream host. It builds
the prepared pages with Oxie, the static site generator Markdown-LD was
extracted from, routes local article links and embeds each page's JSON-LD.
Run it with the Python environment of an Oxie checkout and an empty
destination directory, then open
`garden-site/docs/linked-data/entities/index.html` to follow a backlink into
the built garden article:

```bash
demo=examples/markdown_pipeline/output/garden-rdf
../oxie/.venv/bin/python examples/markdown_pipeline/build_oxie.py garden-site \
  "$demo/markdown/garden.md" --linked-data "$demo/linked-data"
```

## License

Markdown-LD is free software: you can redistribute it and/or modify it under
the terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later
version.

Markdown-LD is distributed in the hope that it will be useful, but WITHOUT ANY
WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR
A PARTICULAR PURPOSE. See the GNU General Public License for more details. The
full text is in the `LICENSE` file distributed with the package.
