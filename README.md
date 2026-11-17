# Oxield

Oxield is a Python library for writing Markdown with shared entity names and
explicit relationships. It renders readable HTML and extracts structured
subject–predicate–object statements from supported sentences.

For example, `:felix is in :garden.` can render as **Felix is in the garden.**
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

## Render a controlled statement

A workspace defines namespaces, shared display labels, and the relation phrases
that may assert a triple. To extract statements, a document must explicitly
enable linked data and select a sentence mode.

```python
from oxie_linked_data.compiler import DocumentInput
from oxie_linked_data.rendering import render_statements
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
    'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}',
)
result = render_statements(document, workspace=workspace)

print(result.html)
triple = result.assertions[0].triple
assert triple.subject == 'https://example.org/#felix'
assert triple.predicate == 'https://example.org/vocab#locatedIn'
assert triple.object == 'https://example.org/#garden'
```

HTML output:

```html
<p><span>Felix</span> is in <span>the garden</span>.</p>
```

Here, `is in` maps explicitly to `ont:locatedIn`. The words “Felix” and “the
garden” are display labels; the expanded IRIs identify the resources.

`DocumentInput` takes a source identifier, Markdown body, and optional raw YAML
header string. Your application reads files and separates the header from the
body. Oxield processes the supplied strings and returns results without reading
or writing files. A workspace on its own does not enable document semantics.

## Share labels across documents

An entity's name can be declared in another included document, even after the
document that uses it. Prepare the complete set of inputs before rendering.
Using the workspace and document metadata from the example above:

```python
from oxie_linked_data.preparation import prepare_catalog

claim = DocumentInput('luna.md', ':luna is in :garden.', document.metadata)
names = DocumentInput(
    'names.md',
    '',
    'Title: Luna\nLinkedData: {version: 1, subject: ":luna"}',
)

batch = prepare_catalog([claim, names], workspace=workspace)
named = render_statements(claim, workspace=workspace, labels=batch.catalog)
assert named.html == '<p><span>Luna</span> is in <span>the garden</span>.</p>'
```

The catalogue combines workspace labels, document declarations, bound titles,
and eligible authored link text. Missing labels retain the authored identifier;
conflicting preferred labels raise an error. Explicit link wording stays as
written. Display substitutions never change the triple's identifiers.

Catalogue preparation collects names and validates semantic links. It does not
validate sentence grammar or produce assertions; the analyzer or renderer does
that when processing each document.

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

## Supported syntax and limits

- Sentence extraction supports English `is in` and `is located in` with a
  configured predicate. It requires a complete `subject relation object.`
  sentence in a paragraph or list item, with semantic references for the subject
  and object. The final ASCII period must immediately follow the object reference
  and be followed by whitespace or the end of the container.
- The `registered_phrases` mode uses configured phrase mappings. The `marked`
  mode requires a predicate link marked with `.predicate`; that wording must
  still match a configured phrase. Neither mode interprets arbitrary natural
  language or infers missing predicates.
- The statement renderer handles one document. Supply a prepared catalogue for
  labels from other documents or authored body links. A unified batch API for
  rendering both references and statements is not yet available.
- Statements currently contain three HTTP(S) IRIs. RDF literals, blank nodes,
  RDFa annotations, semantic Turtle blocks, and graph serialization are not
  supported.
- Raw HTML disables statement extraction and automatic label substitution for
  that document. Statement positions refer to the parsed projection, not
  original Markdown line and column numbers.

## License

[Apache-2.0](LICENSE).
