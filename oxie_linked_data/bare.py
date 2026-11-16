'''Lexical candidates in an original, parser-selected plain-text source span.'''
import re
from dataclasses import dataclass
from typing import Tuple

from .namespaces import _RESERVED, _valid_local_name


_START = re.compile(r'(?P<prefix>[A-Za-z][A-Za-z0-9_-]*)?(?P<escape>\\?):')
_OPEN = frozenset('([{\'"“‘«‹')
_CLOSE = frozenset(')]}\'"”’»›')
_RIGHT = _CLOSE | frozenset(',;!?')
_SEPARATORS = _OPEN | _RIGHT


@dataclass(frozen=True)
class BareCandidate:
    '''A possible compact ID, before namespace resolution or mention creation.

    Offsets count Python string characters in the supplied original snapshot;
    start is inclusive and end exclusive. An escaped candidate's range includes
    its colon's backslash, while spelling contains the compact ID without it.
    '''

    source: str
    start: int
    end: int
    spelling: str
    escaped: bool


def scan_bare_candidates(text: str, *, source: str, start: int,
                         end: int) -> Tuple[BareCandidate, ...]:
    '''Scan one contiguous eligible text span without changing the snapshot.

    The caller must select plain text using its Markdown parser, excluding code,
    math, HTML, URLs, attributes, and link/image content. This lexer cannot make
    that selection. Span edges count as text boundaries, including edges created
    by emphasis markup. Supply offsets into unnormalized source, not rendered
    text or a fragment relocated by searching for its contents.

    Candidates include unknown prefixes and escaped IDs; they are not mentions.
    Reserved URI schemes and malformed/larger tokens produce no candidate.
    '''
    if not isinstance(text, str):
        raise TypeError('text must be an original string snapshot')
    if not isinstance(source, str) or not source.strip():
        raise ValueError('source must be a nonempty string identifier')
    if type(start) is not int or type(end) is not int:
        raise TypeError('start and end must be integer character offsets')
    if not 0 <= start <= end <= len(text):
        raise ValueError('source span must satisfy 0 <= start <= end <= len(text)')

    return tuple(_iter_bare_candidates(text, source=source, start=start, end=end))


def _iter_bare_candidates(text, *, source, start, end):
    '''Also serve parser-buffer matching; those offsets must stay internal.'''
    position = start
    while position < end:
        if (position != start and not text[position - 1].isspace()
                and text[position - 1] not in _OPEN):
            position += 1
            continue
        # Only try a prefix at a possible left boundary. An unanchored search
        # would repeatedly backtrack across long ordinary words without colons.
        match = _START.match(text, position, end)
        if match is None:
            position += 1
            continue
        token_start = position
        stop = match.end()
        while stop < end and not text[stop].isspace() and text[stop] not in _SEPARATORS:
            stop += 1
        position = stop
        prefix = match.group('prefix') or ''
        if prefix.lower() in _RESERVED:
            continue
        if stop < end and not (text[stop].isspace() or text[stop] in _RIGHT):
            continue
        # A single terminal period may delimit an ID. Internal periods, path
        # punctuation, emoji-closing colons, and other suffixes must invalidate
        # the entire token rather than leave a misleading shorter match.
        if (stop > match.end() and text[stop - 1] == '.'
                and (stop == end or text[stop].isspace() or text[stop] in _CLOSE)):
            stop -= 1
        local = text[match.end():stop]
        if _valid_local_name(local):
            yield BareCandidate(source, token_start, stop, prefix + ':' + local,
                                bool(match.group('escape')))
