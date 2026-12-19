'''Prepare shared labels from supplied snapshots before statement rendering.'''
from copy import deepcopy
from dataclasses import dataclass
from typing import Iterable, Mapping, Optional, Tuple, Union

from .collection import collect_labels
from .compiler import DocumentInput
from .labels import LabelCatalog
from .metadata import DocumentMetadata, PrefixOverride, load_document_metadata
from .python_markdown import LinkDiagnostic
from .python_markdown_labels import LabelDiagnostic, _collect_link_labels
from .structured import StructuredBody, read_structured_body
from .workspace import Workspace
from .python_markdown_fences import check_tab_length


CatalogDiagnostic = Union[PrefixOverride, LinkDiagnostic, LabelDiagnostic]


@dataclass(frozen=True)
class CatalogDocument:
    '''Original input and label-collection evidence, not validated statements.'''

    document: DocumentInput
    metadata: Optional[DocumentMetadata]
    diagnostics: Tuple[CatalogDiagnostic, ...] = ()
    structured: Optional[StructuredBody] = None


@dataclass(frozen=True)
class PreparedCatalog:
    documents: Tuple[CatalogDocument, ...]
    catalog: LabelCatalog


def prepare_catalog(documents: Iterable[DocumentInput], *,
                    workspace: Optional[Workspace] = None,
                    extensions: Iterable[str] = (),
                    extension_configs: Optional[Mapping[str, dict]] = None,
                    tab_length: int = 4) -> PreparedCatalog:
    '''Collect labels from the complete included batch, without rendering output.

    Workspace labels, opted-in metadata and eligible authored entity links share
    one fresh catalogue. Input order is retained but never chooses display names.
    No files are read, and generated labels never enter collection. Extensions
    are names; snapshot configuration before consuming a document generator.

    Sentence modes are allowed for collection: predicate links are validated and
    supply no labels. This does not validate sentence grammar, assert triples,
    or promise that later rendering will succeed. The analyzer/renderer remains
    responsible for those checks. Collection errors return no partial result.
    Pass the returned catalog to render_statements with the same workspace and
    Markdown profile and tab_length. There is no batch rendering or publication
    in this step.
    '''
    tab_length = check_tab_length(tab_length)
    if workspace is not None and not isinstance(workspace, Workspace):
        raise TypeError('workspace must be a loaded Workspace or None')
    if isinstance(extensions, str):
        raise TypeError('extensions must be an iterable of names, not one string')
    profile = tuple(extensions)
    if any(not isinstance(name, str) or not name.strip() for name in profile):
        raise TypeError('extensions must contain nonempty extension names, not instances')
    body_profile = tuple(name for name in profile if name not in (
        'meta', 'markdown.extensions.meta', 'markdown.extensions.meta:MetaExtension'))
    if extension_configs is not None and not isinstance(extension_configs, Mapping):
        raise TypeError('extension_configs must be a mapping or None')
    configs = deepcopy(dict(extension_configs or {}))
    snapshots = tuple(documents)
    sources = set()
    for document in snapshots:
        if not isinstance(document, DocumentInput):
            raise TypeError('documents must contain DocumentInput snapshots')
        if document.source in sources:
            raise ValueError(f'duplicate document source {document.source!r}')
        sources.add(document.source)

    contexts = tuple(
        load_document_metadata(document.metadata, source=f'{document.source}:metadata',
                               workspace=workspace) if document.metadata is not None else None
        for document in snapshots)
    results = []
    candidates = []
    rdf_labels = []
    for document, context in zip(snapshots, contexts):
        diagnostics = ()
        structured = None
        if context is not None:
            structured = read_structured_body(document, context, extensions=body_profile, extension_configs=configs,
                                              tab_length=tab_length)
            rdf_labels.extend(structured.labels)
            learned = _collect_link_labels(
                structured.prose, context.namespaces, source=document.source, language=context.language,
                extensions=body_profile, extension_configs=deepcopy(configs),
                allow_predicates=context.sentence_mode is not None, allow_rdfa=True, tab_length=tab_length)
            candidates.extend(learned.labels)
            diagnostics = (*context.diagnostics, *learned.diagnostics)
        results.append(CatalogDocument(document, context, diagnostics, structured))
    catalog = collect_labels(contexts, workspace=workspace, occurrence_labels=candidates, rdf_labels=rdf_labels)
    return PreparedCatalog(tuple(results), catalog)
