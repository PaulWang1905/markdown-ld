# Get started

This page compiles one document in Python, then builds a small folder of notes
into publishable Markdown and a Turtle graph. Install the library first:

```bash
python -m pip install markdown-ld
```

The examples need no extras. [Install](install.md) covers virtual
environments, uv, the optional extras and troubleshooting.

## Compile one document

A compilation has two inputs:

- A **workspace** names things and says which phrases may state a fact. It is
  shared by every document in a batch.
- A **document** is a Markdown body plus its YAML header. The header switches
  linked data on with a `LinkedData` field.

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

document = DocumentInput(
    'cats.md',                       # a name used in messages and provenance
    ':felix is in :garden.',         # the Markdown body
    'Title: Cats\nLinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}',
)
batch = compile_markdown([document], workspace=workspace)
result = batch.documents[0]

assert result.markdown == 'Felix is in the garden.'
assert result.metadata == 'Title: Cats\n'
fact = result.assertions[0].triple
assert (fact.subject, fact.predicate, fact.object) == (
    'https://example.org/animals#felix',
    'https://example.org/vocab#locatedIn',
    'https://example.org/animals#garden',
)
```

What happened:

1. `:felix` and `:garden` are references. The prefix `""` expands them to
   full IRIs, and the workspace gives them the display names *Felix* and
   *the garden*.
2. The header's `sentence_triples` mode lets registered phrases state facts.
   The sentence matches the phrase *is in*, which the workspace maps to
   `ont:locatedIn`, so it becomes one triple.
3. `result.markdown` is ordinary Markdown. `result.metadata` is the header with
   `LinkedData` removed and everything else kept as written.

Each compiled document also carries its mentions, diagnostics, the source of
each assertion and a provenance record. The rest of this guide covers them.

## Build a folder of notes

Markdown-LD reads and writes no files itself. Your program, the *host*, reads
the files, separates each YAML header from its body, and decides where the
output goes. This keeps the library usable from a static site generator, a
build script or an editor plugin.

Here is a small project. The workspace is shared by both notes:

```yaml title="workspace.yaml"
version: 1
language: en
prefixes:
  "": "https://example.org/animals#"
  ont: "https://example.org/vocab#"
terms:
  ":felix": {labels: {en: Felix}}
  ":garden": {labels: {en: "the garden"}}
  ":shed": {labels: {en: "the shed"}}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in, is located in]}
```

The first note states two facts. Its header keeps an unrelated `Tags` field:

```markdown title="notes/garden.md"
---
Title: Garden diary
Tags: [cats, garden]
LinkedData:
  version: 1
  sentence_triples: {mode: registered_phrases}
---
# Garden diary

:felix is in :garden. [Luna](:luna) is located in :shed.
```

The second note declares Luna's name with `subject` and `Title`, so other
documents can display it:

```markdown title="notes/luna.md"
---
Title: Luna
LinkedData: {version: 1, subject: ":luna"}
---
Luna is the younger cat.
```

This script compiles the folder. It writes each prepared note to `site/`,
restores its remaining header, and writes every stated fact to one Turtle file:

```python
from pathlib import Path

from markdown_ld.compiler import DocumentInput
from markdown_ld.markdown_output import compile_markdown
from markdown_ld.serialization import serialize_turtle
from markdown_ld.workspace import load_workspace


def split_front_matter(text):
    '''Return the YAML header between --- lines, or None, and the body.'''
    if text.startswith('---\n'):
        header, found, body = text[4:].partition('\n---\n')
        if found:
            return header + '\n', body
    return None, text


source, output = Path('notes'), Path('site')
workspace_file = Path('workspace.yaml')
workspace = load_workspace(workspace_file.read_text(encoding='utf-8'), source=str(workspace_file))

documents = []
for path in sorted(source.glob('*.md')):
    header, body = split_front_matter(path.read_text(encoding='utf-8'))
    documents.append(DocumentInput(path.as_posix(), body, header))

# One call compiles the whole batch, so names declared in one note can be
# displayed in another. Any error stops the batch and nothing is returned.
batch = compile_markdown(documents, workspace=workspace)

output.mkdir(exist_ok=True)
for page in batch.documents:
    header = f'---\n{page.metadata}---\n' if page.metadata else ''
    (output / Path(page.original.source).name).write_text(header + page.markdown, encoding='utf-8')
    # Diagnostics report input left as plain text, such as a sentence that
    # does not match a supported form. They never stop the build.
    for diagnostic in page.diagnostics:
        print(page.original.source, diagnostic)

turtle = serialize_turtle(item.triple for item in batch.assertions)
(output / 'graph.ttl').write_text(turtle, encoding='utf-8')
```

The prepared diary reads naturally and keeps its other header fields. Luna's
name comes from the second note:

```python
assert all(not page.diagnostics for page in batch.documents)
garden = Path('site/garden.md').read_text(encoding='utf-8')
assert garden == '''---
Title: Garden diary
Tags: [cats, garden]
---
# Garden diary

Felix is in the garden. [Luna](<https://example.org/animals#luna>) is located in the shed.
'''
```

The graph holds both facts, one per line, in a stable order:

```python
assert Path('site/graph.ttl').read_text(encoding='utf-8') == (
    '<https://example.org/animals#felix> <https://example.org/vocab#locatedIn> '
    '<https://example.org/animals#garden> .\n'
    '<https://example.org/animals#luna> <https://example.org/vocab#locatedIn> '
    '<https://example.org/animals#shed> .\n'
)
```

Feed the prepared Markdown to your usual site generator. To embed graph data
in each page, or to link entity pages back to their mentions, see
[Export linked data](guide/linked-data.md).

## Next steps

- [Write annotated Markdown](guide/authoring.md) explains every way to refer
  to things and to state facts.
- [Publish portable Markdown](guide/markdown-output.md) covers the output
  profiles and what the compiler refuses to rewrite.
- [Configuration reference](reference/configuration.md) lists every workspace
  and header field.
