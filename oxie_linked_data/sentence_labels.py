'''Select plain display text for a known bare entity slot after sentence analysis.'''
from dataclasses import dataclass
from typing import Optional

from .bare import scan_bare_candidates
from .labels import LabelCatalog, LabelChoice
from .namespaces import NamespaceMap
from .sentences import SentenceReference, _entity_text


SENTENCE_LABEL_PROFILE = 'controlled-entity-labels-v1'


@dataclass(frozen=True)
class SentenceLabelDiagnostic:
    code: str
    message: str


@dataclass(frozen=True)
class SentenceLabel:
    '''Display text plus the original catalogue choice, including rejected text.

    selection.sources explains the selected or ambiguous label declarations.
    The caller attaches the occurrence's own document and range coordinates.
    '''

    iri: str
    spelling: str
    text: str
    selection: LabelChoice
    diagnostic: Optional[SentenceLabelDiagnostic] = None
    profile: str = SENTENCE_LABEL_PROFILE


def select_sentence_label(iri: str, spelling: str, *, labels: LabelCatalog,
                          language: Optional[str] = None,
                          workspace_language: Optional[str] = None) -> SentenceLabel:
    '''Select a shared label without changing roles, assertions, or authored text.

    Call only for parser-identified bare entity references, using their original
    compact spelling and already resolved IRI. The caller owns their namespace
    correspondence. Do not infer bare origin from a projected reference's text;
    labelled links and predicate wording must retain their authored nodes.

    Selection uses the normal catalogue priority/language policy, then the
    controlled entity-slot alphabet. An ambiguous or unsupported choice keeps
    the original ID, with a diagnostic; it never tries a lower-priority label.
    Missing labels keep the ID without a diagnostic. Text is not normalized,
    parsed as Markdown, recursively expanded, or fed back into the matcher.

    This conservative boundary check cannot prove noun-phrase grammar or that
    a label truthfully describes its entity. Returned text is unescaped plain
    text; a future renderer must insert it atomically with context-safe escaping.
    '''
    if not isinstance(labels, LabelCatalog):
        raise TypeError('labels must be a LabelCatalog')
    NamespaceMap().expand(iri)
    if not isinstance(spelling, str):
        raise TypeError('spelling must be an original compact identifier string')
    tokens = scan_bare_candidates(spelling, source='<sentence-label>', start=0, end=len(spelling))
    if (len(tokens) != 1 or tokens[0].escaped or tokens[0].start != 0
            or tokens[0].end != len(spelling)):
        raise ValueError('spelling must be exactly one unescaped bare compact identifier')
    for name, value in (('language', language), ('workspace_language', workspace_language)):
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f'{name} must be a nonempty string or None')

    selection = labels.resolve(iri, spelling, language, workspace_language)
    diagnostic = None
    text = selection.text
    if selection.ambiguous:
        text = spelling
        diagnostic = SentenceLabelDiagnostic(
            'ambiguous_label', 'multiple display labels; retaining the authored identifier')
    elif not _entity_text(text):
        text = spelling
        diagnostic = SentenceLabelDiagnostic(
            'unsupported_sentence_label',
            'display label is outside the controlled entity-slot alphabet; retaining the authored identifier')
    return SentenceLabel(iri, spelling, text, selection, diagnostic)


def select_reference_label(reference: SentenceReference, *, labels: LabelCatalog,
                           language: Optional[str] = None,
                           workspace_language: Optional[str] = None) -> Optional[SentenceLabel]:
    '''Select only for a reference explicitly identified as a bare entity.

    None means retain authored content: links, predicates, and references with
    unknown origin do not consult the catalogue or use language settings. This
    is display selection only; it does not establish sentence eligibility or
    provide the original nodes needed to render authored content faithfully.
    '''
    if not isinstance(reference, SentenceReference):
        raise TypeError('reference must be a SentenceReference')
    if not isinstance(labels, LabelCatalog):
        raise TypeError('labels must be a LabelCatalog')
    if reference.origin is None or reference.origin.kind != 'bare':
        return None
    return select_sentence_label(reference.iri, reference.origin.spelling, labels=labels,
                                  language=language, workspace_language=workspace_language)
