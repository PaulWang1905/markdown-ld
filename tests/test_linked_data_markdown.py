'''Labelled-link prototype checks using Oxie's actual Markdown configuration.'''
import unittest
from html.parser import HTMLParser

import markdown

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from oxie_linked_data import NamespaceMap
from oxie_linked_data.python_markdown import MarkdownLinkError, render_link_mentions


BASE = 'https://example.org/entities.html#'
VOCAB = 'https://example.org/vocab#'
NAMESPACES = NamespaceMap({'': BASE, 'ont': VOCAB, 'my_ont': VOCAB})


def render(text, namespaces=NAMESPACES):
    return render_link_mentions(
        text, namespaces, source='garden.md', extensions=DEFAULT_MARKDOWN_EXTENSIONS,
        extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)


def ordinary(text):
    return markdown.Markdown(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                             extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS).convert(text)


class Anchors(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.hrefs = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.hrefs.append(dict(attrs).get('href'))


class TestMarkdownLinks(unittest.TestCase):
    def test_two_entity_links_produce_two_mentions_without_inventing_a_relation(self):
        result = render('There is a [cat](:felix) in the [garden](:garden).')
        self.assertEqual([item.iri for item in result.mentions], [BASE + 'felix', BASE + 'garden'])
        self.assertEqual([item.link_index for item in result.mentions], [1, 2])
        self.assertEqual(result.mentions[0].source, 'garden.md')
        self.assertEqual(Anchors(result.html).hrefs, [BASE + 'felix', BASE + 'garden'])
        self.assertEqual(result.diagnostics, ())
        self.assertNotIn('property=', result.html)

    def test_explicit_wording_emphasis_title_and_image_content_survive(self):
        source = '[**the cat**](:felix "A cat") and [![cat](cat.png)](:felix)'
        result = render(source)
        self.assertEqual(len(result.mentions), 2)
        self.assertEqual(result.html, ordinary(source).replace('href=":felix"',
                                                              f'href="{BASE}felix"'))

    def test_all_reference_link_forms_resolve_later_definitions(self):
        source = '[Felix][cat] and [Felix][] and [Felix].\n\n[cat]: :felix\n[Felix]: :felix'
        result = render(source)
        self.assertEqual([item.iri for item in result.mentions], [BASE + 'felix'] * 3)
        self.assertEqual([item.link_index for item in result.mentions], [1, 2, 3])
        self.assertEqual(render(source), result)

    def test_known_prefixes_and_escaped_or_entity_encoded_destinations(self):
        for destination in ('ont:Cat', r'ont\:Cat', 'ont&#58;Cat', 'my_ont:Cat'):
            with self.subTest(destination=destination):
                result = render(f'[cat]({destination})')
                self.assertEqual(result.mentions[0].iri, VOCAB + 'Cat')
                self.assertEqual(Anchors(result.html).hrefs, [VOCAB + 'Cat'])

    def test_absolute_urls_need_explicit_entity_marker(self):
        source = '[site](https://example.org/) and [Felix](https://example.org/#felix){.entity}'
        result = render(source)
        self.assertEqual([item.iri for item in result.mentions], ['https://example.org/#felix'])
        self.assertEqual(result.mentions[0].link_index, 2)
        self.assertEqual(result.html, ordinary(source))

    def test_html_destinations_preserve_iri_ampersands_exactly(self):
        for base in ('https://example.org/?x=1&name=', 'https://example.org/?x=&amp;#',
                     'https://example.org/?x=&copy;#'):
            with self.subTest(base=base):
                result = render('[cat](:felix)', NamespaceMap({'': base}))
                self.assertEqual(result.mentions[0].iri, base + 'felix')
                self.assertEqual(Anchors(result.html).hrefs, [base + 'felix'])
        result = render('[cat](https://example.org/?x=1&amp;y=2){.entity}')
        self.assertEqual(result.mentions[0].iri, 'https://example.org/?x=1&y=2')
        self.assertEqual(Anchors(result.html).hrefs, [result.mentions[0].iri])

    def test_ordinary_links_escapes_code_math_emoji_and_raw_html_match_baseline(self):
        cases = (
            '[site](https://example.org/) [mail](mailto:me@example.org) [phone](tel:123)',
            '[urn](urn:example:cat) [file](./notes/name:value) [part](#section:name)',
            r'\[cat](:felix)', '`[cat](:felix)`', '    [cat](:felix)',
            '```markdown\n[cat](:felix)\n```', '$[cat](:felix)$',
            '<a href=":felix">cat</a>', '<div>\n[cat](:felix)\n</div>',
            '![cat](:felix)', ':cat: :felix ont:Cat', r'\:felix ont\:Cat',
        )
        for source in cases:
            with self.subTest(source=source):
                result = render(source)
                self.assertEqual(result.html, ordinary(source))
                self.assertEqual(result.mentions, ())
                self.assertEqual(result.diagnostics, ())

    def test_markdown_links_inside_enabled_html_are_distinct_from_raw_anchors(self):
        source = '<div markdown="1">\n<a href=":felix">raw</a> and [cat](:felix)\n</div>'
        result = render(source)
        self.assertEqual(len(result.mentions), 1)
        self.assertEqual(Anchors(result.html).hrefs, [':felix', BASE + 'felix'])

    def test_nested_lists_headings_tables_quotes_and_footnotes_keep_occurrences(self):
        for source in ('# [cat](:felix)', '- first\n    - [cat](:felix)',
                       '> [cat](:felix)', '| Pet |\n| --- |\n| [cat](:felix) |',
                       'See note.[^1]\n\n[^1]: [cat](:felix)'):
            with self.subTest(source=source):
                self.assertEqual([item.iri for item in render(source).mentions], [BASE + 'felix'])

    def test_unknown_prefixes_warn_but_ordinary_marker_suppresses_diagnostic(self):
        for destination in ('typo:Cat', 'my_typo:Cat', 'zotero:select/items/123'):
            source = f'[cat]({destination})'
            with self.subTest(destination=destination):
                result = render(source)
                self.assertEqual(result.html, ordinary(source))
                self.assertEqual(result.mentions, ())
                self.assertEqual(result.diagnostics[0].destination, destination)
                self.assertEqual(result.diagnostics[0].source, 'garden.md')
                self.assertEqual(render(source + '{.ordinary}').diagnostics, ())

    def test_invalid_explicit_references_fail_with_document_and_link_ordinal(self):
        for source in ('[cat](typo:Cat){.entity}', '[cat](/relative){.entity}',
                       '[cat](mailto:me@example.org){.entity}', '[cat](:)',
                       '[cat](:cat/path)', '[cat](ont:Cat.txt)',
                       '[cat](https://example.org/%zz){.entity}'):
            with self.subTest(source=source):
                with self.assertRaises(MarkdownLinkError) as caught:
                    render('[ordinary](/page) ' + source)
                self.assertEqual(caught.exception.source, 'garden.md')
                self.assertEqual(caught.exception.link_index, 2)
        with self.assertRaises(MarkdownLinkError):
            render('[cat](:felix)', NamespaceMap())

    def test_semantic_href_overrides_fail_in_both_directions(self):
        for source in ('[cat](:felix){href="https://other.org/"}',
                       '[cat](https://example.org/){href=":felix"}',
                       '[cat](https://example.org/){.entity href="https://other.org/"}',
                       '[cat][id]{href=":garden"}\n\n[id]: :felix'):
            with self.subTest(source=source):
                with self.assertRaisesRegex(MarkdownLinkError, 'changed a semantic link'):
                    render(source)
        source = '[cat](:felix){href=":felix"}'
        self.assertEqual(render(source).mentions[0].iri, BASE + 'felix')

    def test_ordinary_marker_preserves_author_supplied_destination(self):
        for source in ('[cat](:felix){.ordinary}',
                       '[cat](:bad/path){.ordinary href="https://other.org/"}',
                       '[cat](https://example.org/){.ordinary href=":felix"}'):
            with self.subTest(source=source):
                result = render(source)
                self.assertEqual(result.html, ordinary(source))
                self.assertEqual(result.mentions, ())

    def test_class_assignment_cannot_erase_entity_or_ordinary_roles(self):
        for source in ('[cat](:felix){.ordinary class=citation}', '[cat](:felix){.ordinary class}',
                       '[cat](https://example.org/){.entity class=citation}',
                       '[cat](:felix){class=ordinary class=citation}'):
            with self.subTest(source=source):
                with self.assertRaisesRegex(MarkdownLinkError, 'overwrote link role markers'):
                    render(source)
        for source in ('[cat](:felix){.ordinary .citation}', '[cat](:felix){class=citation .ordinary}'):
            with self.subTest(source=source):
                result = render(source)
                self.assertEqual(result.html, ordinary(source))
                self.assertEqual(result.mentions, ())

    def test_class_attribute_names_on_links_must_be_lowercase(self):
        # attr_list stores CLASS= as its own attribute, which HTML reads as class.
        for source in ('[cat](:felix){CLASS=ordinary}', '[cat](:felix){Class="ordinary"}',
                       '[cat](https://example.org/){.entity CLASS=x}'):
            with self.subTest(source=source):
                with self.assertRaisesRegex(MarkdownLinkError, 'must be written in lowercase'):
                    render(source)

    def test_conflicting_roles_and_unimplemented_predicate_markers_fail(self):
        for markers in ('{.ordinary .entity}', '{.predicate}', '{.predicate .ordinary}'):
            with self.subTest(markers=markers):
                with self.assertRaises(MarkdownLinkError):
                    render('[is in](ont:locatedIn)' + markers)

    def test_fresh_converters_do_not_leak_references_or_namespace_context(self):
        self.assertEqual(len(render('[cat]\n\n[cat]: :felix').mentions), 1)
        self.assertEqual(render('[cat]').mentions, ())
        child = NAMESPACES.with_overrides({'': 'https://other.org/#'})
        self.assertEqual(render('[cat](:felix)', child).mentions[0].iri, 'https://other.org/#felix')
        self.assertEqual(render('[cat](:felix)').mentions[0].iri, BASE + 'felix')

    def test_minimal_profile_enables_explicit_attribute_markers(self):
        result = render_link_mentions('[cat](https://example.org/#cat){.entity}',
                                      NamespaceMap(), source='minimal.md')
        self.assertEqual(result.mentions[0].iri, 'https://example.org/#cat')


if __name__ == '__main__':
    unittest.main()
