'''The film example publishes queryable metadata and keeps each claim tied to its source.'''
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCAT, DCTERMS, PROV, RDF, RDFS, XSD


EXAMPLE = Path(__file__).resolve().parents[1] / 'examples/markdown_pipeline'
WD = Namespace('http://www.wikidata.org/entity/')
WDT = Namespace('http://www.wikidata.org/prop/direct/')
SCHEMA = Namespace('https://schema.org/')


@unittest.skipUnless((EXAMPLE / 'articles/catalogue.ttl').is_file(), 'requires the local film collection')
class TestFilmDataset(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.articles = self.root / 'articles'
        self.output = self.root / 'output/articles'
        shutil.copy(EXAMPLE / 'run.py', self.root)
        shutil.copy(EXAMPLE / 'entity_pages.py', self.root)
        shutil.copytree(EXAMPLE / 'articles', self.articles)

    def run_articles(self, expected=0):
        run = subprocess.run([sys.executable, str(self.root / 'run.py'), '--suite', 'articles'],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        return run.stdout

    def read_graph(self):
        return Graph().parse(self.output / 'graph.ttl', format='turtle')

    def test_dataset_reconstructs_the_occurrences_and_answers_both_queries(self):
        summary = self.run_articles()
        graph = self.read_graph()
        self.assertIn(f'RDF triples in graph.ttl: {len(graph)}', summary)
        self.assertEqual(len(set(graph.subjects(RDF.type, DCAT.Dataset))), 1)
        self.assertIn((WD.Q8006, RDF.type, SCHEMA.Person), graph)
        self.assertIn((WD.Q20475, WDT.P1476, Literal('用心棒', lang='ja')), graph)
        self.assertFalse(list(graph.subjects(RDFS.label, Literal('It', lang='en'))))

        records = json.loads((self.output / 'assertions.json').read_text(encoding='utf-8'))
        expected = Counter()
        for record in records:
            triple = tuple(URIRef(record['triple'][key]) for key in ('subject', 'predicate', 'object'))
            self.assertIn(triple, graph)
            for resource in triple:
                self.assertTrue(any(label.language == 'en' for label in graph.objects(resource, RDFS.label)))
            expected[(*triple, record['source'], record['ordinal'])] += 1
        actual = Counter()
        for claim in graph.subjects(RDF.type, RDF.Statement):
            triple = tuple(graph.value(claim, pred) for pred in (RDF.subject, RDF.predicate, RDF.object))
            note = graph.value(claim, PROV.wasDerivedFrom)
            source = str(graph.value(note, DCTERMS.identifier))
            ordinal = int(str(claim).split('#assertion-')[1])
            actual[(*triple, source, ordinal)] += 1
        self.assertEqual(actual, expected)

        scores = graph.query((self.articles / 'remake-scores.rq').read_text(encoding='utf-8'))
        self.assertEqual([tuple(map(str, row)) for row in scores], [
            ('Seven Samurai', 'Fumio Hayasaka', 'The Magnificent Seven', 'Elmer Bernstein',
             'articles/02-the-magnificent-seven.md', 'https://www.wikidata.org/wiki/Special:PermanentLink/2570980175'),
            ('Yojimbo', 'Masaru Satō', 'A Fistful of Dollars', 'Ennio Morricone',
             'articles/04-a-fistful-of-dollars.md', 'https://www.wikidata.org/wiki/Special:PermanentLink/2570951333'),
        ])
        releases = list(graph.query((self.articles / 'release-calendar.rq').read_text(encoding='utf-8')))
        self.assertTrue(all(row.date.datatype == XSD.dateTime and row.japaneseTitle.language == 'ja'
                            for row in releases))
        self.assertEqual([(row.date.toPython().date().isoformat(), str(row.japaneseTitle)) for row in releases],
                         [('1954-04-26', '七人の侍'), ('1961-04-25', '用心棒'), ('1961-05-03', '荒野の七人')])

    def test_editing_sources_rebuilds_labels_relationships_and_repeated_claims(self):
        self.run_articles()
        first = (self.output / 'graph.ttl').read_bytes()
        self.run_articles()
        self.assertEqual((self.output / 'graph.ttl').read_bytes(), first)

        workspace = self.articles / 'workspace.yaml'
        workspace.write_text(workspace.read_text(encoding='utf-8').replace('Elmer Bernstein', 'Bernstein'),
                             encoding='utf-8')
        article = self.articles / '02-the-magnificent-seven.md'
        based_on = 'wd:Q19069 [is based on](wdt:P144){.predicate} wd:Q189540.'
        sequel = 'wd:Q19069 [was followed by](wdt:P156){.predicate} wd:Q1215878.'
        article.write_text(article.read_text(encoding='utf-8').replace(based_on, sequel), encoding='utf-8')
        self.run_articles()
        graph = self.read_graph()
        self.assertEqual(set(graph.objects(WD.Q111436, RDFS.label)), {Literal('Bernstein', lang='en')})
        self.assertNotIn((WD.Q19069, WDT.P144, WD.Q189540), graph)
        self.assertIn((WD.Q19069, WDT.P156, WD.Q1215878), graph)
        claims = [c for c in graph.subjects(RDF.subject, WD.Q19069)
                  if graph.value(c, RDF.predicate) == WDT.P156 and graph.value(c, RDF.object) == WD.Q1215878]
        self.assertEqual(len(claims), 2)

    def test_invalid_catalogue_preserves_every_previous_output(self):
        self.run_articles()
        files = {p: p.read_bytes() for p in self.output.rglob('*') if p.is_file()}
        (self.articles / 'catalogue.ttl').write_text('unbound:term is invalid .', encoding='utf-8')
        self.assertIn('No output files were written.', self.run_articles(expected=1))
        self.assertEqual({p: p.read_bytes() for p in self.output.rglob('*') if p.is_file()}, files)
