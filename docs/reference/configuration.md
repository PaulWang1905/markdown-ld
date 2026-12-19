# Configuration reference

Markdown-LD reads two kinds of YAML: a **workspace** shared by a batch, and the
**`LinkedData` field** in each document's header. Both are version 1. Unknown
fields, YAML aliases and merge keys are errors, and every error names the
source, line and column.

## Workspace

Load a workspace with `load_workspace(text, source=name)`. A workspace on its
own never switches a document on.

| Field | Type | Meaning |
| --- | --- | --- |
| `version` | `1` | Required. |
| `language` | language tag | Default language for documents that do not set one. Sentence forms need `en`. |
| `prefixes` | mapping | Prefix to namespace IRI. `""` is the empty prefix used by `:felix`. |
| `terms` | mapping | Identifier to term entry, described below. |
| `sentence_triples.relations` | mapping | Property identifier to relation entry, described below. |

```yaml
version: 1
language: en
prefixes:
  "": "https://example.org/animals#"
  ont: "https://example.org/vocab#"
terms:
  ":felix":
    labels: {en: Felix, fr: Félix}
sentence_triples:
  relations:
    ont:locatedIn:
      phrases: [is in, is located in]
```

## The `LinkedData` header field

| Field | Type | Meaning |
| --- | --- | --- |
| `version` | `1` | Required. Its presence switches linked data on for the document. |
| `language` | language tag | Overrides the workspace language for this document. |
| `prefixes` | mapping | Adds prefixes or overrides workspace prefixes for this document. An override produces a diagnostic. |
| `terms` | mapping | More term entries, in the same form as the workspace. |
| `subject` | identifier | The resource this document is about. With a `Title` field, the title becomes that resource's display name. |
| `sentence_triples.mode` | `registered_phrases` or `marked` | Lets sentences state facts. Needs language `en` and at least one relation. |
| `sentence_triples.relations` | mapping | Relation entries added to the workspace's for this document. |

```yaml
Title: Luna
LinkedData:
  version: 1
  subject: ":luna"
  sentence_triples:
    mode: registered_phrases
```

## Term entries

A term entry gives display names by language:

```yaml
":garden":
  labels: {en: "the garden", fr: "le jardin"}
```

Each language may appear once per term. A display name is plain text, never
Markdown, and is never turned into a fact.

## Relation entries

A relation entry maps a property to the phrases that state it:

```yaml
ont:locatedIn:
  phrases: [is in, is located in]
```

### Relation phrases

Phrases must come from this fixed English list. Each one reads as
*subject phrase object*:

`advised`, `assembled`, `co-authored`, `describes`, `features`, `founded`,
`has cinematography by`, `has music by`, `is based on`, `is in`,
`is located in`, `issued`, `presented`, `proclaimed`, `signed`,
`was directed by`, `was edited by`, `was followed by`, `was published by`,
`was written by`, `worked at`

The list is fixed so the compiler never has to interpret open-ended English.
An annotated whole sentence is not limited to these phrases; see
[Annotate a whole sentence](../guide/authoring.md#annotate-a-whole-sentence).

## Document inputs

`DocumentInput(source, body, metadata=None, canonical_iri=None)` describes one
document:

| Argument | Meaning |
| --- | --- |
| `source` | A name for messages and provenance, such as a relative path. It is never opened. |
| `body` | The Markdown body without its header. |
| `metadata` | The raw YAML header text without its `---` lines, or `None`. |
| `canonical_iri` | The HTTP(S) address where the page will be published, without a fragment. Needed for page graphs, backlink addresses and relative IRIs in Turtle blocks. |

## Compiler options

`compile_markdown(documents, *, workspace=None, profile='portable-markdown-v1')`
compiles a batch. `profile` selects the
[output profile](../guide/markdown-output.md#choose-an-output-profile).
