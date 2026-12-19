# API reference

Generated from the docstrings in the `markdown_ld` package, with the main
entry points grouped by task. Names that start with an underscore are
internal. Every module is documented on [All modules](all-modules.md).

## Compile Markdown

::: markdown_ld.markdown_output
    options:
      members: [compile_markdown, MarkdownCompilation, MarkdownDocument, SourceMention, Backlink]

::: markdown_ld.compiler
    options:
      members: [DocumentInput, compile_references, CompilationError]

::: markdown_ld.workspace
    options:
      members: [load_workspace, Workspace, WorkspaceTerm, WorkspaceError]

## Export linked data

::: markdown_ld.serialization
    options:
      members: [serialize_turtle, serialize_jsonld, document_graph, DocumentGraph, serialize_dataset]

::: markdown_ld.rdf_terms

::: markdown_ld.statements
    options:
      members: [IriTriple, AssertionOccurrence, StatementError]

::: markdown_ld.provenance
    options:
      members: [SourceAssertion, DocumentProvenance]

## Validate

::: markdown_ld.validation

## Render and analyze

::: markdown_ld.rendering
    options:
      members: [render_statements, RenderedStatements, AnchorError]

::: markdown_ld.analysis
    options:
      members: [analyze_statements, StatementAnalysis, StatementDiagnostic, StatementAnalysisError]

::: markdown_ld.preparation
    options:
      members: [prepare_catalog, PreparedCatalog, CatalogDocument]

## Errors

Every error the compiler raises for invalid input is a `ValueError` subclass.

::: markdown_ld.python_markdown_source.MarkdownOutputError

::: markdown_ld.python_markdown_fences.MarkdownFootnoteError

::: markdown_ld.rdfa.RdfaError

::: markdown_ld.metadata.MetadataError
