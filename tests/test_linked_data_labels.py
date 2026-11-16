'''Label-policy checks, independent of Markdown and site generation.'''
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

import oxie_linked_data
from oxie_linked_data import (
    LabelCandidate, LabelCatalog, LabelChoice, LabelConflictError, LabelKind,
)


FELIX = 'https://example.org/entities.html#felix'


def label(text='Felix', kind=LabelKind.PREFERRED, language='en',
          source='workspace.yaml', iri=FELIX):
    return LabelCandidate(iri, text, language, kind, source)


class TestLabelCatalog(unittest.TestCase):
    def test_missing_label_preserves_each_authored_spelling(self):
        catalog = LabelCatalog()
        for spelling in (':felix', 'animals:felix'):
            with self.subTest(spelling=spelling):
                self.assertEqual(catalog.resolve(FELIX, spelling, 'en'),
                                 LabelChoice(spelling))

    def test_later_sources_work_independently_of_collection_order(self):
        candidates = [
            label('the cat', LabelKind.OCCURRENCE, source='early.md'),
            label(source='later.md'),
            label(source='workspace.yaml'),
        ]
        expected = LabelChoice('Felix', ('later.md', 'workspace.yaml'))
        for order in (candidates, reversed(candidates)):
            self.assertEqual(LabelCatalog(order).resolve(FELIX, ':felix', 'en'),
                             expected)

    def test_explicit_wording_overrides_display_without_changing_catalog(self):
        catalog = LabelCatalog([label()])
        self.assertEqual(catalog.resolve(FELIX, ':felix', 'en',
                                         explicit_label='the cat'),
                         LabelChoice('the cat'))
        self.assertEqual(catalog.resolve(FELIX, ':felix', 'en').text, 'Felix')

    def test_each_kind_precedes_the_lower_kinds(self):
        for kind in LabelKind:
            with self.subTest(kind=kind):
                candidates = [label('Chosen', kind)]
                candidates.extend(label('Other', lower) for lower in LabelKind
                                  if lower > kind)
                self.assertEqual(LabelCatalog(candidates).resolve(
                    FELIX, ':felix', 'en').text, 'Chosen')

    def test_conflicting_preferences_fail_even_in_an_unused_language(self):
        for candidates in ([label('Felix'), label('Félix', language='fr'),
                            label('Le chat', language='FR', source='other.md')],
                           [label('Other', source='z.md'), label(source='a.md')]):
            with self.subTest(candidates=candidates):
                with self.assertRaises(LabelConflictError) as caught:
                    LabelCatalog(candidates)
                self.assertEqual(caught.exception.iri, FELIX)
                self.assertEqual(len(caught.exception.sources), 2)
                self.assertIn(caught.exception.language, ('en', 'fr'))

    def test_ambiguity_keeps_id_and_does_not_fall_back_to_another_tier(self):
        candidates = [label('Felix', LabelKind.TITLE, source='a.md'),
                      label('The cat', LabelKind.TITLE, source='b.md'),
                      label('Felix', LabelKind.OCCURRENCE),
                      label('Félix', language='fr')]
        expected = LabelChoice(':felix', ('a.md', 'b.md'), ambiguous=True)
        self.assertEqual(LabelCatalog(candidates).resolve(
            FELIX, ':felix', 'en', 'fr'), expected)

    def test_identical_occurrences_coalesce_and_sources_are_unique(self):
        candidate = label(kind=LabelKind.OCCURRENCE, source='later.md')
        self.assertEqual(LabelCatalog([candidate, candidate]).resolve(
            FELIX, ':felix', 'en'), LabelChoice('Felix', ('later.md',)))

    def test_language_precedes_kind_and_matches_case_insensitively(self):
        catalog = LabelCatalog([label(), label('Félix', LabelKind.OCCURRENCE,
                                               language='fr')])
        self.assertEqual(catalog.resolve(FELIX, ':felix', 'FR', 'en').text, 'Félix')

    def test_language_fallback_is_explicit_then_untagged(self):
        catalog = LabelCatalog([label(), label('Neutral', language='und')])
        self.assertEqual(catalog.resolve(FELIX, ':felix', 'en-GB', 'en').text, 'Felix')
        self.assertEqual(catalog.resolve(FELIX, ':felix', 'en-GB').text, 'Neutral')
        self.assertEqual(LabelCatalog([label()]).resolve(
            FELIX, ':felix', 'fr').text, ':felix')

    def test_identity_and_label_text_are_not_normalized(self):
        catalog = LabelCatalog([label('  Félix & :garden  ')])
        self.assertEqual(catalog.resolve(FELIX, ':felix', 'en').text,
                         '  Félix & :garden  ')
        self.assertEqual(catalog.resolve(FELIX.upper(), ':felix', 'en').text, ':felix')
        self.assertEqual(catalog.resolve('https://other.example/#felix',
                                         ':felix', 'en').text, ':felix')

    def test_input_mutation_does_not_change_a_catalog_snapshot(self):
        candidates = [label()]
        catalog = LabelCatalog(candidates)
        candidates.clear()
        self.assertEqual(catalog.resolve(FELIX, ':felix', 'en').text, 'Felix')
        self.assertEqual(LabelCatalog(candidates).resolve(FELIX, ':felix', 'en').text,
                         ':felix')
        candidates.append(label('New name'))
        self.assertEqual(LabelCatalog(candidates).resolve(FELIX, ':felix', 'en').text,
                         'New name')

    def test_candidates_are_immutable_and_reject_empty_fields(self):
        candidate = label()
        with self.assertRaises(FrozenInstanceError):
            candidate.text = 'Other'
        for field in ('iri', 'text', 'language', 'source'):
            for value in ('', '  ', None, True):
                fields = dict(iri=FELIX, text='Felix', language='en',
                              kind=LabelKind.PREFERRED, source='workspace.yaml')
                fields[field] = value
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValueError):
                        LabelCandidate(**fields)
        with self.assertRaises(TypeError):
            label(kind=1)

    def test_library_imports_and_runs_without_oxie_or_third_party_packages(self):
        with tempfile.TemporaryDirectory() as directory:
            package = Path(oxie_linked_data.__file__).parent
            shutil.copytree(package, Path(directory) / 'oxie_linked_data')
            script = '''
import sys
sys.path.insert(0, sys.argv[1])
from oxie_linked_data import LabelCatalog, NamespaceMap, RelationDefinition, RelationRegistry
from oxie_linked_data.workspace import load_workspace
from oxie_linked_data.metadata import DocumentMetadata, load_document_metadata
from oxie_linked_data.collection import collect_labels
from oxie_linked_data.compiler import DocumentInput, compile_references
from oxie_linked_data.python_markdown import render_link_mentions, render_mentions
from oxie_linked_data.bare import scan_bare_candidates
from oxie_linked_data.python_markdown_bare import render_bare_mentions
from oxie_linked_data.python_markdown_labels import collect_link_labels
iri = NamespaceMap({'': 'https://example.org/#'}).expand(':felix')
assert iri == 'https://example.org/#felix'
assert LabelCatalog().resolve(iri, ':felix').text == ':felix'
document = DocumentMetadata('document.md', NamespaceMap(), None, None)
assert collect_labels([document, None]).resolve(iri, ':felix').text == ':felix'
assert DocumentInput('plain.md', ':felix').metadata is None
assert compile_references([]).documents == ()
rule = RelationDefinition('https://example.org/#locatedIn', 'en', ('is in',), 'workspace')
assert RelationRegistry([rule]).resolve('is in', 'en').predicate == rule.predicate
assert scan_bare_candidates(':felix', source='text', start=0, end=6)[0].spelling == ':felix'
assert 'oxie' not in sys.modules
assert 'yaml' not in sys.modules
assert 'markdown' not in sys.modules
'''
            result = subprocess.run(
                [sys.executable, '-I', '-S', '-B', '-c', script, directory],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
