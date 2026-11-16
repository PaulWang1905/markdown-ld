# Linked data verification report

Latest review: checkpoint 20, 2026-11-16. Current changes follow checkpoint 19,
committed by the owner as `2c50302`, and are ready for owner review. Earlier
reports below retain their results and test counts at those checkpoints.

## Checkpoint 20 isolated statement rendering

The new [renderer](../oxie_linked_data/rendering.py) returns HTML alongside the
original statement analysis and applied display-choice records. Supported
semantic bodies use one Markdown conversion: the projection retains live
reference nodes privately, complete document analysis validates every candidate,
and only then are bare nodes in accepted statements given controlled labels.
The 116-line renderer imports Markdown lazily and has no Oxie dependency.

The analyzer's metadata/configuration preparation and projection-analysis loop
were extracted into private shared helpers without changing its public contract.
The projection adapter now has a private conversion hook; its public function
still returns immutable projection data only. Nodes are matched by reference
object identity, preserving repeated value-equal occurrences independently.
No live tree nodes escape into results.

Authored links keep their wording, emphasis, IDs, titles, classes, and predicate
markup. Semantic destinations expand as before, including exact IRI handling
through HTML escaping. Only selected bare span text changes. Generated labels
remain atomic plain text and never enter matching or collection. The analysis
still contains original token text, unchanged assertion identities, and rule
provenance. A late fatal statement error prevents any display selection and
returns no HTML.

### Verification results

| Check | Result |
|---|---|
| Previous repository suite | 767 tests |
| Existing linked-data tests after shared-helper refactor | 660 tests pass |
| New rendering tests | 54 tests pass |
| Complete current-environment suite | 821 tests pass |
| Complete older-environment suite | 821 tests pass |
| Selected fault-injection checks | All 10 faults detected in temporary copies |
| Isolated renderer import | Pass without Oxie, Markdown, YAML, or RDF imports |
| Changed Python files | Python 3.9 grammar and whitespace checks pass |
| Documented checkpoint 20 example | Executes successfully |
| Generator source, templates, and dependency bounds | Unchanged |

Both runtime environments use Python 3.12.14 and PyYAML 6.0.3. The current
combination is Markdown 3.10.3, PyMdown 11.0.1, and Pygments 2.20.0; the older
combination is Markdown 3.6, PyMdown 10.0, and Pygments 2.17.0. Python 3.9 was
checked for syntax only. Other dependency combinations were not tested.

The [54 tests](../tests/test_linked_data_rendering.py) comprise 14 HTML/occurrence,
11 label-choice, 11 failure, 8 fallback, and 10 isolation tests. They inspect
actual HTML, expanded assertions, display records, diagnostic coordinates,
retained character references, and an HTML parser's decoded link destinations.
Key forms run under minimal and Oxie default Markdown profiles. Repeated equal
references all receive their own updates; rejected references beside accepted
ones retain their identifiers. Explicit links with identical visible spelling
remain authored links, and predicate labels never come from the catalogue.

Catalogue tests cover inherited metadata labels, supplied complete catalogues,
forward titles and authored links, workspace-language fallback, missing labels,
ambiguity, and unsupported display text. Preferred-label conflicts between local
metadata and workspace still fail before conversion even if a catalogue was
supplied. The default catalogue does not learn from body text. Display diagnostics
follow analysis diagnostics and retain container, candidate, and projection-part
coordinates; declaration sources remain on the label choices.

Failure tests exercise late marked errors, late used ambiguity, unresolved
namespaces, malformed metadata, invalid semantic links, overwritten roles,
unsupported RDFa attributes, and excluded marked contexts. Spies verify one
metadata load and one original-body conversion for supported input, and complete
analysis before label selection. Empty/whitespace-only bodies finish analysis
despite Markdown's early return. State, nested settings, extension generators,
standard `meta` aliases, and subsequent conversions remain isolated.

Ten deliberate faults caused targeted assertion failures: merging equal reference
nodes, substituting rejected candidates, overwriting explicit links, flattening
authored nodes, selecting before validation, bypassing preferred-label conflicts,
publishing an abandoned raw HTML pass, re-enabling body metadata parsing in
fallback, reporting incorrect display positions, and converting supported source
twice. These selected checks ran in disposable copies and are not exhaustive
mutation or branch coverage.

### Run these checks

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -p 'test_linked_data_rendering.py' -v
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
```

Expected results: 54 tests and 821 tests respectively, both ending in `OK`.
The older environment used `/tmp/oxie-step5-minimum/bin/python` for the full
suite. Logs: `/tmp/oxie-step20-refactor.log`, `/tmp/oxie-step20-focused.log`,
`/tmp/oxie-step20-tests.log`, `/tmp/oxie-step20-minimum-tests.log`, and
`/tmp/oxie-step20-mutations.log`. The disposable fault-check script is
`/tmp/oxie-step20-mutations.py`.

### Scope and next step

The [runnable example](LINKED_DATA_IMPLEMENTATION.md#checkpoint-20-isolated-statement-rendering)
renders a bare subject using its shared label and preserves an emphasized
authored object link, while returning the corresponding location assertion.

This is an isolated statement renderer. Automatic labels currently apply only
to accepted statement slots. Bare IDs in rejected sentences, excluded contexts,
ordinary prose, and reference-only documents retain identifier text in their
parsed spans. The full authoring contract still needs reference-wide labeling
and batch compilation; this function does not replace `compile_references`.
Without a supplied catalogue, only workspace and current document metadata
supply labels. A supplied catalogue is authoritative and must already cover the
caller's intended included documents.

Ordinary documents render baseline Markdown. Raw HTML in semantic documents
keeps the existing conservative analysis fallback: no assertions or automatic
substitution. The renderer discards its first HTML output and reparses the
original body with only semantic link resolution. This fallback uses two
conversions and retains the raw-HTML diagnostic; parsed marked failures remain
fatal. Both semantic paths keep standard `meta` parsing out of the body.

No RDFa attributes, graph serialization, complete mention catalogue, source-file
mapping, file writes, or site activation are added. Next is reference-wide label
integration with a complete batch catalogue while retaining statement-slot
restrictions. Generator behavior is unchanged, so the real-consumer old/new build
comparison is not triggered. No commit was made; ready for owner review.

## Checkpoint 19 reference origin through sentence analysis

Historical verification for the implementation committed as `2c50302`.

The [sentence model](../oxie_linked_data/sentences.py) now carries an optional,
immutable `ReferenceOrigin(kind, spelling)`. The
[Markdown projection](../oxie_linked_data/python_markdown_sentences.py) sets it
using existing parser records. `bare` retains the unescaped compact token;
`link` retains the parser-decoded destination, separately from visible wording.
Origin survives segmentation and document analysis on the same reference objects.

This addresses the checkpoint 18 integration constraint: `:felix` and
`[:felix](:felix)` have identical semantic identity and visible text but now have
distinct origins. The new
[`select_reference_label` helper](../oxie_linked_data/sentence_labels.py) routes
only confirmed bare references to automatic display selection. Explicit links,
predicates, and references with unknown origin return `None`, meaning preserve
authored content without consulting the catalogue.

### Model and compatibility checks

Bare origin requires one complete unescaped compact token. A bare reference
must retain entity role and exactly that token as its source text. Generated
labels cannot replace it in the matching input. Link wording and destination
remain independent, and both entity and predicate links retain `link` origin.
Namespace resolution and correspondence to the expanded IRI remain the adapter's
responsibility; origin itself does not resolve namespaces.

Existing two/three-argument `SentenceReference` constructors remain valid with
`origin=None`. Full value equality/hash now includes origin; unknown origin is
distinct from parser-supplied origin. One existing projection test expectation
was updated to include the new metadata. The matcher's grammar, identity, and
provenance outputs are unchanged. Existing reference renderers remain unchanged.

Link spelling is a decoded destination, not a Markdown source slice: reference
definition keys, character-reference spelling, emphasis markup, and original-file
positions are not reconstructed. The projection still does not supply a complete
renderable tree. This limitation is explicit in the API documentation and notes.

### Verification results

| Check | Result |
|---|---|
| Previous repository suite | 726 tests |
| New reference-origin tests | 41 tests pass |
| Complete current-environment suite | 767 tests pass |
| Complete older-environment suite | 767 tests pass |
| Selected fault-injection checks | All 10 faults detected in temporary copies |
| Isolated origin model and label selection | Pass without Oxie or third-party packages |
| Changed Python files | Python 3.9 grammar and whitespace checks pass |
| Documented checkpoint 19 example | Executes successfully |
| Generator source, templates, and dependency bounds | Unchanged |

Both runtime environments use Python 3.12.14 and PyYAML 6.0.3. The current
combination is Markdown 3.10.3, PyMdown 11.0.1, and Pygments 2.20.0; the older
combination is Markdown 3.6, PyMdown 10.0, and Pygments 2.17.0. Python 3.9 was
checked for syntax only. Other dependency combinations were not tested.

The [41 tests](../tests/test_linked_data_reference_origins.py) comprise 11 model,
15 projection, 6 segmentation/analysis, and 9 selection/integration tests.
Key authoring forms run under minimal and Oxie default profiles. Fixtures cover
identical visible text, compact aliases, inline/full/collapsed/short links,
reference-style predicates, full IRIs with escaped ampersands, character-reference
decoding, and simple emphasis. Unknown/ordinary links, protected content, escaped
or encoded bare lookalikes, and raw HTML retain their existing refusal behavior.
Altered rendered span text cannot change bare spelling or origin.

Downstream tests verify object identity through segmentation, unchanged triples
and rule provenance, origin retained for rejected/excluded content, and namespace
rebinding that changes IRI without changing spelling. Selection tests verify no
lookup for authored/unknown origins, no substitution of predicate wording,
language precedence, alias-preserving fallback, and later titles that rename only
bare occurrences. The helper does not itself establish sentence eligibility.

Ten deliberate faults caused targeted assertion failures: dropping bare origin,
misclassifying links as bare, substituting expanded IRIs for source spelling,
using serialized HTML destinations, accepting invalid compact origins, allowing
modified bare source text, promoting bare references to predicates, selecting
labels for links, guessing unknown origin, and dropping origins during
segmentation. Faults ran only in disposable copies; these are selected checks,
not exhaustive mutation or branch coverage.

### Checkpoint 19 reproduction commands

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -p 'test_linked_data_reference_origins.py' -v
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
```

At checkpoint 19 these ran 41 tests and 767 tests respectively, both ending in
`OK`. See the current checkpoint above for the updated full-suite count.
The older environment used `/tmp/oxie-step5-minimum/bin/python` for the full
suite. Logs: `/tmp/oxie-step19-focused.log`, `/tmp/oxie-step19-tests.log`,
`/tmp/oxie-step19-minimum-tests.log`, and `/tmp/oxie-step19-mutations.log`.
The disposable fault-check script is `/tmp/oxie-step19-mutations.py`.

### Scope and next step

The [runnable example](LINKED_DATA_IMPLEMENTATION.md#checkpoint-19-reference-origin-through-sentence-analysis)
selects labels for bare subjects/objects and leaves explicitly labelled links
alone, while retaining two occurrences of the same fact. No generated display
text enters matching or label collection.

Next is an isolated sentence-rendering prototype that retains original Markdown
nodes and applies approved bare-label choices. This checkpoint supplies the
origin gate, not HTML output, RDFa spans, graph export, original-file mapping,
or site activation. Generator behavior is unchanged, so the real-consumer old/new
build comparison is not triggered. No commit was made; this checkpoint is ready
for owner review.

## Checkpoint 18 controlled sentence display labels

Historical verification for the implementation committed as `fc0deda`.

The new [sentence label module](../oxie_linked_data/sentence_labels.py) selects
plain display text for a known bare entity slot. Its 81-line implementation
uses existing core types and the standard library. `select_sentence_label`
takes an already expanded IRI, original compact spelling, completed catalogue,
and optional document/workspace languages. The host remains responsible for
their namespace correspondence and the reference's bare origin.

The existing catalogue chooses a label first; the selector then checks it
against the controlled entity-text alphabet. A missing label keeps the ID
without a diagnostic. Ambiguous or unsupported choices keep the exact authored
ID with a diagnostic. There is no fallback to a weaker label or another language
after a choice fails the display check. `SentenceLabel.selection` retains the
original choice, rejected text where applicable, ambiguity flag, and declaration
sources. The result also retains the IRI, original spelling, and profile version
`controlled-entity-labels-v1`.

### Verification results

| Check | Result |
|---|---|
| Previous repository suite | 685 tests |
| New sentence-label tests | 41 tests pass |
| Complete current-environment suite | 726 tests pass |
| Complete older-environment suite | 726 tests pass |
| Selected fault-injection checks | All 8 faults detected in temporary copies |
| Isolated selector operation | Pass without Oxie or third-party packages |
| New Python files | Python 3.9 grammar and whitespace checks pass |
| Documented checkpoint 18 example | Executes successfully |
| Existing library/generator source and dependency bounds | Unchanged |

Both runtime environments use Python 3.12.14 and PyYAML 6.0.3. The current
combination is Markdown 3.10.3, PyMdown 11.0.1, and Pygments 2.20.0; the older
combination is Markdown 3.6, PyMdown 10.0, and Pygments 2.17.0. Python 3.9 was
checked for syntax only. Other dependency combinations were not tested.

The [41 tests](../tests/test_linked_data_sentence_labels.py) comprise 14
selection-policy, 11 display-profile, 7 input/isolation, and 9 integration tests.
Selection tests cover priority, document/workspace/neutral language order,
ambiguity, aliases, exact IRI identity, duplicate sources, and refusal to try a
lower tier after an unsupported choice. Profile matrices cover Unicode names,
combining marks, numbers, permitted punctuation, soft wraps, blank lines,
structural separators, controls, format characters, abbreviations, decimals,
emoji, and markup-like text. Accepted text retains whitespace and Unicode
spelling exactly. Returned records are frozen.

Integration tests use real workspace/document YAML and Markdown label collection.
Later titles and authored links can name earlier bare references; catalogue
rebuilds reflect additions, renames, unsupported replacements, and removal.
Namespace rebinding selects the correct entity's labels. Original assertion
IRIs, predicate phrases, source text, and declaration provenance remain intact
when display choices change. A suitable shared label cannot repair unsupported
authored link text to make a sentence assertable. Existing general-reference
rendering continues to accept broader display labels and preserve authored links.

Eight deliberate faults caused targeted assertion failures: accepting unsupported
punctuation, stripping whitespace, normalizing IRI identity, reversing language
precedence, losing ambiguity diagnostics, accepting invalid fallback tokens,
discarding the rejected choice, and replacing compact fallback text with the
expanded IRI. These selected checks are not exhaustive mutation or branch coverage.

### Checkpoint 18 reproduction commands

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -p 'test_linked_data_sentence_labels.py' -v
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
```

At checkpoint 18 these ran 41 tests and 726 tests respectively, both ending in
`OK`. See the current checkpoint above for the updated full-suite count.
The older environment used `/tmp/oxie-step5-minimum/bin/python` for the full
suite. Logs: `/tmp/oxie-step18-focused.log`, `/tmp/oxie-step18-tests.log`,
`/tmp/oxie-step18-minimum-tests.log`, and `/tmp/oxie-step18-mutations.log`.
The disposable fault-check script is `/tmp/oxie-step18-mutations.py`.

### Scope and next step

The [runnable example](LINKED_DATA_IMPLEMENTATION.md#checkpoint-18-controlled-sentence-display-labels)
shows safe and unsupported shared labels alongside an unchanged assertion.
The profile checks supported characters and structural boundaries; it does not
prove noun-phrase grammar, semantic accuracy, or HTML safety. A phrase-looking
label such as `Felix is not in :shed` can pass this alphabet check. It remains
opaque display text: never reparse it, recursively resolve it, or feed it back
into triple matching. Eventual output requires context-appropriate escaping.

This checkpoint does not automatically replace projection text. Inspection
confirmed that `:felix` and `[:felix](:felix)` currently project to indistinguishable
entity text. Inferring origin from that text would overwrite authored wording.
Next, retain reference kind and original spelling through projection, then apply
selection only to bare entity slots. Authored links and predicate wording must
keep their original nodes. The host will also need to attach occurrence-specific
positions to display diagnostics.

Statement rendering, RDFa output, graph export, and site activation remain
pending. Existing reference renderers and the analyzer are unchanged. Generator
behavior is unchanged, so the real-consumer old/new build comparison is not
triggered. No commit was made; this checkpoint is ready for owner review.

## Checkpoint 17 document statement analysis

Historical verification for the implementation committed as `dfdda3b`.

The new [analysis module](../oxie_linked_data/analysis.py) composes metadata
resolution, original-body projection, segmentation, and complete-sentence
matching behind `analyze_statements(DocumentInput(...), workspace=...)`.
The 154-line implementation returns immutable analysis records without rendering
HTML, writing files, or activating the site generator. Existing library source
and generator code are unchanged.

Accepted assertions retain expanded subject/predicate/object IRIs, declaration
sources, and document-wide candidate ordinals. Repeated facts retain separate
occurrences. Candidates retain their container IDs and lossless segment ranges
within the projection. Rejected segmented candidates still consume ordinals;
skipped or unsegmentable containers do not. These coordinates do not identify
original Markdown offsets or stable positions across edits.

### Refusal and activation rules verified

No `LinkedData` opt-in means no Markdown analysis, even with a loaded workspace.
Reference-only opt-in produces no assertions but still validates parsed explicit
markup. A predicate marker without a sentence mode is an error. Only paragraph
and list contexts qualify; explicit markers in excluded contexts fail before
segmentation. `marked` mode skips unmarked containers. Registered-phrase mode
skips unmarked containers with fewer than two projected references.

Unsupported unmarked boundaries produce a container-scoped
`unsupported_boundary` diagnostic and no claims from that container. Unsupported
wording in a segmented candidate produces `unmatched_sentence` and no assertion.
Other containers can still succeed. Qualifiers and negation are never removed
to obtain a matching claim. Namespace and projection diagnostics are retained.

Invalid explicit statements and used ambiguous mappings raise
`StatementAnalysisError`; the whole document call fails without returning its
earlier accepted assertions. The error retains document/container coordinates,
an optional candidate ordinal, and the original cause. Ambiguity retains every
conflicting property and declaration source. Metadata/link/projection failures
keep their original exception types rather than being downgraded to diagnostics.

### Verification results

| Check | Result |
|---|---|
| Previous repository suite | 636 tests |
| New analysis tests | 49 tests pass |
| Complete current-environment suite | 685 tests pass |
| Complete older-environment suite | 685 tests pass |
| Selected fault-injection checks | All 10 faults detected in temporary copies |
| Isolated import and ordinary-document analysis | Pass without Oxie or third-party packages |
| New Python files | Python 3.9 grammar and whitespace checks pass |
| Documented checkpoint 17 example | Executes successfully |
| Existing library/generator source and dependency bounds | Unchanged |

Both runtime environments use Python 3.12.14 and PyYAML 6.0.3. The current
combination is Markdown 3.10.3, PyMdown 11.0.1, and Pygments 2.20.0; the older
combination is Markdown 3.6, PyMdown 10.0, and Pygments 2.17.0. Python 3.9 was
checked for syntax only. Other dependency combinations were not tested.

The [49 new tests](../tests/test_linked_data_analysis.py) comprise 9 document
result/provenance, 11 activation/context, 8 diagnostic, 10 fatal-error, and 11
workspace/isolation tests. They start with real Markdown and raw YAML; bare,
labelled, mixed, and marked forms produce the same expanded triple under minimal
and Oxie default extension profiles. Tests check several candidates per paragraph,
list boundaries, failed candidates before accepted ones, repeated facts, and
late failure after an earlier accepted claim.

Workspace tests cover inherited rules, local namespace rebinding without changing
inherited predicate identity, whole-list phrase overrides, newly ambiguous
mappings, and cross-document isolation. Configuration tests verify one metadata
load and one original-body conversion, extension-generator consumption, early
nested configuration snapshots, and standard `meta` extension aliases. Error
tests include raw HTML fallback, parsed RDFa attributes, role overwrites, missing
namespaces, invalid metadata, and code examples that remain inert.

Ten selected faults caused targeted assertion failures: implicit activation,
skipped context validation, softened explicit boundary errors, reused candidate
ordinals, deduplicated occurrences, lost projection diagnostics, unmarked
segmentation in marked-only mode, wrong container provenance, shared nested
settings, and suppressed used ambiguity. These checks ran in disposable copies;
they are not exhaustive mutation or branch coverage.

### Checkpoint 17 reproduction commands

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -p 'test_linked_data_analysis.py' -v
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
```

At checkpoint 17 these ran 49 tests and 685 tests respectively, both ending in
`OK`. See the current checkpoint above for the updated full-suite count.
The older environment used `/tmp/oxie-step5-minimum/bin/python` for the full
suite. Logs: `/tmp/oxie-step17-focused.log`, `/tmp/oxie-step17-tests.log`,
`/tmp/oxie-step17-minimum-tests.log`, and `/tmp/oxie-step17-mutations.log`.
The disposable fault-check script is `/tmp/oxie-step17-mutations.py`.

### Scope and next step

The [runnable example](LINKED_DATA_IMPLEMENTATION.md#checkpoint-17-document-statement-analysis)
demonstrates workspace-backed analysis with accepted, rejected, and unsupported
candidates. This is a document data API, not automatic build integration or an
RDF export endpoint. `compile_references` remains reference-only and rejects
sentence modes. Analysis supplies neither a complete mention catalogue nor a
renderable AST. Raw HTML still disables the whole projection, and parsed RDFa
attributes remain outside the supported profile.

The restricted segmenter still refuses ordinary word-ending sentences mixed
into a controlled paragraph. This checkpoint makes that refusal reviewable;
it does not expand the accepted grammar. Neither grammar matching nor an
explicit marker proves the factual truth of a claim.

Next is safe display-label selection for controlled entity slots, before
combining statements with reference compilation and rendering. Broader
segmentation, original-file mapping, explicit RDFa annotations/output, general
RDF terms, graph export, and site activation remain pending. Generator behavior
is unchanged, so the real-consumer old/new build comparison is not triggered.

## Checkpoint 16 conservative sentence segmentation

Historical verification for the implementation committed as `f206fb1`.

The new [segmentation module](../oxie_linked_data/segmentation.py) partitions one
projected container into immutable sentence candidates. Its explicit profile is
`controlled-reference-periods-v1`: an external ASCII period must immediately
follow an entity reference, with whitespace or end-of-input afterward. The
127-line implementation uses only the standard library and existing core types.

Each `SentenceSegment` retains its text/reference parts and a half-open range
of `InlinePosition(part, offset)` coordinates into the supplied projection.
Text offsets count Python characters; references remain atomic. These are not
Markdown source positions. Inter-sentence whitespace stays with the next
candidate, trailing whitespace with the last. No character or reference is
discarded, normalized, or reconstructed from display labels.

The function builds and validates the whole result before returning. Protected
nodes, unsafe reference labels, structural separators, unsupported punctuation,
ambiguous word-period boundaries, and incomplete tails raise `SegmentationError`;
no valid prefix is returned. Grammar and predicate selection remain separate:
negation and leading qualifiers survive unchanged for the matcher to reject.

Unicode documents why periods are ambiguous between sentence endings,
abbreviations, and numbers. This checkpoint defines a restricted authoring
profile and does not implement or claim conformance to the default Unicode
sentence algorithm. See [UAX #29](https://www.unicode.org/reports/tr29/#Sentence_Boundaries).

### Verification results

| Check | Result |
|---|---|
| Previous repository suite | 589 tests |
| New segmentation tests | 47 tests pass |
| Complete current-environment suite | 636 tests pass |
| Complete older-environment suite | 636 tests pass |
| Selected fault-injection checks | All 9 faults detected in temporary copies |
| Isolated segmentation | Pass without Oxie, Markdown, YAML, or RDF libraries |
| New Python files | Python 3.9 grammar and whitespace checks pass |
| Existing library/generator source and dependency bounds | Unchanged |

Both runtime environments use Python 3.12.14 and PyYAML 6.0.3. The current
combination is Markdown 3.10.3, PyMdown 11.0.1, and Pygments 2.20.0; the older
combination is Markdown 3.6, PyMdown 10.0, and Pygments 2.17.0. Python 3.9 was
checked for syntax only. Other dependency combinations were not tested.

The [47 tests](../tests/test_linked_data_segmentation.py) comprise 11 acceptance,
6 range/snapshot, 14 refusal, 7 matcher-boundary, and 9 Markdown-integration
tests. Range tests independently reconstruct every candidate from its input
coordinates, checking full coverage without overlaps or omissions. Every single
text cut in a representative fixture and 100 deterministic randomized chunkings
preserve the same characters and reference objects.

Integration tests start with real Markdown under minimal and default profiles,
produce two distinct location triples from one paragraph, preserve quote context,
keep role assignments separate across paragraphs/sentences, and verify that
escaped references and unsupported phrases do not acquire assertions. Other
tests cover Unicode text, soft wraps, CRLF split across chunks, periods in IRIs,
provenance ordinals, immutable records, and repeatability after errors.

Nine deliberate faults caused targeted assertion failures: splitting ordinary
word periods, accepting missing separators, ignoring label punctuation,
discarding protected nodes, returning after an incomplete tail, shifting a
reported boundary, stripping whitespace, folding structural separators, and
ending a candidate at a predicate reference. These selected checks are not
exhaustive mutation or branch coverage.

### Checkpoint 16 reproduction commands

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -p 'test_linked_data_segmentation.py' -v
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
```

At checkpoint 16 these ran 47 tests and 636 tests respectively, both ending in
`OK`. See the current checkpoint above for the updated full-suite count.
The older environment used `/tmp/oxie-step5-minimum/bin/python` for the full
suite. Final full-suite logs are `/tmp/oxie-step16-tests.log` and
`/tmp/oxie-step16-minimum-tests.log`. Fault-check evidence is in
`/tmp/oxie-step16-mutations.log`; its temporary script is
`/tmp/oxie-step16-mutations.py`.

### Scope and next step

This is a boundary profile, not proof of grammatical completeness or truth.
Every candidate still needs the existing matcher, its explicit activation mode,
language, relation registry, and original container context. Hosts must assign
document-wide assertion ordinals separately from projection ranges.

Ordinary word-ending prose such as `Hello.`, abbreviations, decimals, quotations,
and protected content in the same paragraph prevent segmentation of that whole
container. A marked boundary failure must remain an error; a future document
analyzer may preserve unmarked prose/mentions with an authoring diagnostic.
Segmentation raises today; it does not implement that document-level policy.

The [runnable example](LINKED_DATA_IMPLEMENTATION.md#checkpoint-16-conservative-sentence-segmentation)
composes projection, segmentation, and matching. Compiler activation, broader
mixed-prose segmentation, original-file mapping, RDFa annotations/output, graph
export, and site integration remain pending. Existing generator tests pass;
generator behavior is unchanged, so the real-consumer build comparison is not
triggered. Next is statement-analysis orchestration with explicit error and
diagnostic handling, before any rendering or site activation.

## Checkpoint 15 Markdown sentence inputs

Historical verification for the implementation committed as `895d4ca`.

The new [projection adapter](../oxie_linked_data/python_markdown_sentences.py)
turns original Markdown body text into immutable `SentenceContainer` records.
Each contains its context, source ID, projection ordinal, and a sequence of
text, resolved references, and protected-node barriers. This supplies the
checkpoint 14 matcher without generating labels or publishing HTML/assertions.
A complete single-sentence container can now be projected and matched to a
triple; the [implementation example](LINKED_DATA_IMPLEMENTATION.md#checkpoint-15-project-markdown-into-sentence-inputs)
demonstrates this for bare and marked authoring forms.

The existing link resolver gains a private predicate opt-in used only by this
adapter. Public reference renderers keep their earlier rejection of predicate
markers. Shared namespace, destination-override, and bare-reference rules remain
in use. Body projection omits the standard `meta` extension, snapshots nested
settings, and constructs fresh named extensions for each conversion.

Paragraphs and list runs stay separate; nested lists retain quote ancestry.
Headings and table cells retain ineligible contexts. Code, math, images,
ordinary links, hard breaks, unsupported wrappers, and unknown parser
placeholders cannot be flattened away to create a matching sentence. Fenced
code does not disable independent prose. Raw HTML conservatively disables the
whole projection with a diagnostic; parsed marked predicates then fail.

### Verification results

| Check | Result |
|---|---|
| Previous repository suite | 530 tests |
| New adapter tests | 59 tests pass |
| Complete current-environment suite | 589 tests pass |
| Complete older-environment suite | 589 tests pass |
| Selected fault-injection checks | All 11 faults detected in temporary copies |
| Independent module import | Pass without loading Oxie, Markdown, YAML, or RDF libraries |
| Changed Python files | Python 3.9 grammar and whitespace checks pass |
| Generator source, templates, and dependency bounds | Unchanged |

Both runtime environments use Python 3.12.14 and PyYAML 6.0.3. The current
combination is Markdown 3.10.3, PyMdown 11.0.1, and Pygments 2.20.0; the older
combination is Markdown 3.6, PyMdown 10.0, and Pygments 2.17.0. Python 3.9 was
checked for syntax only. These results cover two dependency combinations.

The [59 tests](../tests/test_linked_data_markdown_sentences.py) comprise 13
projection, 18 container/protection, 8 escape/HTML, 12 explicit-markup, and 8
configuration tests. Key authoring forms are exercised with both minimal
Markdown and Oxie's default extension profile. Tests compose projection with
the real sentence matcher to check actual triple identities and refusals.

### Findings resolved during verification

Python-Markdown can overwrite a previous `.predicate` class with a later
`class=ordinary` or `class=entity`. The adapter now tracks authored role
declarations while applying attributes and rejects overwrites, hidden conflicts,
and duplicate predicate roles. Parsed RDFa attributes are rejected explicitly
until a dedicated statement adapter can interpret them; they cannot be ignored
while controlled matching assigns a different relationship.

Initial test expectations were also corrected to match the parser contract:
an unmarked ontology link is an entity reference; a marked candidate missing
semantic endpoint roles raises an error; attribute-looking literal text is not
necessarily parsed markup; and backslash followed by a newline stays literal
in the tested profiles. The supported two-space hard break becomes a barrier.

Eleven selected faults were caught by targeted assertion failures: losing quote
ancestry, flattening unsupported markup, using generated labels as source,
discarding inline tails, treating headings/cells as paragraphs, erasing predicate
roles through attributes, ignoring raw HTML fallback, re-enabling body metadata
parsing, permitting predicates in legacy renderers, sharing nested settings,
and ignoring explicit RDFa attributes. These are selected fault checks, not
exhaustive mutation or branch coverage.

Existing generator tests pass. Generator behavior is unchanged, so this
checkpoint does not trigger the real-consumer old/new build comparison.

### Checkpoint 15 reproduction commands

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -p 'test_linked_data_markdown_sentences.py' -v
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
```

At checkpoint 15 these ran 59 tests and 589 tests respectively, both ending in
`OK`. See the current checkpoint above for the updated full-suite count.
The older environment used `/tmp/oxie-step5-minimum/bin/python` for the full
suite. Final logs: `/tmp/oxie-step15-focused.log`, `/tmp/oxie-step15-tests.log`,
`/tmp/oxie-step15-minimum-tests.log`, and `/tmp/oxie-step15-mutations.log`.
The temporary fault-check script is `/tmp/oxie-step15-mutations.py`.

### Remaining boundary

Containers are not segmented sentences. Multiple sentences in one paragraph
remain one sequence and cannot pass the whole-sentence matcher. Ordinals are
projection-local container IDs, not original-file ranges. Protected content is
represented by barriers, not a complete renderable AST. Custom extensions need
separate compatibility checks.

Simple emphasis inside a reference label is supported; emphasis wrapping roles
or relation phrases remains a barrier. The matcher's conservative entity-text
alphabet still applies. Only parser-recognized predicate markers gain a role;
unparsed annotation-looking text remains prose. Parsed RDFa attributes are all
outside this adapter's profile, including ordinary-link `rel` uses.

The adapter returns no assertions itself. `compile_references` still rejects
sentence modes; existing rendering APIs still reject `.predicate`. Sentence
segmentation, source mapping, safe automatic display labels, RDFa rendering and
annotation interpretation, RDF export, and site activation remain future work.

## Checkpoint 14 controlled sentence matching

Historical verification for the implementation committed as `c46e9cf`.

The new [sentence module](../oxie_linked_data/sentences.py) matches complete
inline sequences against the two controlled forms. It accepts plain text,
resolved `SentenceReference` records, and explicit `UnsupportedInline` barriers.
It produces an `AssertionOccurrence` only after checking the entire shape,
activation mode, language, container context, entity text, and relation mapping.
The 180-line module uses the standard library and existing linked-data models.

Unmarked matching requires `registered_phrases` mode. Marked predicates work in
either active mode and must use wording registered for their selected property.
An otherwise valid unmarked sentence with an ambiguous mapping raises an error
containing every conflicting predicate and declaration source. Unsupported
unmarked shapes with at least two references receive a diagnostic and no
assertion. Invalid marked candidates raise a source/ordinal `SentenceError`.

Whole-sequence matching cannot discard a prefix, qualifier, extra clause, or
second sentence. Blank lines and structural separators are rejected instead of
folded into spaces. Protected nodes block matching. Only paragraph and list-item
contexts are eligible: quotes, headings, tables, code, and raw HTML do not
automatically assert. A marker in those contexts raises an error.

### Verification results

| Check | Result |
|---|---|
| Previous repository suite | 483 tests |
| New sentence tests | 47 tests pass |
| Complete current-environment suite | 530 tests pass |
| Complete older-environment suite | 530 tests pass |
| Selected fault-injection checks | All 10 faults detected in temporary copies |
| Isolated sentence matching | Pass without Oxie, Markdown, YAML, or an RDF library |
| New Python files | Python 3.9 grammar and whitespace checks pass |
| Existing library/generator source and dependency bounds | Unchanged |

Both runtime environments use Python 3.12.14 and PyYAML 6.0.3. The current
combination is Markdown 3.10.3, PyMdown 11.0.1, and Pygments 2.20.0; the older
combination is Markdown 3.6, PyMdown 10.0, and Pygments 2.17.0. Python 3.9 was
checked for syntax only. No claim covers every dependency combination.

The [47 tests](../tests/test_linked_data_sentences.py) comprise 11 acceptance,
14 rejection, 12 activation/rule, 9 input-boundary, and 1 metadata-integration
tests. Matrices cover bare/labelled/mixed slots, both affirmative frames, soft
wraps, punctuation, multiple sentences, negation, modality, qualifiers, role
counts, protected nodes at every position, ambiguous mappings, rule overrides,
inherited namespace identity, container exclusions, and repeated provenance.
The first run caught incorrect nesting in the new YAML fixture; the fixture
was corrected to use the existing workspace `sentence_triples.relations` schema.

The selected fault checks independently detected all of these changes:

- Dropping a leading qualifier.
- Accepting a question or exclamation as the supported declaration.
- Enabling unmarked phrase matching in marked-only mode.
- Asserting quoted prose.
- Ignoring boundaries inside entity labels.
- Ignoring the explicitly selected predicate.
- Silencing a used ambiguous mapping.
- Removing negation before phrase lookup.
- Dropping protected inline nodes.
- Folding structural separators into ordinary whitespace.

Each fault caused an assertion failure in its targeted test. These are selected
checks, not exhaustive mutation or branch coverage. Existing generator tests
pass; generator behavior is unchanged, so the real-consumer build comparison
is not triggered by this checkpoint.

### Checkpoint 14 reproduction commands

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -p 'test_linked_data_sentences.py' -v
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
```

At checkpoint 14 these ran 47 tests and 530 tests respectively, both ending in
`OK`. See the current checkpoint above for the updated full-suite count.
The older environment used `/tmp/oxie-step5-minimum/bin/python` for the full
suite. Logs: `/tmp/oxie-step14-focused.log`, `/tmp/oxie-step14-tests.log`,
`/tmp/oxie-step14-minimum-tests.log`, and `/tmp/oxie-step14-mutations.log`.
The temporary fault-check script is `/tmp/oxie-step14-mutations.py`.

### Scope and remaining work

This is an adapter-independent matcher, not a Markdown parser or sentence
segmenter. It trusts the caller to provide the complete candidate, correct
container ancestry, and every protected node. Hard line breaks and unsupported
markup must remain barriers; `.ordinary` links cannot become entity slots.
Nested list content inside a quote must retain the quote exclusion. It cannot
detect content a caller omitted before invoking it.

Entity text currently permits Unicode letters, marks, numbers, soft whitespace,
underscores, hyphens, colons, and straight/right-curly apostrophes. Periods,
abbreviations, decimal points, emoji, and other punctuation remain unsupported
inside slots. This conservative rule does not prove a label is a noun phrase.
References use authored link text or bare spelling, never generated catalogue
labels; safe automatic display substitution remains a later rendering step.

The reference compiler still rejects sentence modes, and existing Markdown
adapters still reject `.predicate` markers. No RDFa rendering, RDFa sentence
attribute validation, paragraph segmentation, original-file source mapping,
RDF export, or site activation is enabled here. The next checkpoint should
project Markdown into these inputs while preserving all relevant structure.

## Checkpoint 13 explicit IRI statements

Historical verification for the implementation committed as `a30d5f5`.

The new [statement module](../oxie_linked_data/statements.py) adds immutable
`IriTriple` and `AssertionOccurrence` records, plus `resolve_iri_triple` and
field-specific `StatementError` diagnostics. The implementation is 87 lines
and imports only standard-library code and the existing namespace resolver.

Every triple requires an explicit subject, predicate, and object. The resolver
expands compact identifiers in a supplied namespace scope. Direct construction
requires expanded identifiers, so callers cannot bypass validation. Unknown
or ambiguous relation choices cannot supply a missing predicate. No display
label, sentence wording, or Turtle shorthand is interpreted by this module.

This initial profile supports HTTP(S) IRIs in all three roles. Full RDF also
allows blank-node subjects and literal/blank-node objects, and compares IRIs
by exact strings. This module preserves that identity rule while intentionally
supporting only the resource-IRI subset; unsupported terms are rejected, not
coerced into IRIs. See [RDF 1.1 triples and IRI identity](https://www.w3.org/TR/rdf11-concepts/#section-triples).

Triple equality excludes provenance. Separate occurrences preserve repeated
assertions across documents or at different ordinals in one document. Rule
declaration source IDs are copied, deduplicated, and sorted. Source IDs remain
opaque strings; ordinals are caller-supplied positive integers, not file offsets.
The model does not check that sources exist or assign occurrence IDs itself.

### Verification results

| Check | Result |
|---|---|
| Previous repository suite | 445 tests |
| New statement tests | 38 tests pass |
| Complete current-environment suite | 483 tests pass |
| Complete older-environment suite | 483 tests pass |
| Selected fault-injection checks | All 7 faults detected in temporary package copies |
| Isolated import and construction | Pass with only the standard library available |
| New source and test files | Python 3.9 grammar and whitespace checks pass |
| Existing library/generator source and dependency bounds | Unchanged |

Both environments use Python 3.12.14 and PyYAML 6.0.3. The current combination
is Markdown 3.10.3, PyMdown 11.0.1, and Pygments 2.20.0; the older combination
is Markdown 3.6, PyMdown 10.0, and Pygments 2.17.0. Python 3.9 was checked for
syntax only, and other dependency combinations were not tested.

The [38 tests](../tests/test_linked_data_statements.py) comprise 14 triple-model
tests, 10 resolution tests, 10 occurrence tests, and 4 integration tests. Their
input matrices exercise all three roles through both direct construction and
resolution. They cover malformed identifiers, unsupported term types, namespace
aliases and overrides, exact Unicode/percent/case identity, direction, required
roles, missing or ambiguous predicates, immutable provenance, repeated facts,
and operation without importing Oxie, Markdown, YAML, or an RDF library.

Seven selected faults were introduced in disposable copies and each produced
an assertion failure in its targeted test:

| Deliberate fault | Detecting test area |
|---|---|
| Skip direct predicate validation | Invalid values in each role |
| Reverse subject and object | Explicit direction after expansion |
| Guess an unresolved predicate | Missing/ambiguous phrase choices |
| Lowercase resolved IRIs | Exact expanded identity |
| Accept `True` as an ordinal | Positive integer validation excluding booleans |
| Retain a mutable rule-source list | Provenance input snapshot |
| Exclude the source from occurrence equality | Repeated facts across documents |

This is selected fault testing, not exhaustive mutation or branch coverage.
The unchanged generator suite passed; no generator behavior was modified, so
the real-consumer old/new build comparison is not triggered by this checkpoint.

### Checkpoint 13 reproduction commands

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -p 'test_linked_data_statements.py' -v
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
```

At checkpoint 13 these ran 38 tests and 483 tests respectively, both ending in
`OK`. See the current checkpoint above for the updated full-suite count.
The older environment used `/tmp/oxie-step5-minimum/bin/python` for the full
suite. Session logs are `/tmp/oxie-step13-tests.log`,
`/tmp/oxie-step13-minimum-tests.log`, and `/tmp/oxie-step13-mutations.log`.
The temporary fault-check script is `/tmp/oxie-step13-mutations.py`.

### Remaining boundary

The new API validates identifier roles, not sentence completeness, factual truth,
or agreement between prose and annotations. It does not turn two mentions into
a relationship. Sentence modes in `compile_references` remain disabled. Literal
and blank-node terms, full RDF syntax parsing, source ranges, graph export, and
site integration still need their own implementation checkpoints. Next is
complete controlled-sentence validation before any automatic assertion emission.

## Checkpoint 12 reference compilation

Historical verification for the implementation committed as `6cd44ba`.

The library now has a single reference-compilation entry point:
[`compile_references`](../oxie_linked_data/compiler.py). It loads supplied YAML
headers, learns eligible names across included documents, validates one shared
catalogue, then renders original body snapshots. This completes orchestration
of the implemented reference features. Sentence extraction, RDF export, source
discovery/header splitting, and site integration remain future work.

### Current verification results

| Check | Result |
|---|---|
| Previous repository suite | 374 tests |
| New compiler tests | 71 tests pass in both environments |
| Complete current-environment suite | 445 tests pass |
| Complete older-environment suite | 445 tests pass |
| Selected fault-injection checks | All 7 faults detected in temporary package copies |
| Independent import and empty compilation | Pass without loading Oxie, Markdown, or PyYAML |
| Generator source, templates, dependency bounds | Unchanged |

Both environments use Python 3.12.14 and PyYAML 6.0.3. The current environment
uses Markdown 3.10.3, PyMdown 11.0.1, and Pygments 2.20.0. The older environment
uses Markdown 3.6, PyMdown 10.0, and Pygments 2.17.0. These are two verified
combinations, not a certification of every supported dependency permutation.

The [compiler test module](../tests/test_linked_data_compiler.py) contains:

- 18 ordinary-Markdown fixtures, each compared with the unmodified converter
  under both minimal Markdown and Oxie's default profile.
- 34 compilation tests covering forward declarations, inclusion, identity,
  language, priority, ambiguity, immutable inputs/results, original-source
  passes, parser isolation, configuration snapshots, and recollection.
- 5 diagnostic tests covering deduplication, document scope, and distinct
  learning/rendering fallback messages.
- 14 failure tests covering duplicate sources, invalid metadata and identifiers,
  preferred-label conflicts, unsupported modes, rejected input types, and
  isolation after errors.

### Integration finding and correction

The first run exposed an interaction with the `meta` extension: a body starting
with `unknown:cat` was consumed as a metadata header, yielding no HTML or unknown
prefix diagnostic. The same issue affects valid first-line names such as
`animal:felix` and prose beginning `Note: [Felix](:felix)`.

Opted-in documents already provide the YAML header separately, so the compiler
now omits the standard `meta` extension from their analysis and rendering
profiles. Regression tests cover known/unknown prefixes, colon-leading prose,
and all three supported standard extension spellings. Ordinary documents keep
the requested profile unchanged, including its original metadata behavior.
The lower-level rendering APIs retain their earlier behavior.

### Batch and compatibility guarantees

Only supplied, opted-in document snapshots contribute names. Ordinary documents
receive native Markdown rendering and have no semantic mentions. Output order
matches input order, while label choices are independent of that order. The
metadata and body remain separate snapshots; no filesystem paths are opened.

Each conversion uses fresh extension instances. Extension names are accepted;
reusable extension objects are rejected. Nested configuration is copied before
input consumption and before each conversion, keeping parser changes local.

The compiler validates metadata and supported modes before any body analysis.
Explicit-link and preferred-label failures occur before final rendering. Bare
resolution can still fail during rendering; an error returns no partial batch.
No files are published by this function. Equal link diagnostics from both passes
coalesce, while learning and rendering fallback messages remain distinct.

`compile_references` is intentionally narrower than the proposed full document
compiler. Enabled sentence-triple modes fail explicitly. RDFa sentence annotations
and Turtle fences are not fully validated or exported by this API. It does not
replace the future statement compiler or host integration. Existing limits on
raw HTML, exact source ranges, and arbitrary custom extensions still apply.

### Test effectiveness

Seven deliberately introduced faults were caught in isolated package copies:

| Fault | Detecting test area |
|---|---|
| Discard learned link names | Forward references |
| Ignore requested sentence modes | Unsupported-mode error before analysis |
| Re-enable metadata parsing in bodies | Leading prefixed-name regression |
| Duplicate analysis/render diagnostics | Diagnostic deduplication |
| Accept repeated document source IDs | Duplicate-source preflight |
| Reuse mutable settings between passes | Per-pass configuration isolation |
| Opt ordinary documents in automatically | Opt-in and label-inclusion boundaries |

These selected checks demonstrate sensitivity to those defects; they do not
claim exhaustive mutation or branch coverage. Changed Python files passed
Python 3.9 grammar checks; runtime tests were performed on Python 3.12 only.

### Checkpoint 12 reproduction commands

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -p 'test_linked_data_compiler.py' -v
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
```

At checkpoint 12 these ran 71 tests and 445 tests respectively, both ending in
`OK`. See the current checkpoint above for the updated full-suite count.
The older environment used `/tmp/oxie-step5-minimum/bin/python` with the same
commands. Session logs are `/tmp/oxie-step12-tests.log`,
`/tmp/oxie-step12-minimum-tests.log`, and `/tmp/oxie-step12-mutations.log`.

Next is the controlled sentence-to-triple path, starting with statement records
and strict subject/predicate/object validation. Stop for owner review and commit
before the next implementation step.

## Checkpoint 11 authored link labels

2026-11-16. Review of the working changes after commit `5807f2a`, prepared for
the owner before committing checkpoint 11.

The implementation remains aligned with the requested authoring model. This
checkpoint lets `[Felix](:felix)` in a later document supply the display name
for an earlier `:felix`. It preserves expanded identifiers, authored link wording,
and the distinction between mentioning entities and asserting relationships.
The standalone library still needs document orchestration, sentence extraction,
RDF export, and integration into the Oxie build.

### Alignment with the authoring goals

| Goal | Current evidence | Remaining work |
|---|---|---|
| Write close to Markdown | Bare identifiers and labelled links render; eligible link text supplies names across explicit input snapshots | Connect source discovery and metadata/body splitting to the library |
| Share names across documents | Metadata, bound titles, and link wording feed one catalogue; forward definitions, conflicts, identity, language, and rebuilds are tested | Coordinate collection and rendering through one document compilation API |
| Produce triples with an explicit relation | Namespace and relation registries exist; reference rendering does not invent a predicate | Validate complete subject–relation–object sentences and emit assertions |
| Support complex statements | The architecture keeps references and assertions separate | RDFa sentence attributes, marked predicates, Turtle fences, and graph export |
| Render readable prose | Labels remain literal text, local wording survives, and missing or ambiguous names preserve the authored identifier | Integrate output and provenance into site pages |

The next implementation should combine the existing adapters into one document
compilation entry point. That will establish the complete collect-before-render
flow before sentence extraction and site activation are added.

### Changes under review

The new [Markdown label collector](../oxie_linked_data/python_markdown_labels.py)
reads original body text and reuses the existing semantic-link resolver. Plain
text and simple emphasis become occurrence-tier `LabelCandidate` records.
Character references decode once; whitespace folds without changing identity.
The [catalogue collector](../oxie_linked_data/collection.py) accepts these through
an optional `occurrence_labels` argument, validating their type and priority.
Previous callers require no changes.

Analysis and rendering are separate calls. Analysis never substitutes catalogue
labels, so it cannot learn from its own generated output. Candidates retain
their resolved IRI, declaration language, and parsed-link occurrence identifier.
Ordinary links, quoted text, code, images, and unsupported rich label content
do not become shared names. Invalid explicit semantic links still fail.

### Verification results

| Check | Result |
|---|---|
| Existing suite before this checkpoint | 265 tests |
| New link-label tests | 109 tests pass in both environments |
| Complete current-environment suite | 374 tests pass |
| Complete older-environment suite | 374 tests pass |
| Selected fault-injection checks | All 8 faults detected in temporary package copies |
| Independent package import | Passes without loading Oxie, Markdown, or PyYAML |
| Existing generator source, templates, dependency bounds | Unchanged |

Both environments use Python 3.12.14 and PyYAML 6.0.3:

| Environment | Markdown | PyMdown Extensions | Pygments |
|---|---|---|---|
| Current local environment | 3.10.3 | 11.0.1 | 2.20.0 |
| Older parser environment | 3.6 | 10.0 | 2.17.0 |

The 109 new tests comprise 39 accepted-text fixtures, 26 exclusion fixtures,
12 invalid-link fixtures, 19 boundary tests, and 13 collection/rendering tests.
The first 77 fixtures each run against minimal Markdown and Oxie's configured
extension profile, giving 154 fixture/profile combinations per environment.
Additional tests use matrices for HTML contexts, role errors, language choices,
ordering, and literal-text round trips. These combinations are not counted as
separate unittest test methods in the 109 total.

The [new test module](../tests/test_linked_data_link_labels.py) covers:

- Inline, reference, collapsed, and shortcut links; later definitions; emphasis;
  Unicode; whitespace; encoded and escaped destinations; literal entity text.
- Quotations, code, image links, mixed image/text labels, ordinary links, math,
  emoji, abbreviations, raw HTML, and unsupported extension placeholders.
- Prefix resolution, semantic-role errors, changed destinations, provenance,
  explicit language selection, immutable results, and converter-state isolation.
- Learning from later documents; local wording; metadata priority; ambiguity;
  identity under namespace changes; renames/deletions; no generated-label learning.

### Findings and corrections

The initial matrix exposed a mismatch in the minimal Markdown profile:
`[Felix](animal\:felix)` resolved during combined rendering but supplied no label
during collection. The collector now uses the same per-converter colon escape
rule. Both the direct fixture and a learn-then-render regression test pass in
both environments. Ordinary converter escape settings remain unchanged.

Character references are parser placeholders, so reading the tree text alone
would lose or mishandle labels such as `F&#233;lix`. The collector captures the
entity processor's match result and decodes that character reference exactly
once. Tests distinguish `&amp;` from `&amp;amp;` and check that encoded HTML stays
literal text when displayed. It does not inspect the parser's private HTML stash.

Raw HTML can obscure the authored context of Markdown links. The implemented
policy conservatively skips all link-label learning in a document containing
raw inline HTML or Markdown-enabled HTML blocks, reporting `raw_html`. Plain
opaque HTML blocks stay inert and do not cancel eligible text elsewhere.
Explicit metadata label declarations remain usable.

### Checks that tests detect defects

These changes were injected only into disposable copies of the package:

| Injected fault | Test that detects it |
|---|---|
| Permit labels from blockquotes | Blockquote exclusion |
| Ignore the raw HTML fallback | Inline HTML before and after eligible links |
| Permit rich descendants inside labels | Mixed text/image exclusion |
| Omit entity decoding | Named character reference |
| Decode entity text twice | Double-encoded character reference |
| Remove colon escape parity | Minimal-profile learn-then-render regression |
| Assign English regardless of the supplied language | Explicit language and `und` cases |
| Accept higher-priority labels through the occurrence input | Wrong-tier rejection |

The mixed image/text fixture is necessary for its fault check: an image-only
label has no text even when the descendant exclusion is removed. These are
eight selected checks of test effectiveness, not exhaustive mutation coverage.

### Reproduce the checks

Run the full suite from the repository root:

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
```

Run the new tests alone:

```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -p 'test_linked_data_link_labels.py' -v
```

For the older dependency combination, use an environment with the versions
listed above and run the same commands. This session used
`/tmp/oxie-step5-minimum/bin/python`. Session logs are
`/tmp/oxie-step11-tests.log`, `/tmp/oxie-step11-minimum-tests.log`, and
`/tmp/oxie-step11-mutations.log`; the tests and version table remain in the
repository documentation when those temporary logs are removed.

### Limits of this verification

The two passing dependency combinations do not certify every combination allowed
by the current broad dependency ranges. The previously documented combination of
PyMdown 10.0 and Pygments 2.20.0 has an existing indented-code highlighting failure.
That separate compatibility issue remains outside this change.

Tests run on Python 3.12. Python 3.9 grammar checks are not Python 3.9 runtime
coverage. Custom extensions beyond the tested profiles need compatibility checks;
replacing recognized HTML/entity processors currently raises an error.

Occurrence provenance is `source:link:N`, not an exact file range or persistent
editor anchor. The host must supply original bodies from included, opted-in
documents and must combine their candidates before rendering. The collector
cannot independently verify inclusion or recover metadata stripped by the host.

No production site activation or triple extraction is claimed. The generator
code is unchanged; existing offline generator tests pass, but this checkpoint
does not establish a live-consumer integration comparison. Stop for owner
review and commit before the next implementation step.
