'''Collect declarations across documents before resolving or rendering references.'''
import itertools
import unittest

from oxie_linked_data import LabelConflictError
from oxie_linked_data.collection import collect_labels
from oxie_linked_data.metadata import load_document_metadata
from oxie_linked_data.python_markdown import render_mentions
from oxie_linked_data.workspace import load_workspace


BASE = 'https://example.org/entities#'
WORKSPACE = '''version: 1
language: en
prefixes:
  "": "https://example.org/entities#"
  animals: "https://example.org/entities#"
'''
TITLE = '''Title: Felix
LinkedData:
  version: 1
  subject: ":felix"
'''
TERM = '''LinkedData:
  version: 1
  terms:
    ":felix": {labels: {en: Felix}}
'''


class TestLabelCollection(unittest.TestCase):
    def setUp(self):
        self.workspace = load_workspace(WORKSPACE, source='workspace.yaml')

    def document(self, text='LinkedData: {version: 1}', source='early.md'):
        return load_document_metadata(text, source=source, workspace=self.workspace)

    def render(self, document, catalog, text=':felix'):
        return render_mentions(text, document.namespaces, source=document.source,
                               labels=catalog, language=document.language,
                               workspace_language=document.workspace_language)

    def test_later_title_and_term_definitions_name_earlier_references_in_any_order(self):
        early = self.document()
        for text in (TITLE, TERM):
            later = self.document(text, 'later.md')
            for documents in ((early, later), (later, early)):
                with self.subTest(text=text, order=[item.source for item in documents]):
                    catalog = collect_labels(documents, workspace=self.workspace)
                    result = self.render(early, catalog, ':felix and [the cat](:felix).')
                    self.assertEqual(result.html, '<p><span>Felix</span> and '
                                     '<a href="https://example.org/entities#felix">the cat</a>.</p>')
                    self.assertEqual([item.iri for item in result.mentions], [BASE + 'felix'] * 2)
                    self.assertEqual(result.mentions[0].label.sources, (later.labels[0].source,))

    def test_workspace_and_identical_document_preferences_coalesce_with_all_sources(self):
        parent = load_workspace(WORKSPACE + 'terms:\n  ":felix": {labels: {en: Felix}}\n',
                                source='workspace.yaml')
        a = self.document(TERM, 'a.md')
        b = self.document(TERM, 'b.md')
        title = self.document(TITLE.replace('Title: Felix', 'Title: The cat'), 'title.md')
        for documents in itertools.permutations((a, b, title)):
            catalog = collect_labels(documents, workspace=parent)
            choice = catalog.resolve(BASE + 'felix', ':felix', 'en')
            self.assertEqual(choice.text, 'Felix')
            self.assertEqual(choice.sources, tuple(sorted((parent.labels[0].source,
                                                          a.labels[0].source, b.labels[0].source))))

    def test_conflicting_preferred_labels_fail_during_collection_even_in_unused_language(self):
        first = self.document(TERM.replace('en: Felix', 'fr: Félix'), 'first.md')
        second = self.document(TERM.replace('en: Felix', 'fr: "Le chat"'), 'second.md')
        early = self.document()
        for documents in itertools.permutations((early, first, second)):
            with self.subTest(order=[item.source for item in documents]):
                with self.assertRaises(LabelConflictError) as caught:
                    collect_labels(documents, workspace=self.workspace)
                self.assertEqual(caught.exception.iri, BASE + 'felix')
                self.assertEqual(caught.exception.language, 'fr')
                self.assertEqual(caught.exception.sources,
                                 (first.labels[0].source, second.labels[0].source))

    def test_workspace_preference_is_not_silently_overridden_by_a_document(self):
        parent = load_workspace(WORKSPACE + 'terms:\n  ":felix": {labels: {en: Felix}}\n',
                                source='workspace.yaml')
        document = load_document_metadata(TERM.replace('en: Felix', 'en: Other'),
                                          source='document.md', workspace=parent)
        with self.assertRaises(LabelConflictError) as caught:
            collect_labels([document], workspace=parent)
        self.assertEqual(set(caught.exception.sources),
                         {parent.labels[0].source, document.labels[0].source})

    def test_ambiguous_titles_keep_authored_id_and_report_contributing_sources(self):
        first = self.document(TITLE, 'first.md')
        second = self.document(TITLE.replace('Title: Felix', 'Title: The cat'), 'second.md')
        early = self.document()
        for documents in ((early, first, second), (second, first, early)):
            catalog = collect_labels(documents, workspace=self.workspace)
            result = self.render(early, catalog)
            self.assertEqual(result.html, '<p><span>:felix</span></p>')
            self.assertTrue(result.mentions[0].label.ambiguous)
            self.assertEqual(result.mentions[0].label.sources,
                             (first.title_label.source, second.title_label.source))
            self.assertEqual([item.code for item in result.diagnostics], ['ambiguous_label'])

    def test_collected_identity_uses_declaration_context_not_compact_spelling(self):
        early = self.document()
        alias = self.document(TERM.replace(':felix', 'animals:felix'), 'alias.md')
        rebound = self.document('''Title: Another cat
LinkedData:
  version: 1
  subject: ":felix"
  prefixes: {"": "https://other.example/#"}
''', 'rebound.md')
        catalog = collect_labels([rebound, alias, early], workspace=self.workspace)
        self.assertEqual(self.render(early, catalog).html, '<p><span>Felix</span></p>')
        self.assertEqual(self.render(rebound, catalog).html, '<p><span>Another cat</span></p>')
        self.assertEqual(catalog.resolve(BASE + 'felix', 'animals:felix', 'en').text, 'Felix')
        self.assertEqual(rebound.subject, 'https://other.example/#felix')
        self.assertEqual(early.namespaces.expand(':felix'), BASE + 'felix')

    def test_one_catalogue_serves_each_documents_language_and_workspace_fallback(self):
        english = self.document(TITLE, 'english.md')
        french = self.document(TITLE.replace('Felix', 'Félix') + '  language: fr\n', 'french.md')
        regional = self.document('LinkedData: {version: 1, language: en-GB}', 'regional.md')
        neutral = self.document(TERM.replace('en: Felix', 'und: Neutral'), 'neutral.md')
        german = self.document('LinkedData: {version: 1, language: de}', 'german.md')
        catalog = collect_labels([french, regional, english, neutral, german],
                                 workspace=self.workspace)
        self.assertEqual(self.render(french, catalog).html, '<p><span>Félix</span></p>')
        self.assertEqual(self.render(regional, catalog).html, '<p><span>Felix</span></p>')
        self.assertEqual(self.render(german, catalog).html, '<p><span>Felix</span></p>')
        # The catalogue itself never guesses a workspace or regional fallback.
        self.assertEqual(catalog.resolve(BASE + 'felix', ':felix', 'en-GB').text, 'Neutral')

    def test_unopted_and_omitted_sources_supply_no_labels(self):
        early = self.document()
        ordinary = self.document('Title: Felix\nsubject: ":felix"', 'ordinary.md')
        excluded = self.document(TITLE, 'excluded.md')
        self.assertIsNone(ordinary)
        catalog = collect_labels([early, ordinary], workspace=self.workspace)
        self.assertEqual(self.render(early, catalog).html, '<p><span>:felix</span></p>')
        included = collect_labels([early, ordinary, excluded], workspace=self.workspace)
        self.assertEqual(self.render(early, included).html, '<p><span>Felix</span></p>')

    def test_rebuilds_follow_renames_and_deletions_without_mutating_old_catalogue(self):
        early = self.document()
        original = self.document(TITLE, 'name.md')
        documents = [early, original]
        previous = collect_labels(documents, workspace=self.workspace)
        documents[1] = self.document(TITLE.replace('Title: Felix', 'Title: Renamed'), 'name.md')
        renamed = collect_labels(documents, workspace=self.workspace)
        documents.pop()
        removed = collect_labels(documents, workspace=self.workspace)
        self.assertEqual(self.render(early, previous).html, '<p><span>Felix</span></p>')
        self.assertEqual(self.render(early, renamed).html, '<p><span>Renamed</span></p>')
        self.assertEqual(self.render(early, removed).html, '<p><span>:felix</span></p>')
        documents.clear()
        self.assertEqual(self.render(early, previous).html, '<p><span>Felix</span></p>')

    def test_one_shot_input_is_fully_collected_before_catalogue_is_returned(self):
        seen = []

        def snapshots():
            for source, text in (('early.md', 'LinkedData: {version: 1}'), ('later.md', TITLE)):
                seen.append(source)
                yield self.document(text, source)

        catalog = collect_labels(snapshots(), workspace=self.workspace)
        self.assertEqual(seen, ['early.md', 'later.md'])
        self.assertEqual(catalog.resolve(BASE + 'felix', ':felix', 'en').text, 'Felix')

    def test_duplicate_document_sources_reject_even_identical_snapshots(self):
        original = self.document(TITLE, 'same.md')
        changed = self.document(TITLE.replace('Title: Felix', 'Title: Other'), 'same.md')
        for documents in ([original, original], [original, changed], [changed, original]):
            with self.subTest(documents=documents):
                with self.assertRaisesRegex(ValueError, "duplicate document source 'same.md'"):
                    collect_labels(documents, workspace=self.workspace)

    def test_no_workspace_and_empty_or_workspace_only_collections(self):
        document = load_document_metadata(TITLE.replace(':felix', BASE + 'felix'),
                                          source='standalone.md')
        catalog = collect_labels([None, document])
        self.assertEqual(catalog.resolve(BASE + 'felix', ':felix').text, 'Felix')
        self.assertEqual(collect_labels().resolve(BASE + 'felix', ':felix').text, ':felix')
        parent = load_workspace(WORKSPACE + 'terms:\n  ":felix": {labels: {en: Felix}}\n',
                                source='workspace.yaml')
        self.assertEqual(collect_labels([None], workspace=parent).resolve(
            BASE + 'felix', ':felix', workspace_language=parent.language).text, 'Felix')

    def test_collection_requires_loaded_records(self):
        for item in ('file.md', {'LinkedData': {'version': 1}}, False, 1, self.workspace):
            with self.subTest(item=item):
                with self.assertRaises(TypeError):
                    collect_labels([item])
        with self.assertRaises(TypeError):
            collect_labels(workspace={})


if __name__ == '__main__':
    unittest.main()
