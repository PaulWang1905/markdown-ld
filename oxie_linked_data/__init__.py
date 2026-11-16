'''
Linked-data primitives independent of Oxie's site generator.

The initial API resolves namespaces and display labels; Markdown comes later.
'''
from .labels import (
    LabelCandidate, LabelCatalog, LabelChoice, LabelConflictError, LabelKind,
)
from .namespaces import NamespaceError, NamespaceMap

__all__ = [
    'LabelCandidate', 'LabelCatalog', 'LabelChoice', 'LabelConflictError',
    'LabelKind', 'NamespaceError', 'NamespaceMap',
]
