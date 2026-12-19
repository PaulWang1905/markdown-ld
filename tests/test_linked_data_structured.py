'''Structured assertions, RDF terms, graph boundaries and provenance through public APIs.'''
import json
import unittest
from unittest.mock import patch

from rdflib import BNode, Dataset, Graph, Literal, Namespace, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import PROV, RDF, RDFS, XSD

from _markdown_profile import DEFAULT_MARKDOWN_EXTENSIONS, DEFAULT_MARKDOWN_EXTENSION_CONFIGS
from markdown_ld.analysis import analyze_statements
from markdown_ld.compiler import DocumentInput, compile_references
from markdown_ld.markdown_output import compile_markdown
from markdown_ld.rdf_terms import BlankNode, RdfLiteral, RdfTriple
from markdown_ld.rendering import render_statements
from markdown_ld.serialization import DocumentGraph, document_graph, serialize_dataset, serialize_jsonld, serialize_turtle


E = Namespace('https://example.org/entities.html#')
O = Namespace('https://example.org/vocab#')
PAGE = 'https://example.org/post/garden.html'
MENTIONS = URIRef('https://schema.org/mentions')
HEADER = '''Title: A cat in the garden
LinkedData:
  version: 1
  language: en
  prefixes:
    "": "https://example.org/entities.html#"
    ont: "https://example.org/vocab#"
    rdfs: "http://www.w3.org/2000/01/rdf-schema#"
    skos: "http://www.w3.org/2004/02/skos/core#"
'''
FACT = ':felix ont:locatedIn :garden .'
GARDEN = ':felix a ont:Cat ; rdfs:label "Felix"@en ; ont:locatedIn :garden .\n:garden a ont:Place .'


def fence(data):
    return '```markdown-ld\n' + data + '\n```'


def compile_one(body, name='garden.md', iri=PAGE, metadata=HEADER):
    return compile_markdown([DocumentInput(name, body, metadata, iri)]).documents[0]


class TestStructuredInput(unittest.TestCase):
    def test_worked_garden_has_six_independently_parsed_triples_and_a_readable_body(self):
        prose = 'There is a [cat](:felix) in the [garden](:garden).'
        body = prose + '\r\n\r\n' + fence(GARDEN).replace('\n', '\r\n')
        doc = compile_one(body)
        self.assertEqual(len(doc.assertions), 4)
        self.assertEqual(doc.diagnostics, ())
        self.assertEqual(doc.metadata, 'Title: A cat in the garden\n')
        self.assertEqual(doc.markdown.strip(), prose.replace('(:felix)', '(<'+str(E.felix)+'>)')
                         .replace('(:garden)', '(<'+str(E.garden)+'>)'))
        expected = Graph()
        for triple in ((URIRef(PAGE), MENTIONS, E.felix), (URIRef(PAGE), MENTIONS, E.garden),
                       (E.felix, RDF.type, O.Cat), (E.felix, RDFS.label, Literal('Felix', lang='en')),
                       (E.felix, O.locatedIn, E.garden), (E.garden, RDF.type, O.Place)):
            expected.add(triple)
        graph = document_graph(doc)
        for output, fmt in ((serialize_turtle(graph.triples), 'turtle'), (serialize_jsonld(graph.triples), 'json-ld')):
            self.assertTrue(isomorphic(expected, Graph().parse(data=output, format=fmt)))
        self.assertEqual([(s.line, s.syntax, body[s.start:s.end]) for s in doc.assertion_sources],
                         [(3, 'turtle', body.split('\r\n\r\n')[1])] * 4)

    def test_consuming_a_leading_fence_preserves_following_prose_and_list_structure(self):
        for prefix, continuation, expected in (('', '', '<p>'), ('- ', '  ', '<ul>'), ('> - ', '>   ', '<ul>')):
            marked = prefix + fence(FACT).replace('\n', '\n'+continuation)
            body = marked+'\n'+continuation+'See [Felix](:felix).'
            doc = compile_one(body)
            html = render_statements(doc.original).html
            self.assertIn(expected, html)
            self.assertNotIn('<pre>', html)
            self.assertEqual(len(doc.assertions), 1)
            mention, = doc.mentions
            self.assertEqual(body[mention.start:mention.end], '[Felix](:felix)')
            self.assertEqual(doc.assertion_sources[0].start, 0)

    def test_removing_a_fence_keeps_tight_lists_and_continuing_quotes_whole(self):
        def nested(prefix):
            return prefix + fence(FACT).replace('\n', '\n' + prefix)
        for body, expected in (
                ('- first item\n' + nested('  ') + '\n- second item', '- first item\n- second item'),
                ('- first\n- second\n' + nested('  ') + '\n- third', '- first\n- second\n- third'),
                ('1. one\n2. ' + fence(FACT).replace('\n', '\n   ') + '\n3. three', '1. one\n3. three'),
                ('> Quote one.\n' + nested('> ') + '\n> Quote two.', '> Quote one.\n>\n> Quote two.'),
                ('> Quote one.\n' + nested('> ') + '\n>\n> Quote two.', '> Quote one.\n>\n> Quote two.'),
                ('Para one.\n' + fence(FACT) + '\nPara two.', 'Para one.\n\nPara two.'),
                ('Para one.\n\n' + fence(FACT) + '\n- item', 'Para one.\n\n- item'),
                ('- first item\n' + nested('  ') + '\n    - nested item', '- first item\n    - nested item'),
                ('1. first\n' + nested('   ') + '\n    1. nested', '1. first\n    1. nested'),
                # CommonMark cannot start this list inside a paragraph.
                ('1. first\n' + nested('   ') + '\n    3. nested', '1. first\n\n    3. nested'),
                # A tight item's text continues; a blank line would end the
                # list in Python-Markdown at a two-column continuation.
                ('- a\n' + nested('  ') + '\n  more\n- b', '- a\n  more\n- b'),
                ('- a\n' + nested('  ') + '\n  - n', '- a\n  - n'),
                # A quote line holding only > belongs to the quote, not the fence.
                ('> First.\n>\n' + fence(FACT) + '\n> Second.', '> First.\n>\n\n> Second.'),
                ('> Quote.\n>\n' + fence(FACT) + '\nAfter.', '> Quote.\n>\n\nAfter.'),
                ('- a\n  > q\n' + nested('  > ') + '\n  > - n', '- a\n  > q\n  >\n  > - n'),
                # The item's text moves onto its marker line, even after a paragraph.
                ('Intro\n- ' + fence(FACT).replace('\n', '\n  ') + '\n  more', 'Intro\n- more')):
            with self.subTest(body=body):
                doc = compile_one(body)
                self.assertEqual(len(doc.assertions), 1)
                self.assertEqual(doc.markdown, expected)
        # Indented code cannot move onto a list marker line.
        with self.assertRaisesRegex(ValueError, 'garden.md:4: .*content column'):
            compile_one('- ' + fence(FACT).replace('\n', '\n  ') + '\n      code')

    def test_fence_removal_keeps_quote_nesting_and_refuses_merged_blocks(self):
        def nested(prefix):
            return prefix + fence(FACT).replace('\n', '\n' + prefix)
        for body, expected in (
                # Quotes continue by CommonMark's reading, not by the marker spelling.
                (' > a\n' + nested(' > ') + '\n> b', ' > a\n >\n> b'),
                ('> > a\n' + nested('> > ') + '\n>> b', '> > a\n> >\n>> b'),
                # A quote that the fence opened still starts on its own.
                ('- a\n' + nested('> ') + '\n> b', '- a\n\n> b'),
                # An item marker alone on its line keeps its content below it.
                ('1.\n' + nested('   ') + '\n   text', '1.\n   text'),
                # Text after a block that is not a paragraph stays in the item.
                ('- a\n' + nested('  ') + '\n' + nested('  ') + '\n  b', '- a\n  b'),
                ('- a\n  ***\n' + nested('  ') + '\n  b', '- a\n  ***\n  b')):
            with self.subTest(body=body):
                self.assertEqual(compile_one(body).markdown, expected)
        for body in ('1. a\n\n' + fence(FACT) + '\n\n1. b',         # two lists would merge
                     '- a\n' + fence(FACT) + '\n    code',             # code would join the item
                     '- a\n' + fence(FACT) + '\n  b',                  # text would join the item
                     nested('- - ').replace('\n- - ', '\n    ') + '\n  more',   # outer item would vanish
                     '- ' + fence(FACT).replace('\n', '\n  ') + '\n  - - -'):   # a rule would replace the list
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, 'garden.md:[0-9]+: '):
                compile_one(body)

    def test_repeated_emissions_remain_occurrences_and_bnodes_have_fence_scope(self):
        block = fence(FACT + '\n' + FACT + '\n_:claim ont:attribution :witness ; ont:said "cat:Felix" .')
        doc = compile_one(block + '\n\n' + block)
        self.assertEqual([a.ordinal for a in doc.assertions], list(range(1, 9)))
        graph = document_graph(doc)
        self.assertEqual(len(graph.assertions), 5)
        blank = [a.triple.subject for a in doc.assertions if isinstance(a.triple.subject, BlankNode)]
        self.assertEqual(len(set(blank)), 2)
        self.assertEqual(blank[::2], blank[1::2])
        self.assertEqual(serialize_turtle(graph.triples), serialize_turtle(document_graph(compile_one(doc.original.body)).triples))

    def test_a_horizontal_rule_after_a_fence_does_not_turn_it_into_a_heading(self):
        for prefix in ('', '> '):
            body = prefix + (fence(FACT) + '\n---').replace('\n', '\n' + prefix)
            with self.subTest(prefix=prefix):
                doc = compile_one(body)
                self.assertEqual(len(doc.assertions), 1)
                self.assertEqual(doc.markdown, prefix + '---')
                self.assertIn('<hr', render_statements(doc.original).html)

    def test_language_datatypes_numeric_lexicals_unicode_and_escapes(self):
        data = ':felix ont:value +007, -.70, +1.2E02, true, "0003"^^<urn:datatype>, "猫\\nÉ"@FR .'
        doc = compile_one(fence(data))
        vals = [a.triple.object for a in doc.assertions]
        self.assertEqual([v.value for v in vals], ['+007', '-.70', '+1.2E02', 'true', '0003', '猫\nÉ'])
        self.assertEqual([v.datatype for v in vals], [str(XSD.integer), str(XSD.decimal), str(XSD.double),
                                                       str(XSD.boolean), 'urn:datatype', None])
        self.assertEqual(vals[-1].language, 'fr')
        output = serialize_jsonld(document_graph(doc).triples)
        self.assertIn({'@value': '+007', '@type': str(XSD.integer)}, json.loads(output)[0][str(O.value)])
        self.assertIn('"猫\\nÉ"@fr', serialize_turtle(document_graph(doc).triples))

    def test_multiline_literal_retains_its_original_characters_in_a_quoted_fence(self):
        expected = 'one\r\ntwo\rthree\nfour\x00\ufffd'
        body = ('> ~~~markdown-ld\r\n> :felix ont:note """one\r\n> two\r> three\n'
                '> four\x00\ufffd""" .\r\n> ~~~')
        doc = compile_one(body)
        fact, = doc.assertions
        self.assertEqual(fact.triple.object.value, expected)
        self.assertIn('pyoxigraph', dict(doc.provenance.parser_versions))
        self.assertEqual(doc.original.body, body)
        encoded = json.loads(serialize_jsonld(document_graph(doc).triples))
        self.assertEqual(encoded[0][str(O.note)], [{'@value': expected}])

    def test_turtle_subjects_require_a_predicate_and_invalid_fences_abort_the_batch(self):
        good = DocumentInput('first.md', fence(FACT), HEADER)
        for invalid in ('<urn:subject> .', '[] .', '(:felix) .', r':s ont:p "\uWXYZ" .',
                        ':s^ont:path ont:p :o .', ':s ont:p << :s ont:p :o >> .'):
            bad = DocumentInput('second.md', fence(FACT + '\n' + invalid), HEADER)
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, 'second.md:.*invalid Turtle in markdown-ld fence'):
                compile_markdown([good, bad])
        valid = compile_one(fence('[ ont:where :garden ] .\n[] ont:where :garden .'))
        self.assertEqual(len(valid.assertions), 2)

    def test_turtle_relative_iri_resolution_preserves_path_query_and_fragment(self):
        doc = compile_one(fence('@base <https://example.org/a/b?old> .\n'
                                ':s ont:p <?new>, <../>, <#anchor>, <> .'))
        self.assertEqual([a.triple.object for a in doc.assertions],
                         ['https://example.org/a/b?new', 'https://example.org/',
                          'https://example.org/a/b?old#anchor', 'https://example.org/a/b?old'])

    def test_dates_colon_strings_and_rebound_schema_keep_their_term_kinds(self):
        header = HEADER + '    schema: "https://example.net/other-schema/"\n'
        body = '[Felix](:felix)\n\n'+fence(':felix schema:when "1954-04-26"^^<'+str(XSD.date)+'> ; '
                                              'schema:other ":garden", :garden .')
        doc = compile_one(body, metadata=header)
        graph = document_graph(doc)
        for text, fmt in ((serialize_turtle(graph.triples), 'turtle'), (serialize_jsonld(graph.triples), 'json-ld')):
            parsed = Graph().parse(data=text, format=fmt)
            other = Namespace('https://example.net/other-schema/')
            self.assertIn((URIRef(PAGE), MENTIONS, E.felix), parsed)
            self.assertIn((E.felix, other.when, Literal('1954-04-26', datatype=XSD.date)), parsed)
            self.assertIn((E.felix, other.other, Literal(':garden')), parsed)
            self.assertIn((E.felix, other.other, E.garden), parsed)

    def test_late_fence_labels_respect_language_precedence_and_predicate_identity(self):
        first = DocumentInput('use.md', ':felix', HEADER)
        for data, name in [(':felix rdfs:label "Chat"@fr, "Cat"@en .', 'Cat'),
                           (':felix rdfs:label "Cat"@en ; skos:prefLabel "Felix"@en .', 'Felix'),
                           ('@prefix rdfs: <https://other.test/#> .\n:felix rdfs:label "Wrong"@en .', '&#58;felix')]:
            last = DocumentInput('name.md', fence(data), HEADER)
            for order in ((first, last), (last, first)):
                results = compile_markdown(order).documents
                self.assertEqual(next(d.markdown for d in results if d.source == first.source), name)

    def test_reified_report_retains_attribution_without_asserting_the_reported_location(self):
        data = ('@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n'
                '_:claim a rdf:Statement ; rdf:subject :felix ; rdf:predicate ont:locatedIn ; '
                'rdf:object :garden ; <http://www.w3.org/ns/prov#wasAttributedTo> :witness .')
        doc = compile_one(fence(data))
        exported = Graph().parse(data=serialize_turtle(document_graph(doc).triples), format='turtle')
        claim, = exported.subjects(RDF.type, RDF.Statement)
        self.assertIn((claim, PROV.wasAttributedTo, E.witness), exported)
        self.assertIn((claim, RDF.object, E.garden), exported)
        self.assertNotIn((E.felix, O.locatedIn, E.garden), exported)
        self.assertEqual(len(doc.assertions), 5)

    def test_prefix_overrides_and_document_bases_are_local(self):
        doc = compile_one(fence('@prefix ont: <urn:local:> .\n<other> ont:test :garden .')+'\n'+fence(FACT))
        self.assertEqual(doc.assertions[0].triple, RdfTriple('https://example.org/post/other', 'urn:local:test', str(E.garden)))
        self.assertEqual(doc.assertions[1].triple.predicate, str(O.locatedIn))
        with self.assertRaisesRegex(ValueError, 'absolute IRI'):
            compile_one(fence('<other> ont:test :garden .'), iri=None)
        with self.assertRaises(ValueError):
            document_graph(compile_one('', iri=None))

    def test_errors_are_local_to_the_authored_input_and_atomic(self):
        for data, message in [(fence(':felix missing:where :garden .'), r'bad.md:4:'),
                              (fence(FACT).replace('markdown-ld', 'markdown-ld extra'), r'bad.md:3:'),
                              ('~~~markdown-ld\n'+FACT, r'bad.md:3:'),
                              (fence('"https://n.test" ont:p :garden .'), 'valid subject'),
                              (fence(':felix _:predicate :garden .'), 'valid predicate')]:
            docs = [DocumentInput('good.md', fence(FACT), HEADER), DocumentInput('bad.md', 'Hi.\n\n'+data, HEADER)]
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, message):
                compile_markdown(docs)
        with patch.dict('sys.modules', {'pyoxigraph': None}), self.assertRaisesRegex(ValueError, r'garden.md:1:.*markdown-ld\[rdf\]'):
            compile_one(fence(FACT))
        with self.assertRaisesRegex(ValueError, 'requires statement compilation'):
            compile_references([DocumentInput('reference.md', fence(FACT), HEADER)])

    def test_examples_protected_containers_quotes_lists_and_inactive_documents(self):
        marked = fence(FACT)
        for body in (marked.replace('markdown-ld','turtle'), '````md\n'+marked+'\n````',
                     '    '+marked.replace('\n', '\n    ')):
            doc = compile_one(body)
            self.assertEqual((doc.markdown, doc.assertions), (body, ()))
        for prefix, continuation in (('> ', '> '), ('- ', '  ')):
            body = prefix + marked.replace('\n', '\n'+continuation)
            self.assertEqual(len(compile_one(body).assertions), 1)
        for body in ('$$\n'+marked+'\n$$', '<pre>\n'+marked+'\n</pre>'):
            for run in (analyze_statements, render_statements):
                result = run(DocumentInput('examples.md', body, HEADER), extensions=DEFAULT_MARKDOWN_EXTENSIONS,
                             extension_configs=DEFAULT_MARKDOWN_EXTENSION_CONFIGS)
                self.assertEqual(result.assertions, ())
        doc = compile_one(marked, metadata=None)
        self.assertEqual((doc.markdown, doc.assertions), (marked, ()))

    def test_dataset_keeps_both_memberships_and_separates_independent_blank_nodes(self):
        doc = compile_one('[cat](:felix)\n\n'+fence(FACT+'\n_:same ont:said "猫" .'), iri=None)
        graphs = [document_graph(doc, iri=PAGE+n) for n in ('1', '2')]
        original = serialize_dataset(graphs)
        self.assertEqual(original, serialize_dataset(reversed(graphs)))
        dataset = Dataset()
        dataset.parse(data=original, format='json-ld')
        ids = []
        for graph in graphs:
            name = URIRef(graph.iri+'#assertions')
            self.assertIn((E.felix, O.locatedIn, E.garden), dataset.graph(name))
            anon, = dataset.graph(name).subjects(O.said, Literal('猫'))
            self.assertIsInstance(anon, BNode)
            ids.append(anon)
            self.assertIn((name, PROV.wasDerivedFrom, URIRef(graph.iri)), dataset.default_context)
            self.assertIn((URIRef(graph.iri), MENTIONS, E.felix), dataset.graph(URIRef(graph.iri+'#mentions')))
        self.assertNotEqual(*ids)
        with self.assertRaisesRegex(ValueError, 'duplicate canonical'):
            serialize_dataset([graphs[0]]*2)
        with self.assertRaisesRegex(ValueError, 'fragment'):
            document_graph(doc, iri=PAGE+'#bad')

    def test_symmetric_blank_nodes_have_reproducible_dataset_labels_after_assembly(self):
        first = '_:left ont:edge _:right .\n_:right ont:edge _:left .'
        second = '_:other ont:edge _:thing .\n_:thing ont:edge _:other .'
        left = compile_one(fence(first)+'\n\n'+fence(second))
        right = compile_one(fence(second)+'\n\n'+fence(first))
        one = serialize_dataset([document_graph(left)])
        self.assertEqual(one, serialize_dataset([document_graph(right)]))
        dataset = Dataset()
        dataset.parse(data=one, format='json-ld')
        graph = dataset.graph(URIRef(PAGE+'#assertions'))
        self.assertEqual(len(graph), 4)
        self.assertEqual(len(set(graph.subjects())), 4)

    def test_many_identical_anonymous_nodes_export_with_order_independent_labels(self):
        legs = ':felix ont:hasPart ' + ' , '.join(['[ a ont:Leg ]'] * 40) + ' .'
        tree = ':felix ont:hasPart [ ont:name "b" ; ont:hasPart [ ont:name "c" ] ] , [ ont:name "a" ] .'
        swapped = ':felix ont:hasPart [ ont:name "a" ] , [ ont:name "b" ; ont:hasPart [ ont:name "c" ] ] .'
        first = serialize_dataset([document_graph(compile_one(fence(legs) + '\n\n' + fence(tree)))])
        self.assertEqual(first, serialize_dataset([document_graph(compile_one(fence(swapped) + '\n\n' + fence(legs)))]))
        dataset = Dataset()
        dataset.parse(data=first, format='json-ld')
        graph = dataset.graph(URIRef(PAGE+'#assertions'))
        self.assertEqual(len(set(graph.objects(E.felix, O.hasPart))), 42)
        self.assertEqual(len(graph), 86)

    def test_authored_and_generated_mention_share_one_flat_fact_with_two_memberships(self):
        doc = compile_one('[Felix](:felix)\n\n'+fence('<'+PAGE+'> <'+str(MENTIONS)+'> :felix .'))
        graph = document_graph(doc)
        self.assertEqual((len(graph.mentions), len(graph.assertions), len(graph.triples)), (1, 1, 1))
        for group in json.loads(serialize_dataset([graph])):
            self.assertEqual(group['@graph'][0][str(MENTIONS)], [{'@id': str(E.felix)}])
        rows = list(graph.mentions)
        saved = DocumentGraph(PAGE, rows, ())
        rows.clear()
        self.assertEqual(saved.mentions, graph.mentions)

    def test_independent_sources_with_shared_public_base_keep_blank_nodes_apart(self):
        first, second = [compile_one(fence('_:same ont:p :garden .'), name=name)
                         for name in ('source-A', 'source-B')]
        self.assertNotEqual(first.assertions[0].triple.subject, second.assertions[0].triple.subject)
        with self.assertRaisesRegex(ValueError, 'duplicate canonical'):
            serialize_dataset([document_graph(first), document_graph(second)])

    def test_dataset_export_preserves_distinct_token_literals_on_blank_nodes(self):
        token = str(XSD.token)
        subject = BlankNode('b1')
        triples = (
            RdfTriple(subject, str(O.code), RdfLiteral('a  b', datatype=token)),
            RdfTriple(subject, str(O.code), RdfLiteral('a b', datatype=token)),
        )
        expected = [{'@value': 'a  b', '@type': token}, {'@value': 'a b', '@type': token}]
        flat = json.loads(serialize_jsonld(triples))
        self.assertEqual(flat[0][str(O.code)], expected)
        dataset = json.loads(serialize_dataset([DocumentGraph(PAGE, (), triples)]))
        assertions = next(g for g in dataset if g['@id'] == PAGE + '#assertions')
        self.assertEqual(len(assertions['@graph']), 1)
        self.assertEqual(assertions['@graph'][0][str(O.code)], expected)

    def test_term_validation_and_legacy_iri_sort_order(self):
        for args in (('x', None, 'relative datatype'), ('x', 'en', str(XSD.string)), ('x', 'en_US', None)):
            with self.assertRaises(ValueError):
                RdfLiteral(*args)
        with self.assertRaises(ValueError):
            RdfTriple('relative', 'urn:p', 'urn:o')
        for iri in ('urn:x%zz', 'urn:x%９９', 'urn:a b', 'urn:a\x7fb', 'https://[broken',
                    'https://[2001:db8::gggg]/', 'https://[::1%25eth0]/', 'https://example.org/a[1]',
                    'urn:a[b]', 'https://example.org:abc/'):
            with self.subTest(iri=iri):
                with self.assertRaises(ValueError):
                    RdfTriple(iri, 'urn:p', 'urn:o')
                with self.assertRaises(ValueError):
                    RdfTriple('urn:s', iri, 'urn:o')
                with self.assertRaises(ValueError):
                    RdfTriple('urn:s', 'urn:p', iri)
                with self.assertRaises(ValueError):
                    RdfLiteral('x', datatype=iri)
        ipv6 = 'https://[2001:db8::1]:8080/item'
        urn = 'urn:example:item'
        valid = RdfTriple(ipv6, urn, RdfLiteral('ok', datatype=ipv6))
        self.assertEqual((valid.subject, valid.predicate, valid.object.datatype), (ipv6, urn, ipv6))
        self.assertEqual(RdfTriple(urn, ipv6, ipv6).object, ipv6)
        triples = [RdfTriple('urn:s'+end, 'urn:p', 'urn:o') for end in ('!', '')]
        self.assertTrue(serialize_turtle(triples).startswith('<urn:s> '))
