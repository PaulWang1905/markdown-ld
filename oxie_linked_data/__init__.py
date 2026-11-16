'''
Linked-data primitives independent of Oxie's site generator.

The initial API resolves namespaces, display labels, and phrases; Markdown comes later.
'''
from .labels import (
    LabelCandidate, LabelCatalog, LabelChoice, LabelConflictError, LabelKind,
)
from .namespaces import NamespaceError, NamespaceMap
from .relations import RelationChoice, RelationDefinition, RelationError, RelationRegistry

__all__ = [
    'LabelCandidate', 'LabelCatalog', 'LabelChoice', 'LabelConflictError',
    'LabelKind', 'NamespaceError', 'NamespaceMap',
    'RelationChoice', 'RelationDefinition', 'RelationError', 'RelationRegistry',
]
