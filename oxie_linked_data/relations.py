'''Explicit phrase-to-predicate lookup; this module does not parse sentences.'''
import unicodedata
from dataclasses import dataclass
from types import MappingProxyType
from typing import Iterable, Optional, Tuple

from .namespaces import NamespaceError, NamespaceMap


_ENGLISH_FRAMES = frozenset(('advised', 'assembled', 'co-authored', 'describes',
                             'features', 'founded', 'has cinematography by', 'has music by',
                             'is based on', 'is in', 'is located in', 'issued', 'presented',
                             'proclaimed', 'signed', 'was directed by', 'was edited by',
                             'was followed by', 'was published by', 'was written by', 'worked at'))


class RelationError(ValueError):
    '''A relation declaration is invalid or duplicates another declaration.'''


def _normalize_phrase(text: str) -> str:
    if not isinstance(text, str):
        raise RelationError('phrase must be a string')
    return ' '.join(unicodedata.normalize('NFC', text).split())


@dataclass(frozen=True)
class RelationDefinition:
    '''One predicate's complete phrase list in its declaration language.

    Empty lists are retained so an override can remove an inherited mapping.
    Predicate IRIs are already expanded; source identifies the declaration.
    '''

    predicate: str
    language: str
    phrases: Tuple[str, ...]
    source: str

    def __post_init__(self) -> None:
        try:
            NamespaceMap().expand(self.predicate)
        except NamespaceError as error:
            raise RelationError(str(error)) from error
        if not isinstance(self.language, str) or self.language.lower() != 'en':
            raise RelationError('relation phrases require the supported language en')
        if not isinstance(self.source, str) or not self.source.strip():
            raise RelationError('source must be a nonempty string')
        if not isinstance(self.phrases, (tuple, list)):
            raise RelationError('phrases must be a list or tuple of strings')
        phrases = set()
        for phrase in self.phrases:
            normalized = _normalize_phrase(phrase)
            if normalized not in _ENGLISH_FRAMES:
                raise RelationError(f'unsupported affirmative phrase {phrase!r}; '
                                    f'expected one of {", ".join(sorted(_ENGLISH_FRAMES))}')
            phrases.add(normalized)
        object.__setattr__(self, 'language', self.language.lower())
        object.__setattr__(self, 'phrases', tuple(sorted(phrases)))


@dataclass(frozen=True)
class RelationChoice:
    '''All matching declarations; a predicate is selected only for one match.'''

    definitions: Tuple[RelationDefinition, ...] = ()

    @property
    def predicate(self) -> Optional[str]:
        return self.definitions[0].predicate if len(self.definitions) == 1 else None

    @property
    def ambiguous(self) -> bool:
        return len(self.definitions) > 1

    @property
    def sources(self) -> Tuple[str, ...]:
        return tuple(sorted({definition.source for definition in self.definitions}))


class RelationRegistry:
    '''Snapshot a scope's rules and preserve every choice for an ambiguous phrase.'''

    def __init__(self, definitions: Iterable[RelationDefinition] = ()):
        entries = {}
        for definition in definitions:
            if not isinstance(definition, RelationDefinition):
                raise TypeError('definitions must contain RelationDefinition records')
            key = (definition.predicate, definition.language)
            if key in entries:
                raise RelationError(f'duplicate relation {key!r}: '
                                    f'{entries[key].source!r}, {definition.source!r}')
            entries[key] = definition
        self._definitions = tuple(entries[key] for key in sorted(entries))
        index = {}
        for definition in self._definitions:
            for phrase in definition.phrases:
                key = (definition.language, phrase)
                index.setdefault(key, []).append(definition)
        self._index = MappingProxyType({key: tuple(values) for key, values in index.items()})

    @property
    def definitions(self) -> Tuple[RelationDefinition, ...]:
        return self._definitions

    def resolve(self, phrase: str, language: str, *,
                predicate: Optional[str] = None) -> RelationChoice:
        '''Match the complete phrase in one language, optionally for a marked IRI.

        Unknown languages and phrases return no choice, without fallback.
        The caller must validate sentence scope and activation separately.
        '''
        if not isinstance(language, str) or not language.strip():
            raise RelationError('lookup language must be a nonempty string')
        definitions = self._index.get((language.lower(), _normalize_phrase(phrase)), ())
        if predicate is not None:
            definitions = tuple(item for item in definitions if item.predicate == predicate)
        return RelationChoice(definitions)

    def with_overrides(self, definitions: Iterable[RelationDefinition]) -> 'RelationRegistry':
        '''Replace whole lists by expanded predicate and language in a fresh scope.'''
        overrides = RelationRegistry(definitions)
        entries = {(item.predicate, item.language): item for item in self.definitions}
        entries.update({(item.predicate, item.language): item for item in overrides.definitions})
        return RelationRegistry(entries.values())
