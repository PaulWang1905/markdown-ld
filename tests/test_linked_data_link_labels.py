'''Acceptance, exclusion, compatibility, and cross-document checks for authored names.'''
import itertools
import unittest
from dataclasses import FrozenInstanceError
from html.parser import HTMLParser
from unittest.mock import patch

import markdown
from markdown.extensions import Extension
from markdown.inlinepatterns import HtmlInlineProcessor
from markdown.extensions.md_in_html import MarkdownInHtmlProcessor

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from markdown_ld import LabelCandidate, LabelCatalog, LabelKind, NamespaceMap
from markdown_ld.collection import collect_labels
from markdown_ld.metadata import load_document_metadata
from markdown_ld.python_markdown import LinkDiagnostic, MarkdownLinkError, render_mentions
from markdown_ld.python_markdown_labels import collect_link_labels
from markdown_ld.workspace import load_workspace


BASE = 'https://example.org/#'
NAMESPACES = NamespaceMap({'': BASE, 'animal': BASE, 'ont': 'https://example.org/vocab#'})
PROFILES = {
    'minimal': {},
    'oxie': dict(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                 extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS),
}


def learn(text, *, profile='oxie', source='names.md', language='en', namespaces=NAMESPACES):
    return collect_link_labels(text, namespaces, source=source, language=language,
                               **PROFILES[profile])


class VisibleText(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.parts = []
        self.feed(html)

    def handle_data(self, data):
        self.parts.append(data)


# Each fixture becomes a named test, checked under both supported profiles.
ACCEPTED = (
    ('plain_inline', '[Felix](:felix)', 'Felix'),
    ('word_spacing', '[  Felix   the cat  ](:felix)', 'Felix the cat'),
    ('soft_line_break', '[Felix\nthe cat](:felix)', 'Felix the cat'),
    ('tab_spacing', '[Felix\tthe cat](:felix)', 'Felix the cat'),
    ('emphasis', '[*Felix*](:felix)', 'Felix'),
    ('strong', '[**Felix**](:felix)', 'Felix'),
    ('nested_emphasis', '[**the *cat***](:felix)', 'the cat'),
    ('emphasis_tails', '[The *cat* named **Felix**!](:felix)', 'The cat named Felix!'),
    ('underscores', '[__Felix__ the _cat_](:felix)', 'Felix the cat'),
    ('literal_ampersand', '[Felix & friends](:felix)', 'Felix & friends'),
    ('named_entity', '[Felix &amp; friends](:felix)', 'Felix & friends'),
    ('decimal_entity', '[F&#233;lix](:felix)', 'Félix'),
    ('hex_entity', '[F&#xE9;lix](:felix)', 'Félix'),
    ('nonbreaking_space', '[Felix&nbsp;cat](:felix)', 'Felix cat'),
    ('double_encoded_entity', '[&amp;amp;](:felix)', '&amp;'),
    ('unknown_entity_literal', '[&nosuchentity;](:felix)', '&nosuchentity;'),
    ('multi_character_entity', '[&NotEqualTilde;](:felix)', '\u2242\u0338'),
    ('entity_inside_emphasis', '[**F&#233;lix** &amp; *cat*](:felix)', 'Félix & cat'),
    ('entity_line_break', '[Felix&#10;cat](:felix)', 'Felix cat'),
    ('encoded_html_text', '[&lt;b&gt;Felix&lt;/b&gt;](:felix)', '<b>Felix</b>'),
    ('escaped_markdown', r'[\*Felix\*](:felix)', '*Felix*'),
    ('escaped_brackets', r'[\[Felix\]](:felix)', '[Felix]'),
    ('unicode_label', '[猫 Félix 🐈](:felix)', '猫 Félix 🐈'),
    ('decomposed_unicode', '[Fe\u0301lix](:felix)', 'Fe\u0301lix'),
    ('authored_identifier_label', '[:garden](:felix)', ':garden'),
    ('quoted_link_title', '[Felix](:felix "Not the label")', 'Felix'),
    ('attribute_title', '[Felix](:felix){title="Not the label"}', 'Felix'),
    ('reference_definition_later', '[Felix][cat]\n\n[cat]: :felix', 'Felix'),
    ('reference_definition_earlier', '[cat]: :felix\n\n[Felix][cat]', 'Felix'),
    ('collapsed_reference', '[Felix][]\n\n[Felix]: :felix', 'Felix'),
    ('shortcut_reference', '[Felix]\n\n[Felix]: :felix', 'Felix'),
    ('explicit_absolute_iri', '[Felix](https://example.org/#felix){.entity}', 'Felix'),
    ('prefix_alias', '[Felix](animal:felix)', 'Felix'),
    ('escaped_destination', r'[Felix](animal\:felix)', 'Felix'),
    ('encoded_destination', '[Felix](animal&#58;felix)', 'Felix'),
    ('heading', '# [Felix](:felix)', 'Felix'),
    ('unordered_list', '- [Felix](:felix)', 'Felix'),
    ('ordered_list', '1. [Felix](:felix)', 'Felix'),
    ('nested_list', '- First\n    - [Felix](:felix)', 'Felix'),
)

EXCLUDED = (
    ('bare_identifier', ':felix'),
    ('ordinary_word', 'Felix'),
    ('ordinary_https_link', '[Felix](https://example.org/#felix)'),
    ('ordinary_relative_link', '[Felix](/cats/felix)'),
    ('ordinary_mailto_link', '[Felix](mailto:felix@example.org)'),
    ('ordinary_urn_link', '[Felix](urn:example:felix)'),
    ('ordinary_marker', '[Felix](:felix){.ordinary}'),
    ('unknown_prefix', '[Felix](unknown:felix)'),
    ('escaped_link', r'\[Felix](:felix)'),
    ('empty_label', '[](:felix)'),
    ('whitespace_label', '[   ](:felix)'),
    ('entity_whitespace_label', '[&nbsp;](:felix)'),
    ('image_destination', '![Felix](:felix)'),
    ('linked_image', '[![Felix](cat.png)](:felix)'),
    ('mixed_linked_image', '[Felix ![cat](cat.png)](:felix)'),
    ('inline_code', '`[Felix](:felix)`'),
    ('indented_code', '    [Felix](:felix)'),
    ('code_in_label', '[`Felix`](:felix)'),
    ('mixed_code_label', '[The `cat` Felix](:felix)'),
    ('hard_line_break', '[Felix  \nthe cat](:felix)'),
    ('blockquote', '> [Felix](:felix)'),
    ('nested_blockquote', '> > [Felix](:felix)'),
    ('quoted_list', '> - [Felix](:felix)'),
    ('list_with_quote', '- Entry\n\n    > [Felix](:felix)'),
    ('raw_anchor', '<a href=":felix">Felix</a>'),
    ('opaque_html_block', '<div>\n[Felix](:felix)\n</div>'),
)

INVALID = (
    ('unknown_explicit_prefix', '[Felix](unknown:felix){.entity}'),
    ('explicit_relative_iri', '[Felix](/cat){.entity}'),
    ('explicit_mailto', '[Felix](mailto:cat@example.org){.entity}'),
    ('empty_local_name', '[Felix](:)'),
    ('path_in_local_name', '[Felix](:cat/path)'),
    ('invalid_percent_escape', '[Felix](https://example.org/%zz){.entity}'),
    ('conflicting_roles', '[Felix](:felix){.ordinary .entity}'),
    ('predicate_marker', '[is in](ont:locatedIn){.predicate}'),
    ('ordinary_predicate', '[is in](ont:locatedIn){.ordinary .predicate}'),
    ('href_override', '[Felix](:felix){href=":garden"}'),
    ('reference_href_override', '[Felix][cat]{href=":garden"}\n\n[cat]: :felix'),
    ('ordinary_to_semantic_override', '[Felix](/cat){href=":felix"}'),
)


class TestAcceptedLinkLabels(unittest.TestCase):
    pass


class TestExcludedLinkLabels(unittest.TestCase):
    pass


class TestInvalidLinkLabels(unittest.TestCase):
    pass


def accepted_test(text, expected):
    def test(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                result = learn(text, profile=profile)
                self.assertEqual(len(result.labels), 1)
                self.assertEqual(result.labels[0].text, expected)
                self.assertEqual(result.labels[0].iri, BASE + 'felix')
                self.assertEqual(result.labels[0].language, 'en')
                self.assertEqual(result.labels[0].kind, LabelKind.OCCURRENCE)
                self.assertEqual(result.diagnostics, ())
    return test


def excluded_test(text):
    def test(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                self.assertEqual(learn(text, profile=profile).labels, ())
    return test


def invalid_test(text):
    def test(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                with self.assertRaises(MarkdownLinkError) as caught:
                    learn('[Ordinary](/page) ' + text, profile=profile)
                self.assertEqual(caught.exception.source, 'names.md')
                self.assertEqual(caught.exception.link_index, 2)
    return test


for name, text, expected in ACCEPTED:
    setattr(TestAcceptedLinkLabels, 'test_' + name, accepted_test(text, expected))
for name, text in EXCLUDED:
    setattr(TestExcludedLinkLabels, 'test_' + name, excluded_test(text))
for name, text in INVALID:
    setattr(TestInvalidLinkLabels, 'test_' + name, invalid_test(text))


class TestLinkLabelBoundaries(unittest.TestCase):
    def test_oxie_extensions_exclude_rich_labels_and_protected_code_or_math(self):
        cases = ('[~~Felix~~](:felix)', '[:cat:](:felix)', '[$x$](:felix)',
                 '$[Felix](:felix)$', '$$\n[Felix](:felix)\n$$',
                 '```markdown\n[Felix](:felix)\n```',
                 '~~~turtle\n[Felix](:felix)\n~~~',
                 '[HTML](:felix)\n\n*[HTML]: Hypertext',
                 '[Felix[^1]](:felix)\n\n[^1]: Note')
        for text in cases:
            with self.subTest(text=text):
                self.assertEqual(learn(text).labels, ())

    def test_tables_definition_lists_and_footnote_bodies_allow_plain_wording(self):
        cases = ('| Pet |\n| --- |\n| [Felix](:felix) |',
                 'Pet\n: [Felix](:felix)', 'See note.[^1]\n\n[^1]: [Felix](:felix)')
        for text in cases:
            with self.subTest(text=text):
                self.assertEqual([label.text for label in learn(text).labels], ['Felix'])

    def test_excluded_link_does_not_hide_later_eligible_link(self):
        for text in ('> [Quotation](:felix)', '[`Code`](:felix)',
                     '[![Image](cat.png)](:felix)', '    [Code](:felix)',
                     '```\n[Code](:felix)\n```', '<div>\n[Raw](:felix)\n</div>'):
            with self.subTest(text=text):
                result = learn(text + '\n\n[Felix](:felix)')
                self.assertEqual([label.text for label in result.labels], ['Felix'])

    def test_inline_html_disables_learning_only_in_its_paragraph(self):
        for html in ('<span>raw</span>', 'Text <!-- comment -->', 'Text <script>var a = 1;</script>'):
            with self.subTest(html=html):
                result = learn(html + ' [Felix](:felix)')
                self.assertEqual(result.labels, ())
                self.assertEqual([item.code for item in result.diagnostics], ['raw_html'])
                for text in (html + '\n\n[Felix](:felix)', '[Felix](:felix)\n\n' + html):
                    result = learn(text)
                    self.assertEqual([item.text for item in result.labels], ['Felix'])
                    self.assertEqual(result.diagnostics, ())
        result = learn('[<b>Felix</b>](:felix)')
        self.assertEqual(result.labels, ())
        self.assertEqual([item.code for item in result.diagnostics], ['raw_html'])

    def test_markdown_enabled_html_supplies_no_names_even_for_paragraph_tags(self):
        for tag in ('div', 'p', 'section', 'blockquote'):
            for mode in ('1', 'span', 'block'):
                text = f'<{tag} markdown="{mode}">\n[Felix](:felix)\n</{tag}>'
                with self.subTest(tag=tag, mode=mode):
                    result = learn(text + '\n\n[Outside](:felix)')
                    self.assertEqual([item.text for item in result.labels], ['Outside'])
                    self.assertEqual([item.code for item in result.diagnostics], ['raw_html'])

    def test_html_fallback_retains_link_diagnostics_and_explicit_errors(self):
        result = learn('<span>raw</span> [Unknown](unknown:cat) [Felix](:felix)')
        self.assertEqual(result.labels, ())
        self.assertIsInstance(result.diagnostics[0], LinkDiagnostic)
        self.assertEqual(result.diagnostics[0].destination, 'unknown:cat')
        self.assertEqual(result.diagnostics[1].code, 'raw_html')
        for _, invalid in INVALID:
            with self.subTest(invalid=invalid):
                with self.assertRaises(MarkdownLinkError):
                    learn('<span>raw</span> ' + invalid)

    def test_ordinals_count_all_parsed_anchors_and_keep_repeated_occurrences(self):
        result = learn('[Normal](/page) [Felix](:felix) [Other](:felix){.ordinary} '
                       '[Felix](:felix)')
        self.assertEqual([item.source for item in result.labels],
                         ['names.md:link:2', 'names.md:link:4'])
        self.assertEqual([item.text for item in result.labels], ['Felix', 'Felix'])

    def test_namespaces_and_absolute_iris_keep_exact_identity(self):
        for base in (BASE, 'https://other.example/#', 'https://example.org/?x=&amp;#',
                     'https://example.org/猫#'):
            with self.subTest(base=base):
                result = learn('[Felix](:felix)', namespaces=NamespaceMap({'': base}))
                self.assertEqual(result.labels[0].iri, base + 'felix')
        result = learn('[Felix](https://example.org/?x=1&amp;y=2){.entity}')
        self.assertEqual(result.labels[0].iri, 'https://example.org/?x=1&y=2')

    def test_missing_namespace_is_an_error_and_does_not_infer_an_id_from_text(self):
        with self.assertRaises(MarkdownLinkError):
            learn('[Felix](:felix)', namespaces=NamespaceMap())

    def test_effective_language_is_explicit_or_und_without_text_detection(self):
        for language, expected in ((None, 'und'), ('EN', 'en'), ('fr', 'fr'), ('en-GB', 'en-gb')):
            with self.subTest(language=language):
                result = learn('[猫](:felix)', language=language)
                self.assertEqual(result.labels[0].language, expected)

    def test_converter_and_entity_state_do_not_leak_between_calls(self):
        self.assertEqual(learn('[Felix]\n\n[Felix]: :felix').labels[0].text, 'Felix')
        self.assertEqual(learn('[Felix]').labels, ())
        self.assertEqual(learn('<span>raw</span> [Felix](:felix)').labels, ())
        self.assertEqual(learn('[&amp;](:felix)').labels[0].text, '&')
        self.assertEqual(learn('[&#233;](:felix)').labels[0].text, 'é')
        self.assertEqual(learn('[Felix](:felix)').labels[0].text, 'Felix')

    def test_one_shot_extension_iterables_work(self):
        result = collect_link_labels('[**Felix**](:felix)', NAMESPACES, source='doc',
                                     extensions=iter(DEFAULT_MARKDOWN_EXTENSIONS),
                                     extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
        self.assertEqual(result.labels[0].text, 'Felix')

    def test_learning_converts_original_source_once_and_never_reparses_generated_html(self):
        source = '[**Felix**](:felix) :garden'
        seen = []
        original = markdown.Markdown.convert

        def convert(converter, text):
            seen.append(text)
            return original(converter, text)

        with patch.object(markdown.Markdown, 'convert', convert):
            result = learn(source)
        self.assertEqual(seen, [source])
        self.assertEqual([label.text for label in result.labels], ['Felix'])

    def test_learning_does_not_change_ordinary_markdown_output_or_parser_globals(self):
        for source in ('[Felix](:felix)', '[&amp;](:felix)', '<span>raw</span>',
                       '[Felix][cat]\n\n[cat]: :felix', '`[Felix](:felix)`'):
            with self.subTest(source=source):
                baseline = markdown.Markdown(**PROFILES['oxie']).convert(source)
                learn(source)
                self.assertEqual(markdown.Markdown(**PROFILES['oxie']).convert(source), baseline)

    def test_result_records_are_immutable(self):
        result = learn('[Felix](:felix)')
        with self.assertRaises(FrozenInstanceError):
            result.labels = ()
        with self.assertRaises(FrozenInstanceError):
            result.labels[0].text = 'Other'

    def test_invalid_call_arguments_fail(self):
        for text in (None, b'[Felix](:felix)', 1):
            with self.subTest(text=text), self.assertRaises(TypeError):
                learn(text)
        with self.assertRaises(TypeError):
            learn('[Felix](:felix)', namespaces={})
        for source in ('', ' ', None):
            with self.subTest(source=source), self.assertRaises(ValueError):
                learn('[Felix](:felix)', source=source)
        for language in ('', ' ', 1, False):
            with self.subTest(language=language), self.assertRaises(ValueError):
                learn('[Felix](:felix)', language=language)

    def test_unrecognized_inline_processors_fail_instead_of_guessing(self):
        class CustomHtml(HtmlInlineProcessor):
            pass

        class ChangeProcessor(Extension):
            def __init__(self, name):
                self.name = name
                super().__init__()

            def extendMarkdown(self, md):
                md.inlinePatterns.register(CustomHtml(md.inlinePatterns[self.name].pattern, md),
                                           self.name, 90 if self.name == 'html' else 80)

        for name in ('html', 'entity'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'unsupported Markdown'):
                collect_link_labels('[Felix](:felix)', NAMESPACES, source='doc',
                                     extensions=[ChangeProcessor(name)])

    def test_unrecognized_html_block_processor_fails(self):
        class CustomBlock(MarkdownInHtmlProcessor):
            pass

        class ChangeBlock(Extension):
            def extendMarkdown(self, md):
                md.parser.blockprocessors.register(CustomBlock(md.parser), 'markdown_block', 105)

        with self.assertRaisesRegex(ValueError, 'unsupported Markdown HTML block'):
            collect_link_labels('[Felix](:felix)', NAMESPACES, source='doc',
                                 extensions=['md_in_html', ChangeBlock()])

    def test_unresolved_extension_placeholders_cannot_become_label_text(self):
        from markdown.treeprocessors import Treeprocessor

        class DeferredText(Treeprocessor):
            def run(self, root):
                for node in root.iter('a'):
                    node.text = '\x02extension-data\x03'

        class DeferredExtension(Extension):
            def extendMarkdown(self, md):
                md.treeprocessors.register(DeferredText(md), 'deferred_text', 0)

        result = collect_link_labels('[Felix](:felix)', NAMESPACES, source='doc',
                                     extensions=[DeferredExtension()])
        self.assertEqual(result.labels, ())


class TestLinkLabelCollectionIntegration(unittest.TestCase):
    def setUp(self):
        self.workspace = load_workspace('''version: 1
language: en
prefixes: {"": "https://example.org/#"}
''', source='workspace.yaml')
        self.early = load_document_metadata('LinkedData: {version: 1}', source='early.md',
                                            workspace=self.workspace)
        self.later = load_document_metadata('LinkedData: {version: 1}', source='later.md',
                                            workspace=self.workspace)

    def render(self, labels, text=':felix'):
        catalog = collect_labels([self.early, self.later], workspace=self.workspace,
                                  occurrence_labels=labels)
        return render_mentions(text, self.early.namespaces, source='early.md', labels=catalog,
                               language=self.early.language,
                               workspace_language=self.early.workspace_language, **PROFILES['oxie'])

    def test_later_link_names_earlier_reference_without_inventing_a_relation(self):
        learned = learn('There is a [Felix](:felix) here.', source='later.md')
        result = self.render(learned.labels, ':felix is in :garden.')
        self.assertEqual(result.html, '<p><span>Felix</span> is in <span>:garden</span>.</p>')
        self.assertEqual(result.mentions[0].label.sources, ('later.md:link:1',))
        self.assertNotIn('property=', result.html)

    def test_shared_name_does_not_replace_explicit_local_wording(self):
        result = self.render(learn('[Felix](:felix)').labels, '[the cat](:felix) and :felix')
        self.assertIn('>the cat</a> and <span>Felix</span>', result.html)

    def test_minimal_profile_colon_escapes_agree_between_learning_and_rendering(self):
        source = r'[Felix](animal\:felix)'
        learned = learn(source, profile='minimal')
        catalog = collect_labels(occurrence_labels=learned.labels)
        result = render_mentions(source + ' and :felix', NAMESPACES, source='doc',
                                 labels=catalog, language='en')
        self.assertEqual(result.html,
                         '<p><a href="https://example.org/#felix">Felix</a> '
                         'and <span>Felix</span></p>')
        self.assertEqual([item.iri for item in result.mentions], [BASE + 'felix'] * 2)

    def test_conflicting_occurrences_remain_ambiguous_in_every_input_order(self):
        a = learn('[Felix](:felix)', source='a.md').labels[0]
        b = learn('[The cat](:felix)', source='b.md').labels[0]
        c = learn('[Felix](:felix)', source='c.md').labels[0]
        for order in itertools.permutations((a, b, c)):
            with self.subTest(order=order):
                result = self.render(order)
                self.assertEqual(result.html, '<p><span>:felix</span></p>')
                self.assertTrue(result.mentions[0].label.ambiguous)
                self.assertEqual(result.mentions[0].label.sources,
                                 ('a.md:link:1', 'b.md:link:1', 'c.md:link:1'))

    def test_identical_occurrences_coalesce_and_keep_all_sources(self):
        a = learn('[Felix](:felix)', source='a.md').labels
        b = learn('[*Felix*](:felix)', source='b.md').labels
        result = self.render(a + b)
        self.assertEqual(result.html, '<p><span>Felix</span></p>')
        self.assertEqual(result.mentions[0].label.sources, ('a.md:link:1', 'b.md:link:1'))

    def test_metadata_titles_and_preferences_precede_occurrence_labels(self):
        text = '''Title: Bound title
LinkedData: {version: 1, subject: ":felix"}
'''
        learned = learn('[Felix](:felix)').labels
        for metadata, expected in ((text, 'Bound title'),
                                   ('LinkedData: {version: 1, terms: {":felix": '
                                    '{labels: {en: Preferred}}}}', 'Preferred')):
            with self.subTest(expected=expected):
                document = load_document_metadata(metadata, source='label.md', workspace=self.workspace)
                catalog = collect_labels([document], occurrence_labels=learned)
                self.assertEqual(catalog.resolve(BASE + 'felix', ':felix', 'en').text, expected)

    def test_literal_labels_round_trip_without_creating_markup_or_extra_mentions(self):
        cases = ('[&lt;script&gt;alert(1)&lt;/script&gt;](:felix)',
                 r'[\*\*Felix\*\* :garden](:felix)', '[&amp;amp;](:felix)',
                 r'[\[Garden\](:garden)](:felix)', '[`code`](:felix)')
        for text in cases:
            with self.subTest(text=text):
                learned = learn(text)
                result = self.render(learned.labels)
                expected = learned.labels[0].text if learned.labels else ':felix'
                self.assertEqual(''.join(VisibleText(result.html).parts), expected)
                self.assertEqual(len(result.mentions), 1)
                self.assertEqual(result.mentions[0].iri, BASE + 'felix')
                self.assertNotIn('<script>', result.html)

    def test_generated_bare_labels_never_become_new_candidates(self):
        learned = learn(':felix :garden [Felix](:felix)')
        self.assertEqual(len(learned.labels), 1)
        self.assertEqual(learn(':felix').labels, ())
        self.assertEqual(self.render(learned.labels, ':garden').html, '<p><span>:garden</span></p>')

    def test_recollection_follows_rename_and_removal(self):
        before = learn('[Felix](:felix)', source='later.md').labels
        after = learn('[Renamed](:felix)', source='later.md').labels
        removed = learn('No link remains.', source='later.md').labels
        self.assertEqual(self.render(before).html, '<p><span>Felix</span></p>')
        self.assertEqual(self.render(after).html, '<p><span>Renamed</span></p>')
        self.assertEqual(self.render(removed).html, '<p><span>:felix</span></p>')

    def test_candidate_language_is_used_instead_of_the_reading_documents_language(self):
        english = learn('[Felix](:felix)', language='en', source='en.md').labels
        french = learn('[Félix](:felix)', language='fr', source='fr.md').labels
        catalog = collect_labels([self.early], occurrence_labels=english + french)
        self.assertEqual(catalog.resolve(BASE + 'felix', ':felix', 'fr', 'en').text, 'Félix')
        self.assertEqual(catalog.resolve(BASE + 'felix', ':felix', 'en-GB', 'en').text, 'Felix')
        self.assertEqual(catalog.resolve(BASE + 'felix', ':felix', 'en-GB').text, ':felix')

    def test_rebound_namespaces_do_not_merge_same_compact_spelling(self):
        other = NamespaceMap({'': 'https://other.example/#'})
        labels = learn('[Felix](:felix)').labels + learn('[Other](:felix)', namespaces=other).labels
        catalog = collect_labels(occurrence_labels=labels)
        self.assertEqual(catalog.resolve(BASE + 'felix', ':felix', 'en').text, 'Felix')
        self.assertEqual(catalog.resolve('https://other.example/#felix', ':felix', 'en').text, 'Other')

    def test_occurrence_input_cannot_impersonate_preferred_metadata(self):
        for kind in LabelKind:
            candidate = LabelCandidate(BASE + 'felix', 'Felix', 'en', kind, 'doc:link:1')
            with self.subTest(kind=kind):
                if kind == LabelKind.OCCURRENCE:
                    self.assertEqual(self.render([candidate]).html, '<p><span>Felix</span></p>')
                else:
                    with self.assertRaises(ValueError):
                        collect_labels(occurrence_labels=[candidate])
        for candidate in (None, 'Felix', {}):
            with self.subTest(candidate=candidate), self.assertRaises(TypeError):
                collect_labels(occurrence_labels=[candidate])

    def test_one_shot_candidate_iterable_and_old_collection_api_both_work(self):
        candidates = (item for item in learn('[Felix](:felix)').labels)
        self.assertEqual(self.render(candidates).html, '<p><span>Felix</span></p>')
        self.assertEqual(collect_labels([self.early]).resolve(BASE + 'felix', ':felix').text, ':felix')


if __name__ == '__main__':
    unittest.main()
