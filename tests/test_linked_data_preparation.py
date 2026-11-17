'''Shared label preparation across reference and sentence documents.'''
import itertools
import subprocess
import sys
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

from markdown.extensions import Extension

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from oxie_linked_data.analysis import StatementAnalysisError
from oxie_linked_data.compiler import CompilationError, DocumentInput, compile_references
from oxie_linked_data.labels import LabelConflictError
from oxie_linked_data.metadata import MetadataError, PrefixOverride
from oxie_linked_data.preparation import prepare_catalog
from oxie_linked_data.python_markdown import LinkDiagnostic, MarkdownLinkError
from oxie_linked_data.python_markdown_labels import LabelDiagnostic, collect_link_labels
from oxie_linked_data.rendering import render_statements
from oxie_linked_data.workspace import load_workspace
import oxie_linked_data.preparation as preparation


BASE = 'https://example.org/#'
PREDICATE = 'https://example.org/vocab#locatedIn'
HEADER = 'LinkedData: {version: 1}'
SENTENCES = 'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}'
WORKSPACE = '''version: 1
language: en
prefixes: {"": "https://example.org/#", animal: "https://example.org/#", ont: "https://example.org/vocab#"}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in, is located in]}
'''
PROFILES = (
    {},
    dict(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
         extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS),
)


def document(source='names.md', body='[Felix](:felix)', metadata=HEADER):
    return DocumentInput(source, body, metadata)


class TestCatalogPreparation(unittest.TestCase):
    def setUp(self):
        self.workspace = load_workspace(WORKSPACE, source='workspace.yaml')
        self.claim = document('claim.md', ':felix is in :garden.', SENTENCES)

    def prepare(self, *documents, **options):
        return prepare_catalog(documents, workspace=self.workspace, **options)

    def choice(self, prepared, name='felix', language='en'):
        return prepared.catalog.resolve(BASE + name, ':' + name, language)

    def test_later_bound_title_labels_statement_without_changing_assertions(self):
        names = document(metadata='Title: Felix\nLinkedData: {version: 1, subject: ":felix"}')
        for profile in PROFILES:
            with self.subTest(profile=profile):
                before = render_statements(self.claim, workspace=self.workspace, **profile)
                batch = self.prepare(self.claim, names, **profile)
                after = render_statements(self.claim, workspace=self.workspace,
                                          labels=batch.catalog, **profile)
                self.assertEqual(after.html, '<p><span>Felix</span> is in <span>:garden</span>.</p>')
                self.assertEqual(after.assertions, before.assertions)
                self.assertEqual(after.analysis.candidates, before.analysis.candidates)
                self.assertEqual(after.analysis.diagnostics, before.analysis.diagnostics)
                self.assertEqual(after.assertions[0].triple.predicate, PREDICATE)
                self.assertEqual(self.choice(batch).sources, ('names.md:metadata:1:8',))

    def test_marked_sentence_supplies_entity_labels_but_not_predicate_wording(self):
        body = '[**Felix**](:felix) [is in](ont:locatedIn){.predicate} [the garden](:garden).'
        for mode in ('marked', 'registered_phrases'):
            names = document(body=body, metadata=SENTENCES.replace('registered_phrases', mode))
            for profile in PROFILES:
                with self.subTest(mode=mode, profile=profile):
                    batch = self.prepare(self.claim, names, **profile)
                    result = render_statements(self.claim, workspace=self.workspace,
                                               labels=batch.catalog, **profile)
                    self.assertEqual(result.html, '<p><span>Felix</span> is in <span>the garden</span>.</p>')
                    self.assertEqual(self.choice(batch, 'garden').sources, ('names.md:link:3',))
                    self.assertEqual(batch.catalog.resolve(PREDICATE, 'ont:locatedIn', 'en').text,
                                     'ont:locatedIn')

    def test_document_order_does_not_select_a_name(self):
        docs = (self.claim, document('a.md'), document('b.md', '[*Felix*](:felix)'))
        for order in itertools.permutations(docs):
            batch = self.prepare(*order)
            self.assertEqual(tuple(item.document for item in batch.documents), order)
            self.assertEqual(self.choice(batch).text, 'Felix')
            self.assertEqual(self.choice(batch).sources, ('a.md:link:1', 'b.md:link:1'))

    def test_workspace_preferred_label_wins_over_titles_and_links(self):
        workspace = load_workspace(WORKSPACE + 'terms: {":felix": {labels: {en: Preferred}}}',
                                    source='workspace.yaml')
        title = document(metadata='Title: Title\nLinkedData: {version: 1, subject: ":felix"}')
        batch = prepare_catalog([title], workspace=workspace)
        self.assertEqual(self.choice(batch).text, 'Preferred')

    def test_local_preferred_label_wins_over_authored_link(self):
        names = document(metadata='LinkedData: {version: 1, terms: {":felix": {labels: {en: Cat}}}}')
        self.assertEqual(self.choice(self.prepare(names)).text, 'Cat')

    def test_unopted_documents_do_not_learn_even_with_a_workspace(self):
        for header in (None, '', 'Title: Felix', 'linkeddata: {version: 1}'):
            with self.subTest(header=header):
                names = document(body='[Felix](:felix) [is in](unknown:bad){.predicate}', metadata=header)
                batch = self.prepare(self.claim, names)
                self.assertEqual(self.choice(batch).text, ':felix')
                self.assertIsNone(batch.documents[1].metadata)
                self.assertEqual(batch.documents[1].diagnostics, ())

    def test_omitted_documents_supply_no_labels(self):
        names = document()
        self.assertEqual(self.choice(self.prepare(self.claim)).text, ':felix')
        self.assertEqual(self.choice(self.prepare(self.claim, names)).text, 'Felix')

    def test_protected_and_ordinary_content_supply_no_labels(self):
        for body in ('`[Felix](:felix)`', '> [Felix](:felix)', '![Felix](:felix)',
                     '[Felix](:felix){.ordinary}', '[Felix](https://example.org/#felix)',
                     '[![Felix](cat.png)](:felix)', '```markdown\n[Felix](:felix)\n```'):
            with self.subTest(body=body):
                batch = self.prepare(document(body=body), **PROFILES[1])
                self.assertEqual(self.choice(batch).text, ':felix')

    def test_raw_html_disables_body_learning_but_retains_metadata_labels(self):
        names = document(body='<span>raw</span> [Felix](:felix)',
                         metadata='Title: Cat\nLinkedData: {version: 1, subject: ":felix"}')
        for profile in PROFILES:
            batch = self.prepare(names, **profile)
            self.assertEqual(self.choice(batch).text, 'Cat')
            self.assertEqual(batch.documents[0].diagnostics[-1].code, 'raw_html')
            bare = self.prepare(document(body=names.body), **profile)
            self.assertEqual(self.choice(bare).text, ':felix')

    def test_aliases_and_local_prefix_overrides_use_expanded_identity(self):
        other = document('other.md', '[Other](:felix)',
                         'LinkedData: {version: 1, prefixes: {"": "https://other.example/#"}}')
        batch = self.prepare(document(body='[Felix](animal:felix)'), other)
        self.assertEqual(self.choice(batch).text, 'Felix')
        self.assertEqual(batch.catalog.resolve('https://other.example/#felix', ':felix', 'en').text,
                         'Other')
        self.assertIsInstance(batch.documents[1].diagnostics[0], PrefixOverride)
        self.assertEqual(self.workspace.namespaces.expand(':felix'), BASE + 'felix')

    def test_language_buckets_do_not_depend_on_document_order(self):
        french = document('fr.md', '[Félix](:felix)', 'LinkedData: {version: 1, language: fr}')
        batch = self.prepare(french, document())
        self.assertEqual(self.choice(batch).text, 'Felix')
        self.assertEqual(self.choice(batch, language='fr').text, 'Félix')
        self.assertEqual(batch.catalog.resolve(BASE + 'felix', ':felix', 'de', 'en').text, 'Felix')

    def test_no_workspace_and_no_language_use_untagged_labels(self):
        names = document(metadata='LinkedData: {version: 1, prefixes: {"": "https://example.org/#"}}')
        batch = prepare_catalog([names])
        self.assertIsNone(batch.documents[0].metadata.language)
        self.assertEqual(self.choice(batch).text, 'Felix')

    def test_edits_and_deletions_rebuild_without_mutating_previous_catalogue(self):
        before = self.prepare(document())
        edited = self.prepare(document(body='[Cat](:felix)'))
        deleted = self.prepare()
        self.assertEqual(self.choice(before).text, 'Felix')
        self.assertEqual(self.choice(edited).text, 'Cat')
        self.assertEqual(self.choice(deleted).text, ':felix')

    def test_ambiguous_occurrence_labels_keep_identifier_and_sources(self):
        batch = self.prepare(document('a.md'), document('b.md', '[Cat](:felix)'))
        choice = self.choice(batch)
        self.assertTrue(choice.ambiguous)
        self.assertEqual(choice.text, ':felix')
        self.assertEqual(choice.sources, ('a.md:link:1', 'b.md:link:1'))

    def test_generated_label_text_is_never_learned_as_a_reference(self):
        names = document(body=':felix', metadata='LinkedData: {version: 1, terms: '
                         '{":felix": {labels: {en: "[Invented](:ghost)"}}}}')
        batch = self.prepare(names)
        self.assertEqual(self.choice(batch).text, '[Invented](:ghost)')
        self.assertEqual(self.choice(batch, 'ghost').sources, ())
        self.assertEqual(self.choice(batch, 'ghost').text, ':ghost')

    def test_empty_batch_can_still_supply_workspace_labels(self):
        workspace = load_workspace(WORKSPACE + 'terms: {":felix": {labels: {en: Felix}}}',
                                    source='workspace.yaml')
        batch = prepare_catalog([], workspace=workspace)
        self.assertEqual(batch.documents, ())
        self.assertEqual(self.choice(batch).text, 'Felix')

    def test_collection_diagnostics_keep_source_and_order(self):
        names = document(body='[Unknown](unknown:cat) <span>raw</span>',
                         metadata='LinkedData: {version: 1, prefixes: {"": "https://other.example/#"}}')
        diagnostics = self.prepare(names).documents[0].diagnostics
        self.assertEqual(tuple(type(item) for item in diagnostics),
                         (PrefixOverride, LinkDiagnostic, LabelDiagnostic))
        self.assertEqual(diagnostics[1].source, 'names.md')
        self.assertEqual(diagnostics[1].link_index, 1)

    def test_metadata_is_separate_from_colon_leading_body(self):
        for extension in ('meta', 'markdown.extensions.meta', 'markdown.extensions.meta:MetaExtension'):
            with self.subTest(extension=extension):
                batch = self.prepare(document(body='Note: [Felix](:felix)'), extensions=[extension])
                self.assertEqual(self.choice(batch).text, 'Felix')

    def test_generators_are_consumed_once_and_original_snapshots_retained(self):
        names = document()
        batch = prepare_catalog(iter([names]), workspace=self.workspace,
                                extensions=iter(DEFAULT_MARKDOWN_EXTENSIONS))
        self.assertIs(batch.documents[0].document, names)
        self.assertEqual(names.body, '[Felix](:felix)')
        with self.assertRaises(FrozenInstanceError):
            batch.documents = ()
        with self.assertRaises(FrozenInstanceError):
            batch.documents[0].document = self.claim

    def test_missing_header_does_not_invoke_yaml_or_markdown(self):
        with patch.object(preparation, 'load_document_metadata', side_effect=AssertionError('YAML')):
            with patch.object(preparation, '_collect_link_labels', side_effect=AssertionError('Markdown')):
                batch = self.prepare(document(metadata=None))
        self.assertIsNone(batch.documents[0].metadata)

    def test_duplicate_sources_fail_before_loading_or_collection(self):
        with patch.object(preparation, 'load_document_metadata', side_effect=AssertionError('loaded')):
            with self.assertRaisesRegex(ValueError, 'duplicate document source'):
                self.prepare(document(), document(body='invalid'))

    def test_invalid_document_types_fail_before_loading(self):
        with patch.object(preparation, 'load_document_metadata', side_effect=AssertionError('loaded')):
            for invalid in ('body', {}, None):
                with self.subTest(invalid=invalid), self.assertRaises(TypeError):
                    self.prepare(document(), invalid)

    def test_invalid_options_are_rejected(self):
        for options in ({'workspace': {}}, {'extensions': 'extra'}, {'extensions': ['']},
                        {'extensions': [Extension()]}, {'extension_configs': []}):
            with self.subTest(options=options), self.assertRaises(TypeError):
                prepare_catalog([], **options)

    def test_late_metadata_error_prevents_body_collection(self):
        with patch.object(preparation, '_collect_link_labels', side_effect=AssertionError('parsed')):
            with self.assertRaises(MetadataError) as caught:
                self.prepare(document(), document('bad.md', '', 'LinkedData: {version: 2}'))
        self.assertEqual(caught.exception.source, 'bad.md:metadata')

    def test_late_link_error_is_fatal_and_keeps_source(self):
        with self.assertRaises(MarkdownLinkError) as caught:
            self.prepare(document(), document('bad.md', '[Bad](missing:cat){.entity}'))
        self.assertEqual(caught.exception.source, 'bad.md')

    def test_preferred_conflict_fails_without_mutating_an_earlier_result(self):
        def named(source, label):
            return document(source, '', 'LinkedData: {version: 1, terms: '
                            '{":felix": {labels: {en: ' + label + '}}}}')
        before = self.prepare(named('first.md', 'Felix'))
        with self.assertRaises(LabelConflictError):
            self.prepare(named('first.md', 'Felix'), named('second.md', 'Cat'))
        self.assertEqual(self.choice(before).text, 'Felix')

    def test_reference_compiler_still_rejects_sentence_modes(self):
        self.prepare(self.claim)
        with self.assertRaises(CompilationError):
            compile_references([self.claim], workspace=self.workspace)

    def test_public_link_collector_still_rejects_predicates(self):
        with self.assertRaises(MarkdownLinkError):
            collect_link_labels('[is in](ont:locatedIn){.predicate}', self.workspace.namespaces,
                                source='names.md')

    def test_reference_only_documents_still_reject_predicates(self):
        with self.assertRaises(MarkdownLinkError):
            self.prepare(document(body='[is in](ont:locatedIn){.predicate}'))

    def test_invalid_predicate_links_fail_even_when_sentence_mode_is_enabled(self):
        for body in ('[is in](missing:bad){.predicate}',
                     '[is in](ont:locatedIn){.entity .predicate}',
                     '[is in](ont:locatedIn){.ordinary .predicate}',
                     '[is in](ont:locatedIn){.predicate .predicate}',
                     '[is in](ont:locatedIn){.predicate href=":other"}'):
            with self.subTest(body=body), self.assertRaises(MarkdownLinkError):
                self.prepare(document(body=body, metadata=SENTENCES))

    def test_collection_does_not_certify_sentence_grammar(self):
        invalid = document(body='[Felix](:felix) [is in](ont:locatedIn){.predicate} [garden](:garden)',
                           metadata=SENTENCES)
        batch = self.prepare(invalid)
        self.assertEqual(self.choice(batch).text, 'Felix')
        with self.assertRaises(StatementAnalysisError):
            render_statements(invalid, workspace=self.workspace, labels=batch.catalog)

    def test_overwritten_predicate_roles_cannot_be_learned_as_entity_labels(self):
        for attrs in ('.predicate class=entity', '.entity class=predicate',
                      '.ordinary class=predicate', '.predicate class=predicate'):
            with self.subTest(attrs=attrs), self.assertRaisesRegex(ValueError, 'overwrote predicate'):
                self.prepare(document(body='[is in](ont:locatedIn){' + attrs + '}', metadata=SENTENCES))

    def test_original_link_wording_and_predicates_remain_unchanged_when_rendered(self):
        marked = document(body='[**the cat**](:felix) [is in](ont:locatedIn){.predicate} :garden.',
                          metadata=SENTENCES)
        title = document('title.md', '', 'Title: Felix\nLinkedData: {version: 1, subject: ":felix"}')
        batch = self.prepare(marked, title)
        result = render_statements(marked, workspace=self.workspace, labels=batch.catalog)
        self.assertIn('<strong>the cat</strong>', result.html)
        self.assertNotIn('Felix', result.html)
        self.assertEqual(result.assertions[0].triple.predicate, PREDICATE)

    def test_extension_settings_are_isolated_between_collection_calls(self):
        settings = {'example': {'nested': ['original']}}
        from oxie_linked_data.python_markdown_labels import MarkdownLinkLabels
        seen = []
        def collect(*args, **kwargs):
            seen.append(list(kwargs['extension_configs']['example']['nested']))
            kwargs['extension_configs']['example']['nested'].append('mutated')
            return MarkdownLinkLabels((), ())
        with patch.object(preparation, '_collect_link_labels', side_effect=collect):
            self.prepare(document('a.md'), document('b.md'), extension_configs=settings)
        self.assertEqual(seen, [['original'], ['original']])
        self.assertEqual(settings, {'example': {'nested': ['original']}})

    def test_configuration_is_captured_before_document_generator_runs(self):
        settings = {'example': {'nested': ['original']}}
        profile = ['meta']
        def documents():
            settings['example']['nested'].append('changed')
            profile.append('missing_extension')
            yield document()
        batch = prepare_catalog(documents(), workspace=self.workspace, extensions=profile,
                                extension_configs=settings)
        self.assertEqual(self.choice(batch).text, 'Felix')

    def test_module_import_does_not_require_markdown_yaml_or_oxie(self):
        root = Path(__file__).resolve().parents[1]
        code = ('import sys; sys.path.insert(0, ' + repr(str(root)) + '); '
                'import oxie_linked_data.preparation; '
                'assert not any(name in sys.modules for name in ("markdown", "yaml", "oxie"))')
        subprocess.run([sys.executable, '-I', '-S', '-B', '-c', code], check=True,
                       capture_output=True, text=True)
