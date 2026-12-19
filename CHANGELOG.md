# Changelog

This project follows [Semantic Versioning](https://semver.org/). Versions before
1.0 may change their public API between minor releases.

## Unreleased

- **Fixed:** with Python-Markdown older than 3.11, the compiler did not check
  the position of PyMdown Extensions' delimiter processor. An extension that
  moved it out of the supported order was accepted instead of refused. On
  Python 3.10, pip installs Markdown 3.10, so the CI job for that version
  exercises this case.

## 0.1.0a1 (2026-12-19)

The first public alpha, licensed under the GNU General Public License,
version 3 or later. Install it with `pip install markdown-ld` and import
`markdown_ld`.

- **Compile annotated Markdown.** Turn Markdown and an optional shared workspace
  into portable Markdown, retained metadata, mentions, assertions and
  diagnostics with `compile_markdown`. Use the `portable-markdown-v1` profile,
  or `portable-markdown-v2` with the `markdown` extra.
- **State facts three ways.** Use registered relation phrases, sentences with
  a `.predicate` link, or whole sentences annotated with `about`, `property`
  and `resource`. With the `rdf` extra, Turtle in `markdown-ld` fences works
  too.
- **Trace every fact to its source.** Each occurrence records its range and
  line in the original body. Authors can give occurrences durable IDs, and the
  library provides backlinks and SHA-256 provenance digests.
- **Export RDF.** Write deterministic Turtle and JSON-LD, build per-document
  graphs with `schema:mentions` edges, and produce named JSON-LD datasets with
  PROV derivation.
- **Render HTML.** Output display labels and, optionally, RDFa and fragment
  anchors.
- **Validate offline.** Check graphs against SHACL Core shapes with the
  `shacl` extra.

Earlier unreleased builds used the working name Oxield. If you have documents
or code from those builds, rename the following:

| Old name | New name |
| --- | --- |
| `oxield` distribution | `markdown-ld` |
| `oxie_linked_data` import package | `markdown_ld` |
| ```` ```oxie-rdf ```` fence | ```` ```markdown-ld ```` |
| `oxield-*` fragment IDs | `markdown-ld-*` |
