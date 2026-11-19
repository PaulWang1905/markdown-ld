'''Compile supplied annotated documents to ordinary Markdown and linked data.'''
from dataclasses import dataclass
from typing import Iterable, Optional, Tuple, Union

from .analysis import AnalysisDiagnostic, StatementAnalysis
from .compiler import DocumentInput
from .labels import LabelCatalog
from .preparation import CatalogDiagnostic, prepare_catalog
from .python_markdown import ReferenceMention
from .python_markdown_source import (
    OUTPUT_EXTENSIONS, OUTPUT_PROFILE, MarkdownEdit, MarkdownOutputError,
    _rewrite_body, _rewrite_metadata,
)
from .rendering import _render_statements
from .statements import AssertionOccurrence
from .workspace import Workspace


OutputDiagnostic = Union[CatalogDiagnostic, AnalysisDiagnostic]


@dataclass(frozen=True)
class SourceMention:
    '''A parsed occurrence with a half-open range in the original Markdown body.

    Link ranges include their authored label, destination and attribute list.
    Bare ranges cover the identifier. Positions count Python string characters,
    not bytes or positions in the prepared output. Predicate links retain their
    explicit role. The mention's ordinal counts all semantic occurrences.
    '''

    start: int
    end: int
    role: str
    mention: ReferenceMention


@dataclass(frozen=True)
class MarkdownDocument:
    original: DocumentInput
    markdown: str
    metadata: Optional[str]
    analysis: StatementAnalysis
    mentions: Tuple[SourceMention, ...] = ()
    diagnostics: Tuple[OutputDiagnostic, ...] = ()
    edits: Tuple[MarkdownEdit, ...] = ()

    @property
    def source(self) -> str:
        return self.original.source

    @property
    def assertions(self) -> Tuple[AssertionOccurrence, ...]:
        return self.analysis.assertions


@dataclass(frozen=True)
class MarkdownCompilation:
    documents: Tuple[MarkdownDocument, ...]
    catalog: LabelCatalog
    profile: str = OUTPUT_PROFILE

    @property
    def assertions(self) -> Tuple[AssertionOccurrence, ...]:
        '''All original assertion occurrences, including repeated equal triples.'''
        return tuple(item for document in self.documents for item in document.assertions)


def compile_markdown(documents: Iterable[DocumentInput], *,
                     workspace: Optional[Workspace] = None) -> MarkdownCompilation:
    '''Return ordinary Markdown and assertions from the same authored snapshots.

    This initial export profile uses Python-Markdown with fenced_code, tables
    and attr_list. It supports bare references, inline semantic links and dot
    role markers in source layouts that can be mapped and verified. It refuses
    unsupported source syntax instead of returning a partially rewritten copy.
    No files, paths, generator activation or output publication are managed here.

    Prepare the whole catalogue, analyze every original document, then rewrite
    source ranges. Generated Markdown is rendered only to verify the display;
    it is never analyzed for assertions or learned labels. A fatal error returns
    no batch. The original documents and declaration provenance are retained.

    Ordinary documents pass through unchanged. Active documents lose only their
    LinkedData metadata field and consumed semantic syntax. The metadata result
    is still a separate header snapshot; the host owns front-matter delimiters.
    Labels become plain escaped text, and authored semantic links retain their
    wording with absolute IRI destinations. Local website URL mapping and RDF
    serialization remain separate operations.
    '''
    prepared = prepare_catalog(documents, workspace=workspace, extensions=OUTPUT_EXTENSIONS)
    # prepare_catalog already checked every document's labels with the workspace.
    rendered = tuple(_render_statements(item.document, workspace=workspace, labels=prepared.catalog,
                                        extensions=OUTPUT_EXTENSIONS, catalog_checked=True)
                     for item in prepared.documents)
    results = []
    for item, output in zip(prepared.documents, rendered):
        document = item.document
        body = document.body
        header = document.metadata
        mentions = ()
        edits = ()
        if item.metadata is not None:
            body, references, edits = _rewrite_body(document, output)
            header = _rewrite_metadata(header, document.source)
            mentions = tuple(SourceMention(reference.start, reference.end, reference.role, mention)
                             for reference, mention in zip(references, output.mentions))
        diagnostics = tuple(dict.fromkeys((*item.diagnostics, *output.diagnostics)))
        results.append(MarkdownDocument(document, body, header, output.analysis, mentions, diagnostics, edits))
    return MarkdownCompilation(tuple(results), prepared.catalog)
