# Development notes

Keep migration history, implementation checkpoints, verification evidence, and
environment troubleshooting here. The public README is self-contained and does
not depend on these notes being included in a commit or distribution.

Start with [HANDOVER.md](HANDOVER.md) for current progress, completed migration
status, implementation limits, verification commands, and the next checkpoints.
See [EXTRACTION.md](EXTRACTION.md) for the historical extraction boundary,
commit mapping, and migration checks.

Checkpoint 32 publishes the [film dataset](../examples/markdown_pipeline/articles/README.md)
with language-tagged labels, typed dates, qualified release records and RDF
source provenance. Checkpoint 31 introduced the four film articles,
34 Wikidata triples and a query comparing composers across remakes. The
[article archive](../examples/markdown_pipeline/archive/README.md) holds both
earlier collections. [Checkpoint 30](HANDOVER.md#implemented-progress) expanded
the historical features to 28 triples with queryable source documents and a worked SPARQL query.
Checkpoint 29 introduced the first six marked historical claims. It follows
[checkpoint 28](CHECKPOINT_28.md), four sourced historical
features and preservation of the fictional Harbour Mill graph as its own suite.
This follows [checkpoint 27](CHECKPOINT_27.md), example collections and
guides reorganized with consistent output paths. This follows
[checkpoint 26](CHECKPOINT_26.md), four connected narrative
articles and their shared graph, following [checkpoint 25](CHECKPOINT_25.md)'s
runnable authoring playground and syntax guide. The library baseline is
832 tests.
Earlier library implementation: [checkpoint 24](CHECKPOINT_24.md), real Turtle graph export,
following [checkpoint 23](CHECKPOINT_23.md)'s batch Markdown-and-data compiler.
Both are ready for owner review. Checkpoints [21](CHECKPOINT_21.md) and
[22](CHECKPOINT_22.md) are committed in `b6e18b7`. Development notes remain local;
do not include this directory automatically in suggested staging commands.
The [uv sync follow-up](UV_SYNC.md) adds a default development group and support
for Markdown 3.11's emphasis processors.

The `LINKED_DATA*.md` documents were preserved byte-for-byte from Oxie at
extraction. They describe the original design and checkpoints, including old
Oxie paths, commit IDs, temporary logs, and proposed generator integration.
Those references are historical context, not a requirement to add this work
back to Oxie. The [commit map](EXTRACTION_COMMIT_MAP.txt) maps old IDs to this
repository's filtered history.

- [Authoring guidelines](LINKED_DATA_GUIDELINES.md)
- [Design proposal](LINKED_DATA.md) and [examples](LINKED_DATA_EXAMPLES.md)
- [Sentence rules](LINKED_DATA_SENTENCES.md) and [workspace design](LINKED_DATA_WORKSPACE.md)
- [Implementation checkpoints](LINKED_DATA_IMPLEMENTATION.md)
- [Code review sketches](LINKED_DATA_CODE_REVIEW.md)
- [Historical verification](LINKED_DATA_VERIFICATION.md)

Future work belongs in this package. Oxie integration can be a small optional
adapter after the standalone behavior is ready.

## Repository and migration context

Oxield was extracted from Oxie to keep the generator small. Extraction and the
local Oxie cleanup/reset are complete. The distribution is named `oxield`, while
Python imports remain `oxie_linked_data`; a public import rename is a separate
compatibility decision. This work has not published a PyPI release. The
[handover](HANDOVER.md) records the current implementation boundaries and next
steps, and the [extraction report](EXTRACTION.md) preserves the migration checks.

## Development setup

From the Oxield repository root:

```bash
uv sync
uv run python -m unittest discover -s tests -v
```

Plain `uv sync` installs the default development group, including PyMdown and
Pygments for the expanded Markdown test profile and RDFLib for the film dataset.
The `test` extra remains
available for `pip install -e '.[test]'`. Keep `uv.lock` with the project to
reproduce the resolved development dependencies. Runtime installations only
require Markdown and PyYAML.

To replace an existing development environment, first run:

```bash
uv venv --clear --python 3.12 .venv
```

Then run the sync and test commands above. The current full-suite baseline is
832 tests. See [the handover](HANDOVER.md) for current verification and
[UV_SYNC.md](UV_SYNC.md) for the Markdown 3.11 compatibility fix. Test counts,
temporary logs, and checkpoint acceptance reports belong in these development
notes rather than the public README.
