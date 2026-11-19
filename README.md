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

The distribution is named `oxield`; the Python import package is
`oxie_linked_data`. It requires Python 3.9 or newer, Markdown, and PyYAML.

To inspect real input and output files, run the
[file-based example](examples/markdown_pipeline/README.md):

```bash
.venv/bin/python examples/markdown_pipeline/run.py
```

For the complete tour of current authoring forms, use the
[syntax playground](examples/markdown_pipeline/playground/README.md). Run it
with `--suite playground` to compare complex annotated documents, prepared
Markdown, real Turtle graphs, diagnostics and deliberate refusal cases.

Run `--suite articles` for four programme notes adapted from Wikipedia. Follow
*Seven Samurai* into *The Magnificent Seven* and *Yojimbo* into *A Fistful of
Dollars*. Their shared dataset publishes 34 authored relationships alongside
multilingual titles, named and typed people, dated release records and source
revisions. The [film guide](examples/markdown_pipeline/articles/README.md)
shows how to query composers and the Japanese release calendar offline.
The earlier historical and fictional collections are in the
[article archive](examples/markdown_pipeline/archive/README.md).

## Compile Markdown and linked data

A workspace defines namespaces, shared display labels, and the relation phrases
that may assert a triple. To extract statements, a document must explicitly
enable linked data and select a sentence mode.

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

Here, `is in` maps explicitly to `ont:locatedIn`. The words “Felix” and “the
garden” are display labels; the expanded IRIs identify the resources.

`DocumentInput` takes a source identifier, Markdown body, and optional raw YAML
header string. Your application reads files and separates the header from the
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
and eligible authored link text. Missing labels retain the authored identifier;
conflicting preferred labels raise an error. Explicit link wording stays as
written. Display substitutions never change the triple's identifiers.

The compiler collects labels, validates every original document, and rewrites
only source ranges it can verify. Semantic links keep their authored wording,
with absolute IRI destinations; consumed `.entity`, `.predicate` and `.ordinary`
markers are removed. Protected code and examples remain authored text.

## Export an RDF graph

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

Write the returned string to a `.ttl` file using UTF-8. The file-based example
does this automatically in `examples/markdown_pipeline/output/basic/graph.ttl`.

The serializer uses full absolute IRIs, retains their exact spelling and writes
each distinct triple once in deterministic order. `batch.assertions` still
contains every original occurrence and its provenance. Display labels and
mentions alone do not add triples. This serializer accepts the core
HTTP(S) IRI-only statement model.

For a self-describing dataset, the [film example](examples/markdown_pipeline/articles/README.md)
uses RDFLib to combine compiled relationships, explicitly declared names and
a [curated RDF catalogue](examples/markdown_pipeline/articles/catalogue.ttl).
Its Turtle includes language-tagged literals, typed dates and a source record
for each assertion. `uv sync` installs RDFLib for this example and its tests.

## Markdown output profile

The initial `portable-markdown-v1` profile supports paragraphs, headings,
ordinary lists, emphasis, tables, inline code, fenced/indented code, inline
links and dot role markers in layouts that can be mapped reliably. Generated
label punctuation is encoded as character references so it remains plain text
when another Markdown processor reads it.

This profile uses Python-Markdown with `fenced_code`, `tables` and `attr_list`.
It does not accept arbitrary extension settings. Active documents with raw HTML,
reference-style links, math delimiters, strikethrough, triple emphasis,
free-standing attribute lists, `class=` link attributes, or ambiguous source
layouts raise `MarkdownOutputError`. Other bracket forms and unescaped `<`, `$`,
or braces in prose are also refused by this conservative scanner. Flow-style
metadata roots and YAML anchors are refused; aliases retain the metadata
loader's rejection. These are explicit export
limits, not new restrictions on the existing HTML APIs. Documents without
LinkedData activation pass through unchanged.

Source mentions and edits use half-open character ranges in the original body.
Statement analysis still uses projection coordinates, not source ranges. Local
site URL mapping, a full Markdown dialect export, and an Oxie integration adapter
remain future work.

## Render HTML directly

The existing HTML renderer remains available, including caller-selected Markdown
extensions:

```python
from oxie_linked_data.rendering import render_statements

rendered = render_statements(document, workspace=workspace)
assert rendered.html == '<p><span>Felix</span> is in <span>the garden</span>.</p>'
```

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
| `markdown_output.compile_markdown` | Compile a complete batch into ordinary Markdown, retained metadata, mentions, assertions, diagnostics and a shared catalogue using the initial export profile. |
| `serialization.serialize_turtle` | Return a standard Turtle graph from supplied IRI triples, with deterministic ordering and deduplication. |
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
  `Mr. :felix is in :garden.` never yields a claim. Prose may use commas,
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
- Markdown sentences produce three HTTP(S) IRIs. The article example adds
  literal metadata at export time. RDF literals within Markdown claims, blank
  node claims, RDFa annotations, semantic Turtle input blocks, JSON-LD and
  RDF/XML output are outside the current compiler profile.
- Raw HTML disables statement extraction and automatic label substitution for
  that document. Statement positions refer to the parsed projection, not
  original Markdown line and column numbers.

## License

The library uses [Apache-2.0](LICENSE). The four Wikipedia adaptations are
licensed under CC BY-SA 4.0 and the Wikidata facts are CC0. Each article links
to its sources and the [film guide](examples/markdown_pipeline/articles/README.md)
lists the example licences.
