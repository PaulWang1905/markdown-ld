'''Document statement analysis: activation, refusal policy, and scoped provenance.'''
import subprocess
import sys
import unittest
from copy import deepcopy
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

import markdown

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from markdown_ld.analysis import (
    StatementAnalysisError, StatementDiagnostic, analyze_statements,
)
from markdown_ld.compiler import CompilationError, DocumentInput, compile_references
from markdown_ld.metadata import MetadataError, PrefixOverride, load_document_metadata
from markdown_ld.python_markdown import LinkDiagnostic, MarkdownLinkError
from markdown_ld.python_markdown_bare import BareDiagnostic, MarkdownBareError
from markdown_ld.python_markdown_sentences import SentenceProjectionError
from markdown_ld.segmentation import SEGMENTATION_PROFILE, InlinePosition, SegmentationError
from markdown_ld.sentences import SentenceError
from markdown_ld.statements import IriTriple
from markdown_ld.workspace import load_workspace


BASE = 'https://example.org/#'
VOCAB = 'https://example.org/vocab#'
BARE = ':felix is in :garden.'
MARKED = ':felix [is in](ont:locatedIn){.predicate} :garden.'
TRIPLE = IriTriple(BASE + 'felix', VOCAB + 'locatedIn', BASE + 'garden')
HEADER = '''LinkedData:
  version: 1
  language: en
  prefixes: {"": "https://example.org/#", ont: "https://example.org/vocab#"}
  sentence_triples:
    mode: registered_phrases
    relations:
      ont:locatedIn: {phrases: [is in, is located in]}
'''
REFERENCES = '''LinkedData:
  version: 1
  prefixes: {"": "https://example.org/#", ont: "https://example.org/vocab#"}
'''
WORKSPACE = '''version: 1
language: en
prefixes: {"": "https://example.org/#", ont: "https://example.org/vocab#"}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in, is located in]}
'''


def analyze(body=BARE, metadata=HEADER, profile='default', source='cat.md', **options):
    settings = (dict(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                     extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
                if profile == 'default' else {})
    settings.update(options)
    return analyze_statements(DocumentInput(source, body, metadata), **settings)


def workspace(text=WORKSPACE):
    return load_workspace(text, source='workspace.yaml')


def statement_diagnostics(result):
    return tuple(item for item in result.diagnostics if isinstance(item, StatementDiagnostic))


class TestDocumentStatementAnalysis(unittest.TestCase):
    def test_one_entry_point_resolves_metadata_and_asserts_a_markdown_statement(self):
        for profile in ('minimal', 'default'):
            with self.subTest(profile=profile):
                result = analyze(profile=profile)
                self.assertEqual(result.source, 'cat.md')
                self.assertEqual(result.metadata.source, 'cat.md:metadata')
                self.assertEqual(result.segmentation_profile, SEGMENTATION_PROFILE)
                self.assertEqual(len(result.assertions), 1)
                self.assertEqual(result.assertions[0].triple, TRIPLE)
                self.assertEqual(result.assertions[0].source, 'cat.md')
                self.assertEqual(result.assertions[0].rule_sources, ('cat.md:metadata:8:7',))
                self.assertEqual(result.diagnostics, ())

    def test_bare_labelled_mixed_and_marked_forms_produce_the_same_fact(self):
        for profile in ('minimal', 'default'):
            for text in (BARE, '[Felix](:felix) is in [the garden](:garden).',
                         ':felix is in [garden](:garden).', '[Felix](:felix) is in :garden.',
                         MARKED, '[Felix](:felix) [is in](ont:locatedIn){.predicate} :garden.'):
                with self.subTest(profile=profile, text=text):
                    self.assertEqual([item.triple for item in analyze(text, profile=profile).assertions],
                                     [TRIPLE])

    def test_multiple_sentences_and_containers_receive_document_wide_ordinals(self):
        body = BARE + ' :bob is in :shed.\n\n- ' + MARKED
        result = analyze(body)
        self.assertEqual([item.ordinal for item in result.candidates], [1, 2, 3])
        self.assertEqual([item.container_ordinal for item in result.candidates], [1, 1, 2])
        self.assertEqual([item.ordinal for item in result.assertions], [1, 2, 3])
        self.assertEqual(result.assertions[1].triple, IriTriple(BASE + 'bob', VOCAB + 'locatedIn', BASE + 'shed'))

    def test_repeated_facts_retain_distinct_occurrences_without_graph_deduplication(self):
        result = analyze(BARE + ' ' + BARE + '\n\n' + BARE)
        self.assertEqual(len(result.assertions), 3)
        self.assertEqual(len(set(result.assertions)), 3)
        self.assertEqual({item.triple for item in result.assertions}, {TRIPLE})

    def test_candidates_retain_container_and_segment_ranges_for_review(self):
        result = analyze(BARE + ' ' + BARE)
        first, second = result.candidates
        self.assertEqual(first.container_ordinal, 1)
        self.assertEqual(first.segment.start, InlinePosition(0, 0))
        self.assertEqual(first.segment.end, second.segment.start)
        self.assertEqual(second.segment.end, InlinePosition(len(result.projection.containers[0].parts), 0))
        self.assertIs(first.assertion, result.assertions[0])

    def test_rejected_candidates_keep_ordinals_without_becoming_assertions(self):
        body = ('Introduction.\n\n:felix is not in :garden. ' + BARE + '\n\n> ' + BARE
                + '\n\n' + BARE)
        result = analyze(body)
        self.assertEqual([item.ordinal for item in result.candidates], [1, 2, 3])
        self.assertEqual([item.container_ordinal for item in result.candidates], [2, 2, 4])
        self.assertIsNone(result.candidates[0].assertion)
        self.assertEqual([item.ordinal for item in result.assertions], [2, 3])
        self.assertEqual(statement_diagnostics(result)[0].candidate_ordinal, 1)

    def test_empty_active_document_has_no_assertions_or_diagnostics(self):
        result = analyze('')
        self.assertIsNotNone(result.metadata)
        self.assertEqual(result.projection.containers, ())
        self.assertEqual((result.candidates, result.assertions, result.diagnostics), ((), (), ()))

    def test_result_candidate_and_diagnostic_records_are_immutable(self):
        result = analyze(':felix is not in :garden. ' + BARE)
        for record, field, value in ((result, 'source', 'other.md'),
                                     (result.candidates[0], 'ordinal', 99),
                                     (statement_diagnostics(result)[0], 'code', 'other'),
                                     (result.candidates[0].segment.start, 'offset', 99)):
            with self.subTest(record=record, field=field):
                with self.assertRaises(FrozenInstanceError):
                    setattr(record, field, value)

    def test_names_labels_and_bound_document_subject_do_not_assign_sentence_roles(self):
        header = HEADER.replace('  version: 1', '  version: 1\n  subject: ":felix"')
        header = 'Title: Felix\n' + header
        for text in ('is in :garden.', ':garden.', 'There is a [cat](:felix) in the [garden](:garden).'):
            with self.subTest(text=text):
                result = analyze(text, metadata=header)
                self.assertEqual(result.assertions, ())
                self.assertEqual(result.metadata.subject, BASE + 'felix')


class TestAnalysisActivationAndContexts(unittest.TestCase):
    def test_ordinary_documents_skip_projection_even_with_workspace_rules(self):
        for metadata in (None, 'Title: Ordinary', ''):
            with self.subTest(metadata=metadata):
                with patch('markdown_ld.analysis.project_sentence_inputs') as project:
                    result = analyze(MARKED, metadata=metadata, workspace=workspace())
                project.assert_not_called()
                self.assertIsNone(result.metadata)
                self.assertIsNone(result.projection)
                self.assertEqual((result.assertions, result.diagnostics), ((), ()))

    def test_workspace_and_reference_opt_in_do_not_enable_sentence_mode(self):
        result = analyze(metadata='LinkedData: {version: 1}', workspace=workspace())
        self.assertIsNone(result.metadata.sentence_mode)
        self.assertIsNotNone(result.projection)
        self.assertEqual((result.candidates, result.assertions, result.diagnostics), ((), (), ()))

    def test_reference_only_documents_need_no_sentence_language_or_rules(self):
        for header in (REFERENCES, REFERENCES + '  language: fr\n'):
            with self.subTest(header=header):
                result = analyze(metadata=header)
                self.assertEqual(result.assertions, ())
                self.assertEqual(result.diagnostics, ())

    def test_parsed_predicate_without_sentence_mode_is_fatal(self):
        with self.assertRaisesRegex(StatementAnalysisError, 'requires sentence mode') as caught:
            analyze(MARKED, metadata=REFERENCES)
        self.assertEqual(caught.exception.source, 'cat.md')
        self.assertEqual(caught.exception.container_ordinal, 1)
        self.assertEqual(caught.exception.position, InlinePosition(2, 0))
        self.assertIsNone(caught.exception.candidate_ordinal)

    def test_marked_mode_skips_unmarked_containers_without_boundary_diagnostics(self):
        result = analyze('Dr. ' + BARE + '\n\n' + MARKED,
                         metadata=HEADER.replace('registered_phrases', 'marked'))
        self.assertEqual(len(result.assertions), 1)
        self.assertEqual(result.candidates[0].container_ordinal, 2)
        self.assertEqual(result.diagnostics, ())

    def test_marked_mode_keeps_unmarked_candidates_in_a_marked_container_unasserted(self):
        result = analyze(BARE + ' ' + MARKED, metadata=HEADER.replace('registered_phrases', 'marked'))
        self.assertEqual([item.ordinal for item in result.candidates], [1, 2])
        self.assertIsNone(result.candidates[0].assertion)
        self.assertEqual([item.ordinal for item in result.assertions], [2])
        self.assertEqual(result.diagnostics, ())

    def test_registered_mode_skips_plain_prose_and_single_references_without_noise(self):
        for text in ('Hello. He sleeps.', ':felix is here.', '[cat](:felix) is here.'):
            with self.subTest(text=text):
                result = analyze(text)
                self.assertEqual((result.candidates, result.assertions, result.diagnostics), ((), (), ()))

    def test_headings_tables_and_quotes_keep_mentions_out_of_assertions(self):
        for text in ('# ' + BARE, '> ' + BARE, '> - ' + BARE,
                     '| Claim |\n| --- |\n| ' + BARE + ' |'):
            with self.subTest(text=text):
                result = analyze(text)
                self.assertTrue(result.projection.containers)
                self.assertEqual((result.candidates, result.assertions, statement_diagnostics(result)),
                                 ((), (), ()))

    def test_explicit_markers_in_excluded_contexts_fail_before_segmentation(self):
        for text, context in (('# ' + MARKED, 'heading'), ('> - ' + MARKED, 'blockquote'),
                              ('| Claim |\n| --- |\n| ' + MARKED + ' |', 'table_cell')):
            with self.subTest(context=context):
                with patch('markdown_ld.analysis.segment_sentences') as segment:
                    with self.assertRaisesRegex(StatementAnalysisError, context):
                        analyze(text)
                segment.assert_not_called()

    def test_code_examples_do_not_activate_predicate_markers(self):
        for code in ('`' + MARKED + '`', '    ' + MARKED, '```markdown\n' + MARKED + '\n```'):
            with self.subTest(code=code):
                result = analyze(code + '\n\n' + BARE)
                self.assertEqual([item.triple for item in result.assertions], [TRIPLE])

    def test_reference_compiler_remains_reference_only(self):
        with self.assertRaises(CompilationError):
            compile_references([DocumentInput('cat.md', BARE, HEADER)])


class TestAnalysisDiagnostics(unittest.TestCase):
    def test_unmarked_boundary_failure_has_scoped_diagnostic_and_no_partial_claims(self):
        result = analyze(BARE + ' Ask Dr. Lee.')
        self.assertEqual((result.candidates, result.assertions), ((), ()))
        diagnostic, = statement_diagnostics(result)
        self.assertEqual((diagnostic.source, diagnostic.container_ordinal), ('cat.md', 1))
        self.assertEqual(diagnostic.code, 'unsupported_boundary')
        self.assertIsNone(diagnostic.candidate_ordinal)
        self.assertIsInstance(diagnostic.position, InlinePosition)

    def test_narrative_and_claims_share_a_paragraph_without_consuming_ordinals(self):
        marked = HEADER.replace('registered_phrases', 'marked')
        for body, metadata in (('The farmers need help. ' + BARE, HEADER),
                               ('The farmers need help. ' + MARKED, marked),
                               (MARKED + '\nThe farmers, at last, sleep.\n' + MARKED, marked),
                               (MARKED + ' The farmers sleep. ' + MARKED, marked)):
            with self.subTest(body=body):
                result = analyze(body, metadata=metadata)
                self.assertEqual({item.triple for item in result.assertions}, {TRIPLE})
                self.assertEqual([item.ordinal for item in result.assertions],
                                 list(range(1, len(result.assertions) + 1)))
                self.assertEqual(len(result.candidates), len(result.assertions))
                self.assertEqual(result.diagnostics, ())

    def test_narrative_with_references_remains_an_unasserted_candidate(self):
        result = analyze('Kurosawa filmed :felix near :garden. ' + BARE)
        self.assertEqual([item.ordinal for item in result.candidates], [1, 2])
        self.assertEqual([item.ordinal for item in result.assertions], [2])
        self.assertEqual([item.code for item in statement_diagnostics(result)], ['unmatched_sentence'])

    def test_an_unlisted_case_of_an_abbreviation_cannot_split_a_negation_from_its_claim(self):
        for prefix in ('Not even Pvt. ', 'It is untrue that Cf. ', 'Not even MR. ', 'Not even dr. '):
            with self.subTest(prefix=prefix):
                result = analyze(prefix + BARE)
                self.assertEqual(result.assertions, ())
                self.assertEqual([item.code for item in statement_diagnostics(result)],
                                 ['unsupported_boundary'])
                with self.assertRaises(StatementAnalysisError):
                    analyze(prefix + MARKED, metadata=HEADER.replace('registered_phrases', 'marked'))

    def test_region_codes_and_names_before_a_claim_still_end_a_sentence(self):
        # Accepted at d3e3d96; any-case abbreviation matching must not refuse these.
        for prefix in ('We moved to CA. ', 'She lives in CO. ', 'Felix met Al. '):
            with self.subTest(prefix=prefix):
                self.assertEqual([item.triple for item in analyze(prefix + BARE).assertions], [TRIPLE])
                marked = analyze(prefix + MARKED, metadata=HEADER.replace('registered_phrases', 'marked'))
                self.assertEqual([item.triple for item in marked.assertions], [TRIPLE])

    def test_boundary_refusal_does_not_prevent_other_containers_from_being_analyzed(self):
        result = analyze('Dr. ' + BARE + '\n\n' + BARE)
        self.assertEqual([item.triple for item in result.assertions], [TRIPLE])
        self.assertEqual(result.candidates[0].container_ordinal, 2)
        self.assertEqual(result.assertions[0].ordinal, 1)
        self.assertEqual(statement_diagnostics(result)[0].container_ordinal, 1)

    def test_unsupported_wording_yields_a_candidate_diagnostic_with_no_assertion(self):
        for wording in ('is not in', 'might be in', 'was in', 'is probably in', 'is inside'):
            with self.subTest(wording=wording):
                result = analyze(':felix ' + wording + ' :garden.')
                self.assertEqual(len(result.candidates), 1)
                self.assertEqual(result.assertions, ())
                diagnostic, = statement_diagnostics(result)
                self.assertEqual((diagnostic.code, diagnostic.candidate_ordinal), ('unmatched_sentence', 1))
                self.assertEqual(diagnostic.position, result.candidates[0].segment.start)

    def test_qualifiers_are_preserved_and_never_dropped_to_create_facts(self):
        for body in ('Maybe ' + BARE, BARE[:-1] + ' today.', BARE[:-1] + '?',
                     ':felix is in `somewhere` :garden.'):
            with self.subTest(body=body):
                result = analyze(body)
                self.assertEqual(result.assertions, ())
                self.assertTrue(statement_diagnostics(result))

    def test_three_unmarked_semantic_links_do_not_supply_a_predicate(self):
        result = analyze(':felix [is in](ont:locatedIn) :garden.')
        self.assertEqual(result.assertions, ())
        self.assertEqual(statement_diagnostics(result)[0].code, 'unmatched_sentence')

    def test_unmatched_and_boundary_diagnostics_keep_source_order_and_distinct_scope(self):
        body = ':felix is not in :garden. ' + BARE + '\n\nDr. ' + BARE
        result = analyze(body)
        diagnostics = statement_diagnostics(result)
        self.assertEqual([(item.code, item.container_ordinal, item.candidate_ordinal) for item in diagnostics],
                         [('unmatched_sentence', 1, 1), ('unsupported_boundary', 2, None)])
        self.assertEqual([item.ordinal for item in result.assertions], [2])

    def test_namespace_and_link_diagnostics_are_retained_from_projection(self):
        result = analyze('unknown:cat and [cat](unknown:cat).\n\n' + BARE)
        self.assertEqual(len(result.assertions), 1)
        self.assertEqual(sum(isinstance(item, LinkDiagnostic) for item in result.diagnostics), 1)
        self.assertEqual(sum(isinstance(item, BareDiagnostic) for item in result.diagnostics), 1)

    def test_raw_html_affects_only_its_own_container(self):
        for html in ('<span>raw</span>', '<div>raw</div>', '<div markdown="1">\ntext\n</div>'):
            with self.subTest(html=html):
                result = analyze(BARE + '\n\n' + html)
                self.assertEqual([item.triple for item in result.assertions], [TRIPLE])
                self.assertEqual(result.diagnostics, ())
        result = analyze('<span>raw</span> ' + BARE)
        self.assertEqual(result.assertions, ())
        self.assertEqual({item.code for item in result.diagnostics}, {'raw_html'})


class TestAnalysisFailures(unittest.TestCase):
    def test_marked_boundary_failure_is_fatal_with_container_and_cause(self):
        with self.assertRaises(StatementAnalysisError) as caught:
            analyze(MARKED + ' Ask Dr. Lee.')
        error = caught.exception
        self.assertEqual((error.source, error.container_ordinal), ('cat.md', 1))
        self.assertIsNone(error.candidate_ordinal)
        self.assertIsInstance(error.__cause__, SegmentationError)
        self.assertEqual(error.position, error.__cause__.position)

    def test_marked_unsupported_wording_is_fatal_with_candidate_and_cause(self):
        with self.assertRaises(StatementAnalysisError) as caught:
            analyze(MARKED.replace('[is in]', '[is not in]'))
        error = caught.exception
        self.assertEqual((error.container_ordinal, error.candidate_ordinal), (1, 1))
        self.assertIsInstance(error.__cause__, SentenceError)
        self.assertIn('not registered', str(error))

    def test_late_marked_failure_returns_no_partially_analyzed_document(self):
        from markdown_ld.sentences import match_sentence
        returned = []
        with patch('markdown_ld.analysis.match_sentence', wraps=match_sentence) as matcher:
            with self.assertRaises(StatementAnalysisError):
                returned.append(analyze(BARE + '\n\n' + MARKED + ' Ask Dr. Lee.'))
        self.assertEqual(matcher.call_count, 1)
        self.assertEqual(returned, [])

    def test_used_ambiguous_phrase_reports_every_mapping_and_no_partial_result(self):
        header = HEADER + '      ont:partOf: {phrases: [is in]}\n'
        body = ':felix is located in :garden. ' + BARE
        with self.assertRaises(StatementAnalysisError) as caught:
            analyze(body, metadata=header)
        error = caught.exception
        self.assertEqual((error.container_ordinal, error.candidate_ordinal), (1, 2))
        self.assertIsInstance(error.__cause__, SentenceError)
        self.assertEqual(len(error.__cause__.definitions), 2)
        for predicate in ('locatedIn', 'partOf'):
            self.assertIn(VOCAB + predicate, str(error))
        self.assertIn('cat.md:metadata:', str(error))

    def test_explicit_predicate_disambiguates_a_used_phrase(self):
        header = HEADER + '      ont:partOf: {phrases: [is in]}\n'
        result = analyze(MARKED, metadata=header)
        self.assertEqual([item.triple for item in result.assertions], [TRIPLE])
        self.assertEqual(result.assertions[0].rule_sources, ('cat.md:metadata:8:7',))

    def test_unused_ambiguity_does_not_fail_marked_mode_unmarked_candidates(self):
        header = (HEADER + '      ont:partOf: {phrases: [is in]}\n').replace('registered_phrases', 'marked')
        result = analyze(BARE + ' ' + MARKED, metadata=header)
        self.assertEqual([item.ordinal for item in result.assertions], [2])

    def test_metadata_errors_precede_any_body_projection(self):
        for header in ('LinkedData: [', HEADER.replace('version: 1', 'version: 2'),
                       HEADER.replace('language: en', 'language: fr'),
                       HEADER.replace('mode: registered_phrases', 'mode: automatic'),
                       HEADER.replace('[is in, is located in]', '[]')):
            with self.subTest(header=header):
                with patch('markdown_ld.analysis.project_sentence_inputs') as project:
                    with self.assertRaises(MetadataError) as caught:
                        analyze(metadata=header)
                project.assert_not_called()
                self.assertEqual(caught.exception.source, 'cat.md:metadata')

    def test_invalid_explicit_links_and_markers_keep_original_error_types(self):
        for body in ('[cat](missing:Cat){.entity}', MARKED.replace('ont:locatedIn', 'missing:property'),
                     MARKED.replace('{.predicate}', '{.predicate .ordinary}'),
                     '[cat](:felix){href="https://other.example/"}'):
            with self.subTest(body=body):
                with self.assertRaises(MarkdownLinkError):
                    analyze(body)

    def test_unresolved_default_namespace_is_not_silently_treated_as_plain_text(self):
        header = HEADER.replace('"": "https://example.org/#", ', '')
        with self.assertRaises(MarkdownBareError):
            analyze(metadata=header)

    def test_projection_errors_cannot_be_downgraded_to_boundary_diagnostics(self):
        for body in (MARKED.replace('{.predicate}', '{.predicate class=ordinary}'),
                     '[Felix](:felix){property="ont:locatedIn"} is in :garden.'):
            with self.subTest(body=body):
                with self.assertRaises(SentenceProjectionError):
                    analyze(body)
        # A marked predicate beside inline raw HTML is refused, never dropped.
        with self.assertRaises(StatementAnalysisError):
            analyze(MARKED + ' <span>raw</span>')
        self.assertEqual(len(analyze(MARKED + '\n\n<span>raw</span>').assertions), 1)


class TestAnalysisWorkspaceAndIsolation(unittest.TestCase):
    def test_workspace_rules_and_namespaces_are_inherited_with_declaration_sources(self):
        header = 'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}'
        parent = workspace()
        result = analyze(metadata=header, workspace=parent)
        self.assertEqual(result.assertions[0].triple, TRIPLE)
        self.assertEqual(result.assertions[0].rule_sources, (parent.relations[0].source,))

    def test_namespace_override_changes_body_identity_but_not_inherited_predicate(self):
        header = '''LinkedData:
  version: 1
  prefixes: {"": "https://other.example/#", ont: "https://other.example/vocab#"}
  sentence_triples: {mode: registered_phrases}
'''
        parent = workspace()
        result = analyze(metadata=header, workspace=parent)
        self.assertEqual(result.assertions[0].triple,
                         IriTriple('https://other.example/#felix', VOCAB + 'locatedIn',
                                   'https://other.example/#garden'))
        self.assertEqual(sum(isinstance(item, PrefixOverride) for item in result.diagnostics), 2)
        self.assertEqual(parent.namespaces.expand(':felix'), BASE + 'felix')

    def test_local_rule_override_replaces_the_whole_phrase_list_without_leaking(self):
        header = '''LinkedData:
  version: 1
  sentence_triples:
    mode: registered_phrases
    relations:
      ont:locatedIn: {phrases: [is located in]}
'''
        parent = workspace()
        result = analyze(metadata=header, workspace=parent)
        self.assertEqual(result.assertions, ())
        self.assertEqual(statement_diagnostics(result)[0].code, 'unmatched_sentence')
        sibling = analyze(metadata='LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}',
                          workspace=parent)
        self.assertEqual(sibling.assertions[0].triple, TRIPLE)

    def test_adding_a_rebound_local_predicate_can_make_an_inherited_phrase_ambiguous(self):
        header = HEADER.replace(VOCAB, 'https://other.example/vocab#')
        with self.assertRaisesRegex(StatementAnalysisError, 'ambiguous'):
            analyze(metadata=header, workspace=workspace())

    def test_document_state_and_errors_do_not_leak_to_subsequent_analysis(self):
        expected = analyze(BARE + '\n\n:felix is not in :garden.')
        analyze('<span>raw</span>')
        with self.assertRaises(StatementAnalysisError):
            analyze(MARKED.replace('[is in]', '[is not in]'))
        actual = analyze(BARE + '\n\n:felix is not in :garden.')
        self.assertEqual(actual.assertions, expected.assertions)
        self.assertEqual(actual.candidates, expected.candidates)
        self.assertEqual(actual.projection, expected.projection)
        self.assertEqual(actual.diagnostics, expected.diagnostics)

    def test_metadata_and_original_body_are_each_processed_once(self):
        original_convert = markdown.Markdown.convert
        inputs = []

        def capture(converter, text):
            inputs.append(text)
            return original_convert(converter, text)

        with patch('markdown_ld.analysis.load_document_metadata', wraps=load_document_metadata) as loader:
            with patch.object(markdown.Markdown, 'convert', capture):
                analyze(MARKED)
        self.assertEqual(loader.call_count, 1)
        self.assertEqual(inputs, [MARKED])

    def test_extension_generator_is_consumed_once_and_nested_settings_are_captured_early(self):
        from markdown_ld.python_markdown_sentences import project_sentence_inputs
        settings = {'unused': {'values': ['original']}}

        def mutate_after_snapshot(*args, **kwargs):
            settings['unused']['values'].append('later')
            return load_document_metadata(*args, **kwargs)

        with patch('markdown_ld.analysis.load_document_metadata', mutate_after_snapshot):
            with patch('markdown_ld.analysis.project_sentence_inputs', wraps=project_sentence_inputs) as project:
                result = analyze(extensions=iter(DEFAULT_MARKDOWN_EXTENSIONS), extension_configs=settings)
        self.assertEqual(result.assertions[0].triple, TRIPLE)
        self.assertEqual(project.call_args.kwargs['extension_configs'], {'unused': {'values': ['original']}})
        self.assertEqual(settings, {'unused': {'values': ['original', 'later']}})

    def test_caller_configuration_is_not_mutated(self):
        settings = deepcopy(DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
        before = deepcopy(settings)
        analyze(extension_configs=settings)
        self.assertEqual(settings, before)

    def test_standard_meta_extension_aliases_do_not_swallow_leading_body_names(self):
        header = HEADER.replace('ont: "https://example.org/vocab#"',
                                'ont: "https://example.org/vocab#", animal: "https://example.org/#"')
        for extension in ('meta', 'markdown.extensions.meta', 'markdown.extensions.meta:MetaExtension'):
            with self.subTest(extension=extension):
                result = analyze('animal:felix is in :garden.', metadata=header, extensions=[extension])
                self.assertEqual(result.assertions[0].triple, TRIPLE)

    def test_invalid_boundary_inputs_fail_even_for_ordinary_documents(self):
        from markdown.extensions.attr_list import AttrListExtension
        document = DocumentInput('plain.md', 'Ordinary text.')
        for options in ({'workspace': {}}, {'extensions': 'extra'}, {'extensions': ['']},
                        {'extensions': [AttrListExtension()]}, {'extension_configs': []}):
            with self.subTest(options=options):
                with self.assertRaises(TypeError):
                    analyze_statements(document, **options)
        for document in (None, 'text', {}, []):
            with self.subTest(document=document):
                with self.assertRaises(TypeError):
                    analyze_statements(document)

    def test_independent_import_and_ordinary_analysis_need_no_third_party_packages(self):
        root = Path(__file__).resolve().parents[1]
        code = f'''
import sys
sys.path.insert(0, {str(root)!r})
from markdown_ld.analysis import analyze_statements
from markdown_ld.compiler import DocumentInput
result = analyze_statements(DocumentInput('plain.md', 'ordinary :felix'))
assert result.projection is None
assert result.assertions == ()
for name in ('oxie', 'markdown', 'yaml', 'rdflib', 'pymdownx'):
    assert not any(module == name or module.startswith(name + '.') for module in sys.modules), name
'''
        result = subprocess.run([sys.executable, '-I', '-S', '-c', code],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
