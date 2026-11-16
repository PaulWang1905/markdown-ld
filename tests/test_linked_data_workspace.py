'''Workspace input checks, without Markdown rendering or site integration.'''
import unittest
from dataclasses import FrozenInstanceError

import yaml

from oxie_linked_data import LabelCatalog, LabelKind
from oxie_linked_data.workspace import WorkspaceError, load_workspace


SOURCE = 'linked-data/workspace.yaml'
BASE = 'https://example.org/entities.html#'
WORKSPACE = '''version: 1
language: en
prefixes:
  "": "https://example.org/entities.html#"
  animals: "https://example.org/entities.html#"
  ont: "https://example.org/vocab#"
terms:
  ":felix":
    labels: {en: "Felix", fr: "Félix"}
  ":garden":
    labels: {en: "the garden"}
  "ont:Cat": {}
'''


def load(text=WORKSPACE):
    return load_workspace(text, source=SOURCE)


class TestWorkspace(unittest.TestCase):
    def test_resolved_labels_feed_catalog_and_preserve_missing_name(self):
        workspace = load()
        catalog = LabelCatalog(workspace.labels)
        self.assertEqual(workspace.language, 'en')
        self.assertEqual([term.iri for term in workspace.terms],
                         [BASE + 'felix', BASE + 'garden', 'https://example.org/vocab#Cat'])
        for token, expected in [('animals:felix', 'Felix'), (':garden', 'the garden'),
                                (':unknown', ':unknown')]:
            with self.subTest(token=token):
                self.assertEqual(catalog.resolve(workspace.namespaces.expand(token), token,
                                                 workspace_language=workspace.language).text,
                                 expected)
        self.assertEqual(catalog.resolve(BASE + 'felix', ':felix', 'fr').text, 'Félix')
        self.assertEqual(catalog.resolve(BASE + 'felix', ':felix', 'en',
                                         explicit_label='the cat').text, 'the cat')
        self.assertTrue(all(label.kind == LabelKind.PREFERRED for label in workspace.labels))
        self.assertEqual(workspace.terms[0].source, SOURCE + ':8:3')
        self.assertEqual(workspace.labels[0].source, SOURCE + ':9:18')

    def test_minimal_workspace_and_empty_optional_maps(self):
        for text in ('version: 1', 'version: 1\nprefixes: {}\nterms: {}'):
            with self.subTest(text=text):
                workspace = load(text)
                self.assertIsNone(workspace.language)
                self.assertEqual(workspace.namespaces.bindings, {})
                self.assertEqual(workspace.terms, ())
                self.assertEqual(workspace.labels, ())

    def test_full_iri_without_prefixes_and_plain_label_text(self):
        text = '''version: 1
terms:
  "https://example.org/entities.html#felix":
    labels: {und: "  **Felix** & :garden <cat>  "}
'''
        workspace = load(text)
        label = workspace.labels[0]
        self.assertEqual(label.iri, BASE + 'felix')
        self.assertEqual(label.language, 'und')
        self.assertEqual(label.text, '  **Felix** & :garden <cat>  ')

    def test_language_script_and_region_keys_match_case_insensitively(self):
        for language in ('EN', 'en-GB', 'zh-Hant-TW', 'es-419', 'und'):
            with self.subTest(language=language):
                workspace = load('version: 1\nlanguage: ' + language)
                self.assertEqual(workspace.language, language.lower())
        workspace = load(WORKSPACE.replace('en:', 'EN:'))
        self.assertEqual(workspace.labels[0].language, 'en')

    def test_snapshot_is_immutable_and_override_does_not_rebind_terms(self):
        workspace = load()
        with self.assertRaises(FrozenInstanceError):
            workspace.language = 'fr'
        with self.assertRaises(FrozenInstanceError):
            workspace.terms[0].iri = 'https://other.example/#felix'
        with self.assertRaises(TypeError):
            workspace.namespaces.bindings[''] = 'https://other.example/#'
        child = workspace.namespaces.with_overrides({'': 'https://other.example/#'})
        self.assertNotEqual(child.expand(':felix'), workspace.terms[0].iri)
        self.assertEqual(workspace.terms[0].iri, BASE + 'felix')
        self.assertEqual(load(WORKSPACE.replace('"Felix"', '"New name"')).labels[0].text,
                         'New name')
        self.assertEqual(workspace.labels[0].text, 'Felix')

    def test_duplicate_keys_at_each_mapping_level_fail_before_overwrite(self):
        cases = (
            'version: 1\nversion: 1',
            'version: 1\nprefixes: {ont: "https://a.org/", ont: "https://b.org/"}',
            WORKSPACE + '  ":felix": {}\n',
            WORKSPACE.replace('labels: {en: "Felix", fr: "Félix"}',
                              'labels: {}\n    labels: {}'),
            WORKSPACE.replace('fr: "Félix"', 'en: "Other"'),
        )
        for text in cases:
            with self.subTest(text=text):
                with self.assertRaisesRegex(WorkspaceError, 'duplicate key.*first at'):
                    load(text)

    def test_duplicate_expanded_resource_and_language_are_errors(self):
        for extra in ('  "animals:felix": {}\n',
                      '  "https://example.org/entities.html#felix": {}\n'):
            with self.subTest(extra=extra):
                with self.assertRaisesRegex(WorkspaceError, 'duplicate resource.*first at'):
                    load(WORKSPACE + extra)
        with self.assertRaisesRegex(WorkspaceError, 'duplicate language.*first at'):
            load(WORKSPACE.replace('fr: "Félix"', 'EN: "Felix"'))

    def test_schema_version_is_required_and_typed(self):
        for text in ('', '{}', '[]', 'version: true', 'version: 1.0', 'version: "1"',
                     'version: null', 'version: 2', 'version: !!int "bad"',
                     'version: !!int ""', 'version: !!int []'):
            with self.subTest(text=text):
                with self.assertRaises(WorkspaceError):
                    load(text)

    def test_unknown_fields_and_unimplemented_sentence_rules_are_not_ignored(self):
        for text in ('version: 1\nlanguages: en',
                     'version: 1\nsentence_triples: {mode: registered_phrases}',
                     WORKSPACE.replace('"ont:Cat": {}', '"ont:Cat": {label: "Cat"}')):
            with self.subTest(text=text):
                with self.assertRaisesRegex(WorkspaceError, 'unsupported field'):
                    load(text)

    def test_invalid_prefixes_and_term_identifiers_have_field_context(self):
        for text, field in (
            ('version: 1\nprefixes: {http: "https://example.org/"}', "prefixes['http']"),
            ('version: 1\nprefixes: {ont: /relative}', "prefixes['ont']"),
            ('version: 1\nterms: {":felix": {}}', "terms[':felix']"),
            ('version: 1\nterms: {"https://bad iri/": {}}', "terms['https://bad iri/']"),
        ):
            with self.subTest(text=text):
                with self.assertRaises(WorkspaceError) as caught:
                    load(text)
                self.assertEqual(caught.exception.field, field)

    def test_wrong_shapes_and_scalar_types_are_rejected(self):
        cases = (
            'version: 1\nprefixes: []', 'version: 1\nprefixes: null',
            'version: 1\nprefixes: {ont: 1}', 'version: 1\nterms: []',
            'version: 1\nterms: null', 'version: 1\nlanguage: null',
            'version: 1\nlanguage: [en]', 'version: 1\nlanguage: 42',
            WORKSPACE.replace('"ont:Cat": {}', '"ont:Cat": null'),
            WORKSPACE.replace('{en: "Felix", fr: "Félix"}', '[Felix]'),
            WORKSPACE.replace('{en: "Felix", fr: "Félix"}', 'null'),
        )
        for value in ('true', '2026-11-16', '42', 'null', '[]', '{}', '" "', '""'):
            cases += (WORKSPACE.replace('"Felix"', value),)
        for text in cases:
            with self.subTest(text=text):
                with self.assertRaises(WorkspaceError):
                    load(text)

    def test_unsupported_language_forms_are_not_silently_accepted(self):
        for language in ('e', 'en_US', 'en-12', 'en-', 'en--GB', 'englishish',
                         'en-u-ca-gregory', 'x-private', 'de-1901', '" en "'):
            for text in ('version: 1\nlanguage: ' + language,
                         WORKSPACE.replace('fr: "Félix"', language + ': "Félix"')):
                with self.subTest(text=text):
                    with self.assertRaises(WorkspaceError):
                        load(text)

    def test_yaml_sensitive_keys_must_be_quoted(self):
        for key in ('on', 'null', '12', '[a, b]'):
            with self.subTest(key=key):
                with self.assertRaisesRegex(WorkspaceError, 'expected a string'):
                    load(f'version: 1\nprefixes: {{{key}: "https://example.org/"}}')
        workspace = load('version: 1\nprefixes: {"on": "https://example.org/"}')
        self.assertEqual(workspace.namespaces.expand('on:cat'), 'https://example.org/cat')

    def test_aliases_merges_and_custom_tags_cannot_bypass_validation(self):
        for text in ('version: 1\nterms: &terms {":felix": *terms}',
                     'version: 1\nlanguage: &lang en\nterms: *lang',
                     'version: 1\nprefixes: {<<: {ont: "https://example.org/"}}',
                     'version: 1\nterms: !!python/object:builtins.object {}',
                     WORKSPACE.replace('"Felix"', '!custom Felix'),
                     'version: 1\nlanguage: !!str []'):
            with self.subTest(text=text):
                with self.assertRaises(WorkspaceError):
                    load(text)
        # The adapter must not change PyYAML's loaders used by existing Oxie code.
        self.assertEqual(yaml.safe_load('a: &value [1]\nb: *value'), {'a': [1], 'b': [1]})

    def test_syntax_errors_and_multiple_documents_report_source(self):
        for text in ('version: [', 'version: 1\n---\nversion: 1',
                     'version: 1\nlanguage: "\x00"'):
            with self.subTest(text=text):
                with self.assertRaises(WorkspaceError) as caught:
                    load(text)
                self.assertEqual(caught.exception.source, SOURCE)
                self.assertGreaterEqual(caught.exception.line, 1)
                self.assertGreaterEqual(caught.exception.column, 1)
                self.assertIn(SOURCE, str(caught.exception))

    def test_error_points_to_duplicate_and_identifies_original_definition(self):
        with self.assertRaises(WorkspaceError) as caught:
            load('version: 1\nlanguage: en\nlanguage: fr\n')
        error = caught.exception
        self.assertEqual((error.line, error.column), (3, 1))
        self.assertIn(SOURCE + ':2:1', str(error))

    def test_invalid_character_reports_its_actual_line_and_column(self):
        with self.assertRaises(WorkspaceError) as caught:
            load('version: 1\nlanguage: "\x00"')
        self.assertEqual((caught.exception.line, caught.exception.column), (2, 12))

    def test_loader_accepts_text_snapshots_and_never_interprets_paths_as_files(self):
        for value in (None, b'version: 1', {}):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    load(value)
        for source in ('', ' ', None):
            with self.subTest(source=source):
                with self.assertRaises(ValueError):
                    load_workspace('version: 1', source=source)
        with self.assertRaises(WorkspaceError):
            load(SOURCE)


if __name__ == '__main__':
    unittest.main()
