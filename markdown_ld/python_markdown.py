'''Experimental Markdown reference adapters; not a complete linked-data compiler.'''
import re
from dataclasses import dataclass, field
from html import escape, unescape
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Tuple, Union
from xml.etree.ElementTree import Element

from .labels import LabelCatalog, LabelChoice
from .rdfa import install_rdfa
from .python_markdown_fences import convert_markdown, install_fence_fallback
from .namespaces import NamespaceError, NamespaceMap
from .python_markdown_bare import BareDiagnostic, _install_bare_processors, _raw_html_diagnostic


_SCHEME = re.compile(r'^([A-Za-z][A-Za-z0-9_.+-]*):')
_ORDINARY_SCHEMES = frozenset(('http', 'https', 'mailto', 'tel', 'urn'))
_ROLE_MARKERS = ('predicate', 'entity', 'ordinary')


def _classes(node):
    '''Return class tokens; attr_list may store a valueless ``class`` as None.'''
    return (node.get('class') or '').split()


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


@dataclass(frozen=True)
class ReferenceMention:
    '''One semantic reference in tree order; ordinal is not an original-file range.

    kind is 'bare' or 'link'. label records an automatic bare-label choice;
    explicit link wording stays in the HTML and has no automatic label choice.
    '''

    source: str
    ordinal: int
    kind: str
    spelling: str
    iri: str
    label: Optional[LabelChoice] = None


@dataclass(frozen=True)
class MarkdownReferences:
    html: str
    mentions: Tuple[ReferenceMention, ...]
    diagnostics: Tuple[Union[LinkDiagnostic, BareDiagnostic], ...]


@dataclass
class _LinkState:
    mentions: Dict[Element, LinkMention] = field(default_factory=dict)
    diagnostics: List[LinkDiagnostic] = field(default_factory=list)
    rdfa: dict = field(default_factory=dict)
    # Role markers as authored in attribute lists, before later classes apply.
    roles: Dict[Element, List[str]] = field(default_factory=dict)
    # Called with (authored roles, final classes) after each attribute list.
    role_checks: List[Callable[[List[str], List[str]], None]] = field(default_factory=list)


def _semantic(destination, namespaces):
    prefix, colon, _ = destination.partition(':')
    return destination.startswith(':') or bool(colon and prefix in namespaces.bindings)


def _resolve_link(original, destination, classes, namespaces, source, index, *,
                  allow_predicates=False):
    if 'predicate' in classes and not allow_predicates:
        raise MarkdownLinkError('predicate markers require sentence extraction, '
                                'which this adapter does not implement', source, index)
    if 'predicate' in classes and classes.intersection(('entity', 'ordinary')):
        raise MarkdownLinkError('predicate marker conflicts with entity or ordinary', source, index)
    if {'ordinary', 'entity'} <= classes:
        raise MarkdownLinkError('ordinary and entity markers conflict', source, index)
    if 'ordinary' in classes:
        return None, None
    explicit = 'entity' in classes or 'predicate' in classes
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

    converter = markdown.Markdown(extensions=[*extensions, 'attr_list'],
                                  extension_configs=dict(extension_configs or {}))
    state = _install_link_processors(converter, namespaces, source)
    html = convert_markdown(converter, text, source)
    return MarkdownLinks(html, tuple(state.mentions.values()), tuple(state.diagnostics))


def _install_link_processors(converter, namespaces, source, *, allow_predicates=False, allow_rdfa=False):
    '''Attach one conversion's link handlers and return their state.

    Attribute lists apply in order, so ``class=`` can replace an earlier
    ``.ordinary`` or ``.entity``. Authored roles are recorded first and every
    link must keep them; callers add stricter checks through ``role_checks``.
    '''
    from markdown.extensions.attr_list import AttrListTreeprocessor, get_attrs_and_remainder
    from markdown.treeprocessors import Treeprocessor

    original_destinations = {}
    install_fence_fallback(converter, source)
    state = _LinkState()
    state.rdfa = install_rdfa(converter, namespaces, source, allow_rdfa)

    class TrackRoles(AttrListTreeprocessor):
        def assign_attrs(self, node, attrs_string, *, strict=False):
            attrs, remainder = get_attrs_and_remainder(attrs_string)
            roles = state.roles.setdefault(node, [])
            if not (strict and remainder):
                roles.extend(marker for key, value in attrs if key in ('.', 'class')
                             for marker in (value or '').split() if marker in _ROLE_MARKERS)
            result = super().assign_attrs(node, attrs_string, strict=strict)
            for check in state.role_checks:
                check(roles, _classes(node))
            return result

    class CaptureDestinations(Treeprocessor):
        def run(self, root):
            decode = self.md.treeprocessors['unescape'].unescape
            # The private tag lets ordinary bare references be parsed inside the
            # authored sentence without enabling expansion in every HTML span.
            for element in state.rdfa:
                element.tag = 'span'
            for element in root.iter('a'):
                original_destinations[element] = unescape(decode(element.get('href', '')))

    class ResolveLinks(Treeprocessor):
        def run(self, root):
            for index, element in enumerate(root.iter('a'), 1):
                if element not in original_destinations:
                    raise MarkdownLinkError('link was introduced after destination capture',
                                            source, index)
                # attr_list preserves key case, while HTML folds attribute names.
                for key in element.keys():
                    name = key.lower()
                    if name in ('href', 'class') and key != name:
                        raise MarkdownLinkError(f'link {name} attribute must be written in lowercase',
                                                source, index)
                href = element.get('href', '')
                if href is None:
                    raise MarkdownLinkError('link href attribute requires a destination', source, index)
                destination = unescape(href)
                markers = _classes(element)
                if any(role not in markers for role in state.roles.get(element, ())):
                    raise MarkdownLinkError('attribute list overwrote link role markers; '
                                            'add other classes with .name', source, index)
                if allow_predicates and markers.count('predicate') > 1:
                    raise MarkdownLinkError('expected exactly one predicate marker', source, index)
                classes = set(markers)
                mention, diagnostic = _resolve_link(
                    original_destinations[element], destination, classes, namespaces, source, index,
                    allow_predicates=allow_predicates)
                if mention is not None:
                    # Python-Markdown preserves existing entity references during
                    # serialization. Escape literal ampersands first so the HTML
                    # destination decodes to the exact IRI, even if it contains '&amp;'.
                    element.set('href', escape(mention.iri, quote=False))
                    state.mentions[element] = mention
                if diagnostic is not None:
                    state.diagnostics.append(diagnostic)

    # Capture after inline parsing but before attr_list; resolve after unescaping.
    # These stages are checked below and exercised with Oxie's extension profile.
    processors = converter.treeprocessors
    if type(processors['attr_list']) is not AttrListTreeprocessor:
        raise ValueError('unsupported Markdown attribute processor for linked-data links')
    processors.register(TrackRoles(converter), 'attr_list', 8)
    processors.register(CaptureDestinations(converter), 'linked_data_capture', 9)
    processors.register(ResolveLinks(converter), 'linked_data_resolve', -1)
    stages = ('inline', 'linked_data_capture', 'attr_list', 'unescape', 'linked_data_resolve')
    positions = [processors.get_index_for_name(name) for name in stages]
    if positions != sorted(positions):
        raise ValueError('unsupported Markdown tree-processor order for linked-data links')
    return state


def render_mentions(text: str, namespaces: NamespaceMap, *, source: str,
                    labels: Optional[LabelCatalog] = None,
                    language: Optional[str] = None,
                    workspace_language: Optional[str] = None,
                    extensions: Iterable[str] = (),
                    extension_configs: Optional[Mapping[str, dict]] = None) -> MarkdownReferences:
    '''Render bare and labelled references together from the same source snapshot.

    Bare references use the supplied catalogue; labelled links keep their wording.
    Inline raw HTML disables bare processing for this document, with a diagnostic,
    while labelled links remain validated and resolved. No triples are asserted.
    '''
    if not isinstance(text, str):
        raise TypeError('text must be a string snapshot')
    if not isinstance(namespaces, NamespaceMap):
        raise TypeError('namespaces must be a NamespaceMap')
    if not isinstance(source, str) or not source.strip():
        raise ValueError('source must be a nonempty string identifier')
    if labels is None:
        labels = LabelCatalog()
    if not isinstance(labels, LabelCatalog):
        raise TypeError('labels must be a LabelCatalog')

    import markdown
    from markdown.treeprocessors import Treeprocessor

    profile = tuple(extensions)
    converter = markdown.Markdown(extensions=[*profile, 'attr_list'],
                                  extension_configs=dict(extension_configs or {}))
    links = _install_link_processors(converter, namespaces, source)
    bare = _install_bare_processors(converter, namespaces, source, labels,
                                    language, workspace_language)
    mentions = []

    class CollectReferences(Treeprocessor):
        def run(self, root):
            for node in root.iter():
                if node in links.mentions:
                    item = links.mentions[node]
                    mentions.append(ReferenceMention(source, len(mentions) + 1, 'link',
                                                      item.destination, item.iri))
                elif node in bare.mentions:
                    item = bare.mentions[node]
                    mentions.append(ReferenceMention(source, len(mentions) + 1, 'bare',
                                                      item.spelling, item.iri, item.label))

    converter.treeprocessors.register(CollectReferences(converter), 'reference_mentions', -3)
    html = convert_markdown(converter, text, source)
    if bare.inline_html:
        # Reparse the original snapshot with only link processing. Discard the
        # first pass's records, diagnostics, and substitutions as one unit.
        fallback = render_link_mentions(text, namespaces, source=source, extensions=profile,
                                        extension_configs=extension_configs)
        references = tuple(ReferenceMention(source, index, 'link', item.destination, item.iri)
                           for index, item in enumerate(fallback.mentions, 1))
        return MarkdownReferences(fallback.html, references,
                                  (*fallback.diagnostics, _raw_html_diagnostic(source)))
    if bare.errors:
        raise next(iter(bare.errors.values()))
    diagnostics = (*links.diagnostics, *(bare.diagnostics[key] for key in sorted(bare.diagnostics)))
    return MarkdownReferences(html, tuple(mentions), diagnostics)
