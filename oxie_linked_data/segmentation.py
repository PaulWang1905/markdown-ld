'''Conservative reference-ended sentence boundaries in one projected container.'''
import unicodedata
from dataclasses import dataclass, replace
from itertools import groupby
from typing import Iterable, Tuple

from .sentences import SentencePart, SentenceReference, UnsupportedInline, _entity_text, _soft_text


SEGMENTATION_PROFILE = 'controlled-reference-periods-v1'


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

    The v1 profile accepts an external ASCII period immediately after an entity
    reference, followed by whitespace or EOF. It refuses other punctuation in
    plain text, protected nodes, unsafe reference labels, and incomplete tails.
    Ordinary prose ending in a word-period therefore needs a future profile.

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
            if not _soft_text(''.join(part for _, part in entries)):
                raise SegmentationError('structural separator or control character in text run',
                                        InlinePosition(entries[0][0], 0))

    segments = []
    current = []
    start = InlinePosition(0, 0)
    after_entity = False
    after_period = False
    separated = False

    for index, part in enumerate(snapshot):
        if isinstance(part, SentenceReference):
            if after_period and not separated:
                raise SegmentationError('sentences require intervening whitespace', InlinePosition(index, 0))
            current.append(part)
            after_entity = part.role == 'entity'
            after_period = False
            continue
        chunk_start = 0
        for offset, char in enumerate(part):
            position = InlinePosition(index, offset)
            if char == '.':
                if not after_entity:
                    raise SegmentationError('period must immediately follow an entity reference', position)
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
            else:
                if after_period and not separated:
                    raise SegmentationError('sentences require intervening whitespace', position)
                if char not in '_-:' and unicodedata.category(char)[0] not in 'LMN':
                    raise SegmentationError('unsupported punctuation in boundary profile', position)
                after_period = False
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
