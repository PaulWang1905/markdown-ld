'''Conservative boundary refusal, lossless ranges, and Markdown/matcher composition.'''
import random
import subprocess
import sys
import unittest
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

from oxie_linked_data import NamespaceMap, RelationDefinition, RelationRegistry
from oxie_linked_data.segmentation import (
    SEGMENTATION_PROFILE, InlinePosition, SegmentationError, segment_sentences,
)
from oxie_linked_data.sentences import (
    SentenceError, SentenceReference, UnsupportedInline, match_sentence,
)
from oxie_linked_data.statements import IriTriple


BASE = 'https://example.org/#'
SUBJECT = SentenceReference(BASE + 'felix', ':felix')
OBJECT = SentenceReference(BASE + 'garden', ':garden')
PREDICATE = SentenceReference(BASE + 'locatedIn', 'is in', 'predicate')
RULES = RelationRegistry([
    RelationDefinition(PREDICATE.iri, 'en', ('is in', 'is located in'), 'rules.yaml:8:3'),
])
TRIPLE = IriTriple(SUBJECT.iri, PREDICATE.iri, OBJECT.iri)


def phrase(text=' is in '):
    return [SUBJECT, text, OBJECT, '.']


def marked():
    return [SUBJECT, ' ', PREDICATE, ' ', OBJECT, '.']


def segment(parts):
    return segment_sentences(parts, language='en')


def match(parts, ordinal=1, context='paragraph', mode='registered_phrases'):
    return match_sentence(parts, mode=mode, language='en', relations=RULES,
                          source='cat.md', ordinal=ordinal, context=context)


def units(parts):
    return tuple(unit for part in parts for unit in (tuple(part) if isinstance(part, str) else (part,)))


class TestSegmentAcceptance(unittest.TestCase):
    def test_profile_has_an_explicit_stable_name(self):
        self.assertEqual(SEGMENTATION_PROFILE, 'controlled-periods-v2')

    def test_word_periods_end_narrative_sentences_around_claims(self):
        cases = ((['The farmers need help. ', *phrase()], 1),
                 ([*phrase(), ' He sleeps in 1954.'], 0),
                 (["Kurosawa's farmers, desperate; well-known — need help. ", *phrase()], 1))
        for parts, claim in cases:
            with self.subTest(parts=parts):
                result = segment(parts)
                self.assertEqual(len(result), 2)
                self.assertEqual(units(parts), units(part for item in result for part in item.parts))
                self.assertEqual(match(result[claim].parts).assertion.triple, TRIPLE)
                self.assertFalse(any(isinstance(part, SentenceReference) for part in result[1 - claim].parts))

    def test_clause_punctuation_stays_inside_one_rejected_candidate(self):
        for prefix in ('However, ', 'Still; ', 'Then — ', 'Note: '):
            with self.subTest(prefix=prefix):
                result = segment([prefix, *phrase(), ' ', *phrase()])
                self.assertEqual(result[0].parts[0], prefix)
                self.assertIsNone(match(result[0].parts).assertion)
                self.assertEqual(match(result[1].parts).assertion.triple, TRIPLE)
        result = segment([SUBJECT, ', the cat,', ' is in ', OBJECT, '.'])
        self.assertEqual(len(result), 1)
        self.assertIsNone(match(result[0].parts).assertion)

    def test_one_complete_sentence_keeps_its_parts(self):
        for parts in (phrase(), marked()):
            with self.subTest(parts=parts):
                result = segment(parts)
                self.assertEqual(len(result), 1)
                self.assertEqual(result[0].parts, tuple(parts))
                self.assertEqual(result[0].start, InlinePosition(0, 0))
                self.assertEqual(result[0].end, InlinePosition(len(parts), 0))
                self.assertEqual(match(result[0].parts).assertion.triple, TRIPLE)

    def test_two_sentences_split_at_the_external_object_period(self):
        parts = [SUBJECT, ' is in ', OBJECT, '. ', SUBJECT, ' is in ', OBJECT, '.']
        result = segment(parts)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0].end, InlinePosition(3, 1))
        self.assertEqual(result[1].start, result[0].end)
        self.assertEqual(result[1].parts, (' ', *phrase()))
        self.assertEqual([match(item.parts).assertion.triple for item in result], [TRIPLE, TRIPLE])

    def test_bare_and_labelled_reference_spellings_do_not_change_boundaries(self):
        for subject in (':felix', 'Felix', '猫', "O'Brien", 'cafe\u0301'):
            for object in (':garden', 'the garden'):
                with self.subTest(subject=subject, object=object):
                    parts = [replace(SUBJECT, text=subject), ' is in ', replace(OBJECT, text=object), '.']
                    self.assertEqual(len(segment(parts)), 1)
                    self.assertEqual(match(segment(parts)[0].parts).assertion.triple, TRIPLE)

    def test_mixed_marked_and_unmarked_sentences_are_independent_candidates(self):
        for first, second in ((phrase(), marked()), (marked(), phrase()), (marked(), marked())):
            with self.subTest(first=first, second=second):
                result = segment([*first, ' ', *second])
                self.assertEqual(len(result), 2)
                self.assertEqual([match(item.parts).assertion.triple for item in result], [TRIPLE] * 2)

    def test_soft_whitespace_is_preserved_between_and_around_sentences(self):
        for space in (' ', '\t', '\n', '\r', '\r\n', '\u00a0', '\u2003'):
            with self.subTest(space=space):
                parts = [space, *phrase(), space, *marked(), space]
                result = segment(parts)
                self.assertEqual(len(result), 2)
                self.assertEqual(result[0].parts[0], space)
                self.assertEqual(result[1].parts[0], space)
                self.assertEqual(result[1].parts[-1], space)
                self.assertEqual(units(parts), units(part for item in result for part in item.parts))

    def test_empty_chunks_do_not_change_entity_adjacency(self):
        parts = [SUBJECT, '', ' is in ', OBJECT, '', '.', '', ' ', '', *phrase(), '']
        result = segment(parts)
        self.assertEqual(len(result), 2)
        self.assertEqual([match(item.parts).assertion.triple for item in result], [TRIPLE] * 2)

    def test_crlf_split_across_chunks_remains_one_soft_wrap(self):
        result = segment([*phrase(), '\r', '\n', *phrase()])
        self.assertEqual(len(result), 2)
        self.assertEqual(match(result[1].parts).assertion.triple, TRIPLE)

    def test_periods_and_quotes_in_identifier_strings_are_never_scanned(self):
        subject = replace(SUBJECT, iri='https://a.example/x.y?q=3.14#name')
        object = replace(OBJECT, iri="https://example.org/O'Brien")
        parts = [subject, ' is in ', object, '. ', *phrase()]
        result = segment(parts)
        self.assertEqual(len(result), 2)
        self.assertIs(result[0].parts[0], subject)
        self.assertIs(result[0].parts[2], object)

    def test_english_language_case_is_supported(self):
        self.assertEqual(segment_sentences(phrase(), language='EN'), segment(phrase()))

    def test_empty_or_soft_whitespace_only_input_has_no_sentences(self):
        for parts in ([], ['', ''], [' \t'], ['\r', '\n']):
            with self.subTest(parts=parts):
                self.assertEqual(segment(parts), ())


class TestSegmentRanges(unittest.TestCase):
    def assert_lossless(self, parts):
        result = segment(parts)
        flat = units(parts)

        def offset(position):
            self.assertGreaterEqual(position.part, 0)
            self.assertLessEqual(position.part, len(parts))
            if position.part == len(parts):
                self.assertEqual(position.offset, 0)
            elif isinstance(parts[position.part], str):
                self.assertGreaterEqual(position.offset, 0)
                self.assertLessEqual(position.offset, len(parts[position.part]))
            else:
                self.assertEqual(position.offset, 0)
            return len(units(parts[:position.part])) + position.offset

        previous = 0
        for item in result:
            start, end = offset(item.start), offset(item.end)
            self.assertEqual(start, previous)
            self.assertGreater(end, start)
            self.assertEqual(units(item.parts), flat[start:end])
            previous = end
        self.assertEqual(previous, len(flat))
        return result

    def test_ranges_cover_all_characters_and_atomic_references_exactly_once(self):
        parts = [' \t', SUBJECT, ' is in ', OBJECT, '.\n', *marked(), '  ']
        self.assertEqual(len(self.assert_lossless(parts)), 2)

    def test_coordinates_count_unicode_characters_in_projection_text(self):
        parts = ['猫 ', SUBJECT, ' is in ', OBJECT, '.\u00a0', *phrase(), '\u2003']
        result = self.assert_lossless(parts)
        self.assertEqual(result[0].end, InlinePosition(4, 1))
        self.assertEqual(result[1].end, InlinePosition(len(parts), 0))

    def test_every_single_cut_in_text_chunks_preserves_ranges_and_claims(self):
        original = [SUBJECT, ' is located in ', OBJECT, '.\r\n', *marked(), '\t ']
        for index, part in enumerate(original):
            if isinstance(part, str):
                for cut in range(len(part) + 1):
                    parts = [*original[:index], part[:cut], part[cut:], *original[index + 1:]]
                    with self.subTest(index=index, cut=cut):
                        result = self.assert_lossless(parts)
                        self.assertEqual(len(result), 2)
                        self.assertEqual([match(item.parts).assertion.triple for item in result], [TRIPLE] * 2)

    def test_many_deterministic_chunkings_preserve_content_and_reference_objects(self):
        randomizer = random.Random(16)
        original = ['\t', *phrase(), '\r\n', *marked(), ' ', *phrase(), '\t']
        expected_references = [part for part in original if isinstance(part, SentenceReference)]
        for attempt in range(100):
            parts = []
            for part in original:
                if not isinstance(part, str):
                    parts.append(part)
                    continue
                start = 0
                for end in range(len(part) + 1):
                    if randomizer.choice((False, True)):
                        parts.append(part[start:end])
                        start = end
                parts.append(part[start:])
            with self.subTest(attempt=attempt):
                result = self.assert_lossless(parts)
                self.assertEqual(len(result), 3)
                actual = [part for item in result for part in item.parts if isinstance(part, SentenceReference)]
                self.assertTrue(all(left is right for left, right in zip(expected_references, actual)))
                self.assertEqual(len(actual), len(expected_references))

    def test_generator_input_is_consumed_once_and_output_survives_list_mutation(self):
        parts = [*phrase(), ' ', *marked()]
        before = parts[:]
        expected = segment(before)
        result = segment(iter(parts))
        self.assertEqual(parts, before)
        parts.clear()
        self.assertEqual(result, expected)

    def test_segment_and_coordinate_records_are_frozen(self):
        item = segment(phrase())[0]
        for record, field, value in ((item, 'parts', ()), (item, 'start', item.end),
                                     (item.start, 'offset', 2), (item.end, 'part', 0)):
            with self.subTest(field=field):
                with self.assertRaises(FrozenInstanceError):
                    setattr(record, field, value)


class TestSegmentationRefusal(unittest.TestCase):
    def test_ambiguous_word_periods_are_not_assumed_to_be_boundaries(self):
        for text in ('Dr. ', 'e.g. ', 'Version 1.2 ', 'https://example.org/ ', 'U.S. ', 'Ph.D. '):
            with self.subTest(text=text):
                with self.assertRaises(SegmentationError):
                    segment([text, *phrase()])

    def test_abbreviations_and_initials_never_expose_the_rest_of_a_sentence(self):
        for text in ('Dr. ', 'Mr. ', 'No one believes that Mr. ', 'Ask Prof. ', 'J. ', 'Plan A. ',
                     'Cats etc. ', 'See cf. ', 'No. ', 'On Sat. '):
            with self.subTest(text=text):
                with self.assertRaisesRegex(SegmentationError, 'abbreviation or initial'):
                    segment([text, *phrase()])
        for text in ('The answer was no. ', 'The cat sat. ', 'Yul Brynner plays Lee. '):
            with self.subTest(text=text):
                self.assertEqual(match(segment([text, *phrase()])[1].parts).assertion.triple, TRIPLE)
        # Words and apostrophes are tracked across arbitrary text chunks.
        with self.assertRaisesRegex(SegmentationError, 'abbreviation or initial'):
            segment(['D', '', 'r', '. ', *phrase()])
        self.assertEqual(len(segment(["Chris'", '', 's crew left', '. ', *phrase()])), 2)
        with self.assertRaisesRegex(SegmentationError, 'apostrophe'):
            segment(["Chris'", ' crew left. ', *phrase()])

    def test_abbreviations_match_any_case_unless_the_word_is_lowercase(self):
        # A false boundary would separate "Not even ..." from the claim it negates.
        for text in ('Not even Pvt. ', 'It is untrue that Cf. ', 'Not even MR. ', 'Not even dr. ',
                     'Ibid. ', 'Approx. ', 'Messrs. ', 'Mme. ', 'Not even É. ', 'Ask PROF. '):
            with self.subTest(text=text):
                with self.assertRaisesRegex(SegmentationError, 'abbreviation or initial'):
                    segment([text, *phrase()])
        for text in ('The answer was no. ', 'We watched the sun. ', 'Ask the rep. ', 'He met McCoy. ',
                     'It was 1954. ', 'Yul Brynner plays Lee. ', 'A pass is a col. '):
            with self.subTest(text=text):
                self.assertEqual(match(segment([text, *phrase()])[1].parts).assertion.triple, TRIPLE)

    def test_capitals_fold_onto_titles_but_not_onto_codes_or_names(self):
        # A shouted title still qualifies; a capitalised abbreviation at a sentence start still does.
        for text in ('Not even SGT. ', 'Not even MRS. ', 'Ca. ', 'Etc. '):
            with self.subTest(text=text):
                with self.assertRaisesRegex(SegmentationError, 'abbreviation or initial'):
                    segment([text, *phrase()])
        # Region codes, capitalised ordinary words and the name Al end sentences as at d3e3d96.
        for text in ('We moved to CA. ', 'She lives in CO. ', 'The answer was NO. ', 'Kong VS. ',
                     'See PP. ', 'Felix met Al. '):
            with self.subTest(text=text):
                self.assertEqual(match(segment([text, *phrase()])[1].parts).assertion.triple, TRIPLE)
        # "al" still abbreviates after "et".
        with self.assertRaisesRegex(SegmentationError, 'abbreviation or initial'):
            segment(['Smith et al. ', *phrase()])

    def test_apostrophes_must_join_word_characters(self):
        self.assertEqual(len(segment(["Chris's crew hasn't left. ", *phrase()])), 2)
        for text in ("'Quoted' words. ", "The riders' horses. ", "Rock 'n' roll. ", '’Tis late. '):
            with self.subTest(text=text):
                with self.assertRaisesRegex(SegmentationError, 'apostrophe'):
                    segment([text, *phrase()])
        with self.assertRaisesRegex(SegmentationError, 'apostrophe'):
            segment([SUBJECT, "'s", ' is in ', OBJECT, '.'])

    def test_trailing_qualifier_is_never_discarded_to_make_a_sentence_fit(self):
        for suffix in (' today.', ' perhaps.', ' and the shed.', ' yesterday. '):
            with self.subTest(suffix=suffix):
                result = segment([*phrase()[:-1], suffix, ' ', *phrase()])
                self.assertEqual(result[0].parts[-1], suffix.rstrip(' '))
                self.assertIsNone(match(result[0].parts).assertion)
                self.assertIsNotNone(match(result[0].parts).diagnostic)
                self.assertEqual(match(result[1].parts).assertion.triple, TRIPLE)

    def test_questions_exclamations_ellipses_and_other_full_stops_are_unsupported(self):
        for terminal in ('?', '!', '..', '...', '…', '。', '！', '？', '.?', '.!'):
            with self.subTest(terminal=terminal):
                with self.assertRaises(SegmentationError):
                    segment([*phrase()[:-1], terminal])

    def test_quotes_parentheses_and_extra_punctuation_cannot_expose_inner_claims(self):
        for punctuation in ('"', "'", '“', '”', '‘', '’', '(', ')', '[', ']', '{', '}', '/', '?', '!'):
            with self.subTest(punctuation=punctuation):
                with self.assertRaises(SegmentationError):
                    segment([punctuation, *phrase(), ' ', *phrase()])

    def test_external_period_must_be_immediately_after_the_entity(self):
        for prefix in (' ', '\t', '\n', '\u00a0', ':'):
            with self.subTest(prefix=prefix):
                with self.assertRaises(SegmentationError):
                    segment([*phrase()[:-1], prefix, '.'])
        with self.assertRaises(SegmentationError):
            segment([SUBJECT, ' ', PREDICATE, '.'])

    def test_period_must_be_followed_by_whitespace_or_end(self):
        for suffix in (SUBJECT, 'Next', ':cat', '5', '\u0301'):
            with self.subTest(suffix=suffix):
                with self.assertRaisesRegex(SegmentationError, 'intervening whitespace'):
                    segment([*phrase(), suffix, ' is in ', OBJECT, '.'])

    def test_incomplete_tails_fail_without_exposing_a_valid_prefix(self):
        for suffix in ([SUBJECT], [SUBJECT, ' is in ', OBJECT], ['unfinished'], marked()[:-1]):
            with self.subTest(suffix=suffix):
                returned = []
                with self.assertRaisesRegex(SegmentationError, 'incomplete trailing'):
                    returned.extend(segment([*phrase(), ' ', *suffix]))
                self.assertEqual(returned, [])

    def test_protected_nodes_at_any_position_block_the_whole_container(self):
        original = [*phrase(), ' ', *marked()]
        for kind in ('code', 'math', 'ordinary_link', 'link_label', 'br', 'parser_placeholder', 'container:div'):
            for index in range(len(original) + 1):
                parts = original[:]
                parts.insert(index, UnsupportedInline(kind))
                with self.subTest(kind=kind, index=index):
                    with self.assertRaisesRegex(SegmentationError, 'protected content') as caught:
                        segment(parts)
                    self.assertEqual(caught.exception.position, InlinePosition(index, 0))

    def test_unsafe_reference_labels_are_never_treated_as_opaque_boundary_free_tokens(self):
        for text in ('Dr. Felix', 'Version 1.2', 'Felix. He sleeps.', '猫。犬', 'Felix?',
                     'Felix!', 'Felix…', 'Felix (cat)', 'Felix\n\ncat', '猫\u2029犬', '🐈'):
            for role in ('entity', 'predicate'):
                with self.subTest(text=text, role=role):
                    with self.assertRaisesRegex(SegmentationError, 'single-slot alphabet'):
                        segment([*phrase(), ' ', replace(SUBJECT, text=text, role=role), '.'])

    def test_structural_separators_and_control_characters_cannot_become_spaces(self):
        for separator in ('\n\n', '\r\n\r\n', '\r\r', '\n \t\n', '\n\u00a0\n',
                          '\v', '\f', '\x1c', '\x00', '\u2028', '\u2029'):
            with self.subTest(separator=separator):
                with self.assertRaisesRegex(SegmentationError, 'structural separator'):
                    segment([*phrase(), separator, *phrase()])

    def test_blank_lines_split_across_chunks_still_block_all_results(self):
        for chunks in (['\n', '\n'], ['\r', '\n', '\r', '\n'], ['\n', ' \t', '\n']):
            with self.subTest(chunks=chunks):
                with self.assertRaises(SegmentationError):
                    segment([*phrase(), *chunks, *phrase()])

    def test_error_coordinates_identify_projection_text_not_iri_characters(self):
        with self.assertRaises(SegmentationError) as caught:
            segment([*phrase()[:-1], '. Next?'])
        self.assertEqual(caught.exception.position, InlinePosition(3, 6))
        self.assertIn('projection part 3, offset 6', str(caught.exception))

    def test_invalid_inputs_and_unsupported_languages_fail(self):
        for parts in ('raw Markdown', b'bytes', None, [None], [1], [True], [{}]):
            with self.subTest(parts=parts):
                with self.assertRaises(TypeError):
                    segment(parts)
        for language in (None, '', 'fr', 'en-GB', ' en ', True, [], {}):
            with self.subTest(language=language):
                with self.assertRaises(ValueError):
                    segment_sentences(phrase(), language=language)

    def test_failure_does_not_change_a_following_success(self):
        expected = segment(phrase())
        with self.assertRaises(SegmentationError):
            segment([*phrase(), ' Ask Dr. Lee.'])
        self.assertEqual(segment(phrase()), expected)


class TestSegmentMatchingBoundary(unittest.TestCase):
    def test_negation_and_modality_survive_segmentation_and_remain_unasserted(self):
        for wording in ('is not in', 'may be in', 'was in', 'is probably in'):
            with self.subTest(wording=wording):
                result = segment([*phrase(' ' + wording + ' '), ' ', *phrase()])
                self.assertEqual(result[0].parts[1], ' ' + wording + ' ')
                self.assertIsNone(match(result[0].parts).assertion)
                self.assertEqual(match(result[1].parts).assertion.triple, TRIPLE)

    def test_leading_qualifiers_are_retained_in_their_own_candidate(self):
        for prefix in ('Maybe ', 'If ', 'Someone says '):
            with self.subTest(prefix=prefix):
                result = segment([prefix, *phrase(), ' ', *phrase()])
                self.assertEqual(result[0].parts[0], prefix)
                self.assertIsNone(match(result[0].parts).assertion)
                self.assertEqual(match(result[1].parts).assertion.triple, TRIPLE)

    def test_segmentation_does_not_prove_sentence_grammar_or_supply_missing_roles(self):
        result = segment([SUBJECT, '. ', *phrase()])
        self.assertIsNone(match(result[0].parts).assertion)
        self.assertEqual(match(result[1].parts).assertion.triple, TRIPLE)

    def test_roles_cannot_be_carried_between_segmented_candidates(self):
        result = segment([SUBJECT, '. ', PREDICATE, ' ', OBJECT, '.'])
        self.assertIsNone(match(result[0].parts).assertion)
        with self.assertRaises(SentenceError):
            match(result[1].parts)

    def test_unknown_explicit_predicate_still_fails_in_the_matcher(self):
        parts = marked()
        parts[2] = replace(PREDICATE, iri=BASE + 'unknown')
        result = segment([*parts, ' ', *phrase()])
        with self.assertRaisesRegex(SentenceError, 'not registered'):
            match(result[0].parts)

    def test_segmenting_does_not_enable_an_unmarked_sentence_mode(self):
        for mode in (None, 'marked'):
            with self.subTest(mode=mode):
                result = segment([*phrase(), ' ', *phrase()])
                self.assertTrue(all(match(item.parts, mode=mode).assertion is None for item in result))

    def test_assertion_ordinals_are_assigned_separately_from_projection_ranges(self):
        result = segment([*phrase(), ' ', *phrase()])
        events = [match(item.parts, ordinal=index).assertion for index, item in enumerate(result, 5)]
        self.assertEqual([item.ordinal for item in events], [5, 6])
        self.assertEqual(len(set(events)), 2)
        self.assertEqual({item.triple for item in events}, {TRIPLE})


class TestSegmentationMarkdownIntegration(unittest.TestCase):
    def project(self, text, profile='default'):
        from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
        from oxie_linked_data.python_markdown_sentences import project_sentence_inputs
        options = (dict(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                        extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
                   if profile == 'default' else {})
        return project_sentence_inputs(text, NamespaceMap({'': BASE, 'ont': BASE}),
                                       source='cat.md', **options)

    def test_two_real_markdown_sentences_produce_two_distinct_location_triples(self):
        forms = (':felix is in :garden. :bob is in :shed.',
                 '[Felix](:felix) [is in](ont:locatedIn){.predicate} :garden. '
                 ':bob is in [the shed](:shed).')
        for profile in ('minimal', 'default'):
            for text in forms:
                with self.subTest(profile=profile, text=text):
                    containers = self.project(text, profile).containers
                    self.assertEqual(len(containers), 1)
                    result = segment(containers[0].parts)
                    events = [match(item.parts, ordinal=index).assertion
                              for index, item in enumerate(result, 1)]
                    self.assertEqual([event.triple for event in events],
                                     [TRIPLE, IriTriple(BASE + 'bob', PREDICATE.iri, BASE + 'shed')])

    def test_decoded_character_offsets_are_projection_positions_not_source_positions(self):
        container = self.project('[Felix](:felix) is in [garden](:garden)&#46; '
                                 ':felix is in :garden.').containers[0]
        result = segment(container.parts)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0].end, InlinePosition(3, 1))

    def test_container_boundaries_and_quote_context_are_preserved_by_the_caller(self):
        text = ':felix is in :garden. :felix is in :garden.\n\n> - :felix is in :garden.'
        events = []
        for container in self.project(text).containers:
            for item in segment(container.parts):
                result = match(item.parts, ordinal=len(events) + 1, context=container.context)
                if result.assertion:
                    events.append(result.assertion)
        self.assertEqual(len(events), 2)
        self.assertEqual([event.ordinal for event in events], [1, 2])

    def test_a_marked_quote_remains_an_error_after_segmentation(self):
        container = self.project('> :felix [is in](ont:locatedIn){.predicate} :garden.').containers[0]
        with self.assertRaisesRegex(SentenceError, 'blockquote'):
            match(segment(container.parts)[0].parts, context=container.context)

    def test_fragments_in_separate_paragraphs_never_share_subjects(self):
        containers = self.project(':felix\n\nis in :garden.').containers
        self.assertEqual(len(containers), 2)
        with self.assertRaises(SegmentationError):
            segment(containers[0].parts)
        result = segment(containers[1].parts)
        self.assertEqual(len(result), 1)
        self.assertIsNone(match(result[0].parts).assertion)

    def test_code_in_one_sentence_blocks_segmentation_of_the_whole_paragraph(self):
        container = self.project(':felix is in :garden. `example` :felix is in :garden.').containers[0]
        with self.assertRaisesRegex(SegmentationError, 'protected content'):
            segment(container.parts)

    def test_ordinary_prose_and_a_claim_share_one_paragraph(self):
        for text in ('The farmers need help. :felix is in :garden.',
                     ':felix is in :garden.\nHe sleeps there, mostly.',
                     '[Felix](:felix) [is in](ont:locatedIn){.predicate} :garden. Nobody minds.'):
            with self.subTest(text=text):
                container, = self.project(text).containers
                claims = [match(item.parts).assertion for item in segment(container.parts)]
                self.assertEqual([item.triple for item in claims if item is not None], [TRIPLE])

    def test_ordinary_prose_with_quotes_or_questions_remains_a_profile_limit(self):
        for text in ('Who helps? :felix is in :garden.', 'He said "go". :felix is in :garden.',
                     'Dr. Who agrees. :felix is in :garden.'):
            with self.subTest(text=text):
                container, = self.project(text).containers
                with self.assertRaises(SegmentationError):
                    segment(container.parts)

    def test_unmatched_escaped_references_cannot_supply_roles(self):
        container = self.project(r'\:felix is in :garden. :felix is in :garden.').containers[0]
        result = segment(container.parts)
        self.assertIsNone(match(result[0].parts).assertion)
        self.assertEqual(match(result[1].parts).assertion.triple, TRIPLE)

    def test_standard_library_only_segmentation(self):
        root = Path(__file__).resolve().parents[1]
        code = f'''
import sys
sys.path.insert(0, {str(root)!r})
from oxie_linked_data.segmentation import segment_sentences
from oxie_linked_data.sentences import SentenceReference
ref = SentenceReference('https://example.org/#cat', ':cat')
parts = [ref, ' is in ', ref, '. ', ref, ' is in ', ref, '.']
assert len(segment_sentences(parts, language='en')) == 2
for name in ('oxie', 'markdown', 'yaml', 'rdflib', 'pymdownx'):
    assert not any(module == name or module.startswith(name + '.') for module in sys.modules), name
'''
        result = subprocess.run([sys.executable, '-I', '-S', '-c', code],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
