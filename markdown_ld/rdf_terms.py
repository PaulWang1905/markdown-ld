'''RDF terms shared by data-fence parsing and graph export.'''
import ipaddress
import re
from dataclasses import dataclass
from typing import Optional, Union

from .namespaces import _valid_component


_SCHEME = re.compile(r'[A-Za-z][A-Za-z0-9.+-]*')
_PORT = re.compile(r'[0-9]*')
_IPV_FUTURE = re.compile(r"[vV][0-9A-Fa-f]+\.[A-Za-z0-9._~!$&'()*+,;=:-]+")


def _check_iri(value):
    '''Require an absolute RFC 3987 RDF IRI suitable for a Turtle IRIREF.'''
    if not isinstance(value, str):
        raise ValueError('expected an absolute RDF IRI')
    scheme, colon, rest = value.partition(':')
    if not colon or not _SCHEME.fullmatch(scheme):
        raise ValueError('expected an absolute RDF IRI')
    before_fragment, _, fragment = rest.partition('#')
    hier, _, query = before_fragment.partition('?')
    if hier.startswith('//'):
        authority, slash, path = hier[2:].partition('/')
        path = slash + path
        userinfo, at, host_port = authority.rpartition('@')
        if at and not _valid_component(userinfo, ':'):
            raise ValueError(f'invalid authority in RDF IRI {value!r}')
        if host_port.startswith('['):
            close = host_port.find(']')
            if close < 0:
                raise ValueError(f'unclosed IP literal in RDF IRI {value!r}')
            literal, after = host_port[1:close], host_port[close + 1:]
            if after and (not after.startswith(':') or not _PORT.fullmatch(after[1:])):
                raise ValueError(f'invalid port in RDF IRI {value!r}')
            if not _IPV_FUTURE.fullmatch(literal):
                if not literal.isascii() or '%' in literal:
                    raise ValueError(f'invalid IPv6 literal in RDF IRI {value!r}')
                try:
                    ipaddress.IPv6Address(literal)
                except ValueError as error:
                    raise ValueError(f'invalid IPv6 literal in RDF IRI {value!r}') from error
        else:
            host, has_port, port = host_port.partition(':')
            if not _valid_component(host) or (has_port and not _PORT.fullmatch(port)):
                raise ValueError(f'invalid host or port in RDF IRI {value!r}')
    else:
        path = hier
    if (not _valid_component(path, ':@/')
            or not _valid_component(query, ':@/?', private=True)
            or not _valid_component(fragment, ':@/?')):
        raise ValueError(f'invalid character or escape in RDF IRI {value!r}')


@dataclass(frozen=True)
class BlankNode:
    '''An anonymous resource with a label scoped by its producer.'''

    identifier: str

    def __post_init__(self):
        if not isinstance(self.identifier, str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_-]*', self.identifier):
            raise ValueError('expected a portable blank node label')


@dataclass(frozen=True)
class RdfLiteral:
    '''An RDF lexical value with an optional language tag or datatype IRI.'''

    value: str
    language: Optional[str] = None
    datatype: Optional[str] = None

    def __post_init__(self):
        if not isinstance(self.value, str) or re.search(r'[\ud800-\udfff]', self.value):
            raise ValueError('expected a Unicode literal')
        if self.language is not None:
            if (self.datatype is not None or not isinstance(self.language, str)
                    or not re.fullmatch(r'[A-Za-z]+(?:-[A-Za-z0-9]+)*', self.language)):
                raise ValueError('invalid literal language tag or simultaneous datatype')
            object.__setattr__(self, 'language', self.language.lower())
        if self.datatype is not None:
            _check_iri(self.datatype)
            if self.datatype == 'http://www.w3.org/1999/02/22-rdf-syntax-ns#langString':
                raise ValueError('rdf:langString requires a language tag')
            if self.datatype == 'http://www.w3.org/2001/XMLSchema#string':
                object.__setattr__(self, 'datatype', None)


@dataclass(frozen=True)
class RdfTriple:
    '''One RDF triple. Strings in resource slots denote absolute IRIs.'''

    subject: Union[str, BlankNode]
    predicate: str
    object: Union[str, BlankNode, RdfLiteral]

    def __post_init__(self):
        if not isinstance(self.subject, BlankNode):
            _check_iri(self.subject)
        _check_iri(self.predicate)
        if not isinstance(self.object, (BlankNode, RdfLiteral)):
            _check_iri(self.object)
