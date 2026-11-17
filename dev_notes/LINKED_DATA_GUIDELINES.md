# Linked-data authoring guidelines

Design contract for review, 2026-11-16. These rules describe the intended
experience; the linked-data features are not implemented yet. They guide the
[technical proposal](LINKED_DATA.md), [workspace](LINKED_DATA_WORKSPACE.md),
and [sentence syntax](LINKED_DATA_SENTENCES.md).
For the proposed implementation sequence and illustrative Python, see the
[implementation plan](LINKED_DATA_IMPLEMENTATION.md) and
[code review sketches](LINKED_DATA_CODE_REVIEW.md).

## The four goals

1. Write as close to ordinary Markdown as possible. Common references and
   statements should need little repeated markup.
2. Preserve enough explicit meaning to produce triples, statements, and
   linked data without guessing an author's intended relationship.
3. Allow progressively more explicit syntax for complex statements, including
   literals, attribution, time, and statements about statements.
4. Render readable prose. Identifiers, annotations, and data declarations
   should support the text rather than force readers to read RDF syntax.

## 1. Name a resource once, reuse its ID anywhere

An author should be able to write:

```markdown
:felix is in :garden.
```

If the shared labels are `Felix` and `the garden`, the reader sees:

> Felix is in the garden.

Bare `:felix` is an entity reference whose display text is looked up. The
corresponding identity is the expanded IRI, regardless of its display label.
Bare references work on their own too: `I saw :felix.` identifies a mention
without asserting a domain relationship.

Keep the Markdown link form for control over one occurrence:

```markdown
I saw [the cat](:felix). Later, :felix went home.
```

With a preferred label of `Felix`, this reads “I saw the cat. Later, Felix
went home.” The explicit link text stays `the cat`; it does not overwrite
the preferred label or change the entity's identity.

## 2. Definitions may come before or after use

Collect labels from every included, opted-in document and the configured
workspace before rendering any document. A definition later in a file or
in another file works just like an earlier one. File traversal order must
not determine the label.

“Will appear” means present somewhere in the current build inputs. If the
author adds a label in a future edit, the next build updates existing bare
references. A build cannot use content that has not been written yet.

A shared label can be declared in the workspace:

```yaml
terms:
  ":felix":
    labels: {en: "Felix"}
```

The same `terms` mapping may appear inside document `LinkedData` metadata.
Its labels contribute to the shared build catalogue; they are not private
overrides. Namespace resolution still uses the declaration's document context.

A title can name a resource when the document explicitly identifies it:

```yaml
Title: Felix
LinkedData:
  version: 1
  language: en
  subject: ":felix"
```

This example inherits the workspace's default namespace. `subject` binds the
title to Felix; an unrelated article title never becomes Felix's label merely
because the article mentions him. It does not make Felix the implicit subject
of every statement or identify Felix with the article's URL.

For the lowest-friction path, one unambiguous explicit link label such as
`[Felix](:felix)` may supply a fallback display name, wherever it occurs.
Ordinary unannotated words cannot establish an ID-to-label association.

## 3. Missing labels are allowed; ambiguous labels are not guessed

If `:felix` has no usable label anywhere in the build, render `:felix` exactly
as written. Keep it usable as an entity reference and as a statement argument.
Do not invent a name, strip the colon, or require a catalogue entry first.

An absent label differs from an absent namespace: a label is optional, but
the default prefix must resolve before `:felix` can identify an RDF resource.
An unknown namespace follows the reference diagnostics; never mint a different
IRI merely to make the build continue.

Use this display order, with the language policy defined in the workspace:

1. Explicit wording on this occurrence, such as `[the cat](:felix)`.
2. A declared shared preferred label.
3. A title explicitly bound to that entity.
4. An explicitly asserted RDF label, preferring `skos:prefLabel` to `rdfs:label`
   when structured statement input is enabled.
5. One distinct eligible label from explicit references to the entity.
6. The original compact identifier, such as `:felix`.

If the same entity has both `[Felix](:felix)` and `[the cat](:felix)` and no
higher-priority label or bound title, keep the bare reference as `:felix` and report
the ambiguity. Choosing a shared label resolves it. Never use “first file
wins” or “last occurrence wins.” Conflicting explicit preferred declarations
are configuration errors; repeated identical declarations are harmless.

The [workspace label rules](LINKED_DATA_WORKSPACE.md#shared-label-resolution)
define eligible sources, languages, and conflict handling. Display-name
selection does not itself assert an RDF label or type.

## 4. Keep identity, wording, and assertion separate

Two differently worded references can identify the same resource. Two resources
can share a name. A bare word `Felix` remains ordinary prose; do not turn it
into an entity reference just because a resource has that label.

`:felix` identifies a resource, not a complete statement. Even two references
need a predicate mapping before they express a domain relationship. The
document can record that it mentions those resources without asserting where
Felix is, what type he is, or whether a reported claim is true.

## 5. Use short sentences when the relationship is registered

With `is in` explicitly mapped to `ont:locatedIn`, and the document's
`sentence_triples.mode` set to `registered_phrases`, these are equivalent:

```markdown
:felix is in :garden.
[Felix](:felix) is in :garden.
[Felix](:felix) is in [the garden](:garden).
```

Each declares `:felix ont:locatedIn :garden .`. Bare references and labelled
links are interchangeable entity slots, not separate triple languages.
This extends the existing third option; it does not add a fourth option.

The complete sentence must match the registered pattern. Extra qualifiers,
negation, uncertainty, and ambiguous mappings cannot be discarded to make a
match. An unknown label does not prevent role assignment: the ID supplies
the resource, even while the reader sees `:felix`.

## 6. Add explicitness only where the statement needs it

Keep the other two sentence options:

```markdown
:felix [is in](ont:locatedIn){.predicate} :garden.

[Felix is in the garden.]{about=":felix" property="ont:locatedIn" resource=":garden"}
```

The first selects the predicate at the point of use. The second supplies all
three roles and preserves the author's complete sentence. Both retain their
sentence validation rules. Authors should not have to rewrite every simple
reference when one statement becomes more complicated.

For several facts, typed or language-tagged literals, and structured resources,
keep explicit `oxie-rdf` blocks. A date or attribution belongs in an explicit
model of the observation or claim; never silently drop it from the prose.
Use the [literal examples](LINKED_DATA_EXAMPLES.md#literals-and-block-scope) and
[reported-claim example](LINKED_DATA_EXAMPLES.md#reported-claims) as the starting
points. Reporting a claim and endorsing it are separate operations. Further
compact claim syntax can follow once its semantics are defined.

## 7. Preserve ordinary Markdown and offer an escape

Outside opted-in documents, Markdown keeps its existing behavior. Within
opted-in prose, bare references are a small Oxie extension, not standard
Markdown. Namespaced forms such as `ont:Cat` may use the same lookup rules
when their prefix is declared.

Only complete tokens count. `:felix,` keeps its comma and `:garden.` keeps its
period. Preserve URLs, code, math, raw HTML, link destinations, and existing
emoji syntax such as `:cat:`. Never replace substrings throughout a file.

The proposed literal escape `\:felix` displays `:felix` without creating a
reference. Inline code also preserves literal examples. Oxie's current Markdown
configuration already removes that backslash; the semantic extension must
preserve the escape intent before it is lost. The technical proposal records
token boundaries and parser checks.

## 8. Render text first, with data available separately

Bare references display the selected label, or their original ID fallback.
An explicit Markdown link retains its authored text and link behavior.
Semantic annotations do not print `{about=...}` or `.predicate` in the prose.
Links, tooltips, and an inspector may expose the identity and statements
without changing the sentence's words.

Explicit data blocks contribute structured data without forcing a table or
code listing into the reader view. Their author-written explanatory prose
remains visible. Provide an optional statement table or source view; do not
invent an English paraphrase of arbitrary RDF. A data-only block has no prose
to show by default. This replaces the earlier proposed mandatory table view.

Keep the source file intact. Produce HTML and linked-data exports from the
same resolved model. A later portable Markdown export can replace bare IDs
with resolved labels or links and remove Oxie annotations.

## Acceptance examples

| Situation | Required outcome |
|---|---|
| `:felix`, shared label `Felix` | Display `Felix`; preserve the entity IRI |
| Only `[Felix](:felix)` exists later in another included document | Earlier bare references also display `Felix` |
| No label or title exists | Display `:felix`; the resolved ID remains usable |
| Label is added, renamed, or removed | Rebuild every affected automatic display; retain identity |
| Two competing occurrence labels, no preferred label | ID fallback and diagnostic; no traversal-order choice |
| Explicit `[the cat](:felix)` plus preferred `Felix` | This occurrence stays `the cat`; bare references use `Felix` |
| Unbound article title `Felix` | No label association is inferred |
| `:felix is in :garden.` with the configured phrase mode | One location assertion and two mentions |
| The same sentence with only entity references enabled | Two mentions; no location assertion |
| Escaped or code-form `:felix` | Literal text; no mention or assertion |
| A complex reported claim plus readable prose | Preserve attribution in data and the author's prose in the reader view |

Before implementation, verify the lookup and parser rules against these
examples, including forward references, Unicode, escaping, language selection,
and source changes. Complete sentence validation and Markdown integration
remain prototype requirements.

Review check, 2026-11-16: the five design notes passed local-link, fence, and
YAML/JSON/HTML checks; existing Turtle and JSON-LD examples still agree.
Twenty-five isolated label-policy cases covered missing names, precedence,
conflicts, discovery order, language, identity, and definition changes. These
exercise the proposed rules, not a working Oxie renderer or bare-ID parser.
