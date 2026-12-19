# Publish portable Markdown

`compile_markdown` returns each document as ordinary Markdown that a regular
renderer or static site generator can publish without knowing about
Markdown-LD. This page explains what changes in the output, the two output
profiles, and why some documents are refused.

```python
from markdown_ld.compiler import DocumentInput
from markdown_ld.markdown_output import MarkdownOutputError, compile_markdown
from markdown_ld.workspace import load_workspace

workspace = load_workspace('''
version: 1
language: en
prefixes: {"": "https://example.org/animals#"}
terms:
  ":felix": {labels: {en: Felix}}
  ":garden": {labels: {en: "the garden"}}
''', source='workspace.yaml')
HEADER = 'LinkedData: {version: 1}'


def prepare(body, **options):
    return compile_markdown([DocumentInput('note.md', body, HEADER)], workspace=workspace, **options).documents[0]
```

## What changes

The compiler rewrites only source ranges it has matched against Python-Markdown's
own reading of the document:

- Bare references become display names. Generated punctuation is written as
  character references, so a name can never turn into Markdown syntax.
- Semantic links keep their wording and point to the full IRI.
- Role markers such as `{.entity}` and `markdown-ld` Turtle blocks are removed.
- The `LinkedData` field is removed from the header, and other fields are kept
  as written.

Everything else stays byte for byte as authored, including code, which is never
rewritten. As a final check, the compiler renders the original and the output
and refuses the document if their structure differs.

## Choose an output profile

| Profile | Needs | Accepts |
| --- | --- | --- |
| `portable-markdown-v1` (default) | Nothing extra | Paragraphs, headings, lists, nested items indented four columns, emphasis, tables, code, inline and reference links, and role markers |
| `portable-markdown-v2` | The `markdown` extra | Also strikethrough, inline and display math, triple emphasis, list continuations, footnotes at the end of the document, multiline reference titles and `class=` roles |

Pass `profile='portable-markdown-v2'` to use the second profile. Math and
code keep their authored text in both:

```python
note = prepare('~~:felix~~ and $:garden$.', profile='portable-markdown-v2')
assert note.markdown == '~~Felix~~ and $:garden$.'
assert [m.mention.spelling for m in note.mentions] == [':felix']   # math is protected

try:
    prepare('~~:felix~~ and $:garden$.')
except MarkdownOutputError as error:
    assert 'separate output profile' in str(error)
```

Render the prepared Markdown with the matching Python-Markdown extensions:
`fenced_code`, `tables` and `attr_list` for v1, plus `footnotes`,
`pymdownx.tilde` and `pymdownx.arithmatex` for v2.

## Publish fragment targets

Backlinks and entity pages link to each occurrence by an ID. To make those IDs
exist in a Markdown-based site, publish `markdown_with_anchors()` instead of
`markdown`. It adds an empty `<span id="…">` before each occurrence and checks
that every target survives rendering:

```python
note = prepare('Notes about :felix and [our cat](:felix){#first-cat}.')
assert note.markdown_with_anchors() == (
    'Notes about <span id="markdown-ld-mention-1"></span>Felix and '
    '<span id="markdown-ld-mention-2"></span>[our cat](<https://example.org/animals#felix>){#first-cat}.'
)
```

Generated IDs count occurrences within one compilation. Use an
[authored ID](authoring.md#give-an-occurrence-a-durable-id) for any target
that other pages link to.

## Why a document is refused

The compiler would rather stop than publish Markdown that might render
differently. It raises `MarkdownOutputError`, naming the document, when it
cannot map a construct reliably. The most common reasons:

- Raw HTML in an active document, under either profile.
- Math, strikethrough or footnotes under v1. Switch to v2.
- Reference definitions that are missing, duplicated or spread over several
  lines, or definitions mixed into a paragraph.
- Removing a `markdown-ld` block would merge or move the blocks around it, for
  example two lists that only the block kept apart. The message names the
  block's line. Put a blank line or a short sentence in its place.

Documents without `LinkedData` are never refused: they pass through unchanged.
The [limits page](../reference/limits.md) lists every refused construct.
