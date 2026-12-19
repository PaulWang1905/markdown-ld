'''What a host such as Oxie needs: its own tab length, and raw HTML kept to its paragraph.'''
import unittest
from importlib.util import find_spec

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from markdown_ld.analysis import StatementAnalysisError, analyze_statements
from markdown_ld.compiler import DocumentInput, compile_references
from markdown_ld.preparation import prepare_catalog
from markdown_ld.rdfa import RdfaError
from markdown_ld.rendering import render_statements
from markdown_ld.workspace import load_workspace


VOCAB = 'https://example.org/vocab#'
WORKSPACE = load_workspace('''version: 1
language: en
prefixes: {"": "https://example.org/#", ont: "https://example.org/vocab#"}
terms:
  ":felix": {labels: {en: Felix}}
  ":garden": {labels: {en: "the garden"}}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in]}
''', source='workspace.yaml')
CLAIMS = 'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}'
MARKED = 'LinkedData: {version: 1, sentence_triples: {mode: marked}}'
REFERENCES = 'LinkedData: {version: 1}'
# The Markdown profile Oxie renders posts with.
OXIE = {'extensions': DEFAULT_MARKDOWN_EXTENSIONS, 'extension_configs': DEFAULT_MARKDOWN_EXTENSION_CONFIGS}


def render(body, header=CLAIMS, **options):
    document = DocumentInput('post.md', body, header, 'https://example.org/post.html')
    return render_statements(document, workspace=WORKSPACE, **OXIE, **options)


class TestHostTabLength(unittest.TestCase):
    NESTED = '- Cats\n  - :felix is in :garden.\n'

    def test_two_space_nested_lists_follow_the_host_tab_length(self):
        nested = render(self.NESTED, tab_length=2)
        self.assertIn('<li>Cats<ul>\n<li><span>Felix</span> is in <span>the garden</span>.</li>', nested.html)
        self.assertEqual([item.triple.predicate for item in nested.assertions], [VOCAB + 'locatedIn'])
        # With Python-Markdown's default of four, the same post is one flat list.
        self.assertIn('<li>Cats</li>\n<li>', render(self.NESTED).html)

    def test_every_html_entry_point_accepts_the_host_tab_length(self):
        document = DocumentInput('post.md', self.NESTED, CLAIMS)
        analysis = analyze_statements(document, workspace=WORKSPACE, tab_length=2, **OXIE)
        self.assertEqual(len(analysis.assertions), 1)
        names = DocumentInput('names.md', '- Pets\n  - [Luna](:luna)\n', REFERENCES)
        prepared = prepare_catalog([document, names], workspace=WORKSPACE, tab_length=2, **OXIE)
        self.assertEqual(prepared.catalog.resolve('https://example.org/#luna', ':luna', 'en').text, 'Luna')
        compiled = compile_references([names], workspace=WORKSPACE, tab_length=2, **OXIE)
        self.assertIn('<li>Pets<ul>', compiled.documents[0].html)

    @unittest.skipUnless(find_spec('pyoxigraph'), 'requires the rdf extra')
    def test_a_data_block_in_a_two_space_list_item_follows_the_host_tab_length(self):
        body = '- Facts\n  ```markdown-ld\n  :felix ont:locatedIn :garden .\n  ```\n'
        self.assertEqual(len(render(body, REFERENCES, tab_length=2).assertions), 1)

    def test_invalid_tab_lengths_are_refused(self):
        for value in (0, -1, True, '2', 2.0):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'tab_length'):
                render(self.NESTED, tab_length=value)


class TestRawHtmlStaysInItsParagraph(unittest.TestCase):
    def test_raw_html_leaves_the_rest_of_a_post_working_with_rdfa_and_anchors(self):
        body = '<div class="note">An aside.</div>\n\n:felix is in :garden.\n\nSee <b>also</b> :felix.\n'
        result = render(body, rdfa=True, anchors=True)
        self.assertEqual(len(result.assertions), 1)
        self.assertIn('<div class="note">An aside.</div>', result.html)
        self.assertIn(f'property="{VOCAB}locatedIn"', result.html)
        self.assertIn('See <b>also</b> :felix.', result.html)
        self.assertEqual([(item.code, item.spelling) for item in result.diagnostics], [('raw_html', ':felix')])

    def test_raw_html_that_makes_text_literal_keeps_its_paragraph_as_written(self):
        result = render('Type <code>:felix</code> to refer to :felix.', REFERENCES)
        self.assertIn('<p>Type <code>:felix</code> to refer to :felix.</p>', result.html)
        self.assertEqual(result.mentions, ())

    def test_a_sublist_with_raw_html_does_not_affect_its_parent_item(self):
        result = render('- :felix is in :garden.\n    - <i>aside</i> :garden\n')
        self.assertEqual(len(result.assertions), 1)
        self.assertIn('<i>aside</i> :garden', result.html)

    def test_explicit_markup_beside_inline_html_is_refused_not_dropped(self):
        with self.assertRaises(StatementAnalysisError):
            render(':felix [is in](ont:locatedIn){.predicate} :garden. <span>x</span>', MARKED)
        with self.assertRaisesRegex(RdfaError, 'raw HTML'):
            render('[In the garden, <b>Felix</b> is resting.]'
                   '{about=":felix" property="ont:locatedIn" resource=":garden"}', REFERENCES)
