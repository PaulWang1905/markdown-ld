'''Keep bare-reference ordering compatible with legacy and unified emphasis.'''
import unittest

from markdown.extensions import Extension
from markdown.inlinepatterns import InlineProcessor

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from oxie_linked_data import NamespaceMap
from oxie_linked_data.python_markdown_bare import render_bare_mentions


NAMES = NamespaceMap({'': 'https://example.org/#'})


class MoveEmphasis(Extension):
    def __init__(self, priority):
        self.priority = priority
        super().__init__()

    def extendMarkdown(self, md):
        name = 'delimiter' if 'delimiter' in md.inlinePatterns else 'em_strong2'
        md.inlinePatterns.register(md.inlinePatterns[name], name, self.priority)


class IncompleteLegacyEmphasis(Extension):
    def extendMarkdown(self, md):
        md.inlinePatterns.deregister('em_strong2', strict=False)
        md.inlinePatterns.register(InlineProcessor(r'\*', md), 'em_strong', 60)


class TestMarkdownProcessorCompatibility(unittest.TestCase):
    def test_minimal_and_expanded_profiles_preserve_emphasis_and_internal_underscores(self):
        for profile in ({}, dict(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                                 extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)):
            with self.subTest(profile=profile):
                result = render_bare_mentions('**:felix** _:felix_ :cat_one_two.', NAMES,
                                               source='cats.md', **profile)
                self.assertEqual([item.spelling for item in result.mentions],
                                 [':felix', ':felix', ':cat_one_two'])
                self.assertIn('<strong><span>:felix</span></strong>', result.html)
                self.assertIn('<em><span>:felix</span></em>', result.html)

    def test_pymdown_delimiters_keep_strike_markup_and_reference_identity(self):
        result = render_bare_mentions('~~:felix~~ and :cat_one_two.', NAMES,
                                       source='cats.md', extensions=['pymdownx.tilde'])
        self.assertIn('<del><span>:felix</span></del>', result.html)
        self.assertEqual([item.spelling for item in result.mentions], [':felix', ':cat_one_two'])

    def test_out_of_order_emphasis_or_extension_delimiters_are_still_rejected(self):
        for priority in (85, 30):
            with self.subTest(priority=priority), self.assertRaisesRegex(ValueError, 'processor order'):
                render_bare_mentions(':felix', NAMES, source='cats.md',
                                     extensions=['pymdownx.tilde', MoveEmphasis(priority)])

    def test_missing_legacy_underscore_handler_is_not_treated_as_unified_emphasis(self):
        with self.assertRaises(ValueError):
            render_bare_mentions(':felix', NAMES, source='cats.md',
                                 extensions=[IncompleteLegacyEmphasis()])
