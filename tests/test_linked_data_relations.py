'''Deterministic phrase lookup, independent of YAML, Markdown, and RDF output.'''
import unittest
from dataclasses import FrozenInstanceError

from oxie_linked_data import RelationDefinition, RelationError, RelationRegistry


LOCATED_IN = 'https://example.org/vocab#locatedIn'
PART_OF = 'https://example.org/vocab#partOf'


def rule(predicate=LOCATED_IN, phrases=('is in', 'is located in'),
         language='en', source='workspace.yaml:8:3'):
    return RelationDefinition(predicate, language, phrases, source)


class TestRelationRegistry(unittest.TestCase):
    def test_declared_phrase_selects_predicate_with_provenance(self):
        declaration = rule()
        registry = RelationRegistry([declaration])
        for phrase in declaration.phrases:
            with self.subTest(phrase=phrase):
                choice = registry.resolve(phrase, 'en')
                self.assertEqual(choice.predicate, LOCATED_IN)
                self.assertEqual(choice.sources, (declaration.source,))
                self.assertEqual(choice.definitions, (declaration,))
                self.assertFalse(choice.ambiguous)

    def test_normalization_folds_whitespace_but_preserves_case(self):
        declaration = rule(phrases=(' is\tin ', 'is in', 'is\nlocated\u00a0in'), language='EN')
        self.assertEqual(declaration.phrases, ('is in', 'is located in'))
        registry = RelationRegistry([declaration])
        self.assertEqual(registry.resolve('is\u00a0\tin', 'EN').predicate, LOCATED_IN)
        self.assertIsNone(registry.resolve('Is in', 'en').predicate)

    def test_unknown_negative_modal_and_partial_phrases_never_match(self):
        registry = RelationRegistry([rule()])
        for phrase in ('', '  ', 'in', 'is not in', 'may be in', 'is probably in',
                       'is in today', 'is in.', 'is located inside', '**is in**',
                       'Felix is in the garden.', 'ｉｓ ｉｎ'):
            with self.subTest(phrase=phrase):
                choice = registry.resolve(phrase, 'en')
                self.assertIsNone(choice.predicate)
                self.assertFalse(choice.ambiguous)
                self.assertEqual(choice.definitions, ())

    def test_language_is_exact_without_implicit_fallback_or_translation(self):
        registry = RelationRegistry([rule()])
        for language in ('fr', 'und', 'en-GB', ' en '):
            with self.subTest(language=language):
                self.assertIsNone(registry.resolve('is in', language).predicate)
        self.assertIsNone(RelationRegistry().resolve('is in', 'en').predicate)

    def test_ambiguous_phrase_retains_all_choices_independently_of_order(self):
        definitions = [rule(), rule(PART_OF, ('is in',), source='other.yaml:3:3')]
        expected = RelationRegistry(definitions).resolve('is in', 'en')
        self.assertIsNone(expected.predicate)
        self.assertTrue(expected.ambiguous)
        self.assertEqual({item.predicate for item in expected.definitions}, {LOCATED_IN, PART_OF})
        self.assertEqual(expected.sources, ('other.yaml:3:3', 'workspace.yaml:8:3'))
        self.assertEqual(RelationRegistry(reversed(definitions)).resolve('is in', 'en'), expected)

    def test_explicit_predicate_disambiguates_only_its_own_registered_phrases(self):
        registry = RelationRegistry([rule(), rule(PART_OF, ('is in',))])
        choice = registry.resolve('is in', 'en', predicate=PART_OF)
        self.assertEqual(choice.predicate, PART_OF)
        self.assertFalse(choice.ambiguous)
        for phrase, predicate in (('is located in', PART_OF), ('is not in', LOCATED_IN),
                                  ('is in', 'https://other.example/#unknown')):
            with self.subTest(phrase=phrase, predicate=predicate):
                self.assertIsNone(registry.resolve(phrase, 'en', predicate=predicate).predicate)

    def test_overrides_replace_whole_list_and_keep_other_entries(self):
        parent = RelationRegistry([rule(), rule(PART_OF, ('is in',))])
        child = parent.with_overrides([rule(phrases=('is located in',), source='page.md:4:3')])
        self.assertEqual(child.resolve('is in', 'en').predicate, PART_OF)
        self.assertEqual(child.resolve('is located in', 'en').sources, ('page.md:4:3',))
        self.assertTrue(parent.resolve('is in', 'en').ambiguous)
        self.assertTrue(parent.with_overrides([]).resolve('is in', 'en').ambiguous)

    def test_empty_override_removes_a_mapping_without_altering_parent(self):
        parent = RelationRegistry([rule()])
        removal = rule(phrases=(), source='page.md:4:3')
        child = parent.with_overrides([removal])
        self.assertIsNone(child.resolve('is in', 'en').predicate)
        self.assertEqual(child.definitions, (removal,))
        self.assertEqual(parent.resolve('is in', 'en').predicate, LOCATED_IN)
        self.assertEqual(child.with_overrides([rule()]).resolve('is in', 'en').predicate,
                         LOCATED_IN)

    def test_duplicate_declarations_in_one_scope_name_both_sources(self):
        duplicates = [rule(), rule(language='EN', source='second.yaml:2:1')]
        for build in (RelationRegistry, RelationRegistry().with_overrides):
            with self.subTest(build=build):
                with self.assertRaises(RelationError) as caught:
                    build(duplicates)
                self.assertIn('workspace.yaml:8:3', str(caught.exception))
                self.assertIn('second.yaml:2:1', str(caught.exception))

    def test_inputs_are_snapshots_and_result_records_are_immutable(self):
        phrases = ['is in']
        declaration = rule(phrases=phrases)
        definitions = [declaration]
        registry = RelationRegistry(definitions)
        phrases.clear()
        definitions.clear()
        self.assertEqual(registry.resolve('is in', 'en').predicate, LOCATED_IN)
        with self.assertRaises(FrozenInstanceError):
            declaration.phrases = ()
        with self.assertRaises(FrozenInstanceError):
            registry.resolve('is in', 'en').definitions = ()

    def test_phrase_normalization_never_changes_predicate_identity(self):
        composed = 'https://example.org/vocab#café'
        decomposed = 'https://example.org/vocab#cafe\u0301'
        choice = RelationRegistry([rule(composed), rule(decomposed)]).resolve('is in', 'en')
        self.assertTrue(choice.ambiguous)
        self.assertEqual({item.predicate for item in choice.definitions}, {composed, decomposed})

    def test_invalid_declarations_are_rejected_before_lookup(self):
        cases = [('predicate', value) for value in (':locatedIn', '/relative', None, 1)]
        cases += [('language', value) for value in (None, '', 'fr', 'en-GB')]
        cases += [('source', value) for value in (None, '', ' ')]
        cases += [('phrases', value) for value in ('is in', None, {'is in'}, [None],
                                                  [''], ['in'], ['is not in'], ['Is in'])]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                with self.assertRaises(RelationError):
                    rule(**{field: value})
        with self.assertRaises(TypeError):
            RelationRegistry(['is in'])


if __name__ == '__main__':
    unittest.main()
