'''Experimental labelled-link adapter; not a complete linked-data compiler.'''
import re
from dataclasses import dataclass
from html import escape, unescape
from typing import Iterable, Mapping, Optional, Tuple

from .namespaces import NamespaceError, NamespaceMap


_SCHEME = re.compile(r'^([A-Za-z][A-Za-z0-9_.+-]*):')
_ORDINARY_SCHEMES = frozenset(('http', 'https', 'mailto', 'tel', 'urn'))


class MarkdownLinkError(ValueError):
    '''An explicit semantic link cannot be interpreted consistently.'''

    def __init__(self, message: str, source: str, link_index: int):
        self.source = source
        self.link_index = link_index
        super().__init__(f'{source}: parsed link {link_index}: {message}')


@dataclass(frozen=True)
class LinkMention:
    '''One rendered link occurrence; link_index is not a source offset.'''

    source: str
    link_index: int
    destination: str
    iri: str


@dataclass(frozen=True)
class LinkDiagnostic:
    source: str
    link_index: int
    destination: str
    message: str


@dataclass(frozen=True)
class MarkdownLinks:
    html: str
    mentions: Tuple[LinkMention, ...]
    diagnostics: Tuple[LinkDiagnostic, ...]


def _semantic(destination, namespaces):
    prefix, colon, _ = destination.partition(':')
    return destination.startswith(':') or bool(colon and prefix in namespaces.bindings)


def _resolve_link(original, destination, classes, namespaces, source, index):
    if 'predicate' in classes:
        raise MarkdownLinkError('predicate markers require sentence extraction, '
                                'which this adapter does not implement', source, index)
    if {'ordinary', 'entity'} <= classes:
        raise MarkdownLinkError('ordinary and entity markers conflict', source, index)
    if 'ordinary' in classes:
        return None, None
    explicit = 'entity' in classes
    if original != destination and (
            explicit or _semantic(original, namespaces) or _semantic(destination, namespaces)):
        raise MarkdownLinkError('attribute list changed a semantic link destination', source, index)
    if explicit or _semantic(destination, namespaces):
        try:
            iri = namespaces.expand(destination)
        except NamespaceError as error:
            raise MarkdownLinkError(str(error), source, index) from error
        return LinkMention(source, index, destination, iri), None
    scheme = _SCHEME.match(destination)
    if scheme and scheme.group(1).lower() not in _ORDINARY_SCHEMES:
        return None, LinkDiagnostic(source, index, destination,
                                    f'unknown prefix or URI scheme {scheme.group(1)!r}')
    return None, None


def render_link_mentions(text: str, namespaces: NamespaceMap, *, source: str,
                         extensions: Iterable[str] = (),
                         extension_configs: Optional[Mapping[str, dict]] = None) -> MarkdownLinks:
    '''Render labelled Markdown links and return mention records, without RDF.

    Callers explicitly select this prototype and supply their Markdown profile.
    Attribute lists are always enabled for entity/ordinary markers. Bare IDs,
    labels collected across documents, sentence assertions, and original-source
    ranges are not implemented. Parsed link ordinals only identify occurrences
    in this conversion. A fresh converter prevents state leaking between calls.
    '''
    if not isinstance(text, str):
        raise TypeError('text must be a string snapshot')
    if not isinstance(namespaces, NamespaceMap):
        raise TypeError('namespaces must be a NamespaceMap')
    if not isinstance(source, str) or not source.strip():
        raise ValueError('source must be a nonempty string identifier')

    import markdown
    from markdown.treeprocessors import Treeprocessor

    converter = markdown.Markdown(extensions=[*extensions, 'attr_list'],
                                  extension_configs=dict(extension_configs or {}))
    original_destinations = {}
    mentions = []
    diagnostics = []

    class CaptureDestinations(Treeprocessor):
        def run(self, root):
            decode = self.md.treeprocessors['unescape'].unescape
            for element in root.iter('a'):
                original_destinations[element] = unescape(decode(element.get('href', '')))

    class ResolveLinks(Treeprocessor):
        def run(self, root):
            for index, element in enumerate(root.iter('a'), 1):
                if element not in original_destinations:
                    raise MarkdownLinkError('link was introduced after destination capture',
                                            source, index)
                destination = unescape(element.get('href', ''))
                classes = set(element.get('class', '').split())
                mention, diagnostic = _resolve_link(
                    original_destinations[element], destination, classes, namespaces, source, index)
                if mention is not None:
                    # Python-Markdown preserves existing entity references during
                    # serialization. Escape literal ampersands first so the HTML
                    # destination decodes to the exact IRI, even if it contains '&amp;'.
                    element.set('href', escape(mention.iri, quote=False))
                    mentions.append(mention)
                if diagnostic is not None:
                    diagnostics.append(diagnostic)

    # Capture after inline parsing but before attr_list; resolve after unescaping.
    # These stages are checked below and exercised with Oxie's extension profile.
    processors = converter.treeprocessors
    processors.register(CaptureDestinations(converter), 'linked_data_capture', 9)
    processors.register(ResolveLinks(converter), 'linked_data_resolve', -1)
    stages = ('inline', 'linked_data_capture', 'attr_list', 'unescape', 'linked_data_resolve')
    positions = [processors.get_index_for_name(name) for name in stages]
    if positions != sorted(positions):
        raise ValueError('unsupported Markdown tree-processor order for linked-data links')
    html = converter.convert(text)
    return MarkdownLinks(html, tuple(mentions), tuple(diagnostics))
