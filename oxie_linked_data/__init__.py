'''
Linked-data primitives independent of Oxie's site generator.

The initial API resolves display labels; Markdown integration comes later.
'''
from .labels import (
    LabelCandidate, LabelCatalog, LabelChoice, LabelConflictError, LabelKind,
)

__all__ = [
    'LabelCandidate', 'LabelCatalog', 'LabelChoice', 'LabelConflictError',
    'LabelKind',
]
