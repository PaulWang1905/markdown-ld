# Write annotated Markdown

This page is for authors. It shows how to switch linked data on in a document,
refer to people, places and things, and state facts that become RDF. Each
example is a note file followed by what the compiler makes of it.

The examples share this workspace and a small helper that compiles one file:

```yaml title="workspace.yaml"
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
    ont:locatedIn: {phrases: [is in, is located in]}
```

```python
from pathlib import Path

from markdown_ld.compiler import DocumentInput
from markdown_ld.markdown_output import compile_markdown
from markdown_ld.workspace import load_workspace

workspace = load_workspace(Path('workspace.yaml').read_text(encoding='utf-8'), source='workspace.yaml')


def compile_note(name):
    '''Compile one note file whose YAML header sits between --- lines.'''
    _, header, body = Path(name).read_text(encoding='utf-8').split('---\n', 2)
    return compile_markdown([DocumentInput(name, body, header)], workspace=workspace).documents[0]


def triples(note):
    return [(a.triple.subject.split('#')[1], a.triple.predicate.split('#')[1], a.triple.object.split('#')[1])
            for a in note.assertions]
```

## Switch linked data on

A document takes part only when its YAML header has a `LinkedData` field.
Without it, the compiler returns the document unchanged, even inside a batch
with a workspace.

```yaml
LinkedData:
  version: 1                                  # required
  language: en                                # optional; the workspace may supply it
  sentence_triples: {mode: registered_phrases}  # optional; lets sentences state facts
```

The header can also add prefixes, terms and relation phrases, or bind the
document to a resource with `subject`. The
[configuration reference](../reference/configuration.md) lists every field.
The compiler removes `LinkedData` from the output header and keeps every other
field exactly as written.

## Name things

An identifier such as `:felix` or `ont:Cat` uses a prefix to stand for a full
IRI. Declare prefixes in the workspace, or in a document header to add or
override them for that document.

Give a resource a display name in any of these places:

- **Workspace or header terms**: `":felix": {labels: {en: Felix}}`.
- **A bound title**: a note with `LinkedData.subject: ":luna"` and
  `Title: Luna` names Luna for every document in the batch.
- **Turtle labels**: an `rdfs:label` or `skos:prefLabel` stated in a
  `markdown-ld` fence, described [below](#state-facts-in-turtle).
- **Link wording**: the text of a semantic link such as `[Luna](:luna)`.

Names are collected from the whole batch, so a note can use a name declared in
a note compiled after it. Two different preferred labels for one resource in
one language are an error. A resource without any label keeps its identifier.

## Refer to things

There are two ways to refer to a resource, and both are protected inside code.

```markdown title="references.md"
---
LinkedData: {version: 1}
---
Notes about :felix and [our curious cat](:felix) in :garden.

Write \:felix to keep the identifier as text; `:felix` in code is left alone.
```

```python
note = compile_note('references.md')
assert note.markdown == (
    'Notes about Felix and [our curious cat](<https://example.org/animals#felix>) in the garden.\n\n'
    'Write &#58;felix to keep the identifier as text; `:felix` in code is left alone.\n'
)
assert [m.mention.spelling for m in note.mentions] == [':felix', ':felix', ':garden']
assert note.assertions == ()   # mentions alone never state a fact
```

- A **bare reference** like `:felix` is replaced by its display name.
- A **semantic link** like `[our curious cat](:felix)` keeps the author's
  wording and gets the full IRI as its destination. Reference-style links work
  too: `[Felix][cat]` with a definition line `[cat]: :felix`.
- `\:` escapes a reference; the output writes the colon as `&#58;` so it stays
  plain text.

Links to full IRIs, such as `https://…`, are ordinary links. Add a role marker
to change how a link is read. The compiler removes the marker from the output:

| Marker | Effect |
| --- | --- |
| `{.entity}` | Treat a link to a full IRI as a reference to that resource. |
| `{.ordinary}` | Keep a prefixed link as an ordinary link and not a reference. |
| `{.predicate}` | Mark the relation in a [marked sentence](#mark-the-relation). |

## State facts

A mention says only that a document talks about something. A fact needs one
of the four forms below. Each one names the relation explicitly; the compiler
never guesses a relation from wording it was not told about.

### Use a registered phrase

With `sentence_triples: {mode: registered_phrases}` in the header, a complete
sentence of the form *subject phrase object.* states a fact when the phrase is
registered for a property.

```markdown title="phrases.md"
---
LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}
---
:felix is in :garden. [Luna](:luna) is located in :garden.

:felix is not in :garden. :felix is in :garden today.
```

```python
note = compile_note('phrases.md')
assert triples(note) == [('felix', 'locatedIn', 'garden'), ('luna', 'locatedIn', 'garden')]
assert [d.code for d in note.diagnostics] == ['unmatched_sentence', 'unmatched_sentence']
```

The second paragraph states nothing. A negation and a trailing qualifier both
leave the sentence as plain prose, and each produces a diagnostic. Phrases come
from a fixed English list, given in the
[configuration reference](../reference/configuration.md#relation-phrases).

### Mark the relation

With `sentence_triples: {mode: marked}`, only sentences whose relation is a
link marked `{.predicate}` state facts. The link names the property directly,
and its wording must still be a phrase registered for that property.

```markdown title="marked.md"
---
LinkedData: {version: 1, sentence_triples: {mode: marked}}
---
[Felix](:felix) [is in](ont:locatedIn){.predicate} :garden.

:felix is in :garden.
```

```python
note = compile_note('marked.md')
assert triples(note) == [('felix', 'locatedIn', 'garden')]   # the unmarked sentence is prose
assert note.markdown.startswith('[Felix](<https://example.org/animals#felix>) '
                                '[is in](<https://example.org/vocab#locatedIn>) the garden.')
```

A marked sentence that cannot be read as a fact is an error rather than a
diagnostic, because its author clearly meant it as one.

### Annotate a whole sentence

To state a fact in freer English wording, wrap one complete sentence in
brackets and give its three roles in attributes. No sentence mode is needed,
but the document language must be `en`.

```markdown title="explicit.md"
---
LinkedData: {version: 1}
---
[In the garden, Felix is resting.]{about=":felix" property="ont:locatedIn" resource=":garden"}
```

```python
note = compile_note('explicit.md')
assert note.markdown == 'In the garden, Felix is resting.\n'
assert triples(note) == [('felix', 'locatedIn', 'garden')]
```

The attributes decide the fact and the wording never changes it. If the
wording contains a negation such as *not*, *never* or *nobody*, the fact is
still stated, with an `rdfa_wording` diagnostic. Leave a denial in ordinary
prose when the positive fact would be wrong.

### State facts in Turtle

With the `rdf` extra installed, a fenced block whose info string is exactly
`markdown-ld` holds Turtle. It can state anything RDF 1.1 can: types,
language-tagged and typed literals, and blank nodes. The block inherits the
document's prefixes and is removed from the output.

````markdown title="turtle.md"
---
LinkedData:
  version: 1
  prefixes: {rdfs: "http://www.w3.org/2000/01/rdf-schema#", xsd: "http://www.w3.org/2001/XMLSchema#"}
---
There is a [cat](:felix) in the [garden](:garden).

```markdown-ld
:felix a ont:Cat ;
    rdfs:label "Félix"@fr ;
    ont:born "2019-04-01"^^xsd:date ;
    ont:locatedIn :garden .
```
````

```python
note = compile_note('turtle.md')
assert '```' not in note.markdown
assert len(note.assertions) == 4
assert {source.syntax for source in note.assertion_sources} == {'turtle'}
```

A Turtle block inside a code example, or a fence with any other info string
such as `turtle`, stays visible as code.

## Sentence rules

Sentences that state facts are deliberately strict, so a fact is never read
into prose that does not say it:

- The sentence must be complete: *subject phrase object.*, with the final
  period right after the object and nothing else in the sentence. Other
  sentences may share the paragraph.
- A period after a single letter or a common abbreviation such as `Dr.` or
  `etc.` is not a sentence end, so `Mr. :felix is in :garden.` states nothing.
- Questions, exclamations, quotes and brackets make the paragraph
  unsupported. Sentences inside block quotes never state facts, except
  annotated whole sentences.
- A sentence that looks like a candidate but does not qualify becomes a
  diagnostic and stays as written.

See [Supported syntax and limits](../reference/limits.md) for the complete
rules.

## Give an occurrence a durable ID

Backlinks and anchored HTML point to each occurrence by an ID. Generated IDs
count occurrences, so they shift when you insert text earlier in a document.
Give an occurrence its own ID when other pages link to it:

```markdown title="ids.md"
---
LinkedData: {version: 1}
---
Our first [cat](:felix){#first-cat} arrived in spring.
```

```python
note = compile_note('ids.md')
assert note.mentions[0].authored_anchor == 'first-cat'
```

For an annotated sentence, put `#resting` or `id="resting"` beside `about`,
`property` and `resource`. Each ID must be unique within its document;
a repeated one raises `AnchorError`.

## Diagnostics and errors

The compiler separates two kinds of problem:

- **Diagnostics** report input left as plain text, such as a sentence that
  does not match a supported form. They are in `document.diagnostics` and
  never stop a build.
- **Errors** are raised for malformed explicit markup, invalid configuration
  and layouts the compiler cannot rewrite safely. Each is a subclass of
  `ValueError` whose message names the document and, where it can, the line.
  A failing batch returns nothing, so you never publish half of it.
