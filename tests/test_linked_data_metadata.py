'''Document metadata and workspace scope checks, without site integration.'''
import unittest
from dataclasses import FrozenInstanceError

import yaml

from oxie_linked_data import LabelCatalog, LabelConflictError, LabelKind, RelationRegistry
from oxie_linked_data.metadata import MetadataError, load_document_metadata
from oxie_linked_data.python_markdown import render_mentions
from oxie_linked_data.workspace import load_workspace


SOURCE = 'garden.md:metadata'
BASE = 'https://example.org/entities#'
PREDICATE = 'https://example.org/vocab#locatedIn'
WORKSPACE = '''version: 1
language: en
prefixes:
  "": "https://example.org/entities#"
  animals: "https://example.org/entities#"
  ont: "https://example.org/vocab#"
terms:
  ":felix": {labels: {en: Felix, fr: Félix}}
sentence_triples:
  relations:
    "ont:locatedIn": {phrases: ["is in", "is located in"]}
'''


def load(text='LinkedData: {version: 1}', workspace=None):
    return load_document_metadata(text, source=SOURCE, workspace=workspace)


def workspace(text=WORKSPACE):
    return load_workspace(text, source='workspace.yaml')


class TestDocumentMetadata(unittest.TestCase):
    def test_workspace_never_activates_documents_without_exact_opt_in(self):
        parent = workspace()
        for text in ('', '# Empty header', 'Title: Felix', 'linkeddata: {version: 1}',
                     'Title: Example\nDate: 2026-11-16\nTags: [cat]'):
            with self.subTest(text=text):
                self.assertIsNone(load(text, parent))

    def test_minimal_document_and_unrelated_metadata(self):
        document = load('Title: Example\nDate: 2026-11-16\nLinkedData: {version: 1}')
        self.assertEqual(document.source, SOURCE)
        self.assertEqual(document.namespaces.bindings, {})
        self.assertIsNone(document.language)
        self.assertIsNone(document.workspace_language)
        self.assertIsNone(document.subject)
        self.assertIsNone(document.sentence_mode)
        self.assertEqual(document.labels, ())
        self.assertEqual(document.relations, ())

    def test_inherited_settings_are_separate_from_local_label_declarations(self):
        parent = workspace()
        document = load(workspace=parent)
        self.assertEqual(document.namespaces.bindings, parent.namespaces.bindings)
        self.assertIsNot(document.namespaces, parent.namespaces)
        self.assertEqual(document.language, 'en')
        self.assertEqual(document.workspace_language, 'en')
        self.assertEqual(document.relations, parent.relations)
        self.assertEqual(document.terms, ())
        self.assertEqual(document.labels, ())
        self.assertIsNone(document.sentence_mode)

    def test_prefix_rebindings_report_changes_and_do_not_leak(self):
        parent = workspace()
        document = load('''LinkedData:
  version: 1
  terms:
    ":felix": {labels: {en: "Another Felix"}}
  prefixes:
    "": "https://other.example/#"
    ont: "https://other.example/vocab#"
    animals: "https://example.org/entities#"
    extra: "https://extra.example/#"
''', parent)
        self.assertEqual(document.terms[0].iri, 'https://other.example/#felix')
        self.assertEqual(parent.terms[0].iri, BASE + 'felix')
        self.assertEqual(document.relations[0].predicate, PREDICATE)
        self.assertEqual(document.relations[0].source, parent.relations[0].source)
        self.assertEqual([item.prefix for item in document.diagnostics], ['', 'ont'])
        change = document.diagnostics[0]
        self.assertEqual((change.source, change.inherited, change.replacement),
                         (SOURCE + ':6:5', BASE, 'https://other.example/#'))
        sibling = load(workspace=parent)
        self.assertEqual(sibling.namespaces.expand(':felix'), BASE + 'felix')
        self.assertEqual(sibling.diagnostics, ())
        with self.assertRaises(FrozenInstanceError):
            document.language = 'fr'
        with self.assertRaises(TypeError):
            document.namespaces.bindings[''] = 'https://changed.example/'

    def test_document_can_define_every_setting_without_a_workspace(self):
        text = 'LinkedData:\n' + ''.join('  ' + line + '\n' for line in WORKSPACE.splitlines())
        text = text.replace('  sentence_triples:\n',
                            '  sentence_triples:\n    mode: registered_phrases\n')
        document = load(text)
        self.assertEqual(document.namespaces.expand(':felix'), BASE + 'felix')
        self.assertEqual(document.labels[0].text, 'Felix')
        self.assertEqual(document.sentence_mode, 'registered_phrases')
        self.assertEqual(RelationRegistry(document.relations).resolve('is in', 'en').predicate,
                         PREDICATE)

    def test_subject_binds_only_an_explicit_title_and_preserves_its_source(self):
        document = load('''Title: "  Felix   the cat  "
LinkedData:
  version: 1
  subject: ":felix"
  language: FR
''', workspace())
        self.assertEqual(document.subject, BASE + 'felix')
        self.assertEqual(document.language, 'fr')
        self.assertEqual(document.workspace_language, 'en')
        self.assertEqual(document.title_label.text, 'Felix the cat')
        self.assertEqual(document.title_label.language, 'fr')
        self.assertEqual(document.title_label.kind, LabelKind.TITLE)
        self.assertEqual(document.title_label.source, SOURCE + ':1:8')
        self.assertEqual(document.labels, (document.title_label,))
        self.assertEqual(document.relations[0].language, 'en')
        self.assertIsNone(load('Title: [not, a, label]\nLinkedData: {version: 1}').title_label)
        self.assertIsNone(load('LinkedData: {version: 1, subject: ":felix"}',
                               workspace()).title_label)

    def test_title_language_is_effective_language_or_und_and_text_stays_literal(self):
        text = '''Title: "**Felix** & :garden"
LinkedData: {version: 1, subject: "https://example.org/entities#felix"}
'''
        for parent, expected in ((None, 'und'), (workspace(), 'en')):
            with self.subTest(language=expected):
                document = load(text, parent)
                self.assertEqual(document.title_label.language, expected)
                self.assertEqual(document.title_label.text, '**Felix** & :garden')

    def test_terms_contribute_shared_labels_instead_of_overriding_preferences(self):
        parent = workspace()
        text = '''Title: The cat
LinkedData:
  version: 1
  subject: ":felix"
  terms:
    "animals:felix": {labels: {en: Felix}}
'''
        document = load(text, parent)
        catalog = LabelCatalog(parent.labels + document.labels)
        choice = catalog.resolve(BASE + 'felix', ':felix', 'en')
        self.assertEqual(choice.text, 'Felix')
        self.assertEqual(len(choice.sources), 2)
        conflicting = load(text.replace('en: Felix', 'en: Another'), parent)
        with self.assertRaises(LabelConflictError) as caught:
            LabelCatalog(parent.labels + conflicting.labels)
        self.assertIn(parent.labels[0].source, caught.exception.sources)
        self.assertIn(conflicting.labels[0].source, caught.exception.sources)

    def test_metadata_feeds_combined_renderer_with_workspace_language_fallback(self):
        parent = workspace()
        document = load('''Title: Garden
LinkedData:
  version: 1
  language: en-GB
  subject: ":garden"
''', parent)
        result = render_mentions(
            ':felix and [the cat](:felix) visit :garden.', document.namespaces,
            source='garden.md', labels=LabelCatalog(parent.labels + document.labels),
            language=document.language, workspace_language=document.workspace_language,
        )
        self.assertEqual(result.html, '<p><span>Felix</span> and '
                         '<a href="https://example.org/entities#felix">the cat</a> '
                         'visit <span>Garden</span>.</p>')
        self.assertEqual([item.iri for item in result.mentions],
                         [BASE + 'felix', BASE + 'felix', BASE + 'garden'])

    def test_both_sentence_modes_require_explicit_document_activation(self):
        parent = workspace()
        for mode in ('marked', 'registered_phrases'):
            with self.subTest(mode=mode):
                document = load('LinkedData: {version: 1, sentence_triples: {mode: '
                                + mode + '}}', parent)
                self.assertEqual(document.sentence_mode, mode)
                self.assertEqual(document.relations, parent.relations)
        self.assertIsNone(load(workspace=parent).sentence_mode)

    def test_local_relation_replaces_whole_list_without_changing_siblings(self):
        parent = workspace()
        text = '''LinkedData:
  version: 1
  sentence_triples:
    mode: registered_phrases
    relations:
      "ont:locatedIn": {phrases: ["is in"]}
'''
        document = load(text, parent)
        registry = RelationRegistry(document.relations)
        self.assertEqual(registry.resolve('is in', 'en').predicate, PREDICATE)
        self.assertIsNone(registry.resolve('is located in', 'en').predicate)
        self.assertEqual(document.relations[0].source, SOURCE + ':6:7')
        sibling = RelationRegistry(load(workspace=parent).relations)
        self.assertEqual(sibling.resolve('is located in', 'en').predicate, PREDICATE)

    def test_empty_phrase_list_disables_only_its_expanded_predicate(self):
        parent = workspace()
        text = '''LinkedData:
  version: 1
  prefixes: {ont: "https://other.example/vocab#"}
  sentence_triples:
    mode: marked
    relations:
      "https://example.org/vocab#locatedIn": {phrases: []}
      "ont:locatedIn": {phrases: ["is in"]}
'''
        document = load(text, parent)
        registry = RelationRegistry(document.relations)
        self.assertEqual(registry.resolve('is in', 'en').predicate,
                         'https://other.example/vocab#locatedIn')
        self.assertIsNone(registry.resolve('is in', 'en', predicate=PREDICATE).predicate)
        self.assertEqual(parent.relations[0].phrases, ('is in', 'is located in'))
        with self.assertRaisesRegex(MetadataError, 'nonempty compatible'):
            load(text.replace('      "ont:locatedIn": {phrases: ["is in"]}\n', ''), parent)

    def test_rebound_prefix_does_not_replace_inherited_rule_by_spelling(self):
        document = load('''LinkedData:
  version: 1
  prefixes: {ont: "https://other.example/vocab#"}
  sentence_triples:
    mode: registered_phrases
    relations:
      "ont:locatedIn": {phrases: ["is in"]}
''', workspace())
        choice = RelationRegistry(document.relations).resolve('is in', 'en')
        self.assertTrue(choice.ambiguous)
        self.assertIsNone(choice.predicate)
        self.assertEqual({item.predicate for item in choice.definitions},
                         {PREDICATE, 'https://other.example/vocab#locatedIn'})
        self.assertEqual(len(choice.sources), 2)

    def test_sentence_modes_reject_missing_language_and_incompatible_registry(self):
        for mode in ('marked', 'registered_phrases'):
            text = 'LinkedData: {version: 1, sentence_triples: {mode: ' + mode + '}}'
            for parent in (None, workspace('version: 1\nlanguage: en')):
                with self.subTest(mode=mode, parent=parent):
                    with self.assertRaises(MetadataError):
                        load(text, parent)
            for language in ('fr', 'en-GB', 'und'):
                with self.subTest(mode=mode, language=language):
                    with self.assertRaisesRegex(MetadataError, 'supported language en'):
                        load(text.replace('version: 1', 'version: 1, language: ' + language),
                             workspace())

    def test_invalid_shapes_types_versions_and_unknown_semantic_fields_fail(self):
        cases = ['[]', 'null', 'LinkedData: null', 'LinkedData: []', 'LinkedData: {}',
                 'LinkedData: {version: 1, extra: ignored}']
        for value in ('true', '1.0', '"1"', 'null', '2', '!!int "bad"', '!!int ""'):
            cases.append('LinkedData: {version: ' + value + '}')
        for field, values in (
            ('language', ('null', '[en]', 'en_US', 'en--GB', 'true')),
            ('prefixes', ('null', '[]', '{ont: /relative}', '{http: "https://a.org/"}')),
            ('terms', ('null', '[]', '{":felix": null}', '{":felix": {label: Felix}}')),
            ('subject', ('null', 'true', '[":felix"]', '"unknown:felix"', '"a cat"')),
            ('sentence_triples', ('null', '[]', '{}', '{relations: {}}', '{mode: guess}',
                                  '{mode: true}', '{mode: " marked "}',
                                  '{mode: marked, relations: null}',
                                  '{mode: marked, relations: {"ont:locatedIn": {}}}',
                                  '{mode: marked, relations: {"ont:locatedIn": {phrases: ["in"]}}}')),
        ):
            for value in values:
                cases.append('LinkedData: {version: 1, ' + field + ': ' + value + '}')
        for text in cases:
            with self.subTest(text=text):
                with self.assertRaises(MetadataError) as caught:
                    load(text, workspace())
                self.assertEqual(caught.exception.source, SOURCE)

    def test_invalid_bound_titles_and_subjects_do_not_create_labels(self):
        for value in ('null', '42', 'true', '[]', '{}', '" "'):
            with self.subTest(title=value):
                with self.assertRaisesRegex(MetadataError, 'Title:'):
                    load('Title: ' + value + '\nLinkedData: {version: 1, subject: ":felix"}',
                         workspace())
        with self.assertRaisesRegex(MetadataError, 'LinkedData.subject:.*Undefined prefix'):
            load('LinkedData: {version: 1, subject: ":felix"}')

    def test_duplicate_keys_iris_and_language_tags_cannot_be_overwritten(self):
        cases = (
            'LinkedData: {version: 1}\nLinkedData: {version: 1}',
            'LinkedData: {version: 1, version: 1}',
            'Title: First\nTitle: Second\nLinkedData: {version: 1}',
            'LinkedData: {version: 1, prefixes: {a: "https://a.org/", a: "https://b.org/"}}',
            'LinkedData: {version: 1, terms: {":felix": {}, "animals:felix": {}}}',
            'LinkedData: {version: 1, terms: {":felix": {labels: {en: Cat, EN: Cat}}}}',
            'LinkedData: {version: 1, sentence_triples: {mode: marked, mode: marked}}',
            '''LinkedData:
  version: 1
  sentence_triples:
    mode: marked
    relations:
      "ont:locatedIn": {phrases: ["is in"]}
      "https://example.org/vocab#locatedIn": {phrases: []}
''',
        )
        for text in cases:
            with self.subTest(text=text):
                with self.assertRaisesRegex(MetadataError, 'duplicate.*first at'):
                    load(text, workspace())

    def test_yaml_failures_use_metadata_error_and_keep_other_loaders_unchanged(self):
        for text in ('LinkedData: [', 'LinkedData: {version: 1}\n---\nTitle: Other',
                     'LinkedData: {version: 1, language: "\x00"}',
                     'base: &base {version: 1}\nLinkedData: *base',
                     'LinkedData: {<<: {version: 1}}',
                     'LinkedData: !custom {version: 1}',
                     'LinkedData: {version: 1, language: !custom en}',
                     'LinkedData: {version: 1, terms: !!python/object:builtins.object {}}'):
            with self.subTest(text=text):
                with self.assertRaises(MetadataError) as caught:
                    load(text)
                self.assertGreaterEqual(caught.exception.line, 1)
                self.assertGreaterEqual(caught.exception.column, 1)
        self.assertEqual(yaml.safe_load('a: &value [1]\nb: *value'), {'a': [1], 'b': [1]})

    def test_errors_report_snapshot_location_and_complete_field_path(self):
        with self.assertRaises(MetadataError) as caught:
            load('Title: Felix\nLinkedData:\n  version: 1\n  version: 1\n')
        self.assertEqual((caught.exception.line, caught.exception.column), (4, 3))
        self.assertIn(SOURCE + ':3:3', str(caught.exception))
        with self.assertRaises(MetadataError) as caught:
            load('LinkedData:\n  version: 1\n  terms:\n    "missing:cat": {}\n')
        self.assertEqual((caught.exception.line, caught.exception.column), (4, 5))
        self.assertEqual(caught.exception.field, "LinkedData.terms['missing:cat']")

    def test_input_is_a_snapshot_and_workspace_is_typed(self):
        for value in (None, b'LinkedData: {}', {'LinkedData': {'version': 1}}):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    load(value)
        for source in ('', ' ', None):
            with self.subTest(source=source):
                with self.assertRaises(ValueError):
                    load_document_metadata('LinkedData: {version: 1}', source=source)
        with self.assertRaises(TypeError):
            load(workspace={})
        with self.assertRaises(MetadataError):
            load('garden.md')


if __name__ == '__main__':
    unittest.main()
