'''
Linked-data primitives independent of Oxie's site generator.

Compiler, Markdown adapters and graph exporters are available from their own modules.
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
