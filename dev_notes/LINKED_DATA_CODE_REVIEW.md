# Code sketches for linked-data review

Review draft, 2026-11-16. These snippets accompany the
[implementation plan](LINKED_DATA_IMPLEMENTATION.md). They are examples in
documentation, not changes to Oxie's Python modules. Names and interfaces are
proposed. The parser, source mapping, sentence validator, full RDF model, and
build integration are deliberately not implemented here.
The proposed engine now lives in its own `oxie_linked_data` import package,
initially shipped with Oxie. See the
[package boundary](LINKED_DATA_IMPLEMENTATION.md#package-boundary-and-future-extraction)
for the later extraction plan.

## 1. Author-facing configuration

The proposed addition to a consuming site's `build.py` is:

```python
# Proposed API: linked_data_workspace is not a current SiteConfig field.
from pathlib import Path
from oxie import Site, SiteConfig

config = SiteConfig(
    linked_data_workspace=Path('linked-data/workspace.yaml'),
)
```

The workspace contains shared definitions:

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
sentence_triples:
  relations:
    "ont:locatedIn":
      phrases: ["is in", "is located in"]
```

Add this section to ordinary document metadata when phrase extraction is wanted:

```yaml
LinkedData:
  version: 1
  sentence_triples:
    mode: registered_phrases
```

Without `sentence_triples`, references still resolve but prose creates no
domain assertion. The document can contribute `LinkedData.terms` or a title
bound by `LinkedData.subject` instead of placing all labels in the workspace.

## 2. Build orchestration boundary

The reference-only prototype now exists as
[`compiler.compile_references`](LINKED_DATA_IMPLEMENTATION.md#checkpoint-12-compile-reference-documents-from-snapshots).
The broader `compile_documents` interface below, including assertions, exports,
and the Oxie host adapter, remains a future sketch.

Oxie should call the library through a small host adapter. This sketch belongs
in the proposed `oxie/linked_data_integration.py`; its helper functions map the
site into library-owned input records. All names below are proposed APIs.

```python
# Boundary sketch: no package or helpers in this example exist yet.
def prepare_for_site(site):
    from oxie_linked_data import compile_documents

    documents = collect_site_document_inputs(site)
    workspace = read_workspace_input(site.config.linked_data_workspace)
    return compile_documents(
        documents=documents,
        workspace=workspace,
        markdown_profile=make_markdown_profile(site.config),
    )
```

The library receives values, not `site`. Documents include stable source IDs,
source snapshots, canonical IRIs, semantic metadata, and source mappings.
The workspace input is an explicit snapshot, or an empty/default input when
no file is configured. Results contain fragments, semantic data, and diagnostics;
the adapter and existing build own publication. A different application can
call `compile_documents` with its own inputs and never import Oxie.

This is control-flow pseudocode using proposed collaborators. None of these
pipeline methods exists yet. Their contract forbids publishing files during
preparation; the return value contains prepared fragments and exports. This
orchestration belongs inside the library's compiler, behind `compile_documents`.
The label, sentence, and rendering helpers below are library code sketches too.

```python
# Review snippet: orchestration boundary, not a working build function.
def prepare_linked_data(snapshots, pipeline):
    documents = tuple(pipeline.analyse(source) for source in snapshots)
    pipeline.raise_analysis_errors(documents)

    candidates = tuple(pipeline.collect_label_candidates(documents))
    validate_preferred_labels(candidates)  # Validate all languages up front.

    resolved = tuple(
        pipeline.resolve(document, candidates)
        for document in documents
    )
    pipeline.raise_resolution_errors(resolved)

    # Render from the same snapshots using resolved source-node identities.
    # This pass must not add another copy of the semantic occurrences.
    return pipeline.prepare_fragments_and_exports(resolved)
```

Only after this succeeds would `Site.build()` call its existing cleanup and
page-writing stages, passing the prepared results into HTML generation.
`analyse` captures original semantic nodes and explicit data;
`collect_label_candidates` also includes workspace declarations;
`resolve` selects labels and validates sentence assertions. The render adapter
must verify its references against the analysis plan. It cannot recover escaped
IDs or precise source positions by scanning the final HTML.

## 3. Small records used in the examples

These records illustrate the distinction between source identity, occurrence
wording, automatic display, and a statement. Upstream validation guarantees
absolute IRIs, valid language tags, and source ranges. `SourceRange` uses
end-exclusive Unicode code-point offsets into the original source snapshot.
Paths are diagnostic locations; public exports require published URLs instead.

```python
# Review snippet: records.
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence, Tuple


class SemanticError(ValueError):
    pass


@dataclass(frozen=True)
class SourceRange:
    path: str
    start: int
    end: int


@dataclass(frozen=True)
class EntityReference:
    iri: str
    source_spelling: str
    source: SourceRange
    explicit_label: Optional[str] = None


@dataclass(frozen=True)
class LabelCandidate:
    iri: str
    language: str
    tier: int
    text: str
    source: SourceRange


@dataclass(frozen=True)
class LabelChoice:
    text: str
    sources: Tuple[SourceRange, ...] = ()
    diagnostic: Optional[str] = None


@dataclass(frozen=True)
class IriAssertion:
    subject: str
    predicate: str
    object: str
    source: SourceRange
```

`IriAssertion` is only the resource-to-resource sentence subset. The production
RDF adapter needs distinct IRI, blank-node, and literal terms, with language
and datatype fields. It must not pretend that this three-string record can
represent every complex statement. Actual Markdown nodes also retain their
formatting and link attributes; `explicit_label` is their plain-text projection.

Checkpoint 13 implements this initial subset as separate `IriTriple` and
`AssertionOccurrence` records in `oxie_linked_data.statements`. Unlike this
future source-range sketch, the current occurrence uses a caller-supplied
source ID and ordinal. The separation preserves each assertion event when
identical triples coalesce. See the executable
[checkpoint 13 example](LINKED_DATA_IMPLEMENTATION.md#checkpoint-13-explicit-iri-triples-and-assertion-occurrences).

## 4. Shared labels and the missing-name fallback

Before selection, metadata validation and source collection assign the
workspace's tiers: preferred declarations (1), bound titles (2), asserted
SKOS preferred labels (3), asserted RDFS labels (4), eligible link text (5).
Strings are already validated and normalized according to their source kind;
ineligible sources never enter this collection. `und` is the display policy's
untagged bucket, not a command to change RDF literal language tags.

```python
# Review snippet: label policy.
def source_order(source: SourceRange):
    return (source.path, source.start, source.end)


def validate_preferred_labels(candidates: Sequence[LabelCandidate]) -> None:
    grouped = {}
    for candidate in candidates:
        if candidate.tier == 1:
            key = (candidate.iri, candidate.language.lower())
            grouped.setdefault(key, []).append(candidate)
    for key, group in sorted(grouped.items()):
        if len({candidate.text for candidate in group}) > 1:
            origins = sorted({candidate.source for candidate in group},
                             key=source_order)
            raise SemanticError(f'Conflicting preferred labels for {key}: {origins}')


def choose_label(reference: EntityReference,
                 candidates: Sequence[LabelCandidate],
                 language: Optional[str],
                 workspace_language: Optional[str]) -> LabelChoice:
    # The whole catalogue has already passed validate_preferred_labels.
    if reference.explicit_label is not None:
        return LabelChoice(reference.explicit_label, (reference.source,))

    languages = tuple(dict.fromkeys(
        value.lower() for value in (language, workspace_language, 'und')
        if value is not None
    ))
    for bucket in languages:
        group = [candidate for candidate in candidates
                 if candidate.iri == reference.iri
                 and candidate.language.lower() == bucket]
        if not group:
            continue
        highest = min(candidate.tier for candidate in group)
        selected = [candidate for candidate in group
                    if candidate.tier == highest]
        values = {candidate.text for candidate in selected}
        origins = tuple(sorted({candidate.source for candidate in selected},
                               key=source_order))
        if len(values) == 1:
            return LabelChoice(next(iter(values)), origins)
        return LabelChoice(reference.source_spelling, origins,
                           'Ambiguous display label; select a shared label.')

    return LabelChoice(reference.source_spelling)
```

This shows why a later label works: selection happens against the completed
catalogue, not the labels seen so far. Repeated identical candidates do not
change the result. A production catalogue should index candidates by IRI and
language rather than scan the full sequence for every occurrence.

Before applying an automatic choice inside a sentence, the separate one-slot
display validator can replace an unsuitable label with `source_spelling` and
a diagnostic. The sketch above does not implement this check;
[checkpoint 18](LINKED_DATA_IMPLEMENTATION.md#checkpoint-18-controlled-sentence-display-labels)
provides the executable `select_sentence_label` helper. It applies the catalogue
policy before the restricted entity-text check, keeps the original choice and
declaration sources for review, and never reparses display text. It is limited
to known bare entity references; authored links and predicate wording are not
automatic-label slots.
[Checkpoint 19](LINKED_DATA_IMPLEMENTATION.md#checkpoint-19-reference-origin-through-sentence-analysis)
adds `ReferenceOrigin` to projected references and a `select_reference_label`
helper that checks it before looking up a label. Missing origin never defaults
to bare. This supplies the selection gate; faithful rendering still needs the
original Markdown nodes, which are not included in the projection.
[Checkpoint 20](LINKED_DATA_IMPLEMENTATION.md#checkpoint-20-isolated-statement-rendering)
now retains those nodes privately during conversion: `render_statements`
validates the complete projection, then edits bare spans only in accepted
statements. Authored links and predicate markup stay on their original nodes.
The HTML and assertion records come from the same supported conversion; no
renderable tree is added to the public projection model.

## 5. A registered phrase supplies the predicate

Checkpoint 14 implements whole-sequence controlled matching in
`oxie_linked_data.sentences`, using typed reference and protected-node inputs.
Checkpoint 15 supplies those inputs through `project_sentence_inputs`; its
[Markdown-to-triple example](LINKED_DATA_IMPLEMENTATION.md#checkpoint-15-project-markdown-into-sentence-inputs)
is executable for complete single-sentence containers.
Checkpoint 16 adds a
[multi-candidate example](LINKED_DATA_IMPLEMENTATION.md#checkpoint-16-conservative-sentence-segmentation)
using the restricted `controlled-reference-periods-v1` boundary profile.
Checkpoint 17 provides the [document-level entry point and runnable example](LINKED_DATA_IMPLEMENTATION.md#checkpoint-17-document-statement-analysis)
through `analyze_statements`: metadata/workspace resolution, candidate ranges,
document-wide ordinals, scoped diagnostics, and fatal explicit-statement errors.
It returns assertion occurrences without rendering or activating site builds.
The sketch below illustrates only the predicate selection step and is not the
installed function signature.

The next function receives an already validated whole-sentence shape. The
parser must have checked scope, context, slot count, punctuation, qualifiers,
and protected nodes. A `SentenceShape` is not obtained by splitting text on
spaces. An unmarked third link never becomes plain phrase text.

The phrase index is built from validated, language-scoped rules; keys contain
the normalized phrase and values retain every matching predicate IRI and its
definition source. Prefix expansion and rule overrides happen before indexing.

```python
# Review snippet: sentence lookup.
import unicodedata


@dataclass(frozen=True)
class SentenceShape:
    subject: EntityReference
    relation_text: str
    object: EntityReference
    source: SourceRange
    marked_predicate: Optional[str] = None


@dataclass(frozen=True)
class PhraseRule:
    predicate: str
    source: SourceRange


@dataclass(frozen=True)
class SentenceResult:
    assertion: Optional[IriAssertion]
    rules: Tuple[PhraseRule, ...] = ()
    diagnostic: Optional[str] = None


def normalize_phrase(text: str) -> str:
    return ' '.join(unicodedata.normalize('NFC', text).split())


def match_sentence(
    shape: SentenceShape,
    mode: Optional[str],
    language: str,
    phrase_index: Mapping[Tuple[str, str], Tuple[PhraseRule, ...]],
) -> SentenceResult:
    if mode not in (None, 'marked', 'registered_phrases'):
        raise SemanticError(f'Unsupported sentence mode: {mode}')
    if shape.marked_predicate is not None and mode is None:
        raise SemanticError('A marked predicate requires sentence mode.')
    if shape.marked_predicate is None and mode != 'registered_phrases':
        return SentenceResult(None)

    key = (language.lower(), normalize_phrase(shape.relation_text))
    rules = phrase_index.get(key, ())
    predicates = {rule.predicate for rule in rules}
    if shape.marked_predicate is not None:
        predicate = shape.marked_predicate
        if predicate not in predicates:
            raise SemanticError('Phrase is not registered for the marked property.')
    else:
        if not predicates:
            return SentenceResult(None, diagnostic='No registered relation phrase.')
        if len(predicates) != 1:
            raise SemanticError(f'Ambiguous relation: {sorted(predicates)}')
        predicate = next(iter(predicates))

    selected_rules = tuple(sorted(
        (rule for rule in rules if rule.predicate == predicate),
        key=lambda rule: source_order(rule.source),
    ))
    assertion = IriAssertion(shape.subject.iri, predicate,
                             shape.object.iri, shape.source)
    return SentenceResult(assertion, selected_rules)
```

The full implementation attaches structured error locations and rule origins,
not only these short exception messages. Negated or qualified wording never
becomes a supported frame through normalization. The registry builder must
reject unsupported frames; this function cannot enforce English grammar.
The complete RDFa-span option has its own role resolver and bypasses phrase
lookup, while retaining sentence-scope checks.

## 6. Render an accepted bare-reference sentence as text

This example handles only the simplest already-accepted sentence with two
bare references and a plain relation phrase. Its selected labels have passed
the one-slot display check. Production rendering preserves original nodes for
labelled links, emphasis, and richer spans instead of rebuilding them as strings.

```python
# Review snippet: plain sentence output.
import xml.etree.ElementTree as ET


def render_bare_sentence(shape: SentenceShape,
                         assertion: IriAssertion,
                         subject_label: LabelChoice,
                         object_label: LabelChoice) -> str:
    if (shape.subject.explicit_label is not None
            or shape.object.explicit_label is not None
            or shape.marked_predicate is not None):
        raise SemanticError('This sketch handles the bare phrase form only.')
    if (assertion.subject != shape.subject.iri
            or assertion.object != shape.object.iri
            or assertion.source != shape.source):
        raise SemanticError('Statement and source shape disagree.')
    span = ET.Element('span', {
        'about': assertion.subject,
        'property': assertion.predicate,
        'resource': assertion.object,
    })
    span.text = (subject_label.text + ' ' + shape.relation_text + ' '
                 + object_label.text + '.')
    return ET.tostring(span, encoding='unicode', method='html')
```

For the example input, the result is equivalent to:

```html
<span about="https://example.org/entities.html#felix"
      property="https://example.org/vocab#locatedIn"
      resource="https://example.org/entities.html#garden">Felix is in the garden.</span>
```

The element serializer escapes text and attribute values. No label is inserted
as executable markup. Reuse the accepted assertion for RDF export; do not
parse this generated HTML to create another assertion occurrence. Independent
RDFa extraction is a verification step, not the build's semantic input.

## 7. Complex statements keep the same prose-first output

An explicitly modelled claim can accompany readable prose. This example assumes
the usual default and `ont` prefixes and declares the other prefixes locally.
Use it in a document with explicit statements enabled; it is authoring syntax
for review, not a parser implemented by the snippets above.

````markdown
A witness reported that :felix was in :garden.

```oxie-rdf
@prefix claim: <https://example.org/claims.html#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix prov: <http://www.w3.org/ns/prov#> .

claim:report-1 a rdf:Statement ;
    rdf:subject :felix ;
    rdf:predicate ont:locatedIn ;
    rdf:object :garden ;
    prov:wasAttributedTo :witness ;
    prov:wasDerivedFrom <https://example.org/sources/note.html> .
```
````

The reader sees the author's sentence with resolved entity labels. The block
contributes six triples describing and attributing the claim, without asserting
`:felix ont:locatedIn :garden .`. A statement inspector can expose the data.
The prose is not automatically accepted as a simple location statement; its
reported wording does not match the registered affirmative pattern. See the
[reported-claim contract](LINKED_DATA_EXAMPLES.md#reported-claims).

## Review boundaries

These snippets make label selection, role lookup, and basic output concrete.
They leave the hardest integration work visible: duplicate-aware metadata
loading, source-aware Markdown tokenization, source positions, sentence
completeness, collection of eligible labels, full RDF terms/serialization,
HTML/RDFa verification, and build lifecycle compatibility.

No application code or test files are added by this document. Review checks on
2026-11-16 parsed all seven Python snippets with Python 3.9 grammar. The
original pure sketches and RDF examples passed 42 isolated checks; the added
host-adapter sketch is syntax-checked only. The seven design notes passed
local-link and fence checks, including the new packaging example's TOML syntax;
their YAML, JSON, and HTML examples were checked in the preceding review. These checks
validate only the sketches; they do not demonstrate a working bare-ID parser,
sentence validator, independent RDFa extraction, or complete Oxie build.
