'''Compile supplied annotated documents to ordinary Markdown and linked data.'''
from dataclasses import dataclass
from typing import Iterable, Optional, Tuple, Union
from urllib.parse import quote

from .analysis import AnalysisDiagnostic, StatementAnalysis
from .compiler import DocumentInput
from .labels import LabelCatalog
from .provenance import DocumentProvenance, SourceAssertion, locate_assertions, provenance
from .preparation import CatalogDiagnostic, prepare_catalog
from .python_markdown import ReferenceMention
from .python_markdown_source import (
    OUTPUT_EXTENSIONS, OUTPUT_PROFILE, MarkdownEdit, MarkdownOutputError,
    _apply_edits, _rewrite_body, _rewrite_metadata, _verify_markers, output_extensions,
)
from .rendering import _check_anchor_ids, _render_statements
from .statements import AssertionOccurrence
from .workspace import Workspace


OutputDiagnostic = Union[CatalogDiagnostic, AnalysisDiagnostic]


@dataclass(frozen=True)
class SourceMention:
    '''A parsed occurrence with a half-open range in the original Markdown body.

    Link ranges cover the use, including its label, destination or reference
    identifier, and attribute list. A shared definition has a separate edit
    when its destination needs expansion.
    Bare ranges cover the identifier. Positions count Python string characters,
    not bytes or positions in the prepared output. Predicate links retain their
    explicit role. The mention's ordinal counts all semantic occurrences.
    '''

    start: int
    end: int
    role: str
    mention: ReferenceMention
    authored_anchor: Optional[str] = None

    @property
    def anchor(self) -> str:
        return f'markdown-ld-mention-{self.mention.ordinal}'


@dataclass(frozen=True)
class MarkdownDocument:
    original: DocumentInput
    markdown: str
    metadata: Optional[str]
    analysis: StatementAnalysis
    mentions: Tuple[SourceMention, ...] = ()
    diagnostics: Tuple[OutputDiagnostic, ...] = ()
    edits: Tuple[MarkdownEdit, ...] = ()
    assertion_sources: Tuple[SourceAssertion, ...] = ()
    provenance: Optional[DocumentProvenance] = None
    authored_ids: Tuple[str, ...] = ()
    profile: str = OUTPUT_PROFILE

    @property
    def source(self) -> str:
        return self.original.source

    @property
    def assertions(self) -> Tuple[AssertionOccurrence, ...]:
        return self.analysis.assertions

    def markdown_with_anchors(self) -> str:
        '''Prepare Markdown with fragment targets at the verified original occurrence ranges.'''
        occurrences = (*self.mentions, *self.assertion_sources)
        targets = [(row.start, row.anchor) for row in occurrences if row.anchor]
        if not targets:
            return self.markdown
        _check_anchor_ids(self.authored_ids, (anchor for _, anchor in targets), self.source)
        markers = [MarkdownEdit(start, start, f'<span id="{anchor}"></span>') for start, anchor in targets]
        marked = _apply_edits(self.original.body, (*self.edits, *markers), self.source)
        _verify_markers(self.markdown, marked, (anchor for _, anchor in targets), self.profile, self.source)
        return marked


@dataclass(frozen=True)
class Backlink:
    '''One authored entity mention and the document containing its source range.'''

    document: MarkdownDocument
    mention: SourceMention

    @property
    def href(self) -> Optional[str]:
        '''Address in anchored HTML when the caller supplied a public document IRI.'''
        public = self.document.original.canonical_iri
        if public is None:
            return None
        anchor = self.mention.authored_anchor or self.mention.anchor
        return public.partition('#')[0] + '#' + quote(anchor, safe='-._~:')


@dataclass(frozen=True)
class MarkdownCompilation:
    documents: Tuple[MarkdownDocument, ...]
    catalog: LabelCatalog
    profile: str = OUTPUT_PROFILE

    @property
    def assertions(self) -> Tuple[AssertionOccurrence, ...]:
        '''All original assertion occurrences, including repeated equal triples.'''
        return tuple(item for document in self.documents for item in document.assertions)

    def backlinks(self, iri: str) -> Tuple[Backlink, ...]:
        '''Find prose mentions of an expanded entity IRI in document and source order.'''
        return tuple(Backlink(document, mention) for document in self.documents
                     for mention in document.mentions
                     if mention.role == 'entity' and mention.mention.iri == iri)


def compile_markdown(documents: Iterable[DocumentInput], *,
                     workspace: Optional[Workspace] = None, profile: str = OUTPUT_PROFILE) -> MarkdownCompilation:
    '''Return ordinary Markdown and assertions from the same authored snapshots.

    The default profile uses Python-Markdown with fenced_code, tables and attr_list.
    portable-markdown-v2 adds footnotes, strikethrough, math and more mapped
    layouts. Both verify the authored references and the prepared rendering.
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
    extensions = output_extensions(profile)
    prepared = prepare_catalog(documents, workspace=workspace, extensions=extensions)
    # prepare_catalog already checked every document's labels with the workspace.
    rendered = tuple(_render_statements(item.document, workspace=workspace, labels=prepared.catalog,
                                        extensions=extensions, catalog_checked=True, structured=item.structured)
                     for item in prepared.documents)
    results = []
    for item, output in zip(prepared.documents, rendered):
        document = item.document
        body = document.body
        header = document.metadata
        mentions = ()
        edits = ()
        locations = ()
        revision = None
        if item.metadata is not None:
            body, references, edits, spans = _rewrite_body(document, output, item.structured, profile)
            locations = locate_assertions(document.body, output, references, spans,
                                          item.structured.assertions, document.source)
            revision = provenance(document, output.analysis, profile, bool(item.structured.edits), workspace)
            header = _rewrite_metadata(header, document.source)
            mentions = tuple(SourceMention(reference.start, reference.end, reference.role, mention, anchor)
                             for reference, mention, anchor in zip(references, output.mentions, output.mention_ids))
        diagnostics = tuple(dict.fromkeys((*item.diagnostics, *output.diagnostics)))
        results.append(MarkdownDocument(document, body, header, output.analysis, mentions, diagnostics, edits,
                                        locations, revision, output.authored_ids, profile))
    return MarkdownCompilation(tuple(results), prepared.catalog, profile)
