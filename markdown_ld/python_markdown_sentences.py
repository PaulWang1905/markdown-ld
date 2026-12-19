'''Project original Markdown into container inputs; no segmentation or assertions.'''
import re
from copy import deepcopy
from dataclasses import dataclass
from html import unescape
from typing import Iterable, Mapping, Optional, Tuple, Union

from .labels import LabelCatalog
from .namespaces import NamespaceMap
from .python_markdown import LinkDiagnostic, ReferenceMention, _classes, _install_link_processors
from .python_markdown_bare import BareDiagnostic, _install_bare_processors
from .rdfa import RdfaError, html_attributes, validate_wording
from .segmentation import SegmentationError, segment_sentences
from .statements import IriTriple
from .sentences import ReferenceOrigin, SentencePart, SentenceReference, UnsupportedInline
from .python_markdown_fences import convert_markdown


# Words that usually deny an explicitly asserted RDFa clause. Contractions such
# as "isn't" never reach this check: the clause validator refuses them.
_NEGATIONS = frozenset(('not', 'never', 'no', 'nobody', 'none', 'nothing', 'neither', 'nor', 'nowhere', 'cannot'))


@dataclass(frozen=True)
class SentenceContainer:
    '''One complete prose container/run, potentially containing several sentences.

    ordinal identifies this projection only; it is not a sentence or file offset.
    '''

    source: str
    ordinal: int
    context: str
    parts: Tuple[SentencePart, ...]


@dataclass(frozen=True)
class ProjectionDiagnostic:
    source: str
    code: str
    message: str


@dataclass(frozen=True)
class MarkdownSentenceInputs:
    containers: Tuple[SentenceContainer, ...]
    diagnostics: Tuple[Union[LinkDiagnostic, BareDiagnostic, ProjectionDiagnostic], ...] = ()
    rdfa: Tuple[IriTriple, ...] = ()


class SentenceProjectionError(ValueError):
    '''Explicit statement markup cannot be represented by this projection.'''

    def __init__(self, message: str, source: str):
        self.source = source
        super().__init__(f'{source}: {message}')


def project_sentence_inputs(text: str, namespaces: NamespaceMap, *, source: str,
                            extensions: Iterable[str] = (),
                            extension_configs: Optional[Mapping[str, dict]] = None
                            ) -> MarkdownSentenceInputs:
    '''Project a body snapshot with authored wording and protected-node barriers.

    Metadata is already separate, so the standard meta extension is omitted.
    Names, not reusable extension instances, select fresh parser extensions.
    No catalogue labels, HTML output, file access, or assertions are produced.
    Raw HTML disables the whole projection; marked predicates then fail rather
    than disappear. Custom parser profiles require their own compatibility tests.
    Reference origins preserve bare/link kind and token/decoded-destination
    spelling. They do not retain authored nodes or original Markdown offsets.
    '''
    _, projection = _convert_sentence_inputs(text, namespaces, source=source, extensions=extensions,
                                             extension_configs=extension_configs)
    return projection


def _convert_sentence_inputs(text, namespaces, *, source, extensions=(),
                             extension_configs=None, on_project=None):
    '''Private hook with live projected references and all parser-recognized bare nodes.

    The caller validates the projection before editing either set of nodes.
    Bare nodes also include references inside emphasis and other containers not
    representable as statement slots. The final map contains every semantic
    reference in tree order. Raw HTML supplies no editable nodes or references.
    '''
    if not isinstance(text, str):
        raise TypeError('text must be a string snapshot')
    if not isinstance(namespaces, NamespaceMap):
        raise TypeError('namespaces must be a NamespaceMap')
    if not isinstance(source, str) or not source.strip():
        raise ValueError('source must be a nonempty string identifier')
    if isinstance(extensions, str):
        raise TypeError('extensions must be an iterable of extension names')
    profile = tuple(extensions)
    if any(not isinstance(name, str) or not name.strip() for name in profile):
        raise TypeError('extensions must contain nonempty names, not instances')
    if extension_configs is not None and not isinstance(extension_configs, Mapping):
        raise TypeError('extension_configs must be a mapping or None')
    profile = tuple(name for name in profile if name not in (
        'meta', 'markdown.extensions.meta', 'markdown.extensions.meta:MetaExtension'))

    import markdown
    from markdown.extensions.md_in_html import HtmlBlockPreprocessor as ExtraHtmlBlocks
    from markdown.inlinepatterns import HtmlInlineProcessor
    from markdown.preprocessors import HtmlBlockPreprocessor, Preprocessor
    from markdown.treeprocessors import Treeprocessor
    from markdown.util import HTML_PLACEHOLDER_RE, STX, ETX

    converter = markdown.Markdown(extensions=[*profile, 'attr_list'],
                                  extension_configs=deepcopy(dict(extension_configs or {})))
    links = _install_link_processors(converter, namespaces, source, allow_predicates=True, allow_rdfa=True)
    bare = _install_bare_processors(converter, namespaces, source, LabelCatalog(), None, None)
    explicit = []
    explicit_nodes = []
    wording_diagnostics = []
    entities = {}
    containers = []
    reference_nodes = {}
    mentions = {}
    projection = None
    represented_predicates = set()
    raw_blocks = False
    html_blocks = converter.preprocessors['html_block']
    if type(html_blocks) not in (HtmlBlockPreprocessor, ExtraHtmlBlocks):
        raise ValueError('unsupported Markdown HTML block processor for sentence projection')

    class TrackBlocks(Preprocessor):
        def run(self, lines):
            nonlocal raw_blocks
            before = len(self.md.htmlStash.rawHtmlBlocks)
            result = html_blocks.run(lines)
            raw_blocks = raw_blocks or len(self.md.htmlStash.rawHtmlBlocks) > before
            return result

    class TrackEntities(HtmlInlineProcessor):
        def handleMatch(self, match, data):
            result = super().handleMatch(match, data)
            if result[0] is not None:
                entities[result[0]] = unescape(match.group(1))
            return result

    def check_predicate_roles(roles, final):
        if 'predicate' in roles and (
                roles.count('predicate') != final.count('predicate')
                or any(role in roles and role not in final for role in ('entity', 'ordinary'))):
            raise SentenceProjectionError('attribute list overwrote predicate role markers', source)

    links.role_checks.append(check_predicate_roles)

    def decoded(value):
        return HTML_PLACEHOLDER_RE.sub(
            lambda match: entities.get(match.group(), match.group()), value or '')

    def reference(node, value):
        # Value-equal references can be distinct occurrences. Keep object identity.
        reference_nodes[id(value)] = node
        return [value]

    def inline(node):
        mention = links.mentions.get(node)
        if mention is not None:
            predicate = 'predicate' in _classes(node)
            wording = decoded(''.join(node.itertext()))
            if (not wording.strip() or STX in wording or ETX in wording
                    or any(child.tag not in ('em', 'strong') for child in node.iter()
                           if child is not node)):
                if predicate:
                    raise SentenceProjectionError('predicate label contains unsupported content', source)
                return [UnsupportedInline('link_label')]
            if predicate:
                represented_predicates.add(node)
            return reference(node, SentenceReference(mention.iri, wording, 'predicate' if predicate else 'entity',
                                                      ReferenceOrigin('link', mention.destination)))
        if node in bare.mentions:
            mention = bare.mentions[node]
            return reference(node, SentenceReference(mention.iri, mention.spelling,
                                                      origin=ReferenceOrigin('bare', mention.spelling)))
        return [UnsupportedInline('ordinary_link' if node.tag == 'a' else node.tag)]

    def text_parts(value):
        value = decoded(value)
        if STX in value or ETX in value:
            return [UnsupportedInline('parser_placeholder')]
        return [value] if value else []

    def emit(parts, context, blocked):
        if not any(not isinstance(part, str) or part.strip() for part in parts):
            return
        if blocked:
            parts = [UnsupportedInline('container:' + blocked), *parts]
        containers.append(SentenceContainer(source, len(containers) + 1, context, tuple(parts)))

    def finish(root=None):
        nonlocal projection
        if raw_blocks or bare.inline_html:
            projection = MarkdownSentenceInputs((), (*links.diagnostics, ProjectionDiagnostic(
                source, 'raw_html', 'raw HTML disables sentence projection for this document')))
        else:
            if bare.errors:
                raise next(iter(bare.errors.values()))
            projection = MarkdownSentenceInputs(tuple(containers), (
                *links.diagnostics, *(bare.diagnostics[key] for key in sorted(bare.diagnostics)),
                *wording_diagnostics), tuple(explicit))
        if on_project is not None:
            if raw_blocks or bare.inline_html:
                on_project(projection, {}, {}, {}, (), root, decoded)
            else:
                on_project(projection, reference_nodes, bare.mentions, mentions, explicit_nodes, root, decoded)

    class ProjectContainers(Treeprocessor):
        def run(self, root):
            predicate_nodes = set()
            for node in root.iter():
                if node in links.mentions:
                    item = links.mentions[node]
                    mentions[node] = ReferenceMention(source, len(mentions) + 1, 'link',
                                                       item.destination, item.iri)
                elif node in bare.mentions:
                    item = bare.mentions[node]
                    mentions[node] = ReferenceMention(source, len(mentions) + 1, 'bare',
                                                       item.spelling, item.iri, item.label)
                rdfa_keys = {key.lower() for key in node.attrib} & {
                    'about', 'property', 'resource', 'rel', 'rev', 'typeof',
                    'datatype', 'content', 'vocab', 'prefix', 'inlist'}
                if node in links.rdfa:
                    triple, anchor = links.rdfa[node]
                    if node.attrib != html_attributes(triple, anchor):
                        raise RdfaError(f'{source}: attribute list changed an explicit RDFa span')
                elif rdfa_keys:
                    raise SentenceProjectionError('RDFa attributes require a complete explicit sentence span',
                                                  source)
                if 'predicate' in _classes(node):
                    if node.tag != 'a' or node not in links.mentions:
                        raise SentenceProjectionError('predicate marker must belong to a semantic link',
                                                      source)
                    predicate_nodes.add(node)
            if raw_blocks or bare.inline_html:
                if links.rdfa:
                    raise RdfaError(f'{source}: raw HTML prevents validation of RDFa sentences')
                if predicate_nodes:
                    raise SentenceProjectionError('raw HTML prevents validation of marked predicates',
                                                  source)
                finish()
                return

            prose = {'p': None, 'td': 'table_cell', 'th': 'table_cell',
                     **{f'h{level}': 'heading' for level in range(1, 7)}}
            blocks = set(prose) | {'ul', 'ol', 'blockquote', 'pre', 'hr', 'div', 'dl'}

            def visit(node, context='paragraph', blocked=''):
                if node.tag == 'blockquote':
                    context = 'blockquote'
                elif node.tag == 'li' and context != 'blockquote':
                    context = 'list_item'
                if node.tag in prose or node.tag == 'li':
                    context = prose.get(node.tag) or context
                    parts = text_parts(node.text)
                    for index, child in enumerate(node):
                        if child in links.rdfa:
                            if blocked or context not in ('paragraph', 'list_item', 'blockquote'):
                                raise RdfaError(f'{source}: unsupported RDFa sentence container')
                            if any(n is not child and (n.tag not in ('a', 'em', 'strong', 'span')
                                   or n in links.rdfa or n in predicate_nodes)
                                   for n in child.iter()):
                                raise RdfaError(f'{source}: nested or unsupported RDFa sentence markup')
                            if parts and any(not isinstance(p, str) or p.strip() for p in parts):
                                try:
                                    segment_sentences(parts, language='en')
                                except SegmentationError as error:
                                    raise RdfaError(f'{source}: preceding prose qualifies the RDFa sentence') from error
                                if not isinstance(parts[-1], str) or not parts[-1][-1:].isspace():
                                    raise RdfaError(f'{source}: missing RDFa sentence boundary')
                            if (child.tail and not child.tail[0].isspace()) or (not child.tail and index + 1 < len(node)):
                                raise RdfaError(f'{source}: missing RDFa sentence boundary')
                            wording = decoded(''.join(child.itertext()))
                            validate_wording(wording, source)
                            if _NEGATIONS.intersection(re.findall(r'[^\W\d_]+', wording.lower())):
                                wording_diagnostics.append(ProjectionDiagnostic(source, 'rdfa_wording',
                                    'negative wording in an explicitly asserted positive RDFa triple'))
                            explicit.append(links.rdfa[child][0])
                            explicit_nodes.append(child)
                            emit(parts, context, blocked)
                            parts = []
                        elif node.tag == 'li' and child.tag in blocks:
                            emit(parts, context, blocked)
                            parts = []
                            visit(child, context, blocked)
                        else:
                            parts.extend(inline(child))
                        parts.extend(text_parts(child.tail))
                    emit(parts, context, blocked)
                    return
                if node.tag == 'pre':
                    return
                if node is not root and node.tag not in (
                        'ul', 'ol', 'blockquote', 'table', 'thead', 'tbody', 'tfoot', 'tr'):
                    blocked = blocked or node.tag
                for child in node:
                    visit(child, context, blocked)

            visit(root)
            if len(explicit) != len(links.rdfa):
                raise RdfaError(f'{source}: RDFa sentence is nested inside unsupported markup')
            if predicate_nodes - represented_predicates:
                raise SentenceProjectionError('predicate marker is inside unsupported content', source)
            finish(root)

    if type(converter.inlinePatterns['entity']) is not HtmlInlineProcessor:
        raise ValueError('unsupported Markdown entity processor for sentence projection')
    converter.inlinePatterns.register(
        TrackEntities(converter.inlinePatterns['entity'].pattern, converter), 'entity', 80)
    converter.preprocessors.register(TrackBlocks(converter), 'html_block', 20)
    converter.treeprocessors.register(ProjectContainers(converter), 'sentence_inputs', -3)
    html = convert_markdown(converter, text, source)
    if projection is None:
        # Markdown returns early for an empty/whitespace-only body.
        finish()
    return html, projection
