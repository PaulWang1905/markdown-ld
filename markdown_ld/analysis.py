'''Analyze controlled statements in one document snapshot without rendering.'''
from copy import deepcopy
from dataclasses import dataclass, replace
from typing import Iterable, Mapping, Optional, Tuple, Union

from .compiler import DocumentInput
from .metadata import DocumentMetadata, PrefixOverride, load_document_metadata
from .python_markdown import LinkDiagnostic
from .python_markdown_bare import BareDiagnostic
from .python_markdown_sentences import (
    MarkdownSentenceInputs, ProjectionDiagnostic, project_sentence_inputs,
)
from .rdfa import RdfaError
from .relations import RelationRegistry
from .segmentation import (
    SEGMENTATION_PROFILE, InlinePosition, SegmentationError, SentenceSegment, segment_sentences,
)
from .sentences import SentenceError, SentenceReference, match_sentence
from .statements import AssertionOccurrence
from .structured import read_structured_body
from .workspace import Workspace
from .python_markdown_fences import check_tab_length


@dataclass(frozen=True)
class StatementDiagnostic:
    source: str
    container_ordinal: int
    code: str
    message: str
    position: InlinePosition
    candidate_ordinal: Optional[int] = None


@dataclass(frozen=True)
class AnalyzedCandidate:
    '''A segmented candidate; ordinal is document-wide within this analysis.'''

    ordinal: int
    container_ordinal: int
    segment: SentenceSegment
    assertion: Optional[AssertionOccurrence] = None


AnalysisDiagnostic = Union[PrefixOverride, LinkDiagnostic, BareDiagnostic,
                           ProjectionDiagnostic, StatementDiagnostic]


@dataclass(frozen=True)
class StatementAnalysis:
    source: str
    metadata: Optional[DocumentMetadata]
    projection: Optional[MarkdownSentenceInputs]
    candidates: Tuple[AnalyzedCandidate, ...] = ()
    diagnostics: Tuple[AnalysisDiagnostic, ...] = ()
    segmentation_profile: str = SEGMENTATION_PROFILE
    explicit_assertions: Tuple[AssertionOccurrence, ...] = ()

    @property
    def assertions(self) -> Tuple[AssertionOccurrence, ...]:
        '''Retain all assertion occurrences, including repeated identical facts.'''
        return (*tuple(item.assertion for item in self.candidates if item.assertion is not None),
                *self.explicit_assertions)


class StatementAnalysisError(ValueError):
    '''A fatal statement error with document and projection-local location.'''

    def __init__(self, message: str, source: str, container_ordinal: int,
                 position: InlinePosition, candidate_ordinal: Optional[int] = None):
        self.source = source
        self.container_ordinal = container_ordinal
        self.position = position
        self.candidate_ordinal = candidate_ordinal
        location = f'{source}: container {container_ordinal}'
        if candidate_ordinal is not None:
            location += f', candidate {candidate_ordinal}'
        super().__init__(f'{location}, part {position.part}, offset {position.offset}: {message}')


def analyze_statements(document: DocumentInput, *, workspace: Optional[Workspace] = None,
                       extensions: Iterable[str] = (),
                       extension_configs: Optional[Mapping[str, dict]] = None,
                       tab_length: int = 4) -> StatementAnalysis:
    '''Analyze original body text under its raw YAML metadata and optional workspace.

    A workspace alone never activates semantics. Opted-in documents still need
    an explicit sentence mode. Ordinary documents are not projected; reference-
    only documents are projected to validate parsed explicit markers.

    Unsupported unmarked boundaries/wording yield diagnostics. Explicit marker
    failures and used ambiguous mappings raise before any result is returned.
    No HTML, complete mention catalogue, RDF serialization, or files are produced.
    Container ranges are projection coordinates, not original-file locations.
    Pass the host converter's ``tab_length`` so nested lists are read alike.
    '''
    tab_length = check_tab_length(tab_length)
    metadata, profile, configs = _prepare_analysis(document, workspace, extensions, extension_configs)
    if metadata is None:
        return StatementAnalysis(document.source, None, None)
    structured = read_structured_body(document, metadata, extensions=profile, extension_configs=configs,
                                      tab_length=tab_length)
    projection = project_sentence_inputs(structured.prose, metadata.namespaces, source=document.source,
                                         extensions=profile, extension_configs=configs,
                                         tab_length=tab_length)
    return _analyze_projection(document.source, metadata, projection, structured)


def _prepare_analysis(document, workspace, extensions, extension_configs):
    '''Capture configuration and resolve metadata before any body conversion.'''
    if not isinstance(document, DocumentInput):
        raise TypeError('document must be a DocumentInput snapshot')
    if workspace is not None and not isinstance(workspace, Workspace):
        raise TypeError('workspace must be a loaded Workspace or None')
    if isinstance(extensions, str):
        raise TypeError('extensions must be an iterable of extension names')
    profile = tuple(extensions)
    if any(not isinstance(name, str) or not name.strip() for name in profile):
        raise TypeError('extensions must contain nonempty names, not instances')
    if extension_configs is not None and not isinstance(extension_configs, Mapping):
        raise TypeError('extension_configs must be a mapping or None')
    configs = deepcopy(dict(extension_configs or {}))
    metadata = (load_document_metadata(document.metadata, source=f'{document.source}:metadata',
                                       workspace=workspace)
                if document.metadata is not None else None)
    return metadata, profile, configs


def _analyze_projection(source, metadata, projection, structured=None):
    '''Validate the complete projection before any caller applies display choices.'''
    registry = RelationRegistry(metadata.relations)
    diagnostics = [*metadata.diagnostics, *projection.diagnostics]
    candidates = []
    mode = metadata.sentence_mode
    for container in projection.containers:
        references = [(index, part) for index, part in enumerate(container.parts)
                      if isinstance(part, SentenceReference)]
        markers = [index for index, part in references if part.role == 'predicate']
        if mode is None:
            if markers:
                raise StatementAnalysisError('a predicate marker requires sentence mode', source,
                                             container.ordinal, InlinePosition(markers[0], 0))
            continue
        if container.context not in ('paragraph', 'list_item'):
            if markers:
                raise StatementAnalysisError(f'predicate markers are unsupported in {container.context}',
                                             source, container.ordinal,
                                             InlinePosition(markers[0], 0))
            continue
        if not markers and (mode != 'registered_phrases' or len(references) < 2):
            continue
        try:
            segments = segment_sentences(container.parts, language=metadata.language)
        except SegmentationError as error:
            if markers:
                raise StatementAnalysisError(str(error), source, container.ordinal,
                                             error.position) from error
            diagnostics.append(StatementDiagnostic(source, container.ordinal,
                                                    'unsupported_boundary', str(error), error.position))
            continue
        for segment in segments:
            if not any(isinstance(part, SentenceReference) for part in segment.parts):
                # Narrative without references can never assert. Skipping it
                # keeps candidate ordinals stable when such prose is edited.
                continue
            ordinal = len(candidates) + 1
            try:
                result = match_sentence(segment.parts, mode=mode, language=metadata.language,
                                        relations=registry, context=container.context,
                                        source=source, ordinal=ordinal)
            except SentenceError as error:
                raise StatementAnalysisError(str(error), source, container.ordinal,
                                             segment.start, ordinal) from error
            candidates.append(AnalyzedCandidate(ordinal, container.ordinal, segment, result.assertion))
            if result.diagnostic is not None:
                diagnostics.append(StatementDiagnostic(source, container.ordinal,
                                                        'unmatched_sentence', result.diagnostic,
                                                        segment.start, ordinal))
    explicit = (tuple(replace(a, ordinal=len(candidates) + a.ordinal) for a in structured.assertions)
                if structured else ())
    if projection.rdfa and metadata.language != 'en':
        raise RdfaError(f'{source}: RDFa sentence validation requires language en')
    explicit += tuple(AssertionOccurrence(triple, source, len(candidates) + len(explicit) + index)
                      for index, triple in enumerate(projection.rdfa, 1))
    return StatementAnalysis(source, metadata, projection, tuple(candidates), tuple(diagnostics),
                             explicit_assertions=explicit)
