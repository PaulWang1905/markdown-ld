# oxield

An experimental Python library for explicit linked-data references, shared labels,
and controlled statements in Markdown. Extracted from Oxie so the site generator
can stay small. Oxield has no dependency on Oxie.

The distribution and repository are named `oxield`. The Python import remains
`oxie_linked_data` during this extraction; renaming the public API is a separate
change. This checkout is not a published PyPI release.

Use this repository's own virtual environment during the migration. Oxie's
current package also includes `oxie_linked_data`; removing that copy is the next
separate checkpoint before the two distributions can safely share an environment.

## Install locally

```bash
uv venv
uv pip install -e '.[test]'
.venv/bin/python -m unittest discover -s tests -v
```

The library requires Markdown and PyYAML. The `test` extra adds PyMdown and
Pygments for the inherited Markdown compatibility profile. Callers can select
named Markdown extensions; the default library profile is minimal.

## Render a controlled statement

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
assert result.html == '<p><span>Felix</span> is in <span>the garden</span>.</p>'
assert result.assertions[0].triple.subject == 'https://example.org/#felix'
assert result.assertions[0].triple.predicate == 'https://example.org/vocab#locatedIn'
assert result.assertions[0].triple.object == 'https://example.org/#garden'
```

The host supplies the body, raw YAML header, and workspace contents; the library
does not discover or write files. A workspace alone never activates a document.
References alone do not infer predicates. Registered wording and a complete
supported pattern establish the explicit mapping in this example.

## Current scope

- `compile_references` collects labels across supplied documents and renders
  references. It rejects sentence modes.
- `analyze_statements` returns validated assertion occurrences, candidates, and
  diagnostics without publishing HTML.
- `render_statements` preserves authored Markdown nodes and applies controlled
  labels only to bare references in accepted statements. Other bare references
  retain identifier text in this prototype.
- Supported automatic frames are English `is in` and `is located in`. Boundaries
  use the documented conservative reference-ended period profile; this is not
  unrestricted natural-language extraction.
- General RDF terms, RDFa output/annotation parsing, graph serialization, complete
  statement/reference batch integration, and site adapters remain planned.

See the [extraction report](dev_notes/EXTRACTION.md) for migration checks and the
[notes index](dev_notes/README.md) for the preserved design and verification history.

## License

Apache-2.0; see [LICENSE](LICENSE). The original licence and relevant development
history are retained.
