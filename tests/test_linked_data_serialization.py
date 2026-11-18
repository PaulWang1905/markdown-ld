'''Turtle graph export preserves RDF identity and separates occurrence provenance.'''
import itertools
import subprocess
import sys
import unittest
from pathlib import Path

from oxie_linked_data.compiler import DocumentInput
from oxie_linked_data.markdown_output import compile_markdown
from oxie_linked_data.serialization import serialize_turtle
from oxie_linked_data.statements import AssertionOccurrence, IriTriple
from oxie_linked_data.workspace import load_workspace


BASE = 'https://example.org/#'
PREDICATE = 'https://example.org/vocab#locatedIn'
FELIX = IriTriple(BASE + 'felix', PREDICATE, BASE + 'garden')
LUNA = IriTriple(BASE + 'luna', PREDICATE, BASE + 'garden')


class TestTurtleSerialization(unittest.TestCase):
    def test_w3c_simple_triple_form_uses_absolute_iris(self):
        triple = IriTriple('http://example.org/#spiderman',
                           'http://www.perceive.net/schemas/relationship/enemyOf',
                           'http://example.org/#green-goblin')
        self.assertEqual(serialize_turtle([triple]),
                         '<http://example.org/#spiderman> '
                         '<http://www.perceive.net/schemas/relationship/enemyOf> '
                         '<http://example.org/#green-goblin> .\n')

    def test_duplicate_graph_content_is_independent_of_input_order(self):
        expected = ('<https://example.org/#felix> <https://example.org/vocab#locatedIn> '
                    '<https://example.org/#garden> .\n'
                    '<https://example.org/#luna> <https://example.org/vocab#locatedIn> '
                    '<https://example.org/#garden> .\n')
        for order in itertools.permutations((LUNA, FELIX, FELIX)):
            with self.subTest(order=order):
                self.assertEqual(serialize_turtle(iter(order)), expected)

    def test_occurrence_provenance_survives_graph_deduplication(self):
        occurrences = (AssertionOccurrence(FELIX, 'one.md', 1, ('workspace.yaml:10:5',)),
                       AssertionOccurrence(FELIX, 'two.md', 3, ('local.md:4:5',)))
        self.assertEqual(serialize_turtle(item.triple for item in occurrences).count(' .\n'), 1)
        self.assertEqual([(item.source, item.ordinal, item.rule_sources) for item in occurrences],
                         [('one.md', 1, ('workspace.yaml:10:5',)), ('two.md', 3, ('local.md:4:5',))])

    def test_unicode_and_visually_equal_identifiers_are_not_normalized(self):
        composed = IriTriple(BASE + 'café', PREDICATE, BASE + '猫')
        decomposed = IriTriple(BASE + 'cafe\u0301', PREDICATE, BASE + '\U0001f408')
        text = serialize_turtle([composed, decomposed])
        self.assertIn('<' + composed.subject + '>', text)
        self.assertIn('<' + decomposed.subject + '>', text)
        self.assertIn('<' + composed.object + '>', text)
        self.assertIn('<' + decomposed.object + '>', text)
        self.assertEqual(text.encode('utf-8').decode('utf-8'), text)
        self.assertEqual(text.count(' .\n'), 2)

    def test_ampersands_case_and_percent_escapes_retain_exact_iri_identity(self):
        subject = 'https://EXAMPLE.org/path?x=1&y=%2f&z=&amp;'
        triple = IriTriple(subject, PREDICATE, 'http://[::1]/a(b)!$&\'*,;=:@/?q=%2F#part')
        text = serialize_turtle([triple])
        self.assertIn('<' + subject + '>', text)
        self.assertIn('<' + triple.object + '>', text)
        self.assertNotIn('&amp;amp;', text)
        self.assertNotIn('https://example.org/path', text)

    def test_distinct_percent_escape_spellings_are_not_coalesced(self):
        triples = [IriTriple(BASE + 'path%2f', PREDICATE, BASE + 'garden'),
                   IriTriple(BASE + 'path%2F', PREDICATE, BASE + 'garden')]
        self.assertEqual(serialize_turtle(triples).count(' .\n'), 2)

    def test_empty_graph_is_a_valid_empty_document(self):
        self.assertEqual(serialize_turtle([]), '')
        self.assertEqual(serialize_turtle(iter(())), '')

    def test_raw_records_and_assertion_objects_are_not_silently_coerced(self):
        for value in ('<bad> <bad> <bad> .', {'subject': BASE + 'felix'},
                      (BASE + 'felix', PREDICATE, BASE + 'garden'),
                      AssertionOccurrence(FELIX, 'one.md', 1), None):
            with self.subTest(value=value), self.assertRaises(TypeError):
                serialize_turtle([value])

    def test_late_bad_input_or_iterator_failure_returns_no_partial_text(self):
        results = []
        with self.assertRaises(TypeError):
            results.append(serialize_turtle([FELIX, object()]))

        def failing_input():
            yield FELIX
            raise RuntimeError('input failed')

        with self.assertRaisesRegex(RuntimeError, 'input failed'):
            results.append(serialize_turtle(failing_input()))
        self.assertEqual(results, [])

    def test_compiled_graph_contains_only_asserted_relationships(self):
        workspace = load_workspace('''version: 1
language: en
prefixes: {"": "https://example.org/#", ont: "https://example.org/vocab#"}
terms:
  ":felix": {labels: {en: Felix}}
  ":garden": {labels: {en: "the garden"}}
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in]}
''', source='workspace.yaml')
        body = (':felix is in :garden.\n\n:felix is not in :shed.\n\n'
                'Notes about :visitor\n\n:felix is in :garden.')
        result = compile_markdown([DocumentInput('cats.md', body,
                                  'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}')],
                                  workspace=workspace)
        text = serialize_turtle(item.triple for item in result.assertions)
        self.assertEqual(text, serialize_turtle([FELIX]))
        self.assertEqual(len(result.assertions), 2)
        self.assertNotIn('shed', text)
        self.assertNotIn('visitor', text)
        self.assertNotIn('Felix', text)

    def test_import_and_serialization_work_without_optional_packages(self):
        root = Path(__file__).resolve().parents[1]
        script = f'''import sys
sys.path.insert(0, {str(root)!r})
from oxie_linked_data.serialization import serialize_turtle
from oxie_linked_data.statements import IriTriple
assert serialize_turtle([IriTriple('https://example.org/s', 'https://example.org/p', 'https://example.org/o')])
for name in ('markdown', 'yaml', 'rdflib', 'oxie', 'pymdownx'):
    assert not any(item == name or item.startswith(name + '.') for item in sys.modules), name
'''
        result = subprocess.run([sys.executable, '-I', '-S', '-c', script],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
