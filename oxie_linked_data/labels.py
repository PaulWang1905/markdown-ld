'''Shared display-label selection without parsing, rendering, or file access.'''
from dataclasses import dataclass
from enum import IntEnum
from types import MappingProxyType
from typing import Dict, Iterable, List, Optional, Tuple


class LabelKind(IntEnum):
    '''Display precedence within one language, from strongest to weakest.'''

    PREFERRED = 1
    TITLE = 2
    SKOS_PREFERRED = 3
    RDFS_LABEL = 4
    OCCURRENCE = 5


@dataclass(frozen=True)
class LabelCandidate:
    '''A collected label; the caller resolves its IRI and validates its language.'''

    iri: str
    text: str
    language: str
    kind: LabelKind
    source: str

    def __post_init__(self) -> None:
        for name in ('iri', 'text', 'language', 'source'):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f'{name} must be a nonempty string')
        if not isinstance(self.kind, LabelKind):
            raise TypeError('kind must be a LabelKind')


@dataclass(frozen=True)
class LabelChoice:
    '''Display text plus the sources needed to explain an automatic choice.'''

    text: str
    sources: Tuple[str, ...] = ()
    ambiguous: bool = False


class LabelConflictError(ValueError):
    '''Explicit preferred declarations disagree for one resource and language.'''

    def __init__(self, iri: str, language: str, sources: Tuple[str, ...]):
        self.iri = iri
        self.language = language
        self.sources = sources
        super().__init__(
            f'Conflicting preferred labels for {iri!r} ({language}): {sources!r}')


class LabelCatalog:
    '''Snapshot all candidates before selecting labels for any document.

    Inputs already have expanded IRIs and source-appropriate label text.
    Missing language is represented by the display bucket "und". Neither
    language tags nor IRIs are interpreted beyond case-insensitive language
    lookup; namespace and metadata validation belong to the input adapter.
    '''

    def __init__(self, candidates: Iterable[LabelCandidate] = ()):
        groups: Dict[Tuple[str, str], List[LabelCandidate]] = {}
        for candidate in candidates:
            key = (candidate.iri, candidate.language.lower())
            groups.setdefault(key, []).append(candidate)

        selected = {}
        for (iri, language), group in sorted(groups.items()):
            kind = min(candidate.kind for candidate in group)
            strongest = tuple(candidate for candidate in group
                              if candidate.kind == kind)
            values = tuple(sorted({candidate.text for candidate in strongest}))
            sources = tuple(sorted({candidate.source for candidate in strongest}))
            if kind == LabelKind.PREFERRED and len(values) > 1:
                raise LabelConflictError(iri, language, sources)
            selected[(iri, language)] = (values, sources)
        self._labels = MappingProxyType(selected)

    def resolve(self, iri: str, spelling: str,
                language: Optional[str] = None,
                workspace_language: Optional[str] = None,
                explicit_label: Optional[str] = None) -> LabelChoice:
        '''Prefer local wording, then language-scoped labels, then the authored ID.'''
        if explicit_label is not None:
            return LabelChoice(explicit_label)

        languages = dict.fromkeys(
            value.lower() for value in (language, workspace_language, 'und')
            if value is not None)
        for language_key in languages:
            labels = self._labels.get((iri, language_key))
            if labels is None:
                continue
            values, sources = labels
            if len(values) == 1:
                return LabelChoice(values[0], sources)
            # An ambiguous higher tier must not silently fall through to a
            # lower tier or another language.
            return LabelChoice(spelling, sources, ambiguous=True)
        return LabelChoice(spelling)
