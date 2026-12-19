# Markdown-LD

Markdown-LD is a Python library for writing linked data inside ordinary
Markdown prose. You mark the people, places and things a document talks about,
and state facts about them in plain sentences. The compiler turns each document
into two outputs:

- **Ordinary Markdown** that any renderer or static site generator can publish.
  Identifiers become readable names and semantic links point to full IRIs.
- **RDF statements**, each traced to the exact sentence or block it came from.
  You can export them as Turtle or JSON-LD, or check them with SHACL.

For example, with a small vocabulary that names Felix and the garden and maps
the phrase *is in* to a location property:

| You write | Readers see | The graph gets |
| --- | --- | --- |
| `:felix is in :garden.` | Felix is in the garden. | `<…#felix> <…#locatedIn> <…#garden> .` |

## What makes it different

Explicit, never guessed
:   A fact exists only where an author stated it in a supported form. Merely
    mentioning two things in one sentence creates no relationship. Display
    names never feed back into the analysis.

Traceable
:   Every fact keeps its source: the document, character range and line it came
    from, plus SHA-256 digests of the inputs and configuration.

Portable
:   The output is plain Markdown with no custom syntax left in it, checked to
    render the same way as the original.

## Where to go next

- [Install](install.md): `pip install markdown-ld`, the optional extras and
  troubleshooting.
- [Get started](getting-started.md): compile your first document, then a
  folder of notes.
- [Write annotated Markdown](guide/authoring.md): every way to name things and
  state facts.
- [Export linked data](guide/linked-data.md): graphs, datasets, provenance and
  backlinks.
- [Configuration reference](reference/configuration.md): the workspace file
  and document header fields.

Markdown-LD is free software, licensed under the
[GNU General Public License, version 3 or later](license.md).
