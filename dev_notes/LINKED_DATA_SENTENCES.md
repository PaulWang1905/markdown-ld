# Sentence based triple extraction

Draft for review, 2026-11-16. This extends the
[linked data proposal](LINKED_DATA.md). Controlled matching of supplied inline
sequences is implemented in
[checkpoint 14](LINKED_DATA_IMPLEMENTATION.md#checkpoint-14-complete-controlled-sentence-matching);
Markdown-to-container projection follows in
[checkpoint 15](LINKED_DATA_IMPLEMENTATION.md#checkpoint-15-project-markdown-into-sentence-inputs).
The APIs are composed with the conservative
[checkpoint 16 segmenter](LINKED_DATA_IMPLEMENTATION.md#checkpoint-16-conservative-sentence-segmentation)
by [checkpoint 17 document analysis](LINKED_DATA_IMPLEMENTATION.md#checkpoint-17-document-statement-analysis).
`analyze_statements` accepts original body text, raw YAML metadata, and an
optional workspace, returning accepted assertion occurrences, scoped candidates,
and diagnostics. Build-time sentence extraction is not yet enabled.
Workspace phrase configuration and deterministic lookup are implemented in
[checkpoint 4](LINKED_DATA_IMPLEMENTATION.md#checkpoint-4-shared-relation-phrases).
Broader mixed-prose segmentation, compiler activation, and RDFa output remain planned.
The matcher validates the controlled shape, not unrestricted English grammatical
completeness. Projection preserves parser-recognized roles, container context,
and barriers; it does not supply original-file ranges or a full renderable AST.
The [labelled-link prototype](LINKED_DATA_IMPLEMENTATION.md#checkpoint-5-labelled-markdown-link-prototype)
returns mentions without inferring predicates and rejects `.predicate` markers
in its public rendering APIs. The separate projection adapter and document
analyzer accept those markers as structural inputs for the matcher.

Entity references alone cannot express a relationship. In
`There is a [cat](:felix) in the [garden](:garden).`, Oxie can identify two
entities, but the word `in` supplies no formal predicate. Likewise, three
ordinary links do not automatically identify one subject, predicate, and
object. Keep this distinction as a design invariant.

The proposed sentence feature evaluates each complete sentence and extracts
a triple only when the sentence supplies an explicit, unambiguous mapping.
Keep three options: a sentence carrying RDFa attributes, a constrained
subject-relation-object sentence with a marked predicate, and the easier
two-reference sentence with a registered plain-text relation phrase. All produce
the same kind of assertion record. The third option may reuse a
[shared workspace](LINKED_DATA_WORKSPACE.md) instead of repeating mappings
in every document. Turtle blocks remain available for bulk data.
The [authoring guidelines](LINKED_DATA_GUIDELINES.md) make bare IDs and labelled
Markdown links interchangeable entity slots, with shared label lookup.

## Three proposed authoring forms

### Option 1: an explicitly annotated sentence

```markdown
[Felix is in the garden.]{about=":felix" property="ont:locatedIn" resource=":garden"}
```

This form is part of the planned design. The author supplies the three roles:

| RDF role | RDFa attribute | Value |
|---|---|---|
| Subject | `about` | `:felix` |
| Predicate | `property` | `ont:locatedIn` |
| Object | `resource` | `:garden` |

Resolve the attributes and emit `:felix ont:locatedIn :garden .`. The outer
span must cover one complete sentence, including its terminal punctuation.
Keep the visible words as written. The terms and their roles come from the
attributes, so alternate word orders can express the same declared triple:

```markdown
[In the garden, Felix is resting.]{about=":felix" property="ont:locatedIn" resource=":garden"}
```

The meaning comes from the explicit declaration; arbitrary English wording
does not prove that the declaration is a faithful paraphrase. In particular,
putting `not` in the sentence does not negate a positive RDFa assertion.
Show the resolved triple with the sentence in an author preview, and report
possible wording mismatches as diagnostics. A general prose validator cannot
certify their semantic agreement.

`about`, `property`, and `resource` are actual
[RDFa attributes](https://www.w3.org/TR/rdfa-core/#s_sequence).
Requiring exactly one value for each, an explicit subject, and a complete
sentence is an Oxie authoring profile. RDFa itself supports broader patterns
and does not require sentences. Do not advertise the profile as a full RDFa
parser. The initial form has an IRI object; literal objects need a separate
`content` plus language or datatype contract, mutually exclusive with
`resource`.

### Option 2: a sentence with a marked predicate

```markdown
[Felix](:felix) [is in](ont:locatedIn){.predicate} [the garden](:garden).
:felix [is in](ont:locatedIn){.predicate} :garden.
```

This is the explicit controlled form for the sentence-based idea. In this
restricted grammar, the first entity reference is the subject, the marked
middle reference is the predicate, and the final entity reference is the
object. The terminal period completes the sentence. No separate Turtle
statement is needed.

`.predicate` is an Oxie source marker, not an RDFa attribute. It distinguishes
a relationship use from a mention of an ontology term. In the ordinary prose
`Read about [locatedIn](ont:locatedIn).`, that link remains an entity reference
and creates no location assertion.

The sentence renders as readable prose and can compile to a valid RDFa span:

```html
<span about="https://example.org/entities.html#felix"
      property="https://example.org/vocab#locatedIn"
      resource="https://example.org/entities.html#garden"><a href="https://example.org/entities.html#felix">Felix</a> <a href="https://example.org/vocab#locatedIn">is in</a> <a href="https://example.org/entities.html#garden">the garden</a>.</span>
```

Put the relationship on the containing sentence. Adding `property` to the
middle link alone would not reliably establish the intended subject and
object. Generate HTML and exported RDF from the same resolved assertion;
do not extract the generated HTML a second time.

The subject and object links retain their ordinary mention records. The
predicate marker is a structural role and does not automatically create a
document mention of the property. The explicit attribute form need not
invent word-level mentions when its text contains no entity links. The three
forms must have equivalent assertion graphs; their mention records can differ.

### Option 3: two entity references and a registered phrase

```markdown
[Felix](:felix) is in [the garden](:garden).
:felix is in :garden.
```

This reduces repeated typing. The first entity reference is the subject and
the final one is the object. An exact phrase mapping supplies the predicate:
`is in` maps to `ont:locatedIn`, declared once in document metadata or the
shared workspace. Each entity slot accepts a bare compact ID, a labelled
Markdown link, or a mixture of the two across the sentence. The bare form
uses the shared label if available and otherwise displays the authored ID.
Two entity references alone still cannot supply a predicate;
the additional declaration and complete pattern provide it here.

The document must explicitly select `sentence_triples.mode: registered_phrases`.
In `mode: marked`, or with no sentence profile, the same unmarked sentence
produces only mentions. The workspace does not enable this mode by itself.
Both modes permit option 2; option 1 does not need a phrase registry.

Emit the same outer RDFa span as for option 2, keeping `is in` as ordinary
text between the two entity references. Bare references can render as ordinary
inline text rather than links; the containing span still expresses the triple.
Both controlled forms contribute two
mention records and one domain assertion. Phrase lookup adds no property
mention, label assertion, or ontology definition.

If the phrase maps to several predicates, report the ambiguity and extract
none; do not choose one from entity labels or types. An explicitly marked
predicate can disambiguate within the same document. The whole-sentence RDFa
form remains available when its wording falls outside the controlled grammar.

## What makes a sentence eligible

Three separate checks are needed:

1. **Sentence scope:** the candidate covers exactly one complete sentence.
2. **Formal roles:** one subject, one predicate, and one object resolve to RDF
   terms with the right roles. A predicate must be an IRI.
3. **Controlled wording:** for automatic pattern extraction, the whole sentence
   matches an approved affirmative template, with no unaccounted words.

A sentence boundary check alone does not establish subject-relation-object
structure. A linguistic parser identifying a verb also does not tell Oxie
which ontology property that verb means. `in`, for example, can describe
location, time, membership, or another relationship depending on context.

Use a small, versioned grammar for the first automatic profile:

```text
MarkedSentence := EntityReference Space PredicateReference Space EntityReference "."
PhraseSentence := EntityReference Space RegisteredPhrase Space EntityReference "."
EntityReference := semantic MarkdownLink | BareCompactReference
PredicateReference := MarkdownLink with exactly one .predicate marker
RegisteredPhrase := approved plain-text frame resolving to exactly one predicate
Space := one or more visible whitespace characters, including a soft line break
```

The entity references must resolve under the normal namespace rules. Reference-style
links are eligible after their definitions resolve. Bare IDs use the tokenizer
and literal escape rules in the main proposal. Source IDs supply the roles;
do not extract roles from their generated display labels. Labels must be nonempty
text within one sentence; allow simple emphasis, but initially exclude images,
raw HTML, code, math, nested links, and footnotes inside the reference slots.
These restrictions apply to automatic sentence extraction, not ordinary
entity mentions. A marker cannot also be `.entity` or `.ordinary`.
For automatic labels, use the workspace's single-slot display check and ID
fallback when a label would introduce unsupported boundaries. An unknown label
must not prevent a resolved bare reference from supplying its entity slot.

The checkpoint 14 matcher uses authored link text or the bare token spelling.
Its initial entity-text alphabet permits Unicode letters, marks, numbers, soft
whitespace, underscores, hyphens, colons, and straight/right-curly apostrophes.
Abbreviations such as `Dr. Felix`, decimal points, emoji, and other punctuation
are currently outside that subset; they produce an unmarked diagnostic or a
marked error. This is a conservative implementation limit, not a general rule
about valid names or natural-language sentences. The projection adapter accepts
simple emphasis inside link labels and preserves other rich content as barriers.
The [checkpoint 18 selector](LINKED_DATA_IMPLEMENTATION.md#checkpoint-18-controlled-sentence-display-labels)
now provides automatic display fallback for known bare entity slots, retaining
the rejected choice and its sources.
[Checkpoint 19](LINKED_DATA_IMPLEMENTATION.md#checkpoint-19-reference-origin-through-sentence-analysis)
preserves bare/link origin through projection, segmentation, and analysis;
`select_reference_label` selects only for confirmed bare references. Explicit
links and unknown origins retain authored content without automatic lookup.
[Checkpoint 20](LINKED_DATA_IMPLEMENTATION.md#checkpoint-20-isolated-statement-rendering)
adds an isolated renderer that privately retains original Markdown nodes, then
applies automatic labels only inside accepted statements. It returns HTML and
the original analysis; RDFa output and build activation remain pending. Other
bare references retain their parsed identifier text in this prototype. Generated
text is never sent back into matching, and safe automatic labels do not repair
unsupported authored sentence text. Outer emphasis around roles or phrases is
currently protected.

Option 2 has exactly three role-bearing references in that order and exactly
one predicate marker. Only whitespace may occur between those references.
Option 3 has exactly two entity references, with an approved plain-text phrase
between them; no third link, emphasis, or other markup in that phrase initially.
An unmarked property link never becomes a phrase merely because its visible
label matches. The final period must be outside the last reference token. Reject
extra prefixes, suffixes, conjunctions, clauses, question marks, exclamation
marks, and ellipses in this initial English profile. Do not take a matching
substring out of a larger sentence. A malformed candidate containing
`.predicate` is an error, not a successful build with a silently omitted fact.

Register the permitted relation phrases explicitly:

```yaml
LinkedData:
  version: 1
  language: en
  prefixes:
    "": "https://example.org/entities.html#"
    ont: "https://example.org/vocab#"
  sentence_triples:
    mode: registered_phrases
    relations:
      "ont:locatedIn":
        phrases: ["is in", "is located in"]
```

The document `sentence_triples` section requires an explicit supported `mode`.
`marked` enables option 2; `registered_phrases` enables options 2 and 3.
Without the section, both automatic modes are disabled. Unknown modes, a
missing mode, and malformed configuration fail. The `relations` mapping can
be omitted here when it is inherited from the workspace; an enabled mode
requires a compatible, nonempty effective registry.

The explicit RDFa form needs `LinkedData` and a sentence language, but does
not require the relation-phrase registry. Document `LinkedData.language` or
the workspace default supplies the language; it does not assign language
tags to RDF literals. Start the automatic profile with `en`, and reject an
unsupported profile rather than quietly apply English rules to another
language. Other sentence forms need a compatible boundary validator too.

The initial profile must validate phrases against a supported catalogue of
complete affirmative verbal frames, starting with `is in` and `is located in`.
An arbitrary phrase such as bare `in` is insufficient to make a declarative
sentence and must not become valid just because it appears in configuration.
Expanding the frame catalogue requires a defined grammar and acceptance cases;
the registry binds those frames to the author's predicate IRIs.

Resolve registry keys to predicate IRIs in their declaration context before
matching. Reject duplicate entries that expand to the same IRI in one scope;
a document override replaces a workspace entry for the same predicate and
language as a unit. Inherited keys must not be re-expanded under document
prefix overrides. Compare visible predicate text after Unicode NFC normalization
and whitespace folding, without stemming, synonym expansion, or punctuation
removal. Matching is case-sensitive unless an explicit future policy changes
it. These transformations must not normalize or rewrite the RDF identifiers.

Option 2 checks the phrase against its explicitly selected property's entry.
Option 3 looks up the phrase across all effective entries for the selected
language. If several predicate IRIs match, a used unmarked phrase is an error;
report every conflicting definition. A repeated phrase for the same IRI is
not ambiguous. Inheritance and language scope follow the
[workspace conflict rules](LINKED_DATA_WORKSPACE.md#scope-and-conflict-rules).

An approved phrase and fixed slot order form a small sentence template:
`{subject} is in {object}.`. The author supplies nominal labels for the entity
slots. This makes role assignment deterministic; it does not prove that an
arbitrary label is a grammatical noun phrase or that the fact is true.
For stricter writing support, add an optional entity-label lexicon and
template-driven authoring UI later. Controlled languages such as
[Attempto Controlled English](https://attempto.ifi.uzh.ch/site/docs/ace_interpretationrules.html)
illustrate why formal interpretation requires explicit construction rules.
Oxie is not adopting ACE or promising unrestricted English understanding.

`is not in`, `might be in`, and `was in` are not aliases of `is in`. They fail
unless a later, explicitly defined profile represents their different meaning.
The first profile supports affirmative, unqualified binary relationships.
Review the relation registry as semantic configuration: declaring a misleading
phrase can still produce misleading data. A blacklist of words like `not`
cannot replace that contract or detect every possible paraphrase.

## Sentence boundaries and difficult cases

Evaluate every sentence within supported prose containers, including multiple
sentences in one paragraph. Never carry an incomplete subject or predicate
into a later sentence, paragraph, list item, or table cell. In `marked` mode,
ordinary sentences without a predicate marker or RDFa span keep their normal
behavior. In `registered_phrases` mode, only complete supported patterns with
one resolved mapping produce assertions.

An unmarked sentence that does not match remains prose with ordinary mention
records. When it has two semantic references but an unrecognized relation or
unsupported shape, emit an authoring diagnostic explaining why no assertion
was extracted; a future strict policy can make these diagnostics errors.
An ambiguous registered phrase in an otherwise matching sentence is an error.
Malformed explicit `.predicate` or RDFa markup remains an error in either mode.
Never extract just a matching substring or drop qualifiers to make it fit.

Segment prose using an offset map back to Markdown inline nodes and preserve
bare-reference tokens as identified entity nodes during display substitution.
Destinations, attributes, code examples, and HTML tags are not sentence text.
Link labels are visible text, so a boundary inside a label needs diagnosis;
do not hide two sentences inside an opaque link token. Soft source line wraps
are whitespace, not sentence boundaries. Restrict extraction initially to
paragraphs and paragraph-like list content; headings, table cells, code, and
raw HTML are outside the automatic profile.

[Unicode sentence segmentation](https://www.unicode.org/reports/tr29/#Sentence_Boundaries)
provides a starting point, but punctuation is ambiguous: `Dr.`, decimal
numbers, and quoted speech need language-specific handling. Pin the selected
segmentation profile and test it. Do not use `text.split('.')` or claim that
the boundary detector proves grammatical completeness.

The implemented `controlled-reference-periods-v1` profile accepts an external
ASCII period immediately after an entity reference, followed by whitespace or
end-of-input. All input must satisfy this narrow boundary policy before any
segments return. It retains lossless ranges in the projected part sequence;
original Markdown source mapping is still pending. It does not implement the
default Unicode algorithm or prove that a candidate is a complete assertion.

Protected nodes, labels containing unsupported punctuation, structural breaks,
ordinary word periods, quotations, and incomplete tails stop segmentation of
the whole container. In particular, `Hello. :felix is in :garden.` is currently
unsupported even though its second sentence is a valid controlled form. The
segmenter raises `SegmentationError`. The document analyzer converts an
unmarked boundary failure to an `unsupported_boundary` diagnostic and skips
that whole container; separate eligible containers remain analyzable. A parsed
predicate marker makes the boundary failure fatal for the whole analysis.
Used ambiguous mappings and invalid marked wording are also fatal. The API
does not return a partial result after a fatal error and does not itself render
prose or collect a complete mention catalogue. Broader segmentation needs its
own acceptance cases rather than silently loosening this profile. Context and
activation checks precede segmentation; grammar and predicate lookup follow it.

An explicit RDFa wrapper declares its scope, but must still cover a single
complete sentence in its enclosing visible text. Boundary counting and a
final period are insufficient: `In the garden.` is a fragment. The explicit
form needs a language-specific completeness check for a supported declarative
clause, in addition to segmentation. Its validator and accepted constructions
are implementation gates; RDFa parsing alone cannot provide this check.

Reject a definite multi-sentence span, a partial-sentence span, or a fragment.
For an ambiguous or unsupported construction, report the location and request
an unambiguous rewrite; do not silently join or split claims. An annotation
cannot waive the sentence requirement by wrapping an arbitrary paragraph.
Names with abbreviations remain a validator test case and a prototype
requirement, not a claim of solved segmentation or English grammar.

| Candidate or construction | Initial result |
|---|---|
| Three slots, marked predicate, registered `is in`, terminal period | Extract one location triple |
| Two entity links joined by plain `is in`, complete sentence, unique mapping, `registered_phrases` mode | Extract one location triple |
| Same unmarked sentence in `marked` mode or with no sentence profile | Mentions only |
| Unmarked sentence uses a registered phrase mapped to two different properties | Error; select a property explicitly or revise the mappings |
| Two links with unregistered `is not in`, or a trailing `today` | No location assertion; diagnostic in phrase mode, error if explicitly marked |
| Original `There is a [cat](:felix) in the [garden](:garden).` | Two mentions only; no predicate is supplied |
| Three ordinary links with no predicate marker | Mentions only, even if the middle URI names a property |
| Extra `Maybe` or `not` outside a marked slot | Error for a marked candidate; do not discard the qualifier |
| Predicate label `is not in` or `might be in` | Error because it does not match the affirmative phrase registry |
| `[Felix](:felix) [is in](ont:locatedIn){.predicate} [the garden](:garden)?` | Error; this is not the supported declarative form |
| Two objects joined by `and`, or two predicates in one sentence | Error; split into explicit statements |
| `Felix is in the garden and the shed.` with only one marked object | Error; do not ignore the trailing conjunction |
| `The garden contains Felix.` | Requires an explicitly mapped inverse predicate or explicit RDFa roles; never reverse by guesswork |
| `Felix is not in the garden.` with positive RDFa attributes | The attributes declare a positive triple; flag possible disagreement, without treating the prose as negation syntax |
| `Felix is in the garden. He sleeps.` inside one RDFa span | Error; two sentences cannot form one sentence assertion |
| Subject in one sentence, predicate and object in the next | Error for the marked candidate; never stitch them together |
| `Someone says Felix is in the garden.` | Ordinary prose creates no location assertion; use the reported-claim model for formal attribution |

Blockquotes are reported prose by default in both automatic modes. Unmarked
phrase sentences inside them produce mentions only, never domain assertions. A
`.predicate` marker there produces an error requiring explicit authoring,
rather than silently asserting the quoted relation. An explicit RDFa statement
span or `oxie-rdf` fence is still an author declaration and keeps its documented
assertion semantics even inside a quote. This distinction prevents sentence
matching from accidentally endorsing a quoted assertion.

Phrase-mode activation is an authoring contract, not a context-understanding
system. A complete matching sentence can still be hypothetical because of an
earlier sentence or a section title. The initial extractor cannot detect all
such contexts. Authors should use explicit forms for mixed factual and
hypothetical prose, or mark a particular entity link `.ordinary` to keep that
sentence out of automatic matching (which also removes that link's mention).
Escaping a bare reference likewise makes it literal rather than an entity slot.

## Why one sentence does not necessarily mean one triple

Sentence boundaries provide a useful scope, not a mathematical guarantee of
one relationship. Coordination can express several facts, and negation,
conditionals, quantifiers, time, and attribution can require a richer model.
Keep the first profile to one explicitly selected binary relation per sentence.

For example, `Felix is in the garden today.` includes temporal information.
Emitting only the location triple discards `today`. The automatic profile
therefore rejects the extra qualifier; a later observation or claim resource
can carry a date. Similarly, `Alice gave Bob a book.` has more participants
than one binary relation can directly capture, and `Every cat is an animal.`
requires a class-level or quantified interpretation, not a made-up cat ID.

Literals, pronoun resolution, passive voice, inverses, multiple predicates,
and multiple objects should be separate extensions with explicit examples.
A bound reference such as `[he](:felix)` already supplies an identity; an
unbound `he` must never trigger cross-sentence entity guessing. A language
model or NLP parser may later suggest annotations for author review, while
the deterministic build consumes only the accepted formal markup.

## Integration and acceptance checks

Add a `SentenceAssertion` record containing its source interval, full visible
sentence, authoring mode, expanded terms, matched rule and its source, effective
configuration digest, parser/profile version, and any boundary or wording
diagnostics. Maintain a distinction between candidate text, an invalid marked
candidate, and an accepted assertion. Only accepted assertions enter the graph.
The explicit RDFa form is accepted on its declared roles and sentence-scope
validation; it does not claim controlled wording validation.

Reuse the link resolver and its decoded destinations, attribute-override
checks, and document-local namespaces. Handle `.predicate` before generic
entity-mention collection. In an opted-in document, a predicate marker without
the configured sentence profile must fail with an explanatory diagnostic.
Unknown `sentence_triples` configuration or unsupported statement syntax must
not be silently ignored by earlier milestones.

Extract each outer explicit RDFa span once and exclude its interval from
automatic matching. Reject nested statement annotations or predicate-role
markers inside it, so the same source does not take two extraction routes.
Distinct authoring occurrences can still contribute the same deduplicated
triple with separate provenance. Keep complete property IRIs in output and
escape labels independently.

Before shipping, verify:

- The three authoring forms produce identical asserted subject, predicate,
  and object, with separate mention and provenance expectations.
- The original two-link prose and unmarked three-link prose produce no
  domain relationship. A property mention remains a mention.
- The simpler two-reference pattern requires explicit `registered_phrases` mode
  and one mapped predicate. Shared workspace presence, labels, or a language
  default do not activate it. Exact full-sentence matching never accepts an
  unknown, negated, modal, qualified, or ambiguous relation by guesswork.
- Bare and labelled entity slots, including mixed sentences, produce the same
  assertions and mention identities. A missing label uses the source token;
  a later definition updates display text without changing the assigned roles.
  Escaped IDs do not participate, and labels cannot inject new semantic tokens.
- Every marked candidate consumes a complete sentence; extra words,
  unsupported qualifiers, multiple roles, and missing punctuation fail.
- The relation registry handles workspace and document scope, declaration
  language, IRI aliases, phrase collisions, exact phrase matching, normalization,
  unknown predicates, unsupported verbal frames, and disabled profiles.
  A registered bare preposition cannot pass the sentence-completeness
  requirement.
- Multiple sentences in one paragraph are independent. Soft wrapping does
  not split a sentence; paragraphs, list items, and quotes do not share roles.
- Abbreviations, decimal points, punctuation in link destinations, quotes,
  Unicode labels, and boundaries inside markup have explicit expectations.
- Code, table cells, headings, images in automatic slots, malformed spans,
  duplicate RDFa attributes, multiple property values, and nested statement
  annotations cannot accidentally contribute a triple.
- HTML RDFa extraction and exported assertions agree, using an independent
  RDFa processor during implementation tests rather than checking attributes
  only. Full span grammar and sentence segmentation still require prototypes.

Keep all three choices. Option 3 is the easier form for a project with a shared
phrase registry; explicit document activation makes that convention visible.
Options 1 and 2 retain explicit property selection. Review the matcher and the
Markdown projection and segmentation boundaries before compiler activation.
Original-file span tracking, broader segmentation, and grammatical completeness
remain prototype requirements.
