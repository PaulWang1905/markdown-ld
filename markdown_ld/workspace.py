'''Load namespace, label, and relation declarations from an explicit YAML snapshot.'''
import re
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from typing import Optional, Tuple

from .labels import LabelCandidate, LabelKind
from .namespaces import NamespaceError, NamespaceMap
from .relations import RelationDefinition, RelationError


_YAML = 'tag:yaml.org,2002:'
# Initial display-language profile: language, optional script, optional region.
# This checks structure, not registration in the IANA language-subtag registry.
_LANGUAGE = re.compile(r'[A-Za-z]{2,8}(?:-[A-Za-z]{4})?(?:-(?:[A-Za-z]{2}|[0-9]{3}))?')


class WorkspaceError(ValueError):
    '''Invalid workspace input, with a one-based source location and field.'''

    def __init__(self, message: str, source: str, line: int, column: int,
                 field: str = 'workspace'):
        self.source = source
        self.line = line
        self.column = column
        self.field = field
        super().__init__(f'{source}:{line}:{column}: {field}: {message}')


@dataclass(frozen=True)
class WorkspaceTerm:
    '''A resolved catalogue entry; labels declare display text, never RDF facts.'''

    iri: str
    labels: Tuple[LabelCandidate, ...]
    source: str


@dataclass(frozen=True)
class Workspace:
    '''Validated workspace snapshot; loading it does not activate any document.'''

    namespaces: NamespaceMap
    language: Optional[str]
    terms: Tuple[WorkspaceTerm, ...]
    relations: Tuple[RelationDefinition, ...] = ()
    content_digest: Optional[str] = None

    @property
    def labels(self) -> Tuple[LabelCandidate, ...]:
        return tuple(label for term in self.terms for label in term.labels)


class _Reader:
    '''Inspect YAML nodes before duplicate keys or source marks can be lost.'''

    def __init__(self, source, error_type=WorkspaceError):
        self.source = source
        self.error_type = error_type

    def location(self, node):
        return f'{self.source}:{node.start_mark.line + 1}:{node.start_mark.column + 1}'

    def fail(self, node, field, message):
        mark = node.start_mark if node is not None else None
        raise self.error_type(message, self.source,
                              mark.line + 1 if mark else 1,
                              mark.column + 1 if mark else 1, field)

    def string(self, node, field, allow_empty=False):
        if node.id != 'scalar' or node.tag != _YAML + 'str':
            self.fail(node, field, 'expected a string; quote YAML-sensitive values')
        if not allow_empty and not node.value.strip():
            self.fail(node, field, 'expected a nonempty string')
        return node.value

    def mapping(self, node, field):
        if node is None or node.id != 'mapping' or node.tag != _YAML + 'map':
            self.fail(node, field, 'expected a mapping')
        seen = {}
        for key, value in node.value:
            name = self.string(key, field, allow_empty=True)
            if name in seen:
                self.fail(key, field, f'duplicate key {name!r}; first at {seen[name]}')
            seen[name] = self.location(key)
        return node.value

    def fields(self, node, field, allowed):
        result = {}
        for key, value in self.mapping(node, field):
            if key.value not in allowed:
                self.fail(key, field, f'unsupported field {key.value!r}')
            result[key.value] = value
        return result

    def language(self, node, field):
        value = self.string(node, field)
        if not _LANGUAGE.fullmatch(value):
            self.fail(node, field, 'expected language[-Script][-REGION], e.g. en or zh-Hant-TW')
        return value.lower()


def _read_version(reader, fields, root, loader, field='version'):
    version = fields.get('version')
    if version is None or version.id != 'scalar' or version.tag != _YAML + 'int':
        reader.fail(version or root, field, 'expected integer version 1')
    try:
        version_number = loader.construct_object(version)
    except (ValueError, IndexError):
        reader.fail(version, field, 'expected integer version 1')
    if version_number != 1:
        reader.fail(version, field, f'unsupported version {version_number!r}')


def _read_prefixes(reader, node, field='prefixes'):
    bindings = {}
    for key, value in reader.mapping(node, field):
        entry_field = f'{field}[{key.value!r}]'
        binding = reader.string(value, entry_field)
        try:
            NamespaceMap({key.value: binding})
        except NamespaceError as error:
            reader.fail(key, entry_field, str(error))
        bindings[key.value] = binding
    return bindings


def _read_terms(reader, node, namespaces, field='terms'):
    terms = []
    seen_iris = {}
    for key, value in reader.mapping(node, field):
        entry_field = f'{field}[{key.value!r}]'
        try:
            iri = namespaces.expand(key.value)
        except NamespaceError as error:
            reader.fail(key, entry_field, str(error))
        if iri in seen_iris:
            reader.fail(key, entry_field, f'duplicate resource {iri!r}; first at {seen_iris[iri]}')
        seen_iris[iri] = reader.location(key)
        term = reader.fields(value, entry_field, ('labels',))
        labels = []
        seen_languages = {}
        label_entries = (reader.mapping(term['labels'], entry_field + '.labels')
                         if 'labels' in term else ())
        for label_key, label_value in label_entries:
            label_field = f'{entry_field}.labels[{label_key.value!r}]'
            tag = reader.language(label_key, label_field)
            if tag in seen_languages:
                reader.fail(label_key, label_field,
                            f'duplicate language {tag!r}; first at {seen_languages[tag]}')
            seen_languages[tag] = reader.location(label_key)
            labels.append(LabelCandidate(
                iri, reader.string(label_value, label_field), tag,
                LabelKind.PREFERRED, reader.location(label_value)))
        terms.append(WorkspaceTerm(iri, tuple(labels), reader.location(key)))
    return tuple(terms)


def _read_relations(reader, node, namespaces, language, field='sentence_triples.relations'):
    definitions = []
    seen_iris = {}
    for key, value in reader.mapping(node, field):
        entry_field = f'{field}[{key.value!r}]'
        try:
            iri = namespaces.expand(key.value)
        except NamespaceError as error:
            reader.fail(key, entry_field, str(error))
        if iri in seen_iris:
            reader.fail(key, entry_field,
                        f'duplicate relation {iri!r}; first at {seen_iris[iri]}')
        seen_iris[iri] = reader.location(key)
        entry = reader.fields(value, entry_field, ('phrases',))
        phrases = entry.get('phrases')
        if phrases is None or phrases.id != 'sequence' or phrases.tag != _YAML + 'seq':
            reader.fail(phrases or value, entry_field + '.phrases', 'expected a phrase list')
        texts = tuple(reader.string(item, f'{entry_field}.phrases[{index}]')
                      for index, item in enumerate(phrases.value))
        try:
            definitions.append(RelationDefinition(iri, language, texts, reader.location(key)))
        except RelationError as error:
            reader.fail(key, entry_field, str(error))
    return tuple(definitions)


@contextmanager
def _yaml_snapshot(text, source, error_type=WorkspaceError, field='workspace'):
    '''Share node parsing and cleanup without constructing arbitrary YAML values.'''
    if not isinstance(text, str):
        raise TypeError('text must be a string snapshot')
    if not isinstance(source, str) or not source.strip():
        raise ValueError('source must be a nonempty string identifier')

    import yaml

    class SnapshotLoader(yaml.SafeLoader):
        def compose_node(self, parent, index):
            if self.check_event(yaml.AliasEvent):
                mark = self.peek_event().start_mark
                raise error_type('YAML aliases are unsupported', source,
                                 mark.line + 1, mark.column + 1, field)
            return super().compose_node(parent, index)

    reader = _Reader(source, error_type)
    loader = None
    try:
        loader = SnapshotLoader(text)
        root = loader.get_single_node()
        yield reader, root, loader
    except yaml.YAMLError as error:
        mark = getattr(error, 'problem_mark', None)
        position = getattr(error, 'position', 0)
        line = mark.line + 1 if mark else text.count('\n', 0, position) + 1
        column = mark.column + 1 if mark else position - text.rfind('\n', 0, position)
        raise error_type(getattr(error, 'problem', None) or str(error), source,
                         line, column, field) from error
    finally:
        if loader is not None:
            loader.dispose()


def load_workspace(text: str, *, source: str) -> Workspace:
    '''Parse version 1 workspace declarations, without reading files or rendering.

    PyYAML is imported only when this adapter is called. YAML aliases and merge
    keys are unsupported. Relation phrases supply mappings, never an activation
    mode. Sentence extraction comes in later checkpoints.
    '''
    with _yaml_snapshot(text, source) as (reader, root, loader):
        fields = reader.fields(root, 'workspace',
                               ('version', 'language', 'prefixes', 'terms', 'sentence_triples'))
        _read_version(reader, fields, root, loader)
        language = (reader.language(fields['language'], 'language')
                    if 'language' in fields else None)
        bindings = (_read_prefixes(reader, fields['prefixes']) if 'prefixes' in fields else {})
        namespaces = NamespaceMap(bindings)
        terms = (_read_terms(reader, fields['terms'], namespaces) if 'terms' in fields else ())
        relations = ()
        if 'sentence_triples' in fields:
            settings = reader.fields(fields['sentence_triples'], 'sentence_triples', ('relations',))
            if 'relations' in settings:
                relations = _read_relations(reader, settings['relations'], namespaces, language)
        return Workspace(namespaces, language, terms, relations, sha256(text.encode()).hexdigest())
