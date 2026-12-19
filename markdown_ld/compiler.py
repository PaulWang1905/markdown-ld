'''Compile supplied document snapshots into reference-aware Markdown fragments.'''
from copy import deepcopy
from dataclasses import dataclass
from typing import Iterable, Mapping, Optional, Tuple, Union

from .collection import collect_labels
from .labels import LabelCatalog
from .metadata import DocumentMetadata, PrefixOverride, load_document_metadata
from .namespaces import _http_iri
from .python_markdown import LinkDiagnostic, ReferenceMention, render_mentions
from .python_markdown_bare import BareDiagnostic
from .python_markdown_labels import LabelDiagnostic, collect_link_labels
from .structured import read_structured_body
from .workspace import Workspace
from .python_markdown_fences import check_tab_length, convert_markdown


DocumentDiagnostic = Union[PrefixOverride, LinkDiagnostic, BareDiagnostic, LabelDiagnostic]


class CompilationError(ValueError):
    '''A document requests a capability this reference compiler cannot provide.'''

    def __init__(self, message: str, source: str):
        self.source = source
        super().__init__(f'{source}: {message}')


@dataclass(frozen=True)
class DocumentInput:
    '''An included body and optional raw YAML header; the host splits and reads files.

    None metadata selects ordinary Markdown without YAML parsing. Metadata source
    positions are relative to the header snapshot, identified as source:metadata.
    '''

    source: str
    body: str
    metadata: Optional[str] = None
    canonical_iri: Optional[str] = None

    def __post_init__(self) -> None:
        if self.canonical_iri is not None:
            _http_iri(self.canonical_iri)
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError('source must be a nonempty string identifier')
        if not isinstance(self.body, str):
            raise TypeError('body must be a string snapshot')
        if self.metadata is not None and not isinstance(self.metadata, str):
            raise TypeError('metadata must be a YAML string snapshot or None')


@dataclass(frozen=True)
class CompiledDocument:
    source: str
    metadata: Optional[DocumentMetadata]
    html: str
    mentions: Tuple[ReferenceMention, ...] = ()
    diagnostics: Tuple[DocumentDiagnostic, ...] = ()


@dataclass(frozen=True)
class ReferenceCompilation:
    documents: Tuple[CompiledDocument, ...]
    catalog: LabelCatalog


def compile_references(documents: Iterable[DocumentInput], *,
                       workspace: Optional[Workspace] = None,
                       extensions: Iterable[str] = (),
                       extension_configs: Optional[Mapping[str, dict]] = None,
                       tab_length: int = 4) -> ReferenceCompilation:
    '''Load metadata, learn names, validate one catalogue, then render a whole batch.

    Only supplied documents participate; order is preserved in the returned tuple.
    The host supplies an already loaded workspace. No files are read or written.
    Each pass uses original snapshots and fresh Markdown instances. Extensions
    must be names, not reusable instances; configuration is copied for each pass.

    Ordinary documents use the requested profile without semantic extensions.
    Semantic bodies omit the standard meta extension: their YAML header is
    already separate, so leading prefix:identifier text must remain body content.
    Enabled sentence modes raise: this entry point compiles references, not RDF
    statements. Other reserved statement syntax is not a supported input dialect.
    An exception returns no partial batch, including failures during rendering.
    Pass the host converter's ``tab_length`` so nested lists are read alike.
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

    contexts = []
    for document in snapshots:
        context = (load_document_metadata(document.metadata, source=f'{document.source}:metadata',
                                          workspace=workspace)
                   if document.metadata is not None else None)
        if context is not None and context.sentence_mode is not None:
            raise CompilationError('sentence modes require triple extraction; '
                                   'compile_references only supports entity references', document.source)
        contexts.append(context)

    analyses = []
    candidates = []
    for document, context in zip(snapshots, contexts):
        analysis = None
        if context is not None:
            read_structured_body(document, context, extensions=body_profile, extension_configs=configs,
                                 references_only=True, tab_length=tab_length)
            analysis = collect_link_labels(
                document.body, context.namespaces, source=document.source, language=context.language,
                extensions=body_profile, extension_configs=deepcopy(configs), tab_length=tab_length)
            candidates.extend(analysis.labels)
        analyses.append(analysis)
    catalog = collect_labels(contexts, workspace=workspace, occurrence_labels=candidates)

    results = []
    for document, context, analysis in zip(snapshots, contexts, analyses):
        if context is None:
            import markdown
            html = convert_markdown(markdown.Markdown(extensions=profile, extension_configs=deepcopy(configs),
                                                      tab_length=tab_length),
                                    document.body, document.source)
            results.append(CompiledDocument(document.source, None, html))
        else:
            rendered = render_mentions(
                document.body, context.namespaces, source=document.source, labels=catalog,
                language=context.language, workspace_language=context.workspace_language,
                extensions=body_profile, extension_configs=deepcopy(configs), tab_length=tab_length)
            # Link diagnostics can occur in both passes. Keep the first identical
            # record; learning and rendering fallback diagnostics remain distinct.
            diagnostics = tuple(dict.fromkeys((*context.diagnostics, *analysis.diagnostics,
                                               *rendered.diagnostics)))
            results.append(CompiledDocument(document.source, context, rendered.html,
                                             rendered.mentions, diagnostics))
    return ReferenceCompilation(tuple(results), catalog)
