# Basic garden example

From the repository root:

```bash
.venv/bin/python examples/markdown_pipeline/run.py
```

This is the default suite. Its four documents share [workspace.yaml](workspace.yaml).
Prepared files are written to `../output/basic/`. For other collections and setup,
see the [pipeline guide](../README.md).

## Compare the files

Open an input and the corresponding prepared copy side by side:

| Input | What to look for in `../output/basic/markdown/` |
| --- | --- |
| [01-garden.md](01-garden.md) | IDs become names; the predicate marker disappears; authored link wording survives. The negative sentence displays names but asserts no triple. |
| [02-reference-notes.md](02-reference-notes.md) | Emphasis, a table, late labels and a missing label. Code stays literal. An escaped identifier stays literal. |
| [03-ordinary.md](03-ordinary.md) | No LinkedData activation: the entire input stays unchanged despite the shared workspace. |
| [04-luna.md](04-luna.md) | Its title names Luna in earlier documents. Its explicit pond link supplies another shared label. |

[workspace.yaml](workspace.yaml) defines namespaces, three preferred labels,
and the mapping from `is in` / `is located in` to `ont:locatedIn`. The input
list in [run.py](../run.py) deliberately puts the name declaration last.

The script writes:

- `../output/basic/markdown/*.md`: prepared bodies with ordinary YAML front matter.
- `../output/basic/graph.ttl`: a standard RDF graph in Turtle format, with each distinct
  asserted triple written once.
- `../output/basic/assertions.json`: triples and original assertion provenance.
- `../output/basic/mentions.json`: all semantic references, selected labels and sources,
  plus the exact authored substring for each mention.
- `../output/basic/diagnostics.json`: explanations for unsupported unmarked statements.
- `../output/basic/summary.txt`: a short overview and the extracted assertions.

Expect four documents and a diagnostic for the negative sentence. The two Felix
assertions describe the same triple: it appears once in `graph.ttl`, while both
occurrences remain in `assertions.json`. The summary reports the current counts
as you edit the inputs. The ordinary document produces no semantic records.

These JSON files are readable dumps of library records, **not JSON-LD or a
standard RDF serialization**. Use `graph.ttl` for RDF tools; it contains standard
[Turtle](https://www.w3.org/TR/turtle/) using full absolute IRIs. Labels and mere
mentions do not become additional graph statements. `&#58;visitor` in prepared source displays as
`:visitor` in a Markdown preview; generated punctuation is encoded to keep it
literal. Statement diagnostics use projection coordinates, while mention ranges
count characters in the original body after the front matter.

## Change something and rerun

1. In `workspace.yaml`, change Felix's label to `Felix the cat`. Bare references
   change their display; the authored wording `our curious cat` stays the same.
   The triple identifiers stay the same.
2. Change `Title: Luna` in `04-luna.md` to `Title: Luna the explorer`.
   Earlier uses of Luna pick up that name on the next run.
3. Change the first positive statement in `01-garden.md` to
   `:felix is not in :garden.`. It loses its assertion and gains a diagnostic.

The script overwrites its generated files in `../output/basic/` on successful reruns.
Edit the inputs, not the generated copies. The output directory is ignored by
Git. Add new document paths to the explicit `BASIC_INPUTS` tuple if you want to
include additional files.

## See a fatal failure

```bash
.venv/bin/python examples/markdown_pipeline/run.py --fail invalid-statement
.venv/bin/python examples/markdown_pipeline/run.py --fail unsupported-source
```

Both commands intentionally exit with status 1. The first adds a marked claim
with an unsupported qualifier. The second adds a multiline definition, which
the current Markdown export profile refuses. Compilation fails before the
script writes anything, so the previous successful output remains available.

The front-matter splitter and output writer are small example-host functions;
they are outside the core package and are not a general CLI or publishing tool.
