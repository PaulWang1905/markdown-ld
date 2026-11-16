'''Complete controlled-sentence matching without Markdown or linguistic guesses.'''
import subprocess
import sys
import unittest
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

from oxie_linked_data import RelationDefinition, RelationRegistry
from oxie_linked_data.sentences import (
    SentenceError, SentenceReference, SentenceResult, UnsupportedInline, match_sentence,
)
from oxie_linked_data.statements import AssertionOccurrence, IriTriple


NS = 'https://example.org/#'
FELIX = NS + 'felix'
GARDEN = NS + 'garden'
LOCATED = NS + 'locatedIn'
PART_OF = NS + 'partOf'
SUBJECT = SentenceReference(FELIX, 'Felix')
OBJECT = SentenceReference(GARDEN, 'the garden')
PREDICATE = SentenceReference(LOCATED, 'is in', 'predicate')


def rule(predicate=LOCATED, phrases=('is in', 'is located in'), source='workspace.yaml:8:3'):
    return RelationDefinition(predicate, 'en', phrases, source)


def phrase(text=' is in '):
    return [SUBJECT, text, OBJECT, '.']


def marked(text='is in'):
    return [SUBJECT, ' ', replace(PREDICATE, text=text), ' ', OBJECT, '.']


def match(parts, **options):
    settings = dict(mode='registered_phrases', language='en', relations=RelationRegistry([rule()]),
                    context='paragraph', source='cat.md', ordinal=2)
    settings.update(options)
    return match_sentence(parts, **settings)


class TestSentenceAcceptance(unittest.TestCase):
    def test_registered_phrase_emits_exact_triple_and_provenance(self):
        result = match(phrase())
        self.assertEqual(result, SentenceResult(AssertionOccurrence(
            IriTriple(FELIX, LOCATED, GARDEN), 'cat.md', 2, ('workspace.yaml:8:3',))))

    def test_marked_form_is_accepted_in_both_active_modes(self):
        for mode in ('marked', 'registered_phrases'):
            with self.subTest(mode=mode):
                self.assertEqual(match(marked(), mode=mode), match(phrase()))

    def test_both_approved_frames_are_accepted(self):
        for frame in ('is in', 'is located in'):
            with self.subTest(frame=frame):
                self.assertEqual(match(phrase(' ' + frame + ' ')), match(marked(frame)))
                self.assertIsNotNone(match(marked(frame)).assertion)

    def test_bare_labelled_and_mixed_slots_keep_the_same_identity(self):
        for subject_text in ('Felix', ':felix'):
            for object_text in ('the garden', ':garden'):
                with self.subTest(subject=subject_text, object=object_text):
                    parts = [replace(SUBJECT, text=subject_text), ' is in ',
                             replace(OBJECT, text=object_text), '.']
                    self.assertEqual(match(parts), match(phrase()))

    def test_paragraph_and_list_item_are_eligible(self):
        for context in ('paragraph', 'list_item'):
            with self.subTest(context=context):
                self.assertEqual(match(phrase(), context=context), match(phrase()))

    def test_soft_wraps_and_visible_spaces_do_not_split_the_sentence(self):
        for space in (' ', '\t', '\n', '\r\n', '\u00a0', '\u2003'):
            with self.subTest(space=space):
                parts = [space, SUBJECT, space + 'is' + space + 'in' + space, OBJECT, '.' + space]
                self.assertEqual(match(parts), match(phrase()))
                parts = [SUBJECT, space, replace(PREDICATE, text='is' + space + 'in'),
                         space, OBJECT, '.']
                self.assertEqual(match(parts), match(phrase()))

    def test_adjacent_text_chunks_and_empty_chunks_are_lossless(self):
        parts = ['', ' ', SUBJECT, ' ', 'is', ' ', 'in', ' ', OBJECT, '', '.', '\n', '']
        self.assertEqual(match(parts), match(phrase()))
        self.assertEqual(match(iter(parts)), match(phrase()))

    def test_authored_unicode_nominal_text_is_supported_without_normalizing_iris(self):
        for text in ('猫', 'cafe\u0301', "O'Brien", 'St-John', '庭 2', 'ont:猫', 'Felix\nthe cat'):
            with self.subTest(text=text):
                subject = SentenceReference(NS + 'cafe\u0301', text)
                result = match([subject, ' is in ', OBJECT, '.'])
                self.assertEqual(result.assertion.triple.subject, NS + 'cafe\u0301')

    def test_reversing_entity_order_reverses_only_the_explicit_roles(self):
        result = match([OBJECT, ' is in ', SUBJECT, '.'])
        self.assertEqual(result.assertion.triple, IriTriple(GARDEN, LOCATED, FELIX))

    def test_uppercase_language_code_is_supported(self):
        self.assertEqual(match(phrase(), language='EN'), match(phrase()))

    def test_input_snapshots_and_results_are_immutable(self):
        parts = phrase()
        before = parts[:]
        result = match(parts)
        self.assertEqual(parts, before)
        parts.clear()
        self.assertEqual(result, match(phrase()))
        for record, field, value in ((SUBJECT, 'text', 'other'),
                                     (UnsupportedInline('code'), 'kind', 'image'),
                                     (result, 'assertion', None)):
            with self.subTest(record=record):
                with self.assertRaises(FrozenInstanceError):
                    setattr(record, field, value)


class TestSentenceRejection(unittest.TestCase):
    def assert_no_assertion(self, parts):
        explicit = any(isinstance(part, SentenceReference) and part.role == 'predicate'
                       for part in parts)
        if explicit:
            with self.assertRaises(SentenceError) as caught:
                match(parts)
            self.assertEqual(caught.exception.source, 'cat.md')
            self.assertEqual(caught.exception.ordinal, 2)
        else:
            result = match(parts)
            self.assertIsNone(result.assertion)
            if sum(isinstance(part, SentenceReference) for part in parts) >= 2:
                self.assertTrue(result.diagnostic)

    def test_negated_modal_temporal_and_unknown_phrases_never_assert(self):
        for text in ('is not in', 'might be in', 'may be in', 'was in', 'will be in',
                     'is probably in', 'is always in', 'in', 'is inside', 'is within',
                     'Is in', 'IS IN', 'is in today', 'ｉｓ ｉｎ', 'is\u200bin'):
            for parts in (phrase(' ' + text + ' '), marked(text)):
                with self.subTest(text=text, parts=parts):
                    self.assert_no_assertion(parts)

    def test_extra_words_on_either_side_are_never_discarded(self):
        for build in (phrase, marked):
            for prefix in ('Maybe ', 'not ', 'Someone says ', 'If ', 'There is a '):
                with self.subTest(build=build, prefix=prefix):
                    self.assert_no_assertion([prefix, *build()])
            for suffix in (' today.', ' and the shed.', ', perhaps.', '. He sleeps.', '. not'):
                with self.subTest(build=build, suffix=suffix):
                    self.assert_no_assertion([*build()[:-1], suffix])

    def test_exact_terminal_period_is_required_outside_the_object(self):
        for ending in ('', '?', '!', '...', '..', '…', '。', '？', '.?', '.!', ' .', '\n.'):
            for build in (phrase, marked):
                with self.subTest(ending=ending, build=build):
                    self.assert_no_assertion([*build()[:-1], ending])
        self.assert_no_assertion([SUBJECT, ' is in ', replace(OBJECT, text='the garden.')])

    def test_two_complete_sentences_cannot_be_consumed_as_one(self):
        for first in (phrase(), marked()):
            for second in (phrase(), marked()):
                with self.subTest(first=first, second=second):
                    self.assert_no_assertion([*first, ' ', *second])

    def test_three_ordinary_links_do_not_assign_a_predicate(self):
        self.assert_no_assertion([SUBJECT, ' ', replace(PREDICATE, role='entity'), ' ', OBJECT, '.'])

    def test_original_two_reference_prose_does_not_infer_in(self):
        self.assert_no_assertion(['There is a ', SUBJECT, ' in the ', OBJECT, '.'])

    def test_role_count_and_order_must_match_the_whole_frame(self):
        for parts in (
            [PREDICATE, ' ', SUBJECT, ' ', OBJECT, '.'],
            [SUBJECT, ' ', OBJECT, ' ', PREDICATE, '.'],
            [SUBJECT, ' ', PREDICATE, ' ', PREDICATE, ' ', OBJECT, '.'],
            [SUBJECT, ' ', PREDICATE, '.'],
            [PREDICATE, ' ', OBJECT, '.'],
            [SUBJECT, ' ', PREDICATE, ' ', OBJECT, ' and ', SUBJECT, '.'],
            [SUBJECT, ' is in ', OBJECT, ' and ', SUBJECT, '.'],
        ):
            with self.subTest(parts=parts):
                self.assert_no_assertion(parts)

    def test_missing_spaces_cannot_join_slots(self):
        for text in ('is in ', ' is in', 'is in'):
            with self.subTest(text=text):
                self.assert_no_assertion(phrase(text))
        for index in (1, 3):
            parts = marked()
            parts[index] = ''
            self.assert_no_assertion(parts)

    def test_blank_lines_and_structural_separators_cannot_join_claims(self):
        for separator in ('\n\n', '\r\n\r\n', '\r\r', '\n \t\n', '\n\u00a0\n',
                          '\v', '\f', '\x1c', '\u2028', '\u2029', '\x00'):
            for parts in (phrase(' is' + separator + 'in '),
                          marked('is' + separator + 'in'),
                          [separator, *phrase()],
                          [SUBJECT, ' is in ', OBJECT, '.' + separator]):
                with self.subTest(separator=separator, parts=parts):
                    self.assert_no_assertion(parts)

    def test_blank_line_split_across_chunks_is_still_rejected(self):
        self.assert_no_assertion([SUBJECT, ' is\n', '\nin ', OBJECT, '.'])

    def test_protected_nodes_cannot_be_flattened_or_ignored(self):
        for kind in ('code', 'math', 'image', 'html', 'ordinary_link', 'footnote', 'emphasis'):
            for build in (phrase, marked):
                for index in range(len(build()) + 1):
                    parts = build()
                    parts.insert(index, UnsupportedInline(kind))
                    with self.subTest(kind=kind, build=build, index=index):
                        self.assert_no_assertion(parts)

    def test_markup_cannot_be_stripped_from_relation_text(self):
        for text in ('*is in*', '`is in`', '<em>is in</em>', '[is in](ont:locatedIn)',
                     'is <!--comment-->in', 'is &nbsp;in'):
            with self.subTest(text=text):
                self.assert_no_assertion(phrase(' ' + text + ' '))
                self.assert_no_assertion(marked(text))

    def test_sentence_boundaries_and_unsupported_markup_inside_labels_are_rejected(self):
        for label in ('Felix. He sleeps', 'Dr. Felix', 'Version 1.2', 'Felix?', 'Felix!',
                      'Felix…', '猫。犬', '猫！', '猫？', '<b>Felix</b>', '`Felix`',
                      '**Felix**', '[Felix](:felix)', 'Felix\n\ncat', 'Felix\u2029cat',
                      'Felix\u200bcat', 'Felix\x00cat', 'Felix (the cat)', '🐈'):
            for index in (0, 2):
                parts = phrase()
                parts[index] = replace(parts[index], text=label)
                with self.subTest(label=label, index=index):
                    self.assert_no_assertion(parts)
            self.assert_no_assertion([replace(SUBJECT, text=label), *marked()[1:]])

    def test_fewer_than_two_unmarked_references_remain_ordinary_prose(self):
        for parts in ([], ['Hello.'], [SUBJECT, '.'], [SUBJECT, ' is in the garden.']):
            with self.subTest(parts=parts):
                self.assertEqual(match(parts), SentenceResult())


class TestSentenceModesAndRules(unittest.TestCase):
    def test_unmarked_forms_need_explicit_registered_phrase_mode(self):
        for mode in (None, 'marked'):
            with self.subTest(mode=mode):
                self.assertEqual(match(phrase(), mode=mode), SentenceResult())

    def test_a_marked_predicate_without_activation_is_an_error(self):
        with self.assertRaisesRegex(SentenceError, 'requires sentence mode'):
            match(marked(), mode=None, language=None, relations=RelationRegistry())

    def test_disabled_mode_needs_no_language_or_registry_entries(self):
        self.assertEqual(match(phrase(), mode=None, language=None,
                               relations=RelationRegistry()), SentenceResult())

    def test_quoted_and_other_ineligible_containers_never_automatically_assert(self):
        for context in ('blockquote', 'heading', 'table_cell', 'code', 'raw_html'):
            with self.subTest(context=context):
                self.assertEqual(match(phrase(), context=context), SentenceResult())
                with self.assertRaisesRegex(SentenceError, 'unsupported in ' + context):
                    match(marked(), context=context)

    def test_ambiguous_used_phrase_reports_every_definition(self):
        rules = [rule(), rule(PART_OF, source='local.md:4:3')]
        for definitions in (rules, list(reversed(rules))):
            with self.subTest(definitions=definitions):
                with self.assertRaisesRegex(SentenceError, 'ambiguous') as caught:
                    match(phrase(), relations=RelationRegistry(definitions))
                self.assertEqual(caught.exception.definitions, tuple(rules))
                for definition in rules:
                    self.assertIn(definition.predicate, str(caught.exception))
                    self.assertIn(definition.source, str(caught.exception))
                self.assertIn('cat.md: sentence 2:', str(caught.exception))

    def test_marked_predicate_disambiguates_only_its_own_phrase(self):
        registry = RelationRegistry([rule(), rule(PART_OF, ('is in',), source='local.md:4:3')])
        parts = marked()
        parts[2] = replace(PREDICATE, iri=PART_OF)
        result = match(parts, relations=registry)
        self.assertEqual(result.assertion.triple, IriTriple(FELIX, PART_OF, GARDEN))
        self.assertEqual(result.assertion.rule_sources, ('local.md:4:3',))
        parts[2] = replace(parts[2], text='is located in')
        with self.assertRaisesRegex(SentenceError, 'not registered'):
            match(parts, relations=registry)

    def test_unknown_marked_property_does_not_fall_back_to_another_property(self):
        parts = marked()
        parts[2] = replace(PREDICATE, iri=NS + 'unknown')
        with self.assertRaisesRegex(SentenceError, 'not registered'):
            match(parts)

    def test_phrase_ambiguity_does_not_override_shape_rejection(self):
        registry = RelationRegistry([rule(), rule(PART_OF)])
        result = match(['Maybe ', *phrase()], relations=registry)
        self.assertIsNone(result.assertion)
        self.assertIn('complete', result.diagnostic)

    def test_unused_ambiguous_phrase_does_not_fail_other_sentences(self):
        registry = RelationRegistry([rule(), rule(PART_OF, ('is in',))])
        self.assertEqual(match(phrase(' is located in '), relations=registry), match(phrase()))

    def test_removed_mapping_has_no_fallback_to_parent(self):
        parent = RelationRegistry([rule(), rule(PART_OF, ('is in',))])
        child = parent.with_overrides([rule(phrases=(), source='local.md')])
        self.assertEqual(match(phrase(), relations=child).assertion.triple.predicate, PART_OF)
        with self.assertRaises(SentenceError):
            match(marked(), relations=child)
        with self.assertRaisesRegex(SentenceError, 'ambiguous'):
            match(phrase(), relations=parent)

    def test_repeated_facts_keep_source_and_ordinal_occurrences(self):
        events = [match(phrase(), source=source, ordinal=ordinal).assertion
                  for source, ordinal in (('cat.md', 1), ('cat.md', 2), ('other.md', 1))]
        self.assertEqual(len(set(events)), 3)
        self.assertEqual(len({event.triple for event in events}), 1)

    def test_failed_candidate_does_not_affect_the_next_call(self):
        registry = RelationRegistry([rule()])
        with self.assertRaises(SentenceError):
            match(marked('is not in'), relations=registry)
        self.assertEqual(match(phrase(), relations=registry), match(phrase()))


class TestSentenceInputBoundary(unittest.TestCase):
    def test_invalid_modes_fail_even_for_an_empty_candidate(self):
        for mode in ('', 'auto', 'MARKED', True, 1, [], {}):
            with self.subTest(mode=mode):
                with self.assertRaisesRegex(SentenceError, 'unsupported sentence mode'):
                    match([], mode=mode)

    def test_active_mode_requires_supported_language(self):
        for language in (None, '', 'fr', 'en-GB', ' en ', True, [], {}):
            with self.subTest(language=language):
                with self.assertRaisesRegex(SentenceError, 'language en'):
                    match(phrase(), language=language)

    def test_active_mode_requires_nonempty_compatible_registry(self):
        for registry in (RelationRegistry(), RelationRegistry([rule(phrases=())])):
            with self.subTest(registry=registry):
                with self.assertRaisesRegex(SentenceError, 'nonempty compatible registry'):
                    match(phrase(), relations=registry)
        for registry in (None, [], {}, [rule()]):
            with self.subTest(registry=registry):
                with self.assertRaises(TypeError):
                    match(phrase(), relations=registry)

    def test_unknown_context_is_never_treated_as_a_paragraph(self):
        for context in (None, '', 'unknown', 'Paragraph', True, [], {}):
            with self.subTest(context=context):
                with self.assertRaisesRegex(SentenceError, 'container context'):
                    match(phrase(), context=context)

    def test_location_inputs_are_validated_before_matching(self):
        for source in (None, '', ' \t', True, 1, [], {}):
            with self.subTest(source=source):
                with self.assertRaisesRegex(ValueError, 'source'):
                    match([], source=source)
        for ordinal in (None, 0, -1, True, False, 1.0, '1', [], {}):
            with self.subTest(ordinal=ordinal):
                with self.assertRaisesRegex(ValueError, 'ordinal'):
                    match([], ordinal=ordinal)

    def test_reference_inputs_require_expanded_iris_text_and_explicit_roles(self):
        for iri in (':felix', '_:felix', 'Felix', 'https://', None, 1):
            with self.subTest(iri=iri):
                with self.assertRaises(ValueError):
                    SentenceReference(iri, 'Felix')
        for text in (None, '', ' \t', True, 1, [], {}):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    SentenceReference(FELIX, text)
        for role in (None, '', 'ordinary', 'Predicate', True, [], {}):
            with self.subTest(role=role):
                with self.assertRaises(ValueError):
                    SentenceReference(FELIX, 'Felix', role)

    def test_unsupported_nodes_require_a_named_kind(self):
        for kind in (None, '', ' \t', True, 1, [], {}):
            with self.subTest(kind=kind):
                with self.assertRaises(ValueError):
                    UnsupportedInline(kind)

    def test_raw_markdown_and_unknown_part_types_are_not_parsed(self):
        for parts in (':felix is in :garden.', b'text', None, [None], [True], [1],
                      [SUBJECT, {'text': ' is in '}, OBJECT, '.']):
            with self.subTest(parts=parts):
                with self.assertRaises(TypeError):
                    match(parts)
        self.assertEqual(match([':felix is in :garden.']), SentenceResult())

    def test_standard_library_only_matching(self):
        root = Path(__file__).resolve().parents[1]
        code = f'''
import sys
sys.path.insert(0, {str(root)!r})
from oxie_linked_data.relations import RelationDefinition, RelationRegistry
from oxie_linked_data.sentences import SentenceReference, match_sentence
ns = 'https://example.org/#'
registry = RelationRegistry([RelationDefinition(ns + 'locatedIn', 'en', ('is in',), 'rules')])
parts = [SentenceReference(ns + 'felix', ':felix'), ' is in ',
         SentenceReference(ns + 'garden', ':garden'), '.']
result = match_sentence(parts, mode='registered_phrases', language='en', relations=registry,
                        context='paragraph', source='cat.md', ordinal=1)
assert result.assertion.triple.predicate == ns + 'locatedIn'
for name in ('oxie', 'markdown', 'yaml', 'rdflib', 'pymdownx'):
    assert not any(module == name or module.startswith(name + '.') for module in sys.modules), name
'''
        result = subprocess.run([sys.executable, '-I', '-S', '-c', code],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class TestSentenceMetadataIntegration(unittest.TestCase):
    def test_document_configuration_drives_matching_without_rebinding_inherited_rules(self):
        from oxie_linked_data.metadata import load_document_metadata
        from oxie_linked_data.workspace import load_workspace

        workspace = load_workspace('''version: 1
language: en
prefixes: {"": "https://example.org/#", ont: "https://example.org/#"}
sentence_triples:
  relations:
    ont:locatedIn:
      phrases: [is in]
''', source='workspace.yaml')
        document = load_document_metadata('''LinkedData:
  version: 1
  prefixes: {ont: "https://other.example/#"}
  sentence_triples: {mode: registered_phrases}
''', source='cat.md', workspace=workspace)
        result = match_sentence(phrase(), mode=document.sentence_mode, language=document.language,
                                relations=RelationRegistry(document.relations), context='paragraph',
                                source=document.source, ordinal=1)
        self.assertEqual(result.assertion.triple, IriTriple(FELIX, LOCATED, GARDEN))
        self.assertEqual(result.assertion.rule_sources, (document.relations[0].source,))


if __name__ == '__main__':
    unittest.main()
