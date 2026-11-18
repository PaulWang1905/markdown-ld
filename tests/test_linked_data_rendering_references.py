'''Reference-wide display must not change statement analysis or authored nodes.'''
import unittest
from dataclasses import FrozenInstanceError
from html import escape
from html.parser import HTMLParser
from unittest.mock import patch

import markdown

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from oxie_linked_data.analysis import StatementAnalysisError, analyze_statements
from oxie_linked_data.compiler import DocumentInput, compile_references
from oxie_linked_data.labels import LabelCandidate, LabelCatalog, LabelKind
from oxie_linked_data.namespaces import NamespaceMap
from oxie_linked_data.preparation import prepare_catalog
from oxie_linked_data.python_markdown import MarkdownLinkError, render_mentions
from oxie_linked_data.python_markdown_bare import BareDiagnostic, render_bare_mentions
from oxie_linked_data.python_markdown_sentences import SentenceProjectionError
from oxie_linked_data.rendering import render_statements
from oxie_linked_data.workspace import load_workspace
from test_linked_data_rendering import BASE, BARE, HEADER, MARKED, TRIPLE, WORKSPACE, labels, render


class VisibleText(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.parts = []
        self.tags = []
        self.feed(html)

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)


class TestReferenceWideRendering(unittest.TestCase):
    def test_complete_mentions_include_links_and_controlled_fallbacks_in_tree_order(self):
        result = render('**:felix** and [cat](:felix)\n\n' + MARKED, labels=labels('Dr. Felix'))
        self.assertEqual([(item.ordinal, item.kind, item.spelling) for item in result.mentions],
                         [(1, 'bare', ':felix'), (2, 'link', ':felix'), (3, 'bare', ':felix'),
                          (4, 'link', 'ont:locatedIn'), (5, 'bare', ':garden')])
        self.assertEqual([item.label.text if item.label is not None else None for item in result.mentions],
                         ['Dr. Felix', None, ':felix', None, ':garden'])
        self.assertEqual(result.mentions[2].label.sources, ('later.md:1:8',))
        self.assertEqual(result.labels[0].label.selection.text, 'Dr. Felix')

    def test_raw_html_mentions_include_only_validated_links(self):
        result = render(':felix and [cat](:felix)\n\n<span>raw</span>\n\n[garden](:garden)')
        self.assertEqual([(item.ordinal, item.kind, item.spelling) for item in result.mentions],
                         [(1, 'link', ':felix'), (2, 'link', ':garden')])
        self.assertEqual((result.labels, result.reference_labels, result.assertions), ((), (), ()))

    def test_ordinary_document_has_no_semantic_mentions(self):
        result = render(':felix and [cat](:felix)', metadata=None)
        self.assertEqual(result.mentions, ())

    def test_supported_display_contexts_do_not_expand_assertion_eligibility(self):
        cases = (
            ('Notes about :felix', '<p>Notes about <span>Felix</span></p>'),
            ('# :felix', '<h1><span>Felix</span></h1>'),
            ('> :felix', '<p><span>Felix</span></p>'),
            ('- Notes about :felix', '<li>Notes about <span>Felix</span></li>'),
            ('- outer\n    - :felix', '<li><span>Felix</span></li>'),
            ('**:felix**', '<strong><span>Felix</span></strong>'),
            ('_:felix_', '<em><span>Felix</span></em>'),
            ('~~:felix~~', '<del><span>Felix</span></del>'),
            ('| :felix |\n| --- |\n| :felix |', '<td><span>Felix</span></td>'),
            (':felix\n:   :felix', '<dd><span>Felix</span></dd>'),
        )
        for body, expected in cases:
            with self.subTest(body=body):
                result = render(body)
                self.assertIn(expected, result.html)
                self.assertEqual(result.assertions, ())
                self.assertEqual(result.labels, ())
                self.assertTrue(result.reference_labels)
                self.assertTrue(all(item.label.text == 'Felix' for item in result.reference_labels))
                analyzed = analyze_statements(
                    DocumentInput('cats.md', body, HEADER), extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                    extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
                self.assertEqual(result.analysis.projection, analyzed.projection)
                self.assertEqual(result.analysis.candidates, analyzed.candidates)
                self.assertEqual(result.analysis.diagnostics, analyzed.diagnostics)

    def test_same_label_uses_controlled_rules_only_in_accepted_statement_slots(self):
        body = 'Notes about :felix\n\n:felix is not in :garden. ' + BARE + '\n\n**:felix**'
        for profile in ('minimal', 'default'):
            with self.subTest(profile=profile):
                result = render(body, profile=profile, labels=labels('Dr. Felix'))
                self.assertEqual(result.html.count('<span>Dr. Felix</span>'), 3)
                self.assertEqual(result.html.count('<span>:felix</span>'), 1)
                self.assertEqual([item.triple for item in result.assertions], [TRIPLE])
                self.assertEqual([item.ordinal for item in result.reference_labels], [1, 2, 3, 6])
                self.assertEqual([item.candidate_ordinal for item in result.labels], [2, 2])
                self.assertEqual([item.code for item in result.diagnostics],
                                 ['unmatched_sentence', 'unsupported_sentence_label'])

    def test_rejected_boundary_gets_general_labels_without_repairing_its_analysis(self):
        result = render('Hello. ' + BARE, labels=labels('Dr. Felix'))
        self.assertIn('Hello. <span>Dr. Felix</span> is in <span>:garden</span>.', result.html)
        self.assertEqual(result.assertions, ())
        self.assertEqual([item.code for item in result.diagnostics], ['unsupported_boundary'])
        self.assertEqual(len(result.reference_labels), 2)

    def test_marked_mode_unmarked_candidates_have_only_general_display_records(self):
        result = render(BARE + ' ' + MARKED, metadata=HEADER.replace('registered_phrases', 'marked'))
        self.assertEqual([item.ordinal for item in result.reference_labels], [1, 2])
        self.assertEqual([item.candidate_ordinal for item in result.labels], [2, 2])
        self.assertEqual([item.ordinal for item in result.assertions], [2])

    def test_reference_only_document_agrees_with_reference_compiler(self):
        body = '# :felix\n\n**:felix** and [*the cat*](:felix).\n\n> :garden\n\n- :felix'
        document = DocumentInput('cats.md', body, HEADER.split('  sentence_triples:')[0])
        options = dict(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                       extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
        rendered = render_statements(document, **options)
        compiled = compile_references([document], **options)
        self.assertEqual(rendered.html, compiled.documents[0].html)
        self.assertEqual((rendered.assertions, rendered.labels), ((), ()))
        self.assertEqual([item.label.text for item in rendered.reference_labels],
                         ['Felix', 'Felix', 'the garden', 'Felix'])

    def test_explicit_link_and_predicate_wording_survive_general_label_selection(self):
        body = ('Notes about :felix and [**cat**](:felix "title"){#cat .custom}.\n\n'
                ':felix [is *in*](ont:locatedIn){.predicate} :garden.')
        result = render(body)
        self.assertIn('<a class="custom" href="' + BASE + 'felix" id="cat" title="title"><strong>cat</strong></a>', result.html)
        self.assertIn('>is <em>in</em></a>', result.html)
        self.assertEqual([item.spelling for item in result.reference_labels], [':felix'])
        self.assertEqual([item.triple for item in result.assertions], [TRIPLE])

    def test_equal_occurrences_retain_distinct_bare_ordinals_across_contexts(self):
        body = ':felix and [cat](:felix) and :felix\n\n' + BARE + '\n\n**:felix**\n\n> :felix'
        result = render(body)
        self.assertEqual([item.ordinal for item in result.reference_labels], [1, 2, 5, 6])
        self.assertTrue(all(item.source == 'cats.md' for item in result.reference_labels))
        self.assertTrue(all(item.iri == BASE + 'felix' for item in result.reference_labels))
        self.assertEqual(result.html.count('<span>Felix</span>'), 5)
        self.assertEqual(len(result.labels), 2)
        self.assertEqual(len(result.assertions), 1)

    def test_protected_content_keeps_authored_text_without_display_records(self):
        cases = (r'\:felix', r'animal\:felix', '` :felix `', '    :felix',
                 '```markdown\n:felix\n```', '$:felix$', r'\(:felix\)',
                 '![ :felix ](:garden)', '[:felix](:garden)',
                 '[:felix][id]\n\n[id]: :garden',
                 '[ordinary](/page){title=":felix"}',
                 'text\n{: title=":felix"}', ':cat:',
                 'https://example.org/?x=(:felix)', '&#58;felix', ':felix/path')
        for body in cases:
            with self.subTest(body=body):
                result = render(body)
                self.assertEqual((result.reference_labels, result.labels, result.assertions), ((), (), ()))
                self.assertNotIn('<span>Felix</span>', result.html)

    def test_html_inside_code_does_not_disable_general_labels(self):
        result = render('```html\n<span>:felix</span>\n```\n\nNotes about :felix', extensions=['fenced_code'])
        self.assertIn('&lt;span&gt;:felix&lt;/span&gt;', result.html)
        self.assertIn('Notes about <span>Felix</span>', result.html)
        self.assertEqual(len(result.reference_labels), 1)
        self.assertEqual(result.diagnostics, ())

    def test_missing_labels_preserve_each_alias_and_unknown_prefixes_stay_literal(self):
        result = render('See :felix and animal:felix and missing:Cat', labels=LabelCatalog())
        self.assertEqual([item.label.text for item in result.reference_labels], [':felix', 'animal:felix'])
        self.assertTrue(all(item.label.sources == () for item in result.reference_labels))
        self.assertIn('missing:Cat', result.html)
        self.assertEqual([item.code for item in result.diagnostics], ['unknown_prefix', 'unsupported_boundary'])

    def test_ambiguous_choices_preserve_occurrences_sources_and_scoped_diagnostics(self):
        catalog = LabelCatalog([LabelCandidate(BASE + 'felix', name, 'en', LabelKind.TITLE, source)
                                for name, source in (('Felix', 'a.md'), ('Cat', 'b.md'))])
        result = render('See :felix and :felix and animal:felix\n\n' + BARE, labels=catalog)
        self.assertEqual([item.label.text for item in result.reference_labels],
                         [':felix', ':felix', 'animal:felix'])
        self.assertTrue(all(item.label.sources == ('a.md', 'b.md') and item.label.ambiguous
                            for item in result.reference_labels))
        self.assertEqual([item.code for item in result.diagnostics], ['unsupported_boundary'] + ['ambiguous_label'] * 3)
        self.assertEqual(result.diagnostics[1].candidate_ordinal, 1)
        self.assertEqual([item.spelling for item in result.diagnostics if isinstance(item, BareDiagnostic)],
                         [':felix', 'animal:felix'])

    def test_generated_general_labels_are_plain_text_without_new_nodes_or_assertions(self):
        for text in ('**Felix** :garden', '<script>alert(1)</script>',
                     '[Felix](:garden) &amp; &#60;b&#62;',
                     ':cat: `code` $math$', ':felix is in :garden.', 'Felix\n& Bob'):
            with self.subTest(text=text):
                result = render(':felix', labels=labels(text))
                visible = VisibleText(result.html)
                self.assertEqual(''.join(visible.parts), text)
                self.assertEqual(visible.tags, ['p', 'span'])
                self.assertEqual(result.assertions, ())
                self.assertEqual(len(result.reference_labels), 1)
                self.assertEqual(result.analysis.projection.containers[0].parts[0].text, ':felix')
                self.assertEqual(result.diagnostics, ())

    def test_general_labels_cannot_restore_markdown_internal_placeholders(self):
        for text in ('\x02wzxhzdk:0\x03', '\x02amp\x03', '\x0260\x03'):
            with self.subTest(text=repr(text)):
                results = [render(':felix &copy;', labels=labels(text))]
                for convert in (render_mentions, render_bare_mentions):
                    results.append(convert(':felix &copy;', NamespaceMap({'': BASE}),
                                           source='cats.md', language='en', labels=labels(text)))
                for result in results:
                    self.assertNotIn('<span>&copy;</span>', result.html)
                    self.assertNotIn('<span>&</span>', result.html)
                    self.assertNotIn('<span><</span>', result.html)
                    self.assertIn('<span>&#2;' + escape(text[1:-1]) + '&#3;</span>', result.html)

    def test_display_language_and_authoritative_supplied_catalogue_are_preserved(self):
        catalog = LabelCatalog([
            LabelCandidate(BASE + 'felix', 'Félix', 'fr', LabelKind.TITLE, 'fr.md'),
            LabelCandidate(BASE + 'felix', 'English cat', 'en', LabelKind.TITLE, 'en.md'),
        ])
        header = HEADER.split('  sentence_triples:')[0].replace('language: en', 'language: fr')
        result = render('See :felix and :garden', metadata=header,
                        labels=catalog)
        self.assertEqual([item.label.text for item in result.reference_labels], ['Félix', ':garden'])
        self.assertEqual(result.reference_labels[0].label.sources, ('fr.md',))
        parent = load_workspace(WORKSPACE.split('sentence_triples:')[0].replace(
            'language: en', 'language: fr').replace('en: Felix', 'fr: Félix'), source='workspace.yaml')
        result = render('See :felix', metadata='LinkedData: {version: 1, language: de}', workspace=parent)
        self.assertEqual(result.reference_labels[0].label.text, 'Félix')

    def test_renderer_does_not_learn_body_links_without_catalogue_preparation(self):
        header = HEADER.split('  terms:')[0]
        result = render('See :felix\n\n[Felix](:felix)', metadata=header)
        self.assertEqual(result.reference_labels[0].label.text, ':felix')
        self.assertIn('>Felix</a>', result.html)

    def test_prepared_forward_labels_and_rebuilds_cover_all_display_contexts(self):
        parent = load_workspace(WORKSPACE.split('terms:')[0], source='workspace.yaml')
        claim = DocumentInput('claim.md', '# :felix\n\nNotes about :felix\n\n' + BARE,
                              'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases, '
                              'relations: {ont:locatedIn: {phrases: [is in]}}}}')
        before = None
        for name in ('Felix', 'New name', None):
            docs = [claim]
            if name is not None:
                docs.append(DocumentInput('names.md', '[the garden](:garden)',
                            'Title: ' + name + '\nLinkedData: {version: 1, subject: ":felix"}'))
            batch = prepare_catalog(docs, workspace=parent)
            result = render_statements(claim, workspace=parent, labels=batch.catalog)
            self.assertEqual([item.label.text for item in result.reference_labels], [name or ':felix'] * 2)
            self.assertEqual(result.labels[0].label.text, name or ':felix')
            self.assertEqual(result.labels[1].label.text, 'the garden' if name else ':garden')
            if before is not None:
                self.assertEqual(result.analysis.projection, before.projection)
                self.assertEqual(result.analysis.candidates, before.candidates)
                self.assertEqual(result.analysis.diagnostics, before.diagnostics)
            before = result.analysis


class TestReferenceDisplayIsolation(unittest.TestCase):
    def test_late_fatal_errors_prevent_general_and_controlled_display_selection(self):
        failures = (
            (MARKED + ' trailing prose.', StatementAnalysisError),
            ('[cat](missing:Cat){.entity}', MarkdownLinkError),
            ('# ' + MARKED, StatementAnalysisError),
            (MARKED + '\n\n<span>raw</span>', SentenceProjectionError),
        )
        for suffix, error in failures:
            catalog = labels()
            with self.subTest(suffix=suffix), patch.object(catalog, 'resolve', wraps=catalog.resolve) as choose:
                with self.assertRaises(error):
                    render('Notes about :felix\n\n' + BARE + '\n\n' + suffix, labels=catalog)
                choose.assert_not_called()

    def test_late_relation_ambiguity_prevents_general_display_selection(self):
        header = HEADER + '      ont:partOf: {phrases: [is in]}\n'
        catalog = labels()
        with patch.object(catalog, 'resolve', wraps=catalog.resolve) as choose:
            with self.assertRaisesRegex(StatementAnalysisError, 'ambiguous'):
                render('Notes about :felix\n\n' + BARE, metadata=header, labels=catalog)
            choose.assert_not_called()

    def test_raw_html_fallback_never_selects_general_labels(self):
        for html in ('<span>raw</span>', '<div>raw</div>', '<div markdown="1">\n:felix\n</div>'):
            catalog = labels()
            with self.subTest(html=html), patch.object(catalog, 'resolve', wraps=catalog.resolve) as choose:
                result = render('Notes about :felix\n\n' + BARE + '\n\n' + html, labels=catalog)
                choose.assert_not_called()
                self.assertEqual((result.reference_labels, result.labels, result.assertions), ((), (), ()))
                self.assertIn('Notes about :felix', result.html)
                self.assertEqual([item.code for item in result.diagnostics], ['raw_html'])

    def test_ordinary_documents_never_select_general_labels(self):
        parent = load_workspace(WORKSPACE, source='workspace.yaml')
        for header in (None, '', 'Title: Ordinary'):
            catalog = labels()
            with self.subTest(header=header), patch.object(catalog, 'resolve', wraps=catalog.resolve) as choose:
                result = render('Notes about :felix', metadata=header, workspace=parent, labels=catalog)
                choose.assert_not_called()
                self.assertEqual(result.html, '<p>Notes about :felix</p>')
                self.assertEqual(result.reference_labels, ())

    def test_whole_analysis_precedes_every_display_choice_in_one_conversion(self):
        from oxie_linked_data.analysis import _analyze_projection
        original = markdown.Markdown.convert
        calls = []
        inputs = []
        catalog = labels('Dr. Felix')
        resolve = catalog.resolve
        body = 'Notes about :felix\n\n' + BARE + '\n\n**:felix**'

        def analyze(*args):
            result = _analyze_projection(*args)
            calls.append('analyzed')
            return result

        def choose(*args):
            self.assertEqual(calls[0], 'analyzed')
            calls.append('label')
            return resolve(*args)

        def convert(converter, text):
            inputs.append(text)
            return original(converter, text)

        with patch('oxie_linked_data.rendering._analyze_projection', analyze):
            with patch.object(catalog, 'resolve', choose), patch.object(markdown.Markdown, 'convert', convert):
                result = render(body, labels=catalog)
        self.assertEqual(calls, ['analyzed', 'label', 'label', 'label', 'label'])
        self.assertEqual(inputs, [body])
        self.assertEqual(len(result.assertions), 1)

    def test_general_display_records_and_choices_are_frozen(self):
        result = render('Notes about :felix')
        for record, field in ((result, 'reference_labels'), (result.reference_labels[0], 'ordinal'),
                              (result.reference_labels[0].label, 'text')):
            with self.subTest(field=field), self.assertRaises(FrozenInstanceError):
                setattr(record, field, 'changed')

    def test_changed_catalogues_errors_and_fallback_do_not_leak_between_renders(self):
        body = 'Notes about :felix\n\n' + BARE
        first = render(body)
        render(body, labels=labels('Dr. Felix'))
        render(body + '\n\n<span>raw</span>')
        with self.assertRaises(StatementAnalysisError):
            render(body + '\n\n' + MARKED + ' extra.')
        actual = render(body)
        self.assertEqual((actual.html, actual.labels, actual.reference_labels, actual.assertions, actual.diagnostics),
                         (first.html, first.labels, first.reference_labels, first.assertions, first.diagnostics))


if __name__ == '__main__':
    unittest.main()
