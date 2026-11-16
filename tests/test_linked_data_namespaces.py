'''Namespace resolution checks, with no Markdown, YAML, or network access.'''
import unittest

from oxie_linked_data import (
    LabelCandidate, LabelCatalog, LabelKind, NamespaceError, NamespaceMap,
)


BASE = 'https://example.org/entities.html#'
VOCAB = 'https://example.org/vocab#'


class TestNamespaceMap(unittest.TestCase):
    def test_default_and_named_prefixes_expand_by_exact_concatenation(self):
        namespaces = NamespaceMap({'': BASE, 'ont': VOCAB,
                                   'plain': 'https://example.org/resource'})
        self.assertEqual(namespaces.expand(':felix'), BASE + 'felix')
        self.assertEqual(namespaces.expand('ont:Cat'), VOCAB + 'Cat')
        self.assertEqual(namespaces.expand('plain:Cat'),
                         'https://example.org/resourceCat')

    def test_prefixes_and_identifiers_remain_case_sensitive(self):
        namespaces = NamespaceMap({'ont': VOCAB, 'Ont': BASE})
        self.assertEqual(namespaces.expand('ont:Cat'), VOCAB + 'Cat')
        self.assertEqual(namespaces.expand('Ont:Cat'), BASE + 'Cat')
        self.assertNotEqual(namespaces.expand('ont:Cat'), namespaces.expand('ont:cat'))
        with self.assertRaises(NamespaceError):
            namespaces.expand('ONT:Cat')

    def test_unicode_names_are_preserved_without_normalization(self):
        namespaces = NamespaceMap({'': BASE})
        for name in ('猫', 'Félix', 'cafe\u0301', '٣قط', '_name-2'):
            with self.subTest(name=name):
                self.assertEqual(namespaces.expand(':' + name), BASE + name)
        self.assertNotEqual(namespaces.expand(':café'), namespaces.expand(':cafe\u0301'))

    def test_invalid_local_names_are_not_partially_resolved(self):
        namespaces = NamespaceMap({'': BASE, 'ont': VOCAB})
        for value in (':', ':two words', ':cat/path', ':cat.txt', ':cat:',
                      ':cat%20name', ':cat?x', ':cat#x', ':cat\\name',
                      ':\u0301cat', ':-cat', ':²cat', ':🐱', 'ont:Cat.',
                      'felix', None, True, 12):
            with self.subTest(value=value):
                with self.assertRaises(NamespaceError):
                    namespaces.expand(value)

    def test_missing_prefix_does_not_mint_an_identifier(self):
        namespaces = NamespaceMap()
        for value in (':felix', 'ont:Cat', 'mailto:person', 'urn:thing'):
            with self.subTest(value=value):
                with self.assertRaisesRegex(NamespaceError, 'Undefined prefix'):
                    namespaces.expand(value)

    def test_full_http_iris_are_preserved(self):
        namespaces = NamespaceMap()
        for value in ('HTTPS://Example.ORG/a/../Felix?q=a%2fb#name',
                      'https://例子.测试/猫#花园',
                      'http://[2001:db8::1]:8080/cat',
                      'https://[v1.host:part]/cat',
                      'https://user:pass@example.org/cat',
                      'https://example.org/cat.name?x=/a?b#c?d',
                      'https://example.org/?private=\ue000'):
            with self.subTest(value=value):
                self.assertEqual(namespaces.expand(value), value)

    def test_malformed_http_iris_are_rejected_as_bindings_and_references(self):
        invalid = (
            'https:cat', 'https:///cat', 'https://', 'https://user@',
            ' https://example.org/', 'https://example.org/line\nbreak',
            'https://exa\tmple.org/', 'https://example.org/\x00',
            'https://example.org/\x7f', 'https://example.org/\x85',
            'https://example.org/a b', 'https://example.org/a\\b',
            'https://example.org/<cat>', 'https://example.org/"cat"',
            'https://example.org/%', 'https://example.org/%2G',
            'https://example.org/cat#two#fragments',
            'https://example.org/\ud800', 'https://example.org/\ufdd0',
            'https://example.org/\U0001ffff', 'https://example.org/\ue000',
            'https://example.org/#\ue000', 'https://example.org/[cat]',
            'https://example.org:port/', 'https://example.org:70000/',
            'https://example.org:１２/', 'https://[::1]suffix/',
            'https://[bad-ip]/', 'https://[::1/', 'https://[v1.%xx]/',
            'https://[fe80::1%eth0]/', 'https://a@b@example.org/',
        )
        for value in invalid:
            with self.subTest(value=value):
                with self.assertRaises(NamespaceError):
                    NamespaceMap({'': value})
                with self.assertRaises(NamespaceError):
                    NamespaceMap().expand(value)

    def test_prefix_bindings_reject_invalid_types_and_relative_values(self):
        for value in ('/entities#', '#local', 'ftp://example.org/',
                      'urn:resource', '', None, True, 10):
            with self.subTest(value=value):
                with self.assertRaisesRegex(NamespaceError, 'prefix'):
                    NamespaceMap({'ont': value})
        for bindings in ([], 'ont', True, 10):
            with self.subTest(bindings=bindings):
                with self.assertRaises(NamespaceError):
                    NamespaceMap(bindings)

    def test_invalid_and_reserved_prefixes_cannot_shadow_uri_schemes(self):
        for prefix in (None, True, 1, '_ont', '-ont', '2ont', 'ont.name',
                       'onto logy', 'onto:', '猫', 'http', 'HTTPS', 'Mailto',
                       'tel', 'URN'):
            with self.subTest(prefix=prefix):
                with self.assertRaises(NamespaceError):
                    NamespaceMap({prefix: BASE})
        self.assertEqual(NamespaceMap({'ont_2-x': VOCAB}).expand('ont_2-x:Cat'),
                         VOCAB + 'Cat')

    def test_input_mutation_and_document_overrides_do_not_change_parent(self):
        bindings = {'': BASE, 'ont': VOCAB}
        parent = NamespaceMap(bindings)
        original_iri = parent.expand('ont:Cat')
        bindings.clear()
        child = parent.with_overrides({'ont': 'https://other.example/#'})
        sibling = parent.with_overrides({})
        self.assertEqual(parent.expand('ont:Cat'), original_iri)
        self.assertEqual(sibling.expand('ont:Cat'), original_iri)
        self.assertEqual(child.expand('ont:Cat'), 'https://other.example/#Cat')
        self.assertEqual(child.expand(':felix'), BASE + 'felix')
        with self.assertRaises(TypeError):
            parent.bindings['ont'] = 'https://changed.example/#'
        with self.assertRaises(NamespaceError):
            parent.with_overrides({'https': BASE})
        for overrides in (None, [], False):
            with self.subTest(overrides=overrides):
                with self.assertRaises(NamespaceError):
                    parent.with_overrides(overrides)

    def test_concatenation_cannot_turn_valid_base_into_invalid_iri(self):
        for base in ('https://[::1]', 'https://example.org:'):
            with self.subTest(base=base):
                with self.assertRaises(NamespaceError):
                    NamespaceMap({'': base}).expand(':cat')

    def test_aliases_resolve_to_the_same_label_identity(self):
        namespaces = NamespaceMap({'': BASE, 'animals': BASE})
        catalog = LabelCatalog([LabelCandidate(
            namespaces.expand(':felix'), 'Felix', 'en', LabelKind.PREFERRED,
            'workspace.yaml')])
        reference = 'animals:felix'
        self.assertEqual(catalog.resolve(namespaces.expand(reference), reference,
                                         'en').text, 'Felix')


if __name__ == '__main__':
    unittest.main()
