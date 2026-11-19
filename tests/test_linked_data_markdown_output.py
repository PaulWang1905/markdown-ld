'''Portable Markdown and linked data must describe the same authored input.'''
import subprocess
import sys
import unittest
from dataclasses import FrozenInstanceError
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import markdown

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from oxie_linked_data.analysis import StatementAnalysisError, analyze_statements
from oxie_linked_data.compiler import DocumentInput
from oxie_linked_data.labels import LabelConflictError
from oxie_linked_data.markdown_output import MarkdownOutputError, compile_markdown
from oxie_linked_data.metadata import MetadataError
from oxie_linked_data.python_markdown import MarkdownLinkError
from oxie_linked_data.python_markdown_source import OUTPUT_EXTENSIONS, OUTPUT_PROFILE
from oxie_linked_data.rendering import render_statements
from oxie_linked_data.workspace import load_workspace


BASE = 'https://example.org/#'
PREDICATE = 'https://example.org/vocab#locatedIn'
WORKSPACE = '''version: 1
language: en
prefixes: {"": "https://example.org/#", animal: "https://example.org/#", ont: "https://example.org/vocab#"}
terms:
  ":felix": {labels: {en: Felix}}
  ":garden": {labels: {en: "the garden"}}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in, is located in]}
'''
REFERENCES = 'LinkedData: {version: 1}'
SENTENCES = 'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}'
CLAIM = ':felix is in :garden.'
MARKED = ':felix [is in](ont:locatedIn){.predicate} :garden.'


class VisibleText(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.text = []
        self.tags = []
        self.feed(html)

    def handle_data(self, value):
        self.text.append(value)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)


class OutputFixture:
    def setUp(self):
        self.workspace = load_workspace(WORKSPACE, source='workspace.yaml')

    def compile(self, body=CLAIM, metadata=SENTENCES, source='cats.md', **options):
        options.setdefault('workspace', self.workspace)
        return compile_markdown([DocumentInput(source, body, metadata)], **options).documents[0]


class TestMarkdownOutput(OutputFixture, unittest.TestCase):
    def test_film_adaptation_and_sequence_keep_the_authored_direction(self):
        entity = 'http://www.wikidata.org/entity/'
        direct = 'http://www.wikidata.org/prop/direct/'
        workspace = load_workspace(f'''version: 1
language: en
prefixes: {{wd: "{entity}", wdt: "{direct}"}}
sentence_triples:
  relations:
    wdt:P144: {{phrases: [is based on]}}
    wdt:P156: {{phrases: [was followed by]}}
''', source='films.yaml')
        body = ('wd:Q76479 is based on wd:Q20475.\n\n'
                'wd:Q76479 [was followed by](wdt:P156){.predicate} wd:Q153677.\n\n'
                'wd:Q20475 is not based on wd:Q76479.')
        result = self.compile(body, source='programme.md', workspace=workspace)
        self.assertEqual([(a.triple.subject, a.triple.predicate, a.triple.object)
                          for a in result.assertions], [
            (entity + 'Q76479', direct + 'P144', entity + 'Q20475'),
            (entity + 'Q76479', direct + 'P156', entity + 'Q153677'),
        ])
        self.assertIn('unmatched_sentence', [d.code for d in result.diagnostics])

    def test_marked_historical_verb_asserts_only_the_authored_claim(self):
        workspace = load_workspace(WORKSPACE + '    ont:advisorTo: {phrases: [advised]}\n',
                                   source='history.yaml')
        body = (':bales advised :garman.\n\n'
                ':garman [advised](ont:advisorTo){.predicate} :bales.')
        mode = 'LinkedData: {version: 1, sentence_triples: {mode: marked}}'
        result = self.compile(body, mode, source='apollo.md', workspace=workspace)
        assertion, = result.assertions
        self.assertEqual((assertion.triple.subject, assertion.triple.predicate, assertion.triple.object),
                         (BASE + 'garman', 'https://example.org/vocab#advisorTo', BASE + 'bales'))
        self.assertEqual(assertion.source, 'apollo.md')
        with self.assertRaises(StatementAnalysisError):
            self.compile(body.replace('[advised]', '[founded]'), mode, workspace=workspace)

    def test_bare_claim_returns_plain_markdown_and_original_assertion(self):
        result = self.compile()
        self.assertEqual(result.markdown, 'Felix is in the garden.')
        self.assertEqual(result.metadata, '')
        self.assertEqual(result.original, DocumentInput('cats.md', CLAIM, SENTENCES))
        assertion, = result.assertions
        self.assertEqual((assertion.triple.subject, assertion.triple.predicate, assertion.triple.object),
                         (BASE + 'felix', PREDICATE, BASE + 'garden'))
        self.assertEqual((assertion.source, assertion.ordinal), ('cats.md', 1))
        self.assertEqual(result.diagnostics, ())

    def test_marked_predicate_keeps_link_wording_and_removes_only_semantic_class(self):
        body = ':felix [is *in*](ont:locatedIn "location"){#where .predicate .custom} :garden.'
        result = self.compile(body)
        self.assertEqual(result.markdown, 'Felix [is *in*](<'+ PREDICATE + '> "location"){#where .custom} the garden.')
        self.assertEqual([item.role for item in result.mentions], ['entity', 'predicate', 'entity'])
        self.assertEqual([item.mention.kind for item in result.mentions], ['bare', 'link', 'bare'])
        self.assertEqual(len(result.assertions), 1)

    def test_authored_entity_link_preserves_label_emphasis_and_title(self):
        body = '[**the cat**](:felix "Cat title"){#cat .entity .custom} is in :garden.'
        result = self.compile(body)
        self.assertEqual(result.markdown, '[**the cat**](<' + BASE + 'felix> "Cat title"){#cat .custom} is in the garden.')
        self.assertIsNone(result.mentions[0].mention.label)
        self.assertEqual(result.assertions[0].triple.subject, BASE + 'felix')

    def test_ordinary_markers_are_consumed_without_turning_links_into_entities(self):
        result = self.compile('Read [literal](:felix){.ordinary .custom} and :felix.', REFERENCES)
        self.assertEqual(result.markdown, 'Read [literal](:felix){.custom} and Felix.')
        self.assertEqual(len(result.mentions), 1)

    def test_plain_markdown_structure_and_line_endings_are_preserved(self):
        body = '# :felix\r\n\r\nNotes about **:felix** and *:garden*.\r\n\r\n> :felix\r\n\r\n- :garden\r\n'
        result = self.compile(body, REFERENCES)
        self.assertEqual(result.markdown, '# Felix\r\n\r\nNotes about **Felix** and *the garden*.\r\n\r\n> Felix\r\n\r\n- the garden\r\n')
        self.assertEqual(result.assertions, ())

    def test_tables_lists_headings_and_horizontal_rules_survive(self):
        for body, expected in (
            ('| :felix |\n| --- |\n| :garden |', '| Felix |\n| --- |\n| the garden |'),
            ('* :felix\n* :garden', '* Felix\n* the garden'),
            ('1. :felix\n2. :garden', '1. Felix\n2. the garden'),
            (':felix\n===\n\n---\n\n:garden', 'Felix\n===\n\n---\n\nthe garden'),
            ('***\n\n:felix', '***\n\nFelix'),
        ):
            with self.subTest(body=body):
                self.assertEqual(self.compile(body, REFERENCES).markdown, expected)

    def test_code_images_urls_and_ordinary_links_are_left_authored(self):
        bodies = (
            '` :felix [cat](:felix){.entity} `',
            '`` code with ` and :felix ``',
            '    :felix\n    [cat](:felix)',
            '```markdown\n:felix\n[cat](:felix){.entity}\n```',
            '~~~html\n<span>:felix</span>\n~~~',
            '![ :felix ](cat.png "picture")',
            '[:felix](page.md "title")',
            'https://example.org/?x=(:felix)',
        )
        for body in bodies:
            with self.subTest(body=body):
                result = self.compile(body + '\n\nNotes about :felix', REFERENCES)
                self.assertEqual(result.markdown, body + '\n\nNotes about Felix')
                self.assertEqual([item.mention.spelling for item in result.mentions], [':felix'])

    def test_semantic_colon_escapes_become_literal_colons_for_ordinary_markdown(self):
        result = self.compile(r'\:felix and animal\:felix and :felix', REFERENCES)
        self.assertEqual(result.markdown, '&#58;felix and animal&#58;felix and Felix')
        self.assertEqual(len(result.mentions), 1)
        self.assertEqual(''.join(VisibleText(markdown.markdown(result.markdown)).text), ':felix and animal:felix and Felix')

    def test_source_ranges_distinguish_repeated_and_protected_occurrences(self):
        body = '猫 :felix and [cat](:felix)\r\n\r\n`:felix` and **:felix**\r\n\r\n' + CLAIM
        result = self.compile(body)
        ranges = [body[item.start:item.end] for item in result.mentions]
        self.assertEqual(ranges, [':felix', '[cat](:felix)', ':felix', ':felix', ':garden'])
        self.assertEqual([item.mention.ordinal for item in result.mentions], [1, 2, 3, 4, 5])
        self.assertEqual(result.mentions[0].start, 2)
        self.assertLess(result.mentions[1].end, result.mentions[2].start)
        self.assertEqual(body[result.mentions[2].start - 2:result.mentions[2].end + 2], '**:felix**')

    def test_edits_explain_exact_output_without_touching_original_snapshot(self):
        body = ':felix [is in](ont:locatedIn){.predicate .custom} :garden.\n'
        result = self.compile(body)
        copied = body
        for edit in reversed(result.edits):
            copied = copied[:edit.start] + edit.replacement + copied[edit.end:]
        self.assertEqual(copied, result.markdown)
        self.assertEqual(result.original.body, body)
        self.assertEqual(result.original.metadata, SENTENCES)

    def test_accepted_and_rejected_equal_references_keep_different_display_rules(self):
        parent = load_workspace(WORKSPACE.replace('en: Felix', 'en: "Dr. Felix"'), source='workspace.yaml')
        result = self.compile(':felix is not in :garden. ' + CLAIM, workspace=parent)
        self.assertEqual(result.markdown, 'Dr&#46; Felix is not in the garden. &#58;felix is in the garden.')
        self.assertEqual([item.ordinal for item in result.assertions], [2])
        self.assertEqual([item.code for item in result.diagnostics], ['unmatched_sentence', 'unsupported_sentence_label'])

    def test_missing_and_ambiguous_labels_keep_authored_identifiers_and_sources(self):
        parent = load_workspace(WORKSPACE.split('terms:')[0], source='workspace.yaml')
        docs = [DocumentInput('use.md', ':felix and animal:felix and :garden', REFERENCES),
                DocumentInput('a.md', '[Felix](:felix)', REFERENCES),
                DocumentInput('b.md', '[Cat](:felix)', REFERENCES)]
        result = compile_markdown(docs, workspace=parent).documents[0]
        self.assertEqual(result.markdown, '&#58;felix and animal&#58;felix and &#58;garden')
        self.assertTrue(result.mentions[0].mention.label.ambiguous)
        self.assertEqual(result.mentions[0].mention.label.sources, ('a.md:link:1', 'b.md:link:1'))
        self.assertEqual([item.code for item in result.diagnostics], ['ambiguous_label', 'ambiguous_label'])

    def test_generated_labels_cannot_create_markdown_nodes_or_assertions(self):
        import yaml
        for text in ('**bold** [link](url) <script>x</script>', ':felix is in :garden.',
                     'a | b $math$ :cat: &amp;', 'line\n\n# heading', '`code` \\ * _', 'Félix 猫'):
            header = yaml.safe_dump({'LinkedData': {'version': 1, 'language': 'en',
                                     'prefixes': {'': BASE}, 'terms': {':cat': {'labels': {'en': text}}}}})
            with self.subTest(text=text):
                result = self.compile(':cat', header, workspace=None)
                displayed = VisibleText(markdown.markdown(result.markdown, extensions=OUTPUT_EXTENSIONS))
                self.assertEqual(''.join(displayed.text), text)
                self.assertEqual(displayed.tags, ['p'])
                self.assertEqual(result.assertions, ())
                self.assertEqual(len(result.mentions), 1)

    def test_source_entities_and_link_identity_are_not_double_decoded(self):
        iri = 'https://example.org/?x=1&amp;y=%2f'
        body = '[F&#101;lix](' + iri.replace('&', '&amp;') + '){.entity} is in :garden.'
        result = self.compile(body)
        self.assertIn('[F&#101;lix](<' + iri.replace('&', '&amp;') + '>)', result.markdown)
        self.assertEqual(result.assertions[0].triple.subject, iri)

    def test_output_renders_in_expanded_offline_profile_without_semantic_extensions(self):
        body = '# :felix\n\n' + MARKED + '\n\nNotes about **:felix**.\n\n```markdown\n:felix\n```'
        result = self.compile(body)
        rendered = markdown.Markdown(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                                     extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS).convert(result.markdown)
        self.assertIn('<h1>Felix</h1>', rendered)
        self.assertIn('<strong>Felix</strong>', rendered)
        self.assertIn('href="' + PREDICATE + '"', rendered)
        self.assertNotIn('.predicate', rendered)
        self.assertEqual(len(result.assertions), 1)

    def test_semantic_analysis_agrees_with_existing_entry_point(self):
        body = '# :felix\n\n' + MARKED + '\n\n:felix is not in :garden.'
        original = DocumentInput('cats.md', body, SENTENCES)
        result = self.compile(body)
        analyzed = analyze_statements(original, workspace=self.workspace, extensions=OUTPUT_EXTENSIONS)
        self.assertEqual(result.analysis.projection, analyzed.projection)
        self.assertEqual(result.analysis.candidates, analyzed.candidates)
        self.assertEqual(result.assertions, analyzed.assertions)
        self.assertEqual(result.analysis.diagnostics, analyzed.diagnostics)


class TestMarkdownMetadata(OutputFixture, unittest.TestCase):
    def test_comments_after_linked_data_are_preserved_for_following_metadata(self):
        for tail in ('# Title comment\nTitle: Cats\n', '\n# trailing comment\n'):
            header = 'LinkedData:\n  version: 1\n' + tail
            with self.subTest(tail=tail):
                self.assertEqual(self.compile(':felix', header).metadata, tail)

    def test_unrelated_header_fields_keep_source_text_and_order(self):
        header = '# Intro\nTitle: "Cats" # title comment\nLinkedData:\n  version: 1\n  subject: ":felix"\nDate: 2026-11-17\nCustom: !opaque [one, two]\n'
        result = self.compile(':felix', header)
        self.assertEqual(result.metadata, '# Intro\nTitle: "Cats" # title comment\nDate: 2026-11-17\nCustom: !opaque [one, two]\n')
        self.assertEqual(result.original.metadata, header)

    def test_inline_field_quoted_key_and_crlf_metadata_are_supported(self):
        header = 'Title: Cats\r\n"LinkedData": {version: 1} # consumed configuration\r\nTags: [cats]\r\n'
        self.assertEqual(self.compile(':felix', header).metadata, 'Title: Cats\r\nTags: [cats]\r\n')

    def test_every_yaml_line_break_ends_the_removed_field(self):
        for line_break in ('\r', '\x85', ' ', ' '):
            for config in ('{version: 1}', f'{line_break}  version: 1'):
                header = f'Title: Yojimbo\nLinkedData: {config}{line_break}Author: Karin\n'
                with self.subTest(line_break=repr(line_break), config=repr(config)):
                    self.assertEqual(self.compile(':felix', header).metadata, 'Title: Yojimbo\nAuthor: Karin\n')

    def test_removing_the_only_field_leaves_a_valid_empty_header(self):
        import yaml

        headers = {'LinkedData: {version: 1}\n...\n': '',
                   '# Lead\r\nLinkedData: {version: 1}\r\n...\r\n...\r\n': '# Lead\r\n',
                   'LinkedData: {version: 1}\n... # end\n': ' # end\n',
                   '---\nLinkedData: {version: 1}\n...\n': '---\n...\n',
                   'Title: Cats\nLinkedData: {version: 1}\n...\n': 'Title: Cats\n...\n'}
        for header, expected in headers.items():
            with self.subTest(header=header):
                metadata = self.compile(':felix', header).metadata
                self.assertEqual(metadata, expected)
                self.assertIn(yaml.safe_load(metadata), (None, {'Title': 'Cats'}))

    def test_metadata_rewrite_that_changes_other_fields_is_refused(self):
        def line_feed_only(text, index):
            newline = text.find('\n', index)
            return len(text) if newline < 0 else newline + 1

        header = 'Title: Yojimbo\nLinkedData: {version: 1}\rAuthor: Karin\n'
        with patch('oxie_linked_data.python_markdown_source._line_end', line_feed_only), \
                self.assertRaisesRegex(MarkdownOutputError, 'would change other metadata'):
            self.compile(':felix', header)

    def test_ordinary_documents_pass_through_even_outside_export_profile(self):
        body = '<div>raw</div>\n\n$math$ [reference][id]\n\n[id]: page.md'
        for header in (None, '', 'Title: Ordinary', '{Title: Ordinary}'):
            with self.subTest(header=header):
                result = self.compile(body, header)
                self.assertEqual((result.markdown, result.metadata), (body, header))
                self.assertEqual((result.assertions, result.mentions, result.edits, result.diagnostics), ((), (), (), ()))

    def test_flow_root_and_alias_metadata_are_refused_without_lossy_reserialization(self):
        headers = (('{Title: Cats, LinkedData: {version: 1}}', MarkdownOutputError),
                   ('Custom: &items [one, two]\nCopy: *items\nLinkedData: {version: 1}', MetadataError),
                   ('LinkedData: &config {version: 1}\nCopy: *config', MetadataError))
        for header, error in headers:
            with self.subTest(header=header), self.assertRaises(error):
                self.compile(':felix', header)

    def test_empty_body_and_empty_batch_are_supported(self):
        for body in ('', ' \n\t\n'):
            with self.subTest(body=repr(body)):
                result = self.compile(body, REFERENCES)
                self.assertEqual(result.markdown, body)
                self.assertEqual(result.mentions, ())
        result = compile_markdown([], workspace=self.workspace)
        self.assertEqual(result.documents, ())
        self.assertEqual(result.assertions, ())
        self.assertEqual(result.profile, OUTPUT_PROFILE)


class TestMarkdownBatch(OutputFixture, unittest.TestCase):
    def test_forward_labels_shared_by_all_document_kinds_and_input_order(self):
        parent = load_workspace(WORKSPACE.split('terms:')[0] + WORKSPACE[WORKSPACE.index('sentence_triples:'):], source='workspace.yaml')
        docs = (DocumentInput('ordinary.md', ':felix', None),
                DocumentInput('claim.md', CLAIM, SENTENCES),
                DocumentInput('refs.md', 'Notes about :felix', REFERENCES),
                DocumentInput('names.md', '[the garden](:garden)', 'Title: Felix\nLinkedData: {version: 1, subject: ":felix"}'))
        result = compile_markdown(iter(docs), workspace=parent)
        self.assertEqual([item.source for item in result.documents], [item.source for item in docs])
        self.assertEqual([item.markdown for item in result.documents[:3]],
                         [':felix', 'Felix is in the garden.', 'Notes about Felix'])
        self.assertEqual(result.documents[1].mentions[0].mention.label.sources, ('names.md:metadata:1:8',))
        self.assertEqual(len(result.assertions), 1)
        reversed_result = compile_markdown(reversed(docs), workspace=parent)
        self.assertEqual({item.source: item.markdown for item in result.documents},
                         {item.source: item.markdown for item in reversed_result.documents})

    def test_repeated_assertions_retain_document_provenance(self):
        docs = [DocumentInput('first.md', CLAIM + '\n\n' + CLAIM, SENTENCES),
                DocumentInput('second.md', CLAIM, SENTENCES)]
        result = compile_markdown(docs, workspace=self.workspace)
        self.assertEqual([(item.source, item.ordinal) for item in result.assertions],
                         [('first.md', 1), ('first.md', 2), ('second.md', 1)])
        self.assertEqual(len({item.triple for item in result.assertions}), 1)

    def test_omitted_and_unopted_definitions_do_not_supply_labels(self):
        parent = load_workspace(WORKSPACE.split('terms:')[0], source='workspace.yaml')
        result = compile_markdown([DocumentInput('use.md', ':felix', REFERENCES),
                                   DocumentInput('ignored.md', '[Felix](:felix)', None)], workspace=parent)
        self.assertEqual(result.documents[0].markdown, '&#58;felix')

    def test_catalogue_rebuilds_after_rename_and_deletion(self):
        parent = load_workspace(WORKSPACE.split('terms:')[0], source='workspace.yaml')
        use = DocumentInput('use.md', ':felix', REFERENCES)
        for name in ('Felix', 'New name', None):
            docs = [use]
            if name:
                docs.append(DocumentInput('names.md', '[' + name + '](:felix)', REFERENCES))
            result = compile_markdown(docs, workspace=parent)
            self.assertEqual(result.documents[0].markdown, name or '&#58;felix')

    def test_late_fatal_statement_is_validated_before_any_source_rewriting(self):
        docs = [DocumentInput('good.md', CLAIM, SENTENCES),
                DocumentInput('bad.md', MARKED + ' Ask Dr. Lee.', SENTENCES)]
        with patch('oxie_linked_data.markdown_output._rewrite_body') as rewrite:
            with self.assertRaises(StatementAnalysisError):
                compile_markdown(docs, workspace=self.workspace)
            rewrite.assert_not_called()

    def test_late_unsupported_source_returns_no_partial_batch(self):
        returned = []
        docs = [DocumentInput('good.md', CLAIM, SENTENCES),
                DocumentInput('bad.md', '[cat][id]\n\n[id]: :felix', REFERENCES)]
        with self.assertRaises(MarkdownOutputError):
            returned.append(compile_markdown(docs, workspace=self.workspace))
        self.assertEqual(returned, [])

    def test_invalid_input_metadata_and_label_conflicts_remain_errors(self):
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            compile_markdown([DocumentInput('same', ''), DocumentInput('same', '')])
        with self.assertRaises(TypeError):
            compile_markdown(['text'])
        with self.assertRaises(TypeError):
            compile_markdown([], workspace={})
        with self.assertRaises(MetadataError):
            self.compile(metadata='LinkedData: {version: 2}')
        with self.assertRaises(LabelConflictError):
            self.compile(metadata='LinkedData: {version: 1, terms: {":felix": {labels: {en: Other}}}}')

    def test_batch_reuses_the_validated_catalogue_for_every_document(self):
        docs = [DocumentInput(f'cats-{index}.md', CLAIM, SENTENCES) for index in range(3)]
        with patch('oxie_linked_data.rendering.collect_labels') as local:
            batch = compile_markdown(docs, workspace=self.workspace)
        local.assert_not_called()
        self.assertEqual([item.markdown for item in batch.documents], ['Felix is in the garden.'] * 3)
        # A conflict in the last document still fails the batch before rendering.
        conflict = DocumentInput('late.md', CLAIM, SENTENCES.replace(
            '}}', '}, terms: {":felix": {labels: {en: Other}}}}'))
        with patch('oxie_linked_data.rendering._convert_sentence_inputs') as convert:
            with self.assertRaises(LabelConflictError):
                compile_markdown([*docs, conflict], workspace=self.workspace)
        convert.assert_not_called()

    def test_results_mentions_and_source_edits_are_immutable(self):
        batch = compile_markdown([DocumentInput('cats.md', MARKED, SENTENCES)], workspace=self.workspace)
        result = batch.documents[0]
        for record, field in ((batch, 'documents'), (result, 'markdown'), (result.mentions[0], 'start'),
                              (result.mentions[0].mention, 'iri'), (result.edits[0], 'replacement')):
            with self.subTest(field=field), self.assertRaises(FrozenInstanceError):
                setattr(record, field, 'changed')

    def test_import_keeps_optional_dependencies_lazy(self):
        root = Path(__file__).resolve().parents[1]
        code = f'''import sys
sys.path.insert(0, {str(root)!r})
from oxie_linked_data.markdown_output import compile_markdown, MarkdownCompilation
assert all(name not in sys.modules for name in ('markdown', 'yaml', 'oxie', 'rdflib', 'pymdownx'))
'''
        result = subprocess.run([sys.executable, '-I', '-S', '-c', code], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)


class TestMarkdownRefusals(OutputFixture, unittest.TestCase):
    def test_unsupported_active_syntax_is_explicitly_refused(self):
        bodies = ('<span>:felix</span>', '<div>raw</div>\n\n:felix',
                  '[cat][id]\n\n[id]: :felix', '$:felix$', r'\(:felix\)',
                  '~~:felix~~', '***:felix***', ':felix{.custom}',
                  '[cat](:felix){class="entity custom"}',
                  '```\n:felix', '` :felix',
                  ':felix\x02placeholder\x03')
        for body in bodies:
            with self.subTest(body=body), self.assertRaises(MarkdownOutputError):
                self.compile(body, REFERENCES)

    def test_source_layout_disagreement_refuses_output_instead_of_guessing_positions(self):
        # Python-Markdown treats this as continuation prose, not indented code.
        with self.assertRaisesRegex(MarkdownOutputError, 'source references disagree'):
            self.compile('Notes\n    :felix', REFERENCES)

    def test_unsupported_parser_escaping_cannot_change_a_different_occurrence(self):
        body = r'[cat](:felix\_name) and :felix'
        with self.assertRaises((MarkdownOutputError, MarkdownLinkError)):
            self.compile(body, REFERENCES)

    def test_explicit_invalid_markers_and_destinations_keep_existing_fatal_errors(self):
        for body, error in (('[cat](missing:Cat){.entity}', MarkdownLinkError),
                            ('[cat](:felix "unclosed)', MarkdownLinkError),
                            ('# ' + MARKED, StatementAnalysisError)):
            with self.subTest(body=body), self.assertRaises(error):
                self.compile(body)

    def test_legacy_html_renderer_retains_raw_html_fallback(self):
        original = DocumentInput('cats.md', CLAIM + '\n\n<span>raw</span>', SENTENCES)
        result = render_statements(original, workspace=self.workspace)
        self.assertEqual(result.assertions, ())
        self.assertIn(CLAIM, result.html)
        self.assertEqual(result.diagnostics[-1].code, 'raw_html')


if __name__ == '__main__':
    unittest.main()
