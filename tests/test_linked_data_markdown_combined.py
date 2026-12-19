'''Mixed-reference acceptance tests using the unified conversion boundary.'''
import unittest
from unittest.mock import patch

import markdown

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from markdown_ld import LabelCandidate, LabelCatalog, LabelKind, NamespaceMap
from markdown_ld.python_markdown import (
    LinkDiagnostic, MarkdownLinkError, render_link_mentions, render_mentions,
)
from markdown_ld.python_markdown_bare import (
    BareDiagnostic, MarkdownBareError, render_bare_mentions,
)


BASE = 'https://example.org/#'
NAMESPACES = NamespaceMap({'': BASE})
LABELS = LabelCatalog([LabelCandidate(BASE + 'felix', 'Felix', 'en', LabelKind.PREFERRED,
                                     'workspace.yaml')])


def arguments():
    return dict(source='garden.md', extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)


def render(text, labels=LABELS):
    return render_mentions(text, NAMESPACES, labels=labels, language='en', **arguments())


class TestCombinedMarkdown(unittest.TestCase):
    def test_bare_and_labelled_forms_share_identity_and_preserve_local_wording(self):
        result = render(':felix and [the cat](:felix).')
        self.assertEqual(result.html,
                         '<p><span>Felix</span> and <a href="' + BASE + 'felix">the cat</a>.</p>')
        self.assertEqual([item.iri for item in result.mentions], [BASE + 'felix'] * 2)
        self.assertEqual([item.kind for item in result.mentions], ['bare', 'link'])
        self.assertEqual(result.mentions[0].label.sources, ('workspace.yaml',))
        self.assertIsNone(result.mentions[1].label)
        self.assertNotIn('property=', result.html)
        self.assertEqual(result.diagnostics, ())

    def test_ordinals_follow_semantic_occurrences_across_both_forms(self):
        source = '[ordinary](/page) **:felix** [garden](:garden) :felix [cat](:felix)'
        result = render(source)
        self.assertEqual([(item.ordinal, item.kind, item.spelling) for item in result.mentions],
                         [(1, 'bare', ':felix'), (2, 'link', ':garden'),
                          (3, 'bare', ':felix'), (4, 'link', ':felix')])
        self.assertTrue(all(item.source == 'garden.md' for item in result.mentions))

    def test_bare_text_inside_link_labels_never_creates_nested_mentions(self):
        result = render('[:felix](:garden) and [:felix](/page){.ordinary} and :felix')
        self.assertEqual([(item.kind, item.iri) for item in result.mentions],
                         [('link', BASE + 'garden'), ('bare', BASE + 'felix')])
        self.assertIn('>:felix</a>', result.html)
        self.assertNotIn('<a href="' + BASE + 'garden"><span>', result.html)

    def test_later_reference_definitions_and_missing_label_fallback(self):
        result = render(':felix and [the cat][id] and :garden.\n\n[id]: :felix', LabelCatalog())
        self.assertEqual([item.spelling for item in result.mentions], [':felix', ':felix', ':garden'])
        self.assertIn('<span>:felix</span>', result.html)
        self.assertIn('>the cat</a>', result.html)
        self.assertIn('<span>:garden</span>', result.html)

    def test_generated_label_markup_is_not_processed_as_authored_source(self):
        text = '[fake](:garden) <b>Felix</b> :garden &amp;'
        labels = LabelCatalog([LabelCandidate(BASE + 'felix', text, 'en', LabelKind.PREFERRED, 'x')])
        result = render(':felix [the cat](:felix)', labels)
        self.assertEqual(len(result.mentions), 2)
        self.assertTrue(all(item.iri == BASE + 'felix' for item in result.mentions))
        self.assertIn('&lt;b&gt;Felix&lt;/b&gt;', result.html)
        self.assertIn('&amp;amp;', result.html)
        self.assertEqual(result.diagnostics, ())

    def test_escapes_code_math_images_and_attributes_remain_protected(self):
        source = (r'\:felix `:felix [cat](:felix)` $:felix$ ![:felix](cat.png) '
                  '[ordinary](/page){title=":felix"} :cat:\n\n'
                  ':felix and [cat](:felix)')
        result = render(source)
        self.assertEqual([item.kind for item in result.mentions], ['bare', 'link'])
        self.assertEqual(result.diagnostics, ())
        self.assertIn('<code>:felix [cat](:felix)</code>', result.html)
        self.assertIn('title=":felix"', result.html)

    def test_both_diagnostic_types_are_preserved_without_duplicates(self):
        result = render('Read unknown:Cat and [cat](unknown:Cat) and :felix.')
        self.assertEqual(len(result.diagnostics), 2)
        self.assertEqual(sum(isinstance(item, LinkDiagnostic) for item in result.diagnostics), 1)
        self.assertEqual(sum(isinstance(item, BareDiagnostic) for item in result.diagnostics), 1)
        self.assertEqual([item.spelling for item in result.mentions], [':felix'])

    def test_inline_html_paragraph_keeps_labelled_links_and_literal_bare_references(self):
        source = ':felix [cat](:felix) [typo](unknown:Cat)\n\n<span> :garden </span> [garden](:garden)'
        result = render(source)
        self.assertEqual([(item.ordinal, item.kind, item.spelling) for item in result.mentions],
                         [(1, 'bare', ':felix'), (2, 'link', ':felix'), (3, 'link', ':garden')])
        self.assertIn('<p><span>Felix</span> <a href', result.html)
        self.assertIn('<span> :garden </span> <a href="' + BASE + 'garden">garden</a>', result.html)
        self.assertEqual([item.code for item in result.diagnostics if hasattr(item, 'code')], ['raw_html'])

    def test_html_fallback_cannot_hide_invalid_destinations_or_predicate_markers(self):
        for link in ('[cat](:felix){href="https://other.org/"}',
                     '[cat](missing:Cat){.entity}', '[is in](:locatedIn){.predicate}'):
            with self.subTest(link=link):
                with self.assertRaises(MarkdownLinkError):
                    render('<span>raw</span> ' + link)

    def test_bare_namespace_errors_stay_inside_a_raw_html_paragraph(self):
        for convert in (render_mentions, render_bare_mentions):
            with self.subTest(convert=convert.__name__):
                result = convert('<span>raw</span> :felix', NamespaceMap(), **arguments())
                self.assertEqual(result.mentions, ())
                self.assertEqual([item.code for item in result.diagnostics], ['raw_html'])
                for source in (':felix', ':felix\n\n<span>raw</span>', '<span>raw</span>\n\n:felix'):
                    with self.assertRaises(MarkdownBareError):
                        convert(source, NamespaceMap(), **arguments())

    def test_single_form_documents_agree_with_existing_entry_points(self):
        text = '**:felix** and :garden.'
        self.assertEqual(render(text).html, render_bare_mentions(
            text, NAMESPACES, labels=LABELS, language='en', **arguments()).html)
        text = '[**the cat**](:felix) and [garden](:garden).'
        self.assertEqual(render(text).html, render_link_mentions(text, NAMESPACES, **arguments()).html)

    def test_conversion_uses_the_source_once_even_with_raw_html(self):
        original_convert = markdown.Markdown.convert
        for source in (':felix [cat](:felix)', ':felix <span>raw</span> [cat](:felix)'):
            inputs = []

            def record(converter, text):
                inputs.append(text)
                return original_convert(converter, text)

            with self.subTest(source=source):
                with patch.object(markdown.Markdown, 'convert', record):
                    render(source)
                self.assertEqual(inputs, [source])

    def test_fallback_accepts_one_shot_extension_iterables(self):
        source = '<span>raw</span> :felix [cat](:felix)'
        args = arguments()
        args['extensions'] = iter(DEFAULT_MARKDOWN_EXTENSIONS)
        result = render_mentions(source, NAMESPACES, labels=LABELS, language='en', **args)
        self.assertEqual(result, render(source))

    def test_repeated_conversions_do_not_leak_fallback_or_reference_state(self):
        source = ':felix and [cat](:felix).'
        expected = render(source)
        render('<span>raw</span> :felix')
        render('[cat][id]\n\n[id]: :garden')
        self.assertEqual(render(source), expected)
        self.assertEqual(render('[cat][id]').mentions, ())


if __name__ == '__main__':
    unittest.main()
