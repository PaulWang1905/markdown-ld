# Development notes

Start with [EXTRACTION.md](EXTRACTION.md) for the independent-package boundary,
commit mapping, and validation of this migration.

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
