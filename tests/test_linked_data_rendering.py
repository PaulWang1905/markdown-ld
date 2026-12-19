'''Statement rendering keeps authored nodes and applies labels after validation.'''
import subprocess
import sys
import unittest
from copy import deepcopy
from dataclasses import FrozenInstanceError
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import markdown

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from markdown_ld.analysis import StatementAnalysisError, analyze_statements
from markdown_ld.collection import collect_labels
from markdown_ld.compiler import DocumentInput
from markdown_ld.labels import LabelCandidate, LabelCatalog, LabelConflictError, LabelKind
from markdown_ld.metadata import MetadataError, load_document_metadata
from markdown_ld.python_markdown import MarkdownLinkError
from markdown_ld.python_markdown_bare import MarkdownBareError
from markdown_ld.python_markdown_labels import collect_link_labels
from markdown_ld.python_markdown_sentences import SentenceProjectionError
from markdown_ld.rendering import render_statements
from markdown_ld.segmentation import InlinePosition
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
  prefixes: {"": "https://example.org/#", animal: "https://example.org/#", ont: "https://example.org/vocab#"}
  terms:
    ":felix": {labels: {en: Felix}}
    ":garden": {labels: {en: "the garden"}}
  sentence_triples:
    mode: registered_phrases
    relations:
      ont:locatedIn: {phrases: [is in]}
'''
WORKSPACE = '''version: 1
language: en
prefixes: {"": "https://example.org/#", ont: "https://example.org/vocab#"}
terms:
  ":felix": {labels: {en: Felix}}
  ":garden": {labels: {en: "the garden"}}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in]}
'''
INHERITED = 'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}'
BARE_HTML = '<p><span>Felix</span> is in <span>the garden</span>.</p>'


def render(body=BARE, metadata=HEADER, profile='default', source='cats.md', **options):
    settings = (dict(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                     extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
                if profile == 'default' else {})
    settings.update(options)
    return render_statements(DocumentInput(source, body, metadata), **settings)


def labels(text='Felix', *, iri=BASE + 'felix'):
    return LabelCatalog([LabelCandidate(iri, text, 'en', LabelKind.TITLE, 'later.md:1:8')])


class TestStatementRendering(unittest.TestCase):
    def test_bare_sentence_renders_labels_and_retains_expanded_assertion(self):
        for profile in ('minimal', 'default'):
            with self.subTest(profile=profile):
                result = render(profile=profile)
                self.assertEqual(result.html, BARE_HTML)
                self.assertEqual([item.triple for item in result.assertions], [TRIPLE])
                self.assertEqual(result.assertions[0].rule_sources, ('cats.md:metadata:11:7',))
                self.assertEqual(result.analysis.candidates[0].segment.parts[0].text, ':felix')
                self.assertEqual(result.diagnostics, ())

    def test_authored_links_keep_wording_emphasis_titles_ids_and_classes(self):
        body = '[**the cat**](:felix "Cat title"){#cat .custom} is in [*garden*](:garden).'
        result = render(body)
        self.assertIn('<a class="custom" href="' + BASE + 'felix" id="cat" title="Cat title"><strong>the cat</strong></a>', result.html)
        self.assertIn('<a href="' + BASE + 'garden"><em>garden</em></a>', result.html)
        self.assertEqual([item.triple for item in result.assertions], [TRIPLE])
        self.assertEqual(result.labels, ())

    def test_full_iri_link_serializes_without_changing_rdf_identity(self):
        iri = 'https://EXAMPLE.org/cafe\u0301?x=1&amp;y=%2f'
        body = '[**Felix**](' + iri.replace('&', '&amp;') + '){.entity} is in :garden.'
        result = render(body)
        destinations = []

        class ReadLinks(HTMLParser):
            def handle_starttag(self, tag, attrs):
                if tag == 'a':
                    destinations.append(dict(attrs)['href'])

        ReadLinks().feed(result.html)
        self.assertEqual(destinations, [iri])
        self.assertEqual(result.assertions[0].triple.subject, iri)
        self.assertIn('<strong>Felix</strong>', result.html)

    def test_original_character_references_inside_authored_nodes_are_preserved(self):
        body = '[F&#101;lix](:felix) [is&#32;*in*](ont:locatedIn){.predicate} :garden.'
        result = render(body)
        self.assertIn('>F&#101;lix</a>', result.html)
        self.assertIn('>is&#32;<em>in</em></a>', result.html)
        self.assertEqual(result.assertions[0].triple, TRIPLE)

    def test_identical_visible_bare_and_link_tokens_have_different_display_behavior(self):
        result = render(':felix is in [:garden](:garden). [:felix](:felix) is in :garden.')
        self.assertEqual(result.html, '<p><span>Felix</span> is in <a href="' + BASE + 'garden">:garden</a>. '
                         '<a href="' + BASE + 'felix">:felix</a> is in <span>the garden</span>.</p>')
        self.assertEqual([item.label.text for item in result.labels], ['Felix', 'the garden'])
        self.assertEqual(len(result.assertions), 2)

    def test_predicate_wording_and_markup_are_preserved_despite_property_labels(self):
        supplied = labels('is not in', iri=VOCAB + 'locatedIn')
        result = render(':felix [is *in*](ont:locatedIn){.predicate .custom title="location"} :garden.', labels=supplied)
        self.assertIn('<a class="predicate custom" href="' + VOCAB + 'locatedIn" title="location">is <em>in</em></a>', result.html)
        self.assertNotIn('is not in', result.html)
        self.assertEqual(result.assertions[0].triple, TRIPLE)

    def test_repeated_equal_references_update_every_distinct_node(self):
        result = render(BARE + ' ' + BARE + '\n\n' + BARE)
        self.assertEqual(result.html.count('<span>Felix</span>'), 3)
        self.assertEqual(result.html.count('<span>the garden</span>'), 3)
        self.assertEqual(len(result.labels), 6)
        self.assertEqual([item.ordinal for item in result.assertions], [1, 2, 3])

    def test_rejected_and_accepted_equal_references_are_not_confused(self):
        result = render(':felix is not in :garden. ' + BARE)
        self.assertEqual(result.html, '<p><span>Felix</span> is not in <span>the garden</span>. '
                         '<span>Felix</span> is in <span>the garden</span>.</p>')
        self.assertEqual([item.ordinal for item in result.assertions], [2])
        self.assertEqual([item.candidate_ordinal for item in result.labels], [2, 2])
        self.assertEqual(result.diagnostics[0].code, 'unmatched_sentence')

    def test_label_occurrences_use_container_coordinates_and_document_candidate_ordinals(self):
        result = render(BARE + ' ' + BARE + '\n\n' + MARKED)
        self.assertEqual([(item.container_ordinal, item.candidate_ordinal, item.position.part) for item in result.labels],
                         [(1, 1, 0), (1, 1, 2), (1, 2, 4), (1, 2, 6), (2, 3, 0), (2, 3, 4)])
        self.assertTrue(all(item.position.offset == 0 for item in result.labels))

    def test_lists_keep_original_structure_while_accepted_items_get_labels(self):
        result = render('- ' + BARE + '\n- ' + MARKED)
        self.assertIn('<ul>', result.html)
        self.assertEqual(result.html.count('<li>'), 2)
        self.assertEqual(result.html.count('<span>Felix</span>'), 2)
        self.assertEqual(len(result.assertions), 2)

    def test_surrounding_ordinary_prose_and_emphasis_are_preserved(self):
        result = render('Hello, **reader**.\n\n' + BARE + '\n\nAn ordinary [link](page.md).')
        self.assertTrue(result.html.startswith('<p>Hello, <strong>reader</strong>.</p>'))
        self.assertIn(BARE_HTML, result.html)
        self.assertTrue(result.html.endswith('<p>An ordinary <a href="page.md">link</a>.</p>'))

    def test_marked_mode_labels_unmarked_candidates_without_asserting_them(self):
        result = render(BARE + ' ' + MARKED, metadata=HEADER.replace('registered_phrases', 'marked'))
        self.assertIn('<span>Felix</span> is in <span>the garden</span>.', result.html)
        self.assertEqual(result.html.count('<span>Felix</span>'), 2)
        self.assertEqual([item.ordinal for item in result.assertions], [2])

    def test_reference_only_documents_label_bare_references_and_preserve_links(self):
        header = HEADER.split('  sentence_triples:')[0]
        result = render(':felix and [cat](:felix).', metadata=header)
        self.assertEqual(result.html, '<p><span>Felix</span> and <a href="' + BASE + 'felix">cat</a>.</p>')
        self.assertEqual((result.assertions, result.labels), ((), ()))

    def test_ordinary_documents_use_baseline_markdown_even_with_workspace(self):
        parent = load_workspace(WORKSPACE, source='workspace.yaml')
        body = ':felix [is *in*](ont:locatedIn){.predicate} :garden.\n\n<span>raw</span>'
        expected = markdown.Markdown(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                                     extension_configs=deepcopy(DEFAULT_MARKDOWN_EXTENSION_CONFIGS)).convert(body)
        for header in (None, '', 'Title: Ordinary'):
            with self.subTest(header=header):
                result = render(body, metadata=header, workspace=parent)
                self.assertEqual(result.html, expected)
                self.assertIsNone(result.analysis.metadata)
                self.assertEqual((result.assertions, result.labels, result.diagnostics), ((), (), ()))


class TestRenderedLabelChoices(unittest.TestCase):
    def test_default_catalogue_inherits_workspace_declarations(self):
        parent = load_workspace(WORKSPACE, source='workspace.yaml')
        result = render(metadata=INHERITED, workspace=parent)
        self.assertEqual(result.html, BARE_HTML)
        self.assertEqual(result.labels[0].label.selection.sources, (parent.labels[0].source,))

    def test_supplied_completed_catalogue_is_used_without_implicit_merging(self):
        result = render(labels=labels('Félix'))
        self.assertEqual(result.html, '<p><span>Félix</span> is in <span>:garden</span>.</p>')
        self.assertEqual(result.labels[0].label.selection.sources, ('later.md:1:8',))

    def test_forward_title_and_authored_link_labels_can_be_supplied_together(self):
        local = load_document_metadata(HEADER, source='cats.md:metadata')
        later = load_document_metadata('Title: Felix\n' + HEADER.split('  terms:')[0] + '  subject: ":felix"', source='later.md')
        learned = collect_link_labels('[garden](:garden)', local.namespaces, source='links.md', language='en')
        completed = collect_labels([later], occurrence_labels=learned.labels)
        result = render(labels=completed)
        self.assertEqual(result.html, '<p><span>Felix</span> is in <span>garden</span>.</p>')
        self.assertEqual(result.labels[0].label.selection.sources, (later.title_label.source,))
        self.assertEqual(result.labels[1].label.selection.sources, (learned.labels[0].source,))

    def test_default_catalogue_does_not_learn_from_later_body_links(self):
        header = HEADER.split('  terms:')[0] + '  sentence_triples:\n    mode: registered_phrases\n    relations:\n      ont:locatedIn: {phrases: [is in]}\n'
        result = render(BARE + '\n\nRead about [Felix](:felix).', metadata=header)
        self.assertTrue(result.html.startswith('<p><span>:felix</span> is in <span>:garden</span>.</p>'))
        self.assertIn('>Felix</a>', result.html)

    def test_unsupported_label_keeps_alias_and_emits_scoped_display_diagnostic(self):
        result = render('animal:felix is in :garden.', labels=labels('Dr. Felix'))
        self.assertIn('<span>animal:felix</span>', result.html)
        self.assertEqual(result.assertions[0].triple, TRIPLE)
        diagnostic, = result.diagnostics
        self.assertEqual((diagnostic.source, diagnostic.container_ordinal, diagnostic.candidate_ordinal), ('cats.md', 1, 1))
        self.assertEqual(diagnostic.position, InlinePosition(0, 0))
        self.assertEqual(diagnostic.code, 'unsupported_sentence_label')
        self.assertEqual(result.labels[0].label.selection.text, 'Dr. Felix')
        self.assertEqual(result.analysis.diagnostics, ())

    def test_ambiguous_labels_keep_all_sources_and_identifier(self):
        completed = LabelCatalog([LabelCandidate(BASE + 'felix', name, 'en', LabelKind.TITLE, source)
                                  for name, source in (('Felix', 'a.md'), ('Cat', 'b.md'))])
        result = render(labels=completed)
        self.assertIn('<span>:felix</span>', result.html)
        self.assertEqual(result.diagnostics[0].code, 'ambiguous_label')
        self.assertEqual(result.labels[0].label.selection.sources, ('a.md', 'b.md'))

    def test_missing_labels_have_fallback_records_without_diagnostics(self):
        result = render(labels=LabelCatalog())
        self.assertEqual([item.label.text for item in result.labels], [':felix', ':garden'])
        self.assertEqual(result.diagnostics, ())

    def test_identifier_and_phrase_looking_labels_remain_atomic_text(self):
        for text in (':garden', 'Felix is not in :shed', "O'Connor", '猫', 'Fe\u0301lix'):
            with self.subTest(text=text):
                result = render(labels=labels(text))
                self.assertIn('<span>' + text + '</span>', result.html)
                self.assertEqual(result.assertions[0].triple, TRIPLE)
                self.assertEqual(len(result.labels), 2)
                self.assertEqual(result.analysis.candidates[0].segment.parts[0].text, ':felix')

    def test_markup_like_labels_cannot_inject_nodes_or_markdown(self):
        for text in ('<script>alert(1)</script>', '**Felix**', '[Felix](:other)', 'Felix &amp; Bob'):
            with self.subTest(text=text):
                result = render(labels=labels(text))
                self.assertIn('<span>:felix</span>', result.html)
                self.assertNotIn(text, result.html)
                self.assertEqual(result.diagnostics[0].code, 'unsupported_sentence_label')

    def test_workspace_display_language_fallback_is_preserved(self):
        parent = load_workspace('''version: 1
language: fr
prefixes: {"": "https://example.org/#"}
terms:
  ":felix": {labels: {fr: Félix}}
''', source='workspace.yaml')
        header = HEADER.split('  terms:')[0] + '  sentence_triples:\n    mode: registered_phrases\n    relations:\n      ont:locatedIn: {phrases: [is in]}\n'
        result = render(metadata=header, workspace=parent)
        self.assertIn('<span>Félix</span>', result.html)

    def test_analysis_diagnostics_precede_scoped_display_diagnostics(self):
        result = render(':felix is not in :garden. ' + BARE, labels=labels('Dr. Felix'))
        self.assertEqual([(item.code, item.candidate_ordinal) for item in result.diagnostics],
                         [('unmatched_sentence', 1), ('unsupported_sentence_label', 2)])


class TestStatementRenderingFailures(unittest.TestCase):
    def test_late_marked_failure_prevents_every_display_selection_and_html_return(self):
        returned = []
        with patch('markdown_ld.rendering.select_reference_label') as choose:
            with self.assertRaises(StatementAnalysisError):
                returned.append(render(BARE + '\n\n' + MARKED + ' Ask Dr. Lee.'))
        choose.assert_not_called()
        self.assertEqual(returned, [])

    def test_late_used_ambiguity_prevents_every_display_selection(self):
        header = HEADER.replace('[is in]', '[is in, is located in]') + '      ont:partOf: {phrases: [is in]}\n'
        with patch('markdown_ld.rendering.select_reference_label') as choose:
            with self.assertRaisesRegex(StatementAnalysisError, 'ambiguous'):
                render(':felix is located in :garden. ' + BARE, metadata=header)
        choose.assert_not_called()

    def test_late_invalid_semantic_link_keeps_original_error_type(self):
        with patch('markdown_ld.rendering.select_reference_label') as choose:
            with self.assertRaises(MarkdownLinkError):
                render(BARE + '\n\n[cat](missing:Cat){.entity}')
        choose.assert_not_called()

    def test_unresolved_bare_namespace_fails_before_any_display_selection(self):
        header = HEADER.replace('"": "https://example.org/#", ', '').replace('  terms:\n    ":felix": {labels: {en: Felix}}\n    ":garden": {labels: {en: "the garden"}}\n', '')
        with patch('markdown_ld.rendering.select_reference_label') as choose:
            with self.assertRaises(MarkdownBareError):
                render(metadata=header)
        choose.assert_not_called()

    def test_invalid_metadata_fails_before_markdown_conversion(self):
        with patch.object(markdown.Markdown, 'convert') as convert:
            with self.assertRaises(MetadataError):
                render(metadata=HEADER.replace('version: 1', 'version: 2'))
        convert.assert_not_called()

    def test_local_workspace_preferred_conflict_fails_even_with_supplied_catalogue(self):
        parent = load_workspace(WORKSPACE, source='workspace.yaml')
        for completed in (None, LabelCatalog()):
            with self.subTest(completed=completed):
                with patch.object(markdown.Markdown, 'convert') as convert:
                    with self.assertRaises(LabelConflictError):
                        render(metadata=HEADER.replace('en: Felix', 'en: Other'), workspace=parent, labels=completed)
                convert.assert_not_called()

    def test_explicit_rdfa_and_erased_role_markers_remain_errors(self):
        for body in ('[Felix](:felix){property="ont:locatedIn"} is in :garden.',
                     MARKED.replace('{.predicate}', '{.predicate class=ordinary}')):
            with self.subTest(body=body):
                with self.assertRaises(SentenceProjectionError):
                    render(body)

    def test_styled_ordinary_link_never_becomes_a_registered_phrase_subject(self):
        def analyze(body):
            return analyze_statements(DocumentInput('cats.md', body, HEADER), extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                                      extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)

        for attrs in ('{.ordinary class=citation}', '{.ordinary class}', '{.entity class=citation}'):
            body = f'[Felix](:felix){attrs} is in :garden.'
            for run in (analyze, render):
                with self.subTest(attrs=attrs, run=run.__name__):
                    with self.assertRaisesRegex(MarkdownLinkError, 'overwrote link role markers'):
                        run(body)
        for attrs in ('{CLASS=ordinary}', '{Class="ordinary"}'):
            body = f'[Felix](:felix){attrs} is in :garden.'
            for run in (analyze, render):
                with self.subTest(attrs=attrs, run=run.__name__):
                    with self.assertRaisesRegex(MarkdownLinkError, 'must be written in lowercase'):
                        run(body)
        for attrs in ('{.ordinary .citation}', '{class=citation .ordinary}'):
            body = f'[Felix](:felix){attrs} is in :garden.'
            with self.subTest(attrs=attrs):
                self.assertEqual(analyze(body).assertions, ())
                result = render(body)
                self.assertEqual(result.assertions, ())
                self.assertIn('href=":felix"', result.html)

    def test_marked_predicate_beside_raw_html_is_analyzed_or_refused(self):
        self.assertEqual(len(render(MARKED + '\n\n<span>raw</span>').assertions), 1)
        with self.assertRaises(StatementAnalysisError):
            render(MARKED + ' <span>raw</span>')

    def test_unsupported_authored_label_cannot_be_repaired_with_shared_display(self):
        result = render('[Dr. Felix](:felix) is in :garden.')
        self.assertEqual((result.assertions, result.labels), ((), ()))
        self.assertIn('>Dr. Felix</a>', result.html)
        with self.assertRaises(StatementAnalysisError):
            render('[Dr. Felix](:felix) [is in](ont:locatedIn){.predicate} :garden.')

    def test_invalid_arguments_are_rejected_before_ordinary_document_rendering(self):
        for options in ({'labels': {}}, {'workspace': {}}, {'extensions': 'extra'},
                        {'extensions': ['']}, {'extension_configs': []}):
            with self.subTest(options=options):
                with self.assertRaises(TypeError):
                    render('ordinary', metadata=None, **options)
        with self.assertRaises(TypeError):
            render_statements('ordinary')

    def test_no_sentence_mode_and_excluded_marked_contexts_remain_fatal(self):
        with self.assertRaises(StatementAnalysisError):
            render(MARKED, metadata=HEADER.split('  sentence_triples:')[0])
        for body in ('# ' + MARKED, '> ' + MARKED):
            with self.subTest(body=body):
                with self.assertRaises(StatementAnalysisError):
                    render(body)


class TestRenderingFallbacks(unittest.TestCase):
    def test_raw_html_leaves_other_paragraphs_analyzed(self):
        for html in ('<span>raw</span>', '<div>raw</div>', '<div markdown="1">\nraw\n</div>'):
            with self.subTest(html=html):
                result = render(BARE + '\n\n[**cat**](:felix)\n\n' + html)
                self.assertIn('<p><span>Felix</span> is in <span>the garden</span>.</p>', result.html)
                self.assertIn('<a href="' + BASE + 'felix"><strong>cat</strong></a>', result.html)
                self.assertEqual(len(result.assertions), 1)
                self.assertEqual(result.diagnostics, ())
        result = render('<span>raw</span> ' + BARE)
        self.assertIn('<p><span>raw</span> :felix is in :garden.</p>', result.html)
        self.assertEqual((result.assertions, result.labels), ((), ()))
        self.assertEqual({item.code for item in result.diagnostics}, {'raw_html'})

    def test_raw_html_body_is_converted_once(self):
        body = BARE + '\n\n<span>raw</span>'
        inputs = []
        original = markdown.Markdown.convert

        def capture(converter, text):
            inputs.append(text)
            return original(converter, text)

        with patch.object(markdown.Markdown, 'convert', capture):
            result = render(body)
        self.assertEqual(inputs, [body])
        self.assertEqual(len(result.assertions), 1)

    def test_bare_namespace_errors_beside_raw_html_stay_literal(self):
        header = 'LinkedData: {version: 1}'
        result = render('<span>raw</span> :felix', metadata=header)
        self.assertIn('<p><span>raw</span> :felix</p>', result.html)
        self.assertEqual(result.diagnostics[-1].code, 'raw_html')
        with self.assertRaises(MarkdownBareError):
            render(':felix\n\n<span>raw</span>', metadata=header)

    def test_meta_extension_never_parses_a_body_with_raw_html(self):
        for extension in ('meta', 'markdown.extensions.meta', 'markdown.extensions.meta:MetaExtension'):
            with self.subTest(extension=extension):
                result = render('animal:felix <span>raw</span>', extensions=[extension])
                self.assertIn('<p>animal:felix <span>raw</span></p>', result.html)

    def test_code_examples_and_protected_markup_are_preserved_beside_valid_statements(self):
        body = '```markdown\n' + MARKED + '\n```\n\n' + BARE
        result = render(body, extensions=['fenced_code'])
        self.assertIn('<pre><code class="language-markdown">', result.html)
        self.assertIn(MARKED, result.html)
        self.assertIn(BARE_HTML, result.html)
        self.assertEqual(len(result.assertions), 1)

    def test_html_inside_code_fence_does_not_disable_statement_rendering(self):
        result = render('```html\n<span>raw</span>\n```\n\n' + BARE, extensions=['fenced_code'])
        self.assertIn('&lt;span&gt;raw&lt;/span&gt;', result.html)
        self.assertIn(BARE_HTML, result.html)
        self.assertEqual(result.diagnostics, ())

    def test_contexts_excluded_from_assertions_still_display_reference_labels(self):
        for body in ('# ' + BARE, '> ' + BARE, '| Claim |\n| --- |\n| ' + BARE + ' |'):
            with self.subTest(body=body):
                result = render(body)
                self.assertEqual((result.assertions, result.labels), ((), ()))
                self.assertIn('<span>Felix</span>', result.html)

    def test_abbreviation_boundary_refusal_still_displays_reference_labels(self):
        result = render('Dr. ' + BARE)
        self.assertEqual(result.html, '<p>Dr. <span>Felix</span> is in <span>the garden</span>.</p>')
        self.assertEqual((result.assertions, result.labels), ((), ()))
        self.assertEqual(result.diagnostics[0].code, 'unsupported_boundary')

    def test_narrative_before_a_claim_keeps_controlled_labels_and_ordinals(self):
        for body in ('The farmers need help. ' + BARE, BARE + ' Nobody minds.'):
            with self.subTest(body=body):
                result = render(body)
                self.assertIn('<span>Felix</span> is in <span>the garden</span>.', result.html)
                self.assertEqual([item.triple for item in result.assertions], [TRIPLE])
                self.assertEqual([item.ordinal for item in result.assertions], [1])
                self.assertEqual([item.candidate_ordinal for item in result.labels], [1, 1])
                self.assertEqual(result.diagnostics, ())


class TestRenderingIsolation(unittest.TestCase):
    def test_metadata_and_original_body_are_processed_once_in_supported_case(self):
        original = markdown.Markdown.convert
        inputs = []

        def capture(converter, text):
            inputs.append(text)
            return original(converter, text)

        with patch('markdown_ld.analysis.load_document_metadata', wraps=load_document_metadata) as load:
            with patch.object(markdown.Markdown, 'convert', capture):
                result = render(MARKED)
        self.assertEqual(load.call_count, 1)
        self.assertEqual(inputs, [MARKED])
        self.assertEqual(result.assertions[0].triple, TRIPLE)

    def test_rendered_analysis_agrees_with_standalone_analysis(self):
        body = ':felix is not in :garden. ' + MARKED + '\n\n' + BARE
        rendered = render(body)
        analyzed = analyze_statements(DocumentInput('cats.md', body, HEADER), extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                                      extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
        self.assertEqual(rendered.analysis.projection, analyzed.projection)
        self.assertEqual(rendered.analysis.candidates, analyzed.candidates)
        self.assertEqual(rendered.analysis.assertions, analyzed.assertions)
        self.assertEqual(rendered.analysis.diagnostics, analyzed.diagnostics)

    def test_complete_analysis_precedes_any_label_selection(self):
        from markdown_ld.analysis import _analyze_projection
        from markdown_ld.sentence_labels import select_reference_label
        calls = []

        def analyze(*args):
            result = _analyze_projection(*args)
            calls.append('analyzed')
            return result

        def choose(*args, **kwargs):
            self.assertTrue(calls)
            self.assertEqual(calls[0], 'analyzed')
            calls.append('label')
            return select_reference_label(*args, **kwargs)

        with patch('markdown_ld.rendering._analyze_projection', analyze):
            with patch('markdown_ld.rendering.select_reference_label', choose):
                result = render(BARE + '\n\n' + BARE)
        self.assertEqual(calls, ['analyzed', 'label', 'label', 'label', 'label'])
        self.assertEqual(len(result.assertions), 2)

    def test_empty_and_whitespace_only_active_bodies_finish_analysis(self):
        for body in ('', ' \n\t\n'):
            with self.subTest(body=repr(body)):
                result = render(body)
                self.assertEqual(result.html, '')
                self.assertIsNotNone(result.analysis.metadata)
                self.assertEqual(result.analysis.projection.containers, ())
                self.assertEqual((result.assertions, result.labels, result.diagnostics), ((), (), ()))

    def test_nested_configuration_snapshot_precedes_metadata_loading(self):
        settings = {'unused': {'values': ['original']}}
        from markdown_ld.rendering import _convert_sentence_inputs

        def change_after_snapshot(*args, **kwargs):
            settings['unused']['values'].append('later')
            return load_document_metadata(*args, **kwargs)

        with patch('markdown_ld.analysis.load_document_metadata', change_after_snapshot):
            with patch('markdown_ld.rendering._convert_sentence_inputs', wraps=_convert_sentence_inputs) as convert:
                result = render(extensions=iter(DEFAULT_MARKDOWN_EXTENSIONS), extension_configs=settings)
        self.assertEqual(result.html, BARE_HTML)
        self.assertEqual(convert.call_args.kwargs['extension_configs'], {'unused': {'values': ['original']}})

    def test_caller_configuration_and_markdown_defaults_are_unchanged(self):
        settings = deepcopy(DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
        before = deepcopy(settings)
        escapes = list(markdown.Markdown().ESCAPED_CHARS)
        render(extension_configs=settings)
        self.assertEqual(settings, before)
        self.assertEqual(markdown.Markdown().ESCAPED_CHARS, escapes)

    def test_standard_meta_aliases_do_not_swallow_original_body(self):
        for extension in ('meta', 'markdown.extensions.meta', 'markdown.extensions.meta:MetaExtension'):
            with self.subTest(extension=extension):
                result = render('animal:felix is in :garden.', extensions=[extension])
                self.assertEqual(result.html, BARE_HTML)
                self.assertEqual(result.assertions[0].triple, TRIPLE)

    def test_prior_success_fallback_and_error_do_not_leak_to_next_render(self):
        expected = render()
        render(BARE + '\n\n<span>raw</span>')
        with self.assertRaises(StatementAnalysisError):
            render(MARKED + ' Ask Dr. Lee.')
        actual = render()
        self.assertEqual((actual.html, actual.labels, actual.assertions, actual.diagnostics),
                         (expected.html, expected.labels, expected.assertions, expected.diagnostics))

    def test_returned_result_display_records_and_projection_stay_immutable(self):
        result = render()
        for record, field in ((result, 'html'), (result.labels[0], 'position'),
                               (result.labels[0].label, 'text'), (result.analysis.projection, 'containers')):
            with self.subTest(field=field):
                with self.assertRaises(FrozenInstanceError):
                    setattr(record, field, 'changed')

    def test_import_does_not_load_oxie_markdown_yaml_or_rdf_dependencies(self):
        root = Path(__file__).resolve().parents[1]
        code = f'''
import sys
sys.path.insert(0, {str(root)!r})
from markdown_ld.rendering import render_statements, RenderedStatements
for name in ('oxie', 'markdown', 'yaml', 'rdflib', 'pymdownx'):
    assert not any(module == name or module.startswith(name + '.') for module in sys.modules), name
'''
        result = subprocess.run([sys.executable, '-I', '-S', '-c', code], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
