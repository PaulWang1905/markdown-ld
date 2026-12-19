'''Reference origin survives analysis and gates automatic display choices.'''
import subprocess
import sys
import unittest
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from unittest.mock import patch

from markdown_ld import LabelCandidate, LabelCatalog, LabelKind, NamespaceMap
from markdown_ld.sentence_labels import select_reference_label
from markdown_ld.sentences import ReferenceOrigin, SentenceReference, UnsupportedInline


BASE = 'https://example.org/#'
VOCAB = 'https://example.org/vocab#'
NAMES = NamespaceMap({'': BASE, 'animal': BASE, 'ont': VOCAB})
HEADER = '''LinkedData:
  version: 1
  language: en
  prefixes: {"": "https://example.org/#", animal: "https://example.org/#", ont: "https://example.org/vocab#"}
  sentence_triples:
    mode: registered_phrases
    relations:
      ont:locatedIn: {phrases: [is in]}
'''


def project(text, profile='default', **options):
    from markdown_ld.python_markdown_sentences import project_sentence_inputs
    settings = dict(source='cats.md', namespaces=NAMES)
    if profile == 'default':
        from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
        settings.update(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                        extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
    settings.update(options)
    return project_sentence_inputs(text, **settings)


def references(projection):
    return tuple(part for container in projection.containers for part in container.parts
                 if isinstance(part, SentenceReference))


def analyze(body, header=HEADER):
    from markdown_ld.analysis import analyze_statements
    from markdown_ld.compiler import DocumentInput
    return analyze_statements(DocumentInput('cats.md', body, header))


def catalog(text='Felix', iri=BASE + 'felix'):
    return LabelCatalog([LabelCandidate(iri, text, 'en', LabelKind.PREFERRED, 'workspace.yaml:8:7')])


class TestReferenceOriginModel(unittest.TestCase):
    def test_existing_two_and_three_argument_constructors_have_unknown_origin(self):
        for ref in (SentenceReference(BASE + 'felix', ':felix'),
                    SentenceReference(VOCAB + 'locatedIn', 'is in', 'predicate')):
            with self.subTest(ref=ref):
                self.assertIsNone(ref.origin)

    def test_origin_is_part_of_value_identity_even_when_visible_text_matches(self):
        supplied = SentenceReference(BASE + 'felix', ':felix')
        bare = replace(supplied, origin=ReferenceOrigin('bare', ':felix'))
        link = replace(supplied, origin=ReferenceOrigin('link', ':felix'))
        self.assertEqual(len({supplied, bare, link}), 3)
        self.assertEqual(bare, replace(bare))

    def test_reference_and_origin_are_frozen(self):
        ref = SentenceReference(BASE + 'felix', ':felix', origin=ReferenceOrigin('bare', ':felix'))
        for record, field in ((ref, 'origin'), (ref.origin, 'kind'), (ref.origin, 'spelling')):
            with self.subTest(field=field):
                with self.assertRaises(FrozenInstanceError):
                    setattr(record, field, 'other')

    def test_only_bare_and_link_origins_are_valid(self):
        for kind in (None, '', 'Bare', 'entity', 'predicate', 'automatic', [], 1):
            with self.subTest(kind=kind):
                with self.assertRaises(ValueError):
                    ReferenceOrigin(kind, ':felix')

    def test_origin_spelling_must_be_nonempty_text(self):
        for kind in ('bare', 'link'):
            for spelling in (None, '', ' ', [], 1, b':felix'):
                with self.subTest(kind=kind, spelling=spelling):
                    with self.assertRaises(ValueError):
                        ReferenceOrigin(kind, spelling)

    def test_bare_origin_requires_a_whole_unescaped_compact_token(self):
        for spelling in ('felix', ':felix.', ':felix ', ' :felix', '\\:felix', 'animal\\:felix',
                         ':felix :garden', ':felix/garden', '[:felix]', BASE + 'felix', ':cat🐈'):
            with self.subTest(spelling=spelling):
                with self.assertRaises(ValueError):
                    ReferenceOrigin('bare', spelling)

    def test_bare_origin_keeps_unicode_case_and_alias_spelling_exactly(self):
        for spelling in (':猫', ':cafe\u0301', 'Animals:Felix', 'animal_ns:cat-2', ':_cat', ':٢'):
            with self.subTest(spelling=spelling):
                origin = ReferenceOrigin('bare', spelling)
                self.assertEqual(origin.spelling, spelling)

    def test_origin_must_be_a_typed_record(self):
        for origin in ('bare', {}, ('bare', ':felix'), False):
            with self.subTest(origin=origin):
                with self.assertRaises(TypeError):
                    SentenceReference(BASE + 'felix', ':felix', origin=origin)

    def test_bare_reference_cannot_hold_a_generated_or_modified_label(self):
        origin = ReferenceOrigin('bare', ':felix')
        for text in ('Felix', ':Felix', ' :felix', ':felix ', ':garden'):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    SentenceReference(BASE + 'felix', text, origin=origin)

    def test_bare_origin_cannot_be_promoted_to_predicate(self):
        ref = SentenceReference(VOCAB + 'locatedIn', 'ont:locatedIn',
                                origin=ReferenceOrigin('bare', 'ont:locatedIn'))
        with self.assertRaises(ValueError):
            replace(ref, role='predicate')

    def test_link_destination_is_separate_from_authored_visible_wording(self):
        ref = SentenceReference(BASE + 'felix', 'the cat', origin=ReferenceOrigin('link', 'animal:felix'))
        self.assertEqual((ref.text, ref.origin.spelling, ref.iri), ('the cat', 'animal:felix', BASE + 'felix'))
        predicate = SentenceReference(VOCAB + 'locatedIn', 'is in', 'predicate',
                                      ReferenceOrigin('link', 'ont:locatedIn'))
        self.assertEqual(predicate.role, 'predicate')


class TestProjectedReferenceOrigins(unittest.TestCase):
    def test_identical_visible_text_remains_distinguishable_by_parser_origin(self):
        for profile in ('minimal', 'default'):
            with self.subTest(profile=profile):
                bare, linked = references(project(':felix [:felix](:felix)', profile))
                self.assertEqual((bare.iri, bare.text, bare.role), (linked.iri, linked.text, linked.role))
                self.assertEqual(bare.origin, ReferenceOrigin('bare', ':felix'))
                self.assertEqual(linked.origin, ReferenceOrigin('link', ':felix'))
                self.assertNotEqual(bare, linked)

    def test_mixed_subject_predicate_object_keep_independent_origin_and_role(self):
        for profile in ('minimal', 'default'):
            with self.subTest(profile=profile):
                refs = references(project('animal:felix [is in](ont:locatedIn){.predicate} [garden](:garden).', profile))
                self.assertEqual([(ref.role, ref.origin.kind, ref.origin.spelling) for ref in refs],
                                 [('entity', 'bare', 'animal:felix'),
                                  ('predicate', 'link', 'ont:locatedIn'), ('entity', 'link', ':garden')])

    def test_inline_full_collapsed_and_short_links_keep_destination_not_definition_key(self):
        forms = ('[Felix](animal:felix)', '[Felix][cat]\n\n[cat]: animal:felix',
                 '[Felix][]\n\n[Felix]: animal:felix', '[Felix]\n\n[Felix]: animal:felix')
        for profile in ('minimal', 'default'):
            for body in forms:
                with self.subTest(profile=profile, body=body):
                    ref, = references(project(body, profile))
                    self.assertEqual((ref.text, ref.origin), ('Felix', ReferenceOrigin('link', 'animal:felix')))

    def test_reference_style_predicate_retains_link_origin(self):
        body = ':felix [is in][relation]{.predicate} :garden.\n\n[relation]: ont:locatedIn'
        ref = references(project(body))[1]
        self.assertEqual((ref.role, ref.origin), ('predicate', ReferenceOrigin('link', 'ont:locatedIn')))

    def test_alias_spelling_is_not_replaced_with_expanded_iri(self):
        refs = references(project(':felix animal:felix [cat](animal:felix)'))
        self.assertEqual([ref.iri for ref in refs], [BASE + 'felix'] * 3)
        self.assertEqual([ref.origin.spelling for ref in refs], [':felix', 'animal:felix', 'animal:felix'])

    def test_full_iri_origin_retains_decoded_destination_not_serialized_href(self):
        iri = 'https://EXAMPLE.org/cafe\u0301?x=1&amp;y=%2f'
        body = '[Felix](' + iri.replace('&', '&amp;') + '){.entity}'
        for profile in ('minimal', 'default'):
            with self.subTest(profile=profile):
                ref, = references(project(body, profile))
                self.assertEqual(ref.origin, ReferenceOrigin('link', iri))
                self.assertEqual(ref.iri, iri)

    def test_decoded_label_and_destination_do_not_claim_to_be_original_markdown(self):
        body = '[F&#101;lix](&#58;felix)'
        ref, = references(project(body))
        self.assertEqual((ref.text, ref.origin.spelling, ref.iri), ('Felix', ':felix', BASE + 'felix'))
        self.assertEqual(ref.origin.kind, 'link')

    def test_simple_emphasis_does_not_turn_an_authored_label_into_an_automatic_slot(self):
        ref, = references(project('[**:felix**](:felix)'))
        self.assertEqual((ref.text, ref.origin.kind), (':felix', 'link'))
        self.assertIsNone(select_reference_label(ref, labels=catalog(), language='en'))

    def test_identical_wording_on_different_destinations_is_not_resolved_by_text_search(self):
        refs = references(project('[cat](:felix) [cat](:bob) :felix [cat](:felix)'))
        self.assertEqual([ref.origin.spelling for ref in refs], [':felix', ':bob', ':felix', ':felix'])
        self.assertEqual([ref.origin.kind for ref in refs], ['link', 'link', 'bare', 'link'])

    def test_unknown_and_ordinary_links_do_not_acquire_semantic_origins(self):
        for body in ('[cat](missing:cat)', '[cat](:felix){.ordinary}',
                     '[cat](https://example.org/cat)', '<https://example.org/cat>'):
            with self.subTest(body=body):
                self.assertEqual(references(project(body)), ())

    def test_escaped_and_character_encoded_bare_lookalikes_do_not_acquire_origins(self):
        for body in ('\\:felix', 'animal\\:felix', '&#58;felix', '&colon;felix'):
            with self.subTest(body=body):
                self.assertEqual(references(project(body)), ())

    def test_protected_content_stays_a_barrier_without_nested_reference_origins(self):
        for body in ('`:felix`', '[**cat** and `code`](:felix)', '**:felix**', '[ordinary](page.md)'):
            with self.subTest(body=body):
                projection = project(body)
                self.assertEqual(references(projection), ())
                self.assertTrue(any(isinstance(part, UnsupportedInline)
                                    for container in projection.containers for part in container.parts))

    def test_raw_html_paragraph_has_no_bare_origin_records(self):
        result = project(':felix [cat](:felix)\n\n<span>raw</span> :felix [cat](:felix)')
        first, second = result.containers
        self.assertEqual([part.origin.kind for part in first.parts if isinstance(part, SentenceReference)],
                         ['bare', 'link'])
        self.assertEqual([part.origin.kind for part in second.parts if isinstance(part, SentenceReference)],
                         ['link'])
        self.assertEqual(result.diagnostics[-1].code, 'raw_html')

    def test_generated_bare_span_text_never_supplies_reference_origin(self):
        original = LabelCatalog.resolve

        def altered(labels, *args, **kwargs):
            return replace(original(labels, *args, **kwargs), text='Fake. [cat](:other)')

        with patch.object(LabelCatalog, 'resolve', altered):
            refs = references(project('animal:felix is in :garden.'))
        self.assertEqual([ref.origin.spelling for ref in refs], ['animal:felix', ':garden'])
        self.assertEqual([ref.text for ref in refs], ['animal:felix', ':garden'])

    def test_conversions_do_not_leak_prior_origins(self):
        expected = project(':felix [:felix](:felix)')
        project('[:felix](:bob) animal:felix')
        self.assertEqual(project(':felix [:felix](:felix)'), expected)


class TestOriginThroughAnalysis(unittest.TestCase):
    def test_segmentation_preserves_the_same_reference_objects_across_candidates(self):
        from markdown_ld.segmentation import segment_sentences
        projection = project(':felix is in [garden](:garden). [:felix](:felix) is in :garden.')
        before = references(projection)
        segments = segment_sentences(projection.containers[0].parts, language='en')
        after = tuple(part for segment in segments for part in segment.parts if isinstance(part, SentenceReference))
        self.assertEqual(len(after), len(before))
        for original, retained in zip(before, after):
            self.assertIs(retained, original)
            self.assertIs(retained.origin, original.origin)

    def test_document_analysis_retains_origin_without_changing_triples_or_provenance(self):
        result = analyze(':felix is in :garden.\n\n[:felix](:felix) [is in](ont:locatedIn){.predicate} :garden.')
        self.assertEqual([event.ordinal for event in result.assertions], [1, 2])
        self.assertEqual(result.assertions[0].triple, result.assertions[1].triple)
        self.assertEqual(result.assertions[0].rule_sources, result.assertions[1].rule_sources)
        first, second = [item.segment.parts[0] for item in result.candidates]
        self.assertEqual((first.origin.kind, second.origin.kind), ('bare', 'link'))
        self.assertEqual((first.text, second.text), (':felix', ':felix'))
        self.assertIs(first, result.projection.containers[0].parts[0])
        self.assertIs(second, result.projection.containers[1].parts[0])

    def test_origin_does_not_change_pure_matching_results(self):
        from markdown_ld.relations import RelationRegistry
        from markdown_ld.sentences import match_sentence
        result = analyze(':felix [is in](ont:locatedIn){.predicate} [garden](:garden).')
        parts = result.candidates[0].segment.parts
        without_origin = tuple(replace(part, origin=None) if isinstance(part, SentenceReference) else part
                               for part in parts)
        options = dict(mode='registered_phrases', language='en', relations=RelationRegistry(result.metadata.relations),
                       context='paragraph', source='cats.md', ordinal=1)
        self.assertEqual(match_sentence(parts, **options), match_sentence(without_origin, **options))

    def test_rejected_sentence_keeps_origin_without_becoming_an_assertion(self):
        result = analyze(':felix is not in [garden](:garden).')
        self.assertEqual(result.assertions, ())
        self.assertEqual([ref.origin.kind for ref in references(result.projection)], ['bare', 'link'])
        self.assertEqual(result.diagnostics[-1].code, 'unmatched_sentence')

    def test_excluded_contexts_keep_origin_without_becoming_assertions(self):
        for body in ('# :felix is in [garden](:garden).', '> :felix is in [garden](:garden).'):
            with self.subTest(body=body):
                result = analyze(body)
                self.assertEqual(result.assertions, ())
                self.assertEqual([ref.origin.kind for ref in references(result.projection)], ['bare', 'link'])

    def test_namespace_rebinding_keeps_spelling_but_updates_resolved_identity(self):
        original = analyze(':felix is in [garden](:garden).')
        rebound = analyze(':felix is in [garden](:garden).', HEADER.replace(BASE, 'https://other.example/#'))
        left, right = references(original.projection)[0], references(rebound.projection)[0]
        self.assertEqual(left.origin, right.origin)
        self.assertNotEqual(left.iri, right.iri)
        self.assertEqual(right.iri, 'https://other.example/#felix')


class TestOriginAwareLabelSelection(unittest.TestCase):
    def test_only_bare_references_with_identical_text_receive_automatic_labels(self):
        for profile in ('minimal', 'default'):
            with self.subTest(profile=profile):
                bare, link = references(project(':felix [:felix](:felix)', profile))
                choice = select_reference_label(bare, labels=catalog(), language='en')
                self.assertEqual((choice.iri, choice.spelling, choice.text), (BASE + 'felix', ':felix', 'Felix'))
                self.assertIsNone(select_reference_label(link, labels=catalog(), language='en'))
                self.assertEqual((bare.text, link.text), (':felix', ':felix'))

    def test_explicit_links_and_unknown_origin_never_consult_catalogue(self):
        labels = catalog()
        refs = (*references(project('[:felix](:felix) [is in](ont:locatedIn){.predicate} [cat](animal:felix)')),
                SentenceReference(BASE + 'felix', ':felix'),
                SentenceReference(VOCAB + 'locatedIn', ':locatedIn', 'predicate'))
        with patch.object(labels, 'resolve', side_effect=AssertionError('unexpected lookup')):
            for ref in refs:
                with self.subTest(ref=ref):
                    self.assertIsNone(select_reference_label(ref, labels=labels, language='en'))

    def test_marked_predicate_is_not_replaced_by_its_shared_property_label(self):
        ref = references(project(':felix [is in](ont:locatedIn){.predicate} :garden.'))[1]
        self.assertIsNone(select_reference_label(ref, labels=catalog('is not in', VOCAB + 'locatedIn'), language='en'))
        self.assertEqual((ref.text, ref.origin.kind, ref.role), ('is in', 'link', 'predicate'))

    def test_unsafe_label_fallback_uses_original_bare_alias(self):
        ref, = references(project('animal:felix'))
        choice = select_reference_label(ref, labels=catalog('Dr. Felix'), language='en')
        self.assertEqual(choice.text, 'animal:felix')
        self.assertEqual(choice.selection.text, 'Dr. Felix')
        self.assertEqual(choice.selection.sources, ('workspace.yaml:8:7',))
        self.assertEqual(choice.diagnostic.code, 'unsupported_sentence_label')

    def test_language_settings_are_forwarded_without_changing_precedence(self):
        ref, = references(project(':felix'))
        labels = LabelCatalog([LabelCandidate(BASE + 'felix', 'Félix', 'fr', LabelKind.TITLE, 'fr.md'),
                               LabelCandidate(BASE + 'felix', 'Felix', 'en', LabelKind.PREFERRED, 'en.md')])
        self.assertEqual(select_reference_label(ref, labels=labels, language='fr', workspace_language='en').text,
                         'Félix')
        self.assertEqual(select_reference_label(ref, labels=labels, language='de', workspace_language='en').text,
                         'Felix')

    def test_known_bare_reference_without_label_remains_usable(self):
        ref, = references(project(':felix'))
        choice = select_reference_label(ref, labels=LabelCatalog(), language='en')
        self.assertEqual(choice.text, ':felix')
        self.assertIsNone(choice.diagnostic)

    def test_forward_collected_title_affects_only_bare_occurrences(self):
        from markdown_ld.collection import collect_labels
        from markdown_ld.metadata import load_document_metadata
        header = 'Title: Felix\n' + HEADER.replace('  version: 1', '  version: 1\n  subject: ":felix"')
        later = load_document_metadata(header, source='later.md')
        result = analyze(':felix is in [:garden](:garden). [:felix](:felix) is in :garden.')
        labels = collect_labels([result.metadata, later])
        choices = [select_reference_label(ref, labels=labels, language='en')
                   for item in result.candidates for ref in item.segment.parts if isinstance(ref, SentenceReference)]
        self.assertEqual([choice.text if choice is not None else None for choice in choices],
                         ['Felix', None, None, ':garden'])
        self.assertEqual(choices[0].selection.sources, (later.title_label.source,))
        self.assertEqual(len(result.assertions), 2)

    def test_reference_and_catalogue_types_are_validated(self):
        for ref in (None, ':felix', {}, ReferenceOrigin('bare', ':felix')):
            with self.subTest(ref=ref):
                with self.assertRaises(TypeError):
                    select_reference_label(ref, labels=catalog())
        for ref in (SentenceReference(BASE + 'felix', ':felix'), references(project(':felix'))[0]):
            for labels in (None, [], {}, 'Felix'):
                with self.subTest(ref=ref, labels=labels):
                    with self.assertRaises(TypeError):
                        select_reference_label(ref, labels=labels)

    def test_origin_and_selection_work_without_oxie_or_third_party_imports(self):
        root = Path(__file__).resolve().parents[1]
        code = f'''
import sys
sys.path.insert(0, {str(root)!r})
from markdown_ld.labels import LabelCandidate, LabelCatalog, LabelKind
from markdown_ld.sentences import SentenceReference, ReferenceOrigin
from markdown_ld.sentence_labels import select_reference_label
iri = {BASE + 'felix'!r}
labels = LabelCatalog([LabelCandidate(iri, 'Felix', 'en', LabelKind.TITLE, 'cats.md')])
bare = SentenceReference(iri, ':felix', origin=ReferenceOrigin('bare', ':felix'))
linked = SentenceReference(iri, ':felix', origin=ReferenceOrigin('link', ':felix'))
assert select_reference_label(bare, labels=labels, language='en').text == 'Felix'
assert select_reference_label(linked, labels=labels, language='en') is None
for name in ('oxie', 'markdown', 'yaml', 'rdflib', 'pymdownx'):
    assert not any(module == name or module.startswith(name + '.') for module in sys.modules), name
'''
        result = subprocess.run([sys.executable, '-I', '-S', '-c', code],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
