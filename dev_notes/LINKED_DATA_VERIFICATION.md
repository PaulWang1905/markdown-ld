# Linked data checkpoint 11 verification report

2026-11-16. Review of the working changes after commit `5807f2a`, prepared for
the owner before committing checkpoint 11.

The implementation remains aligned with the requested authoring model. This
checkpoint lets `[Felix](:felix)` in a later document supply the display name
for an earlier `:felix`. It preserves expanded identifiers, authored link wording,
and the distinction between mentioning entities and asserting relationships.
The standalone library still needs document orchestration, sentence extraction,
RDF export, and integration into the Oxie build.

## Alignment with the authoring goals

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

## Changes under review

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

## Verification results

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

## Findings and corrections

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

## Checks that tests detect defects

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

## Reproduce the checks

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

## Limits of this verification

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
