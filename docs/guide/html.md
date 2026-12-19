# Render HTML

If your application renders Markdown with Python-Markdown itself,
`render_statements` turns one annotated document straight into HTML. It runs
the same analysis as `compile_markdown`, so the facts are identical, and it can
add RDFa attributes and fragment IDs to the HTML.

```python
from markdown_ld.compiler import DocumentInput
from markdown_ld.rendering import render_statements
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
HEADER = 'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}'

rendered = render_statements(DocumentInput('cats.md', ':felix is in :garden.', HEADER), workspace=workspace)
assert rendered.html == '<p><span>Felix</span> is in <span>the garden</span>.</p>'
assert len(rendered.analysis.assertions) == 1
```

## Add RDFa and fragment IDs

`rdfa=True` adds RDFa attributes to every sentence that states a fact, so an
RDFa reader finds the same facts in the published HTML. `anchors=True` gives
each occurrence the ID used by [backlinks](linked-data.md#link-back-from-a-resource):

```python
html = render_statements(DocumentInput('cats.md', ':felix is in :garden.', HEADER),
                         workspace=workspace, rdfa=True, anchors=True).html
assert 'property="https://example.org/vocab#locatedIn"' in html
assert 'id="markdown-ld-assertion-1"' in html
```

To match the IDs in a compiled batch, use the same workspace and Markdown
profile for both calls.

## Names in ordinary prose

Bare references are replaced by display names everywhere the renderer reads
prose: emphasis, headings, quotes, lists and tables. These replacements are
display only and never state facts:

```python
notes = render_statements(DocumentInput('notes.md', 'Notes about **:felix**.', HEADER), workspace=workspace)
assert notes.html == '<p>Notes about <strong><span>Felix</span></strong>.</p>'
assert notes.analysis.assertions == ()
```

## Choose Markdown extensions

Pass `extensions` and `extension_configs` as you would to Python-Markdown, and
`tab_length` if your converter uses a value other than the default 4. Code,
math, escapes, URLs, attributes and images keep their usual protection.

Raw HTML blocks are left exactly as written. A paragraph, list item, table
cell or heading that contains inline raw HTML states no facts and keeps its
bare references as written, because raw HTML such as `<code>` can make text
literal; it adds a `raw_html` diagnostic. Everything else in the document is
processed normally:

```python
body = '<div class="note">An aside.</div>\n\n:felix is in :garden.\n\nSee <b>also</b> :felix.'
mixed = render_statements(DocumentInput('mixed.md', body, HEADER), workspace=workspace, rdfa=True)
assert len(mixed.analysis.assertions) == 1
assert 'See <b>also</b> :felix.' in mixed.html
assert [item.code for item in mixed.diagnostics] == ['raw_html']
```

A marked predicate or an annotated sentence beside inline raw HTML is an
error, so an explicit fact is never dropped silently.

To show names that other documents declare, collect them for the whole batch
with `prepare_catalog` and pass the catalogue as `labels`:

```python
from markdown_ld.preparation import prepare_catalog

batch = [DocumentInput('luna.md', '', 'Title: Luna\nLinkedData: {version: 1, subject: ":luna"}'),
         DocumentInput('visit.md', ':luna is in :garden.', HEADER)]
prepared = prepare_catalog(batch, workspace=workspace)
visit = render_statements(batch[1], workspace=workspace, labels=prepared.catalog)
assert visit.html == '<p><span>Luna</span> is in <span>the garden</span>.</p>'
```
