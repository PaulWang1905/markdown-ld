# Oxield

Oxield is a Python library that compiles annotated Markdown and optional shared
definitions into ordinary Markdown and structured linked-data assertions. A
regular Markdown consumer, including Oxie, can render the prepared documents.
An HTML rendering API is also available.

For example, `:felix is in :garden.` can become `Felix is in the garden.`
and produce a location triple when the identifiers, display labels, and relation
phrase are configured. Entity mentions alone do not create a relationship.

Oxield is experimental. The supported syntax and API limits are described below.

## Install from source

From the repository root:

```bash
uv sync
```

Run Python scripts in this environment with `uv run python your_script.py`.
Alternatively, install the checkout into an existing Python environment with
`python -m pip install .`.

The distribution is named `oxield` and the Python import package is
`oxie_linked_data`. The package declares Python 3.9 or newer and depends on
Python-Markdown, PyYAML and markdown-it-py.
For authored Turtle fences and named datasets containing blank nodes, install
the RDF extra with `python -m pip install '.[rdf]'`. It supplies PyOxigraph
for parsing Turtle and RDFLib for canonicalizing blank nodes across named
graphs. Install `.[markdown]` for the expanded Markdown profile or `.[shacl]`
for offline graph validation. The development environment includes all three extras.

## Compile Markdown and linked data

Start `uv run python` in the checkout and paste the example below. The later
Python examples use the same session.

A workspace defines namespaces, shared display labels, and the relation phrases
that may assert a triple. A document enables linked data in its header. Matching registered phrases or
marked predicate links also requires a sentence mode.

```python
from oxie_linked_data.compiler import DocumentInput
from oxie_linked_data.markdown_output import compile_markdown
from oxie_linked_data.workspace import load_workspace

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
body. Oxield processes the supplied strings and returns results without reading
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
from oxie_linked_data.serialization import serialize_turtle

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
from oxie_linked_data.serialization import document_graph, serialize_dataset, serialize_jsonld

garden = DocumentInput(
    'garden.md',
    'There is a [cat](:felix) in the [garden](:garden).\n\n'
    '```oxie-rdf\n'
    ':felix a ont:Cat ; ont:locatedIn :garden ; '
    '<http://www.w3.org/2000/01/rdf-schema#label> "Felix"@en .\n'
    ':garden a ont:Place .\n```',
    'LinkedData: {version: 1}',
    canonical_iri='https://example.org/post/garden.html',
)
article = compile_markdown([garden], workspace=workspace).documents[0]
graph = document_graph(article)
assert (len(article.assertions), len(graph.assertions), len(graph.mentions)) == (4, 4, 2)
assert 'oxie-rdf' not in article.markdown
garden_jsonld = serialize_jsonld(graph.triples)
garden_turtle = serialize_turtle(graph.triples)
dataset_jsonld = serialize_dataset([graph])
```

Each `oxie-rdf` fence starts with its document's namespace bindings and public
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
It assembles blank nodes in document scope before assigning canonical dataset
labels. All JSON-LD output uses expanded identifiers and needs no remote context.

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

With `.[markdown]` installed, select `portable-markdown-v2` to use nested list
continuations, triple emphasis, strikethrough, inline and display math, terminal
footnote definitions, multiline reference titles and link roles in a lowercase
`class=` attribute. Math and code keep their authored text. Footnote definitions
go after the main text so occurrence ranges stay in reading order. The same
source-range and rendering checks apply to both profiles.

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
from oxie_linked_data.serialization import document_graph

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
authored ID must be unique in its document. For a Markdown-based host, publish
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

Install `.[shacl]` and pass Turtle shapes directly to `validate_shacl`.
The example checks that Felix has at least one location. A failed constraint
returns `conforms=False` with a human-readable report and a Turtle report.
Malformed shapes raise `ValueError`. Supply `base_iri` when the shapes use
relative IRIs. This adapter uses local SHACL Core shapes and disables imports,
inference and executable extensions. [W3C SHACL Core](https://www.w3.org/TR/shacl/#core-components)

```python
from oxie_linked_data.validation import validate_shacl

shapes = '''@prefix sh: <http://www.w3.org/ns/shacl#> .
<urn:location-check> a sh:NodeShape ; sh:targetNode <https://example.org/#felix> ;
    sh:property [ sh:path <https://example.org/vocab#locatedIn> ; sh:minCount 1 ] .'''
report = validate_shacl((row.triple for row in observations_batch.assertions), shapes)
assert report.conforms and 'ValidationReport' in report.turtle
assert not validate_shacl([], shapes).conforms
```

## Publish entity pages

The example host publishes a catalogue and one page per named entity mentioned
in prose or used as the subject or object of an assertion. The page lists
each occurrence, including repeated mentions. Statements from a Turtle fence
link to the article and show the authored line number. The article Markdown,
catalogue and graph files are built together. A failing shapes check leaves
the previous publication available.

```bash
.venv/bin/python examples/markdown_pipeline/run.py --suite garden-rdf \
  --public-base https://example.org/page/ --entity-pages \
  --shapes examples/markdown_pipeline/garden-rdf/shapes.ttl
```

With a sibling Oxie checkout installed, run the site builder using its Python
environment and an empty destination directory. Open
`garden-site/docs/linked-data/entities/index.html` to follow a backlink into
the built garden article. [Example host](examples/markdown_pipeline/run.py)

```bash
demo=examples/markdown_pipeline/output/garden-rdf
../oxie/.venv/bin/python examples/markdown_pipeline/build_oxie.py garden-site \
  "$demo/markdown/garden.md" --linked-data "$demo/linked-data"
```

## Render HTML directly

The existing HTML renderer remains available, including caller-selected Markdown
extensions:

```python
from oxie_linked_data.rendering import render_statements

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
If the wording contains a recognized negation, the explicit attributes still
assert the triple and the compiler emits an `rdfa_wording` diagnostic. For
example, marking “Felix is not in the garden.” with a positive location
property would still publish a positive location. Leave a denial in ordinary
prose when that positive fact would be wrong.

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

These modules live under `oxie_linked_data`. Rebuild the catalogue from the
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

- Sentence extraction supports English `is in`, `is located in`, `proclaimed`,
  `presented`, `advised`, `co-authored`, `founded`, `assembled`, `signed`,
  `issued`, `worked at`, `describes`, `was written by` and `was published by`.
  The film examples also use `is based on`, `was followed by`, `was directed by`,
  `was edited by`, `features`, `has music by` and `has cinematography by`.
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
- Raw HTML disables automatic sentence and bare-reference processing in the
  ordinary HTML renderer. Requesting validated RDFa or occurrence anchors
  requires analyzable markup. The portable Markdown profile rejects raw HTML.

## File-based examples

The source distribution includes the basic and garden RDF examples. Run the basic collection with
`uv run python examples/markdown_pipeline/run.py` and inspect
`output/basic/` beside the runner for prepared Markdown, Turtle and provenance.

Some local checkouts also contain `--suite playground` for more authoring forms and `--suite articles` for
four Wikipedia programme notes on *Seven Samurai*, *The Magnificent Seven*,
*Yojimbo* and *A Fistful of Dollars*. The film example uses RDFLib and
`articles/catalogue.ttl` to add multilingual titles, typed release dates and
source records to 34 authored relationships. Its guide in `articles/README.md`
includes queries for composers and Japanese release dates. Earlier historical
and fictional collections are in `archive/`.

Use `--suite garden-rdf --public-base https://example.org/page/` for the
six-triple garden article and public Turtle, JSON-LD and named dataset files.
The example's `build_oxie.py` consumes prepared pages and optional sidecars,
routes local article links and embeds the per-page JSON-LD in regular Oxie
HTML. [Garden publication commands](#publish-entity-pages)

## License

The library uses [Apache-2.0](LICENSE). The four Wikipedia adaptations are
licensed under CC BY-SA 4.0 and the Wikidata facts are CC0. Each article links
to its sources and the local film guide lists the example licences.
