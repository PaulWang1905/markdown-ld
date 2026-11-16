'''Explicit statement identity, role validation, and occurrence provenance.'''
import subprocess
import sys
import unittest
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

from oxie_linked_data import NamespaceMap, RelationDefinition, RelationRegistry
from oxie_linked_data.namespaces import NamespaceError
from oxie_linked_data.statements import (
    AssertionOccurrence, IriTriple, StatementError, resolve_iri_triple,
)


ENTITY_NS = 'https://example.org/entities#'
VOCAB_NS = 'https://example.org/vocab#'
FELIX = ENTITY_NS + 'felix'
LOCATED_IN = VOCAB_NS + 'locatedIn'
GARDEN = ENTITY_NS + 'garden'
ROLES = ('subject', 'predicate', 'object')


def scope():
    return NamespaceMap({'': ENTITY_NS, 'ont': VOCAB_NS})


def fact():
    return IriTriple(FELIX, LOCATED_IN, GARDEN)


class TestIriTriple(unittest.TestCase):
    def assert_invalid_in_each_role(self, values):
        for value in values:
            for role in ROLES:
                fields = dict(zip(ROLES, (FELIX, LOCATED_IN, GARDEN)))
                fields[role] = value
                for build in (IriTriple, resolve_iri_triple):
                    with self.subTest(value=value, role=role, build=build.__name__):
                        options = {'namespaces': scope()} if build is resolve_iri_triple else {}
                        with self.assertRaises(StatementError) as caught:
                            build(**fields, **options)
                        self.assertEqual(caught.exception.field, role)
                        self.assertTrue(str(caught.exception).startswith(role + ': '))
                        self.assertIsInstance(caught.exception.__cause__, NamespaceError)

    def test_expanded_roles_preserve_direction_and_predicate(self):
        triple = fact()
        self.assertEqual((triple.subject, triple.predicate, triple.object),
                         (FELIX, LOCATED_IN, GARDEN))
        self.assertNotEqual(triple, IriTriple(GARDEN, LOCATED_IN, FELIX))
        self.assertNotEqual(triple, IriTriple(FELIX, VOCAB_NS + 'partOf', GARDEN))

    def test_triples_are_immutable_hashable_value_records(self):
        self.assertEqual(len({fact(), fact()}), 1)
        for role in ROLES:
            with self.subTest(role=role):
                with self.assertRaises(FrozenInstanceError):
                    setattr(fact(), role, ENTITY_NS + 'other')

    def test_replacing_a_field_revalidates_it(self):
        for role in ROLES:
            with self.subTest(role=role):
                with self.assertRaises(StatementError):
                    replace(fact(), **{role: ':unexpanded'})

    def test_direct_construction_requires_expanded_identifiers(self):
        for role, compact in zip(ROLES, (':felix', 'ont:locatedIn', ':garden')):
            with self.subTest(role=role):
                with self.assertRaises(StatementError) as caught:
                    replace(fact(), **{role: compact})
                self.assertEqual(caught.exception.field, role)

    def test_nonstring_and_empty_roles_are_rejected(self):
        self.assert_invalid_in_each_role((None, True, False, 0, 1, 1.5,
                                         b'https://example.org/x', [], {}, (), '', ' '))

    def test_literals_and_blank_nodes_are_outside_this_profile(self):
        self.assert_invalid_in_each_role((
            'Felix', '"Felix"', '"Felix"@en', '"4"^^xsd:integer',
            '"https://example.org/felix"', '_:felix', '[]',
            {'type': 'literal', 'value': FELIX},
        ))

    def test_relative_identifiers_require_a_separate_future_adapter(self):
        self.assert_invalid_in_each_role(('#felix', '/felix', '../felix', '//example.org/felix'))

    def test_other_iri_schemes_are_outside_this_profile(self):
        self.assert_invalid_in_each_role(('urn:example:felix', 'mailto:cat@example.org',
                                         'ftp://example.org/felix', 'tel:+441234'))

    def test_turtle_and_markdown_syntax_are_not_interpreted(self):
        self.assert_invalid_in_each_role(('a', '<https://example.org/felix>',
                                         '[Felix](:felix)', '`' + FELIX + '`'))

    def test_unknown_and_case_mismatched_prefixes_are_rejected(self):
        self.assert_invalid_in_each_role(('missing:felix', 'Ont:locatedIn', 'ont:'))

    def test_invalid_http_identifiers_keep_role_specific_errors(self):
        self.assert_invalid_in_each_role((
            'https://', 'https:///felix', 'https://example.org:wrong/x',
            'https://example.org:65536/x', 'https://example.org/%GG',
            'https://example.org/%2', 'https://example.org/white space',
            'https://example.org/<felix>', 'https://example.org/"felix"',
            'https://example.org/\\felix', 'https://example.org/\nfelix',
            'https://example.org/\tfelix', 'https://example.org/\x00felix',
        ))

    def test_exact_iri_spelling_is_preserved_in_every_role(self):
        identifiers = (
            'HTTP://EXAMPLE.org:80/a/../felix', 'https://example.org/%66elix',
            'https://example.org/%2f', 'https://example.org/caf\u00e9',
            'https://example.org/cafe\u0301', 'https://例子.example/猫',
            'https://example.org/x?query=a&b=c#fragment',
        )
        for iri in identifiers:
            for role in ROLES:
                with self.subTest(iri=iri, role=role):
                    self.assertEqual(getattr(replace(fact(), **{role: iri}), role), iri)

    def test_uri_equivalence_does_not_collapse_rdf_identity(self):
        pairs = (
            ('https://EXAMPLE.org/x', 'https://example.org/x'),
            ('https://example.org/%66elix', 'https://example.org/felix'),
            ('https://example.org/%2f', 'https://example.org/%2F'),
            ('https://example.org/caf\u00e9', 'https://example.org/cafe\u0301'),
            ('https://example.org/a/../x', 'https://example.org/x'),
            ('http://example.org:80/x', 'http://example.org/x'),
            ('https://example.org', 'https://example.org/'),
        )
        for left, right in pairs:
            for role in ROLES:
                with self.subTest(left=left, right=right, role=role):
                    triples = {replace(fact(), **{role: left}), replace(fact(), **{role: right})}
                    self.assertEqual(len(triples), 2)

    def test_same_iri_may_occupy_all_roles_without_ontology_inference(self):
        triple = IriTriple(FELIX, FELIX, FELIX)
        self.assertEqual(triple.subject, triple.predicate)
        self.assertEqual(triple.predicate, triple.object)


class TestStatementResolution(unittest.TestCase):
    def test_compact_names_expand_in_all_three_roles(self):
        triple = resolve_iri_triple(':felix', 'ont:locatedIn', ':garden', namespaces=scope())
        self.assertEqual(triple, fact())

    def test_full_iris_do_not_require_prefix_bindings(self):
        self.assertEqual(resolve_iri_triple(FELIX, LOCATED_IN, GARDEN,
                                           namespaces=NamespaceMap()), fact())

    def test_compact_and_full_identifiers_can_mix(self):
        for subject in (FELIX, ':felix'):
            for predicate in (LOCATED_IN, 'ont:locatedIn'):
                for object in (GARDEN, ':garden'):
                    with self.subTest(subject=subject, predicate=predicate, object=object):
                        self.assertEqual(resolve_iri_triple(subject, predicate, object,
                                                           namespaces=scope()), fact())

    def test_aliases_coalesce_only_after_expansion(self):
        names = NamespaceMap({'': ENTITY_NS, 'cat': ENTITY_NS, 'p': VOCAB_NS, 'q': VOCAB_NS})
        left = resolve_iri_triple(':felix', 'p:locatedIn', ':garden', namespaces=names)
        right = resolve_iri_triple('cat:felix', 'q:locatedIn', 'cat:garden', namespaces=names)
        self.assertEqual({left, right}, {fact()})

    def test_namespace_changes_create_new_identity_without_rebinding_old_triples(self):
        parent = scope()
        original = resolve_iri_triple(':felix', 'ont:locatedIn', ':garden', namespaces=parent)
        child = parent.with_overrides({'': 'https://other.example/#',
                                       'ont': 'https://other.example/vocab#'})
        changed = resolve_iri_triple(':felix', 'ont:locatedIn', ':garden', namespaces=child)
        self.assertEqual(original, fact())
        self.assertEqual(parent.expand(':felix'), FELIX)
        self.assertEqual(changed, IriTriple('https://other.example/#felix',
                                          'https://other.example/vocab#locatedIn',
                                          'https://other.example/#garden'))

    def test_expansion_uses_exact_concatenation_not_url_joining(self):
        names = NamespaceMap({'': 'https://example.org/no-separator'})
        triple = resolve_iri_triple(':s', ':p', ':o', namespaces=names)
        self.assertEqual(triple, IriTriple('https://example.org/no-separators',
                                          'https://example.org/no-separatorp',
                                          'https://example.org/no-separatoro'))

    def test_unicode_compact_names_preserve_identity(self):
        names = scope()
        triple = resolve_iri_triple(':猫', 'ont:位置', ':cafe\u0301', namespaces=names)
        self.assertEqual(triple, IriTriple(ENTITY_NS + '猫', VOCAB_NS + '位置',
                                          ENTITY_NS + 'cafe\u0301'))

    def test_each_role_is_required_without_a_default_predicate(self):
        for missing in ROLES:
            for build in (IriTriple, resolve_iri_triple):
                with self.subTest(missing=missing, build=build.__name__):
                    fields = dict(zip(ROLES, (FELIX, LOCATED_IN, GARDEN)))
                    del fields[missing]
                    if build is resolve_iri_triple:
                        fields['namespaces'] = scope()
                    with self.assertRaises(TypeError):
                        build(**fields)

    def test_scope_must_be_supplied_explicitly_and_typed(self):
        with self.assertRaises(TypeError):
            resolve_iri_triple(FELIX, LOCATED_IN, GARDEN)
        for names in (None, {}, {'': ENTITY_NS}, [], 'workspace.yaml'):
            with self.subTest(names=names):
                with self.assertRaises(StatementError) as caught:
                    resolve_iri_triple(FELIX, LOCATED_IN, GARDEN, namespaces=names)
                self.assertEqual(caught.exception.field, 'namespaces')

    def test_failure_does_not_change_scope_or_following_results(self):
        names = scope()
        before = dict(names.bindings)
        with self.assertRaises(StatementError):
            resolve_iri_triple(':felix', 'missing:relation', ':garden', namespaces=names)
        self.assertEqual(dict(names.bindings), before)
        self.assertEqual(resolve_iri_triple(':felix', 'ont:locatedIn', ':garden',
                                           namespaces=names), fact())


class TestAssertionOccurrence(unittest.TestCase):
    def test_record_keeps_triple_and_source_without_guessing_offsets(self):
        occurrence = AssertionOccurrence(fact(), 'notes/cat.md', 3)
        self.assertEqual(occurrence.triple, fact())
        self.assertEqual(occurrence.source, 'notes/cat.md')
        self.assertEqual(occurrence.ordinal, 3)
        self.assertEqual(occurrence.rule_sources, ())

    def test_duplicate_facts_keep_distinct_source_occurrences(self):
        occurrences = (
            AssertionOccurrence(fact(), 'a.md', 1),
            AssertionOccurrence(fact(), 'a.md', 2),
            AssertionOccurrence(fact(), 'b.md', 1),
        )
        self.assertEqual(len(set(occurrences)), 3)
        self.assertEqual({item.triple for item in occurrences}, {fact()})

    def test_occurrences_are_frozen_hashable_records(self):
        occurrence = AssertionOccurrence(fact(), 'a.md', 1)
        self.assertEqual({occurrence, AssertionOccurrence(fact(), 'a.md', 1)}, {occurrence})
        for field, value in (('triple', fact()), ('source', 'b.md'), ('ordinal', 2),
                             ('rule_sources', ('rules.yaml',))):
            with self.subTest(field=field):
                with self.assertRaises(FrozenInstanceError):
                    setattr(occurrence, field, value)

    def test_rule_sources_are_copied_deduplicated_and_sorted(self):
        sources = ['z.yaml:3:1', 'a.md:2:3', 'z.yaml:3:1']
        occurrence = AssertionOccurrence(fact(), 'a.md', 1, sources)
        sources.clear()
        self.assertEqual(occurrence.rule_sources, ('a.md:2:3', 'z.yaml:3:1'))
        self.assertEqual(occurrence, AssertionOccurrence(fact(), 'a.md', 1,
                                                         ('z.yaml:3:1', 'a.md:2:3')))
        self.assertEqual(len({occurrence}), 1)

    def test_source_ids_are_preserved_without_path_or_case_normalization(self):
        occurrence = AssertionOccurrence(fact(), ' ./猫/../a.md ', 1, ('A.md', 'a.md'))
        self.assertEqual(occurrence.source, ' ./猫/../a.md ')
        self.assertEqual(occurrence.rule_sources, ('A.md', 'a.md'))

    def test_changed_rule_provenance_does_not_change_fact_identity(self):
        left = AssertionOccurrence(fact(), 'a.md', 1, ('workspace.yaml:8:3',))
        right = replace(left, rule_sources=('local.md:4:3',))
        self.assertNotEqual(left, right)
        self.assertEqual(left.triple, right.triple)

    def test_triple_must_be_a_validated_record(self):
        for value in (None, (FELIX, LOCATED_IN, GARDEN),
                      dict(zip(ROLES, (FELIX, LOCATED_IN, GARDEN))), FELIX):
            with self.subTest(value=value):
                with self.assertRaises(StatementError) as caught:
                    AssertionOccurrence(value, 'a.md', 1)
                self.assertEqual(caught.exception.field, 'triple')

    def test_source_must_be_a_nonempty_string(self):
        for value in (None, '', ' \t\n', 1, False, [], {}):
            with self.subTest(value=value):
                with self.assertRaises(StatementError) as caught:
                    AssertionOccurrence(fact(), value, 1)
                self.assertEqual(caught.exception.field, 'source')

    def test_ordinal_is_a_positive_integer_and_never_a_boolean(self):
        for value in (None, 0, -1, True, False, 1.0, 1.5, '1', [], {}):
            with self.subTest(value=value):
                with self.assertRaises(StatementError) as caught:
                    AssertionOccurrence(fact(), 'a.md', value)
                self.assertEqual(caught.exception.field, 'ordinal')

    def test_rule_sources_reject_unstable_containers_and_invalid_items(self):
        for value in (None, 'a.yaml', {'a.yaml'}, {'a.yaml': 1}, iter(['a.yaml']),
                      [None], [''], [' \n'], [1], [False], [[]], ['a.yaml', {}]):
            with self.subTest(value=value):
                with self.assertRaises(StatementError) as caught:
                    AssertionOccurrence(fact(), 'a.md', 1, value)
                self.assertEqual(caught.exception.field, 'rule_sources')


class TestStatementIntegration(unittest.TestCase):
    def test_explicit_registry_choice_supplies_predicate_and_declaration_source(self):
        registry = RelationRegistry([
            RelationDefinition(LOCATED_IN, 'en', ('is in',), 'workspace.yaml:8:3'),
        ])
        choice = registry.resolve('is in', 'en')
        triple = resolve_iri_triple(':felix', choice.predicate, ':garden', namespaces=scope())
        occurrence = AssertionOccurrence(triple, 'cat.md', 1, choice.sources)
        self.assertEqual(occurrence.triple, fact())
        self.assertEqual(occurrence.rule_sources, ('workspace.yaml:8:3',))

    def test_unresolved_or_ambiguous_phrase_cannot_supply_an_implicit_predicate(self):
        definitions = [RelationDefinition(iri, 'en', ('is in',), 'workspace.yaml')
                       for iri in (LOCATED_IN, VOCAB_NS + 'partOf')]
        for registry, phrase in ((RelationRegistry(), 'is in'),
                                  (RelationRegistry(definitions), 'is in'),
                                  (RelationRegistry(definitions), 'is not in')):
            with self.subTest(phrase=phrase, definitions=registry.definitions):
                choice = registry.resolve(phrase, 'en')
                self.assertIsNone(choice.predicate)
                with self.assertRaises(StatementError) as caught:
                    resolve_iri_triple(':felix', choice.predicate, ':garden', namespaces=scope())
                self.assertEqual(caught.exception.field, 'predicate')

    def test_a_previously_resolved_rule_keeps_its_own_namespace_scope(self):
        registry = RelationRegistry([
            RelationDefinition(LOCATED_IN, 'en', ('is in',), 'workspace.yaml'),
        ])
        names = scope().with_overrides({'ont': 'https://other.example/vocab#'})
        triple = resolve_iri_triple(':felix', registry.resolve('is in', 'en').predicate,
                                   ':garden', namespaces=names)
        self.assertEqual(triple, fact())

    def test_standard_library_only_import_and_construction(self):
        root = Path(__file__).resolve().parents[1]
        code = f'''
import sys
sys.path.insert(0, {str(root)!r})
from oxie_linked_data.namespaces import NamespaceMap
from oxie_linked_data.statements import AssertionOccurrence, resolve_iri_triple
triple = resolve_iri_triple(':felix', ':locatedIn', ':garden',
                          namespaces=NamespaceMap({{'': 'https://example.org/#'}}))
assert triple.predicate == 'https://example.org/#locatedIn'
assert AssertionOccurrence(triple, 'cat.md', 1).triple == triple
for name in ('oxie', 'markdown', 'yaml', 'rdflib', 'pymdownx'):
    assert not any(module == name or module.startswith(name + '.') for module in sys.modules), name
'''
        result = subprocess.run([sys.executable, '-I', '-S', '-c', code],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
