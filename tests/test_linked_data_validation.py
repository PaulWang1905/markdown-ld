'''Offline acceptance, failure reports and boundaries of the optional SHACL adapter.'''
import unittest
from importlib.util import find_spec
from unittest.mock import patch

from oxie_linked_data.rdf_terms import RdfLiteral, RdfTriple
from oxie_linked_data.validation import validate_shacl


SHAPES = '''@prefix sh: <http://www.w3.org/ns/shacl#> .
<shape> a sh:NodeShape ; sh:targetNode <cat> ;
  sh:property [ sh:path <name> ; sh:minCount 1 ; sh:languageIn ("en") ] .
'''
BASE = 'https://example.org/'


class TestShacl(unittest.TestCase):
    def test_optional_dependency_diagnostic(self):
        with patch.dict('sys.modules', {'pyshacl': None}), self.assertRaisesRegex(ValueError, r'oxield\[shacl\]'):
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
        with self.assertRaisesRegex(ValueError, 'garden.ttl'):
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
    def test_imports_and_executable_shapes_are_refused_before_validation(self):
        for predicate in ('http://www.w3.org/2002/07/owl#imports', 'http://www.w3.org/ns/shacl#sparql',
                          'http://www.w3.org/ns/shacl#js', 'http://www.w3.org/ns/shacl#target'):
            with self.subTest(predicate=predicate), self.assertRaisesRegex(ValueError, 'Core shapes'):
                validate_shacl([], '<urn:s> <'+predicate+'> <https://example.org/unread> .')
