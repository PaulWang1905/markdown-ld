'''Collect authored link wording without substituting labels or asserting facts.'''
from dataclasses import dataclass
from html import unescape
from typing import Iterable, Mapping, Optional, Tuple, Union

from .labels import LabelCandidate, LabelKind
from .namespaces import NamespaceMap
from .python_markdown import LinkDiagnostic, _classes, _install_link_processors
from .python_markdown_fences import check_tab_length, convert_markdown
from .python_markdown_bare import _container, _raw_html_containers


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
                        extension_configs: Optional[Mapping[str, dict]] = None,
                        tab_length: int = 4) -> MarkdownLinkLabels:
    '''Collect plain text/simple emphasis from validated semantic Markdown links.

    Supply original body text and the document's effective language. Missing
    language uses und. Candidate sources use parsed-link ordinals, not file
    offsets. Code, images, blockquotes, and richer inline markup supply no names.
    Links in a paragraph with inline raw HTML or inside Markdown-enabled HTML
    supply no names, with a diagnostic; explicit invalid links still fail
    validation.
    '''
    return _collect_link_labels(text, namespaces, source=source, language=language,
                                extensions=extensions, extension_configs=extension_configs,
                                tab_length=tab_length)


def _collect_link_labels(text: str, namespaces: NamespaceMap, *, source: str,
                         language: Optional[str] = None,
                         extensions: Iterable[str] = (),
                         extension_configs: Optional[Mapping[str, dict]] = None,
                         allow_predicates: bool = False, allow_rdfa: bool = False,
                         tab_length: int = 4) -> MarkdownLinkLabels:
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
    from markdown.extensions.md_in_html import MarkdownInHtmlProcessor
    from markdown.inlinepatterns import HtmlInlineProcessor
    from markdown.treeprocessors import Treeprocessor
    from markdown.util import HTML_PLACEHOLDER_RE, STX, ETX

    converter = markdown.Markdown(extensions=[*extensions, 'attr_list'],
                                  extension_configs=dict(extension_configs or {}),
                                  tab_length=check_tab_length(tab_length))
    # Match render_mentions even without PyMdown's additional escape support.
    converter.ESCAPED_CHARS = [*converter.ESCAPED_CHARS, ':']
    links = _install_link_processors(converter, namespaces, source,
                                     allow_predicates=allow_predicates, allow_rdfa=allow_rdfa)
    entities = {}
    labels = []
    html_placeholders = set()   # raw HTML tags, not character references
    html_roots = set()          # elements built from HTML blocks with Markdown inside
    skipped = False

    def check_predicate_roles(roles, final):
        if 'predicate' in roles and (
                roles.count('predicate') != final.count('predicate')
                or any(role in roles and role not in final for role in ('entity', 'ordinary'))):
            raise ValueError(f'{source}: attribute list overwrote predicate role markers')

    if allow_predicates:
        links.role_checks.append(check_predicate_roles)

    class TrackHtml(HtmlInlineProcessor):
        def handleMatch(self, match, data):
            result = super().handleMatch(match, data)
            if result[0] is not None:
                html_placeholders.add(result[0])
            return result

    class TrackEntities(HtmlInlineProcessor):
        def handleMatch(self, match, data):
            result = super().handleMatch(match, data)
            if result[0] is not None:
                entities[result[0]] = unescape(match.group(1))
            return result

    class TrackHtmlBlocks(MarkdownInHtmlProcessor):
        def run(self, parent, blocks):
            before = len(parent)
            result = super().run(parent, blocks)
            if result:
                html_roots.update(list(parent)[before:])
            return result

    class CollectLabels(Treeprocessor):
        def run(self, root):
            parents = {child: parent for parent in root.iter() for child in parent}
            raw = _raw_html_containers(root, html_placeholders)

            def visit(node):
                nonlocal skipped
                if node in html_roots:
                    # Authored HTML around Markdown supplies no names.
                    skipped = skipped or any(child in links.mentions for child in node.iter())
                    return
                if node.tag in ('blockquote', 'code', 'pre', 'script', 'style'):
                    return
                mention = links.mentions.get(node)
                if mention is not None and _container(node, parents) in raw:
                    skipped = True
                    return
                if mention is not None:
                    if 'predicate' in _classes(node):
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
    convert_markdown(converter, text, source)
    diagnostics = tuple(links.diagnostics)
    if skipped:
        diagnostics = (*diagnostics, LabelDiagnostic(
            source, 'raw_html', 'links beside raw HTML supply no display names'))
    return MarkdownLinkLabels(tuple(labels), diagnostics)
