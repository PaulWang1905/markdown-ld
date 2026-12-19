'''The example host splits front matter at line-start delimiters and publishes whole output sets.'''
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from importlib.util import find_spec
from unittest.mock import patch


RUNNER = Path(__file__).resolve().parents[1] / 'examples/markdown_pipeline/run.py'


def load_runner():
    spec = importlib.util.spec_from_file_location('example_markdown_pipeline_run', RUNNER)
    module = importlib.util.module_from_spec(spec)
    with patch.object(sys, 'path', [str(RUNNER.parent), *sys.path]):
        spec.loader.exec_module(module)
    return module


@unittest.skipUnless(RUNNER.is_file(), 'requires the source-checkout example')
class TestExampleHost(unittest.TestCase):
    def setUp(self):
        self.run = load_runner()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def files(self, directory):
        return {path.relative_to(directory).as_posix(): path.read_bytes()
                for path in directory.rglob('*') if path.is_file()}

    def test_indented_delimiter_inside_block_scalar_stays_in_the_header(self):
        header = 'Title: Notes\nDescription: |\n  Part one\n  ---\n  Part two\nLinkedData: {version: 1}\n'
        for newline in ('\n', '\r\n'):
            text = ('---\n' + header + '---  \nBody text.\n').replace('\n', newline)
            (self.root / 'note.md').write_bytes(text.encode('utf-8'))
            with self.subTest(newline=repr(newline)), patch.object(self.run, 'HERE', self.root):
                document = self.run.read_document('note.md')
                self.assertEqual(document.metadata, header.replace('\n', newline))
                self.assertEqual(document.body, 'Body text.' + newline)

    def test_unicode_line_separator_before_dashes_does_not_close_front_matter(self):
        header = 'Title: |\n  first\u2028---\n  second\nLinkedData: {version: 1}\n'
        (self.root / 'note.md').write_text('---\n' + header + '---\nBody text.\n', encoding='utf-8')
        with patch.object(self.run, 'HERE', self.root):
            document = self.run.read_document('note.md')
        self.assertEqual(document.metadata, header)
        self.assertEqual(document.body, 'Body text.\n')

    def test_unclosed_front_matter_is_refused(self):
        (self.root / 'note.md').write_text('---\nTitle: Notes\n  ---\nBody\n', encoding='utf-8')
        with patch.object(self.run, 'HERE', self.root), self.assertRaisesRegex(ValueError, 'no closing'):
            self.run.read_document('note.md')

    def test_public_garden_sidecars_match_and_are_replaced_as_one_set(self):
        from rdflib import Graph
        from rdflib.compare import isomorphic

        shutil.copytree(RUNNER.parent / 'garden-rdf', self.root / 'garden-rdf')
        args = ['run.py', '--suite', 'garden-rdf']
        with patch.object(self.run, 'HERE', self.root), patch('builtins.print'):
            with patch('sys.argv', args + ['--public-base', 'https://example.org/post/']):
                self.assertEqual(self.run.main(), 0)
            output = self.root / 'output/garden-rdf'
            data = output / 'linked-data/documents'
            jsonld = Graph().parse(data=data.joinpath('garden.jsonld').read_text(), format='json-ld')
            ttl = Graph().parse(data=data.joinpath('garden.ttl').read_text(), format='turtle')
            self.assertTrue(isomorphic(jsonld, ttl))
            self.assertEqual(len(ttl), 6)
            dataset = json.loads((output / 'linked-data/dataset.jsonld').read_text())
            self.assertEqual([g['@id'] for g in dataset], ['https://example.org/post/garden.html#assertions',
                             'https://example.org/post/garden.html#mentions'])
            before = self.files(output)
            with patch('sys.argv', args + ['--public-base', 'bad']):
                self.assertEqual(self.run.main(), 1)
            self.assertEqual(self.files(output), before)
            with patch('sys.argv', args):
                self.assertEqual(self.run.main(), 0)
            self.assertFalse((output / 'linked-data').exists())

    @unittest.skipUnless(find_spec('pyshacl'), 'requires the shacl extra')
    def test_entity_pages_link_to_exact_occurrences_and_failed_validation_preserves_publication(self):
        import markdown
        from hashlib import sha256
        from html import unescape
        from re import findall

        suite = self.root / 'garden-rdf'
        shutil.copytree(RUNNER.parent / 'garden-rdf', suite)
        path = suite / 'garden.md'
        source = path.read_text().replace('[cat](:felix)', '[cat](:felix){#first-cat}')
        source += '\n[[Felix](:felix) is resting.]{about=":felix" property="ont:locatedIn" resource=":garden" #resting}\n'
        path.write_text(source)
        shapes = suite / 'shapes.ttl'
        args = ['run.py', '--suite', 'garden-rdf', '--public-base', 'https://example.org/demo/page/',
                '--entity-pages', '--shapes', str(shapes), '--profile', 'portable-markdown-v2']
        output = self.root / 'output/garden-rdf'
        with patch.object(self.run, 'HERE', self.root), patch('builtins.print'), patch('sys.argv', args):
            self.assertEqual(self.run.main(), 0)
            self.assertIn('ValidationReport', (output / 'validation.ttl').read_text())
            directory = output / 'linked-data/entities'
            filename = sha256('https://example.org/entities.html#felix'.encode()).hexdigest()+'.html'
            self.assertIn(f'<a href="{filename}">Felix</a>', (directory / 'index.html').read_text())
            detail = (directory / filename).read_text()
            article = markdown.markdown((output / 'markdown/garden.md').read_text().split('---\n', 2)[2],
                                        extensions=['attr_list'])
            hrefs = [unescape(href) for href in findall(r'href="([^"]*)"', detail)]
            ids = set(findall(r' id="([^"]+)"', article))
            self.assertIn('../../page/garden.html#first-cat', hrefs)
            self.assertIn('../../page/garden.html#resting', hrefs)
            self.assertIn('../../page/garden.html#markdown-ld-mention-3', hrefs)
            self.assertIn('../../page/garden.html', hrefs)
            self.assertTrue(all(href.split('#')[1] in ids for href in hrefs if '#' in href))
            self.assertIn('&lt;https://example.org/', detail)
            with patch('sys.argv', [arg.replace('org/demo/page/', 'org/') for arg in args]):
                self.assertEqual(self.run.main(), 0)
            self.assertIn('../../garden.html#first-cat', (directory / filename).read_text())
            saved = self.files(output)
            shapes.write_text(shapes.read_text().replace('sh:minCount 1', 'sh:minCount 2'))
            self.assertEqual(self.run.main(), 1)
            self.assertEqual(self.files(output), saved)
            with patch('sys.argv', ['run.py', '--suite', 'garden-rdf']):
                self.assertEqual(self.run.main(), 0)
            self.assertFalse(directory.exists())
            self.assertFalse((output / 'validation.ttl').exists())

    def test_published_sibling_links_use_the_host_route_table(self):
        import markdown

        spec = importlib.util.spec_from_file_location('oxie_demo', RUNNER.with_name('build_oxie.py'))
        demo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(demo)
        body = ('[local](./two.md?view=full#tail) and [abs](https://w.test/two.md) '
                'and [other](missing.md) and `[code](two.md)` and ![image](two.md).')
        actual = markdown.markdown(body, extensions=[demo.PublishedLinks({'two.md': 'two.html'})])
        self.assertIn('href="two.html?view=full#tail"', actual)
        self.assertIn('href="https://w.test/two.md"', actual)
        self.assertIn('href="missing.md"', actual)
        self.assertIn('<code>[code](two.md)</code>', actual)
        self.assertIn('src="two.md"', actual)

    def test_publication_replaces_the_complete_set_or_nothing(self):
        output = self.root / 'output/articles'
        self.run.publish(output, {'graph.ttl': 'old graph\n', 'assertions.json': '[]\n',
                                  'markdown/removed.md': 'stale\n'})
        before = self.files(output)
        # A lone surrogate cannot be encoded, so the second file fails mid-publication.
        with self.assertRaises(UnicodeEncodeError):
            self.run.publish(output, {'graph.ttl': 'new graph\n', 'assertions.json': '\ud800'})
        self.assertEqual(self.files(output), before)
        self.assertEqual(sorted(path.name for path in output.parent.iterdir()), ['articles'])

        self.run.publish(output, {'graph.ttl': 'new graph\n', 'assertions.json': '[1]\n'})
        self.assertEqual(self.files(output), {'graph.ttl': b'new graph\n', 'assertions.json': b'[1]\n'})
        self.assertEqual(sorted(path.name for path in output.parent.iterdir()), ['articles'])

    def test_prose_and_turtle_asserting_same_fact_count_as_one_distinct_triple(self):
        from rdflib import Graph

        suite = self.root / 'mixed'
        suite.mkdir()
        (suite / 'workspace.yaml').write_text(
            'version: 1\n'
            'language: en\n'
            'prefixes:\n'
            '  "": https://example.org/entities#\n'
            '  ont: https://example.org/vocab#\n'
            'terms:\n'
            '  ":felix": {labels: {en: Felix}}\n'
            '  ":garden": {labels: {en: the garden}}\n'
            'sentence_triples:\n'
            '  relations:\n'
            '    "ont:locatedIn": {phrases: [is in]}\n',
            encoding='utf-8',
        )
        (suite / 'note.md').write_text(
            '---\n'
            'Title: Mixed\n'
            'LinkedData:\n'
            '  version: 1\n'
            '  sentence_triples:\n'
            '    mode: registered_phrases\n'
            '---\n'
            ':felix is in :garden.\n\n'
            '```markdown-ld\n'
            ':felix ont:locatedIn :garden .\n'
            '```\n',
            encoding='utf-8',
        )
        suites = {'mixed': ('mixed/workspace.yaml', ('mixed/note.md',))}
        with patch.object(self.run, 'HERE', self.root), patch.dict(self.run.SUITES, suites, clear=True), \
                patch('builtins.print'), patch('sys.argv', ['run.py', '--suite', 'mixed']):
            self.assertEqual(self.run.main(), 0)
        output = self.root / 'output/mixed'
        summary = (output / 'summary.txt').read_text(encoding='utf-8')
        self.assertIn('Assertion occurrences: 2\n', summary)
        self.assertIn('Distinct triples: 1\n', summary)
        graph = Graph().parse(data=(output / 'graph.ttl').read_text(encoding='utf-8'), format='turtle')
        self.assertEqual(len(graph), 1)
        assertions = json.loads((output / 'assertions.json').read_text(encoding='utf-8'))
        self.assertEqual([item['ordinal'] for item in assertions], [1, 2])

    def test_failed_swap_restores_the_previous_output(self):
        output = self.root / 'output/basic'
        self.run.publish(output, {'summary.txt': 'old\n'})
        original = Path.rename

        def refuse_staging(path, target):
            if path.name.endswith('.tmp'):
                raise OSError('simulated rename failure')
            return original(path, target)

        with patch.object(Path, 'rename', refuse_staging), self.assertRaisesRegex(OSError, 'simulated'):
            self.run.publish(output, {'summary.txt': 'new\n'})
        self.assertEqual(self.files(output), {'summary.txt': b'old\n'})
        self.assertEqual(sorted(path.name for path in output.parent.iterdir()), ['basic'])


if __name__ == '__main__':
    unittest.main()
