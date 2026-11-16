'''Controlled sentence matching over complete, parser-selected inline sequences.'''
import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable, Optional, Tuple, Union

from .bare import scan_bare_candidates
from .namespaces import NamespaceMap
from .relations import RelationDefinition, RelationRegistry
from .statements import AssertionOccurrence, IriTriple


@dataclass(frozen=True)
class ReferenceOrigin:
    '''Parser-supplied kind and identifier spelling, not a Markdown source slice.

    Bare spelling is the exact unescaped compact token. Link spelling is the
    parser-decoded destination, including for reference-style links. Namespace
    resolution and correspondence to an IRI remain the adapter's responsibility.
    '''

    kind: str
    spelling: str

    def __post_init__(self) -> None:
        if self.kind not in ('bare', 'link'):
            raise ValueError('reference origin kind must be bare or link')
        if not isinstance(self.spelling, str) or not self.spelling.strip():
            raise ValueError('origin spelling must be a nonempty string')
        if self.kind == 'bare':
            tokens = scan_bare_candidates(self.spelling, source='<reference-origin>',
                                          start=0, end=len(self.spelling))
            if (len(tokens) != 1 or tokens[0].escaped or tokens[0].start != 0
                    or tokens[0].end != len(self.spelling)):
                raise ValueError('bare origin requires exactly one unescaped compact identifier')


@dataclass(frozen=True)
class SentenceReference:
    '''One resolved reference with authored plain text, never a generated label.

    The adapter supplies a bare identifier's spelling or an eligible link's
    visible text. Only an explicitly marked link may have role 'predicate'.
    origin is optional for existing caller-supplied sequences; missing origin
    must never be inferred from text or treated as an automatic-label slot.
    '''

    iri: str
    text: str
    role: str = 'entity'
    origin: Optional[ReferenceOrigin] = None

    def __post_init__(self) -> None:
        NamespaceMap().expand(self.iri)
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError('reference text must be a nonempty string')
        if self.role not in ('entity', 'predicate'):
            raise ValueError('reference role must be entity or predicate')
        if self.origin is not None:
            if not isinstance(self.origin, ReferenceOrigin):
                raise TypeError('origin must be a ReferenceOrigin or None')
            if self.origin.kind == 'bare' and (
                    self.role != 'entity' or self.text != self.origin.spelling):
                raise ValueError('bare references require entity role and unchanged token text')


@dataclass(frozen=True)
class UnsupportedInline:
    '''A protected or unsupported node; adapters must not flatten or drop it.'''

    kind: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, str) or not self.kind.strip():
            raise ValueError('unsupported inline kind must be a nonempty string')


SentencePart = Union[str, SentenceReference, UnsupportedInline]


class SentenceError(ValueError):
    '''An explicit candidate or sentence configuration cannot produce a claim.'''

    def __init__(self, message: str, source: str, ordinal: int,
                 definitions: Tuple[RelationDefinition, ...] = ()):
        self.source = source
        self.ordinal = ordinal
        self.definitions = definitions
        super().__init__(f'{source}: sentence {ordinal}: {message}')


@dataclass(frozen=True)
class SentenceResult:
    assertion: Optional[AssertionOccurrence] = None
    diagnostic: Optional[str] = None


def _soft_text(text: str) -> bool:
    '''Permit soft wraps, not blank lines or other structural/control separators.'''
    normalized = text.replace('\r\n', '\n').replace('\r', '\n')
    return not re.search(r'\n[^\S\n]*\n', normalized) and all(
        char in '\t\r\n' or unicodedata.category(char) not in ('Cc', 'Zl', 'Zp')
        for char in text)


def _entity_text(text: str) -> bool:
    '''Conservative initial slot alphabet; abbreviations need a later profile.'''
    return _soft_text(text) and all(
        char.isspace() or char in "_-:'’" or unicodedata.category(char)[0] in 'LMN'
        for char in text)


def _coalesce(parts: Iterable[SentencePart]) -> Tuple[SentencePart, ...]:
    if isinstance(parts, (str, bytes)):
        raise TypeError('parts must be an inline sequence, not raw Markdown')
    merged = []
    for part in parts:
        if not isinstance(part, (str, SentenceReference, UnsupportedInline)):
            raise TypeError('parts must contain text, references, or unsupported inline nodes')
        if isinstance(part, str):
            if not part:
                continue
            if merged and isinstance(merged[-1], str):
                merged[-1] += part
                continue
        merged.append(part)
    return tuple(merged)


def _reference(part: SentencePart, role: str) -> bool:
    return isinstance(part, SentenceReference) and part.role == role


def _shape(parts: Tuple[SentencePart, ...]):
    '''Consume the whole sequence; never search for a matching subsequence.'''
    if parts and isinstance(parts[0], str) and parts[0].isspace():
        parts = parts[1:]
    if not parts or not isinstance(parts[-1], str) or parts[-1].rstrip() != '.':
        return None
    if (len(parts) == 4 and _reference(parts[0], 'entity')
            and _reference(parts[2], 'entity') and isinstance(parts[1], str)
            and parts[1][0].isspace() and parts[1][-1].isspace()):
        return parts[0], parts[1], parts[2], None
    if (len(parts) == 6 and _reference(parts[0], 'entity')
            and _reference(parts[2], 'predicate') and _reference(parts[4], 'entity')
            and all(isinstance(parts[i], str) and parts[i].isspace() for i in (1, 3))):
        return parts[0], parts[2].text, parts[4], parts[2].iri
    return None


def match_sentence(parts: Iterable[SentencePart], *, mode: Optional[str],
                   language: Optional[str], relations: RelationRegistry,
                   context: str, source: str, ordinal: int) -> SentenceResult:
    '''Match one entire controlled sentence and retain its assertion provenance.

    The caller must preserve all inline content and container boundaries. This
    function does not parse Markdown, segment paragraphs, interpret RDFa, or
    establish grammatical noun phrases, factual truth, or surrounding context.
    Generated display labels must not be fed back into this matching input.
    '''
    if not isinstance(source, str) or not source.strip():
        raise ValueError('source must be a nonempty string')
    if not isinstance(ordinal, int) or isinstance(ordinal, bool) or ordinal < 1:
        raise ValueError('ordinal must be a positive integer')
    if not isinstance(relations, RelationRegistry):
        raise TypeError('relations must be a RelationRegistry')
    if mode not in (None, 'marked', 'registered_phrases'):
        raise SentenceError(f'unsupported sentence mode {mode!r}', source, ordinal)
    if context not in ('paragraph', 'list_item', 'blockquote', 'heading',
                       'table_cell', 'code', 'raw_html'):
        raise SentenceError(f'unsupported container context {context!r}', source, ordinal)
    if mode is not None:
        if not isinstance(language, str) or language.lower() != 'en':
            raise SentenceError('sentence modes require language en', source, ordinal)
        if not any(item.language == 'en' and item.phrases for item in relations.definitions):
            raise SentenceError('sentence mode requires a nonempty compatible registry',
                                source, ordinal)

    parts = _coalesce(parts)
    marked = any(_reference(part, 'predicate') for part in parts)
    if marked and mode is None:
        raise SentenceError('a predicate marker requires sentence mode', source, ordinal)
    if context not in ('paragraph', 'list_item'):
        if marked:
            raise SentenceError(f'predicate markers are unsupported in {context}', source, ordinal)
        return SentenceResult()
    if not marked and mode != 'registered_phrases':
        return SentenceResult()

    def reject(message):
        if marked:
            raise SentenceError(message, source, ordinal)
        return SentenceResult(diagnostic=message)

    if not marked and sum(_reference(part, 'entity') for part in parts) < 2:
        return SentenceResult()
    if any(isinstance(part, UnsupportedInline) for part in parts):
        return reject('unsupported inline content in controlled sentence')
    if any(not _soft_text(part if isinstance(part, str) else part.text) for part in parts):
        return reject('structural separator or control character in controlled sentence')
    shape = _shape(parts)
    if shape is None:
        return reject('expected one complete subject-relation-object sentence ending in a period')
    subject, phrase, object, predicate = shape
    if not _entity_text(subject.text) or not _entity_text(object.text):
        return reject('entity text is outside the supported single-slot alphabet')
    choice = relations.resolve(phrase, language, predicate=predicate)
    if choice.ambiguous:
        details = ', '.join(f'{item.predicate} ({item.source})' for item in choice.definitions)
        raise SentenceError(f'ambiguous relation phrase: {details}', source, ordinal,
                            choice.definitions)
    if choice.predicate is None:
        return reject('phrase is not registered for the selected language and predicate')
    triple = IriTriple(subject.iri, choice.predicate, object.iri)
    return SentenceResult(AssertionOccurrence(triple, source, ordinal, choice.sources))
