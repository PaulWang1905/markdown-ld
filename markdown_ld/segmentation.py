'''Conservative period-ended sentence boundaries in one projected container.'''
import unicodedata
from dataclasses import dataclass, replace
from itertools import groupby
from typing import Iterable, Tuple

from .sentences import SentencePart, SentenceReference, UnsupportedInline, _entity_text, _soft_text


SEGMENTATION_PROFILE = 'controlled-periods-v2'
# A period after one of these words, or after a single letter, may mark an
# abbreviation or an initial rather than a sentence end. A false boundary can
# split a negation from its claim ("Not even Pvt. :felix is in :garden."), so a
# capitalised word matches any entry ignoring case ("Cf.", "Ibid."), and a
# personal title or rank matches in capitals too ("MR.", "PVT."). Other
# all-capital words are codes or ordinary words ("CA.", "CO.", "NO."), and "Al."
# is a name: "al" only abbreviates in "et al.". An all-lowercase word must match
# a lowercase entry: "No." can abbreviate "number" and "Sat." "Saturday", while
# "no." and "sat." end a sentence.
_TITLES = frozenset((
    'Mr', 'Mrs', 'Ms', 'Mx', 'Dr', 'Drs', 'Prof', 'Profs', 'St', 'Sr', 'Jr', 'Fr',
    'Rev', 'Hon', 'Rt', 'Msgr', 'Esq', 'Messrs', 'Mme', 'Mmes', 'Mlle',
    'Gen', 'Col', 'Maj', 'Capt', 'Lt', 'Lieut', 'Sgt', 'Cpl', 'Pvt', 'Pte', 'Brig',
    'Cmdr', 'Cdr', 'Adm', 'Supt', 'Insp', 'Det', 'Gov', 'Sen', 'Rep', 'Pres', 'Wm',
))
_ABBREVIATIONS = _TITLES | frozenset((
    'Mt', 'Ft', 'Ave', 'Rd', 'Inc', 'Ltd', 'Co', 'Corp', 'Bros', 'Dept', 'Univ',
    'No', 'Nos', 'Vol', 'Fig', 'Ch', 'Ed', 'Eds', 'Op',
    'Jan', 'Feb', 'Mar', 'Apr', 'Jun', 'Jul', 'Aug', 'Sep', 'Sept', 'Oct', 'Nov', 'Dec',
    'Mon', 'Tue', 'Tues', 'Wed', 'Thu', 'Thurs', 'Fri', 'Sat', 'Sun',
    'approx', 'ca', 'cf', 'etc', 'vs', 'al', 'viz', 'esp', 'incl', 'ibid', 'pp', 'vol', 'fig',
    # Lowercase titles and company forms that are not ordinary English words.
    'mr', 'mrs', 'ms', 'mx', 'dr', 'drs', 'prof', 'st', 'sr', 'jr', 'lt', 'sgt', 'capt',
    'cpl', 'pvt', 'esq', 'messrs', 'mme', 'mlle', 'inc', 'ltd', 'corp', 'dept', 'univ',
))
_LOWERCASE_ONLY = frozenset(('al',))
_FOLDED_ABBREVIATIONS = frozenset(word.casefold() for word in _ABBREVIATIONS) - _LOWERCASE_ONLY
_FOLDED_TITLES = frozenset(word.casefold() for word in _TITLES)
_APOSTROPHES = "'’"
# Clause punctuation stays inside one candidate; none of it ends a sentence.
_TEXT_PUNCTUATION = '_-:,;' + _APOSTROPHES


def _word_char(char):
    return unicodedata.category(char)[0] in 'LMN'


def _abbreviation(word):
    '''Return whether a period after ``word`` may mark an abbreviation or initial.'''
    # Combining marks do not count, so a decomposed "É" is still one letter.
    base = ''.join(char for char in word if unicodedata.category(char)[0] != 'M')
    if len(base) == 1 and base.isalpha():
        return True
    if word.islower():
        return word in _ABBREVIATIONS
    if word.isupper():
        return word.casefold() in _FOLDED_TITLES
    return word.casefold() in _FOLDED_ABBREVIATIONS


def _locate(entries, offset):
    '''Map an offset in a joined text run back to its projection part.'''
    for index, part in entries:
        if offset < len(part):
            return InlinePosition(index, offset)
        offset -= len(part)
    raise AssertionError('offset outside text run')


@dataclass(frozen=True)
class InlinePosition:
    '''A part index and Python-character offset in the supplied projection.

    References are atomic. Offsets apply to text parts; (len(parts), 0) is EOF.
    These coordinates are not Markdown source offsets or editor locations.
    '''

    part: int
    offset: int


@dataclass(frozen=True)
class SentenceSegment:
    '''One candidate and its half-open range; context remains with the container.'''

    parts: Tuple[SentencePart, ...]
    start: InlinePosition
    end: InlinePosition


class SegmentationError(ValueError):
    '''An unsupported boundary prevents segmentation of the entire container.'''

    def __init__(self, message: str, position: InlinePosition):
        self.position = position
        super().__init__(f'projection part {position.part}, offset {position.offset}: {message}')


def segment_sentences(parts: Iterable[SentencePart], *, language: str
                      ) -> Tuple[SentenceSegment, ...]:
    '''Partition one complete container without selecting predicates or asserting.

    The v2 profile ends a sentence at an ASCII period, followed by whitespace or
    EOF, that immediately follows an entity reference or a word. A word period
    is refused after a single letter or a listed abbreviation, so listed titles
    never expose the rest of a sentence as a separate claim. A capitalised word
    matches the list without regard to case, an all-capital word only a personal
    title or rank, and an all-lowercase word only a lowercase entry. The list cannot be
    exhaustive, and a neighbouring sentence is never read as a qualifier. Plain text
    may contain commas, semicolons, colons, dashes and apostrophes joining two
    word characters; these never end a sentence. Questions, exclamations,
    ellipses, quotes and brackets, protected nodes, unsafe reference labels and
    incomplete tails are refused. Every candidate keeps all of its text, so a
    qualifier stays with its claim and the matcher rejects the whole sentence.

    All input is validated before results return. Preserve the original
    container context when matching; assign document-wide assertion ordinals
    separately. A caller may report an unmarked refusal as a diagnostic, but
    must not silently suppress one involving an explicit predicate marker.
    '''
    if not isinstance(language, str) or language.lower() != 'en':
        raise ValueError('sentence segmentation requires the supported language en')
    if isinstance(parts, (str, bytes)):
        raise TypeError('parts must be an inline sequence, not raw Markdown')
    snapshot = tuple(parts)
    for index, part in enumerate(snapshot):
        if not isinstance(part, (str, SentenceReference, UnsupportedInline)):
            raise TypeError('parts must contain text, references, or unsupported inline nodes')
        if isinstance(part, UnsupportedInline):
            raise SegmentationError('protected content prevents boundary validation',
                                    InlinePosition(index, 0))
        if isinstance(part, SentenceReference) and not _entity_text(part.text):
            raise SegmentationError('reference text is outside the supported single-slot alphabet',
                                    InlinePosition(index, 0))
    # Text may arrive in arbitrary chunks. Validate soft wraps across their joins.
    for is_text, group in groupby(enumerate(snapshot), lambda item: isinstance(item[1], str)):
        if is_text:
            entries = tuple(group)
            text = ''.join(part for _, part in entries)
            if not _soft_text(text):
                raise SegmentationError('structural separator or control character in text run',
                                        InlinePosition(entries[0][0], 0))
            # An apostrophe at a word edge may open or close a quotation.
            for offset, char in enumerate(text):
                if char in _APOSTROPHES and not (
                        0 < offset < len(text) - 1
                        and _word_char(text[offset - 1]) and _word_char(text[offset + 1])):
                    raise SegmentationError('apostrophe must join two word characters',
                                            _locate(entries, offset))

    segments = []
    current = []
    start = InlinePosition(0, 0)
    after_entity = False
    after_period = False
    separated = False
    word = ''

    for index, part in enumerate(snapshot):
        if isinstance(part, SentenceReference):
            if after_period and not separated:
                raise SegmentationError('sentences require intervening whitespace', InlinePosition(index, 0))
            current.append(part)
            after_entity = part.role == 'entity'
            after_period = False
            word = ''
            continue
        chunk_start = 0
        for offset, char in enumerate(part):
            position = InlinePosition(index, offset)
            if char == '.':
                if not after_entity:
                    if not word or not _word_char(word[-1]):
                        raise SegmentationError('period must immediately follow an entity reference or a word',
                                                position)
                    if _abbreviation(word):
                        raise SegmentationError(f'period after {word!r} may mark an abbreviation or initial',
                                                position)
                word = ''
                current.append(part[chunk_start:offset + 1])
                end = InlinePosition(index, offset + 1)
                segments.append(SentenceSegment(tuple(current), start, end))
                current = []
                start = end
                chunk_start = offset + 1
                after_period, separated = True, False
            elif char.isspace():
                if after_period:
                    separated = True
                word = ''
            else:
                if after_period and not separated:
                    raise SegmentationError('sentences require intervening whitespace', position)
                if not (_word_char(char) or char in _TEXT_PUNCTUATION
                        or unicodedata.category(char) == 'Pd'):
                    raise SegmentationError('unsupported punctuation in boundary profile', position)
                after_period = False
                word = word + char if _word_char(char) or char in _APOSTROPHES else ''
            after_entity = False
        if chunk_start < len(part):
            current.append(part[chunk_start:])

    end = InlinePosition(len(snapshot), 0)
    if any(not isinstance(part, str) or part.strip() for part in current):
        raise SegmentationError('incomplete trailing sentence; external terminal period required', start)
    if segments:
        # Trailing whitespace belongs to the last candidate. Between candidates
        # it stays at the beginning of the next one; no character is discarded.
        last = segments[-1]
        segments[-1] = replace(last, parts=(*last.parts, *current), end=end)
    return tuple(segments)
