'''Collect authored display labels before rendering any document.'''
from typing import Iterable, Optional

from .labels import LabelCandidate, LabelCatalog, LabelKind
from .metadata import DocumentMetadata
from .workspace import Workspace


def collect_labels(documents: Iterable[Optional[DocumentMetadata]] = (), *,
                   workspace: Optional[Workspace] = None,
                   occurrence_labels: Iterable[LabelCandidate] = (),
                   rdf_labels: Iterable[LabelCandidate] = ()) -> LabelCatalog:
    '''Build a fresh catalogue from a workspace and included document metadata.

    Pass loaded metadata with unique source IDs; None denotes an unopted document
    and contributes nothing. The host chooses which documents belong to this
    build and supplies the workspace used to load them. All inputs are consumed
    and preferred-label conflicts checked before the catalogue is returned.

    Declarations already contain their resolved IRIs and languages. Collection
    neither rebinds them nor reads files or Markdown bodies. Rebuild from current
    inputs after edits; no declarations persist from earlier calls.

    occurrence_labels adds eligible authored link text from the same included,
    opted-in documents. The host supplies those candidates after body analysis;
    they must use the OCCURRENCE tier and never come from generated display text.
    '''
    if workspace is not None and not isinstance(workspace, Workspace):
        raise TypeError('workspace must be a loaded Workspace or None')
    candidates = list(workspace.labels) if workspace is not None else []
    sources = set()
    for document in documents:
        if document is None:
            continue
        if not isinstance(document, DocumentMetadata):
            raise TypeError('documents must contain loaded DocumentMetadata records or None')
        if document.source in sources:
            raise ValueError(f'duplicate document source {document.source!r}; '
                             'provide one metadata snapshot per source')
        sources.add(document.source)
        candidates.extend(document.labels)
    for candidate in occurrence_labels:
        if not isinstance(candidate, LabelCandidate):
            raise TypeError('occurrence_labels must contain LabelCandidate records')
        if candidate.kind != LabelKind.OCCURRENCE:
            raise ValueError('occurrence_labels must use the OCCURRENCE tier')
        candidates.append(candidate)
    for candidate in rdf_labels:
        if not isinstance(candidate, LabelCandidate) or candidate.kind not in (
                LabelKind.SKOS_PREFERRED, LabelKind.RDFS_LABEL):
            raise ValueError('rdf_labels requires explicitly asserted RDF label candidates')
        candidates.append(candidate)
    return LabelCatalog(candidates)
