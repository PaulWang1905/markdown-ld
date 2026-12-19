'''Batch reference compilation through the public snapshot boundary.'''
import itertools
import unittest
from dataclasses import FrozenInstanceError
from unittest.mock import patch

import markdown
from markdown.extensions import Extension

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from markdown_ld import LabelConflictError
from markdown_ld.compiler import CompilationError, DocumentInput, compile_references
from markdown_ld.metadata import MetadataError, PrefixOverride
from markdown_ld.python_markdown import LinkDiagnostic, MarkdownLinkError
from markdown_ld.python_markdown_bare import BareDiagnostic, MarkdownBareError
from markdown_ld.python_markdown_labels import LabelDiagnostic
from markdown_ld.workspace import load_workspace
import markdown_ld.compiler as compiler


BASE = 'https://example.org/#'
OPT_IN = 'LinkedData: {version: 1}'
WORKSPACE = '''version: 1
language: en
prefixes:
  "": "https://example.org/#"
  animal: "https://example.org/#"
  ont: "https://example.org/vocab#"
'''
PROFILES = {
    'minimal': {},
    'oxie': dict(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                 extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS),
}


def enabled(source='early.md', body=':felix', metadata=OPT_IN):
    return DocumentInput(source, body, metadata)


class CompilerTests(unittest.TestCase):
    def setUp(self):
        self.workspace = load_workspace(WORKSPACE, source='workspace.yaml')

    def compile(self, *documents, profile='oxie', workspace=None):
        return compile_references(documents, workspace=workspace or self.workspace,
                                   **PROFILES[profile])


PLAIN_CASES = (
    ('paragraph', 'A normal paragraph.'),
    ('bare_identifier', ':felix is here.'),
    ('compact_link', '[Felix](:felix)'),
    ('explicit_entity', '[Felix](:felix){.entity}'),
    ('ordinary_marker', '[Felix](:felix){.ordinary}'),
    ('predicate_marker', '[is in](ont:locatedIn){.predicate}'),
    ('unknown_prefix', '[Cat](unknown:Cat) unknown:Cat'),
    ('escaped_text', r'\[Felix](:felix) \:felix'),
    ('inline_code', '`[Felix](:felix)`'),
    ('fenced_example', '```markdown\n[Felix](:felix)\n```'),
    ('blockquote', '> [Felix](:felix)'),
    ('html', '<span>[Felix](:felix)</span>'),
    ('table', '| Cat |\n| --- |\n| :felix |'),
    ('math', '$:felix$'),
    ('emoji', ':cat:'),
    ('reference_link', '[Felix][cat]\n\n[cat]: :felix'),
    ('frontmatter_like_body', '---\nLinkedData: {version: 1}\n---\n:felix'),
    ('empty_body', ''),
)


class TestOrdinaryDocuments(CompilerTests):
    pass


def ordinary_test(body):
    def test(self):
        for profile, options in PROFILES.items():
            with self.subTest(profile=profile):
                plain = DocumentInput('plain.md', body)
                named = enabled('names.md', '[Felix](:felix)')
                result = self.compile(plain, named, profile=profile).documents[0]
                self.assertEqual(result.html, markdown.Markdown(**options).convert(body))
                self.assertIsNone(result.metadata)
                self.assertEqual(result.mentions, ())
                self.assertEqual(result.diagnostics, ())
    return test


for name, body in PLAIN_CASES:
    setattr(TestOrdinaryDocuments, 'test_' + name, ordinary_test(body))


class TestReferenceCompilation(CompilerTests):
    def test_later_links_name_earlier_bare_references(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                result = self.compile(enabled(), enabled('later.md', '[Felix](:felix)'), profile=profile)
                self.assertEqual(result.documents[0].html, '<p><span>Felix</span></p>')
                self.assertEqual(result.documents[0].mentions[0].label.sources, ('later.md:link:1',))

    def test_later_bound_title_names_earlier_reference(self):
        title = 'Title: Felix\nLinkedData: {version: 1, subject: ":felix"}'
        result = self.compile(enabled(), enabled('later.md', '', title))
        self.assertEqual(result.documents[0].html, '<p><span>Felix</span></p>')
        self.assertEqual(result.documents[0].mentions[0].label.sources, ('later.md:metadata:1:8',))

    def test_later_explicit_term_names_earlier_reference(self):
        term = 'LinkedData: {version: 1, terms: {":felix": {labels: {en: Felix}}}}'
        result = self.compile(enabled(), enabled('later.md', '', term))
        self.assertEqual(result.documents[0].html, '<p><span>Felix</span></p>')

    def test_workspace_labels_are_available_without_local_declarations(self):
        workspace = load_workspace(WORKSPACE + 'terms: {":felix": {labels: {en: Felix}}}',
                                    source='workspace.yaml')
        result = self.compile(enabled(), workspace=workspace)
        self.assertEqual(result.documents[0].html, '<p><span>Felix</span></p>')

    def test_input_order_is_preserved_and_does_not_choose_names(self):
        documents = (enabled('a.md'), enabled('b.md', '[Felix](:felix)'),
                     enabled('c.md', '[*Felix*](:felix)'))
        expected = {item.source: item.html for item in self.compile(*documents).documents}
        for order in itertools.permutations(documents):
            with self.subTest(order=[item.source for item in order]):
                result = self.compile(*order)
                self.assertEqual([item.source for item in result.documents],
                                 [item.source for item in order])
                self.assertEqual({item.source: item.html for item in result.documents}, expected)
                self.assertEqual(result.catalog.resolve(BASE + 'felix', ':felix', 'en').sources,
                                 ('b.md:link:1', 'c.md:link:1'))

    def test_explicit_wording_remains_local(self):
        result = self.compile(enabled(body='[the cat](:felix) and :felix'),
                              enabled('later.md', '', 'Title: Felix\nLinkedData: '
                                      '{version: 1, subject: ":felix"}'))
        self.assertIn('>the cat</a> and <span>Felix</span>', result.documents[0].html)

    def test_unknown_labels_keep_each_authored_identifier(self):
        result = self.compile(enabled(body=':felix animal:felix'))
        self.assertEqual(result.documents[0].html,
                         '<p><span>:felix</span> <span>animal:felix</span></p>')
        self.assertEqual([item.iri for item in result.documents[0].mentions], [BASE + 'felix'] * 2)

    def test_same_document_link_can_name_an_earlier_bare_reference(self):
        result = self.compile(enabled(body=':felix then [Felix](:felix)'))
        self.assertTrue(result.documents[0].html.startswith('<p><span>Felix</span> then'))
        self.assertEqual(len(result.documents[0].mentions), 2)

    def test_analysis_does_not_duplicate_mentions(self):
        result = self.compile(enabled(body=':felix [Felix](:felix) :felix'))
        self.assertEqual([(item.ordinal, item.kind) for item in result.documents[0].mentions],
                         [(1, 'bare'), (2, 'link'), (3, 'bare')])

    def test_source_identity_is_shared_by_input_result_and_mentions(self):
        result = self.compile(enabled('notes/cat.md'))
        document = result.documents[0]
        self.assertEqual(document.source, 'notes/cat.md')
        self.assertEqual(document.metadata.source, 'notes/cat.md:metadata')
        self.assertEqual(document.mentions[0].source, 'notes/cat.md')

    def test_unopted_documents_neither_learn_nor_use_names(self):
        result = self.compile(enabled(), DocumentInput('ordinary.md', '[Felix](:felix)'))
        self.assertEqual(result.documents[0].html, '<p><span>:felix</span></p>')
        self.assertEqual(result.documents[1].html, '<p><a href=":felix">Felix</a></p>')

    def test_metadata_without_linkeddata_remains_ordinary(self):
        for header in ('', 'Title: Felix', 'linkeddata: {version: 1}', 'subject: ":felix"'):
            with self.subTest(header=header):
                result = self.compile(enabled(), DocumentInput('ordinary.md', '[Felix](:felix)', header))
                self.assertIsNone(result.documents[1].metadata)
                self.assertEqual(result.catalog.resolve(BASE + 'felix', ':felix', 'en').text, ':felix')

    def test_omitted_metadata_skips_yaml_parsing(self):
        with patch.object(compiler, 'load_document_metadata', side_effect=AssertionError('YAML used')):
            result = self.compile(DocumentInput('ordinary.md', 'Normal text'))
        self.assertEqual(result.documents[0].html, '<p>Normal text</p>')

    def test_omitted_documents_are_outside_the_catalogue(self):
        omitted = enabled('excluded.md', '[Felix](:felix)')
        self.assertEqual(self.compile(enabled()).documents[0].html, '<p><span>:felix</span></p>')
        self.assertEqual(self.compile(enabled(), omitted).documents[0].html, '<p><span>Felix</span></p>')

    def test_namespace_rebindings_are_local_and_reported(self):
        metadata = 'LinkedData: {version: 1, prefixes: {"": "https://other.example/#"}}'
        result = self.compile(enabled(), enabled('names.md', '[Felix](:felix)'),
                              enabled('other.md', ':felix [Other](:felix)', metadata))
        self.assertEqual(result.documents[0].html, '<p><span>Felix</span></p>')
        self.assertTrue(result.documents[2].html.startswith('<p><span>Other</span>'))
        self.assertEqual(result.documents[2].mentions[0].iri, 'https://other.example/#felix')
        self.assertIsInstance(result.documents[2].diagnostics[0], PrefixOverride)
        self.assertEqual(self.workspace.namespaces.expand(':felix'), BASE + 'felix')

    def test_aliases_share_names_by_expanded_iri(self):
        result = self.compile(enabled(), enabled('names.md', '[Felix](animal:felix)'))
        self.assertEqual(result.documents[0].html, '<p><span>Felix</span></p>')

    def test_leading_known_prefix_is_body_text_not_a_second_metadata_header(self):
        result = self.compile(enabled(body='animal:felix'), enabled('names.md', '[Felix](:felix)'))
        self.assertEqual(result.documents[0].html, '<p><span>Felix</span></p>')
        self.assertEqual(result.documents[0].mentions[0].spelling, 'animal:felix')

    def test_colon_leading_prose_can_supply_labels_from_the_original_body(self):
        result = self.compile(enabled(), enabled('names.md', 'Note: [Felix](:felix)'))
        self.assertEqual(result.documents[0].html, '<p><span>Felix</span></p>')
        self.assertTrue(result.documents[1].html.startswith('<p>Note: <a'))

    def test_standard_meta_extension_aliases_are_omitted_only_for_semantic_bodies(self):
        for name in ('meta', 'markdown.extensions.meta', 'markdown.extensions.meta:MetaExtension'):
            with self.subTest(name=name):
                result = compile_references(
                    [enabled(body='animal:felix'), DocumentInput('plain.md', 'animal:felix')],
                    workspace=self.workspace, extensions=[name])
                self.assertEqual(result.documents[0].html, '<p><span>animal:felix</span></p>')
                self.assertEqual(result.documents[1].html, '')

    def test_languages_are_selected_per_document(self):
        documents = (enabled(), enabled('fr.md', ':felix', 'LinkedData: {version: 1, language: fr}'),
                     enabled('gb.md', ':felix', 'LinkedData: {version: 1, language: en-GB}'),
                     enabled('en-name.md', '[Felix](:felix)'),
                     enabled('fr-name.md', '[Félix](:felix)', 'LinkedData: {version: 1, language: fr}'))
        result = self.compile(*documents)
        self.assertEqual([item.html for item in result.documents[:3]],
                         ['<p><span>Felix</span></p>', '<p><span>Félix</span></p>', '<p><span>Felix</span></p>'])

    def test_language_free_documents_share_untagged_names(self):
        metadata = 'LinkedData: {version: 1, prefixes: {"": "https://example.org/#"}}'
        result = compile_references([enabled(metadata=metadata),
                                     enabled('later.md', '[Felix](:felix)', metadata)])
        self.assertEqual(result.documents[0].html, '<p><span>Felix</span></p>')
        self.assertIsNone(result.documents[0].metadata.language)

    def test_metadata_priority_resolves_disagreeing_occurrence_wording(self):
        term = 'LinkedData: {version: 1, terms: {":felix": {labels: {en: Preferred}}}}'
        result = self.compile(enabled(), enabled('a.md', '[Felix](:felix)'),
                              enabled('b.md', '[The cat](:felix)', term))
        self.assertEqual(result.documents[0].html, '<p><span>Preferred</span></p>')
        self.assertIn('>Felix</a>', result.documents[1].html)
        self.assertIn('>The cat</a>', result.documents[2].html)

    def test_ambiguous_names_keep_token_and_source_evidence(self):
        result = self.compile(enabled(), enabled('a.md', '[Felix](:felix)'),
                              enabled('b.md', '[The cat](:felix)'))
        document = result.documents[0]
        self.assertEqual(document.html, '<p><span>:felix</span></p>')
        self.assertEqual(document.mentions[0].label.sources, ('a.md:link:1', 'b.md:link:1'))
        self.assertEqual([item.code for item in document.diagnostics], ['ambiguous_label'])

    def test_unsafe_label_text_stays_literal_and_cannot_add_mentions(self):
        result = self.compile(enabled(), enabled('names.md', '[&lt;b&gt; :garden](:felix)'))
        self.assertEqual(result.documents[0].html, '<p><span>&lt;b&gt; :garden</span></p>')
        self.assertEqual(len(result.documents[0].mentions), 1)

    def test_protected_link_wording_never_enters_the_shared_catalogue(self):
        for body in ('> [Felix](:felix)', '`[Felix](:felix)`', '[`Felix`](:felix)',
                     '[![Felix](cat.png)](:felix)', '[Felix](:felix){.ordinary}',
                     '<span>[Felix](:felix)</span>'):
            with self.subTest(body=body):
                result = self.compile(enabled(), enabled('names.md', body))
                self.assertEqual(result.documents[0].html, '<p><span>:felix</span></p>')

    def test_names_follow_rename_and_deletion_without_cached_state(self):
        before = self.compile(enabled(), enabled('names.md', '[Felix](:felix)'))
        after = self.compile(enabled(), enabled('names.md', '[Renamed](:felix)'))
        deleted = self.compile(enabled())
        self.assertEqual(before.documents[0].html, '<p><span>Felix</span></p>')
        self.assertEqual(after.documents[0].html, '<p><span>Renamed</span></p>')
        self.assertEqual(deleted.documents[0].html, '<p><span>:felix</span></p>')

    def test_all_analysis_uses_original_bodies_before_any_final_render(self):
        documents = (enabled(body=':felix'), DocumentInput('plain.md', 'Ordinary'),
                     enabled('names.md', '[Felix](:felix)'))
        seen = []
        original = markdown.Markdown.convert

        def convert(converter, body):
            seen.append(body)
            return original(converter, body)

        with patch.object(markdown.Markdown, 'convert', convert):
            self.compile(*documents)
        self.assertEqual(seen, [':felix', '[Felix](:felix)', ':felix', 'Ordinary', '[Felix](:felix)'])

    def test_reference_definitions_do_not_leak_between_documents(self):
        result = self.compile(enabled('a.md', '[Felix]\n\n[Felix]: :felix'),
                              enabled('b.md', '[Felix]'))
        self.assertEqual(result.documents[1].html, '<p>[Felix]</p>')
        self.assertEqual(result.documents[1].mentions, ())

    def test_one_shot_input_and_extension_iterators_work_for_all_passes(self):
        documents = (item for item in (enabled(), enabled('names.md', '[Felix](:felix)')))
        result = compile_references(documents, workspace=self.workspace,
                                     extensions=iter(DEFAULT_MARKDOWN_EXTENSIONS),
                                     extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
        self.assertEqual(result.documents[0].html, '<p><span>Felix</span></p>')
        self.assertEqual(len(result.documents), 2)

    def test_extension_settings_are_copied_before_each_pass(self):
        configs = {'pymdownx.arithmatex': {'generic': True}}
        seen = []
        original_analyse = compiler.collect_link_labels
        original_render = compiler.render_mentions

        def analyse(*args, **kwargs):
            seen.append(kwargs['extension_configs']['pymdownx.arithmatex']['generic'])
            result = original_analyse(*args, **kwargs)
            kwargs['extension_configs']['pymdownx.arithmatex']['generic'] = False
            return result

        def render(*args, **kwargs):
            seen.append(kwargs['extension_configs']['pymdownx.arithmatex']['generic'])
            return original_render(*args, **kwargs)

        with patch.object(compiler, 'collect_link_labels', analyse), patch.object(compiler, 'render_mentions', render):
            compile_references([enabled(), enabled('names.md', '[Felix](:felix)')],
                               workspace=self.workspace, extensions=['pymdownx.arithmatex'],
                               extension_configs=configs)
        self.assertEqual(seen, [True, True, True, True])
        self.assertEqual(configs, {'pymdownx.arithmatex': {'generic': True}})

    def test_configuration_snapshot_precedes_input_iteration(self):
        configs = {'pymdownx.arithmatex': {'generic': True}}

        def inputs():
            configs['pymdownx.arithmatex']['generic'] = False
            yield DocumentInput('ordinary.md', '$x$')

        result = compile_references(inputs(), extensions=['pymdownx.arithmatex'], extension_configs=configs)
        self.assertIn(r'\(x\)', result.documents[0].html)

    def test_results_and_inputs_are_immutable_snapshots(self):
        document = enabled()
        inputs = [document]
        result = self.compile(*inputs)
        inputs.clear()
        self.assertEqual(len(result.documents), 1)
        with self.assertRaises(FrozenInstanceError):
            document.body = 'Other'
        with self.assertRaises(FrozenInstanceError):
            result.documents = ()
        with self.assertRaises(FrozenInstanceError):
            result.documents[0].html = 'Other'

    def test_empty_batches_and_empty_bodies(self):
        result = compile_references([])
        self.assertEqual(result.documents, ())
        self.assertEqual(result.catalog.resolve(BASE + 'felix', ':felix').text, ':felix')
        result = self.compile(enabled(body=''), DocumentInput('plain.md', ''))
        self.assertEqual([item.html for item in result.documents], ['', ''])

    def test_paths_are_source_ids_or_text_never_file_reads(self):
        result = self.compile(DocumentInput('/does/not/exist.md', 'missing-file.md'))
        self.assertEqual(result.documents[0].html, '<p>missing-file.md</p>')


class TestCompilerDiagnostics(CompilerTests):
    def test_identical_link_diagnostics_are_not_duplicated_by_two_passes(self):
        document = self.compile(enabled(body='[Unknown](unknown:cat)')).documents[0]
        self.assertEqual(len(document.diagnostics), 1)
        self.assertIsInstance(document.diagnostics[0], LinkDiagnostic)
        self.assertEqual(document.diagnostics[0].source, 'early.md')

    def test_unknown_bare_prefix_diagnostic_is_kept(self):
        document = self.compile(enabled(body='unknown:cat')).documents[0]
        self.assertEqual(document.diagnostics[0].code, 'unknown_prefix')
        self.assertEqual(document.html, '<p>unknown:cat</p>')

    def test_html_fallbacks_keep_distinct_learning_and_rendering_diagnostics(self):
        document = self.compile(enabled(body='<span>raw</span> :felix [cat](:felix)')).documents[0]
        self.assertEqual([type(item) for item in document.diagnostics], [LabelDiagnostic, BareDiagnostic])
        self.assertTrue(all(item.code == 'raw_html' for item in document.diagnostics))
        self.assertEqual([item.kind for item in document.mentions], ['link'])
        self.assertTrue(document.html.startswith('<p><span>raw</span> :felix <a href='))
        clean = self.compile(enabled(body=':felix\n\n<span>raw</span>')).documents[0]
        self.assertEqual([item.kind for item in clean.mentions], ['bare'])
        self.assertEqual(clean.diagnostics, ())

    def test_markdown_html_learning_fallback_does_not_discard_metadata_labels(self):
        metadata = 'LinkedData: {version: 1, terms: {":felix": {labels: {en: Felix}}}}'
        document = self.compile(enabled(body='<div markdown="1">\n:felix [the cat](:felix)\n</div>',
                                         metadata=metadata)).documents[0]
        self.assertEqual(len(document.diagnostics), 1)
        self.assertIsInstance(document.diagnostics[0], LabelDiagnostic)
        self.assertIn('<span>Felix</span>', document.html)

    def test_diagnostics_preserve_document_scope(self):
        result = self.compile(enabled('a.md', '[Unknown](unknown:cat)'),
                              enabled('b.md', '[Unknown](unknown:cat)'))
        self.assertEqual([item.diagnostics[0].source for item in result.documents], ['a.md', 'b.md'])


class TestCompilerFailures(CompilerTests):
    def test_duplicate_sources_fail_before_metadata_or_body_analysis(self):
        for documents in ((enabled(), enabled()), (DocumentInput('same.md', 'a'), enabled('same.md'))):
            with self.subTest(documents=documents), patch.object(compiler, 'load_document_metadata') as loader:
                with self.assertRaisesRegex(ValueError, 'duplicate document source'):
                    self.compile(*documents)
                loader.assert_not_called()

    def test_invalid_metadata_fails_before_any_body_analysis(self):
        with patch.object(compiler, 'collect_link_labels') as analyse:
            with self.assertRaises(MetadataError) as caught:
                self.compile(enabled(), enabled('bad.md', '', 'LinkedData: {version: true}'))
            analyse.assert_not_called()
        self.assertEqual(caught.exception.source, 'bad.md:metadata')

    def test_duplicate_yaml_fields_keep_header_locations(self):
        with self.assertRaises(MetadataError) as caught:
            self.compile(enabled(metadata='LinkedData:\n  version: 1\n  version: 1'))
        self.assertEqual((caught.exception.line, caught.exception.column), (3, 3))
        self.assertIn('early.md:metadata:2:3', str(caught.exception))

    def test_explicit_invalid_link_in_later_document_stops_before_final_render(self):
        with patch.object(compiler, 'render_mentions') as render:
            with self.assertRaises(MarkdownLinkError) as caught:
                self.compile(enabled(), enabled('bad.md', '[Cat](unknown:cat){.entity}'))
            render.assert_not_called()
        self.assertEqual(caught.exception.source, 'bad.md')

    def test_preferred_conflicts_fail_before_final_render_even_for_unused_language(self):
        first = 'LinkedData: {version: 1, terms: {":felix": {labels: {fr: Félix}}}}'
        second = first.replace('Félix', 'Autre')
        with patch.object(compiler, 'render_mentions') as render:
            with self.assertRaises(LabelConflictError) as caught:
                self.compile(enabled(), enabled('a.md', '', first), enabled('b.md', '', second))
            render.assert_not_called()
        self.assertEqual(caught.exception.language, 'fr')
        self.assertEqual(len(caught.exception.sources), 2)

    def test_bare_resolution_error_during_render_returns_no_partial_batch(self):
        valid = 'LinkedData: {version: 1, prefixes: {"": "https://example.org/#"}}'
        with self.assertRaises(MarkdownBareError) as caught:
            compile_references([enabled('good.md', ':felix', valid), enabled('bad.md')])
        self.assertEqual(caught.exception.source, 'bad.md')

    def test_enabled_sentence_modes_are_rejected_before_body_analysis(self):
        workspace = load_workspace(WORKSPACE + '''sentence_triples:
  relations: {"ont:locatedIn": {phrases: ["is in"]}}
''', source='workspace.yaml')
        for mode in ('marked', 'registered_phrases'):
            metadata = 'LinkedData: {version: 1, sentence_triples: {mode: ' + mode + '}}'
            with self.subTest(mode=mode), patch.object(compiler, 'collect_link_labels') as analyse:
                with self.assertRaisesRegex(CompilationError, 'triple extraction') as caught:
                    self.compile(enabled('sentence.md', ':felix is in :garden.', metadata), workspace=workspace)
                analyse.assert_not_called()
                self.assertEqual(caught.exception.source, 'sentence.md')

    def test_workspace_relation_configuration_alone_does_not_enable_sentences(self):
        workspace = load_workspace(WORKSPACE + '''sentence_triples:
  relations: {"ont:locatedIn": {phrases: ["is in"]}}
''', source='workspace.yaml')
        document = self.compile(enabled(body=':felix is in :garden.'), workspace=workspace).documents[0]
        self.assertIsNone(document.metadata.sentence_mode)
        self.assertEqual(len(document.mentions), 2)
        self.assertNotIn('property=', document.html)

    def test_predicate_markers_keep_existing_unsupported_syntax_error(self):
        with self.assertRaisesRegex(MarkdownLinkError, 'predicate markers require sentence extraction'):
            self.compile(enabled(body='[Felix](:felix) [is in](ont:locatedIn){.predicate} [garden](:garden).'))

    def test_invalid_input_types_are_rejected(self):
        for value in ('document.md', {}, None, False):
            with self.subTest(value=value), self.assertRaises(TypeError):
                compile_references([value])
        with self.assertRaises(TypeError):
            compile_references([], workspace={})

    def test_invalid_snapshot_fields_are_rejected(self):
        for source in ('', ' ', None, 1):
            with self.subTest(source=source), self.assertRaises(ValueError):
                DocumentInput(source, '')
        for body in (None, 1, b'text'):
            with self.subTest(body=body), self.assertRaises(TypeError):
                DocumentInput('doc', body)
        for metadata in ({'LinkedData': {'version': 1}}, b'header', 1):
            with self.subTest(metadata=metadata), self.assertRaises(TypeError):
                DocumentInput('doc', '', metadata)

    def test_extension_instances_and_invalid_profiles_are_rejected(self):
        for extensions in ([Extension()], [None], [''], [' '], 'tables'):
            with self.subTest(extensions=extensions), self.assertRaises(TypeError):
                compile_references([], extensions=extensions)
        with self.assertRaises(TypeError):
            compile_references([], extension_configs=[])

    def test_failed_batch_does_not_contaminate_next_call(self):
        with self.assertRaises(MarkdownLinkError):
            self.compile(enabled('a.md', '[Learned](:felix)'), enabled('bad.md', '[Cat](:bad/path)'))
        self.assertEqual(self.compile(enabled()).documents[0].html, '<p><span>:felix</span></p>')

    def test_render_failure_does_not_contaminate_next_call(self):
        with self.assertRaises(MarkdownBareError):
            compile_references([enabled(body=':felix')])
        self.assertEqual(self.compile(enabled()).documents[0].html, '<p><span>:felix</span></p>')


if __name__ == '__main__':
    unittest.main()
