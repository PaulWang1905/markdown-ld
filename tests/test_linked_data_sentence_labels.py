'''Controlled entity display choices without changing source semantics.'''
import itertools
import subprocess
import sys
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

from oxie_linked_data.labels import LabelCandidate, LabelCatalog, LabelKind
from oxie_linked_data.namespaces import NamespaceError
from oxie_linked_data.sentence_labels import SENTENCE_LABEL_PROFILE, select_sentence_label


BASE = 'https://example.org/#'
IRI = BASE + 'felix'
VOCAB = 'https://example.org/vocab#'


def candidate(text='Felix', *, iri=IRI, language='en', kind=LabelKind.PREFERRED,
              source='workspace.yaml:5:7'):
    return LabelCandidate(iri, text, language, kind, source)


def select(text='Felix', *, spelling=':felix'):
    return select_sentence_label(IRI, spelling, labels=LabelCatalog([candidate(text)]), language='en')


class TestSentenceLabelSelection(unittest.TestCase):
    def test_missing_label_keeps_exact_identifier_without_a_diagnostic(self):
        result = select_sentence_label(IRI, 'animals:felix', labels=LabelCatalog(), language='en')
        self.assertEqual((result.iri, result.spelling, result.text), (IRI, 'animals:felix', 'animals:felix'))
        self.assertEqual(result.selection.sources, ())
        self.assertFalse(result.selection.ambiguous)
        self.assertIsNone(result.diagnostic)
        self.assertEqual(result.profile, SENTENCE_LABEL_PROFILE)

    def test_supported_label_retains_identity_spelling_and_declaration_source(self):
        result = select()
        self.assertEqual((result.iri, result.spelling, result.text), (IRI, ':felix', 'Felix'))
        self.assertEqual(result.selection.text, 'Felix')
        self.assertEqual(result.selection.sources, ('workspace.yaml:5:7',))
        self.assertIsNone(result.diagnostic)

    def test_catalogue_priority_is_used_before_display_validation(self):
        for kind in LabelKind:
            with self.subTest(kind=kind):
                labels = LabelCatalog([candidate(item.name, kind=item, source=item.name)
                                       for item in LabelKind if item >= kind])
                result = select_sentence_label(IRI, ':felix', labels=labels, language='en')
                self.assertEqual(result.text, kind.name)
                self.assertEqual(result.selection.sources, (kind.name,))

    def test_document_language_precedes_workspace_language_and_priority(self):
        labels = LabelCatalog([candidate('Felix'), candidate('Félix', language='fr',
                                                            kind=LabelKind.OCCURRENCE)])
        result = select_sentence_label(IRI, ':felix', labels=labels, language='fr', workspace_language='en')
        self.assertEqual(result.text, 'Félix')

    def test_workspace_language_is_used_when_document_language_has_no_label(self):
        result = select_sentence_label(IRI, ':felix', labels=LabelCatalog([candidate()]),
                                       language='de', workspace_language='en')
        self.assertEqual(result.text, 'Felix')

    def test_und_bucket_is_used_after_document_and_workspace_languages(self):
        labels = LabelCatalog([candidate('Neutral', language='und')])
        result = select_sentence_label(IRI, ':felix', labels=labels, language='fr', workspace_language='de')
        self.assertEqual(result.text, 'Neutral')

    def test_unrequested_language_and_regional_parent_are_not_guessed(self):
        labels = LabelCatalog([candidate()])
        for language in (None, 'fr', 'en-GB'):
            with self.subTest(language=language):
                result = select_sentence_label(IRI, ':felix', labels=labels, language=language)
                self.assertEqual(result.text, ':felix')
                self.assertIsNone(result.diagnostic)

    def test_language_lookup_is_case_insensitive_without_translating_text(self):
        labels = LabelCatalog([candidate('FÉLIX', language='EN')])
        result = select_sentence_label(IRI, ':felix', labels=labels, language='En')
        self.assertEqual(result.text, 'FÉLIX')

    def test_ambiguity_keeps_identifier_and_all_sources_without_lower_fallback(self):
        labels = LabelCatalog([candidate('Felix', kind=LabelKind.TITLE, source='a.md'),
                               candidate('The cat', kind=LabelKind.TITLE, source='b.md'),
                               candidate('Lower', kind=LabelKind.OCCURRENCE),
                               candidate('Autre', language='fr')])
        result = select_sentence_label(IRI, 'animals:felix', labels=labels,
                                       language='en', workspace_language='fr')
        self.assertEqual(result.text, 'animals:felix')
        self.assertTrue(result.selection.ambiguous)
        self.assertEqual(result.selection.sources, ('a.md', 'b.md'))
        self.assertIsNotNone(result.diagnostic)
        self.assertEqual(result.diagnostic.code, 'ambiguous_label')

    def test_unsupported_strong_label_does_not_fall_through_to_weaker_label(self):
        labels = LabelCatalog([candidate('Dr. Felix'), candidate('Felix', kind=LabelKind.TITLE)])
        result = select_sentence_label(IRI, ':felix', labels=labels, language='en')
        self.assertEqual(result.text, ':felix')
        self.assertEqual(result.selection.text, 'Dr. Felix')
        self.assertEqual(result.diagnostic.code, 'unsupported_sentence_label')

    def test_unsupported_document_language_label_does_not_fall_through_to_another_language(self):
        labels = LabelCatalog([candidate('Dr. Felix'), candidate('Félix', language='fr'),
                               candidate('Neutral', language='und')])
        result = select_sentence_label(IRI, ':felix', labels=labels, language='en', workspace_language='fr')
        self.assertEqual(result.text, ':felix')
        self.assertEqual(result.diagnostic.code, 'unsupported_sentence_label')

    def test_compact_aliases_select_by_expanded_identity(self):
        labels = LabelCatalog([candidate()])
        for spelling in (':felix', 'animals:felix', 'different:local'):
            with self.subTest(spelling=spelling):
                result = select_sentence_label(IRI, spelling, labels=labels, language='en')
                self.assertEqual((result.iri, result.spelling, result.text), (IRI, spelling, 'Felix'))

    def test_exact_iri_spelling_is_not_normalized_for_lookup(self):
        labels = LabelCatalog([candidate()])
        for iri in ('https://EXAMPLE.org/#felix', BASE + 'Felix', BASE + '%66elix'):
            with self.subTest(iri=iri):
                result = select_sentence_label(iri, ':felix', labels=labels, language='en')
                self.assertEqual(result.iri, iri)
                self.assertEqual(result.text, ':felix')

    def test_duplicate_declarations_keep_deterministic_unique_provenance(self):
        values = [candidate(source='b.md'), candidate(source='a.md'), candidate(source='a.md')]
        results = [select_sentence_label(IRI, ':felix', labels=LabelCatalog(order), language='en')
                   for order in itertools.permutations(values)]
        self.assertTrue(all(result == results[0] for result in results))
        self.assertEqual(results[0].selection.sources, ('a.md', 'b.md'))


class TestSentenceLabelProfile(unittest.TestCase):
    def test_unicode_names_numbers_and_supported_punctuation_are_preserved(self):
        for text in ('Félix', '猫', 'Αλέξανδρος', 'محمد', 'किरण', 'Felix ٢', 'Cat ½',
                     'Anne-Marie', 'Felix_Cat', "O'Connor", 'O’Connor', 'Cat: Felix'):
            with self.subTest(text=text):
                result = select(text)
                self.assertEqual(result.text, text)
                self.assertIsNone(result.diagnostic)

    def test_soft_wrapping_and_spacing_are_preserved_without_normalization(self):
        for text in (' Felix ', '\tFelix\t', 'Felix\nCat', 'Felix\r\nCat', 'Felix\rCat',
                     'Felix\u00a0Cat', 'Felix\u2003Cat', 'Felix  Cat'):
            with self.subTest(text=text):
                result = select(text)
                self.assertEqual(result.text, text)
                self.assertIsNone(result.diagnostic)

    def test_canonical_unicode_forms_remain_distinct_unmodified_text(self):
        composed, decomposed = select('Félix'), select('Fe\u0301lix')
        self.assertEqual(composed.text, 'Félix')
        self.assertEqual(decomposed.text, 'Fe\u0301lix')
        self.assertNotEqual(composed.text, decomposed.text)

    def test_structural_separators_use_id_fallback(self):
        for separator in ('\n\n', '\r\r', '\r\n \t\r\n', '\n \n', '\u2028', '\u2029'):
            with self.subTest(separator=repr(separator)):
                result = select('Felix' + separator + 'Cat')
                self.assertEqual(result.text, ':felix')
                self.assertEqual(result.diagnostic.code, 'unsupported_sentence_label')

    def test_controls_and_format_characters_use_id_fallback(self):
        for char in ('\x00', '\x0b', '\x0c', '\x1b', '\x7f', '\x85', '\u200b', '\u200d', '\u202e'):
            with self.subTest(char=repr(char)):
                result = select('Felix' + char + 'Cat')
                self.assertEqual(result.text, ':felix')
                self.assertIsNotNone(result.diagnostic)

    def test_periods_abbreviations_and_other_boundary_punctuation_use_id_fallback(self):
        for text in ('Dr. Felix', 'Felix. Bob', 'Felix?', 'Felix!', 'Felix…', 'Felix。',
                     'Cat 1.5', 'Felix, Cat', 'Felix; Cat', 'Felix/Cat', 'Felix (cat)',
                     'Felix — Cat', '“Felix”', 'Felix 🐈'):
            with self.subTest(text=text):
                result = select(text)
                self.assertEqual(result.text, ':felix')
                self.assertEqual(result.selection.text, text)
                self.assertEqual(result.diagnostic.code, 'unsupported_sentence_label')

    def test_markup_like_labels_are_not_parsed_or_partially_salvaged(self):
        for text in ('**Felix**', '[Felix](:other)', '<em>Felix</em>', '`Felix`',
                     '$Felix$', 'Felix &amp; Bob', 'Felix &#46;', '{.predicate}',
                     'Felix<!-- comment -->', 'Felix\\nCat'):
            with self.subTest(text=text):
                result = select(text)
                self.assertEqual(result.text, ':felix')
                self.assertEqual(result.selection.text, text)
                self.assertIsNotNone(result.diagnostic)

    def test_rejected_choice_keeps_its_exact_text_and_all_declaration_sources(self):
        labels = LabelCatalog([candidate('Dr. Felix', source='b.md'), candidate('Dr. Felix', source='a.md')])
        result = select_sentence_label(IRI, 'animals:felix', labels=labels, language='en')
        self.assertEqual(result.text, 'animals:felix')
        self.assertEqual(result.selection.text, 'Dr. Felix')
        self.assertEqual(result.selection.sources, ('a.md', 'b.md'))
        self.assertFalse(result.selection.ambiguous)
        self.assertIn('retaining the authored identifier', result.diagnostic.message)
        self.assertEqual(labels.resolve(IRI, ':felix', 'en').text, 'Dr. Felix')

    def test_identifier_like_label_is_opaque_text_without_recursive_lookup(self):
        labels = LabelCatalog([candidate(':garden'), candidate('Garden', iri=BASE + 'garden')])
        result = select_sentence_label(IRI, ':felix', labels=labels, language='en')
        self.assertEqual((result.iri, result.text), (IRI, ':garden'))
        self.assertIsNone(result.diagnostic)

    def test_phrase_looking_label_is_text_not_a_new_relationship(self):
        result = select('Felix is not in :shed')
        self.assertEqual(result.text, 'Felix is not in :shed')
        self.assertEqual(result.iri, IRI)
        self.assertIsNone(result.diagnostic)

    def test_result_selection_and_diagnostic_are_frozen(self):
        result = select('Dr. Felix')
        for record, field in ((result, 'text'), (result.selection, 'text'), (result.diagnostic, 'code')):
            with self.subTest(field=field):
                with self.assertRaises(FrozenInstanceError):
                    setattr(record, field, 'changed')


class TestSentenceLabelInputs(unittest.TestCase):
    def test_catalogue_must_be_supplied_explicitly(self):
        for labels in (None, [], {}, 'Felix'):
            with self.subTest(labels=labels):
                with self.assertRaises(TypeError):
                    select_sentence_label(IRI, ':felix', labels=labels)

    def test_identity_must_already_be_a_valid_expanded_iri(self):
        for iri in (None, '', ':felix', 'ont:Cat', '/cat', 'urn:cat:felix', 'https://example.org/a b'):
            with self.subTest(iri=iri):
                with self.assertRaises(NamespaceError):
                    select_sentence_label(iri, ':felix', labels=LabelCatalog())

    def test_fallback_requires_one_complete_unescaped_bare_identifier_even_with_a_label(self):
        for spelling in ('', ' ', ':felix.', '\\:felix', 'animals\\:felix', ':felix :garden',
                         ' :felix', ':felix ', 'cat', ':cat/other', '[:felix]', 'https://example.org/cat',
                         'urn:cat', 'http:cat', ':cat..', ':cat\n', ':cat🐈'):
            with self.subTest(spelling=spelling):
                with self.assertRaises(ValueError):
                    select(spelling=spelling)

    def test_nonstring_fallback_is_rejected(self):
        for spelling in (None, 1, b':felix', []):
            with self.subTest(spelling=spelling):
                with self.assertRaises(TypeError):
                    select(spelling=spelling)

    def test_supported_compact_spellings_survive_fallback_exactly(self):
        for spelling in (':felix', 'ANIMALS:Felix', ':猫', ':١', ':_cat', 'animal_ns:cat-2', ':Fe\u0301lix'):
            with self.subTest(spelling=spelling):
                result = select('Dr. Felix', spelling=spelling)
                self.assertEqual(result.text, spelling)
                self.assertEqual(result.spelling, spelling)

    def test_language_arguments_are_optional_nonempty_strings(self):
        for name in ('language', 'workspace_language'):
            for value in ('', ' ', False, 1, [], {}):
                with self.subTest(name=name, value=value):
                    with self.assertRaises(ValueError):
                        select_sentence_label(IRI, ':felix', labels=LabelCatalog(), **{name: value})

    def test_selector_runs_without_oxie_or_third_party_imports(self):
        root = Path(__file__).resolve().parents[1]
        code = f'''
import sys
sys.path.insert(0, {str(root)!r})
from oxie_linked_data.labels import LabelCandidate, LabelCatalog, LabelKind
from oxie_linked_data.sentence_labels import select_sentence_label
iri = {IRI!r}
catalog = LabelCatalog([LabelCandidate(iri, 'Dr. Felix', 'en', LabelKind.TITLE, 'cats.md')])
choice = select_sentence_label(iri, ':felix', labels=catalog, language='en')
assert choice.text == ':felix'
assert choice.selection.sources == ('cats.md',)
assert choice.diagnostic.code == 'unsupported_sentence_label'
for name in ('oxie', 'markdown', 'yaml', 'rdflib', 'pymdownx'):
    assert not any(module == name or module.startswith(name + '.') for module in sys.modules), name
'''
        result = subprocess.run([sys.executable, '-I', '-S', '-c', code],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class TestSentenceLabelIntegration(unittest.TestCase):
    def setUp(self):
        from oxie_linked_data.workspace import load_workspace
        self.workspace = load_workspace('''version: 1
language: en
prefixes: {"": "https://example.org/#", ont: "https://example.org/vocab#"}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in]}
''', source='workspace.yaml')

    def document(self, title='Felix', source='later.md', extra=''):
        from oxie_linked_data.metadata import load_document_metadata
        return load_document_metadata(f'''Title: "{title}"
LinkedData:
  version: 1
  subject: ":felix"
{extra}''', source=source, workspace=self.workspace)

    def test_later_document_titles_work_in_either_collection_order(self):
        from oxie_linked_data.collection import collect_labels
        from oxie_linked_data.metadata import load_document_metadata
        early = load_document_metadata('LinkedData: {version: 1}', source='early.md', workspace=self.workspace)
        later = self.document()
        for order in ((early, later), (later, early)):
            with self.subTest(order=[item.source for item in order]):
                labels = collect_labels(order, workspace=self.workspace)
                result = select_sentence_label(IRI, ':felix', labels=labels, language=early.language)
                self.assertEqual(result.text, 'Felix')
                self.assertEqual(result.selection.sources, (later.title_label.source,))

    def test_later_authored_link_can_supply_a_safe_occurrence_label(self):
        from oxie_linked_data.collection import collect_labels
        from oxie_linked_data.python_markdown_labels import collect_link_labels
        learned = collect_link_labels('[**Felix**](:felix)', self.workspace.namespaces,
                                      source='later.md', language='en')
        labels = collect_labels(workspace=self.workspace, occurrence_labels=learned.labels)
        result = select_sentence_label(IRI, ':felix', labels=labels, language='en')
        self.assertEqual(result.text, 'Felix')
        self.assertEqual(result.selection.sources, (learned.labels[0].source,))

    def test_later_abbreviated_link_label_is_retained_for_review_but_not_substituted(self):
        from oxie_linked_data.collection import collect_labels
        from oxie_linked_data.python_markdown_labels import collect_link_labels
        learned = collect_link_labels('[Dr. Felix](:felix)', self.workspace.namespaces,
                                      source='later.md', language='en')
        labels = collect_labels(workspace=self.workspace, occurrence_labels=learned.labels)
        result = select_sentence_label(IRI, ':felix', labels=labels, language='en')
        self.assertEqual(result.text, ':felix')
        self.assertEqual(result.selection.text, 'Dr. Felix')
        self.assertEqual(result.diagnostic.code, 'unsupported_sentence_label')

    def test_rebuilding_after_add_rename_remove_does_not_reuse_old_display_text(self):
        from oxie_linked_data.collection import collect_labels
        cases = [((), ':felix'), ((self.document(),), 'Felix'),
                 ((self.document('Félix'),), 'Félix'), ((self.document('Dr. Felix'),), ':felix'),
                 ((), ':felix')]
        for documents, expected in cases:
            with self.subTest(expected=expected):
                labels = collect_labels(documents, workspace=self.workspace)
                result = select_sentence_label(IRI, ':felix', labels=labels, language='en')
                self.assertEqual((result.iri, result.text), (IRI, expected))

    def test_rebound_namespace_uses_its_own_entity_label(self):
        from oxie_linked_data.collection import collect_labels
        original = self.document()
        rebound = self.document('Another cat', 'other.md', '  prefixes: {"": "https://other.example/#"}\n')
        labels = collect_labels((original, rebound), workspace=self.workspace)
        for context, expected in ((original, 'Felix'), (rebound, 'Another cat')):
            with self.subTest(source=context.source):
                iri = context.namespaces.expand(':felix')
                result = select_sentence_label(iri, ':felix', labels=labels, language=context.language)
                self.assertEqual((result.iri, result.text), (iri, expected))

    def test_assertion_identity_and_provenance_survive_safe_unsafe_and_missing_labels(self):
        from oxie_linked_data.analysis import analyze_statements
        from oxie_linked_data.compiler import DocumentInput
        from oxie_linked_data.statements import IriTriple
        header = 'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}'
        result = analyze_statements(DocumentInput('early.md', ':felix is in :garden.', header),
                                    workspace=self.workspace)
        assertion, = result.assertions
        self.assertEqual(assertion.triple, IriTriple(IRI, VOCAB + 'locatedIn', BASE + 'garden'))
        for labels, expected in ((LabelCatalog(), ':felix'), (LabelCatalog([candidate()]), 'Felix'),
                                 (LabelCatalog([candidate('Dr. Felix')]), ':felix')):
            with self.subTest(expected=expected):
                display = select_sentence_label(assertion.triple.subject, ':felix', labels=labels, language='en')
                self.assertEqual(display.text, expected)
                self.assertEqual(display.iri, assertion.triple.subject)
                self.assertEqual(result.assertions, (assertion,))
                self.assertEqual(assertion.rule_sources, (self.workspace.relations[0].source,))
                self.assertEqual(result.candidates[0].segment.parts[0].text, ':felix')

    def test_plain_and_marked_predicate_wording_is_never_drawn_from_display_labels(self):
        from oxie_linked_data.analysis import analyze_statements
        from oxie_linked_data.compiler import DocumentInput
        from oxie_linked_data.collection import collect_labels
        header = '''LinkedData:
  version: 1
  terms:
    ":felix": {labels: {en: "Felix is not in the garden"}}
    "ont:locatedIn": {labels: {en: "is not in"}}
  sentence_triples: {mode: registered_phrases}
'''
        for body in (':felix is in :garden.', ':felix [is in](ont:locatedIn){.predicate} :garden.'):
            with self.subTest(body=body):
                result = analyze_statements(DocumentInput('early.md', body, header), workspace=self.workspace)
                labels = collect_labels([result.metadata], workspace=self.workspace)
                display = select_sentence_label(IRI, ':felix', labels=labels, language='en')
                self.assertEqual(display.text, 'Felix is not in the garden')
                self.assertEqual(result.assertions[0].triple.predicate, VOCAB + 'locatedIn')
                self.assertEqual(result.candidates[0].segment.parts[0].text, ':felix')

    def test_general_reference_rendering_keeps_its_broader_label_policy(self):
        from oxie_linked_data.python_markdown import render_mentions
        labels = LabelCatalog([candidate('Dr. Felix')])
        limited = select_sentence_label(IRI, ':felix', labels=labels, language='en')
        rendered = render_mentions(':felix and [the cat](:felix).', self.workspace.namespaces,
                                   source='ordinary.md', labels=labels, language='en')
        self.assertEqual(limited.text, ':felix')
        self.assertIn('<span>Dr. Felix</span>', rendered.html)
        self.assertIn('>the cat</a>', rendered.html)

    def test_safe_shared_label_does_not_repair_unsupported_authored_sentence_text(self):
        from oxie_linked_data.analysis import StatementAnalysisError, analyze_statements
        from oxie_linked_data.compiler import DocumentInput
        from oxie_linked_data.collection import collect_labels
        header = '''LinkedData:
  version: 1
  terms:
    ":felix": {labels: {en: Felix}}
  sentence_triples: {mode: registered_phrases}
'''
        body = '[Dr. Felix](:felix) is in :garden.'
        result = analyze_statements(DocumentInput('early.md', body, header), workspace=self.workspace)
        labels = collect_labels([result.metadata], workspace=self.workspace)
        # The same entity has a valid automatic label, but its authored link text still governs matching.
        self.assertEqual(select_sentence_label(IRI, ':felix', labels=labels, language='en').text, 'Felix')
        self.assertEqual(result.assertions, ())
        self.assertEqual(result.diagnostics[-1].code, 'unsupported_boundary')
        marked = '[Dr. Felix](:felix) [is in](ont:locatedIn){.predicate} :garden.'
        with self.assertRaises(StatementAnalysisError):
            analyze_statements(DocumentInput('early.md', marked, header), workspace=self.workspace)


if __name__ == '__main__':
    unittest.main()
