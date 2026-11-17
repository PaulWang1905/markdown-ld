'''Collect authored link wording without substituting labels or asserting facts.'''
from dataclasses import dataclass
from html import unescape
from typing import Iterable, Mapping, Optional, Tuple, Union

from .labels import LabelCandidate, LabelKind
from .namespaces import NamespaceMap
from .python_markdown import LinkDiagnostic, _install_link_processors


@dataclass(frozen=True)
class LabelDiagnostic:
    source: str
    code: str
    message: str


@dataclass(frozen=True)
class MarkdownLinkLabels:
    labels: Tuple[LabelCandidate, ...]
    diagnostics: Tuple[Union[LinkDiagnostic, LabelDiagnostic], ...]


def collect_link_labels(text: str, namespaces: NamespaceMap, *, source: str,
                        language: Optional[str] = None,
                        extensions: Iterable[str] = (),
                        extension_configs: Optional[Mapping[str, dict]] = None) -> MarkdownLinkLabels:
    '''Collect plain text/simple emphasis from validated semantic Markdown links.

    Supply original body text and the document's effective language. Missing
    language uses und. Candidate sources use parsed-link ordinals, not file
    offsets. Code, images, blockquotes, and richer inline markup supply no names.
    Inline raw HTML or Markdown-enabled HTML disables learning for the document,
    with a diagnostic; explicit invalid links still fail validation.
    '''
    return _collect_link_labels(text, namespaces, source=source, language=language,
                                extensions=extensions, extension_configs=extension_configs)


def _collect_link_labels(text: str, namespaces: NamespaceMap, *, source: str,
                         language: Optional[str] = None,
                         extensions: Iterable[str] = (),
                         extension_configs: Optional[Mapping[str, dict]] = None,
                         allow_predicates: bool = False) -> MarkdownLinkLabels:
    '''Optionally skip predicate wording when preparing sentence-document labels.

    The caller validates document activation. This pass validates link roles and
    destinations, not sentence grammar; analysis/rendering still checks claims.
    '''
    if not isinstance(text, str):
        raise TypeError('text must be a string snapshot')
    if not isinstance(namespaces, NamespaceMap):
        raise TypeError('namespaces must be a NamespaceMap')
    if not isinstance(source, str) or not source.strip():
        raise ValueError('source must be a nonempty string identifier')
    if language is not None and (not isinstance(language, str) or not language.strip()):
        raise ValueError('language must be a nonempty validated language tag or None')

    import markdown
    from markdown.extensions.attr_list import AttrListTreeprocessor, get_attrs_and_remainder
    from markdown.extensions.md_in_html import MarkdownInHtmlProcessor
    from markdown.inlinepatterns import HtmlInlineProcessor
    from markdown.treeprocessors import Treeprocessor
    from markdown.util import HTML_PLACEHOLDER_RE, STX, ETX

    converter = markdown.Markdown(extensions=[*extensions, 'attr_list'],
                                  extension_configs=dict(extension_configs or {}))
    # Match render_mentions even without PyMdown's additional escape support.
    converter.ESCAPED_CHARS = [*converter.ESCAPED_CHARS, ':']
    links = _install_link_processors(converter, namespaces, source,
                                     allow_predicates=allow_predicates)
    entities = {}
    labels = []
    raw_html = False
    authored_roles = {}

    class TrackPredicateRoles(AttrListTreeprocessor):
        def assign_attrs(self, node, attrs_string, *, strict=False):
            attrs, remainder = get_attrs_and_remainder(attrs_string)
            if not (strict and remainder):
                roles = authored_roles.setdefault(node, [])
                roles.extend(marker for key, value in attrs if key in ('.', 'class')
                             for marker in value.split() if marker in ('predicate', 'entity', 'ordinary'))
            result = super().assign_attrs(node, attrs_string, strict=strict)
            roles = authored_roles.get(node, ())
            final = node.get('class', '').split()
            if 'predicate' in roles and (
                    roles.count('predicate') != final.count('predicate')
                    or any(role in roles and role not in final for role in ('entity', 'ordinary'))):
                raise ValueError(f'{source}: attribute list overwrote predicate role markers')
            return result

    if allow_predicates:
        if type(converter.treeprocessors['attr_list']) is not AttrListTreeprocessor:
            raise ValueError('unsupported Markdown attribute processor for sentence label collection')
        converter.treeprocessors.register(TrackPredicateRoles(converter), 'attr_list', 8)

    class TrackHtml(HtmlInlineProcessor):
        def handleMatch(self, match, data):
            nonlocal raw_html
            result = super().handleMatch(match, data)
            if result[0] is not None:
                raw_html = True
            return result

    class TrackEntities(HtmlInlineProcessor):
        def handleMatch(self, match, data):
            result = super().handleMatch(match, data)
            if result[0] is not None:
                entities[result[0]] = unescape(match.group(1))
            return result

    class TrackHtmlBlocks(MarkdownInHtmlProcessor):
        def run(self, parent, blocks):
            nonlocal raw_html
            result = super().run(parent, blocks)
            if result:
                raw_html = True
            return result

    class CollectLabels(Treeprocessor):
        def run(self, root):
            def visit(node):
                if node.tag in ('blockquote', 'code', 'pre', 'script', 'style'):
                    return
                mention = links.mentions.get(node)
                if mention is not None:
                    if 'predicate' in node.get('class', '').split():
                        return
                    # Only these descendants have a supported plain-text reading.
                    if any(child.tag not in ('em', 'strong') for child in node.iter()
                           if child is not node):
                        return
                    text = ''.join(node.itertext())
                    # Decode only captured character references, once. Other
                    # placeholders may represent HTML or extension-generated data.
                    text = HTML_PLACEHOLDER_RE.sub(
                        lambda match: entities.get(match.group(), match.group()), text)
                    if STX in text or ETX in text:
                        return
                    text = ' '.join(text.split())
                    if text:
                        labels.append(LabelCandidate(
                            mention.iri, text, language.lower() if language is not None else 'und',
                            LabelKind.OCCURRENCE, f'{source}:link:{mention.link_index}'))
                    return
                for child in node:
                    visit(child)
            visit(root)

    patterns = converter.inlinePatterns
    for name, processor, priority in (('html', TrackHtml, 90), ('entity', TrackEntities, 80)):
        if type(patterns[name]) is not HtmlInlineProcessor:
            raise ValueError(f'unsupported Markdown {name} processor for link labels')
        patterns.register(processor(patterns[name].pattern, converter), name, priority)
    blocks = converter.parser.blockprocessors
    if 'markdown_block' in blocks:
        if type(blocks['markdown_block']) is not MarkdownInHtmlProcessor:
            raise ValueError('unsupported Markdown HTML block processor for link labels')
        blocks.register(TrackHtmlBlocks(converter.parser), 'markdown_block', 105)
    converter.treeprocessors.register(CollectLabels(converter), 'linked_data_labels', -2)
    converter.convert(text)
    diagnostics = tuple(links.diagnostics)
    if raw_html:
        return MarkdownLinkLabels((), (*diagnostics, LabelDiagnostic(
            source, 'raw_html', 'raw HTML disables link-label learning for this document')))
    return MarkdownLinkLabels(tuple(labels), diagnostics)
