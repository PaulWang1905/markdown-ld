'''Original Markdown projection and its boundary with controlled matching.'''
import subprocess
import sys
import unittest
from copy import deepcopy
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

import markdown

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from markdown_ld import NamespaceMap, RelationDefinition, RelationRegistry
from markdown_ld.compiler import CompilationError, DocumentInput, compile_references
from markdown_ld.python_markdown import MarkdownLinkError, render_mentions
from markdown_ld.python_markdown_bare import MarkdownBareError
from markdown_ld.python_markdown_sentences import (
    SentenceProjectionError, project_sentence_inputs,
)
from markdown_ld.sentences import (
    ReferenceOrigin, SentenceError, SentenceReference, UnsupportedInline, match_sentence,
)
from markdown_ld.statements import IriTriple


BASE = 'https://example.org/#'
VOCAB = 'https://example.org/vocab#'
NAMES = NamespaceMap({'': BASE, 'animal': BASE, 'ont': VOCAB})
RULES = RelationRegistry([
    RelationDefinition(VOCAB + 'locatedIn', 'en', ('is in', 'is located in'), 'workspace.yaml:8:3'),
])
BARE = ':felix is in :garden.'
MARKED = ':felix [is in](ont:locatedIn){.predicate} :garden.'
TRIPLE = IriTriple(BASE + 'felix', VOCAB + 'locatedIn', BASE + 'garden')


def project(text, profile='default', **options):
    settings = dict(source='cat.md', namespaces=NAMES)
    if profile == 'default':
        settings.update(extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                        extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
    settings.update(options)
    return project_sentence_inputs(text, **settings)


def matches(projection, mode='registered_phrases'):
    return tuple(match_sentence(item.parts, mode=mode, language='en', relations=RULES,
                                context=item.context, source=item.source, ordinal=item.ordinal)
                 for item in projection.containers)


def triples(projection):
    return tuple(result.assertion.triple for result in matches(projection) if result.assertion)


def references(projection):
    return tuple(part for item in projection.containers for part in item.parts
                 if isinstance(part, SentenceReference))


class TestMarkdownSentenceProjection(unittest.TestCase):
    def test_bare_source_projects_exact_roles_and_external_period(self):
        for profile in ('minimal', 'default'):
            with self.subTest(profile=profile):
                result = project(BARE, profile)
                self.assertEqual(len(result.containers), 1)
                item = result.containers[0]
                self.assertEqual((item.source, item.ordinal, item.context), ('cat.md', 1, 'paragraph'))
                self.assertEqual(item.parts, (
                    SentenceReference(BASE + 'felix', ':felix', origin=ReferenceOrigin('bare', ':felix')),
                    ' is in ',
                    SentenceReference(BASE + 'garden', ':garden', origin=ReferenceOrigin('bare', ':garden')),
                    '.',
                ))
                self.assertEqual(triples(result), (TRIPLE,))
                self.assertEqual(result.diagnostics, ())

    def test_labelled_bare_mixed_and_marked_forms_agree(self):
        forms = (BARE, '[Felix](:felix) is in [the garden](:garden).',
                 ':felix is in [the garden](:garden).', '[Felix](:felix) is in :garden.',
                 MARKED, '[Felix](:felix) [is in](ont:locatedIn){.predicate} [the garden](:garden).')
        for profile in ('minimal', 'default'):
            for text in forms:
                with self.subTest(profile=profile, text=text):
                    self.assertEqual(triples(project(text, profile)), (TRIPLE,))

    def test_later_reference_definitions_supply_entity_and_predicate_destinations(self):
        text = ('[Felix][cat] [is in][relation]{.predicate} [garden][place].\n\n'
                '[cat]: :felix\n[relation]: ont:locatedIn\n[place]: :garden')
        for profile in ('minimal', 'default'):
            with self.subTest(profile=profile):
                self.assertEqual(triples(project(text, profile)), (TRIPLE,))

    def test_collapsed_and_short_reference_links_remain_semantic(self):
        text = '[Felix][] is in [garden].\n\n[Felix]: :felix\n[garden]: :garden'
        self.assertEqual(triples(project(text)), (TRIPLE,))

    def test_full_iri_entities_need_explicit_entity_markers(self):
        text = (f'[Felix]({BASE}felix){{.entity}} [is in]({VOCAB}locatedIn){{.predicate}} '
                f'[garden]({BASE}garden){{.entity}}.')
        self.assertEqual(triples(project(text)), (TRIPLE,))
        with self.assertRaises(SentenceError):
            triples(project(text.replace('{.entity}', '')))

    def test_simple_emphasis_inside_reference_labels_is_readable(self):
        text = '[**Felix**](:felix) [is *in*](ont:locatedIn){.predicate} [the **garden**](:garden).'
        result = project(text)
        self.assertEqual([item.text for item in references(result)], ['Felix', 'is in', 'the garden'])
        self.assertEqual(triples(result), (TRIPLE,))

    def test_soft_wraps_preserve_one_container(self):
        result = project(':felix\nis\nin\n:garden.')
        self.assertEqual(len(result.containers), 1)
        self.assertEqual(result.containers[0].parts[1], '\nis\nin\n')
        self.assertEqual(triples(result), (TRIPLE,))

    def test_unicode_and_underscores_in_bare_identifiers_are_preserved(self):
        result = project(':猫_cat is in :cafe\u0301.')
        self.assertEqual([item.text for item in references(result)], [':猫_cat', ':cafe\u0301'])
        self.assertEqual([item.iri for item in references(result)], [BASE + '猫_cat', BASE + 'cafe\u0301'])
        self.assertEqual(len(triples(result)), 1)

    def test_character_references_decode_once_in_labels_and_text(self):
        result = project('[F&#101;lix](:felix) is&#32;in [garden](:garden).')
        self.assertEqual(triples(result), (TRIPLE,))
        result = project('[A &amp;amp; B](:felix) is in :garden.')
        self.assertEqual(references(result)[0].text, 'A &amp; B')
        self.assertEqual(triples(result), ())

    def test_decoded_character_references_never_create_bare_roles(self):
        for text in ('&#58;felix is in :garden.', '&colon;felix is in :garden.'):
            with self.subTest(text=text):
                result = project(text)
                self.assertEqual([item.iri for item in references(result)], [BASE + 'garden'])
                self.assertEqual(triples(result), ())

    def test_expanded_iri_spelling_is_not_taken_from_serialized_href(self):
        iri = 'https://EXAMPLE.org/cafe\u0301?x=1&amp;y=%2f'
        result = project('[Felix](' + iri.replace('&', '&amp;') + '){.entity} is in :garden.')
        self.assertEqual(references(result)[0].iri, iri)

    def test_bare_spelling_does_not_depend_on_rendered_span_text(self):
        from markdown_ld.labels import LabelCatalog
        original = LabelCatalog.resolve

        def altered(catalog, *args, **kwargs):
            from dataclasses import replace
            return replace(original(catalog, *args, **kwargs), text='Maybe. [fake](:other)')

        with patch.object(LabelCatalog, 'resolve', altered):
            result = project(BARE)
        self.assertEqual([item.text for item in references(result)], [':felix', ':garden'])
        self.assertEqual(triples(result), (TRIPLE,))

    def test_snapshots_are_immutable_and_ordinals_are_projection_local(self):
        result = project(BARE + '\n\n' + BARE)
        self.assertEqual([item.ordinal for item in result.containers], [1, 2])
        self.assertEqual([event.assertion.ordinal for event in matches(result)], [1, 2])
        for record, field in ((result, 'containers'), (result.containers[0], 'parts'),
                               (references(result)[0], 'text')):
            with self.subTest(record=record):
                with self.assertRaises(FrozenInstanceError):
                    setattr(record, field, ())


class TestProjectionBoundaries(unittest.TestCase):
    def test_multiple_sentences_stay_in_one_unsplit_paragraph(self):
        result = project(BARE + ' ' + BARE)
        self.assertEqual(len(result.containers), 1)
        self.assertEqual(len(references(result)), 4)
        self.assertEqual(triples(result), ())

    def test_paragraphs_and_list_items_never_share_roles(self):
        for text in (':felix\n\nis in :garden.', '- :felix\n- is in :garden.'):
            with self.subTest(text=text):
                result = project(text)
                self.assertEqual(len(result.containers), 2)
                self.assertEqual(triples(result), ())

    def test_tight_loose_and_ordered_list_items_keep_their_context(self):
        for separator, marker in (('\n', '-'), ('\n\n', '-'), ('\n', '1.')):
            with self.subTest(separator=separator, marker=marker):
                result = project(marker + ' ' + BARE + separator + marker + ' ' + BARE)
                self.assertEqual([item.context for item in result.containers], ['list_item'] * 2)
                self.assertEqual(triples(result), (TRIPLE, TRIPLE))

    def test_nested_list_content_remains_separate_from_outer_runs(self):
        text = '- :felix\n\n    - Nested prose.\n\n    is in :garden.'
        result = project(text)
        self.assertEqual(len(result.containers), 3)
        self.assertEqual([item.context for item in result.containers], ['list_item'] * 3)
        self.assertEqual(triples(result), ())

    def test_nested_lists_and_paragraphs_inside_quotes_keep_quote_ancestry(self):
        for text in ('> ' + BARE, '> - ' + BARE, '> - Outer\n>\n>     - ' + BARE,
                     '- Outer\n\n    > ' + BARE):
            with self.subTest(text=text):
                result = project(text)
                containing = [item for item in result.containers if any(
                    isinstance(part, SentenceReference) for part in item.parts)]
                self.assertTrue(containing)
                self.assertTrue(all(item.context == 'blockquote' for item in containing))
                self.assertEqual(triples(result), ())

    def test_a_marked_quote_reaches_the_matcher_with_its_exclusion(self):
        result = project('> - ' + MARKED)
        self.assertEqual(result.containers[0].context, 'blockquote')
        with self.assertRaisesRegex(SentenceError, 'blockquote'):
            matches(result)

    def test_headings_and_table_cells_are_retained_as_ineligible_contexts(self):
        result = project('# ' + BARE + '\n\n| Claim |\n| --- |\n| ' + BARE + ' |')
        self.assertEqual([item.context for item in result.containers],
                         ['heading', 'table_cell', 'table_cell'])
        self.assertEqual(triples(result), ())

    def test_marked_heading_and_table_cell_cannot_assert(self):
        for text in ('# ' + MARKED, '| Claim |\n| --- |\n| ' + MARKED + ' |'):
            with self.subTest(text=text):
                with self.assertRaises(SentenceError):
                    matches(project(text))

    def test_ordinary_links_are_barriers_even_when_they_look_like_properties(self):
        for text in (':felix [is in](ont:locatedIn) :garden.',
                     ':felix [is in](/page) :garden.',
                     '[Felix](:felix){.ordinary} is in :garden.'):
            with self.subTest(text=text):
                result = project(text)
                self.assertEqual(triples(result), ())
                if text == ':felix [is in](ont:locatedIn) :garden.':
                    self.assertEqual([item.role for item in references(result)], ['entity'] * 3)
                else:
                    self.assertTrue(any(isinstance(part, UnsupportedInline) for item in result.containers
                                        for part in item.parts))

    def test_emphasis_outside_a_reference_cannot_be_flattened_into_a_phrase(self):
        for text in (':felix *is in* :garden.', ':felix **is in** :garden.',
                     '**:felix** is in :garden.', '**' + BARE + '**'):
            with self.subTest(text=text):
                self.assertEqual(triples(project(text)), ())

    def test_protected_inline_content_and_hard_breaks_prevent_matching(self):
        for insert in ('`note`', '$x$', '![cat](cat.png)', '~~note~~', 'note[^id]', '  \n'):
            text = ':felix is in ' + insert + ' :garden.\n\n[^id]: A footnote.'
            with self.subTest(insert=insert):
                result = project(text)
                self.assertEqual(triples(result), ())
                self.assertTrue(any(isinstance(part, UnsupportedInline)
                                    for part in result.containers[0].parts))

    def test_backslash_newline_is_retained_as_literal_text_in_python_markdown(self):
        result = project(':felix is in \\\n :garden.')
        self.assertEqual(triples(result), ())
        self.assertTrue(any(isinstance(part, str) and '\\' in part
                            for part in result.containers[0].parts))

    def test_code_blocks_are_inert_without_disabling_surrounding_prose(self):
        for code in ('    ' + MARKED, '```markdown\n' + MARKED + '\n```',
                     '```html\n<div>raw</div>\n```'):
            with self.subTest(code=code):
                result = project(BARE + '\n\n' + code)
                self.assertEqual(triples(result), (TRIPLE,))
                self.assertFalse(any(item.code == 'raw_html' for item in result.diagnostics))

    def test_standard_fenced_code_profile_also_protects_examples(self):
        result = project(BARE + '\n\n```\n' + MARKED + '\n```',
                         extensions=['fenced_code'])
        self.assertEqual(triples(result), (TRIPLE,))

    def test_footnote_definition_prose_is_not_promoted_into_assertions(self):
        result = project('Text[^note].\n\n[^note]: ' + BARE)
        self.assertEqual(triples(result), ())
        self.assertTrue(any(isinstance(part, UnsupportedInline) and part.kind == 'container:div'
                            for item in result.containers for part in item.parts))

    def test_qualifiers_questions_and_negation_reach_matching_without_rewriting(self):
        for text in ('Maybe ' + BARE, BARE[:-1] + ' today.', BARE[:-1] + '?',
                     BARE.replace('is in', 'is not in'), BARE + ' He sleeps.',
                     'There is a [cat](:felix) in the [garden](:garden).'):
            with self.subTest(text=text):
                self.assertEqual(triples(project(text)), ())

    def test_boundary_punctuation_inside_a_link_label_is_not_hidden(self):
        result = project('[Dr. Felix](:felix) is in :garden.')
        self.assertEqual(references(result)[0].text, 'Dr. Felix')
        self.assertEqual(triples(result), ())

    def test_rich_entity_labels_remain_barriers(self):
        for label in ('`Felix`', '![cat](cat.png)', '$Felix$', '~~Felix~~', 'Felix[^x]'):
            with self.subTest(label=label):
                result = project('[' + label + '](:felix) is in :garden.\n\n[^x]: note')
                self.assertEqual(triples(result), ())


class TestProjectionEscapesAndHtml(unittest.TestCase):
    def test_escaped_bare_identifiers_are_not_reactivated(self):
        for profile in ('minimal', 'default'):
            for text in (r'\:felix is in :garden.', r':felix is in \:garden.'):
                with self.subTest(profile=profile, text=text):
                    self.assertEqual(len(references(project(text, profile))), 1)
                    self.assertEqual(triples(project(text, profile)), ())

    def test_bare_identifiers_in_link_labels_and_destinations_do_not_nest(self):
        result = project('[:felix](:garden) is in [place](:shed).')
        self.assertEqual([item.iri for item in references(result)], [BASE + 'garden', BASE + 'shed'])
        self.assertEqual(references(result)[0].text, ':felix')

    def test_attributes_are_not_scanned_for_bare_references(self):
        result = project('[Felix](:felix){title=":other"} is in :garden.')
        self.assertEqual([item.iri for item in references(result)], [BASE + 'felix', BASE + 'garden'])

    def test_html_disables_only_the_container_that_holds_it(self):
        html = ('<span>raw</span>', '<!-- comment -->', '<br>', '<div>raw</div>',
                '<script>example</script>', '<div markdown="1">\n' + BARE + '\n</div>')
        for profile in ('minimal', 'default'):
            for raw in html:
                for text in (BARE + '\n\n' + raw, raw + '\n\n' + BARE):
                    with self.subTest(profile=profile, raw=raw, text=text):
                        result = project(text, profile)
                        self.assertEqual(triples(result), (TRIPLE,))
                        self.assertFalse(any(item.code == 'raw_html' for item in result.diagnostics))
            for text in ('<span>raw</span> ' + BARE, BARE[:-1] + ' <br>today.'):
                with self.subTest(profile=profile, inline=text):
                    result = project(text, profile)
                    self.assertEqual(triples(result), ())
                    self.assertEqual({item.code for item in result.diagnostics}, {'raw_html'})

    def test_raw_html_cannot_silently_drop_explicit_predicates(self):
        for raw in ('<span>raw</span>', '<div>raw</div>', '<div markdown="1">\ntext\n</div>'):
            with self.subTest(raw=raw):
                self.assertEqual(len(project(MARKED + '\n\n' + raw).containers), 2)
        # In the same paragraph the predicate stays in the projection, beside an
        # unsupported part, so analysis refuses it rather than dropping it.
        container, = project(MARKED + ' <span>raw</span>').containers
        self.assertEqual([part.role for part in container.parts if isinstance(part, SentenceReference)],
                         ['predicate'])
        self.assertIn(UnsupportedInline('parser_placeholder'), container.parts)

    def test_raw_html_fallback_does_not_hide_invalid_explicit_links(self):
        for link in ('[cat](:felix){href="https://other.org/"}',
                     '[cat](missing:Cat){.entity}', '[is in](missing:p){.predicate}'):
            with self.subTest(link=link):
                with self.assertRaises(MarkdownLinkError):
                    project('<span>raw</span> ' + link)

    def test_bare_resolution_errors_are_discarded_only_beside_raw_html(self):
        for text in (BARE, BARE + '\n\n<span>raw</span>'):
            with self.subTest(text=text), self.assertRaises(MarkdownBareError):
                project(text, namespaces=NamespaceMap())
        result = project('<span>raw</span> ' + BARE, namespaces=NamespaceMap())
        self.assertEqual({item.code for item in result.diagnostics}, {'raw_html'})

    def test_character_references_alone_do_not_trigger_html_fallback(self):
        result = project(':felix is&#32;in :garden.\n\n&lt;example&gt; &amp;')
        self.assertEqual(triples(result), (TRIPLE,))
        self.assertEqual(result.diagnostics, ())


class TestPredicateProjectionErrors(unittest.TestCase):
    def test_rdfa_attributes_cannot_be_ignored_during_controlled_projection(self):
        for name in ('about', 'property', 'resource', 'rel', 'rev', 'typeof',
                     'datatype', 'content', 'vocab', 'prefix', 'inlist'):
            for text in ('[Felix](:felix){' + name + '=":other"} is in :garden.',
                         BARE + '\n{: ' + name + '=":other"}'):
                with self.subTest(name=name, text=text):
                    with self.assertRaisesRegex(SentenceProjectionError, 'RDFa attributes'):
                        project(text)

    def test_rdfa_attribute_examples_inside_code_remain_inert(self):
        for code in ('`[Felix](:felix){property="ont:locatedIn"}`',
                     '```markdown\n' + BARE + '\n{: property="ont:locatedIn"}\n```'):
            with self.subTest(code=code):
                self.assertEqual(triples(project(BARE + '\n\n' + code)), (TRIPLE,))

    def test_class_assignment_cannot_erase_or_hide_predicate_role_declarations(self):
        for classes in ('.predicate class=ordinary', '.predicate class=entity',
                        'class=predicate class=ordinary', '.predicate class=predicate',
                        '.ordinary class=predicate', '.entity class=predicate'):
            with self.subTest(classes=classes):
                with self.assertRaisesRegex(SentenceProjectionError, 'overwrote predicate'):
                    project(':felix [is in](ont:locatedIn){' + classes + '} :garden.')

    def test_class_attributes_with_one_predicate_role_are_supported(self):
        for classes in ('.predicate .other', 'class="predicate other"',
                        'class=other .predicate'):
            with self.subTest(classes=classes):
                self.assertEqual(triples(project(
                    ':felix [is in](ont:locatedIn){' + classes + '} :garden.')), (TRIPLE,))

    def test_unparsed_attribute_looking_text_cannot_create_a_predicate(self):
        result = project(':felix{.predicate} is in :garden.')
        self.assertEqual(triples(result), ())
        self.assertFalse(any(item.role == 'predicate' for item in references(result)))

    def test_conflicting_or_duplicate_predicate_classes_fail(self):
        for classes in ('.predicate .predicate', '.predicate .entity', '.predicate .ordinary'):
            with self.subTest(classes=classes):
                with self.assertRaises(MarkdownLinkError):
                    project(':felix [is in](ont:locatedIn){' + classes + '} :garden.')

    def test_predicate_destination_changes_and_unknown_prefixes_fail(self):
        for link in ('[is in](ont:locatedIn){.predicate href=":garden"}',
                     '[is in](unknown:locatedIn){.predicate}', '[is in](/relative){.predicate}'):
            with self.subTest(link=link):
                with self.assertRaises(MarkdownLinkError):
                    project(':felix ' + link + ' :garden.')

    def test_marker_on_a_nonlink_node_is_rejected(self):
        for text in ('*is in*{.predicate}', 'paragraph\n{: .predicate}',
                     '**:felix**{.predicate}'):
            with self.subTest(text=text):
                with self.assertRaisesRegex(SentenceProjectionError, 'semantic link'):
                    project(text)

    def test_predicates_inside_unsupported_wrappers_are_not_silently_lost(self):
        for text in ('**' + MARKED + '**', ':felix **[is in](ont:locatedIn){.predicate}** :garden.'):
            with self.subTest(text=text):
                with self.assertRaisesRegex(SentenceProjectionError, 'unsupported content'):
                    project(text)

    def test_rich_or_empty_predicate_labels_are_rejected(self):
        for label in ('`is in`', '$is in$', '![is in](image.png)', '', '   '):
            with self.subTest(label=label):
                with self.assertRaisesRegex(SentenceProjectionError, 'predicate label'):
                    project(':felix [' + label + '](ont:locatedIn){.predicate} :garden.')

    def test_old_reference_renderer_still_rejects_predicate_markers(self):
        project(MARKED)
        with self.assertRaisesRegex(MarkdownLinkError, 'does not implement'):
            render_mentions(MARKED, NAMES, source='cat.md')

    def test_reference_compiler_still_rejects_sentence_mode(self):
        metadata = '''LinkedData:
  version: 1
  language: en
  prefixes: {"": "https://example.org/#", ont: "https://example.org/vocab#"}
  sentence_triples:
    mode: registered_phrases
    relations:
      ont:locatedIn: {phrases: [is in]}
'''
        with self.assertRaises(CompilationError):
            compile_references([DocumentInput('cat.md', BARE, metadata)])


class TestProjectionConfiguration(unittest.TestCase):
    def test_meta_is_omitted_for_body_snapshots_in_all_standard_spellings(self):
        for extension in ('meta', 'markdown.extensions.meta', 'markdown.extensions.meta:MetaExtension'):
            with self.subTest(extension=extension):
                self.assertEqual(triples(project('animal:felix is in :garden.',
                                                  extensions=[extension])), (TRIPLE,))

    def test_unknown_bare_and_link_prefixes_remain_diagnostic_barriers(self):
        result = project('unknown:felix is in [garden](unknown:garden).')
        self.assertEqual(references(result), ())
        self.assertEqual(len(result.diagnostics), 2)
        self.assertEqual(triples(result), ())

    def test_raw_source_is_converted_once(self):
        original = markdown.Markdown.convert
        inputs = []

        def capture(converter, text):
            inputs.append(text)
            return original(converter, text)

        with patch.object(markdown.Markdown, 'convert', capture):
            project(BARE)
        self.assertEqual(inputs, [BARE])

    def test_conversion_state_and_reference_definitions_do_not_leak(self):
        expected = project(BARE)
        project('<span>raw</span>')
        project('[cat][id]\n\n[id]: :felix')
        self.assertEqual(project(BARE), expected)
        self.assertEqual(references(project('[cat][id]')), ())

    def test_extension_names_accept_one_shot_iterables_and_settings_are_snapshots(self):
        settings = deepcopy(DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
        before = deepcopy(settings)
        self.assertEqual(project(BARE, extensions=iter(DEFAULT_MARKDOWN_EXTENSIONS),
                                  extension_configs=settings), project(BARE))
        self.assertEqual(settings, before)
        factory = markdown.Markdown
        settings = {'unused': {'options': ['original']}}

        def mutate_settings(*args, **kwargs):
            kwargs['extension_configs']['unused']['options'].append('mutated')
            return factory(*args, **kwargs)

        with patch.object(markdown, 'Markdown', mutate_settings):
            self.assertEqual(triples(project(BARE, extension_configs=settings)), (TRIPLE,))
        self.assertEqual(settings, {'unused': {'options': ['original']}})

    def test_invalid_input_shapes_and_extension_instances_fail(self):
        from markdown.extensions.attr_list import AttrListExtension
        for options in ({'text': None}, {'namespaces': {}}, {'source': ''}, {'source': 1},
                        {'extensions': 'extra'}, {'extensions': ['']},
                        {'extensions': [AttrListExtension()]}, {'extension_configs': []}):
            with self.subTest(options=options):
                args = dict(text=BARE, namespaces=NAMES, source='cat.md')
                args.update(options)
                with self.assertRaises((TypeError, ValueError)):
                    project_sentence_inputs(**args)

    def test_empty_document_has_no_containers(self):
        self.assertEqual(project('').containers, ())

    def test_module_import_does_not_load_markdown_yaml_or_oxie(self):
        root = Path(__file__).resolve().parents[1]
        code = f'''
import sys
sys.path.insert(0, {str(root)!r})
import markdown_ld.python_markdown_sentences
for name in ('oxie', 'markdown', 'yaml', 'rdflib', 'pymdownx'):
    assert not any(module == name or module.startswith(name + '.') for module in sys.modules), name
'''
        result = subprocess.run([sys.executable, '-I', '-S', '-c', code],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
