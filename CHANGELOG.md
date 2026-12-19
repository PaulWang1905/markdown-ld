# Changelog

This project follows [Semantic Versioning](https://semver.org/). Versions before
1.0 may change their public API between minor releases.

## 0.1.0a2 (2026-12-19)

Hosts that render with their own Markdown settings, such as Oxie, can now use
markdown-ld for posts with nested lists and raw HTML.

- **Added:** `render_statements`, `analyze_statements`, `prepare_catalog`,
  `compile_references` and the lower-level HTML renderers take `tab_length`,
  passed to every Python-Markdown converter. A host that converts with
  `tab_length=2` passes 2, and nested lists indented by two spaces are read the
  way it renders them. The default stays 4, and the portable Markdown profiles
  always use 4.
- **Changed:** raw HTML no longer puts a whole document in a links-only
  fallback. Raw HTML blocks are left as written. A paragraph, list item, table
  cell or heading with inline raw HTML states no facts and keeps its bare
  references as written, with a `raw_html` diagnostic, and only links there
  are skipped when learning display names. The rest of the document is
  analyzed and rendered normally, including with `rdfa=True` and
  `anchors=True`, which raw HTML anywhere used to refuse. A marked predicate or
  an RDFa sentence beside inline raw HTML is still an error, and an invalid
  name there is left as written instead of raising.
- **Fixed:** with Python-Markdown older than 3.11, the compiler did not check
  the position of PyMdown Extensions' delimiter processor. An extension that
  moved it out of the supported order was accepted instead of refused.
- **Docs:** an All modules page documents every module, and each page links
  to its source for editing.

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
