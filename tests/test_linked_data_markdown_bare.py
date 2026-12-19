'''Bare-reference rendering under Oxie's configured Markdown dialect.'''
import unittest
from html.parser import HTMLParser

import markdown

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from markdown_ld import LabelCandidate, LabelCatalog, LabelKind, NamespaceMap
from markdown_ld.python_markdown_bare import MarkdownBareError, render_bare_mentions


BASE = 'https://example.org/#'
NAMESPACES = NamespaceMap({'': BASE, 'ont': 'https://example.org/vocab#'})


def label(text='Felix', language='en', kind=LabelKind.PREFERRED, source='later.md'):
    return LabelCandidate(BASE + 'felix', text, language, kind, source)


def render(text, labels=None, namespaces=NAMESPACES, **kwargs):
    return render_bare_mentions(
        text, namespaces, source='garden.md', labels=labels, language=kwargs.pop('language', 'en'),
        extensions=DEFAULT_MARKDOWN_EXTENSIONS,
        extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS, **kwargs)


def ordinary(text):
    return markdown.Markdown(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                             extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS).convert(text)


class VisibleText(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.parts = []
        self.feed(html)

    def handle_data(self, data):
        self.parts.append(data)


class TestBareMarkdown(unittest.TestCase):
    def test_shared_labels_render_prose_with_missing_name_fallback_and_no_assertion(self):
        result = render(':felix is in :garden.', LabelCatalog([label()]))
        self.assertEqual(''.join(VisibleText(result.html).parts), 'Felix is in :garden.')
        self.assertEqual([item.iri for item in result.mentions], [BASE + 'felix', BASE + 'garden'])
        self.assertEqual(result.mentions[0].label.sources, ('later.md',))
        self.assertEqual(result.diagnostics, ())
        self.assertNotIn('property=', result.html)
        self.assertNotIn('<a ', result.html)

    def test_emphasis_and_internal_underscores_preserve_identifiers(self):
        result = render('**:felix** and _:felix_ and :_cat_ and :cat_one_two.', LabelCatalog([label()]))
        self.assertEqual([item.spelling for item in result.mentions],
                         [':felix', ':felix', ':_cat_', ':cat_one_two'])
        self.assertIn('<strong><span>Felix</span></strong>', result.html)
        self.assertIn('<em><span>Felix</span></em>', result.html)

    def test_collection_uses_tree_order_instead_of_processor_execution_order(self):
        result = render('**:felix** :garden :felix')
        self.assertEqual([(item.ordinal, item.spelling) for item in result.mentions],
                         [(1, ':felix'), (2, ':garden'), (3, ':felix')])
        self.assertTrue(all(item.source == 'garden.md' for item in result.mentions))
        self.assertEqual(render('**:felix** :garden :felix'), result)

    def test_escapes_remain_literal_with_no_mentions(self):
        for source in (r'\:felix', r'ont\:Cat', r'\\:felix', r':cat\_name', r':cat\-name'):
            with self.subTest(source=source):
                result = render(source)
                self.assertEqual(result.html, ordinary(source))
                self.assertEqual(result.mentions, ())
                self.assertEqual(result.diagnostics, ())

    def test_code_math_links_images_and_attribute_values_are_protected(self):
        sources = (
            '` :felix `', '    :felix', '```markdown\n:felix\n```', '$:felix$',
            r'\(:felix\)', '[ :felix ](:garden " :garden ")',
            '![ :felix ](:garden)', '[ :felix ][id]\n\n[id]: :garden',
            '[Felix](/page){title=":felix"}',
            'Plain text\n{: title=":felix"}',
        )
        for source in sources:
            with self.subTest(source=source):
                result = render(source, LabelCatalog([label()]))
                self.assertEqual(result.mentions, ())
                self.assertEqual(result.html, ordinary(source))

    def test_attribute_protection_ends_at_its_own_closing_brace(self):
        for source in ('[Felix](/page){title="x}:felix"}', '[Felix](/page){title="x :felix}'):
            with self.subTest(source=source):
                result = render(source, LabelCatalog([label()]))
                self.assertEqual(result.mentions, ())
                self.assertEqual(result.html, ordinary(source))
        result = render('[a](/a){.c} :felix then :garden [b](/b){.d} :felix.')
        self.assertEqual([item.spelling for item in result.mentions], [':felix', ':garden', ':felix'])

    def test_literal_urls_cannot_supply_embedded_references(self):
        for url in ('https://example.org/?x=(ont:Cat)',
                    'https://example.org/?a=&amp;x=(ont:Cat)', 'mailto:person@example.org',
                    'urn:thing:part', 'https://example.org/:felix'):
            with self.subTest(url=url):
                result = render('Visit ' + url + ' then :felix.')
                self.assertEqual([item.spelling for item in result.mentions], [':felix'])
                self.assertEqual(result.diagnostics, ())

    def test_emoji_and_entities_keep_their_parser_behavior(self):
        result = render(':cat: :felix &amp; :garden')
        self.assertEqual([item.spelling for item in result.mentions], [':felix', ':garden'])
        self.assertIn('class="emojione"', result.html)
        self.assertIn('&amp;', result.html)
        self.assertEqual(render(':cat:').html, ordinary(':cat:'))

    def test_malformed_or_larger_tokens_are_not_partially_rewritten(self):
        for source in ('/:felix', ':felix/path', ':felix.txt', ':felix:cat', ':felix...', ':felix%20cat'):
            with self.subTest(source=source):
                result = render('Example ' + source)
                self.assertEqual(result.mentions, ())
                self.assertEqual(result.html, ordinary('Example ' + source))

    def test_labels_are_literal_text_and_cannot_inject_markup_or_new_mentions(self):
        text = '**Felix** :garden <img src=x> &amp; `code` :cat:'
        result = render(':felix', LabelCatalog([label(text)]))
        self.assertEqual(''.join(VisibleText(result.html).parts), text)
        self.assertEqual(len(result.mentions), 1)
        self.assertNotIn('<img', result.html)
        self.assertNotIn('<strong>', result.html)

    def test_language_selection_and_ambiguous_labels_use_existing_catalogue_policy(self):
        catalog = LabelCatalog([label(), label('Félix', language='fr')])
        self.assertEqual(render(':felix', catalog, language='fr').mentions[0].label.text, 'Félix')
        ambiguous = LabelCatalog([label('Felix', kind=LabelKind.TITLE, source='a.md'),
                                  label('the cat', kind=LabelKind.TITLE, source='b.md')])
        result = render(':felix', ambiguous)
        self.assertEqual(result.mentions[0].label.text, ':felix')
        self.assertTrue(result.mentions[0].label.ambiguous)
        self.assertEqual(result.diagnostics[0].code, 'ambiguous_label')

    def test_unknown_prefixes_stay_literal_and_missing_default_namespace_fails(self):
        source = 'See unknown:Cat and unknown:Cat.'
        result = render(source)
        self.assertEqual(result.html, ordinary(source))
        self.assertEqual(result.mentions, ())
        self.assertEqual(len(result.diagnostics), 1)
        self.assertEqual(result.diagnostics[0].code, 'unknown_prefix')
        with self.assertRaises(MarkdownBareError) as caught:
            render(':felix', namespaces=NamespaceMap())
        self.assertEqual(caught.exception.source, 'garden.md')
        self.assertEqual(caught.exception.spelling, ':felix')

    def test_inline_raw_html_keeps_only_its_own_paragraph_literal(self):
        for source in ('<span> :felix </span> :garden', '<span>**:felix**</span>',
                       '<span title="<x>"> :felix </span>'):
            with self.subTest(source=source):
                result = render(source, LabelCatalog([label()]))
                self.assertEqual(result.html, ordinary(source))
                self.assertEqual(result.mentions, ())
                self.assertEqual({item.code for item in result.diagnostics}, {'raw_html'})
        result = render(':felix\n\n<a href=":garden">raw</a>', LabelCatalog([label()]))
        self.assertEqual(result.html, '<p><span>Felix</span></p>\n<p><a href=":garden">raw</a></p>')
        self.assertEqual([item.spelling for item in result.mentions], [':felix'])
        self.assertEqual(result.diagnostics, ())

    def test_opaque_html_blocks_are_protected_and_markdown_enabled_html_is_eligible(self):
        source = '<div>\n:felix\n</div>\n\nOutside :garden'
        self.assertEqual([item.spelling for item in render(source).mentions], [':garden'])
        source = '<div markdown="1">\n:felix\n</div>'
        self.assertEqual([item.spelling for item in render(source).mentions], [':felix'])

    def test_nested_containers_soft_wraps_unicode_and_repeated_text(self):
        source = '# :felix\n\n- outer\n    - :猫\n\n> :felix\n\n| Pet |\n| --- |\n| :felix |'
        result = render(source)
        self.assertEqual([item.spelling for item in result.mentions],
                         [':felix', ':猫', ':felix', ':felix'])
        self.assertEqual(len(render(':felix\r\n:felix').mentions), 2)

    def test_new_catalogues_and_namespaces_do_not_leak_into_other_conversions(self):
        first = render(':felix', LabelCatalog([label()]))
        changed = render(':felix', LabelCatalog([label('New name')]))
        self.assertEqual(first.mentions[0].label.text, 'Felix')
        self.assertEqual(changed.mentions[0].label.text, 'New name')
        self.assertEqual(render(':felix').mentions[0].label.text, ':felix')
        child = NAMESPACES.with_overrides({'': 'https://other.example/#'})
        self.assertEqual(render(':felix', namespaces=child).mentions[0].iri,
                         'https://other.example/#felix')

    def test_minimal_profile_supports_colon_escapes_without_changing_other_converters(self):
        source = r'\:felix ont\:Cat'
        baseline = markdown.Markdown().convert(source)
        result = render_bare_mentions(source, NAMESPACES, source='minimal.md')
        self.assertEqual(result.html, '<p>:felix ont:Cat</p>')
        self.assertEqual(result.mentions, ())
        self.assertEqual(markdown.Markdown().convert(source), baseline)


if __name__ == '__main__':
    unittest.main()
