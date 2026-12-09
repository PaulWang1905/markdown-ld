'''Explicit sentence statements and assertion provenance, independent of parsers.'''
from dataclasses import dataclass
from typing import Tuple, Union

from .namespaces import NamespaceError, NamespaceMap
from .rdf_terms import RdfTriple


class StatementError(ValueError):
    '''An explicit statement field is invalid for the supported IRI profile.'''

    def __init__(self, field: str, message: str):
        self.field = field
        super().__init__(f'{field}: {message}')


def _expand(reference: str, field: str, namespaces: NamespaceMap) -> str:
    try:
        return namespaces.expand(reference)
    except NamespaceError as error:
        raise StatementError(field, str(error)) from error


@dataclass(frozen=True)
class IriTriple:
    '''One resource-to-resource statement with three expanded HTTP(S) IRIs.

    This is the initial sentence subset, not a general RDF term model.
    Structured inputs use RdfTriple for literals, blank nodes and other schemes.
    Identity uses exact strings; labels and provenance do not participate.
    Construction validates identifiers, not sentence meaning or factual truth.
    '''

    subject: str
    predicate: str
    object: str

    def __post_init__(self) -> None:
        namespaces = NamespaceMap()
        for field in ('subject', 'predicate', 'object'):
            _expand(getattr(self, field), field, namespaces)


def resolve_iri_triple(subject: str, predicate: str, object: str, *,
                       namespaces: NamespaceMap) -> IriTriple:
    '''Expand three explicit identifiers in one scope, without inferring roles.

    Every role is required. Phrase lookup and whole-sentence validation belong
    to the caller; neither display names nor Turtle shorthand are interpreted.
    '''
    if not isinstance(namespaces, NamespaceMap):
        raise StatementError('namespaces', 'must be a NamespaceMap')
    return IriTriple(
        _expand(subject, 'subject', namespaces),
        _expand(predicate, 'predicate', namespaces),
        _expand(object, 'object', namespaces),
    )


@dataclass(frozen=True)
class AssertionOccurrence:
    '''An assertion event, kept separately from the set-valued triple content.

    The caller supplies a source ID and a positive ordinal within that source;
    these are not character offsets or guaranteed editor locations. Optional
    rule_sources identify declarations used to select the predicate. This
    record does not verify that sources exist or that a sentence was parsed.
    '''

    triple: Union[IriTriple, RdfTriple]
    source: str
    ordinal: int
    rule_sources: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.triple, (IriTriple, RdfTriple)):
            raise StatementError('triple', 'must be an IriTriple or RdfTriple')
        if not isinstance(self.source, str) or not self.source.strip():
            raise StatementError('source', 'must be a nonempty string')
        if (not isinstance(self.ordinal, int) or isinstance(self.ordinal, bool)
                or self.ordinal < 1):
            raise StatementError('ordinal', 'must be a positive integer')
        if not isinstance(self.rule_sources, (tuple, list)):
            raise StatementError('rule_sources', 'must be a list or tuple of source IDs')
        for source in self.rule_sources:
            if not isinstance(source, str) or not source.strip():
                raise StatementError('rule_sources', 'each source ID must be a nonempty string')
        object.__setattr__(self, 'rule_sources', tuple(sorted(set(self.rule_sources))))
