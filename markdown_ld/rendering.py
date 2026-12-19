'''Render authored statements and references, selecting labels after analysis.'''
from dataclasses import dataclass, replace
from typing import Iterable, Mapping, Optional, Tuple
from xml.etree.ElementTree import Element

from .analysis import (
    AnalysisDiagnostic, StatementAnalysis, StatementDiagnostic, _analyze_projection, _prepare_analysis,
)
from .collection import collect_labels
from .compiler import DocumentInput
from .labels import LabelCatalog, LabelChoice
from .python_markdown import ReferenceMention, _classes, render_link_mentions
from .python_markdown_bare import BareDiagnostic, BareMention, _escape_label
from .python_markdown_sentences import ProjectionDiagnostic, _convert_sentence_inputs
from .rdfa import html_attributes
from .segmentation import InlinePosition
from .sentence_labels import SentenceLabel, select_reference_label
from .sentences import SentenceReference
from .statements import AssertionOccurrence
from .structured import read_structured_body
from .workspace import Workspace
from .python_markdown_fences import convert_markdown


class AnchorError(ValueError):
    '''An authored or generated fragment identifier is invalid, repeated or conflicting.

    Authored IDs must be unique within a document whether or not occurrence
    anchors are requested: they stay in the prepared Markdown and rendered HTML,
    and backlinks use them as targets.
    '''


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

    # Candidate, subject mention and object mention ordinals in the original projection.
    claim_references: Tuple[Tuple[int, int, int], ...] = ()
    mention_roles: Tuple[str, ...] = ()
    mention_ids: Tuple[Optional[str], ...] = ()
    authored_ids: Tuple[str, ...] = ()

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
                      extension_configs: Optional[Mapping[str, dict]] = None, rdfa: bool = False,
                      anchors: bool = False) -> RenderedStatements:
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
    remain fatal. Set rdfa=True to wrap accepted prose claims in expanded RDFa.
    Authored explicit spans always render their three declared RDFa attributes.
    '''
    return _render_statements(document, workspace=workspace, labels=labels, extensions=extensions,
                              extension_configs=extension_configs, rdfa=rdfa, anchors=anchors)


def _render_statements(document, *, workspace=None, labels=None, extensions=(),
                       extension_configs=None, catalog_checked=False, structured=None, rdfa=False, anchors=False):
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
        html = convert_markdown(markdown.Markdown(extensions=profile, extension_configs=configs),
                                document.body, document.source)
        return RenderedStatements(html, StatementAnalysis(document.source, None, None))
    if structured is None:
        structured = read_structured_body(document, metadata, extensions=profile, extension_configs=configs)
    if labels is None:
        labels = collect_labels([metadata], workspace=workspace, rdf_labels=structured.labels)
    elif not catalog_checked:
        # A supplied catalogue does not excuse this document's local conflicts.
        collect_labels([metadata], workspace=workspace)
    analysis = None
    displays = []
    reference_displays = []
    mentions = []
    claim_references = []
    roles = []
    mention_ids = []
    authored_ids = []

    def apply_labels(projection, reference_nodes, bare_nodes, reference_mentions, explicit_nodes, root, decoded):
        nonlocal analysis
        analysis = _analyze_projection(document.source, metadata, projection, structured)
        controlled_nodes = set()
        choices = {}
        positions = {id(part): InlinePosition(index, 0)
                     for container in projection.containers for index, part in enumerate(container.parts)
                     if isinstance(part, SentenceReference)}
        wraps = []
        node_anchors = {}
        for candidate in analysis.candidates:
            if candidate.assertion is None:
                continue
            refs = [reference_nodes[id(part)] for part in candidate.segment.parts
                    if isinstance(part, SentenceReference)]
            first, last = refs[0], refs[-1]
            claim_references.append((candidate.ordinal, reference_mentions[first].ordinal,
                                     reference_mentions[last].ordinal))
            if rdfa or anchors:
                wrapper = Element('span', html_attributes(candidate.assertion.triple) if rdfa else {})
                wraps.append((first, last, wrapper))
                if anchors:
                    node_anchors[wrapper] = f'markdown-ld-assertion-{candidate.ordinal}'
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
        roles.extend('predicate' if 'predicate' in _classes(node) else 'entity' for node in reference_mentions)
        ids = {}
        for node in root.iter() if root is not None else ():
            for key, value in node.attrib.items():
                if key.lower() == 'id':
                    if node in ids:
                        raise AnchorError(f'{document.source}: multiple HTML ID attributes on one element')
                    ids[node] = decoded(value)
        mention_ids.extend(ids.get(node) for node in reference_mentions)
        authored_ids.extend(ids.values())
        if anchors or any(value is not None for value in mention_ids) or any(node in ids for node in explicit_nodes):
            _check_anchor_ids(authored_ids, (), document.source)
        if anchors:
            node_anchors.update((node, f'markdown-ld-mention-{mention.ordinal}')
                                for node, mention in reference_mentions.items())
            first = len(analysis.candidates) + len(structured.assertions) + 1
            node_anchors.update((node, f'markdown-ld-assertion-{i}') for i, node in enumerate(explicit_nodes, first))
        if wraps or node_anchors:
            _mark_occurrences(root, wraps, node_anchors, decoded, document.source, ids)

    html, projection = _convert_sentence_inputs(
        structured.prose, metadata.namespaces, source=document.source, extensions=profile,
        extension_configs=configs, on_project=apply_labels)
    if any(isinstance(item, ProjectionDiagnostic) and item.code == 'raw_html'
           for item in projection.diagnostics):
        if rdfa or anchors:
            raise ValueError(f'{document.source}: raw HTML prevents validated RDFa or anchor rendering')
        body_profile = tuple(name for name in profile if name not in (
            'meta', 'markdown.extensions.meta', 'markdown.extensions.meta:MetaExtension'))
        fallback = render_link_mentions(structured.prose, metadata.namespaces, source=document.source,
                                        extensions=body_profile, extension_configs=configs)
        html = fallback.html
        roles.extend('entity' for item in fallback.mentions)
        mentions.extend(ReferenceMention(document.source, index, 'link', item.destination, item.iri)
                        for index, item in enumerate(fallback.mentions, 1))
    return RenderedStatements(html, analysis, tuple(displays), tuple(reference_displays), tuple(mentions),
                              tuple(claim_references), tuple(roles), tuple(mention_ids), tuple(authored_ids))


def _check_anchor_ids(authored, generated, source):
    seen = set()
    for value in authored:
        if not value or any(c.isspace() or ord(c) < 32 for c in value) or value in seen:
            raise AnchorError(f'{source}: empty, ambiguous or duplicate authored ID {value!r}')
        seen.add(value)
    collisions = seen.intersection(generated)
    if collisions:
        raise AnchorError(f'{source}: occurrence anchor conflicts with authored ID {min(collisions)!r}')


def _mark_occurrences(root, wraps, anchors, decoded, source, authored_ids):
    '''Add optional HTML markup only after validation and display selection.'''
    from markdown.util import HTML_PLACEHOLDER_RE

    parents = {child: parent for parent in root.iter() for child in parent}
    _check_anchor_ids(authored_ids.values(), anchors.values(), source)
    for first, last, wrapper in wraps:
        parent = parents[first]
        children = list(parent)
        left, right = children.index(first), children.index(last)
        tail = last.tail or ''
        punctuation = HTML_PLACEHOLDER_RE.match(tail)
        stop = 1 if tail.startswith('.') else 0
        if punctuation and decoded(punctuation.group()) == '.':
            stop = punctuation.end()
        if not stop:
            raise ValueError(f'{source}: cannot locate the rendered sentence terminator')
        last.tail, wrapper.tail = tail[:stop], tail[stop:]
        for child in children[left:right + 1]:
            parent.remove(child)
            wrapper.append(child)
            parents[child] = wrapper
        parent.insert(left, wrapper)
    for node, anchor in anchors.items():
        if node in authored_ids:
            # Preserve an author's durable ID alongside the compilation-local anchor.
            parent = parents[node]
            index = list(parent).index(node)
            parent.remove(node)
            wrapper = Element('span', {'id': anchor})
            wrapper.tail, node.tail = node.tail, None
            wrapper.append(node)
            parent.insert(index, wrapper)
        else:
            node.set('id', anchor)
