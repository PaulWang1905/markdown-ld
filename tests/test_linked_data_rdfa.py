'''Whole-sentence declarations, RDFa HTML, and original assertion provenance.'''
import hashlib
import unittest
from xml.etree.ElementTree import fromstring

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from markdown_ld.analysis import analyze_statements
from markdown_ld.compiler import DocumentInput, compile_references
from markdown_ld.markdown_output import compile_markdown
from markdown_ld.rdfa import RdfaError
from markdown_ld.rendering import AnchorError, render_statements
from markdown_ld.serialization import document_graph
from markdown_ld.workspace import load_workspace


BASE = 'https://example.org/#'
RULES = '''version: 1
language: en
prefixes: {"": "https://example.org/#"}
terms:
  ":felix": {labels: {en: Felix}}
  ":garden": {labels: {en: "the garden"}}
sentence_triples:
  relations:
    ":locatedIn": {phrases: [is in]}
'''
HEADER = 'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}'
ACTIVE = 'LinkedData: {version: 1}'
ROLES = '{about=":felix" property=":locatedIn" resource=":garden"}'
SPAN = '[In the garden, Felix is resting.]'+ROLES
AUTO = ':felix is in :garden.'
MARKED = '[Felix](:felix) [is in](:locatedIn){.predicate} :garden.'
PAGE = 'https://example.org/story'


class TestRdfaSentences(unittest.TestCase):
    def setUp(self):
        self.workspace = load_workspace(RULES, source='rules.yml')

    def compile(self, body, header=HEADER):
        return compile_markdown([DocumentInput('cats.md', body, header, PAGE)],
                                workspace=self.workspace).documents[0]

    def test_three_authoring_forms_share_a_fact_and_keep_their_separate_source_ranges(self):
        body = '猫.\r\n\r\n'+SPAN+'\r\n\r\n'+AUTO+' '+MARKED+' '+AUTO
        result = self.compile(body)
        records = result.assertion_sources
        self.assertEqual([(r.syntax, r.line, body[r.start:r.end]) for r in records],
                         [('rdfa', 3, SPAN), ('registered', 5, AUTO), ('marked', 5, MARKED),
                          ('registered', 5, AUTO)])
        self.assertEqual(len({r.occurrence.ordinal for r in records}), 4)
        self.assertEqual(len({a.triple for a in result.assertions}), 1)
        self.assertEqual(len(document_graph(result).assertions), 1)
        self.assertEqual(len(document_graph(result).mentions), 2)
        self.assertIn('In the garden, Felix is resting.', result.markdown)
        self.assertNotIn('about=', result.markdown)
        self.assertEqual(result.provenance.body_digest, hashlib.sha256(body.encode()).hexdigest())
        self.assertEqual(result.provenance.metadata_digest, hashlib.sha256(HEADER.encode()).hexdigest())

    def test_configuration_fingerprint_handles_reordered_inputs_and_changed_rules(self):
        doc = DocumentInput('x.md', AUTO, HEADER, PAGE)
        def fingerprint(workspace, docs):
            return next(d.provenance for d in compile_markdown(docs, workspace=workspace).documents if d.source == 'x.md')
        other = DocumentInput('y', '', ACTIVE)
        self.assertEqual(fingerprint(self.workspace, [doc, other]), fingerprint(self.workspace, [other, doc]))
        renamed = load_workspace(RULES, source='/different/private/location')
        self.assertEqual(fingerprint(self.workspace, [doc]), fingerprint(renamed, [doc]))
        changed = load_workspace(RULES.replace('locatedIn', 'livesIn'), source='rules.yml')
        self.assertNotEqual(fingerprint(self.workspace, [doc]).configuration_digest,
                            fingerprint(changed, [doc]).configuration_digest)

    def test_rdfa_html_wraps_only_accepted_sentences_preserving_their_nodes_and_tails(self):
        body = 'We watched. '+AUTO+' '+MARKED+' We stayed.\n\n:felix is not in :garden.'
        doc = DocumentInput('cats.md', body, HEADER)
        default = render_statements(doc, workspace=self.workspace)
        result = render_statements(doc, workspace=self.workspace, rdfa=True)
        dom = fromstring('<main>'+result.html+'</main>')
        self.assertEqual(result.assertions, default.assertions)
        self.assertEqual(''.join(dom.itertext()), ''.join(fromstring('<main>'+default.html+'</main>').itertext()))
        spans = dom.findall('.//span[@property]')
        self.assertEqual([s.attrib for s in spans], [
            {'about': BASE+'felix', 'property': BASE+'locatedIn', 'resource': BASE+'garden'}]*2)
        self.assertEqual([''.join(s.itertext()) for s in spans], ['Felix is in the garden.']*2)
        self.assertEqual([a.text for a in spans[1].iter('a')], ['Felix', 'is in'])

    def test_explicit_roles_remain_authoritative_with_semantic_slots_and_alternate_order(self):
        body = '[:garden contains :felix.]'+ROLES
        result = self.compile(body)
        self.assertEqual(result.markdown, 'the garden contains Felix.')
        self.assertEqual([r.mention.spelling for r in result.mentions], [':garden', ':felix'])
        claim, = result.assertions
        self.assertEqual((claim.triple.subject, claim.triple.object), (BASE+'felix', BASE+'garden'))
        # Raw HTML elsewhere no longer blocks RDFa; inside an RDFa sentence it fails.
        html = render_statements(DocumentInput('raw.md', '<b>Raw text</b>.', ACTIVE),
                                 workspace=self.workspace, rdfa=True).html
        self.assertIn('<b>Raw text</b>', html)
        with self.assertRaisesRegex(RdfaError, 'raw HTML inside an RDFa sentence'):
            self.compile('[In the garden, <b>Felix</b> is resting.]' + ROLES, ACTIVE)

    def test_authored_span_works_without_phrase_mode_including_quote_and_links(self):
        body = '> [In the *garden*, [Felix](:felix) is resting.]'+ROLES
        result = self.compile(body, ACTIVE)
        self.assertEqual(result.markdown, '> In the *garden*, [Felix](<'+BASE+'felix>) is resting.')
        self.assertEqual([m.mention.spelling for m in result.mentions], [':felix'])
        metadata = 'LinkedData: {version: 1, language: en, prefixes: {"": "'+BASE+'"}}'
        self.assertEqual(len(analyze_statements(DocumentInput('src', SPAN, metadata)).assertions), 1)
        for cfg in ({}, {'extensions': DEFAULT_MARKDOWN_EXTENSIONS, 'extension_configs': DEFAULT_MARKDOWN_EXTENSION_CONFIGS}):
            self.assertEqual(len(render_statements(result.original, workspace=self.workspace, **cfg).assertions), 1)

    def test_visible_text_never_overrides_roles_and_negative_wording_has_a_diagnostic(self):
        body = '[The garden is not in Felix.]'+ROLES
        doc = self.compile(body, ACTIVE)
        self.assertEqual(doc.assertions[0].triple.subject, BASE+'felix')
        self.assertEqual([d.code for d in doc.diagnostics], ['rdfa_wording'])
        for wording in ('Nobody is in the garden.', 'Nothing is in the garden.', 'In the garden, no cat is resting.'):
            with self.subTest(wording=wording):
                doc = self.compile('['+wording+']'+ROLES, ACTIVE)
                self.assertEqual(len(doc.assertions), 1)
                self.assertEqual([d.code for d in doc.diagnostics], ['rdfa_wording'])
        for wording in ('Felix is in the garden.', "Felix is in Noël's garden."):
            with self.subTest(wording=wording):
                self.assertEqual(self.compile('['+wording+']'+ROLES, ACTIVE).diagnostics, ())

    def test_protected_examples_and_ordinary_documents_stay_inert(self):
        for body in ('`'+SPAN+'`', '    '+SPAN, '```md\n'+SPAN+'\n```'):
            result = self.compile(body, ACTIVE)
            self.assertEqual((result.markdown, result.assertions), (body, ()))
        doc = self.compile(SPAN, None)
        self.assertEqual((doc.markdown, doc.assertions), (SPAN, ()))
        with self.assertRaisesRegex(RdfaError, 'statement compilation'):
            compile_references([DocumentInput('ref.md', SPAN, ACTIVE)], workspace=self.workspace)

    def test_bracketed_text_without_an_assigned_role_stays_ordinary_prose(self):
        # Rendered as literal text at d3e3d96; only about=, property= or resource= commits to RDFa.
        for text in ('[x]{rel=nofollow}', '[name]{ about }', '[a]{typeof=Person}', '[b]{content="c"}'):
            body = 'See ' + text + ' and :felix.'
            with self.subTest(text=text):
                html = render_statements(DocumentInput('a.md', body, ACTIVE), workspace=self.workspace).html
                self.assertIn(text, html)
                compiled, = compile_references([DocumentInput('a.md', body, ACTIVE)],
                                               workspace=self.workspace).documents
                self.assertIn(text, compiled.html)
        # An assigned role still commits the braces, so an unsupported extra attribute fails.
        for extra in ('rel=nofollow', 'typeof=":Cat"'):
            with self.subTest(extra=extra), self.assertRaisesRegex(RdfaError, 'unexpected'):
                self.compile(SPAN[:-1] + ' ' + extra + '}')

    def test_tilde_fenced_teaching_examples_with_blank_lines_never_assert(self):
        examples = ('~~~~md\n\n'+SPAN+'\n\n'+AUTO+'\n\n~~~~',
                    '> ~~~md\n>\n> '+SPAN+'\n>\n> ~~~',
                    '- ~~~md\n\n    '+SPAN+'\n\n    ~~~')
        for exts in ((), ('fenced_code',), DEFAULT_MARKDOWN_EXTENSIONS):
            for example in examples:
                with self.subTest(example=example, extensions=exts):
                    result = render_statements(DocumentInput('tutorial.md', example, HEADER),
                                               workspace=self.workspace, extensions=exts)
                    self.assertEqual((result.assertions, result.mentions), ((), ()))
                    self.assertIn('<code', result.html)

    def test_raw_markup_in_fenced_examples_is_displayed_as_authored_code(self):
        inside = '~~~sample\n\n<div>Example</div>\n\n~~~'
        for body in (inside, '> '+inside.replace('\n', '\n> ')):
            doc = DocumentInput('example.md', body, ACTIVE)
            for exts in ((), ('fenced_code',)):
                html = render_statements(doc, workspace=self.workspace, extensions=exts).html
                self.assertIn('&lt;div&gt;Example&lt;/div&gt;', html)
                self.assertNotIn('<div>Example</div>', html)

    def test_rdfa_iri_character_references_decode_exactly_once(self):
        role = 'https://example.org/?q=one&amp;amp;other=two'
        result = self.compile(SPAN.replace(':garden', role))
        iri = 'https://example.org/?q=one&amp;other=two'
        self.assertEqual(result.assertions[0].triple.object, iri)
        html = render_statements(result.original, workspace=self.workspace).html
        self.assertEqual(fromstring(html).find('span').get('resource'), iri)

    def test_public_fragments_resolve_to_original_occurrences_and_keep_authored_ids(self):
        marked = MARKED.replace('(:felix)', '(:felix){#pet}')
        body = SPAN+' '+marked+' '+AUTO
        doc = self.compile(body)
        html = render_statements(doc.original, workspace=self.workspace, anchors=True, rdfa=True).html
        dom = fromstring('<main>'+html+'</main>')
        ids = [n.get('id') for n in dom.iter() if n.get('id')]
        self.assertCountEqual(ids, ['pet', *(m.anchor for m in doc.mentions), *(r.anchor for r in doc.assertion_sources)])
        self.assertEqual(dom.find(".//*[@id='pet']").text, 'Felix')
        self.assertEqual(doc.provenance.workspace_digest, hashlib.sha256(RULES.encode()).hexdigest())
        duplicate = DocumentInput('conflict.md', marked.replace('#pet', '#markdown-ld-mention-1'), HEADER)
        for document in (duplicate, DocumentInput('upper.md', marked.replace('#pet', 'ID="markdown-ld-mention-1"'), HEADER)):
            with self.assertRaisesRegex(AnchorError, 'conflicts with authored ID'):
                render_statements(document, workspace=self.workspace, anchors=True)

    def test_authored_mention_and_claim_ids_survive_an_inserted_earlier_mention(self):
        import markdown
        from markdown_ld.python_markdown_source import OUTPUT_EXTENSIONS

        for syntax in ('#resting', 'id="resting"'):
            sentence = '[[Felix](:felix){#pet} is resting.]' + ROLES[:-1] + ' ' + syntax + '}'
            for before in ('', ':garden.\n\n'):
                original = DocumentInput('cats.md', before + sentence, ACTIVE, PAGE+'?edition=1')
                batch = compile_markdown([original], workspace=self.workspace)
                doc, = batch.documents
                record, = doc.assertion_sources
                backlink, = batch.backlinks(BASE+'felix')
                self.assertEqual((record.authored_anchor, backlink.mention.authored_anchor), ('resting', 'pet'))
                self.assertEqual(backlink.href, PAGE+'?edition=1#pet')
                self.assertEqual(doc.original.body[record.start:record.end], sentence)
                outputs = (markdown.markdown(doc.markdown_with_anchors(), extensions=OUTPUT_EXTENSIONS),
                           render_statements(original, workspace=self.workspace, anchors=True).html)
                for html in outputs:
                    root = fromstring('<main>'+html+'</main>')
                    ids = [node.attrib['id'] for node in root.iter() if 'id' in node.attrib]
                    self.assertCountEqual(ids, ['resting', 'pet', record.anchor, *(m.anchor for m in doc.mentions)])
                    self.assertEqual(''.join(root.find(".//*[@id='resting']").itertext()), 'Felix is resting.')
                    self.assertEqual(root.find(".//*[@id='pet']").text, 'Felix')

    def test_anchored_markdown_refuses_duplicate_and_reserved_fragment_targets(self):
        from urllib.parse import unquote, urlsplit

        doc = DocumentInput('cat.md', '[cat](:felix){id="café&amp;cat"}', ACTIVE, PAGE)
        link, = compile_markdown([doc], workspace=self.workspace).backlinks(BASE+'felix')
        self.assertEqual(link.mention.authored_anchor, 'café&cat')
        self.assertEqual(unquote(urlsplit(link.href).fragment), 'café&cat')
        target = fromstring(render_statements(doc, workspace=self.workspace, anchors=True).html).find('.//a')
        self.assertEqual(target.get('id'), link.mention.authored_anchor)
        with self.assertRaisesRegex(AnchorError, 'multiple HTML ID attributes'):
            self.compile('[one](:felix){id=one ID=two}')
        with self.assertRaisesRegex(AnchorError, 'cats.md: .*duplicate authored ID'):
            self.compile('[one](:felix){#pet} and [two](:garden){#pet}.')
        with self.assertRaisesRegex(AnchorError, 'conflicts with authored ID'):
            self.compile('[one](:felix){#markdown-ld-mention-1}').markdown_with_anchors()
        for invalid in ('#bad/id', 'id="with space"', '#same id=same'):
            with self.subTest(invalid=invalid), self.assertRaises(RdfaError):
                self.compile(SPAN[:-1]+' '+invalid+'}')

    def test_malformed_attributes_contexts_and_sentence_boundaries_fail_atomically(self):
        for body in ('[Felix is in the garden.]'+ROLES[:-1],
                     '[Felix is in the garden.]'+ROLES.replace('about=', 'ABOUT='),
                     SPAN.replace('resource=":garden"', 'about=":garden"'),
                     SPAN.replace('resource=":garden"', 'property=":locatedIn" resource=":garden"'),
                     SPAN.replace('property=":locatedIn"', 'property=":is :in"'),
                     SPAN.replace(':locatedIn', 'missing:property'),
                     '[In the garden.]'+ROLES, '[The one who is in the garden.]'+ROLES,
                     '[The garden is in.]'+ROLES, '[Felix is resting. He sleeps.]'+ROLES,
                     'What if '+SPAN, SPAN+'today.', '# '+SPAN, '**'+SPAN+'**',
                     '[Felix [is in](:locatedIn){.predicate} the garden.]'+ROLES,
                     SPAN+'{about=":garden"}', '['+SPAN+']'+ROLES):
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, 'cats.md'):
                self.compile(body)
        for language in (None, 'fr'):
            h = 'LinkedData: {version: 1, prefixes: {"": "'+BASE+'"}'+(', language: '+language if language else '')+'}'
            with self.assertRaisesRegex(RdfaError, 'language en'):
                analyze_statements(DocumentInput('language.md', SPAN, h))

    def test_dependent_clause_wording_is_refused_while_complete_intransitive_clause_preserves_roles(self):
        for fragment in ('[Before Felix sleeps.]', '[After Felix sleeps.]',
                         '[Until Felix sleeps.]', '[Even though Felix sleeps.]',
                         '[In the, Felix sleeps.]', '[In who, Felix sleeps.]',
                         '[Did Felix sleeps.]', '[Does Felix sleeps.]'):
            with self.subTest(fragment=fragment), self.assertRaises(RdfaError):
                self.compile(fragment + ROLES)
        for valid in ('[Felix sleeps.]', '[In the garden, Felix sleeps.]'):
            with self.subTest(valid=valid):
                result = self.compile(valid + ROLES)
                claim, = result.assertions
                self.assertEqual((claim.triple.subject, claim.triple.predicate, claim.triple.object),
                                 (BASE + 'felix', BASE + 'locatedIn', BASE + 'garden'))

    def test_quoted_headings_and_table_cells_keep_their_own_context(self):
        table = '> | Observation |\n> | --- |\n> | ' + SPAN + ' |'
        for body in ('> # ' + SPAN, '> ' + SPAN + '\n> ===', table):
            doc = DocumentInput('quoted.md', body, HEADER)
            for run in (analyze_statements, render_statements):
                with self.subTest(body=body, api=run.__name__), self.assertRaisesRegex(
                        RdfaError, 'unsupported RDFa sentence container'):
                    run(doc, workspace=self.workspace, extensions=('tables',))
            with self.assertRaisesRegex(RdfaError, 'unsupported RDFa sentence container'):
                compile_markdown([doc], workspace=self.workspace)
        self.assertEqual(len(self.compile('> ' + SPAN).assertions), 1)

    def test_backlinks_return_visible_entity_occurrences_with_source_and_public_anchors(self):
        named = DocumentInput('a.md', MARKED + '\n\n:felix', HEADER, PAGE + '?v=1#old')
        local = DocumentInput('b.md', '[Another cat](:felix) and `:felix`.', ACTIVE)
        plain = DocumentInput('plain.md', ':felix')
        data = DocumentInput('data.md', '~~~markdown-ld\n:felix :p :garden .\n~~~', ACTIVE)
        batch = compile_markdown([named, local, data, plain], workspace=self.workspace)
        matches = batch.backlinks(BASE + 'felix')
        self.assertEqual([m.document.source for m in matches], ['a.md', 'a.md', 'b.md'])
        self.assertEqual([m.document.original.body[m.mention.start:m.mention.end] for m in matches],
                         ['[Felix](:felix)', ':felix', '[Another cat](:felix)'])
        self.assertIsNone(matches[-1].href)
        self.assertEqual(batch.backlinks(BASE + 'locatedIn'), ())
        self.assertEqual(batch.backlinks('Felix'), ())
        html = render_statements(named, workspace=self.workspace, anchors=True).html
        for match in matches[:2]:
            self.assertEqual(match.href, PAGE + '?v=1#' + match.mention.anchor)
            self.assertIn('id="' + match.mention.anchor + '"', html)
        rebuilt = compile_markdown([local], workspace=self.workspace)
        self.assertEqual([m.document.source for m in rebuilt.backlinks(BASE + 'felix')], ['b.md'])
