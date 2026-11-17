# Linked-data implementation plan

Implementation plan, 2026-11-16. The first twenty library checkpoints below are
implemented; generator integration remains planned. The accompanying
[code sketches](LINKED_DATA_CODE_REVIEW.md) show proposed later interfaces
and selected algorithms, not an installable Markdown extension.
The [authoring guidelines](LINKED_DATA_GUIDELINES.md) remain the behavior
contract; this plan describes how to reach it in the existing codebase.

## Checkpoint 1: label policy and library boundary

Committed by the owner as `9dbfa22`. Added the standalone `oxie_linked_data`
import package with `LabelCandidate`, `LabelKind`, `LabelCatalog`, and typed
selection/conflict results. The catalogue validates preferred-label conflicts
on construction, resolves language and priority consistently, retains source
IDs, and preserves explicit wording or the authored identifier fallback.
It snapshots inputs and precomputes distinct choices for repeated lookups.

This intentionally small checkpoint precedes workspace parsing and parser
prototypes. Callers currently supply expanded IRIs and eligible label candidates;
no Markdown extraction, YAML loading, graph export, or site activation exists
yet. Existing `oxie/` modules and templates are unchanged. Packaging now includes
the independent import package in the same distribution.

Validation: 107 baseline tests passed before editing; all 120 tests passed
afterward on Python 3.12. A built wheel was installed in a fresh environment:
the library ran without Oxie dependencies, and all 12 scaffold/template tests
passed once generator dependencies were supplied. New modules also passed a
Python 3.9 grammar check; that is not a Python 3.9 runtime test.

Namespace resolution follows in checkpoint 2; duplicate-aware workspace input
validation is the next separate step. Stop between checkpoints for the owner's
requested review/commit; do not commit on their behalf.

## Checkpoint 2: namespace resolution

Committed by the owner as `8076e4b`. Added `NamespaceMap` and `NamespaceError`
in the independent library. Bindings are copied and exposed read-only;
`with_overrides` creates a fresh document context. `expand` accepts explicit
compact identifiers or HTTP(S) IRIs, preserves their spelling, and uses exact
namespace concatenation. Prefixes remain case-sensitive; reserved URI schemes
cannot be rebound. Compact names allow Unicode letters, marks, decimal digits,
underscores, and hyphens under the documented start-character rule.

```python
from oxie_linked_data import NamespaceMap

namespaces = NamespaceMap({
    '': 'https://example.org/entities.html#',
    'ont': 'https://example.org/vocab#',
})
assert namespaces.expand(':felix') == 'https://example.org/entities.html#felix'
assert namespaces.expand('ont:Cat') == 'https://example.org/vocab#Cat'
```

HTTP(S) identifier checks cover authority structure, percent escapes, and
RFC 3987 component characters before returning the original string. No network
requests or identifier normalization occur. The initial profile uses the
standard library's host/port checks and excludes scoped IPv6 literals. This
resolver is not a Markdown link classifier: unknown explicit prefixes raise;
the future Markdown adapter decides which ordinary links to leave alone.

Validation: all 132 tests passed on Python 3.12, including 12 new namespace
tests with invalid-input matrices and integration with the label catalogue.
An installed wheel passed namespace/label checks without Oxie dependencies.
Python 3.9 grammar and whitespace checks passed; no Python 3.9 runtime claim
is made. Existing generator code and templates are unchanged.

Next: duplicate-aware YAML loading and workspace schema validation, using this
resolver and the label catalogue. No workspace loader or Markdown integration
has been added in this checkpoint.

## Checkpoint 3: workspace namespaces and display labels

Committed by the owner as `7bbdfc2`. Added the separate YAML adapter
`oxie_linked_data.workspace.load_workspace(text, source=...)`. The caller
supplies file contents and a diagnostic source ID; the library performs no
file discovery, reads, writes, or network requests. It returns a `Workspace`
with read-only namespace bindings, an optional display language, and immutable
`WorkspaceTerm` records. `workspace.labels` feeds the existing `LabelCatalog`.
Terms and labels retain one-based source locations; term keys resolve before
any later document can override a prefix. Empty term entries are allowed.

```python
from oxie_linked_data import LabelCatalog
from oxie_linked_data.workspace import load_workspace

workspace = load_workspace('''version: 1
language: en
prefixes:
  "": "https://example.org/entities.html#"
terms:
  ":felix":
    labels: {en: "Felix"}
''', source='linked-data/workspace.yaml')

choice = LabelCatalog(workspace.labels).resolve(
    workspace.namespaces.expand(':felix'), ':felix',
    workspace_language=workspace.language,
)
assert choice.text == 'Felix'
```

Supported fields are `version`, `language`, `prefixes`, and `terms`, with
`labels` inside each term. Unknown fields fail. Duplicate YAML keys, duplicate
expanded resource IDs, and duplicate case-insensitive language keys fail with
both locations. Missing/unsupported versions, Boolean versions, malformed
maps, non-string names, and empty labels fail as `WorkspaceError` with a
source ID, line, column, and field. Label text is preserved, including spaces
and Markdown punctuation; the eventual renderer must escape it as plain text.

This checkpoint stopped before relation-phrase configuration; checkpoint 4
below adds that separate implementation. No document is activated and no
triples are produced by loading a workspace. Markdown parsing and site
integration remain later work.

The initial display-language profile accepts a 2–8 ASCII-letter language,
optional four-letter script, and optional two-letter or three-digit region
(for example `en`, `zh-Hant-TW`, `es-419`, and `und`). Keys compare in lowercase.
This is a deliberately restricted subset of
[BCP 47 tag structure](https://www.rfc-editor.org/rfc/rfc5646.html#section-2.1),
without registry validation, variants, extensions, or grandfathered tags.
The wider language contract needs a separate implementation before release.

The adapter uses [PyYAML nodes and source marks](https://pyyaml.org/wiki/PyYAMLDocumentation)
to inspect declarations before dictionary construction could discard duplicate
keys. Aliases and merge keys are unsupported; custom tags are rejected. YAML's
ordinary scalar typing remains in effect, so quote strings such as `"on"` or
`"2026-11-16"`. PyYAML is loaded only when `load_workspace` is called, and its
global loaders remain untouched. Importing the library and adapter still
works without third-party packages.

Validation: all 150 tests passed on Python 3.12, including 18 new workspace
tests covering label lookup, source locations, duplicate declarations, invalid
schemas, YAML aliases/tags, and snapshot isolation. The library and adapter
import test runs without site packages or PyYAML. The example above executes
successfully. New Python files passed Python 3.9 grammar and whitespace checks;
this is not a Python 3.9 runtime claim. Existing `oxie/` source and templates
are unchanged.

Next: relation-phrase configuration and its language/ambiguity rules, followed
by the Markdown adapter prototype. Stop for the owner's requested review and
commit before starting that next checkpoint.

## Checkpoint 4: shared relation phrases

Committed by the owner as `031d7ba`. Added `RelationDefinition`,
`RelationRegistry`, `RelationChoice`, and `RelationError` in the independent
library. Workspace YAML now accepts `sentence_triples.relations` with the
shape in the [workspace example](LINKED_DATA_WORKSPACE.md#a-small-file-backed-workspace).
`workspace.relations` contains immutable declarations with expanded predicate
IRIs, their language, normalized phrases, and declaration source locations.
Existing namespace/label-only workspaces remain valid.

```python
from oxie_linked_data import RelationRegistry
from oxie_linked_data.workspace import load_workspace

workspace = load_workspace('''version: 1
language: en
prefixes:
  ont: "https://example.org/vocab#"
sentence_triples:
  relations:
    "ont:locatedIn":
      phrases: ["is in", "is located in"]
''', source='linked-data/workspace.yaml')

registry = RelationRegistry(workspace.relations)
choice = registry.resolve('is in', 'en')
assert choice.predicate == 'https://example.org/vocab#locatedIn'
assert not choice.ambiguous
assert registry.resolve('is not in', 'en').predicate is None
```

The supported affirmative frames are exactly `is in` and `is located in`.
Declarations require the workspace language `en` (case-insensitive), including
entries with empty phrase lists. No language is guessed from the words, and
regional language tags do not implicitly select the `en` profile. Workspaces
without relation entries can still use the existing display-language profile.
Absent settings, an empty `sentence_triples` mapping, and an empty `relations`
mapping supply no rules and need no sentence language.

Phrase comparison folds whitespace and applies Unicode NFC, preserving case.
Unsupported, negative, modal, punctuated, or partial phrases cannot be registered.
The registry matches the complete supplied phrase; it does not search substrings
or read entity labels. It leaves predicate IRIs unchanged. Repeated normalized
phrases within one entry coalesce. The YAML loader rejects duplicate keys and
different keys expanding to the same predicate, even when their phrase lists
agree. Missing `phrases`, incorrect types, and unknown settings fail with source
and field context. A workspace `mode` remains unsupported: activation belongs
to each document.

When several predicates share a phrase, `RelationChoice.predicate` is `None`
and `ambiguous` is true. `definitions` retains every matching predicate and
its declaration, and `sources` lists their locations. Ordering is deterministic.
`resolve(..., predicate=expanded_iri)` checks an explicitly selected property's
own phrases, allowing marked syntax to disambiguate later. Unknown phrases or
languages return an empty choice, without fallback to another language.

`registry.with_overrides(definitions)` replaces each matching predicate/language
entry's entire phrase list in a fresh registry; an empty list removes that
mapping. Unrelated entries remain. Parent and sibling registries do not change.
The method accepts already-resolved declarations, so rebinding a document
prefix cannot reinterpret a workspace rule. Document metadata loading is still
pending; this method only establishes the independent scope operation.

Validation: all 170 tests passed on Python 3.12, including 20 new tests for
phrase lookup, ambiguity/provenance, invalid declarations, exact language
selection, overrides, and workspace schema handling. The independent-library
test now exercises phrase lookup without Oxie or any third-party packages.
Both the code above and the complete workspace YAML example execute
successfully. Linked-data modules/tests passed Python 3.9 grammar and
whitespace checks; no Python 3.9 runtime claim is made. Existing generator
source and templates are unchanged.

This is phrase configuration and lookup only. It emits no RDF, asserts no
sentences, and does not validate sentence boundaries. The future document
adapter must require explicit activation and compatible nonempty rules;
the extractor must consume a complete supported sentence before using a lookup
result. A successful phrase lookup alone is insufficient to emit a triple.

Next: a small Markdown adapter prototype for entity references and preserved
source locations, followed by document integration. Stop for the owner's review
and commit before starting that checkpoint.

## Checkpoint 5: labelled Markdown link prototype

Committed by the owner as `6a0a9b5`. Added the experimental, opt-in
`oxie_linked_data.python_markdown.render_link_mentions` adapter. It returns
HTML plus immutable `LinkMention` and `LinkDiagnostic` records. This first
parser checkpoint handles labelled links only and is not wired into `Site`,
`Post`, or document activation. The public root package does not import it;
importing the adapter itself does not load Markdown until conversion is called.

```python
from oxie_linked_data import NamespaceMap
from oxie_linked_data.python_markdown import render_link_mentions

result = render_link_mentions(
    'There is a [cat](:felix) in the [garden](:garden).',
    NamespaceMap({'': 'https://example.org/entities.html#'}),
    source='garden.md',
)
assert [mention.iri for mention in result.mentions] == [
    'https://example.org/entities.html#felix',
    'https://example.org/entities.html#garden',
]
assert 'property=' not in result.html
```

This returns two entity mentions, with the authored words `cat` and `garden`.
It does not assert a location relationship. The caller can supply its extension
names and configurations; tests use Oxie's current defaults. The adapter always
enables attribute lists for `.entity` and `.ordinary`. Each call creates a fresh
converter so reference definitions and other parser state do not leak.

Inline links, full/collapsed/shortcut reference links, and later reference
definitions work. Known compact destinations expand through `NamespaceMap`.
An explicit `.entity` marker also permits HTTP(S) IRIs. Unknown prefixes remain
ordinary links with a diagnostic; `.ordinary` suppresses semantic processing.
Conflicting markers and invalid explicit identifiers raise `MarkdownLinkError`.
`.predicate` markers raise an explicit unsupported-extraction error.

The prototype captures parser-created anchor destinations before attribute
lists, then resolves them after attribute processing and character unescaping.
It checks the required tree-processor order. Backslash and HTML character
references in destinations are decoded, while percent escapes and IRI spelling
remain unchanged. A changed `href` involving a semantic destination fails
unless `.ordinary` opts out. Generated HTML escapes literal ampersands so its
decoded destination agrees with the recorded IRI, including an IRI containing
the literal characters `&amp;`.

Explicit link wording, emphasis, titles, and linked images retain the parser's
rendering. Image destinations, code, math, and raw HTML anchors create no
mentions. Markdown links inside `markdown="1"` HTML containers participate.
Headings, tables, nested lists, blockquotes, and footnotes are covered for
mentions; this does not make them eligible sentence-assertion containers.
Ordinary fixtures render identically to the unmodified converter.

Source mapping remains unresolved. Python-Markdown inline offsets describe
transformed text fragments; normalization, block parsing, and inline placeholders
separate them from original-file offsets. This prototype reports a source ID
and a one-based parsed-link ordinal in tree order, including ordinary/generated
anchors. It does not claim file line numbers or character ranges, or recover
positions by searching for repeated text. See the
[parser extension stages](https://python-markdown.github.io/extensions/api/).
Do not use these ordinals as persistent source anchors.

Bare IDs, global occurrence-label collection, analysis/render replay, source
ranges, document metadata, sentence validation, RDFa statements, and Turtle
remain pending. Bare IDs remain literal parser input in this checkpoint.
The function is a link-stage prototype, not a document compiler that validates
all reserved statement syntax. Source-aware tokenization must be resolved
before adding automatic sentence extraction or connecting this to site builds.
Custom extensions that generate or rewrite anchors need separate compatibility
tests; the current coverage is the minimal parser and Oxie's extension profile.

Validation: all 186 tests passed on Python 3.12 with Markdown 3.10.3, PyMdown
11.0.1, and Pygments 2.20.0. The 16 new adapter tests also passed in an isolated
environment with the declared minimum versions Markdown 3.6, PyMdown 10.0,
and Pygments 2.17.0. Checks cover protected contexts, reference forms, roles,
attribute overrides, decoded HTML/IRI agreement, repeated conversions, and
baseline output comparisons. Existing generator source and templates are
unchanged; no dependency bounds were changed.

Compatibility finding: PyMdown 10.0 combined with Pygments 2.20.0 fails on
indented code because its formatter passes a `None` filename to Pygments.
The same failure was reproduced with Oxie's unmodified converter. It is an
existing dependency-combination issue, not an adapter regression; these two
passing version sets do not establish every combination allowed by today's
broad dependency ranges. Resolve that separately before a compatibility claim
or release. This checkpoint does not patch the unrelated highlighting code.

Next: prototype source-aware bare-token handling, preserving escapes and
protected contexts, and determine how original ranges survive parser changes.
Keep site integration pending. Stop for the owner's review and commit first.

## Checkpoint 6: bare-candidate grammar and source ranges

Committed by the owner as `0146fdc`. Added the standard-library-only
`oxie_linked_data.bare.scan_bare_candidates` lexer and immutable `BareCandidate`
records. This is the lexical part of bare-reference handling; the Markdown
adapter still renders bare IDs as ordinary parser input. The new function
requires an original snapshot, a diagnostic source ID, and explicit start/end
offsets for one eligible plain-text span.

```python
from oxie_linked_data.bare import scan_bare_candidates

text = ':felix is in :garden.'
candidates = scan_bare_candidates(
    text, source='garden.md', start=0, end=len(text),
)
assert [(item.spelling, item.start, item.end) for item in candidates] == [
    (':felix', 0, 6), (':garden', 13, 20),
]
assert all(text[item.start:item.end] == item.spelling for item in candidates)
```

Offsets are zero-based Python string character indices into the supplied
snapshot, with an exclusive end. They are not bytes, UTF-16 units, grapheme
counts, or rendered-text offsets. Tabs, CRLF, non-BMP characters, combining
marks, and repeated identifiers retain their original positions. A caller can
pass a span within a larger snapshot, including after frontmatter, without
slicing/rebasing it or locating repeated text by search. Span edges count as
text boundaries; the caller is responsible for choosing real parser boundaries.

The lexer recognizes default and named compact-name shapes using the existing
namespace local-name validator. It preserves spelling and case, including
Unicode names, and excludes reserved URI schemes. Unknown named prefixes are
still candidates for later classification; `word:felix` is one named candidate
and never an extracted `:felix` substring. It does not resolve namespaces,
choose labels, emit diagnostics for unknown prefixes, or create mentions.

Within a selected span, left boundaries are whitespace or `(`, `[`, `{`,
ASCII quotes, opening curly quotes, or opening guillemets. Right boundaries
are whitespace, corresponding closing delimiters, or `,;!?`. A final period
is allowed only before whitespace, a closing delimiter, or the span end.
An opening delimiter cannot also terminate a preceding identifier. Internal
periods, path suffixes, percent escapes, other identifier punctuation, and
emoji-closing colons invalidate the whole candidate. Thus `:felix,` and
`:garden.` work, while `/:felix`, `:felix/path`, `:felix.txt`, and `:cat:` do not
produce partial candidates. Ellipses are outside this initial lexical profile.
The scanner attempts prefix matching only at possible left boundaries, avoiding
repeated prefix backtracking through long ordinary words.

`\:felix` and `ont\:Cat` yield records with `escaped=True`. Their source range
includes the backslash, while `spelling` contains the compact ID without that
escape. Downstream processing must keep these literal. Paired backslashes
leave a literal backslash next to the identifier, which is not a permitted
boundary: `\\:felix` does not become an active reference. Escapes within a
local name do not create a new identifier by stripping the slash. This function
does not itself remove escapes or render text.

The caller must obtain eligible source spans from the Markdown parser and
exclude code, math, HTML, URLs, attributes, link/image labels, destinations,
and titles. This lexer cannot identify those contexts. Applying it indiscriminately
to a whole Markdown file is not extraction. The nonzero-span test supplies an
emphasis-text range explicitly; it does not claim that parser-to-source mapping
has been implemented. Mapping through Python-Markdown transformations, bare
rendering, and analysis/render replay remain open parser work.

Validation: all 202 tests passed on Python 3.12, including 16 new tests for
candidate boundaries, colon escapes, Unicode names, repeated-text offsets,
tabs/CRLF, nonzero spans, long input, and explicit reuse of namespace/label
resolution. The isolated library check exercises the lexer without Oxie or
third-party packages. The example above executes successfully. Changed Python
files passed Python 3.9 grammar and whitespace checks; no Python 3.9 runtime
claim is made. The Markdown adapter and generator are unchanged.

Next: connect eligible parser text to original-source spans, with protected
contexts and escape provenance, before enabling bare-reference rendering.
Keep site integration and sentence assertions pending. Stop for the owner's
review and commit before beginning that next checkpoint.

## Checkpoint 7: bare-reference rendering prototype

Committed by the owner as `310d2c3`. Added the separate experimental adapter
`oxie_linked_data.python_markdown_bare.render_bare_mentions`. It uses public
Python-Markdown inline/tree processors to render bare references with an
already-collected `LabelCatalog`. It returns HTML, `BareMention` records, and
typed diagnostics. It does not integrate with `Site`, read document metadata,
expand labelled links, collect labels from documents, or emit RDF assertions.
The checkpoint 5 labelled-link adapter remains unchanged.

```python
from oxie_linked_data import LabelCatalog
from oxie_linked_data.workspace import load_workspace
from oxie_linked_data.python_markdown_bare import render_bare_mentions

workspace = load_workspace('''version: 1
language: en
prefixes:
  "": "https://example.org/entities.html#"
terms:
  ":felix":
    labels: {en: "Felix"}
''', source='workspace.yaml')
result = render_bare_mentions(
    ':felix is in :garden.', workspace.namespaces, source='garden.md',
    labels=LabelCatalog(workspace.labels), workspace_language=workspace.language,
)
assert result.html == '<p><span>Felix</span> is in <span>:garden</span>.</p>'
assert [mention.spelling for mention in result.mentions] == [':felix', ':garden']
```

The reader sees “Felix is in :garden.” The missing garden label preserves its
authored identifier, and both references keep their expanded IRIs. The result
contains mentions only. Labels from later inputs work when supplied in the
pre-collected catalogue; discovering and collecting those inputs remains a
compiler task. Every result retains the selected `LabelChoice`, including its
source IDs and ambiguity flag. An ambiguous name falls back to the identifier
with a diagnostic. Selected labels are escaped literal text: Markdown, HTML,
entity references, and other IDs within a label cannot create new markup or
semantic occurrences.

Escapes and code/math/link/image processors run before bare matching. The
early bare processor preserves underscores within identifiers; a later one
handles text exposed by emphasis. The adapter checks this processor order.
Colon escapes are enabled on a copied per-converter escape list, including in
the minimal profile. Ordinary converter instances keep their existing behavior.
URL-like text and attribute-list contents are excluded. Emoji syntax, code,
math, labelled link/image content, and opaque HTML blocks retain their normal
parser behavior. Parser-recognized Markdown inside `markdown="1"` HTML blocks
can supply eligible prose. Headings, lists, tables, blockquotes, Unicode names,
and soft line breaks are covered for mentions.

Inline raw HTML has a conservative prototype fallback. If the HTML inline
processor recognizes raw markup anywhere, conversion returns ordinary baseline
HTML for the whole document, no bare mentions, and one `raw_html` diagnostic.
This also protects emphasized text inside raw HTML tags. This limitation is
explicit; surrounding bare references are not selectively processed in that
case. Custom inline processors or other extension profiles need their own
compatibility checks. Diagnostic entries for unknown prefixes and ambiguous
labels coalesce by code and spelling; they do not identify exact file ranges.

### Source-position decision

Investigation did not find a clean public-hook route from Python-Markdown's
rewritten inline buffers to exact original-file ranges. Maintaining private
parser hooks or reconstructing ranges by text search would add fragile state
and risk incorrect positions for repeated text. Exact source mapping is therefore
deferred instead of being a prerequisite for this rendering prototype.

`BareMention.ordinal` is one-based rendered-tree order among bare mentions,
paired with the caller's source ID. Tree collection handles the different
processor execution orders correctly. It is not a stable editor anchor or a
file offset. Internal lexer offsets belong only to the current inline buffer
and are never returned as original-file coordinates. The checkpoint 6 lexer
still preserves exact offsets when explicitly given an original-source span.
This revises the earlier plan to finish full source mapping before any bare
rendering; full compiler provenance and analysis/render replay remain open.

Validation: all 218 tests passed on Python 3.12 with Markdown 3.10.3, PyMdown
11.0.1, and Pygments 2.20.0. The 16 new rendering tests also passed with
Markdown 3.6, PyMdown 10.0, and Pygments 2.17.0. They cover label rendering,
literal escapes and labels, emphasis/underscore handling, protected contexts,
inline-HTML fallback, language/ambiguity policy, repeatability, and converter
isolation. The independent-library import test includes the new adapter without
loading third-party packages. The workspace-to-rendering example above passes.
Changed Python files passed Python 3.9 grammar and whitespace checks; this is
not a Python 3.9 runtime test. Generator code and dependency bounds are unchanged.

Next: combine the labelled-link and bare-reference adapters behind one explicit
conversion boundary, then add document metadata and build-wide collection in
separate checkpoints. Keep automatic sentence assertions and site activation
pending. Stop for the owner's review and commit first.

## Checkpoint 8: combined Markdown reference adapter

Committed by the owner as `9c870bf`. Added
`oxie_linked_data.python_markdown.render_mentions`, which handles bare and
labelled references together. The earlier `render_link_mentions` and
`render_bare_mentions` entry points remain available. All three reuse the
same processor implementations, with fresh state for each conversion.

```python
from oxie_linked_data import LabelCandidate, LabelCatalog, LabelKind, NamespaceMap
from oxie_linked_data.python_markdown import render_mentions

namespaces = NamespaceMap({'': 'https://example.org/entities.html#'})
labels = LabelCatalog([LabelCandidate(
    namespaces.expand(':felix'), 'Felix', 'en', LabelKind.PREFERRED, 'workspace.yaml',
)])
result = render_mentions(
    ':felix and [the cat](:felix).', namespaces, source='garden.md',
    labels=labels, language='en',
)
assert result.html == (
    '<p><span>Felix</span> and '
    '<a href="https://example.org/entities.html#felix">the cat</a>.</p>'
)
assert [(item.ordinal, item.kind) for item in result.mentions] == [(1, 'bare'), (2, 'link')]
assert result.mentions[0].iri == result.mentions[1].iri
```

`MarkdownReferences` contains HTML, an ordered tuple of `ReferenceMention`
records, and diagnostics. Each mention has the caller's source ID, a one-based
ordinal across both reference forms, `kind` (`bare` or `link`), `spelling`, and
the expanded IRI. Bare records additionally carry their automatic `LabelChoice`;
link records have `label=None` because their explicit wording remains in the
HTML. Link `spelling` is the parser-decoded destination. Occurrence ordinals
describe semantic references in rendered-tree order, not file ranges or stable
editor anchors. Ordinary links do not consume these mention ordinals.

Existing diagnostic types are preserved: `LinkDiagnostic` retains its parsed
anchor index, while `BareDiagnostic` has a code and spelling. Link diagnostics
come first, followed by deterministically sorted bare diagnostics. Parsed
anchor indices can differ from the combined mention ordinals because they
also count ordinary links. The result keeps this distinction explicit.

Both processors operate on the same Markdown source and tree in one normal
conversion. Generated labels are never passed back through Markdown, and bare
IDs inside link labels or attributes do not create nested mentions. Reference
definitions, local wording, namespace validation, protected content, and `href`
override checks retain the earlier adapters' behavior. A missing label keeps
the authored bare ID. This adapter still requires a pre-collected catalogue;
it does not yet learn shared labels from link wording in this document.

If inline raw HTML triggers the bare-reference fallback, the adapter discards
that attempt's records, diagnostics, and substitutions. It converts the
original source again with labelled-link processing only and adds one
`raw_html` diagnostic. Thus bare IDs stay literal while valid semantic Markdown
links still resolve. Invalid explicit link destinations, changed semantic
`href` attributes, and unsupported `.predicate` markers still fail. The fallback
never parses generated HTML as input.

Combining the paths exposed an order-dependent bug in the bare prototype:
a missing default namespace could raise in an early paragraph even when
later inline HTML disabled bare processing for the entire document. Bare
namespace errors now remain pending until the fallback decision is known.
They are raised when bare processing is active and discarded with the attempt
when it is disabled. This correction also applies to `render_bare_mentions`.

Validation: all 232 tests passed on Python 3.12 with Markdown 3.10.3, PyMdown
11.0.1, and Pygments 2.20.0. All 46 Markdown adapter tests also passed with
Markdown 3.6, PyMdown 10.0, and Pygments 2.17.0. Fourteen new tests cover mixed
reference forms, ordering, protected content, literal labels, diagnostics,
fallback validation and order independence, original-source retries, and state
isolation. The independent-library check imports the combined adapter without
loading Markdown or Oxie. The code example above passes. Changed Python files
passed Python 3.9 grammar and whitespace checks; this is not a Python 3.9
runtime test. Generator code and dependency bounds are unchanged.

Next: document metadata loading and workspace inheritance, followed by
build-wide collection. Exact source ranges, automatic sentence assertions,
and integration into `Site` remain pending. Stop for the owner's review and
commit before starting the next checkpoint.

## Checkpoint 9: document metadata and workspace inheritance

Committed by the owner as `dc93483`. Added
`oxie_linked_data.metadata.load_document_metadata(text, source=..., workspace=...)`.
It reads a YAML metadata snapshot containing the capitalized `LinkedData` section
and returns immutable `DocumentMetadata`, or `None` for valid metadata without
that section. A workspace alone never opts a document in. The version must be
integer `1`; Boolean, unsupported, and missing versions fail.

The caller supplies YAML metadata, not a complete Markdown file or an already
constructed dictionary. The loader shares the workspace's node validation so
duplicate keys survive until checked. Unknown semantic fields, aliases, merge
keys, malformed types, and invalid identifiers fail with `MetadataError` carrying
the source ID, one-based line/column, and field path. Top-level keys are checked
for duplicates; unrelated top-level values are left unconstructed. Locations
are relative to the supplied YAML snapshot. Splitting frontmatter and mapping
its positions back to the original file belong to the future host adapter.

Effective namespaces start with the workspace and receive document overrides.
Changed inherited bindings produce `PrefixOverride` diagnostics with the local
declaration location and both namespace strings. Repeated identical bindings
produce no diagnostic. Already-expanded workspace terms and relation rules
retain their identities and sources. Each document receives a fresh context.

`language` is the explicit document language or workspace default;
`workspace_language` remains available for label fallback. Local `terms` use the
workspace schema and resolve in the document's effective namespace context.
`subject` binds a present `Title` into a title-tier label candidate. Titles are
plain strings with whitespace folded; Markdown-looking title text stays literal.
An unbound title contributes no label, and a subject without a title is allowed.
These declarations add no RDF facts or implicit sentence subjects.

`document.labels` contains only that document's term and bound-title candidates.
Combine it with `workspace.labels` when building the catalogue; preferred-label
conflicts are checked by `LabelCatalog`, not resolved as local overrides. The
loader does not collect labels from other documents or link wording.

```python
from oxie_linked_data import LabelCatalog
from oxie_linked_data.metadata import load_document_metadata
from oxie_linked_data.python_markdown import render_mentions
from oxie_linked_data.workspace import load_workspace

workspace = load_workspace('''version: 1
language: en
prefixes:
  "": "https://example.org/entities#"
terms:
  ":felix": {labels: {en: Felix}}
''', source='workspace.yaml')
document = load_document_metadata('''Title: the garden
LinkedData:
  version: 1
  subject: ":garden"
''', source='garden.md:metadata', workspace=workspace)
assert document is not None

result = render_mentions(
    ':felix is in :garden.', document.namespaces, source='garden.md',
    labels=LabelCatalog(workspace.labels + document.labels),
    language=document.language, workspace_language=document.workspace_language,
)
assert result.html == '<p><span>Felix</span> is in <span>the garden</span>.</p>'
assert document.sentence_mode is None
```

This example renders references; it produces no location assertion.
`sentence_triples`, when present, requires `mode: marked` or
`mode: registered_phrases`, effective language `en`, and at least one compatible
nonempty phrase mapping. Local relation entries replace whole inherited lists
by expanded predicate and declaration language; an empty list disables that
mapping locally. Inherited phrases keep their language even when the document's
display language changes. Ambiguous phrases retain every definition for later
sentence validation. Omitting the section leaves automatic modes disabled even
when workspace rules exist. **These settings record and validate author intent;
neither this loader nor the current renderer executes sentence modes yet.**

Validation: all 252 tests passed on Python 3.12. Twenty new metadata tests cover
activation, inheritance, prefix diagnostics, scope isolation, title/term labels,
catalogue conflicts, rendering, sentence settings, duplicate declarations, and
invalid YAML/types. All 145 linked-data tests also passed with Markdown 3.6,
PyMdown 10.0, Pygments 2.17.0, and PyYAML 6.0.3. The isolated import check includes
this adapter without loading PyYAML, Markdown, or Oxie. Generator code and
dependency bounds are unchanged. The example above passed, as did whitespace
and Python 3.9 grammar checks for changed Python files; this is not a Python 3.9
runtime test.

Next: build-wide collection of explicit label declarations and bound titles,
including forward definitions. Link-wording collection, sentence extraction,
frontmatter integration, and `Site` activation remain pending. Stop for owner
review and commit before the next checkpoint.

## Checkpoint 10: collect metadata labels across documents

Committed by the owner as `5807f2a`. Added
`oxie_linked_data.collection.collect_labels(documents, workspace=...)`. It gathers
workspace label declarations plus each included document's `LinkedData.terms`
and bound-title candidates into one `LabelCatalog` before rendering. The API
accepts loaded `DocumentMetadata` records and skips `None` results from documents
without `LinkedData`. The host chooses the included documents and supplies the
workspace used to load their metadata; this function performs no file discovery.

All supplied declarations are collected and preferred-label conflicts validated
before the function returns. Order does not select a winner. A label or bound
title in a later input can name an earlier reference. Candidates keep their
already-expanded IRIs, language tags, and declaration locations. Each renderer
still supplies its own effective language and workspace fallback language to
the shared catalogue.

Identical preferred labels coalesce with all their sources. Conflicting
preferred labels raise `LabelConflictError`, even in a language that no rendered
reference requests. Ambiguous titles retain the authored identifier and source
choices; the existing renderer reports an `ambiguous_label` diagnostic when
used. Explicit link wording remains as authored.

Require one metadata snapshot per document source ID. Repeated source IDs raise
`ValueError`, even when the records are identical; this prevents accidentally
combining revisions of one document. Different documents may declare identical
labels. Recollect after edits: renaming or deleting a declaration changes the
new catalogue, while an earlier catalogue remains unchanged. No generated label
or state from a previous collection becomes a new declaration.

```python
from oxie_linked_data.collection import collect_labels
from oxie_linked_data.metadata import load_document_metadata
from oxie_linked_data.python_markdown import render_mentions
from oxie_linked_data.workspace import load_workspace

workspace = load_workspace('''version: 1
language: en
prefixes:
  "": "https://example.org/entities#"
''', source='workspace.yaml')
early = load_document_metadata(
    'LinkedData: {version: 1}', source='early.md:metadata', workspace=workspace,
)
later = load_document_metadata('''Title: Felix
LinkedData:
  version: 1
  subject: ":felix"
''', source='later.md:metadata', workspace=workspace)

catalog = collect_labels([early, later], workspace=workspace)
assert early is not None
result = render_mentions(
    ':felix is here.', early.namespaces, source='early.md', labels=catalog,
    language=early.language, workspace_language=early.workspace_language,
)
assert result.html == '<p><span>Felix</span> is here.</p>'
assert result.mentions[0].label.sources == ('later.md:metadata:1:8',)
```

This checkpoint collects explicit metadata only. Eligible wording from Markdown
links and explicitly asserted RDF labels still require their own collectors.
Sentence extraction, frontmatter splitting, and automatic `Site` integration
remain pending. Calling the collector does not activate rendering
for ordinary documents or emit RDF statements.

Validation: all 265 tests passed on Python 3.12. Thirteen new collection tests
cover forward definitions, input order, coalescing and conflicts, title ambiguity,
namespace identity, per-document languages, omitted and unopted documents,
rebuilds, one-shot input iterators, duplicate sources, and input types. All 158
linked-data tests also passed with Markdown 3.6, PyMdown 10.0, Pygments 2.17.0,
and PyYAML 6.0.3. The isolated-library test imports and calls the collector
without Oxie, PyYAML, or Markdown. Generator code and dependency bounds are
unchanged. The example above and whitespace checks passed. Changed Python files
passed Python 3.9 grammar checks; this is not a Python 3.9 runtime test.

Next: collect eligible visible text from labelled semantic Markdown links,
retaining the existing exclusions and literal generated-label behavior. Stop
for owner review and commit before that checkpoint.

## Checkpoint 11: collect labels from authored Markdown links

Committed by the owner as `ec0a6cb`. Added
`oxie_linked_data.python_markdown_labels.collect_link_labels`, a separate analysis
pass over original Markdown body text. It reuses the link resolver and returns
immutable `MarkdownLinkLabels` containing candidate labels and diagnostics.
`collect_labels` now accepts optional `occurrence_labels`; previous calls retain
their behavior. Only `LabelCandidate` records at the `OCCURRENCE` tier are accepted
through that argument. The host supplies candidates from included, opted-in
documents; the collector does not discover files or verify their inclusion.

Eligible link content is nonempty plain text or simple emphasis. Character
references decode once, and visible whitespace folds. Candidate identity is the
resolved link IRI; language is the supplied effective document language, or `und`.
Each source is `SOURCE:link:N`, where N is the parsed-link ordinal including
ordinary anchors. This is conversion provenance, not an original-file position.
Link titles and attributes do not name entities. Bare references never supply
candidates, and the analysis pass performs no automatic label substitution.

Blockquotes, code, images, hard breaks, and richer inline elements are excluded
from learning. Ordinary links and `.ordinary` markers contribute no candidates.
Unknown unmarked prefixes retain their existing link diagnostics. Invalid
explicit IDs, changed semantic destinations, conflicting roles, and `.predicate`
markers still fail. Skipping a label does not bypass semantic-link validation.

Raw inline HTML or a Markdown-enabled HTML block conservatively disables label
learning for the entire document and adds one `raw_html` diagnostic. This avoids
learning text from HTML contexts whose original ancestry is lost by the parser.
Opaque HTML/code blocks are inert and permit eligible Markdown elsewhere in the
document. Explicit metadata labels remain available through their own loader.

The adapter uses public processor registration and match results. It captures
only character-reference placeholders for decoding and rejects unresolved
placeholders. It neither reparses generated HTML nor inspects the parser's
private HTML stash. Minimal Markdown and the Oxie extension profile share the
combined renderer's colon-escape rule. Unsupported replacements of the HTML,
entity, or Markdown-in-HTML processors raise rather than guess compatibility.

```python
from oxie_linked_data import NamespaceMap
from oxie_linked_data.collection import collect_labels
from oxie_linked_data.python_markdown import render_mentions
from oxie_linked_data.python_markdown_labels import collect_link_labels

namespaces = NamespaceMap({'': 'https://example.org/#'})
learned = collect_link_labels(
    '[**Felix**](:felix)', namespaces, source='later.md', language='en',
)
catalog = collect_labels(occurrence_labels=learned.labels)
result = render_mentions(
    ':felix is in :garden.', namespaces, source='earlier.md', labels=catalog, language='en',
)
assert result.html == '<p><span>Felix</span> is in <span>:garden</span>.</p>'
assert result.mentions[0].label.sources == ('later.md:link:1',)
```

The example learns a display name and renders two references; it produces no
location triple. A host using document metadata should first load all included
snapshots, analyze eligible bodies with their own contexts, build one catalogue
from metadata and occurrence candidates, then render with that catalogue.

Validation: 109 new tests; all 374 repository tests pass in both current and
older dependency environments. Eight selected injected faults were caught in
disposable package copies. The expanded matrix found and fixed a minimal-profile
colon-escape mismatch between learning and rendering. See the
[verification report](LINKED_DATA_VERIFICATION.md) for the exact environments,
test categories, reproduction commands, findings, and remaining limitations.

Next: a document compilation entry point to coordinate metadata, body analysis,
catalogue validation, and rendering from the same snapshots. Sentence-to-triple
validation, RDF export, source-range mapping, and `Site` integration remain
pending. Stop for owner review and commit before another implementation step.

## Checkpoint 12: compile reference documents from snapshots

Committed by the owner as `6cd44ba`. Added
`oxie_linked_data.compiler.compile_references`, using the existing metadata,
label-collection, and rendering adapters. Its name deliberately limits this
entry point to reference compilation; the proposed full `compile_documents`
interface with assertions and graph exports remains future work.

`DocumentInput(source, body, metadata=None)` is an immutable snapshot. The host
reads files, splits any header from the body, chooses the included documents,
and loads the optional workspace. `metadata` is raw YAML text, preserving
duplicate keys for validation. `None` selects ordinary Markdown without YAML
parsing. A supplied valid header without `LinkedData` also remains ordinary.
Supplied YAML retains the metadata loader's strict validation rules; this is
not a replacement for legacy frontmatter discovery.

The compiler snapshots the inputs and settings, rejects duplicate source IDs,
loads all headers, and checks unsupported sentence modes before analyzing any
body. It then collects eligible link names only from opted-in documents, builds
one catalogue from workspace/metadata/occurrence labels, and renders the batch.
Output order follows input order; catalogue choices do not depend on that order.
No source files are discovered, read, written, or published by this function.

`ReferenceCompilation` contains `documents` and `catalog`. Each immutable
`CompiledDocument` holds its source ID, optional resolved metadata, HTML fragment,
reference mentions, and typed diagnostics. Mentions come only from rendering,
so the analysis pass adds no duplicate occurrences. Identical link diagnostics
from both passes coalesce; different learning/rendering fallback diagnostics
remain visible. Metadata locations use `SOURCE:metadata:line:column`; body
occurrence ordinals remain conversion-local rather than original-file ranges.

Ordinary documents use exactly the requested Markdown profile and contribute
no names or mentions. Opted-in bodies omit the standard `meta` extension because
their YAML headers are supplied separately. This prevents an initial
`animal:felix` or `Note: [Felix](:felix)` from being swallowed as another header.
The supported standard spellings are `meta`, `markdown.extensions.meta`, and
`markdown.extensions.meta:MetaExtension`. Other profile settings remain in use.
Custom extensions that reintroduce metadata parsing need separate compatibility
work; the two verified profiles are minimal Markdown and Oxie's defaults.

Extensions must be string names, so each conversion constructs fresh instances.
Nested extension configuration is copied at the batch boundary and before each
analysis/render call. Every pass uses the original body snapshot. Raw-HTML
fallbacks retain the earlier adapters' conservative behavior and diagnostics.

```python
from oxie_linked_data.compiler import DocumentInput, compile_references
from oxie_linked_data.workspace import load_workspace

workspace = load_workspace('''version: 1
language: en
prefixes: {"": "https://example.org/#"}
''', source='workspace.yaml')
batch = compile_references([
    DocumentInput('early.md', ':felix is here.', 'LinkedData: {version: 1}'),
    DocumentInput('later.md', '[Felix](:felix)', 'LinkedData: {version: 1}'),
    DocumentInput('ordinary.md', ':felix'),
], workspace=workspace)

assert batch.documents[0].html == '<p><span>Felix</span> is here.</p>'
assert batch.documents[0].mentions[0].label.sources == ('later.md:link:1',)
assert batch.documents[2].html == '<p>:felix</p>'
assert batch.documents[2].mentions == ()
```

Metadata, explicit-link, and preferred-label errors stop before final rendering.
Bare-identifier errors can still occur during rendering; any exception prevents
a partial batch from being returned. The caller receives either a complete
result or an error, and publication remains the host's responsibility.

Enabled `marked` or `registered_phrases` modes raise `CompilationError` until
sentence extraction exists. `.predicate` markers retain their existing explicit
unsupported-syntax error. This is not a full validator for unimplemented RDFa
annotations or `oxie-rdf` fences; those are outside this reference dialect.

Validation: 71 new compiler tests; all 445 repository tests pass in both current
and older dependency environments. Seven targeted injected faults were caught
in temporary package copies. The independent-library check imports the compiler
and compiles an empty batch without loading Oxie, Markdown, or PyYAML. See the
[updated verification report](LINKED_DATA_VERIFICATION.md#checkpoint-12-reference-compilation)
for categories, the metadata/body regression, reproduction commands, and limits.

Next: the first controlled sentence-to-triple path, beginning with statement
records and strict subject/predicate/object validation. Source-file integration,
RDF export, and `Site` activation remain pending. Stop for owner review and
commit before the next implementation step.

## Checkpoint 13: explicit IRI triples and assertion occurrences

Committed by the owner as `a30d5f5`. Added the independent
`oxie_linked_data.statements` module. `IriTriple(subject, predicate, object)`
validates three expanded HTTP(S) identifiers. `resolve_iri_triple` accepts
compact names or full identifiers with an explicit `NamespaceMap`, resolves
each role, and returns the same validated record. All three roles are required.
`StatementError.field` identifies the invalid role or provenance field.

The model uses exact expanded strings for identity. It does not select predicates
from display labels, infer a property from two mentions, normalize IRIs, or
interpret Turtle's `a` shorthand. Literals and blank nodes are explicitly outside
this initial IRI-only subset, rather than being stored ambiguously as strings.

`AssertionOccurrence(triple, source, ordinal, rule_sources=())` records each
assertion event separately. Identical triples compare equal while distinct
document/ordinal occurrences retain their provenance. Optional declaration
source IDs are an immutable, sorted, deduplicated tuple. The source and ordinal
are supplied by the caller; no original-file ranges or sentence validation are
claimed at this boundary.

```python
from oxie_linked_data import NamespaceMap
from oxie_linked_data.statements import AssertionOccurrence, resolve_iri_triple

namespaces = NamespaceMap({
    '': 'https://example.org/entities#',
    'ont': 'https://example.org/vocab#',
})
triple = resolve_iri_triple(':felix', 'ont:locatedIn', ':garden',
                           namespaces=namespaces)
assert triple.subject == 'https://example.org/entities#felix'
assert triple.predicate == 'https://example.org/vocab#locatedIn'
assert triple.object == 'https://example.org/entities#garden'

first = AssertionOccurrence(triple, 'cat.md', 1)
second = AssertionOccurrence(triple, 'other.md', 1)
assert first != second
assert first.triple == second.triple
```

Validation: 38 new tests, including invalid-input matrices across all roles;
all 483 repository tests pass in both dependency environments. Seven selected
faults were caught in disposable package copies. Isolated construction without
third-party imports, Python 3.9 grammar, and whitespace checks pass. Runtime
testing used Python 3.12. See the
[verification report](LINKED_DATA_VERIFICATION.md#checkpoint-13-explicit-iri-statements)
for evidence and reproduction commands.

Next: validate complete controlled sentence shapes, then connect their explicit
or registered predicates to these records. Fragment matching, negation, extra
clauses, and ambiguous phrases must not emit assertions. The reference compiler
continues to reject enabled sentence modes. General RDF terms, RDFa/Turtle
adapters, source mapping, export, and host integration remain later work. Stop
here for the owner's review and commit before the next checkpoint.

## Checkpoint 14: complete controlled sentence matching

Committed by the owner as `c46e9cf`. Added `oxie_linked_data.sentences` with a
pure `match_sentence` entry point. It consumes an entire supplied inline
sequence, checks its controlled grammar, and returns a `SentenceResult` with
an assertion or an authoring diagnostic. Invalid explicit markers and ambiguous
used mappings raise `SentenceError` with source/ordinal information.

The adapter-facing inputs are plain text, resolved `SentenceReference` records
with `entity` or `predicate` roles, and `UnsupportedInline` barriers. Adjacent
plain-text fragments are combined without losing characters. No matching
substring is searched for: the sequence must contain exactly the required
slots and whitespace, followed immediately by an external terminal period.
Outer whitespace is allowed. Blank lines, structural separators, extra clauses,
multiple sentences, and protected inline nodes cannot be discarded to fit.

Both active modes support an explicitly marked predicate. Unmarked phrasing
requires `registered_phrases`; its mapping must be unique. Marked wording must
be registered for the selected property. Source IDs from the chosen declaration
flow into `AssertionOccurrence.rule_sources`. The matcher accepts only `en`
and requires a nonempty compatible registry, matching metadata validation.

```python
from oxie_linked_data import NamespaceMap, RelationDefinition, RelationRegistry
from oxie_linked_data.sentences import SentenceReference, match_sentence

namespaces = NamespaceMap({
    '': 'https://example.org/entities#',
    'ont': 'https://example.org/vocab#',
})
relations = RelationRegistry([
    RelationDefinition(namespaces.expand('ont:locatedIn'), 'en', ('is in',),
                       'workspace.yaml:8:3'),
])
parts = [
    SentenceReference(namespaces.expand(':felix'), ':felix'),
    ' is in ',
    SentenceReference(namespaces.expand(':garden'), ':garden'),
    '.',
]
result = match_sentence(parts, mode='registered_phrases', language='en',
                        relations=relations, context='paragraph',
                        source='cat.md', ordinal=1)
assert result.assertion.triple.predicate == 'https://example.org/vocab#locatedIn'
assert result.assertion.rule_sources == ('workspace.yaml:8:3',)
assert match_sentence(parts, mode='marked', language='en', relations=relations,
                      context='paragraph', source='cat.md', ordinal=1).assertion is None
```

This example constructs parser inputs manually; raw Markdown is not parsed by
the matcher. Container context is explicit: only paragraphs and list items are
eligible. Other supported contexts return no automatic assertion, or error if
marked. A future adapter must preserve quote ancestry, protected nodes, hard
breaks, ordinary links, and complete candidate scope. It must not flatten them
into eligible text or pass generated labels back into matching.

The initial entity-text alphabet permits Unicode letters/marks/numbers, soft
whitespace, underscores, hyphens, colons, and straight/right-curly apostrophes.
Other punctuation, including abbreviations and decimal points, is unsupported
inside slots. This does not establish nominal grammar or factual truth. An
unsupported authored label prevents automatic matching; automatic display-label
fallback is a separate future rendering concern.

Validation: 47 new tests; all 530 repository tests pass in both dependency
environments. Ten selected faults were caught in disposable copies. Isolated
matching, Python 3.9 grammar, whitespace, and the documented example pass.
Runtime tests used Python 3.12. See the
[verification report](LINKED_DATA_VERIFICATION.md#checkpoint-14-controlled-sentence-matching).

Next: a Markdown adapter that projects original content into these inputs with
complete scope and protected-node/context information. Paragraph segmentation,
safe label substitution, RDFa annotations/output, source ranges, graph export,
and host activation remain later work. `compile_references` continues to reject
enabled sentence modes. Stop here for owner review and commit.

## Checkpoint 15: project Markdown into sentence inputs

Committed by the owner as `895d4ca`. Added
`oxie_linked_data.python_markdown_sentences.project_sentence_inputs`. It parses
an original body snapshot and returns immutable containers with text,
`SentenceReference` roles, and `UnsupportedInline` barriers. It reuses namespace,
link, and bare-reference resolution. A private opt-in permits predicate links
only for this adapter; existing public rendering APIs retain their behavior.

Container boundaries and contexts survive projection. Tight/loose/nested list
items remain separate, with blockquote ancestry taking precedence. Headings
and table cells retain excluded contexts. Ordinary links, rich inline content,
hard breaks, and unsupported container ancestry block controlled matching.
Link labels permit plain text and simple emphasis. Outer emphasis is protected.
Character references decode once; escaped identifiers and decoded entity text
are not rescanned to create roles. Bare references use authored spellings even
if their internal rendering text changes.

This example now starts with real Markdown and reaches validated triples using
the separate projection and matching APIs:

```python
from oxie_linked_data import NamespaceMap, RelationDefinition, RelationRegistry
from oxie_linked_data.python_markdown_sentences import project_sentence_inputs
from oxie_linked_data.sentences import match_sentence
from oxie_linked_data.statements import IriTriple

namespaces = NamespaceMap({
    '': 'https://example.org/entities#',
    'ont': 'https://example.org/vocab#',
})
relations = RelationRegistry([
    RelationDefinition(namespaces.expand('ont:locatedIn'), 'en', ('is in',),
                       'workspace.yaml:8:3'),
])
for body in (':felix is in :garden.',
             '[Felix](:felix) [is in](ont:locatedIn){.predicate} :garden.'):
    projected = project_sentence_inputs(body, namespaces, source='cat.md')
    assert len(projected.containers) == 1
    container = projected.containers[0]
    result = match_sentence(container.parts, mode='registered_phrases', language='en',
                            relations=relations, context=container.context,
                            source=container.source, ordinal=1)
    assert result.assertion.triple == IriTriple(
        namespaces.expand(':felix'), namespaces.expand('ont:locatedIn'),
        namespaces.expand(':garden'))
```

This example deliberately supplies one sentence per container. A projected
paragraph may contain several sentences; it is not segmented automatically.
Container ordinals are conversion-local identifiers, not sentence numbers or
original-file offsets. No HTML, graph export, or file publication is returned.

Raw inline or block HTML disables projection for the document and produces a
diagnostic. A parsed predicate marker in such a document raises an error.
Fenced code examples remain protected without disabling independent paragraphs.
Unsupported rich predicate labels and markers hidden inside unsupported wrappers
raise errors. Attribute processing records role declarations before assignment
can erase a `.predicate` marker or hide a conflict. RDFa attributes on parsed
nodes are reserved for a future statement adapter, including `rel` on ordinary
links. Annotation-looking literal text that the parser does not recognize as
markup remains prose and cannot create a predicate.

The API receives body text, so standard `meta` extension aliases are omitted.
Extension names create fresh instances; nested configurations are copied.
Current verification covers minimal Markdown and Oxie's default profile;
arbitrary custom extensions require separate compatibility work.

Validation: 59 new adapter tests; all 589 repository tests pass in both current
and older dependency environments. Eleven selected injected faults were caught.
Independent import, Python 3.9 grammar, whitespace, and the documented example
pass. Runtime testing used Python 3.12. See the
[verification report](LINKED_DATA_VERIFICATION.md#checkpoint-15-markdown-sentence-inputs).

Next: prototype conservative sentence segmentation inside these containers,
with explicit handling of ambiguous boundaries and protected content. The
reference compiler continues to reject sentence modes until document-level
assertion orchestration and rendering are ready. Safe display substitution,
source mapping, RDFa annotations/output, general RDF terms, export, and host
activation remain separate steps. Stop here for owner review and commit.

## Checkpoint 16: conservative sentence segmentation

Committed by the owner as `f206fb1`. Added the independent
`oxie_linked_data.segmentation.segment_sentences` function with the explicit
`controlled-reference-periods-v1` profile. It partitions one projected container
at external ASCII periods immediately following entity references. A boundary
requires following whitespace or end-of-input. Reference labels remain atomic
but must pass the existing single-slot character policy; punctuation inside an
IRI has no bearing on boundaries.

Each immutable `SentenceSegment` has its original parts and half-open `start`
and `end` coordinates. `InlinePosition(part, offset)` indexes the supplied
projection and counts Python characters within its text parts. End-of-input
is `(len(parts), 0)`. These coordinates are not original Markdown offsets.
Inter-candidate whitespace belongs to the next candidate, trailing whitespace
to the last. Text and reference identities are preserved without normalization.

The function returns a complete tuple only after validating all input.
`SegmentationError.position` identifies the rejected boundary, reference, or
start of an unsafe text run. There is no partial result. Protected nodes,
unsafe labels, structural separators, unsupported punctuation, and incomplete
tails stop segmentation. The profile does not split ordinary word periods;
`Hello. :felix is in :garden.` therefore needs a broader future profile.

```python
from oxie_linked_data import NamespaceMap, RelationDefinition, RelationRegistry
from oxie_linked_data.python_markdown_sentences import project_sentence_inputs
from oxie_linked_data.segmentation import segment_sentences
from oxie_linked_data.sentences import match_sentence
from oxie_linked_data.statements import IriTriple

namespaces = NamespaceMap({'': 'https://example.org/#', 'ont': 'https://example.org/vocab#'})
relations = RelationRegistry([
    RelationDefinition(namespaces.expand('ont:locatedIn'), 'en', ('is in',), 'workspace.yaml:8:3'),
])
body = (':felix is in :garden. '
        '[Bob](:bob) [is in](ont:locatedIn){.predicate} :shed.')
projection = project_sentence_inputs(body, namespaces, source='cats.md')
assert len(projection.containers) == 1
segments = [(container, item) for container in projection.containers
            for item in segment_sentences(container.parts, language='en')]
results = [match_sentence(item.parts, mode='registered_phrases', language='en',
                          relations=relations, context=container.context,
                          source=container.source, ordinal=ordinal)
           for ordinal, (container, item) in enumerate(segments, 1)]
assertions = tuple(result.assertion for result in results if result.assertion is not None)
assert [item.triple for item in assertions] == [
    IriTriple(namespaces.expand(':felix'), namespaces.expand('ont:locatedIn'),
              namespaces.expand(':garden')),
    IriTriple(namespaces.expand(':bob'), namespaces.expand('ont:locatedIn'),
              namespaces.expand(':shed')),
]
assert [item.ordinal for item in assertions] == [1, 2]
```

This example preserves each container's context and assigns document-wide
candidate ordinals. Segmentation supplies boundaries, not grammar, predicates,
activation, or truth. Qualifiers and unsupported relation wording remain in
their candidates for the matcher to reject. Roles are never carried across
candidate or container boundaries. Boundary failures raise directly; the future
document analyzer must retain errors for explicit markers and can turn unmarked
refusals into authoring diagnostics with ordinary mentions.

Validation: 47 new tests; all 636 repository tests pass in both dependency
environments. Range reconstruction passes every single text cut in a fixture
and 100 deterministic randomized chunkings. Nine selected faults were detected
in disposable copies. Independent operation, Python 3.9 grammar, whitespace,
and the documented example pass; runtime testing used Python 3.12. See the
[verification report](LINKED_DATA_VERIFICATION.md#checkpoint-16-conservative-sentence-segmentation).

Next: statement-analysis orchestration with document-wide provenance and an
explicit distinction between marked errors and unmarked diagnostics. Broader
mixed-prose segmentation, original-file mapping, safe display substitution,
RDFa annotations/output, general RDF terms, exports, and site activation remain
later steps. `compile_references` still rejects sentence modes. Stop here for
owner review and commit.

## Checkpoint 17: document statement analysis

Committed by the owner as `dfdda3b`. Added the independent
`oxie_linked_data.analysis.analyze_statements` entry point. It accepts the
existing `DocumentInput` snapshot (source ID, original Markdown body, raw YAML
header), an optional loaded workspace, and named Markdown extensions/configs.
It loads metadata once, projects the original body once, and composes the
existing segmenter and matcher while preserving each container's context.
Nested extension settings are captured before metadata loading.

```python
from oxie_linked_data.analysis import StatementDiagnostic, analyze_statements
from oxie_linked_data.compiler import DocumentInput
from oxie_linked_data.statements import IriTriple
from oxie_linked_data.workspace import load_workspace

workspace = load_workspace('''version: 1
language: en
prefixes: {"": "https://example.org/#", ont: "https://example.org/vocab#"}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in, is located in]}
''', source='workspace.yaml')
header = 'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}'
body = (':felix is in :garden. :bob is not in :shed.\n\n'
        ':bob [is in](ont:locatedIn){.predicate} :shed.\n\n'
        'Hello. :felix is in :garden.')
result = analyze_statements(DocumentInput('cats.md', body, header), workspace=workspace)
assert [item.triple for item in result.assertions] == [
    IriTriple('https://example.org/#felix', 'https://example.org/vocab#locatedIn',
              'https://example.org/#garden'),
    IriTriple('https://example.org/#bob', 'https://example.org/vocab#locatedIn',
              'https://example.org/#shed'),
]
assert [item.ordinal for item in result.assertions] == [1, 3]
assert result.candidates[1].assertion is None
assert [(item.code, item.container_ordinal, item.candidate_ordinal)
        for item in result.diagnostics if isinstance(item, StatementDiagnostic)] == [
    ('unmatched_sentence', 1, 2),
    ('unsupported_boundary', 3, None),
]
assert result.assertions[0].rule_sources == (workspace.relations[0].source,)
```

`StatementAnalysis` retains metadata, the original projection, immutable
`AnalyzedCandidate` records, diagnostics, and the segmentation profile version.
Its `assertions` property returns accepted occurrences in document order;
repeated identical facts remain separate occurrences. Each analyzed candidate
has a document-wide ordinal, a container ordinal, and its `SentenceSegment`
with projection-local half-open coordinates. Rejected segmented candidates
still consume an ordinal. Skipped or unsegmentable containers do not. These
are analysis coordinates, not file line numbers or durable cross-edit IDs.

Activation and refusal rules:

- No `LinkedData` opt-in: return an empty analysis without parsing Markdown.
  A workspace alone never activates a document.
- Reference-only opt-in: project and validate explicit markup, but assert
  nothing. A parsed predicate marker without a sentence mode is an error.
- Only paragraphs and list runs are eligible; explicit markers in excluded
  contexts are errors. Unmarked excluded contexts remain unasserted.
- In `marked` mode, skip containers without a predicate marker. In
  `registered_phrases` mode, unmarked containers need at least two projected
  references to enter segmentation. Ordinary prose and single references do
  not generate boundary noise.
- Unsupported unmarked boundaries yield `unsupported_boundary` diagnostics
  and no candidates from that container. A supported boundary with unmatched
  wording yields an unasserted candidate and `unmatched_sentence` diagnostic.
  Other containers can still be analyzed.
- A marked boundary/wording failure or a used ambiguous phrase raises
  `StatementAnalysisError`; no partial document result is returned. Its source,
  container, position, optional candidate ordinal, and chained original error
  retain review context, including every conflicting relation declaration.

Metadata and projection errors retain their original error types. Prefix,
link, bare-reference, and projection diagnostics are retained alongside scoped
statement diagnostics. The projection is not a complete mention catalogue or
renderable document. Raw HTML still disables projection; parsed RDFa attributes
are still unsupported. Display labels never supply missing semantic roles.

Validation: 49 new tests; all 685 repository tests pass in both dependency
environments. Ten selected faults were detected in disposable copies. Isolated
import and ordinary-document analysis need no Oxie or third-party imports.
Python 3.9 grammar, whitespace, and this runnable example pass; runtime tests
use Python 3.12. See the
[verification report](LINKED_DATA_VERIFICATION.md#checkpoint-17-document-statement-analysis).

This API returns data only. It adds no HTML, graph serialization, filesystem
discovery, or build activation; `compile_references` still rejects sentence
modes. Next: safe display-label selection inside controlled entity slots,
before combining statement analysis with rendering and reference compilation.
Broader segmentation, original-file mapping, RDFa annotations/output, general
RDF terms, and site integration remain later steps. Stop here for owner review
and commit.

## Checkpoint 18: controlled sentence display labels

Committed by the owner as `fc0deda`. Added
`oxie_linked_data.sentence_labels.select_sentence_label` for parser-identified
bare entity references. This 81-line module uses the standard library and
existing core types. It accepts an expanded IRI, its original compact spelling,
the completed `LabelCatalog`, and optional document/workspace languages.
The caller owns the correspondence between spelling and IRI. Both are validated;
the fallback must be exactly one unescaped bare compact identifier.

The selector first applies the existing catalogue policy, then checks its choice
against the controlled entity-text alphabet. It returns an immutable
`SentenceLabel` containing `iri`, `spelling`, final plain `text`, original
`selection`, an optional `SentenceLabelDiagnostic`, and profile version
`controlled-entity-labels-v1`. `selection.sources` retains declaration provenance,
including declarations whose text was rejected for display. The host later
attaches document/occurrence coordinates to these diagnostics.

```python
from oxie_linked_data.analysis import analyze_statements
from oxie_linked_data.collection import collect_labels
from oxie_linked_data.compiler import DocumentInput
from oxie_linked_data.sentence_labels import select_sentence_label
from oxie_linked_data.workspace import load_workspace

workspace = load_workspace('''version: 1
language: en
prefixes: {"": "https://example.org/#", ont: "https://example.org/vocab#"}
terms:
  ":felix": {labels: {en: Felix}}
  ":garden": {labels: {en: "Garden No. 2"}}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in]}
''', source='workspace.yaml')
header = 'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}'
analysis = analyze_statements(DocumentInput('cats.md', ':felix is in :garden.', header),
                              workspace=workspace)
catalog = collect_labels([analysis.metadata], workspace=workspace)
assertion, = analysis.assertions
# These two source tokens are known bare references in this fixed example.
subject = select_sentence_label(assertion.triple.subject, ':felix', labels=catalog, language='en')
object_label = select_sentence_label(assertion.triple.object, ':garden', labels=catalog, language='en')
assert (subject.text, object_label.text) == ('Felix', ':garden')
assert object_label.selection.text == 'Garden No. 2'
assert object_label.diagnostic.code == 'unsupported_sentence_label'
assert assertion.triple.predicate == 'https://example.org/vocab#locatedIn'
assert analysis.candidates[0].segment.parts[0].text == ':felix'
```

Missing labels retain the authored ID without a diagnostic. Ambiguous choices
retain it with `ambiguous_label`; unsupported display text retains it with
`unsupported_sentence_label`. An unsuitable choice never falls through to a
weaker label or another language. Preferred-label conflicts still fail when the
catalogue is constructed, before this selector can be called.

The profile shares the matcher's conservative alphabet: Unicode letters, marks,
numbers, soft whitespace, underscores, hyphens, colons, and straight/right-curly
apostrophes. Periods, abbreviations, emoji, other punctuation, structural breaks,
controls, and markup-like strings use the ID fallback. Text is neither trimmed
nor Unicode-normalized. This profile does not prove noun-phrase grammar or
semantic accuracy: a phrase-looking label can pass its alphabet check, but it
remains opaque display text. No label is recursively expanded or fed into
sentence matching. This is not an HTML sanitizer; eventual rendering must
escape plain text for its destination and keep it atomic.

Only known bare entity slots use this selector. Authored link wording and
predicate phrases retain their original nodes. At this checkpoint the `SentenceReference`
projection cannot distinguish `:felix` from `[:felix](:felix)` by text alone.
Do not guess origin using a colon prefix or spelling equality. Integration must
first preserve reference kind and authored spelling through projection, then
apply automatic selection to bare entities while retaining explicit links.
No automatic substitution has been added to the analyzer or existing renderers.

Validation: 41 new tests cover selection precedence, supported/refused label
matrices, forward titles and link labels, namespace overrides, catalogue rebuilds,
source semantics, and isolated operation. The full results and selected fault
checks are recorded in the
[verification report](LINKED_DATA_VERIFICATION.md#checkpoint-18-controlled-sentence-display-labels).
Next: preserve reference origin for rendering, before integrating sentence
display, RDFa output, or the site generator. Stop for owner review and commit.

## Checkpoint 19: reference origin through sentence analysis

Committed by the owner as `2c50302`. Added immutable `ReferenceOrigin(kind,
spelling)` records and an optional `SentenceReference.origin` field. The Markdown
projection sets origin from its parser records; it never guesses using visible
wording. This preserves the distinction between `:felix` and `[:felix](:felix)`
even though their expanded IRI, visible text, and entity role are identical.

| Origin | Spelling | Automatic sentence label |
|---|---|---|
| `bare` | Exact unescaped compact token | Eligible for selection |
| `link` | Parser-decoded link destination | Keep authored content |
| `None` | No parser provenance supplied | Keep supplied content |

Origin and semantic role are separate. Both entity links and marked predicates
have `link` origin. Bare origins require one complete unescaped compact ID;
their references must have entity role and unchanged token text. Link spelling
is independent of visible wording and retains compact aliases or expanded IRIs
as supplied by the link resolver. Reference-style links retain their resolved
destination, not their definition key. Character references may already be
decoded: this is not an original Markdown slice or a source offset.

Existing two/three-argument `SentenceReference` construction remains valid with
`origin=None`. Full reference equality/hash now includes origin, so supplied
references with unknown origin differ from projected ones. Matching still uses
the same authored text, roles, IRIs, and grammar; origins do not change triples.
Segmentation and document analysis retain the same reference/origin objects.

`select_reference_label(reference, labels=..., language=...,
workspace_language=...)` adds a guarded route to checkpoint 18 selection. Only
confirmed bare entities receive a `SentenceLabel`. Links and unknown-origin
references return `None`, meaning retain authored content; they do not consult
the catalogue or use language settings. This helper does not make an excluded
context or rejected sentence eligible for assertions.

```python
from oxie_linked_data.analysis import analyze_statements
from oxie_linked_data.collection import collect_labels
from oxie_linked_data.compiler import DocumentInput
from oxie_linked_data.sentence_labels import select_reference_label
from oxie_linked_data.sentences import SentenceReference
from oxie_linked_data.workspace import load_workspace

workspace = load_workspace('''version: 1
language: en
prefixes: {"": "https://example.org/#", ont: "https://example.org/vocab#"}
terms:
  ":felix": {labels: {en: Felix}}
  ":garden": {labels: {en: "the garden"}}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in]}
''', source='workspace.yaml')
header = 'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}'
body = ':felix is in [:garden](:garden). [:felix](:felix) is in :garden.'
result = analyze_statements(DocumentInput('cats.md', body, header), workspace=workspace)
catalog = collect_labels([result.metadata], workspace=workspace)
refs = [part for candidate in result.candidates for part in candidate.segment.parts
        if isinstance(part, SentenceReference)]
choices = [select_reference_label(ref, labels=catalog, language='en') for ref in refs]
assert [ref.origin.kind for ref in refs] == ['bare', 'link', 'link', 'bare']
assert [choice.text if choice is not None else None for choice in choices] == [
    'Felix', None, None, 'the garden',
]
assert [ref.text for ref in refs] == [':felix', ':garden', ':felix', ':garden']
assert len(result.assertions) == 2
assert result.assertions[0].triple == result.assertions[1].triple
```

No projection text is replaced here. The `None` results deliberately carry no
replacement string for authored links: preserving their emphasis, attributes,
and other eligible original nodes belongs to the renderer. The projection still
does not contain a complete renderable AST or original-file ranges. Unknown,
ordinary, escaped, encoded bare-lookalike, or protected content does not acquire
semantic origin records. Existing raw HTML fallback still discards the projection.

Validation: 41 new tests plus the updated existing projection expectation.
The [verification report](LINKED_DATA_VERIFICATION.md#checkpoint-19-reference-origin-through-sentence-analysis)
records full-suite and selected fault-check results. Tests cover identical
wording, reference-style links, aliases, entity decoding, origin validation,
unchanged triple matching, forward labels, and isolation without third-party
imports. Next: an isolated sentence-rendering prototype that retains original
Markdown nodes and applies approved bare-label choices. Site activation stays
disabled. Stop for owner review and commit.

## Checkpoint 20: isolated statement rendering

Ready for owner review and commit. Added
`oxie_linked_data.rendering.render_statements(document, workspace=...,
labels=..., extensions=..., extension_configs=...)`. It returns a frozen
`RenderedStatements` containing HTML, the unchanged `StatementAnalysis`, and
`RenderedSentenceLabel` records for applied choices. Convenience properties
expose assertion occurrences and combined analysis/display diagnostics.

Supported semantic bodies are parsed once. A private projection hook retains
the original reference nodes and runs complete document analysis before applying
any labels. Only bare references belonging to accepted assertions receive
controlled label choices. Each node is tracked by reference object identity,
so repeated value-equal references remain distinct occurrences. Selection edits
only that bare span's text. Authored link wording, emphasis, attributes, predicate
wording, and other Markdown structure remain on the original parsed tree.
Semantic link destinations still expand to their resolved IRIs.

```python
from oxie_linked_data.compiler import DocumentInput
from oxie_linked_data.rendering import render_statements
from oxie_linked_data.workspace import load_workspace

workspace = load_workspace('''version: 1
language: en
prefixes: {"": "https://example.org/#", ont: "https://example.org/vocab#"}
terms:
  ":felix": {labels: {en: Felix}}
  ":garden": {labels: {en: "the garden"}}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in]}
''', source='workspace.yaml')
header = 'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}'
body = ':felix is in [**the garden**](:garden).'
result = render_statements(DocumentInput('cats.md', body, header), workspace=workspace)
assert result.html == (
    '<p><span>Felix</span> is in '
    '<a href="https://example.org/#garden"><strong>the garden</strong></a>.</p>'
)
assert result.assertions[0].triple.subject == 'https://example.org/#felix'
assert result.assertions[0].triple.predicate == 'https://example.org/vocab#locatedIn'
assert result.assertions[0].triple.object == 'https://example.org/#garden'
assert result.labels[0].label.text == 'Felix'
assert result.analysis.candidates[0].segment.parts[0].text == ':felix'
assert result.diagnostics == ()
```

Without a supplied catalogue, labels come from the workspace and this document's
metadata. The renderer does not learn labels from the body or generated output.
Pass a completed `LabelCatalog` for forward titles and authored-link labels from
other included documents. A supplied catalogue is authoritative rather than
implicitly merged; the caller must build it from the complete intended input
set. Local metadata/workspace preferred-label conflicts are still checked before
body conversion, even when a catalogue is supplied.

Each applied choice retains its container ordinal, document-wide candidate
ordinal, projection-local `InlinePosition`, and original `SentenceLabel` with
declaration sources. Missing labels keep the ID without a diagnostic. Unsupported
or ambiguous labels keep it with a scoped display diagnostic. `result.diagnostics`
lists analysis diagnostics first, then display diagnostics in application order;
`result.analysis.diagnostics` remains unchanged. These are projection coordinates,
not original-file positions.

The analysis logic and configuration/metadata preparation are shared with the
existing public analyzer through private helpers. The public projection function
still returns only immutable inputs. No live tree nodes escape the conversion.
Generated text is escaped as plain text and stays atomic; it is never reparsed
as Markdown, learned as a label, or fed back into sentence matching. A fatal
error anywhere in the body prevents display selection and returns no HTML.

Ordinary documents use baseline Markdown. Raw HTML in an opted-in document keeps
the established conservative analysis fallback: no assertions or substitutions.
The renderer discards the first pass's HTML and reparses the original body with
only semantic link resolution. Predicate failures remain fatal. This documented
fallback uses two conversions; supported non-HTML semantic bodies use one.
Both semantic paths omit standard body `meta` parsing because their metadata
snapshot is already separate.

The current scope is intentionally limited to accepted statement slots. Bare
references in rejected sentences, quotes, headings, ordinary prose, or reference-
only documents retain identifier text in their parsed spans. Their authored
wording and markup are preserved. This function does not replace
`compile_references`, supply a complete mention catalogue, add RDFa attributes,
export a graph, or activate the generator. The full authoring contract still
needs reference-wide label integration and batch compilation.

Validation: 54 new tests exercise actual HTML, assertions, retained node structure,
identity/escaping, repeated occurrences, late failures, raw HTML fallback, label
sources, and configuration isolation. See the
[verification report](LINKED_DATA_VERIFICATION.md#checkpoint-20-isolated-statement-rendering)
for full-suite and selected fault-check evidence. Next: combine this rendering
path with reference-wide label choices and a complete batch catalogue while
preserving the statement-slot restrictions. Stop for owner review and commit.

## Intended result

Given shared namespaces, labels `Felix` and `the garden`, and a registered
`is in` relationship, an opted-in document can write:

```markdown
:felix is in :garden.
```

The reader sees “Felix is in the garden.” Phrase mode produces one location
assertion and two mention triples. Without sentence mode, it produces only
mentions. Without a Felix label, the display keeps `:felix`; the IRI and
statement roles stay unchanged. Definitions later in the build inputs work.

Support labelled Markdown links, the marked-predicate sentence, whole-sentence
RDFa annotations, and explicit Turtle data over the same semantic model.
Keep source files unchanged and structured data out of the reader's prose.

## Package boundary and future extraction

Recommendation: develop a self-contained linked-data library in this repository,
ship it with the Oxie distribution initially, and publish it independently when
another consumer or release schedule needs that independence. The syntax,
source mapping, and sentence API are still being explored; separate releases
now would add coordination before those boundaries are proven.

| Choice | Benefit | Cost at this stage |
|---|---|---|
| Separate distribution immediately | Other projects can install only the linked-data library and choose its release independently | Two sets of packaging, dependency bounds, release checks, and compatibility changes while the syntax is evolving |
| Self-contained library shipped with Oxie initially | One release process while establishing a reusable API and testing it through Oxie | Installing just the library becomes available only after extraction; the current Oxie distribution still carries its own dependencies |

Separate code ownership from distribution ownership. A Python distribution can
provide multiple import packages; these do not have to become separate PyPI
projects immediately. See the
[Python packaging terminology](https://packaging.python.org/en/latest/discussions/distribution-package-vs-import-package/).

Proposed layout, replacing the earlier plan to place all engine modules
directly inside `oxie/`:

```text
oxie/
  site.py
  content.py
  linked_data_integration.py   # Site discovery, metadata mapping, publication
oxie_linked_data/
  __init__.py                  # Small public entry point; no Oxie imports
  models.py                    # Inputs, terms, occurrences, results, diagnostics
  core.py                      # Namespaces, labels, phrases, assertion rules
  compiler.py                  # Analyse all inputs, resolve, prepare outputs
  metadata.py                  # Versioned semantic schema and YAML validation
  python_markdown.py           # Parser integration and fragment rendering
  rdf.py                       # Optional RDF parser and export adapter
```

`oxie_linked_data` is a proposed import name; no separate distribution name
has been reserved or published. Keeping it outside the `oxie` import package
also avoids importing `oxie.__init__`, which currently imports site machinery.
The core and model modules must stay usable without loading Markdown or RDF
adapters; avoid eager adapter imports from the library's `__init__`.

The dependency direction is:

```text
Oxie site code -> Oxie integration adapter -> linked-data library
                                            |-> Markdown adapter -> core
                                            |-> RDF adapter -> core
```

Enforce these rules from the first implementation:

- The library never imports `oxie`, including `Site`, `Post`, `SiteConfig`,
  template code, or SEO helpers. It must not discover sites through globals.
- Oxie selects files, reads snapshots, computes canonical document IRIs, and
  maps its capitalized frontmatter and legacy index metadata into library
  inputs. The library owns the reusable semantic schema, not Oxie's title,
  date, category, or output-directory conventions.
- Library inputs are document snapshots, semantic metadata, explicit namespace
  and language settings, and a Markdown profile. Preserve original-source
  ranges when the host strips frontmatter; do not pass a `Post` object as an
  opaque substitute for a proper input model.
- Library outputs are rendered fragments, typed semantic records or serialized
  exports, and structured diagnostics. Oxie combines them with SEO, renders
  full pages, chooses output paths, writes files, and removes stale artifacts.
- Keep YAML parsing, Python-Markdown hooks, and RDFLib imports outside the
  semantic core. Expose library-owned records at the API boundary rather than
  requiring callers to manipulate Markdown element trees or RDFLib graphs.
- Keep document format versions separate from package release versions. Retain
  `LinkedData` metadata and `oxie-rdf` syntax when extracting; package movement
  must not require authors to rewrite their documents.

Use one small entry point, provisionally `compile_documents(...)`, that handles
the complete collection/resolve/render cycle. Advanced per-stage interfaces
can remain internal while they settle. A second Markdown backend or plugin
system is not required to prove that the library is independent of Oxie.

Packaging would need an explicit change when implementation begins, because
the current `pyproject.toml` includes only `oxie`. For the flat module layout
above, the proposed declaration is:

```toml
[tool.setuptools]
packages = ["oxie", "oxie_linked_data"]
```

Keep the existing `oxie` template package-data declaration. If subpackages are
added, list them too or adopt explicitly scoped package discovery; do not
assume the existing package list includes them. Verify the built wheel in a
clean environment, not only editable imports. See
[setuptools package discovery](https://setuptools.pypa.io/en/latest/userguide/package_discovery.html).
This package-list change is included in checkpoint 1. Most modules in the
proposed layout are still future work; the initial implementation uses
`labels.py` to keep the label policy together.

Before calling the boundary ready, run the semantic and compiler tests with
the `oxie/` package unavailable. A small in-memory caller should compile two
documents, resolve a forward label, and return HTML/data without a `Site`,
templates, or filesystem writes. Add an import-boundary check and keep Oxie
integration tests separate. These are concrete extraction checks, not merely
a promise that the code is modular.

When there is a real second consumer or a need for independent releases, move
the library folder and its tests to their own project, give it its own package
metadata and dependencies, and make Oxie depend on the supported release range.
The import namespace can stay the same. Stop bundling that namespace in Oxie's
wheel so two distributions do not own the same files. Test both a clean install
and an upgrade from the bundled layout; the ownership handoff needs a migration
check. Move the library's syntax fixtures and documentation with it, and keep
site-specific configuration guidance in Oxie. Extraction should not require
rewriting the semantic engine, but still requires packaging and compatibility
work.

## Architecture and build order

Use a small compiler pipeline with a shared, read-only label catalogue:

```mermaid
flowchart TD
    A[Snapshot workspace and included Markdown] --> B[Validate metadata and resolve namespaces]
    B --> C[Parse source references, declarations, sentences, and explicit data]
    C --> D[Collect labels across all included sources]
    D --> E[Resolve display labels and validate assertions]
    E --> F[Prepare rendered fragments and RDF exports]
    F --> G[Report errors before output cleanup]
    G --> H[Render site pages and write managed exports]
```

Identify references and statements from authored source nodes, never from
substituted labels. Retain an occurrence even when its triple duplicates
another occurrence. Freeze the workspace separately from the derived catalogue;
document label declarations intentionally contribute to the latter.

Start with full recomputation on each build. Snapshot source text once and
use that snapshot for analysis and rendering. Incremental caching comes later,
after dependency invalidation has a tested contract. No database or remote
ontology fetch is needed.

Python-Markdown's public API normally converts a document all the way to HTML.
The proposed first adapter uses two conversions of the same source snapshot:
one collects semantic events, the other renders using a frozen resolution
plan. Only the first pass contributes occurrences and assertions. The render
pass checks source locators and IDs against that plan rather than extracting
facts again. Prototype this before committing to it; do not assume that a
reusable complete Markdown AST or exact source positions are provided.
See the [extension stages](https://python-markdown.github.io/extensions/api/).

## Changes by repository location

| Location | Planned change |
|---|---|
| [config.py](../oxie/config.py), `SiteConfig` | Add optional `linked_data_workspace`; define diagnostic and export options with inactive defaults |
| [content.py](../oxie/content.py), `Post.parse` | Separate loading metadata/source from rendering; determine the canonical IRI before semantic analysis |
| [site.py](../oxie/site.py), `IndexPage.parse` | Add opted-in YAML metadata while retaining the existing unfenced, lowercase/list-valued format |
| [site.py](../oxie/site.py), `Site.markdown` | Accept an optional per-document semantic adapter; preserve the current no-argument behavior |
| [site.py](../oxie/site.py), `generate_html` and `build` | Prepare all semantic documents before writing pages or cleaning output; reuse prepared results |
| Proposed `oxie/linked_data_integration.py` | Translate site inputs into library records; hand prepared fragments and exports back to the existing build |
| Proposed `oxie_linked_data/models.py`, `core.py`, `compiler.py`, and `metadata.py` | Own validated contexts, shared label resolution, assertion rules, diagnostics, and compilation without Oxie imports |
| Proposed `oxie_linked_data/python_markdown.py` | Capture source-aware tokens, links, spans, sentences, and fences; render resolved semantic nodes |
| Proposed `oxie_linked_data/rdf.py` | Adapt typed terms and occurrences to RDF parsing and deterministic exports; import optional RDF dependencies here |
| [seo.py](../oxie/seo.py) and template context | Compose semantic JSON-LD with existing SEO data, including undated pages |
| Proposed linked-data tests | Cover semantic rules, actual Markdown integration, and complete temporary-site builds |

Use the package boundary above from the first implementation; update the
distribution's package list and include an installed-wheel check in stage 1.

The current direct calls `Post.parse()`, `IndexPage.parse()`, and
`Site.generate_html()` are used by tests and may be used by consumers. Preserve
their legacy behavior for ordinary documents. For semantic documents, direct
parsing must receive a prepared build context or explain how to prepare one;
it must not silently resolve only whichever files happened to be parsed first.
`generate_html()` should prepare a context when none is supplied, while
`build()` supplies its already-prepared context.

## Staged implementation

| Stage | Work | Demonstrable acceptance result |
|---|---|---|
| 0. Parser feasibility | Prototype source positions, escape preservation, protected contexts, labelled links, bare tokens, and the two-pass adapter using real configured extensions | `:felix`, `\:felix`, `:cat:`, code, URLs, and attribute-overridden links stay distinguishable; render-pass references match analysis-pass references |
| 1. Context and collection | Establish the independent library and Oxie adapter; include both import packages in the wheel; validate metadata and collect source snapshots | Library checks run without Oxie; two documents share IDs; prefix rebinding and malformed definitions produce correct diagnostics |
| 2. References and labels | Add bare references and semantic links; collect eligible occurrence labels; resolve the build catalogue; render text and export mentions | Forward definitions work; missing labels keep IDs; explicit link text survives; no domain assertions are guessed |
| 3. Sentence assertions | Add phrase mode and marked predicates; prototype and then add restricted whole-sentence RDFa spans | All three forms yield the same location assertion; extra words, ambiguity, unsupported sentence boundaries, and quoted contexts follow the documented rules |
| 4. Complex statements | Parse `oxie-rdf`; support typed/language literals, independent blank-node scopes, reported claims, graph provenance, and asserted RDF label sources | Turtle and JSON-LD agree; reported claims do not assert their described relationship; multiple source occurrences survive graph deduplication |
| 5. Consumer and release validation | Verify old and new templates, managed output cleanup, supported dependency versions, and a real consuming site | Disabled content retains output; semantic failures preserve previous output; repeated builds are deterministic |

Stages 0–2 are the first useful delivery: easy references with shared names.
Stage 3 supplies simple triples. Stage 4 supplies the complex statement path.
Each stage must reject reserved syntax it cannot handle in opted-in documents;
partial support must not silently discard a requested assertion.

### Stage 0: resolve parser risks before fixing APIs

Use the existing extension set, not an independent regular-expression parser
over a Markdown file. Capture original destinations before attribute lists,
retain escape intent before unescaping, and resolve decoded IDs afterward.
Protect code, math, raw HTML, attributes, link labels/destinations, and emoji.
Bare IDs are semantic nodes with source intervals; their labels are not parsed
as Markdown again.

Record offsets in the original source snapshot with an explicit unit and
end-exclusive ranges. Metadata removal, tabs, soft wraps, and normalized line
endings require an offset map. Repeated identical text cannot be located by
`str.find`. Nested lists, reference links, and Markdown enabled inside HTML
must be in the prototype cases.

Do not lock arbitrary processor priority numbers into the design document.
Measure behavior against the minimum and selected current dependency versions.
Whole-sentence spans also need a compatibility decision: the current PyMdown
minimum does not guarantee the later BracketSpan extension. Choose a small
Oxie span adapter or a justified dependency change after the prototype.

### Stage 1: metadata and scope

The Oxie adapter reads only the configured workspace and included content roots: `source/page`,
`source/post`, and `source/index.md`. Photography Markdown, template-only pages,
and update text require separate future integration; do not promise that they
participate in this first build catalogue.

The library receives explicit inputs from that adapter; it does not know these
directory names or read `SiteConfig`. Another host supplies its own inputs.

Use a duplicate-aware YAML loader for opted-in metadata. Validate types before
coercion, including rejecting Boolean `version: true`. Resolve workspace terms
and phrase keys in their original namespace context, then create independent
document contexts. Collect `LinkedData.terms` and titles bound by
`LinkedData.subject` without making that subject implicit in later statements.
Language selection and label priorities follow the workspace document exactly.

The feature is activated by document metadata. Selecting a workspace only
supplies defaults. With no semantic documents, retain the legacy conversion
and output path; do not reorder ordinary page lists as an incidental change.

### Stage 2: global names with local wording

Validate shared preferred-label conflicts across the entire catalogue before
rendering, even if no document happens to request that language. Coalesce
identical declarations. For inferred candidates, select a single value at the
highest available tier in the selected language bucket; ambiguity yields the
source ID plus a diagnostic. Explicit occurrence wording bypasses automatic
display choice but never bypasses configuration validation.

Substitution affects presentation, not reference identity. Track the selected
label source for review. Label additions/removals affect earlier references
because the catalogue is rebuilt from current inputs. A substituted label
that breaks the one-slot display rule in a controlled sentence uses the ID
fallback; it cannot introduce another relationship.

### Stage 3: sentences without inferred predicates

Separate sentence segmentation, full-pattern validation, and predicate lookup.
The lookup function receives a validated subject/relation/object shape; it is
not evidence that arbitrary English was parsed correctly. Start with the
supported English affirmative frames and add frames through explicit tests.

Phrase mode uses a language-scoped mapping from normalized phrase to a set of
predicate IRIs. An ambiguous used phrase fails. A marked predicate chooses
one member explicitly. Unknown unmarked wording produces no assertion and an
authoring diagnostic. An explicit RDFa span supplies its roles but still needs
the complete-sentence validator; its text cannot automatically prove agreement
with its RDFa attributes. Never replace that validator with “ends in a period.”

The RDFa source profile is restricted. Render absolute IRIs on the containing
sentence and compare extracted HTML RDFa with the exported assertion graph
using an independent processor. Keep generated mention metadata separate.
See the [RDFa processing model](https://www.w3.org/TR/rdfa-core/#s_sequence).

### Stage 4: complex data and provenance

Use an RDF parser for Turtle; do not split strings to construct its triples.
Introduce an optional linked-data dependency extra only after checking Python
compatibility. Keep the pure reference/label layer usable without importing
that parser. The package declares Python 3.9+, while current CI tests only
3.10–3.12; resolve that verification gap before choosing dependency bounds.

Capture assertion emission events before inserting triples into a set-valued
graph. Keep blank nodes distinct per fence, assemble disjoint graphs, then
canonicalize the complete export scope. Preserve literal language/datatype
and lexical information according to a documented parser policy; do not
reduce every RDF object to an IRI or plain string.

Collect semantic errors outside custom fence callbacks so the outer parse
fails reliably. SuperFences has specific
[custom-handler exception behavior](https://facelessuser.github.io/pymdown-extensions/extensions/superfences/#exception-handling).
Code examples remain inert, while explicit semantic fences assert even inside
a blockquote. Data fences have no mandatory reader-visible output.

### Stage 5: output integration and compatibility

Prepare semantic fragments and exports, including their serialization checks,
before `clean_old_files()`. A semantic parse, label-conflict, or export error
must leave the previous site intact. This is not a promise of an atomic full
site build: template errors or the existing CSS step can still fail later.
Whole-site staging can be a separate change if that stronger guarantee is wanted.

Keep `posts_metadata.jsonld` compatible. For opted-in pages, compose the existing
SEO node and expanded semantic node objects in a top-level JSON-LD array passed
through the existing `jsonld` template variable. Preserve the SEO node's context;
semantic nodes use full IRIs. Do not blindly nest a standalone `@graph` document
wrapper inside the array and change graph scope. See the
[JSON-LD document grammar](https://www.w3.org/TR/json-ld11/#json-ld-grammar).
Keep the existing `<` escaping and adjust the serializer's type annotation to
accept the array. Retain the old serialization when semantic data is
absent. An undated semantic page still exports its graph even if it has no
`BlogPosting` data. Custom templates omitting `jsonld` still get sidecar exports;
document the template requirement rather than injecting scripts into final HTML.

Track generated semantic files in a managed-output manifest. Remove only those
stale artifacts when a source or the feature is removed; preserve hand-authored
files and report static-file collisions. Keep public provenance free of local
absolute paths, and omit build timestamps from unchanged exports.

Use the existing offline unittest style with temporary sites. Add focused
tests for identifiers/labels, Markdown integration, assertions/exports, and
the build lifecycle. Follow the repository's real-consumer old/new output
comparison when generator behavior changes, with a fixed hash seed and one
footer phrase. Do not commit, publish, or bump consumer versions as part of
this design review.

## First implementation review boundary

The first code review should cover stages 0–2 only: an agreed parser adapter,
the self-contained library boundary, workspace loading, global label collection,
bare/labelled references, readable
rendering, and mentions. Its review fixture should have an early reference,
a later definition, a missing name, and an explicit local wording override.
Sentence and complex-statement stages follow without changing entity identity
or the label contract. The snippets are included now so those later interfaces
can be reviewed before production code is written.
