# Shared linked-data workspace

Draft for review, 2026-11-16. Extends the [main proposal](LINKED_DATA.md) and
[sentence design](LINKED_DATA_SENTENCES.md). Most features below are proposed.
The standalone loader now supports workspace namespaces, display labels, and
relation phrases. Site integration and all three sentence forms remain
unimplemented. See [checkpoint 3](LINKED_DATA_IMPLEMENTATION.md#checkpoint-3-workspace-namespaces-and-display-labels)
for language/YAML restrictions and
[checkpoint 4](LINKED_DATA_IMPLEMENTATION.md#checkpoint-4-shared-relation-phrases)
for the implemented phrase lookup and scope rules.
The [combined Markdown adapter](LINKED_DATA_IMPLEMENTATION.md#checkpoint-8-combined-markdown-reference-adapter)
handles labelled links and bare IDs in one conversion using a supplied label
catalogue. The [document metadata loader](LINKED_DATA_IMPLEMENTATION.md#checkpoint-9-document-metadata-and-workspace-inheritance)
now validates YAML settings and workspace inheritance. The
[metadata label collector](LINKED_DATA_IMPLEMENTATION.md#checkpoint-10-collect-metadata-labels-across-documents)
combines declarations from supplied documents before rendering, including later
definitions. The [link-label collector](LINKED_DATA_IMPLEMENTATION.md#checkpoint-11-collect-labels-from-authored-markdown-links)
now supplies eligible authored link wording from explicit body snapshots.
The [reference compiler](LINKED_DATA_IMPLEMENTATION.md#checkpoint-12-compile-reference-documents-from-snapshots)
now coordinates metadata, collection, and rendering from supplied snapshots.
Source discovery, sentence extraction, and site integration remain pending.
The [authoring guidelines](LINKED_DATA_GUIDELINES.md) state the user-facing
contract, including bare references, forward labels, and text-first rendering.

An Oxie project should have one shared place for namespaces, known resources,
display labels, and approved relationship phrases. Every opted-in document
can reuse it. This makes the simpler sentence syntax a third option:

```markdown
:felix is in :garden.
```

The workspace explicitly maps `is in` to `ont:locatedIn`. The sentence supplies
the two entity IDs and their order. The predicate has moved into shared
configuration; it has not disappeared or been guessed from English.
The two bare references display `Felix` and `the garden` using shared labels.
Authors can still supply occurrence text with `[Felix](:felix)`.

## Three ways to author the same assertion

| Option | Where the subject, predicate, and object come from | Best fit |
|---|---|---|
| 1. Whole-sentence RDFa attributes | `about`, `property`, `resource` on the sentence span | Explicit roles with varied wording |
| 2. Marked predicate | First entity reference, `.predicate` link, final entity reference | A visible choice of property in the source |
| 3. Registered phrase | First entity reference, shared phrase mapping, final entity reference | Short, repeated statements using an agreed vocabulary |

All three can yield `:felix ont:locatedIn :garden .`. They share the assertion
model, complete-sentence requirement, and provenance machinery. Option 3 is
the convenient form when its vocabulary is already configured; the other two
remain available. Bare references and labelled Markdown links are alternative
ways to fill the same entity slots in options 2 and 3. Bare references are now
part of the intended authoring contract, with parser work still required.

## A small file-backed workspace

Start with a local, version-controlled file in the consuming site's project:

```text
my-site/
  build.py
  linked-data/
    workspace.yaml
  source/
    post/
      garden.md
```

Proposed contents of `linked-data/workspace.yaml`:

```yaml
version: 1
language: en
prefixes:
  "": "https://example.org/entities.html#"
  ont: "https://example.org/vocab#"
terms:
  ":felix":
    labels: {en: "Felix"}
  ":garden":
    labels: {en: "the garden"}
  "ont:Cat":
    labels: {en: "Cat"}
  "ont:locatedIn":
    labels: {en: "located in"}
sentence_triples:
  relations:
    "ont:locatedIn":
      phrases: ["is in", "is located in"]
```

The top-level `version` versions the workspace schema. It does not replace
`LinkedData.version` in documents. `language` supplies a sentence-language
default and the language of these relation phrases. `terms` is a catalogue
for authoring assistance; its keys resolve to resource IRIs. `labels` maps
language tags to display strings. Labels alone are not sentence rules.

The standalone loader accepts this complete example as of checkpoint 4.
Relation declarations currently require explicit `language: en`; their only
supported phrases are `is in` and `is located in`, with whitespace folding and
case-sensitive matching. Each entry requires a `phrases` list; an empty list
is allowed. Loading the example produces configuration records, not triples.

Use one explicitly configured file initially. A proposed
`SiteConfig(linked_data_workspace=Path('linked-data/workspace.yaml'))` would
select it, defaulting to `None`. This field does not exist today. Resolve its
relative path from the working directory, following existing `SiteConfig`
path conventions. Do not discover a hidden machine-wide vocabulary.

A document's minimal linked-data metadata would be:

```yaml
LinkedData:
  version: 1
  sentence_triples:
    mode: registered_phrases
```

This inherits namespace bindings, language, and relation mappings. It enables
option 3 and also permits option 2. Use `mode: marked` for option 2 alone.
With no document `sentence_triples` section, neither automatic form is active;
entity mentions and explicit RDFa annotations remain available under their
own rules. A workspace's presence never activates old Markdown documents.
Workspace configuration supplies mappings, not an inherited activation mode.

The two identities in the example resolve to:

```turtle
<https://example.org/entities.html#felix>
    <https://example.org/vocab#locatedIn>
    <https://example.org/entities.html#garden> .
```

This is one domain assertion, plus two document-to-entity mention triples in
the separate mention graph. Display labels in `terms` add no graph triples.

The workspace file is Oxie configuration, not RDFa syntax or a JSON-LD
`@context`. RDFa supplies the output roles through `about`, `property`, and
`resource`; its own prefix and vocabulary rules remain distinct from this
Markdown authoring profile. Emit fully expanded IRIs in generated RDFa so a
reader needs no workspace file to interpret the HTML. See
[RDFa processing](https://www.w3.org/TR/rdfa-core/#s_sequence).

## What is shared, and what keeps its own scope

| Shared input | Responsibility | Does not imply |
|---|---|---|
| Prefix bindings | Expand compact names into IRIs | Importing an ontology or creating a web page |
| Known resources and labels | Help authors find IDs and display readable names | Entity identity from a bare word, or an RDF type assertion |
| Relation phrases | Map a supported sentence frame to a predicate IRI | General English understanding or matching arbitrary synonyms |
| Language default | Select compatible sentence rules | A language tag on every RDF literal |

Keep authored facts in their source documents or explicit data blocks, and
build the aggregate dataset from those sources. Do not write extracted facts
back into the workspace. Otherwise deleting a sentence could leave its old
assertion behind in a second store.

`terms` is optional and open: a resolvable resource need not already be listed
to be mentioned or used in a statement. Offer unknown-term diagnostics without
claiming the RDF is invalid, and do not warn on every intentionally unlabelled
ID by default. A strict catalogue can be a later opt-in policy.

For this first schema, catalogue labels are presentation metadata. A published
vocabulary would require an explicit RDF export contract; do not silently
turn a label into `rdfs:label`, a phrase into a property definition, or
`ont:Cat` into the type of `:felix`. Standard vocabulary publication could
later use [SKOS preferred and alternative labels](https://www.w3.org/TR/skos-reference/#labels).
Those label properties do not define sentence-to-predicate extraction rules.

RDF identity rests on the expanded IRI. Reusing the same IRI in two documents
refers to the same resource; two resources named Felix do not merge merely
because their labels match. See [RDF IRI scope](https://www.w3.org/TR/rdf11-concepts/#section-IRIs).
Changing a label preserves identity; changing its IRI requires a deliberate
migration. Do not mint IDs from filenames or silently add `owl:sameAs`.

The initial workspace belongs to a configured project, rather than every
installation of the Oxie library. Several sites can deliberately point to
the same checked-out workspace. Preserve its absolute IRIs across those
sites; do not rebase them to each site's publication URL. A web catalogue at
the illustrated hash IRIs still needs actual pages and anchors.

## Shared label resolution

Collect a build-wide display catalogue before rendering. Scope is the configured
workspace plus all included, opted-in Markdown sources in this build, not
unrelated files, excluded drafts, previously generated HTML, or fetched web
pages. A separate site's documents are not automatically included merely
because it uses the same workspace file.

All lookup keys are expanded resource IRIs. Resolve each declaration or
occurrence in its own document namespace context before combining candidates.
Different prefixes for the same IRI can share a label; identical `:felix`
spellings under different default namespaces cannot. Keep the original token
on each reference for fallback and exact source reporting.

Use these source tiers for an automatic reference:

| Priority | Source | Eligibility |
|---|---|---|
| 1 | `terms[ID].labels` in the workspace or document `LinkedData.terms` | Explicit shared display declarations; plain, nonempty strings |
| 2 | A document's `Title` with `LinkedData.subject: ID` | Explicitly bound entity title; no binding from an ordinary mention |
| 3 | Explicitly asserted `skos:prefLabel` | A string literal naming this exact IRI, when structured input is supported |
| 4 | Explicitly asserted `rdfs:label` | Same eligibility; multiple labels may need disambiguation |
| 5 | Visible text of labelled semantic Markdown links | Nonempty plain text or simple emphasis; exclude `.predicate`, `.ordinary`, images, code, raw HTML, and blockquotes |
| 6 | Original compact token | No usable unique label exists |

`LinkedData.terms` uses the workspace's `terms` shape and contributes shared
declarations; it is not a document-only display override. `LinkedData.subject`
accepts one resolvable resource ID and binds `Title` only. It does not supply
implicit subjects, rename the document IRI, or assert `schema:about`.
Both fields are supported by the standalone metadata loader as of checkpoint 9;
checkpoint 10 collects these candidates across supplied documents. The host
must still supply YAML snapshots and choose which documents belong to the build.

For each language, identical preferred declarations across files coalesce;
conflicting preferred values for the same IRI and language are errors naming
both sources. Duplicate keys within a single YAML mapping remain errors.
For titles, RDF labels, or occurrence labels, collect distinct strings: one wins;
several at the highest available tier yield an ID fallback and a diagnostic.
Do not choose from a lower tier to conceal that ambiguity. Explicit occurrence
text always stays as authored, even when it differs from the selected name.

Choose language buckets in this order: document `LinkedData.language`, then
workspace `language` when different, then untagged labels. Within the first
nonempty bucket, apply the tier order above. Map untagged explicit labels to
`und` in `labels`; an occurrence or title with no effective language enters
that bucket. Do not translate or infer regional fallback: `en-GB` only falls
back to `en` when `en` is the configured workspace language. Compare language
tags case-insensitively and reject duplicate canonical tag keys. For inferred
text, fold visible whitespace, preserving spelling, case, and punctuation;
never apply this display processing to resource IRIs.

RDF label lookup reads only direct, explicitly asserted label triples for an
IRI subject, with a nonempty language-tagged string or `xsd:string` object.
Use their literal language, not the document's language. Match fixed absolute
predicate IRIs, not the spelling of a rebound `rdfs` or `skos` prefix. Ordinary
example fences and the contents of reported/reified claims do not supply
asserted labels. Keep all original RDF facts even when display selection finds
them ambiguous; choosing a display label is a separate presentation policy.
This tier becomes available with structured statement parsing, and does not
require the earlier entity-reference milestone to parse unsupported fences.

Bare references and generated labels never contribute label candidates. Do not
recursively expand IDs or Markdown inside selected labels. The catalogue must
not depend on its own rendered output. Reading a `title` attribute on a link,
an ordinary heading, or a reified claim is not a label declaration.

Unknown labels preserve the authored ID; they do not prevent mentions or
formally mapped triples. Missing namespace bindings remain resolution errors.
For an automatic sentence, a substituted label must fit one entity slot. If
it would introduce a second sentence or an unsupported display boundary, use
the ID fallback there and report the display issue. Never reparse a generated
label as a predicate or let it change the source's entity roles.
[Checkpoint 18](LINKED_DATA_IMPLEMENTATION.md#checkpoint-18-controlled-sentence-display-labels)
implements `select_sentence_label` with the restricted
`controlled-entity-labels-v1` alphabet. Abbreviations, periods, unsupported
punctuation, and structural breaks currently fall back to the exact authored ID
with a diagnostic. Missing labels fall back silently; ambiguous choices retain
their diagnostic and declaration sources. An unsupported choice never selects a
weaker label or another language instead. The original choice remains available
for review, and ordinary reference rendering retains its broader label policy.

The check controls supported display boundaries, not noun-phrase grammar or
semantic truth. Generated text stays opaque and requires context-appropriate
escaping when rendered.
[Checkpoint 19](LINKED_DATA_IMPLEMENTATION.md#checkpoint-19-reference-origin-through-sentence-analysis)
now retains whether each projected entity was a bare ID or an authored link.
`select_reference_label` uses this origin to select only for bare references;
explicit links and references with unknown origin receive no replacement.
Identical visible text is insufficient to distinguish them. Predicate wording
is never supplied by this selector.
[Checkpoint 20](LINKED_DATA_IMPLEMENTATION.md#checkpoint-20-isolated-statement-rendering)
applies choices to original nodes in an isolated statement renderer, preserving
authored wording and markup. Only accepted statement slots receive automatic
labels there; reference-wide rendering and batch integration remain separate
work. Supply a completed catalogue for cross-document/body-occurrence labels;
the renderer's default catalogue includes only workspace and document metadata.

Record which label source supplied each automatic display. Adding, changing,
or removing a candidate invalidates every dependent occurrence, including
earlier documents. Rebuild the catalogue from current inputs instead of
persisting learned labels back to the workspace. Changing a label preserves
RDF identity and the explicitly selected predicate.

## Scope and conflict rules

1. Load the workspace once per build, validate it, and freeze its configuration
   snapshot. Collect document label contributions before freezing the derived
   build catalogue and rendering.
   Missing configured files, duplicate YAML keys, unknown schema fields,
   unsupported versions, and invalid types fail with a source location.
   Apply the main proposal's prefix and YAML validation rules here too.
2. Resolve workspace term keys and relation keys using the workspace's own
   prefixes. Store their absolute IRIs and source locations. Different compact
   keys expanding to the same resource must not silently overwrite each other;
   diagnose duplicate entries even if their text is identical.
3. Each document receives a fresh effective context: workspace prefixes,
   then document prefix overrides; workspace language, then document language.
   Diagnose a prefix override that changes an inherited binding. Prefer a
   new prefix name when it describes another vocabulary.
4. Inherited terms and relation keys have already been expanded. A document
   override must never reinterpret them. Resolve document-local relation keys
   in the document context; an entry for the same expanded predicate and
   language replaces the inherited phrase list as a unit. An empty list
   removes that mapping locally. No change leaks into another document.
5. Phrase entries retain their declaration language. A document language
   override does not translate inherited phrases. Select only entries for the
   chosen language, and fail an enabled profile with no compatible mappings.
   The initial automatic grammar supports `en`; other languages need their
   own explicitly supported profiles.
6. Build a reverse lookup from `(language, normalized phrase)` to a set of
   predicate IRIs. A repeated phrase for one IRI deduplicates. A phrase mapped
   to different IRIs is ambiguous: report the conflicting definitions and
   never choose by file order, popularity, or guessed entity type. If an
   option-3 sentence uses it, fail that candidate with both choices. Option 2
   can select the property explicitly; option 1 can declare all three roles.

For example, rebinding `ont` inside a document does not change a workspace's
already-expanded `ont:locatedIn` rule. The build preview must show the actual
predicate IRI and the rule's origin, not only a potentially misleading compact
name. Likewise, overriding the empty prefix changes document entity IDs;
it does not move the workspace's existing Felix resource.

## Matching and review

In `registered_phrases` mode, option 3 consumes the entire supported sentence:
one entity reference, an approved plain-text relation phrase, another entity
reference, and a period. Phrase comparison folds visible whitespace and uses
Unicode NFC, preserving case. There is no substring, synonym, tense, or
negation matching. The [sentence design](LINKED_DATA_SENTENCES.md) defines
the boundaries, contexts, and diagnostic behavior.

`[Felix](:felix) is not in [the garden](:garden).` and a sentence ending in
`today` must not yield the positive, unqualified location triple. The original
`There is a [cat](:felix) in the [garden](:garden).` also remains mentions only:
it does not follow the registered subject-relation-object pattern.

Phrase mode is an authoring agreement: supported matching sentences are
assertions. It cannot infer whether surrounding prose makes a sentence ironic
or hypothetical. Use the explicit forms in mixed factual and hypothetical
writing. Code and blockquotes stay outside automatic assertion extraction.

A later workspace editor could offer term search, namespace completion, a
sentence template picker, and a preview containing the sentence, resolved
triple, matched rule, and source locations. Keep files as the source of truth;
an index or database is a rebuildable aid, not required infrastructure.

Editing a shared rule can change existing documents' extracted facts. Record
the workspace content digest, document-local configuration, and parser/profile
version with extraction provenance. Recompute affected documents and show
added and removed assertions for review; never leave a cached old rule active.
These are reproducibility requirements, not claims of implemented preview UI.
Public provenance must not expose local absolute paths.

## Delivery and checks

Add workspace loading, prefix inheritance, bare references, and a build-wide
label catalogue to the first entity-reference milestone. Add explicit
activation modes and phrase lookup to the sentence
milestone. Keep remote vocabulary imports, multiple workspace files, a visual
editor, and published vocabulary graphs as later work. If shared packages are
introduced, pin their contents and define conflict rules; ordinary builds
should stay offline.

Before implementation is accepted, verify two documents share the same entity
IRI and phrase mapping; documents without activation remain unchanged;
document overrides cannot mutate the workspace or another document; an
inherited rule survives prefix rebinding without reinterpretation; ambiguous
phrases cannot produce guessed assertions; labels never create facts; changing
or removing a rule invalidates derived output; and fresh builds of identical
inputs yield identical graphs and provenance. Check labels declared later,
bound and unbound titles, unique and ambiguous occurrence labels, language
selection, missing-label fallback, removed definitions, unchanged explicit
link text, and escaped bare IDs. The grammar examples and
metadata can be checked now; integration, sentence segmentation, and RDFa
round-tripping still need implementation prototypes.

Documentation checks on 2026-11-16 validated the four drafts' local links,
YAML/JSON/HTML examples, the existing six-triple Turtle/JSON-LD equivalence,
and this workspace's one-triple example. Twenty-three isolated probes using
Oxie's configured Markdown parser checked the proposed sentence shapes,
activation, qualifiers, and ambiguous-phrase fallback. These probes do not
implement or verify sentence segmentation, an independent RDFa processor,
or integration with the generator.
