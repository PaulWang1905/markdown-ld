# Linked data design proposal

Draft for review, 2026-11-16. These are proposed features, not functionality
available in oxie 0.5.0.

Start with the [authoring guidelines](LINKED_DATA_GUIDELINES.md) for the writing
contract: short references, labels defined anywhere, progressively explicit
statements, and readable prose. This document specifies the technical design.
The [implementation plan](LINKED_DATA_IMPLEMENTATION.md) maps that design to
the current generator and links to [review snippets](LINKED_DATA_CODE_REVIEW.md).

Oxie should let authors identify entities and express relationships while
writing prose. `[cat](:felix)` identifies a referent; two entity links alone
cannot establish a relationship. A statement needs an explicit predicate and
unambiguous subject and object roles. Keep entity identity, the text mentioning
it, and statements about it separate throughout the build.

The recommended first milestone is namespace resolution, bare and labelled
entity references, shared label lookup, and document mentions exported as
JSON-LD, with optional shared workspace defaults.
The second adds three sentence forms: explicit RDFa attributes, a marked
predicate, and two entity references joined by a registered relationship phrase.
Turtle blocks provide bulk authoring over the same assertion model. Entity
indexes, richer provenance, and validation can build on that foundation.

See [worked examples](LINKED_DATA_EXAMPLES.md) for authoring syntax, expected
HTML and RDF, alternatives, and cases that must not create assertions.
The [sentence extraction design](LINKED_DATA_SENTENCES.md) specifies sentence
scope, role assignment, controlled phrases, and cases that require a rewrite.
The [shared workspace design](LINKED_DATA_WORKSPACE.md) defines reusable terms,
phrase mappings, document activation, and conflicts across a project.

## Decisions for review

| Decision | Proposed default | Alternative worth considering |
|---|---|---|
| Entity syntax | Bare `:local` or `prefix:local` for automatic labels; `[label](ID)` for occurrence wording | Full-IRI `{.entity}` links for IDs outside the compact grammar |
| Shared labels | Collect all included sources before rendering; unknown labels display the authored ID | Explicit preferred labels resolve ambiguous occurrence wording |
| Activation | A document with `LinkedData.version: 1` opts in | Site-wide activation after an explicit migration |
| Namespace scope | A configured project workspace, then document overrides | Require all bindings in every document for portability |
| Shared vocabulary | One local workspace file for prefixes, known resources, labels, and phrase mappings | Versioned shared packages later |
| Unknown compact destinations | Leave unmarked unknown schemes as links and report a diagnostic | Reject them in an opt-in strict mode |
| Entity rendering | Bare references display readable inline text; authored Markdown links retain link behavior | Optional hyperlinks or tooltips for bare references |
| Meaning of a reference | Record a mention of the resource | Record only occurrences, with mention export disabled |
| Triple authoring | Three sentence options: RDFa attributes, `.predicate`, or registered plain-text phrases; Turtle for bulk data | Structured YAML as a later alternative |
| Sentence scope | Each assertion covers one complete sentence; no cross-sentence role matching | Richer statement groups require a separate format |
| Automatic sentence extraction | Complete subject-relation-object pattern under document `marked` or `registered_phrases` mode | General NLP can suggest markup for author review later |
| Triple display | Preserve annotated prose; data blocks need not appear in the reader view | Optional statement tables, source view, and author preview |
| Identity for locally published entities | Stable HTTP identifiers; hash identifiers fit static hosting | Slash identifiers with an explicit hosting policy |
| Statement metadata | Preserve source per assertion occurrence | Start with document provenance only |

The syntax choice does not determine the ontology. Authors select vocabulary
terms and their intended meanings; Oxie resolves and records them.

## Markdown grammar and syntax choices

Oxie uses Python-Markdown, which explicitly does not implement CommonMark.
Both its actual extension configuration and CommonMark are useful checks:
the former determines Oxie's output, while the latter indicates portability.
See [Python-Markdown](https://python-markdown.github.io/#goals) and
[CommonMark link grammar](https://spec.commonmark.org/0.31.2/#links).

| Source | Current behavior | Design consequence |
|---|---|---|
| `:cat` | Plain text | Planned bare reference with shared-label lookup; requires token boundaries and escape handling |
| `cat(:cat)` | Plain text | Does not delimit the label independently |
| `cat(ontologyns:cat)` | Plain text | Same ambiguity for multiword labels |
| `(cat):cat` | Plain text | Custom syntax with little Markdown precedent |
| `[cat](:cat)` | Link with `href=":cat"` | Reuse the link structure and resolve its destination |
| `[black cat](ont:Cat)` | Link with `href="ont:Cat"` | Handles multiword and formatted labels |
| `[cat]{ref=":cat"}` | Plain text under the current extension set | Needs a span extension and defined semantics |
| `[cat](:cat){.entity}` | Link with an `entity` class | Existing attribute support can express explicit intent |
| `:cat:` | Emoji | Avoid colon-delimited shorthand |
| `[cat]:cat` on a line by itself | Hidden link reference definition | Do not use bracket-colon notation for visible mentions |
| `[[ont:Cat\|cat]]` | No dedicated wiki-link parser is configured | Adds another syntax and a pipe interaction with tables |

These results were checked with Markdown 3.10.3 and PyMdown 11.0.1 using
Oxie's configured extensions, and with markdown-it-py's CommonMark preset.
They are grammar observations, not tests of the proposed semantic extension.
Dependency ranges allow other versions, so implementation must check the
supported range rather than assume one installed version is universal.

The existing `extra` extension includes
[attribute lists](https://python-markdown.github.io/extensions/attr_list/).
PyMdown's [emoji syntax](https://facelessuser.github.io/pymdown-extensions/extensions/emoji/)
explains the `:cat:` conflict. Pandoc's
[bracketed spans](https://pandoc.org/MANUAL.html#extension-bracketed_spans)
offer a useful precedent for future annotations without links.

Ordinary Markdown renderers can parse the proposed short links, but they do
not expand the namespace. Full URLs with `{.entity}` keep the link functional,
although CommonMark displays the unsupported `{.entity}` marker as text.
Oxie could later export a portable Markdown copy with expanded destinations
and its semantic markers removed. Do not rewrite the author's source files
as part of a build.

## The semantic model

| Concept | Example | Meaning |
|---|---|---|
| Document | `https://example.org/post/garden.html` | The published article |
| Entity | `https://example.org/entities.html#felix` | The animal identified as Felix |
| Vocabulary term | `https://example.org/vocab#Cat` | A class defined by the chosen vocabulary |
| Mention occurrence | The word `cat` in a particular sentence | A span of text referring to an entity |
| Assertion occurrence | An authored subject, predicate, object triple | A claim contributed at a particular source location |

An identifier does not itself assign a type. `[cat](ont:Cat)` references the
class; `[cat](:felix)` references an individual. The type assertion is
`:felix a ont:Cat .`. Capitalization is a naming convention, not a type system.

Explicit link labels remain as authored on their occurrences. Calling Felix
"the cat" does not assert `rdfs:label "the cat"`. A unique eligible occurrence
label may supply a fallback display name for bare references; a declared shared
label or bound title takes precedence. Two occurrences with different labels
may identify the same entity. Equal labels do not imply equal identities.
See the [shared-label rules](LINKED_DATA_WORKSPACE.md#shared-label-resolution).

An RDF graph is a set of triples, while authors can supply the same triple
several times. Retain the occurrences and their provenance even when the
graph deduplicates the triple. See
[RDF graphs and terms](https://www.w3.org/TR/rdf11-concepts/#section-rdf-graph).

By default, each semantic reference, bare or linked, contributes a
document-to-entity `schema:mentions` triple. This records a reference without declaring the
resource the article's main topic; that matches
[Schema.org mentions](https://schema.org/mentions). Repeated mentions produce
one graph triple and multiple occurrence records. Generated relations use
fixed vocabulary IRIs, such as `https://schema.org/mentions`, independently
of the author's prefix bindings. Rebinding a prefix named `schema` must not
change that generated predicate. Entity links alone do not infer `schema:about`,
`rdf:type`, or a relationship between adjacent links. Sentence assertions need
their own explicit attributes or activated, registered pattern.

In particular, `There is a [cat](:felix) in the [garden](:garden).` yields
references to Felix and the garden, but no `ont:locatedIn` assertion. The
English word `in` is not a predicate identifier. Even three ordinary links
do not designate their roles. The sentence feature adds an explicit mapping;
it does not revise these entity-link semantics.

## Metadata and reference resolution

Add this section to the existing capitalized frontmatter fields:

```yaml
LinkedData:
  version: 1
  language: en
  prefixes:
    "": "https://example.org/entities.html#"
    ont: "https://example.org/vocab#"
    schema: "https://schema.org/"
    rdfs: "http://www.w3.org/2000/01/rdf-schema#"
```

`ont` is an arbitrary author-selected name; `ontologyns` works equally well.
The empty string defines the default prefix. `:felix` expands to
`https://example.org/entities.html#felix`, and `ont:Cat` to
`https://example.org/vocab#Cat`.

Use literal namespace-plus-local-name concatenation, preserving case and
the namespace's final `/` or `#`. A default prefix is not a document base
URL or JSON-LD's `@vocab`. Namespace expansion follows
[Turtle prefixed names](https://www.w3.org/TR/turtle/#prefixed-name).

For version 1:

- `LinkedData` is a mapping with the integer `version: 1`. Its presence
  enables the feature only for that document. Unsupported versions and
  Boolean values such as `version: true` fail. Prefix defaults alone do not
  activate a document.
- A configured local workspace supplies optional prefix defaults. Document
  bindings override them within that document; converters never share mutable
  maps. Workspace terms and relation keys resolve in their declaration context
  and are not reinterpreted by those overrides. See the
  [workspace scope rules](LINKED_DATA_WORKSPACE.md#scope-and-conflict-rules).
- `LinkedData.terms` can contribute shared display labels, using the workspace
  term schema. `LinkedData.subject` can bind this document's `Title` to one
  resource. These declarations are collected across the build and do not
  supply implicit triple subjects or automatic RDF label assertions.
- Prefix keys and values must be strings; values are valid absolute HTTP or
  HTTPS IRIs. Empty values, duplicate YAML keys, and malformed maps fail with
  the document path and field name. Quote YAML-sensitive keys such as `"on"`
  so the current YAML loader does not interpret them as Booleans. Duplicate
  keys must be detected while loading opted-in metadata, before a dictionary
  has discarded the duplicates; preserve the legacy loader path otherwise.
- Nonempty prefix labels use `[A-Za-z][A-Za-z0-9_-]*`. Leading underscores
  are excluded to match Turtle's prefix grammar, even if a particular parser
  accepts them. The empty label is allowed separately. See
  [Turtle PN_PREFIX](https://www.w3.org/TR/turtle/#grammar-production-PN_PREFIX).
- Compact inline local names contain Unicode letters, marks, decimal digits,
  underscores, or hyphens, and start with a letter, decimal digit, or underscore.
  Names containing other punctuation use explicit full-IRI entity links.
  This deliberately small inline profile is not the entire Turtle grammar.
- Reserve `http`, `https`, `mailto`, `tel`, and `urn` in this initial profile;
  they cannot become prefix bindings. Scheme comparison for this
  reservation is case-insensitive; RDF prefix names remain case-sensitive.
- The first release emits clickable HTTP or HTTPS entity links. Other RDF
  IRI schemes remain available inside explicit Turtle data, without becoming
  active browser links in statement tables.
- Prefix maps are local configuration. Reading one does not fetch, import,
  validate, or execute a remote ontology or JSON-LD context.

Reference handling should have an explicit order:

| Parsed Markdown link | Action in an opted-in document |
|---|---|
| `.predicate` role marker | Dispatch to the enabled sentence profile before mention collection; conflicting markers or a missing profile fail |
| Both `{.ordinary}` and `{.entity}` | Error because the intents conflict |
| `{.ordinary}` | Preserve link behavior; skip semantic interpretation |
| `{.entity}` | Require a resolvable compact name or an absolute HTTP(S) IRI; error otherwise |
| Destination begins `:` | Require the default prefix and a valid local name; error otherwise |
| Destination uses a declared prefix | Resolve and record an entity mention; invalid local names fail |
| HTTP(S) URL, another reserved scheme, or a relative destination without a leading URI scheme | Preserve as an ordinary link |
| Unrecognized `name:value` destination | Preserve as an ordinary link and report a diagnostic |

Custom schemes such as `zotero:` can be marked `{.ordinary}` to suppress the
diagnostic. `[cat](ontt:Cat){.entity}` must fail if `ontt` is undefined;
the same unmarked typo receives a diagnostic because it cannot be reliably
distinguished from an intentional custom URI scheme. An optional strict
policy can turn these diagnostics into failures. Do not classify every
absolute URI as an ordinary link first: `ontt:Cat` is itself syntactically
an absolute URI and would bypass the diagnostic. Scheme detection applies
only at the start; `./notes/name:value` and `#section:name` are relative
destinations, not prefix candidates.

Apply the same rules to inline and reference-style links after Markdown has
resolved link definitions. Honor backslash escapes and code spans. Image
nodes do not create mentions, but a surrounding explicit Markdown link does:
`[![cat](cat.png)](:felix)` mentions Felix and uses the image's alt text as
its occurrence label. Raw HTML anchors are outside this extraction contract;
Markdown links parsed inside an enabled `markdown="1"` HTML container still
participate.

Attribute lists can replace a link's `href`. Capture the original Markdown
destination and reject a changed `href` from an attribute list when either
destination would make the link semantic, unless `{.ordinary}` explicitly opts out.
The visible destination and the graph identity must never disagree silently.

### Bare references and literal text

In opted-in prose, recognize complete `:local` and declared `prefix:local`
tokens using the same compact-name grammar and namespace resolver as links.
They create the same mention records but obtain display text from the shared
label catalogue. Missing labels use the exact source token; the absence of
a label never creates an error by itself. A bare unknown named prefix remains
literal text with the same unknown-prefix diagnostic policy as links.

Token recognition must operate on eligible Markdown source text, preserving
escape and node origin information. Exclude code, math, raw HTML, attributes,
URLs, link destinations and titles, and existing link/image labels. Do not
create nested links or reparse substituted labels. Allow bare references in
ordinary prose, headings, list and table text; automatic sentence assertions
remain restricted to their separately supported containers.

Require a left boundary at the start of eligible text, whitespace, or an
opening delimiter such as `(` or a quote. Require a right boundary at text end,
whitespace, a closing delimiter, or trailing sentence punctuation. Unicode
letters, marks, digits, and identifier punctuation cannot split a larger token.
In particular, do not take `:felix` out of `word:felix`, `/:felix`,
`:felix/path`, or `:felix.txt`. A period is terminal punctuation only when
followed by whitespace, an allowed closing delimiter, or text end. Keep
`:felix,` and `:garden.` as a reference followed by punctuation. Delimiters
removed by Markdown emphasis still need source-aware handling.

Colon-closed forms such as `:cat:` belong to the existing emoji syntax and
must not be partially consumed. Reserved schemes remain ordinary text/links.
The proposed `\:felix` escape suppresses recognition and renders `:felix`;
`ont\:Cat` similarly keeps `ont:Cat` literal. An escaped identifier cannot
serve as an entity slot in a sentence assertion.

CommonMark allows backslash escapes for ASCII punctuation, while Oxie uses
Python-Markdown and its configured extensions. The implementation must preserve
escape intent through that actual parser instead of assuming dialect equivalence.
See [CommonMark escapes](https://spec.commonmark.org/0.31.2/#backslash-escapes)
and [PyMdown emoji](https://facelessuser.github.io/pymdown-extensions/extensions/emoji/).
With the configured Markdown 3.10.3 and PyMdown 11.0.1 probe, both `\:felix`
and `ont\:Cat` already lose their backslashes in rendered HTML. Capture the
escape before that stage so literal examples do not become semantic tokens.
Prototype tokenizer ordering, underscores, escaped backslashes, emphasis,
Unicode boundaries, punctuation, and protected nodes before shipping.

The [checkpoint 6 lexer](LINKED_DATA_IMPLEMENTATION.md#checkpoint-6-bare-candidate-grammar-and-source-ranges)
now checks candidate shapes and escapes within caller-selected original-text
spans and preserves exact character offsets. The
[checkpoint 7 rendering prototype](LINKED_DATA_IMPLEMENTATION.md#checkpoint-7-bare-reference-rendering-prototype)
now renders bare references through the parser's public hooks using a supplied
label catalogue. Exact original-file ranges through the Markdown parser remain
deferred; the prototype reports source IDs and occurrence ordinals.
The [checkpoint 8 adapter](LINKED_DATA_IMPLEMENTATION.md#checkpoint-8-combined-markdown-reference-adapter)
handles bare and labelled references together, preserving explicit link wording.
The [checkpoint 9 metadata loader](LINKED_DATA_IMPLEMENTATION.md#checkpoint-9-document-metadata-and-workspace-inheritance)
validates document settings, inherits workspace defaults, and exposes local
label declarations. Host integration and sentence extraction remain pending.
The [checkpoint 10 collector](LINKED_DATA_IMPLEMENTATION.md#checkpoint-10-collect-metadata-labels-across-documents)
combines workspace and document metadata labels before rendering, so later
declarations can name earlier references. The
[checkpoint 11 collector](LINKED_DATA_IMPLEMENTATION.md#checkpoint-11-collect-labels-from-authored-markdown-links)
adds eligible authored link wording through a separate analysis pass, with
conservative exclusions. Sentence extraction remains pending.
The [checkpoint 12 reference compiler](LINKED_DATA_IMPLEMENTATION.md#checkpoint-12-compile-reference-documents-from-snapshots)
coordinates these stages for explicit document snapshots. It keeps ordinary
documents on their requested Markdown path and rejects enabled sentence modes
until triple extraction is implemented.

## Explicit triples

In an opted-in document, an `oxie-rdf` fence asserts its Turtle content.
This also applies inside lists and blockquotes; quoting the container does
not cancel an explicit assertion marker. A normal `turtle` fence is a code
example and contributes no triples. The explicit marker prevents
tutorials, counterexamples, and quoted source code from becoming assertions.

````markdown
There is a [cat](:felix) in the [garden](:garden).

```oxie-rdf
:felix a ont:Cat ;
       rdfs:label "Felix"@en ;
       ont:locatedIn :garden .
:garden a ont:Place .
```
````

The example adds four authored assertions and two generated mention triples.
Literal strings, language tags, datatypes, repeated predicates, collections,
and blank nodes should be parsed by an RDF library using RDF 1.1 Turtle.
Do not implement Turtle by splitting on spaces or punctuation. A release that
supports mentions but not assertion blocks must reject `oxie-rdf` in opted-in
documents, rather than silently omit the data. A missing optional RDF parser
must likewise produce an actionable error. Documents without `LinkedData`
retain normal Markdown rendering, including for such fences.

Parse each fence as an independent Turtle document, prepending the resolved
prefix map and using the article's canonical URL as its base. Prefix and base
declarations inside that fence affect only that fence. They do not change
prose references or later fences. Blank-node labels are local to a fence;
use IRIs to identify a resource across fences or documents. Exports include
their own declarations or expanded IRIs.

Malformed data fails the build with a document path and fence location.
Preserve a line map for any prepended declarations so diagnostics point to
the authored line. Preserve accompanying authored prose in the reader view;
the data fence itself is non-displaying by default. Offer a readable statement
table and original block in an optional inspector. Do not automatically invent
English sentences for arbitrary graphs. This revises the earlier table-first
proposal to meet the authoring guideline's regular-text output requirement.

## Identity and static hosting

A resource identifier and its description page have distinct roles. A stable
catalogue at `entities.html` can identify Felix as `entities.html#felix` and
contain a real `id="felix"` anchor. This works with static hosting without
requiring content negotiation or 303 redirects. The relevant alternatives
are discussed in [Cool URIs for the Semantic Web](https://www.w3.org/TR/cooluris/).

Namespace expansion alone does not create that catalogue, anchor, or a
description at an external URL. Initially authors supply existing identifiers
and publish their descriptions. A later optional entity catalogue can make
local identifiers dereferenceable and list every referring article.

Never derive a shared entity's identifier from the current article's filename
or the visible word. Renaming an article must not rename an animal, person,
or concept. Cross-document references use the same expanded IRI; prefix
spelling alone is not identity. Vocabulary bindings and identifiers belong
in version control because changing a binding changes graph identity.

## Output and provenance

Use one parsed semantic representation to generate HTML, JSON-LD, and Turtle.
In the proposed export profile, write node references as `{"@id": "..."}`
and keep uncoerced strings as literals. JSON-LD also supports context-based
IRI coercion, but explicit objects make the exported distinction clear.
Use local context definitions for the new graph so building it does not
depend on remote context retrieval. See
[JSON-LD node identifiers](https://www.w3.org/TR/json-ld11/#node-identifiers).

Proposed output layout:

| File | Contents |
|---|---|
| `post/garden.jsonld` | The document's mentions and asserted graph |
| `post/garden.ttl` | The same graph in standalone Turtle, from milestone 2 |
| `linked-data/dataset.jsonld` | Site dataset retaining graph names and provenance |
| `linked-data/dataset.trig` | Optional equivalent dataset in TriG |

Keep graph exports separate from the existing `posts_metadata.jsonld`
ItemList. A flat Turtle file cannot retain named-graph membership; do not
present it as a provenance-preserving replacement for the dataset.

Use a document-derived graph identifier such as `garden.html#assertions` for
authored facts and `garden.html#mentions` for generated mention facts. Record
the source relationship explicitly, for example with `prov:wasDerivedFrom`.
A graph name alone does not formally imply provenance in RDF.
See [named graphs](https://www.w3.org/TR/rdf11-concepts/#section-dataset) and
[PROV derivation](https://www.w3.org/TR/prov-o/#wasDerivedFrom).

Internally retain each assertion's source file, fence or span, source block,
expanded terms, and source revision or content digest. Public exports can
refer to the published document and explicit fragments; local absolute paths
are diagnostic data and should not be published. Use source dates only when
their meaning is known, and do not insert build timestamps into unchanged
output.

Identical triples from two articles retain both sources. Different objects
for the same subject and predicate remain separate triples: RDF properties
can be multivalued, so a difference is not automatically a contradiction.
Ontology-aware conflict checks require separately configured constraints.

## Sentence assertions

Support the explicit RDFa sentence form:

```markdown
[Felix is in the garden.]{about=":felix" property="ont:locatedIn" resource=":garden"}
```

The attributes supply subject, predicate, and object. They follow
[RDFa terminology](https://www.w3.org/TR/rdfa-primer/); the sentence's wording
does not determine the triple. Require all three terms on the span, one
complete sentence, and a configured sentence language. This is a restricted
Oxie authoring profile; RDFa itself does not impose sentence boundaries.
Literals need a distinct `content` form with language or datatype rules.

The second option uses a marked predicate in a controlled
subject-relation-object sentence:

```markdown
[Felix](:felix) [is in](ont:locatedIn){.predicate} [the garden](:garden).
```

Under an opted-in sentence profile (`mode: marked` or `registered_phrases`),
the middle marker assigns the predicate role. Exactly one entity reference
on either side supplies the subject and
object. Require the complete sentence to match, with a registered affirmative
phrase for the predicate and no extra clauses or qualifiers. Ordinary prose
and property mentions remain ordinary references. A sentence detector alone
cannot validate the relationship or map an English verb to an ontology.

The third option moves the predicate mapping into the shared workspace or
document metadata, allowing the easier source:

```markdown
[Felix](:felix) is in [the garden](:garden).
:felix is in :garden.
```

This requires document `sentence_triples.mode: registered_phrases` and an
unambiguous registered mapping from `is in` to `ont:locatedIn`. The predicate
is declared once in configuration. A workspace alone does not enable sentence
matching; missing mappings and extra qualifiers cannot produce a guessed fact.

All three forms produce `:felix ont:locatedIn :garden .` without a separate
Turtle block when their respective checks pass. Use the
[sentence design](LINKED_DATA_SENTENCES.md) for the proposed grammar, metadata,
RDFa output, sentence validation, and rejection examples.

[PyMdown BracketSpan](https://facelessuser.github.io/pymdown-extensions/extensions/bracketspan/)
was introduced in 12.0 and requires attribute lists. Oxie currently allows
PyMdown versions from 10.0 and does not enable BracketSpan. Adopting it needs
a dependency compatibility decision, including Oxie's supported Python
versions. Implementing the span grammar alone does not implement RDFa
extraction; both graph and HTML output must use the same resolved semantics.

## Future authoring ideas

### Text spans as first class annotations

Document mentions lose where a resource was mentioned. Keep an occurrence
record from the beginning, then expose it through the
[Web Annotation model](https://www.w3.org/TR/annotation-model/#text-quote-selector).
An annotation can associate an entity with a target span described by an
exact quote and nearby prefix and suffix text. An explicit HTML anchor gives
readers a direct link to that occurrence.

Do not equate Markdown source offsets with rendered-text offsets. Formatting,
HTML entities, and Unicode affect selection. Define normalization before
exporting selectors; positions count Unicode code points. Quote context helps
locate edited text but cannot guarantee a unique match. A stable authored
annotation ID and a recorded source revision are preferable for durable
citations; generated occurrence IDs are only stable for unchanged input.

### Claims about claims

"A witness says Felix was in the garden" must not automatically assert that
Felix was there. Preserve the reported statement as a separately identified
claim and attach its attribution or source. RDF 1.1 reification offers a
portable representation whose presence does not entail the described triple.
See [RDF reification semantics](https://www.w3.org/TR/rdf11-mt/#reification).

The [examples](LINKED_DATA_EXAMPLES.md#reported-claims) show an explicit
statement resource. Reification describes a statement occurrence; it is not
a quotation of the exact original sentence. Attach the source text separately
when that matters. A future authoring interface could distinguish asserted,
reported, and hypothetical claims before creating the corresponding graph.

[RDF 1.2 Turtle](https://www.w3.org/TR/2026/WD-rdf12-turtle-20261007/)
also explores triple terms and annotations. That dated specification is a
Working Draft. Keep the first implementation on RDF 1.1 and verify parser
and export support before choosing a later statement representation.

### Authoring without Turtle

Structured YAML could support people who prefer explicit fields:

```yaml
Statements:
  - subject: ":felix"
    predicate: "ont:locatedIn"
    object:
      id: ":garden"
  - subject: ":felix"
    predicate: "rdfs:label"
    object:
      value: "Felix"
      language: "en"
```

This is an alternative under consideration, not an additional version 1
input format. Requiring `id` versus `value` distinguishes entities from
literals without guessing from colons. Supporting both YAML and Turtle
immediately would multiply documentation, validation, and equivalence work.

### Useful browsing and validation

An entity catalogue could show incoming mentions, outgoing relationships,
labels in different languages, and a link back to each source. A search for
`ont:Cat` could list explicitly typed entities and their referring pages.
The planned [local workspace](LINKED_DATA_WORKSPACE.md) supplies known terms
for future autocomplete and spelling checks without network access. Generated
entity indexes remain derived from source documents and workspace metadata.

[SHACL](https://www.w3.org/TR/2017/REC-shacl-20170720/)
can later validate graphs against configured shapes, such as requiring
particular properties or datatypes. Keep RDF syntax checking, vocabulary
lookup, constraint validation, and inference separate. An unknown term may
be valid RDF; a missing fact is not automatically false. Authors should opt
into stronger domain rules rather than inherit them from link rendering.

## Implementation boundaries in Oxie

The existing integration points are small, but metadata and render order
need attention:

| Existing code | Required responsibility |
|---|---|
| [content.py](../oxie/content.py), `Post.parse` | Determine the canonical URL and linked-data context before Markdown conversion; preserve the existing metadata fields |
| [site.py](../oxie/site.py), `IndexPage.parse` | Accept YAML metadata for opted-in home pages while preserving the legacy unfenced metadata format |
| [site.py](../oxie/site.py), `Site.markdown` | Accept a fresh document context; no shared prefix or graph state |
| [config.py](../oxie/config.py) | Select a local workspace; define diagnostics policy and export settings |
| Proposed workspace loader and label collector | Freeze workspace configuration, collect document labels, then resolve automatic display text before rendering |
| Proposed `oxie_linked_data` library | Own resolution, term and occurrence models, label/statement rules, validation, and RDF exports without importing Oxie |
| Library `python_markdown.py` adapter | Integrate bare tokens, parsed links, sentence spans, role markers, and custom fences with the semantic model |
| Proposed `oxie/linked_data_integration.py` | Map site snapshots/configuration to library inputs and connect prepared results to publication |
| [seo.py](../oxie/seo.py) and templates | Add semantic JSON-LD while preserving existing SEO output and script escaping |
| [site.py](../oxie/site.py), build orchestration | Gather documents, validate, render, export, and remove stale managed artifacts |

Initially ship the self-contained library in the same distribution as Oxie.
Keep a one-way dependency from the site adapter to the library, with no `Site`
or `Post` objects in the library API. The
[package boundary and extraction plan](LINKED_DATA_IMPLEMENTATION.md#package-boundary-and-future-extraction)
supersedes the earlier flat engine modules inside `oxie/`.

Record Markdown-origin link nodes and their original destinations during
inline parsing, then resolve their semantics after attribute assignment and
Markdown's unescape stage. Escaped punctuation can still be represented by
internal placeholders immediately after attribute assignment; compare and
validate decoded destinations, not those placeholders. This preserves
formatted labels, makes `.entity` visible, and allows `href` override
detection. Do not scan generated HTML or run a whole-document
substitution. Code, math, raw HTML anchors, and standalone image nodes do
not create mentions. Python-Markdown's
[extension API](https://python-markdown.github.io/extensions/api/)
provides the integration stages, but does not automatically provide exact
source positions for every parsed element. Capture fence locations and
occurrence order explicitly; precise inline source spans need a prototype.

Use [SuperFences custom fences](https://facelessuser.github.io/pymdown-extensions/extensions/superfences/#custom-fences)
to collect `oxie-rdf` blocks. It can swallow exceptions from custom handlers,
so accumulate structured diagnostics and raise from the outer document parse
before publishing output. Failed data must not quietly render as a normal
code example. Initially evaluate
[RDFLib](https://rdflib.readthedocs.io/en/stable/intro_to_parsing/)
as an optional linked-data dependency; select and test a version compatible
with Oxie's Python support instead of depending on whatever is newest.

Store a typed representation, rather than only strings:

```text
Workspace        resolved terms, prefixes, language-scoped rules, content digest
LabelCandidate   entity IRI, language, text, priority tier, source occurrence
DocumentContext  canonical IRI, source path, format version, effective context
Mention          entity IRI, authored token, explicit/automatic text, label source, locator
SentenceAssertion sentence interval, authoring mode, RDF terms, rule origin, diagnostics
Assertion        RDF subject, predicate, object, source occurrence
DocumentData     mentions, assertions, diagnostics, source digest
```

Objects distinguish IRIs, literals with language or datatype, and blank nodes.
Capture parser emission events before insertion into a set-valued graph;
reading back the graph cannot recover duplicate authored assertions. Use
fence-level source locations initially. Exact per-statement spans and lexical
forms require parser instrumentation, especially when one Turtle expression
expands into several triples.

Keep blank nodes disjoint across fences while assembling a document or
dataset. Canonicalizing each fence independently and then merging can assign
the same canonical label to different anonymous resources and collapse them.
Canonicalize the assembled scope, or use a proven scope-preserving strategy.
Stable serialization is separate from sorted JSON keys; symmetric blank-node
graphs need explicit reproducibility tests.

Oxie currently renders each post immediately after parsing it. For linked-data
builds, collect and validate all document data before rendering the pages and
aggregate exports, enabling references to later documents and useful build
errors. Collect explicit label declarations, bound titles, eligible link labels,
and supported asserted RDF labels across all included documents before resolving
bare references. Freeze
that derived catalogue; retain authored tokens and entity nodes so label
substitution never becomes a second semantic parse. Recompute displays after
definitions are added or removed, without rewriting source files.
The current `build()` cleans output first; preserving the last good
site on semantic validation failure requires moving validation before cleanup
or staging the build. This is part of the implementation design, not behavior
the current build already provides.

The SEO helper skips inline JSON-LD on undated documents. General semantic
data must not inherit that restriction. Keep the existing `BlogPosting` and
`ItemList` outputs compatible, and compose an additional explicit graph through
the template context when semantic data exists. Check both bundled templates
and already-scaffolded site templates. Entity information should not depend
on search-engine-specific assumptions about blog posts.

Track only generated linked-data files for cleanup. Rebuilding after removing
an annotation or disabling the feature must remove stale data without deleting
hand-authored files. Define collisions with collected static files explicitly;
prefer a diagnostic to silently replacing a graph export.

## Delivery and acceptance checks

| Milestone | Deliverable | Acceptance condition |
|---|---|---|
| 1 | Metadata, workspace, bare and labelled references, shared labels, mentions, per-document JSON-LD | Forward labels resolve independent of file order; absent labels preserve IDs; ordinary Markdown is preserved; undated pages export mentions |
| 2 | RDFa sentences, marked predicates, and registered phrase mode | All three yield equivalent assertions; complete sentence scope; missing or ambiguous predicates and unsupported wording never produce guessed facts |
| 3 | Turtle fences, dataset export, provenance, occurrence anchors | Worked RDF exports agree; duplicate occurrences and source graphs survive; example code contributes nothing |
| 4 | Backlinks, optional entity catalogue, claim authoring, optional SHACL | Sources remain navigable and asserted facts remain distinct from reported claims |

Required implementation checks:

- Prefix defaults, per-document overrides, missing defaults, invalid metadata,
  duplicate keys, reserved schemes, unknown prefixes, unknown versions,
  Boolean coercion, and generated predicates under rebound prefix names.
- Multiword labels, emphasis, escaped brackets, reference links, titles,
  Unicode names, escaped destinations, attribute overrides, images and image
  links, code spans and fences, math, raw HTML, parsed Markdown inside HTML,
  footnotes, nested lists, tables, and emoji.
- Language-tagged and typed literals, block-local declarations, repeated
  triples, blank-node scope before canonicalization, multiple sources, and
  conflicting-looking values. Include standard positive and negative Turtle
  grammar cases; acceptance by one parser alone does not prove conformance.
- An ordinary `turtle` fence and an entity-looking example inside any code
  block produce zero assertions or mentions.
- Sentence forms cover one complete sentence. Three ordinary links and the
  original two-link example create no domain triple. Predicate markers,
  document activation, shared or local relation phrases, role counts,
  qualifiers, and nested annotations follow
  the [sentence acceptance checks](LINKED_DATA_SENTENCES.md#integration-and-acceptance-checks).
- Workspace inheritance, phrase ambiguity, declaration language, identity
  stability, forward labels, label conflicts, fallback, escaping, and
  rule-change invalidation follow the
  [workspace checks](LINKED_DATA_WORKSPACE.md#delivery-and-checks).
- Serialized graphs round-trip by graph equivalence; named graphs retain
  membership; reported statements do not introduce the underlying triple.
- HTML attributes and JSON-LD values are escaped at their output boundaries,
  including text containing `</script>`.
- Builds remain offline; tests use temporary sites without npm or live
  ontology fetches. Invalid source locations name the authored file and fence.
  Unsupported reserved semantic fences and missing parser dependencies fail
  explicitly in opted-in documents.
- Repeated builds are deterministic, including blank nodes, and removing a
  source or disabling semantic output removes stale generated files.
- Disabled documents and sites retain existing behavior. Follow the repository's
  real-consumer before-and-after output comparison protocol when generator
  code changes, with a fixed hash seed and footer phrase.

Before implementation, the highest-value review choices are the shared workspace
schema, activation of the third syntax option, permitted controlled phrases,
and the sentence validator for explicit RDFa spans. Exact boundary handling
and prose-to-attribute agreement
have different limits; keep those limits visible rather than claiming unrestricted
natural-language understanding. Other features can follow the versioned contract.
