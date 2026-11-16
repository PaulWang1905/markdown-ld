'''Read document configuration from a YAML metadata snapshot, without rendering.'''
from dataclasses import dataclass
from typing import Optional, Tuple

from .labels import LabelCandidate, LabelKind
from .namespaces import NamespaceError, NamespaceMap
from .relations import RelationDefinition, RelationRegistry
from .workspace import (
    Workspace, WorkspaceTerm, _read_prefixes, _read_relations, _read_terms,
    _read_version, _yaml_snapshot,
)


class MetadataError(ValueError):
    '''Invalid document metadata, with a one-based snapshot location and field.'''

    def __init__(self, message: str, source: str, line: int, column: int,
                 field: str = 'metadata'):
        self.source = source
        self.line = line
        self.column = column
        self.field = field
        super().__init__(f'{source}:{line}:{column}: {field}: {message}')


@dataclass(frozen=True)
class PrefixOverride:
    '''A document changed an inherited binding; existing workspace IRIs stay fixed.'''

    source: str
    prefix: str
    inherited: str
    replacement: str


@dataclass(frozen=True)
class DocumentMetadata:
    '''Effective settings plus local declarations for later build-wide collection.

    language includes the workspace default. terms and labels contain only this
    document's declarations; combine labels with workspace.labels at collection.
    A sentence_mode records intent, not successful extraction of any statement.
    '''

    source: str
    namespaces: NamespaceMap
    language: Optional[str]
    workspace_language: Optional[str]
    terms: Tuple[WorkspaceTerm, ...] = ()
    subject: Optional[str] = None
    title_label: Optional[LabelCandidate] = None
    sentence_mode: Optional[str] = None
    relations: Tuple[RelationDefinition, ...] = ()
    diagnostics: Tuple[PrefixOverride, ...] = ()

    @property
    def labels(self) -> Tuple[LabelCandidate, ...]:
        labels = tuple(label for term in self.terms for label in term.labels)
        return labels + ((self.title_label,) if self.title_label is not None else ())


def load_document_metadata(text: str, *, source: str,
                           workspace: Optional[Workspace] = None) -> Optional[DocumentMetadata]:
    '''Read LinkedData from raw YAML metadata; a workspace alone never activates it.

    The caller supplies metadata, not an entire Markdown document or a dictionary
    that has already lost duplicate keys. Locations refer to this YAML snapshot.
    Valid metadata without LinkedData returns None.
    Unrelated top-level values remain unconstructed; Title is read only when
    bound by LinkedData.subject. This function does not load files, render text,
    collect other documents, or emit triples.
    '''
    if workspace is not None and not isinstance(workspace, Workspace):
        raise TypeError('workspace must be a loaded Workspace or None')
    with _yaml_snapshot(text, source, MetadataError, 'metadata') as (reader, root, loader):
        if root is None:
            return None
        metadata = {key.value: value for key, value in reader.mapping(root, 'metadata')}
        if 'LinkedData' not in metadata:
            return None
        node = metadata['LinkedData']
        fields = reader.fields(node, 'LinkedData',
                               ('version', 'language', 'prefixes', 'terms', 'subject',
                                'sentence_triples'))
        _read_version(reader, fields, node, loader, 'LinkedData.version')

        inherited = workspace.namespaces if workspace is not None else NamespaceMap()
        bindings = (_read_prefixes(reader, fields['prefixes'], 'LinkedData.prefixes')
                    if 'prefixes' in fields else {})
        namespaces = inherited.with_overrides(bindings)
        diagnostics = []
        if 'prefixes' in fields:
            for key, _ in fields['prefixes'].value:
                previous = inherited.bindings.get(key.value)
                if previous is not None and previous != bindings[key.value]:
                    diagnostics.append(PrefixOverride(
                        reader.location(key), key.value, previous, bindings[key.value]))

        workspace_language = workspace.language if workspace is not None else None
        language = (reader.language(fields['language'], 'LinkedData.language')
                    if 'language' in fields else workspace_language)
        terms = (_read_terms(reader, fields['terms'], namespaces, 'LinkedData.terms')
                 if 'terms' in fields else ())
        subject = None
        title_label = None
        if 'subject' in fields:
            spelling = reader.string(fields['subject'], 'LinkedData.subject')
            try:
                subject = namespaces.expand(spelling)
            except NamespaceError as error:
                reader.fail(fields['subject'], 'LinkedData.subject', str(error))
            if 'Title' in metadata:
                title = ' '.join(reader.string(metadata['Title'], 'Title').split())
                title_label = LabelCandidate(subject, title, language or 'und',
                                             LabelKind.TITLE, reader.location(metadata['Title']))

        relations = RelationRegistry(workspace.relations if workspace is not None else ())
        mode = None
        if 'sentence_triples' in fields:
            field = 'LinkedData.sentence_triples'
            settings = reader.fields(fields['sentence_triples'], field, ('mode', 'relations'))
            if 'mode' not in settings:
                reader.fail(fields['sentence_triples'], field + '.mode',
                            'expected marked or registered_phrases')
            mode = reader.string(settings['mode'], field + '.mode')
            if mode not in ('marked', 'registered_phrases'):
                reader.fail(settings['mode'], field + '.mode', f'unsupported mode {mode!r}')
            if language != 'en':
                reader.fail(fields.get('language', fields['sentence_triples']),
                            'LinkedData.language', 'sentence modes require the supported language en')
            if 'relations' in settings:
                local = _read_relations(reader, settings['relations'], namespaces, language,
                                        field + '.relations')
                relations = relations.with_overrides(local)
            if not any(item.language == language and item.phrases for item in relations.definitions):
                reader.fail(fields['sentence_triples'], field,
                            'sentence mode requires a nonempty compatible relation registry')

        return DocumentMetadata(
            source=source, namespaces=namespaces, language=language,
            workspace_language=workspace_language, terms=terms, subject=subject,
            title_label=title_label, sentence_mode=mode, relations=relations.definitions,
            diagnostics=tuple(diagnostics),
        )
