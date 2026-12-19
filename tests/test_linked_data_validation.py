'''Offline acceptance, failure reports and boundaries of the optional SHACL adapter.'''
import logging
import unittest
from importlib.util import find_spec
from unittest.mock import patch

from markdown_ld.rdf_terms import BlankNode, RdfLiteral, RdfTriple
from markdown_ld.validation import validate_shacl


SHAPES = '''@prefix sh: <http://www.w3.org/ns/shacl#> .
<shape> a sh:NodeShape ; sh:targetNode <cat> ;
  sh:property [ sh:path <name> ; sh:minCount 1 ; sh:languageIn ("en") ] .
'''
BASE = 'https://example.org/'


class TestShacl(unittest.TestCase):
    def test_optional_dependency_diagnostic(self):
        with patch.dict('sys.modules', {'pyshacl': None}), self.assertRaisesRegex(ValueError, r'markdown-ld\[shacl\]'):
            validate_shacl((), SHAPES)

    @unittest.skipUnless(find_spec('pyshacl'), 'requires the shacl extra')
    def test_valid_and_invalid_data_are_distinct_from_invalid_shapes(self):
        from rdflib import Graph, URIRef
        from rdflib.namespace import SH

        def validate(rows):
            return validate_shacl(iter(rows), SHAPES, base_iri=BASE, source='garden.ttl')

        valid = RdfTriple(BASE+'cat', BASE+'name', RdfLiteral('Felix', language='en'))
        with patch('socket.socket.connect', side_effect=AssertionError('unexpected network connection')):
            report = validate([valid, valid])
            self.assertTrue(report.conforms)
            self.assertIn('Conforms: True', report.text)
            report = validate([])
            self.assertFalse(report.conforms)
            self.assertEqual(report.turtle, validate([]).turtle)
            graph = Graph().parse(data=report.turtle, format='turtle')
            self.assertIn(URIRef(BASE+'cat'), graph.objects(None, SH.focusNode))
            self.assertIn(URIRef(BASE+'name'), graph.objects(None, SH.resultPath))
            wrong = RdfTriple(valid.subject, valid.predicate, RdfLiteral('Félix', language='fr'))
            self.assertFalse(validate([wrong]).conforms)
        # pySHACL also writes the MetaSHACL report to stderr. Its logger replaces
        # every handler on each call, so disable the logger to keep test output quiet.
        with self.assertRaisesRegex(ValueError, 'garden.ttl'), \
                patch.object(logging.getLogger('pyshacl-validate'), 'disabled', True):
            validate_shacl([], SHAPES.replace('minCount 1', 'minCount "one"'), base_iri=BASE, source='garden.ttl')
        with self.assertRaisesRegex(ValueError, 'broken.ttl'):
            validate_shacl([], 'invalid Turtle', source='broken.ttl')

    @unittest.skipUnless(find_spec('pyshacl'), 'requires the shacl extra')
    def test_unicode_line_separator_in_message_preserves_valid_report_turtle(self):
        import pyoxigraph as ox
        from rdflib import Graph
        from rdflib.namespace import SH

        message = 'first\u2028second'
        shapes = ('@prefix sh: <http://www.w3.org/ns/shacl#> .\n'
                  '<shape> a sh:NodeShape ; sh:targetNode <cat> ;\n'
                  f'  sh:property [ sh:path <name> ; sh:minCount 1 ; sh:message "{message}" ] .\n')
        report = validate_shacl((), shapes, base_iri=BASE, source='message.ttl')
        self.assertFalse(report.conforms)
        self.assertTrue(list(ox.parse(input=report.turtle, format=ox.RdfFormat.TURTLE)))
        graph = Graph().parse(data=report.turtle, format='turtle')
        messages = [str(value) for value in graph.objects(None, SH.resultMessage)]
        self.assertEqual(messages, [message])

    @unittest.skipUnless(find_spec('pyshacl'), 'requires the shacl extra')
    def test_identical_anonymous_violations_and_python_pattern_errors(self):
        from rdflib import Graph
        from rdflib.namespace import SH

        rdf_type = 'http://www.w3.org/1999/02/22-rdf-syntax-ns#type'
        legs = [RdfTriple(BASE+'cat', BASE+'part', BlankNode(f'leg{i}')) for i in range(40)]
        legs += [RdfTriple(BlankNode(f'leg{i}'), rdf_type, BASE+'Leg') for i in range(40)]
        shapes = ('@prefix sh: <http://www.w3.org/ns/shacl#> .\n'
                  '<shape> a sh:NodeShape ; sh:targetClass <Leg> ;\n'
                  '  sh:property [ sh:path <length> ; sh:minCount 1 ] .\n')
        report = validate_shacl(legs, shapes, base_iri=BASE)
        self.assertFalse(report.conforms)
        self.assertEqual(report.turtle, validate_shacl(reversed(legs), shapes, base_iri=BASE).turtle)
        graph = Graph().parse(data=report.turtle, format='turtle')
        self.assertEqual(len(set(graph.objects(None, SH.focusNode))), 40)
        for pattern in ('^\\\\p{Lu}', '['):
            shapes = ('@prefix sh: <http://www.w3.org/ns/shacl#> .\n'
                      '<shape> a sh:NodeShape ; sh:targetNode <cat> ;\n'
                      f'  sh:property [ sh:path <name> ; sh:pattern "{pattern}" ] .\n')
            with self.subTest(pattern=pattern), self.assertRaisesRegex(ValueError, 'pattern.ttl: invalid SHACL shapes'):
                validate_shacl([RdfTriple(BASE+'cat', BASE+'name', RdfLiteral('Felix'))], shapes,
                               base_iri=BASE, source='pattern.ttl')

    @unittest.skipUnless(find_spec('pyshacl'), 'requires the shacl extra')
    def test_imports_and_executable_shapes_are_refused_before_validation(self):
        for predicate in ('http://www.w3.org/2002/07/owl#imports', 'http://www.w3.org/ns/shacl#sparql',
                          'http://www.w3.org/ns/shacl#js', 'http://www.w3.org/ns/shacl#target'):
            with self.subTest(predicate=predicate), self.assertRaisesRegex(ValueError, 'Core shapes'):
                validate_shacl([], '<urn:s> <'+predicate+'> <https://example.org/unread> .')
