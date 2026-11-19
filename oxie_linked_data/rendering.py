'''Render authored statements and references, selecting labels after analysis.'''
from dataclasses import dataclass, replace
from typing import Iterable, Mapping, Optional, Tuple

from .analysis import (
    AnalysisDiagnostic, StatementAnalysis, StatementDiagnostic, _analyze_projection, _prepare_analysis,
)
from .collection import collect_labels
from .compiler import DocumentInput
from .labels import LabelCatalog, LabelChoice
from .python_markdown import ReferenceMention, render_link_mentions
from .python_markdown_bare import BareDiagnostic, BareMention, _escape_label
from .python_markdown_sentences import ProjectionDiagnostic, _convert_sentence_inputs
from .segmentation import InlinePosition
from .sentence_labels import SentenceLabel, select_reference_label
from .sentences import SentenceReference
from .statements import AssertionOccurrence
from .workspace import Workspace


@dataclass(frozen=True)
class RenderedSentenceLabel:
    '''One applied display choice located in the unchanged sentence projection.'''

    container_ordinal: int
    candidate_ordinal: int
    position: InlinePosition
    label: SentenceLabel


@dataclass(frozen=True)
class RenderedStatements:
    '''HTML and unchanged analysis, with separate controlled and general choices.

    labels retains the accepted-statement choices and projection coordinates.
    reference_labels records other bare occurrences in rendered-tree order;
    their ordinals count all bare occurrences, including controlled slots, and
    are not original-file offsets. Neither collection includes authored links.
    mentions includes all semantic bare references and links in tree order;
    its separate ordinals count both kinds. Bare choices reflect final display
    text, while labels retains evidence for rejected controlled label choices.
    '''

    html: str
    analysis: StatementAnalysis
    labels: Tuple[RenderedSentenceLabel, ...] = ()
    reference_labels: Tuple[BareMention, ...] = ()
    mentions: Tuple[ReferenceMention, ...] = ()

    @property
    def assertions(self) -> Tuple[AssertionOccurrence, ...]:
        return self.analysis.assertions

    @property
    def diagnostics(self) -> Tuple[AnalysisDiagnostic, ...]:
        # General display diagnostics follow the existing bare adapter's
        # spelling scope; repeated occurrences still have separate label records.
        ambiguous = sorted({item.spelling for item in self.reference_labels if item.label.ambiguous})
        return (*self.analysis.diagnostics, *(
            StatementDiagnostic(self.analysis.source, item.container_ordinal,
                                item.label.diagnostic.code, item.label.diagnostic.message,
                                item.position, item.candidate_ordinal)
            for item in self.labels if item.label.diagnostic is not None), *(
            BareDiagnostic(self.analysis.source, 'ambiguous_label', spelling,
                           'multiple display labels; retaining the authored identifier')
            for spelling in ambiguous))


def render_statements(document: DocumentInput, *, workspace: Optional[Workspace] = None,
                      labels: Optional[LabelCatalog] = None, extensions: Iterable[str] = (),
                      extension_configs: Optional[Mapping[str, dict]] = None) -> RenderedStatements:
    '''Analyze and render original Markdown using the same parsed reference nodes.

    Bare references in accepted statements receive controlled display labels.
    Other parser-recognized bare references use normal catalogue choices,
    including rejected candidates, emphasis, headings, quotes and table cells.
    This display policy does not make those contexts eligible for assertions.
    Code, math, escapes, URLs, attributes, images and link wording stay protected
    by the reference parser. Explicit links and predicate wording retain their
    authored nodes. Semantic link destinations still expand normally.

    Supply a completed catalogue for cross-document/occurrence labels. Otherwise
    only workspace and this document's metadata declarations supply labels; no
    labels are learned from the body or generated output. Fatal analysis errors
    return no HTML, even when earlier candidates were valid.

    Ordinary documents use baseline Markdown. Raw HTML in an opted-in document
    retains the analyzer's conservative fallback: no assertions or display
    substitutions, with a links-only reparse of the original body. Marked errors
    remain fatal. No RDFa, graph serialization, file writes, or site activation.
    '''
    return _render_statements(document, workspace=workspace, labels=labels, extensions=extensions,
                              extension_configs=extension_configs)


def _render_statements(document, *, workspace=None, labels=None, extensions=(),
                       extension_configs=None, catalog_checked=False):
    '''Render one document; ``catalog_checked`` trusts a validated batch catalogue.

    Only preferred labels can conflict, and no candidate outranks them, so a
    catalogue prepared from a batch containing this document and workspace has
    already raised every conflict the local check would find. Batch callers set
    ``catalog_checked`` to avoid rebuilding workspace labels for each document.
    '''
    if labels is not None and not isinstance(labels, LabelCatalog):
        raise TypeError('labels must be a LabelCatalog or None')
    metadata, profile, configs = _prepare_analysis(document, workspace, extensions, extension_configs)

    import markdown
    from markdown.util import AtomicString

    if metadata is None:
        html = markdown.Markdown(extensions=profile, extension_configs=configs).convert(document.body)
        return RenderedStatements(html, StatementAnalysis(document.source, None, None))
    if labels is None:
        labels = collect_labels([metadata], workspace=workspace)
    elif not catalog_checked:
        # A supplied catalogue does not excuse this document's local conflicts.
        collect_labels([metadata], workspace=workspace)
    analysis = None
    displays = []
    reference_displays = []
    mentions = []

    def apply_labels(projection, reference_nodes, bare_nodes, reference_mentions):
        nonlocal analysis
        analysis = _analyze_projection(document.source, metadata, projection)
        controlled_nodes = set()
        choices = {}
        positions = {id(part): InlinePosition(index, 0)
                     for container in projection.containers for index, part in enumerate(container.parts)
                     if isinstance(part, SentenceReference)}
        for candidate in analysis.candidates:
            if candidate.assertion is None:
                continue
            for part in candidate.segment.parts:
                if not isinstance(part, SentenceReference):
                    continue
                choice = select_reference_label(part, labels=labels, language=metadata.language,
                                                workspace_language=metadata.workspace_language)
                if choice is None:
                    continue
                node = reference_nodes[id(part)]
                controlled_nodes.add(node)
                choices[node] = LabelChoice(choice.text, choice.selection.sources, choice.selection.ambiguous)
                node.text = AtomicString(_escape_label(choice.text))
                displays.append(RenderedSentenceLabel(candidate.container_ordinal, candidate.ordinal,
                                                       positions[id(part)], choice))
        for node, mention in bare_nodes.items():
            if node in controlled_nodes:
                continue
            choice = labels.resolve(mention.iri, mention.spelling, metadata.language,
                                    metadata.workspace_language)
            node.text = AtomicString(_escape_label(choice.text))
            reference_displays.append(replace(mention, label=choice))
            choices[node] = choice
        mentions.extend(replace(item, label=choices[node]) if node in choices else item
                        for node, item in reference_mentions.items())

    html, projection = _convert_sentence_inputs(
        document.body, metadata.namespaces, source=document.source, extensions=profile,
        extension_configs=configs, on_project=apply_labels)
    if any(isinstance(item, ProjectionDiagnostic) and item.code == 'raw_html'
           for item in projection.diagnostics):
        body_profile = tuple(name for name in profile if name not in (
            'meta', 'markdown.extensions.meta', 'markdown.extensions.meta:MetaExtension'))
        fallback = render_link_mentions(document.body, metadata.namespaces, source=document.source,
                                        extensions=body_profile, extension_configs=configs)
        html = fallback.html
        mentions.extend(ReferenceMention(document.source, index, 'link', item.destination, item.iri)
                        for index, item in enumerate(fallback.mentions, 1))
    return RenderedStatements(html, analysis, tuple(displays), tuple(reference_displays), tuple(mentions))
