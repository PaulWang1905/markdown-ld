'''Bare-candidate grammar and offsets; Markdown span selection is separate.'''
import unittest
from dataclasses import FrozenInstanceError

from oxie_linked_data import LabelCandidate, LabelCatalog, LabelKind, NamespaceMap
from oxie_linked_data.bare import scan_bare_candidates


def scan(text):
    return scan_bare_candidates(text, source='garden.md', start=0, end=len(text))


class TestBareCandidates(unittest.TestCase):
    def test_sentence_records_complete_identifiers_with_original_ranges(self):
        text = ':felix is in :garden.'
        tokens = scan(text)
        self.assertEqual([item.spelling for item in tokens], [':felix', ':garden'])
        self.assertEqual([(item.start, item.end) for item in tokens], [(0, 6), (13, 20)])
        self.assertTrue(all(text[item.start:item.end] == item.spelling for item in tokens))
        self.assertTrue(all(item.source == 'garden.md' and not item.escaped for item in tokens))

    def test_named_prefixes_are_case_sensitive_and_unknown_prefixes_stay_candidates(self):
        text = 'ont:Cat Ont:Cat my_ont:Cat unknown:cat word:felix'
        self.assertEqual([item.spelling for item in scan(text)], text.split())
        # A named candidate never yields a second default-namespace candidate.
        self.assertEqual(len(scan('word:felix')), 1)

    def test_whitespace_opening_and_closing_delimiters(self):
        for text in ('(:felix)', '[:felix]', '{:felix}', '"' + ':felix' + '"',
                     "':felix'", '“:felix”', '‘:felix’', '«:felix»', '‹:felix›',
                     '\t:felix\n', ' \u00a0:felix ', ':felix,', ':felix;', ':felix!', ':felix?'):
            with self.subTest(text=text):
                self.assertEqual([item.spelling for item in scan(text)], [':felix'])

    def test_period_is_terminal_only_at_a_permitted_boundary(self):
        for text in (':felix.', '(:felix.)', ':felix. Next', ':felix.\n'):
            with self.subTest(text=text):
                self.assertEqual([item.spelling for item in scan(text)], [':felix'])
        for text in (':felix.txt', ':felix..', ':felix...', ':felix.,', ':felix.a'):
            with self.subTest(text=text):
                self.assertEqual(scan(text), ())

    def test_opening_delimiters_do_not_silently_become_right_boundaries(self):
        for text in (':felix(cat)', ':felix[cat]', ':felix{cat}'):
            with self.subTest(text=text):
                self.assertEqual(scan(text), ())
        self.assertEqual([item.spelling for item in scan(':felix(ont:Cat)')], ['ont:Cat'])

    def test_path_identifier_and_emoji_suffixes_cannot_be_partially_consumed(self):
        for text in ('/:felix', './:felix', ':felix/path', ':felix#anchor', ':felix%20cat',
                     ':felix.txt', ':felix:cat', ':cat:', ':cat::felix', ':felix+cat',
                     ':felix=cat', ':felix@home', ':felix\\name', ':felix🐱',
                     '@:felix', 'x=:felix', '猫:felix', '1ont:Cat', '_ont:Cat'):
            with self.subTest(text=text):
                self.assertEqual(scan(text), ())
        self.assertEqual([item.spelling for item in scan(':bad/path and :garden.')], [':garden'])

    def test_unicode_local_names_follow_namespace_grammar_without_normalization(self):
        namespace = NamespaceMap({'': 'https://example.org/#'})
        names = ('猫', 'Félix', 'cafe\u0301', '٣قط', '_cat-2')
        for name in names:
            with self.subTest(name=name):
                token = scan(':' + name)[0]
                self.assertEqual(token.spelling, ':' + name)
                self.assertEqual(namespace.expand(token.spelling), 'https://example.org/#' + name)
        for spelling in (':', ':-cat', ':\u0301cat', ':²cat', ':🐱', ':cat²'):
            with self.subTest(spelling=spelling):
                self.assertEqual(scan(spelling), ())

    def test_colon_escapes_keep_raw_ranges_and_disable_semantic_use(self):
        for raw, spelling in ((r'\:felix', ':felix'), (r'ont\:Cat', 'ont:Cat')):
            with self.subTest(raw=raw):
                token = scan(raw)[0]
                self.assertTrue(token.escaped)
                self.assertEqual(token.spelling, spelling)
                self.assertEqual((token.start, token.end), (0, len(raw)))
                self.assertEqual(raw[token.start:token.end], raw)
        tokens = scan(r'\:felix and :garden')
        self.assertEqual([item.spelling for item in tokens if not item.escaped], [':garden'])

    def test_literal_backslashes_do_not_create_identifier_boundaries(self):
        for text in (r'\\:felix', r'\\\:felix', r'ont\\:Cat', r'ont\\\:Cat',
                     r'path\:felix', r':cat\_name', r':cat\-name'):
            with self.subTest(text=text):
                tokens = scan(text)
                self.assertFalse(any(not item.escaped for item in tokens))
        self.assertEqual([item.spelling for item in scan(r'\\ :felix')], [':felix'])

    def test_reserved_uri_schemes_are_not_bare_candidates(self):
        for text in ('http:cat', 'HTTPS:Cat', 'mailto:person', 'tel:123', 'urn:cat',
                     'https://example.org/:felix', 'https://example.org/ont:Cat'):
            with self.subTest(text=text):
                self.assertEqual(scan(text), ())

    def test_repeated_text_unicode_tabs_and_crlf_keep_distinct_original_offsets(self):
        text = '🐱\t:猫\r\n:猫 :猫'
        tokens = scan(text)
        self.assertEqual([(item.start, item.end) for item in tokens], [(2, 4), (6, 8), (9, 11)])
        self.assertEqual([text[item.start:item.end] for item in tokens], [':猫'] * 3)
        self.assertNotEqual(tokens[0].start, len(text[:tokens[0].start].encode('utf-8')))

    def test_long_ordinary_words_and_invalid_tokens_do_not_hide_later_candidates(self):
        prefix = 'a' * 40000 + ' :' + 'b' * 40000 + '/path '
        tokens = scan(prefix + ':felix')
        self.assertEqual(len(tokens), 1)
        self.assertEqual((tokens[0].start, tokens[0].end), (len(prefix), len(prefix) + 6))

    def test_selected_span_uses_original_snapshot_offsets(self):
        text = 'Title: Demo\r\n\r\n**:felix** and `:garden`'
        start = len('Title: Demo\r\n\r\n**')
        # The parser must supply this eligible emphasis-text interval; the
        # scanner does not discover it or remove the surrounding Markdown.
        tokens = scan_bare_candidates(text, source='post.md', start=start, end=start + 6)
        self.assertEqual(len(tokens), 1)
        self.assertEqual((tokens[0].start, tokens[0].end), (start, start + 6))
        self.assertEqual(tokens[0].spelling, ':felix')
        self.assertEqual(text[tokens[0].start:tokens[0].end], ':felix')

    def test_candidates_feed_existing_resolution_and_label_selection_explicitly(self):
        namespace = NamespaceMap({'': 'https://example.org/#'})
        labels = LabelCatalog([LabelCandidate(namespace.expand(':felix'), 'Felix', 'en',
                                              LabelKind.PREFERRED, 'later.md')])
        tokens = scan(r':felix and :garden and \:felix')
        displayed = [labels.resolve(namespace.expand(item.spelling), item.spelling, 'en').text
                     for item in tokens if not item.escaped]
        self.assertEqual(displayed, ['Felix', ':garden'])

    def test_empty_spans_and_immutable_results(self):
        self.assertEqual(scan(''), ())
        self.assertEqual(scan_bare_candidates(':felix', source='x', start=2, end=2), ())
        token = scan(':felix')[0]
        with self.assertRaises(FrozenInstanceError):
            token.start = 1

    def test_invalid_source_ranges_fail_before_scanning(self):
        for start, end in ((-1, 2), (2, 1), (0, 7), (True, 2), (0, 2.5)):
            with self.subTest(start=start, end=end):
                with self.assertRaises((TypeError, ValueError)):
                    scan_bare_candidates(':felix', source='x', start=start, end=end)
        for source in ('', ' ', None):
            with self.subTest(source=source):
                with self.assertRaises(ValueError):
                    scan_bare_candidates(':felix', source=source, start=0, end=6)


if __name__ == '__main__':
    unittest.main()
