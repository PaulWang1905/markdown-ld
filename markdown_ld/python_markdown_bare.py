'''Experimental bare-reference rendering using public Python-Markdown hooks.'''
import re
from dataclasses import dataclass, field
from html import escape
from typing import Dict, Iterable, Mapping, Optional, Tuple
from xml.etree.ElementTree import Element

from .bare import _OPEN, _iter_bare_candidates
from .labels import LabelCatalog, LabelChoice
from .namespaces import NamespaceError, NamespaceMap
from .python_markdown_fences import convert_markdown


_START = r'(?<![^\s' + re.escape(''.join(sorted(_OPEN))) + r'])(?:[A-Za-z][A-Za-z0-9_-]*)?:'
_URL = re.compile(r'\b(?:https?://|mailto:|tel:|urn:)[^\s<>\x02\x03]+', re.IGNORECASE)


class MarkdownBareError(ValueError):
    '''A bare reference explicitly requests an unavailable namespace.'''

    def __init__(self, message: str, source: str, spelling: str):
        self.source = source
        self.spelling = spelling
        super().__init__(f'{source}: {spelling!r}: {message}')


@dataclass(frozen=True)
class BareMention:
    '''An occurrence in rendered-tree order; ordinal is not a source offset.'''

    source: str
    ordinal: int
    spelling: str
    iri: str
    label: LabelChoice


@dataclass(frozen=True)
class BareDiagnostic:
    source: str
    code: str
    spelling: str
    message: str


@dataclass(frozen=True)
class BareMarkdown:
    html: str
    mentions: Tuple[BareMention, ...]
    diagnostics: Tuple[BareDiagnostic, ...]


@dataclass
class _BareState:
    mentions: Dict[Element, BareMention] = field(default_factory=dict)
    diagnostics: Dict[Tuple[str, str], BareDiagnostic] = field(default_factory=dict)
    errors: Dict[str, MarkdownBareError] = field(default_factory=dict)
    inline_html: bool = False


def render_bare_mentions(text: str, namespaces: NamespaceMap, *, source: str,
                         labels: Optional[LabelCatalog] = None,
                         language: Optional[str] = None,
                         workspace_language: Optional[str] = None,
                         extensions: Iterable[str] = (),
                         extension_configs: Optional[Mapping[str, dict]] = None) -> BareMarkdown:
    '''Render bare IDs using a pre-collected catalogue, without asserting triples.

    This separate prototype does not expand labelled links or discover document
    metadata. Caller-selected extensions define Markdown syntax. Documents with
    inline raw HTML retain baseline rendering and produce a diagnostic.
    Original-file ranges and analysis/render replay remain unimplemented.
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

    profile = tuple(extensions)
    converter = markdown.Markdown(extensions=[*profile, 'attr_list'],
                                  extension_configs=dict(extension_configs or {}))
    state = _install_bare_processors(converter, namespaces, source, labels,
                                     language, workspace_language)
    html = convert_markdown(converter, text, source)
    if state.inline_html:
        baseline = convert_markdown(markdown.Markdown(extensions=[*profile, 'attr_list'],
                                                      extension_configs=dict(extension_configs or {})),
                                    text, source)
        return BareMarkdown(baseline, (), (_raw_html_diagnostic(source),))
    if state.errors:
        raise next(iter(state.errors.values()))
    return BareMarkdown(html, tuple(state.mentions.values()),
                        tuple(state.diagnostics[key] for key in sorted(state.diagnostics)))


def _raw_html_diagnostic(source):
    return BareDiagnostic(source, 'raw_html', '',
                          'inline raw HTML is unsupported; bare references remain literal')


def _escape_label(text):
    '''Escape plain display text, including Markdown's placeholder delimiters.'''
    return escape(text, quote=False).replace('\x02', '&#2;').replace('\x03', '&#3;')


def _attribute_ranges(text):
    '''Find closing braces using the same key/value quoting as attr_list.'''
    from markdown.extensions.attr_list import get_attrs_and_remainder

    cursor = 0
    while True:
        start = text.find('{', cursor)
        if start < 0:
            break
        end = text.find('\n', start + 1)
        if end < 0:
            end = len(text)
        _, tail = get_attrs_and_remainder(text[start + 1:end])
        if tail:
            cursor = end - len(tail) + 1
            yield start, cursor
        else:
            cursor = end


def _install_bare_processors(converter, namespaces, source, labels, language, workspace_language):
    '''Attach one conversion's bare-reference handlers and return their state.'''
    from markdown import inlinepatterns
    from markdown.extensions.footnotes import NBSP_PLACEHOLDER
    from markdown.inlinepatterns import HtmlInlineProcessor, InlineProcessor
    from markdown.treeprocessors import Treeprocessor
    from markdown.util import AtomicString, INLINE_PLACEHOLDER_RE

    # The semantic escape also works without PyMdown's extra escape support.
    # Copy the list so ordinary Markdown instances keep their existing dialect.
    converter.ESCAPED_CHARS = [*converter.ESCAPED_CHARS, ':']
    records = {}
    state = _BareState()

    def diagnose(code, spelling, message):
        state.diagnostics[(code, spelling)] = BareDiagnostic(source, code, spelling, message)

    class TrackInlineHtml(HtmlInlineProcessor):
        def handleMatch(self, match, data):
            result = super().handleMatch(match, data)
            if result[0] is not None:
                state.inline_html = True
            return result

    class BareProcessor(InlineProcessor):
        ANCESTOR_EXCLUDES = ('a', 'img', 'code', 'pre', 'script', 'style', 'span')

        def handleMatch(self, match, data):
            if state.inline_html:
                return None, None, None
            # Footnotes appends a generated nonbreaking space before the return
            # link. Its placeholder is whitespace at the end of authored prose.
            if NBSP_PLACEHOLDER in data:
                data = data.replace(NBSP_PLACEHOLDER, ' ' * len(NBSP_PLACEHOLDER))
            candidate = next(_iter_bare_candidates(
                data, source='<inline buffer>', start=match.start(), end=len(data)), None)
            if candidate is None or candidate.start != match.start() or candidate.escaped:
                return None, None, None
            # Entity/escape placeholders can occur inside a URL. Preserve their
            # width while preventing them from falsely terminating its range.
            url_text = INLINE_PLACEHOLDER_RE.sub(lambda item: 'x' * len(item.group()), data)
            if (any(item.start() <= candidate.start < item.end() for item in _URL.finditer(url_text))
                    or any(start <= candidate.start < stop for start, stop in _attribute_ranges(data))):
                return None, None, None
            prefix = candidate.spelling.partition(':')[0]
            if prefix and prefix not in namespaces.bindings:
                diagnose('unknown_prefix', candidate.spelling, f'undefined prefix {prefix!r}')
                return None, None, None
            try:
                iri = namespaces.expand(candidate.spelling)
            except NamespaceError as error:
                # A later paragraph may disable bare processing for the whole
                # document. Only surface these errors after choosing that policy.
                state.errors[candidate.spelling] = MarkdownBareError(
                    str(error), source, candidate.spelling)
                return None, None, None
            label = labels.resolve(iri, candidate.spelling, language, workspace_language)
            if label.ambiguous:
                diagnose('ambiguous_label', candidate.spelling,
                         'multiple display labels; retaining the authored identifier')
            node = Element('span')
            node.text = AtomicString(_escape_label(label.text))
            records[node] = (candidate.spelling, iri, label)
            return node, candidate.start, candidate.end

    class CollectMentions(Treeprocessor):
        def run(self, root):
            for node in root.iter():
                if node in records:
                    spelling, iri, label = records[node]
                    state.mentions[node] = BareMention(
                        source, len(state.mentions) + 1, spelling, iri, label)

    patterns = converter.inlinePatterns
    if type(patterns['html']) is not HtmlInlineProcessor:
        raise ValueError('unsupported Markdown HTML processor for bare references')
    patterns.register(TrackInlineHtml(patterns['html'].pattern, converter), 'html', 90)
    # The early pass preserves underscores belonging to an identifier. The late
    # pass sees text exposed by emphasis. Escapes and protected contexts run first.
    patterns.register(BareProcessor(_START, converter), 'bare_early', 72)
    patterns.register(BareProcessor(_START, converter), 'bare_late', 40)
    early = patterns.get_index_for_name('bare_early')
    late = patterns.get_index_for_name('bare_late')
    protected = ('backtick', 'escape', 'reference', 'link', 'image_link', 'image_reference',
                 'short_reference', 'short_image_ref', 'autolink', 'automail', 'html', 'entity',
                 'arithmatex-inline', 'emoji')
    emphasis = ('em_strong', 'em_strong2')
    # Markdown 3.11 combines both emphasis handlers into one delimiter processor.
    # Newer PyMdown can add a second delimiter processor for its inline syntax.
    if type(patterns['em_strong']) is getattr(inlinepatterns, 'DelimiterProcessor', None):
        emphasis = ('em_strong',) + tuple(name for name in ('em_strong2', 'delimiter') if name in patterns)
    elif 'delimiter' in patterns:
        # PyMdown also adds its delimiter processor alongside legacy emphasis.
        emphasis += ('delimiter',)
    if (any(patterns.get_index_for_name(name) >= early for name in protected if name in patterns)
            or any(not early < patterns.get_index_for_name(name) < late
                   for name in emphasis)):
        raise ValueError('unsupported Markdown inline-processor order for bare references')
    converter.treeprocessors.register(CollectMentions(converter), 'bare_mentions', -2)
    return state
