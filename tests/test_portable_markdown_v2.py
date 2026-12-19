'''Executable acceptance cases for the optional portable Markdown profile.'''
import unittest
from unittest.mock import patch

from markdown_ld.compiler import DocumentInput
from markdown_ld.markdown_output import compile_markdown
from markdown_ld.python_markdown_source import EXPANDED_PROFILE, MarkdownOutputError


HEADER = 'LinkedData: {version: 1, prefixes: {"": "https://example.org/"}, terms: {":cat": {labels: {en: Felix}}}, language: en}'


class TestExpandedMarkdown(unittest.TestCase):
    def compile(self, body, profile=EXPANDED_PROFILE):
        return compile_markdown([DocumentInput('note.md', body, HEADER)], profile=profile).documents[0]

    def test_list_continuations_strikethrough_triple_emphasis_and_math(self):
        body = ('- First\n    - Nested\n      ***:cat*** and ~~[pet](:cat)~~; $:hidden$ and \\(:hidden\\).\n\n'
                '$$\n:alsoHidden\n$$\n\n    :code\n\n```md\n:example\n```\n')
        doc = self.compile(body)
        self.assertEqual([body[m.start:m.end] for m in doc.mentions], [':cat', '[pet](:cat)'])
        self.assertEqual(doc.markdown, body.replace('***:cat***', '***Felix***')
                         .replace('[pet](:cat)', '[pet](<https://example.org/cat>)'))
        self.assertIn('pymdown-extensions', dict(doc.provenance.parser_versions))
        self.assertNotEqual(self.compile(':cat').provenance.configuration_digest,
                            self.compile(':cat', 'portable-markdown-v1').provenance.configuration_digest)
        with self.assertRaises(MarkdownOutputError):
            self.compile(body, 'portable-markdown-v1')

    def test_terminal_footnotes_keep_offsets_and_links_in_their_original_lines(self):
        body = 'Main :cat and a note[^pet].\r\n\r\n[^pet]: A [cat](:cat) and :cat.'
        doc = self.compile(body)
        self.assertEqual(doc.markdown, body.replace('Main :cat', 'Main Felix').replace('and :cat.', 'and Felix.')
                         .replace('[cat](:cat)', '[cat](<https://example.org/cat>)'))
        self.assertEqual([body[m.start:m.end] for m in doc.mentions], [':cat', '[cat](:cat)', ':cat'])
        self.assertIn('[^pet]: A <span id="markdown-ld-mention-2">', doc.markdown_with_anchors())
        with self.assertRaisesRegex(MarkdownOutputError, 'at the end'):
            self.compile(body+'\r\n\r\nMore :cat.')

    def test_an_undefined_footnote_label_is_link_text_or_literal(self):
        # Python-Markdown reads [^x] as a footnote only when [^x]: is defined.
        for body, expected in (('Text[^x][pet] here.\n\n[pet]: :cat\n', ['[^x][pet]']),
                               ('Text[^x](:cat) here.\n', ['[^x](:cat)']),
                               ('Text[^x] about [pet].\n\n[pet]: :cat\n', ['[pet]']),
                               ('Text[^x][pet].\n\n[pet]: :cat\n\n[^x]: A note.\n', ['[pet]'])):
            with self.subTest(body=body):
                doc = compile_markdown([DocumentInput('note.md', body, HEADER, 'https://example.org/page')],
                                       profile=EXPANDED_PROFILE).documents[0]
                self.assertEqual([body[m.start:m.end] for m in doc.mentions], expected)
                self.assertIn('id="markdown-ld-mention-1"', doc.markdown_with_anchors())
        for body in ('See [^x] [pet] now.\n\n[pet]: :cat\n', 'See [^x]\n[pet] now.\n\n[pet]: :cat\n'):
            with self.subTest(body=body), self.assertRaisesRegex(MarkdownOutputError, 'footnote label'):
                self.compile(body)

    def test_a_footnote_defined_inside_another_footnote_is_refused(self):
        # Stock Python-Markdown raises RuntimeError on this layout; every entry
        # point reports it as invalid input instead.
        from markdown_ld.analysis import analyze_statements
        from markdown_ld.python_markdown_fences import MarkdownFootnoteError
        from markdown_ld.rendering import render_statements
        from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS
        body = 'See :cat[^a].\n\n[^a]: x\n\n    * [^b]: y\n[^c]: z\n'
        options = {'extensions': [*DEFAULT_MARKDOWN_EXTENSIONS, 'footnotes']}
        for run in (lambda: self.compile(body), lambda: self.compile(body.replace(':cat', 'cat')),
                    lambda: render_statements(DocumentInput('note.md', body, HEADER), **options),
                    lambda: analyze_statements(DocumentInput('note.md', body, HEADER), **options)):
            with self.subTest(run=run), self.assertRaisesRegex(MarkdownFootnoteError, 'note.md: .*inside the text'):
                run()

    def test_multiline_reference_titles_shared_with_images_and_nonsemantic_class_names(self):
        body = ('[Cat][pet]{class="entity highlight" #pet} ![portrait][pet]\r\n\r\n'
                '[pet]: :cat\r\n  "My cat"')
        doc = self.compile(body)
        self.assertIn('[Cat](<https://example.org/cat> "My cat"){class="highlight" #pet}', doc.markdown)
        self.assertTrue(doc.markdown.endswith('![portrait][pet]\r\n\r\n[pet]: :cat\r\n  "My cat"'))
        self.assertEqual(doc.mentions[0].authored_anchor, 'pet')

    def test_v2_class_stripping_preserves_inner_quotes_and_ordered_list_fence_prose(self):
        double_outer = self.compile('[Cat](:cat){class="entity \'foo\'"}')
        self.assertEqual(double_outer.markdown, '[Cat](<https://example.org/cat>){class="\'foo\'"}')
        single_outer = self.compile('[Cat](:cat){class=\'entity "foo"\'}')
        self.assertEqual(single_outer.markdown, '[Cat](<https://example.org/cat>){class=\'"foo"\'}')
        body = '1.  ```markdown-ld\n    :cat <https://example.org/in> :garden .\n    ```\n    See [Cat](:cat).\n'
        doc = self.compile(body)
        self.assertEqual(len(doc.assertions), 1)
        mention, = doc.mentions
        self.assertEqual(body[mention.start:mention.end], '[Cat](:cat)')
        # The item text moves onto the marker line instead of leaving it empty.
        self.assertEqual(doc.markdown, '1.  See [Cat](<https://example.org/cat>).\n')

    def test_ambiguous_source_and_unclosed_fences_fail_before_returning_a_batch(self):
        for body in ('```md\n:cat', '```', '[a]: :cat\n[a]: :other\n\n[a]', '<i>:cat</i>'):
            with self.subTest(body=body), self.assertRaises(MarkdownOutputError):
                self.compile(body)
        with self.assertRaisesRegex(ValueError, 'unknown Markdown output profile'):
            self.compile('text', 'unknown')
        with patch.dict('sys.modules', {'pymdownx': None}), self.assertRaisesRegex(ValueError, r'markdown-ld\[markdown\]'):
            self.compile('text')
