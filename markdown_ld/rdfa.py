'''The explicit, single-sentence RDFa authoring profile.'''
import re
from html import escape, unescape
from xml.etree.ElementTree import Element

from .relations import _ENGLISH_FRAMES
from .segmentation import SegmentationError, segment_sentences
from .statements import StatementError, resolve_iri_triple


_ROLES = ('about', 'property', 'resource')
# Assigning a role in any case commits the braces to strict RDFa parsing, so a
# misspelled or extra attribute fails. Other text such as "{rel=nofollow}" or
# a template's "{ about }" remains ordinary prose.
_ROLE_FIELD = re.compile(r'(?:^|\s)(?:about|property|resource)\s*=', re.I)
_FIELD = re.compile(r"""\s*([A-Za-z]+)\s*=\s*(?:"([^"\n]*)"|'([^'\n]*)'|([^\s{}'"]+))""")
_ANCHOR = re.compile(r'[A-Za-z][A-Za-z0-9_.:-]*')
# These frames establish a bounded sentence shape only. The declared RDFa
# attributes always supply the triple, independently of phrase registration.
_WORD = r"(?:[a-zA-Z][\w-]*)?:[\w-]+|[^\W\d_]+(?:[-'’][^\W\d_]+)*"
_NOUN = rf"(?:{_WORD})(?:\s+(?:{_WORD}))*"
_VERBS = '|'.join(re.escape(v).replace(r'\ ', r'\s+') for v in
                  sorted(_ENGLISH_FRAMES | {'contains', 'is', 'are', 'was', 'were'}, key=len, reverse=True))
_CLAUSE = re.compile(rf"(?:(?:in|on|at|near|under|from)\s+(?P<prefix>{_NOUN}),\s+)?"
                     rf"(?P<subject>{_NOUN})\s+(?:(?:{_VERBS})\s+(?P<object>{_NOUN})|rests|sleeps)\.", re.I)
_INCOMPLETE = frozenset(('the', 'an', 'a', 'to', 'of', 'for', 'in', 'at', 'on', 'by', 'and', 'or',
                         'from', 'with', 'that', 'who', 'which', 'not', 'no', 'never'))
_RELATIVE_CLAUSE = frozenset(('who', 'whom', 'which', 'whose', 'because', 'whether'))
_SUBORDINATORS = frozenset((
    'after', 'although', 'as', 'because', 'before', 'how', 'if', 'lest', 'once', 'since',
    'that', 'though', 'till', 'unless', 'until', 'what', 'when', 'whenever', 'where',
    'whereas', 'wherever', 'whether', 'while', 'whom', 'why',
))
_LEADING_SUBJECT = _SUBORDINATORS | frozenset((
    'about', 'above', 'against', 'at', 'behind', 'below', 'beside', 'between', 'beyond',
    'by', 'can', 'could', 'despite', 'did', 'do', 'does', 'during', 'for', 'from', 'had',
    'has', 'have', 'in', 'into', 'is', 'are', 'must', 'near', 'of', 'on', 'onto', 'over',
    'shall', 'should', 'through', 'to', 'toward', 'towards', 'under', 'upon', 'was',
    'were', 'with', 'within', 'without', 'would',
))
_LEADING_PAIR = frozenset((('even', 'if'), ('even', 'though'), ('now', 'that'), ('so', 'that')))


class RdfaError(ValueError):
    '''Invalid, incomplete or unsupported explicit sentence declaration.'''


def parse_roles(text, offset, end, namespaces, source):
    '''Read the expanded triple and optional authored occurrence ID.'''
    if not text.startswith('{', offset, end):
        return None
    stop = text.find('}', offset + 1, end)
    line_end = text.find('\n', offset, end)
    limit = min(n for n in (end, stop if stop >= 0 else end, line_end if line_end >= 0 else end))
    fields = text[offset + 1:limit]
    if not _ROLE_FIELD.search(fields):
        return None
    if stop != limit:
        raise RdfaError(f'{source}: unclosed RDFa sentence attributes')
    values = {}
    pos = 0
    while fields[pos:].strip():
        short_id = re.match(r'\s*#([^\s]+)', fields[pos:])
        if short_id:
            if 'id' in values or not _ANCHOR.fullmatch(short_id[1]):
                raise RdfaError(f'{source}: invalid or repeated RDFa sentence ID')
            values['id'] = short_id[1]
            pos += short_id.end()
            continue
        match = _FIELD.match(fields, pos)
        if not match or (match.end() < len(fields) and not fields[match.end()].isspace()):
            raise RdfaError(f'{source}: invalid RDFa sentence attribute')
        key = match[1]
        if key not in (*_ROLES, 'id') or key in values:
            raise RdfaError(f'{source}: unexpected or repeated RDFa attribute {key!r}')
        values[key] = unescape(next(v for v in match.groups()[1:] if v is not None))
        pos = match.end()
    anchor = values.pop('id', None)
    if anchor is not None and not _ANCHOR.fullmatch(anchor):
        raise RdfaError(f'{source}: invalid RDFa sentence ID')
    if set(values) != set(_ROLES):
        raise RdfaError(f'{source}: RDFa sentence requires one each of about, property and resource')
    try:
        triple = resolve_iri_triple(*(values[name] for name in _ROLES), namespaces=namespaces)
    except StatementError as error:
        raise RdfaError(f'{source}: RDFa sentence: {error}') from error
    return triple, stop + 1, anchor


def html_attributes(triple, anchor=None):
    '''Protect literal ampersands before Python-Markdown serializes expanded IRIs.'''
    attrs = {name: escape(value, quote=False) for name, value in
             zip(_ROLES, (triple.subject, triple.predicate, triple.object))}
    if anchor is not None:
        attrs['id'] = anchor
    return attrs


def install_rdfa(converter, namespaces, source, enabled):
    '''Recognize authored spans after code, links and HTML have been protected.'''
    from markdown.inlinepatterns import LinkInlineProcessor

    spans = {}

    class ExplicitSentence(LinkInlineProcessor):
        def handleMatch(self, match, data):
            wording, cursor, closed = self.getText(data, match.end())
            parsed = parse_roles(data, cursor, len(data), namespaces, source) if closed else None
            if parsed is None:
                return None, None, None
            if not enabled:
                raise RdfaError(f'{source}: RDFa sentences require statement compilation')
            triple, stop, anchor = parsed
            node = Element('markdown-ld-sentence', html_attributes(triple, anchor))
            node.text = wording
            spans[node] = (triple, anchor)
            return node, match.start(), stop

    converter.inlinePatterns.register(ExplicitSentence(r'\[', converter), 'linked_data_rdfa', 85)
    return spans


def validate_wording(wording, source):
    '''Check a complete declarative clause without choosing or inferring any RDF role.'''
    try:
        if len(segment_sentences((wording,), language='en')) != 1:
            raise RdfaError(f'{source}: RDFa span must contain exactly one complete sentence')
    except SegmentationError as error:
        raise RdfaError(f'{source}: invalid RDFa sentence boundary: {error}') from error
    clause = _CLAUSE.fullmatch(wording.strip())
    prefix = (clause['prefix'] or '').lower().split() if clause else []
    subject = clause['subject'].lower().split() if clause else []
    complement = (clause['object'] or '').lower().split() if clause else []
    if (not subject or subject[-1] in _INCOMPLETE or (complement and complement[-1] in _INCOMPLETE)
            or (prefix and (prefix[-1] in _INCOMPLETE or any(word in _RELATIVE_CLAUSE for word in prefix)))
            or any(word in _RELATIVE_CLAUSE for word in subject)
            or subject[0] in _LEADING_SUBJECT or tuple(subject[:2]) in _LEADING_PAIR):
        raise RdfaError(f'{source}: RDFa span requires a complete supported English declarative clause')
