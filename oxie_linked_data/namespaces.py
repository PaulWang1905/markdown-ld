'''Explicit identifier resolution, independent of Markdown and file access.'''
import re
import string
import unicodedata
from types import MappingProxyType
from typing import Mapping, Optional
from urllib.parse import urlsplit


_PREFIX = re.compile(r'[A-Za-z][A-Za-z0-9_-]*')
_RESERVED = frozenset(('http', 'https', 'mailto', 'tel', 'urn'))
_UNRESERVED = frozenset(string.ascii_letters + string.digits + '-._~')
_SUBDELIMS = frozenset("!$&'()*+,;=")
_IP_HOST = re.compile(
    r"\[(?:[0-9A-Fa-f:.]+|v[0-9A-Fa-f]+\.[A-Za-z0-9._~!$&'()*+,;=:-]+)\]"
    r'(?::[0-9]*)?')


class NamespaceError(ValueError):
    '''A namespace binding or explicit resource identifier is invalid.'''


def _valid_component(text: str, extra: str = '', private: bool = False) -> bool:
    '''Check RFC 3987 iunreserved characters and component-specific delimiters.'''
    index = 0
    while index < len(text):
        char = text[index]
        if char == '%':
            if (index + 2 >= len(text)
                    or any(c not in string.hexdigits for c in text[index + 1:index + 3])):
                return False
            index += 3
            continue
        code = ord(char)
        unicode_allowed = (
            0xA0 <= code <= 0xD7FF or 0xF900 <= code <= 0xFDCF
            or 0xFDF0 <= code <= 0xFFEF
            or (0x10000 <= code <= 0xDFFFD and (code & 0xFFFF) <= 0xFFFD)
            or 0xE1000 <= code <= 0xEFFFD)
        private_allowed = private and (
            0xE000 <= code <= 0xF8FF or 0xF0000 <= code <= 0xFFFFD
            or 0x100000 <= code <= 0x10FFFD)
        if not (char in _UNRESERVED or char in _SUBDELIMS or char in extra
                or unicode_allowed or private_allowed):
            return False
        index += 1
    return True


def _http_iri(value: str) -> str:
    '''Validate an absolute HTTP(S) IRI without normalizing or fetching it.'''
    if not isinstance(value, str) or not value:
        raise NamespaceError('Expected a nonempty HTTP(S) IRI string')
    # urlsplit removes some whitespace/control characters; reject them first.
    if any(ord(char) <= 0x20 or 0x7F <= ord(char) <= 0x9F for char in value):
        raise NamespaceError(f'Whitespace or control character in IRI: {value!r}')
    try:
        parts = urlsplit(value)
        if parts.scheme not in ('http', 'https') or not parts.hostname:
            raise ValueError('an absolute HTTP(S) IRI with a host is required')
        parts.port  # Trigger urllib's invalid/range port checks.
        userinfo, separator, host_port = parts.netloc.rpartition('@')
        if separator and not _valid_component(userinfo, ':'):
            raise ValueError('invalid user information')
        if host_port.startswith('['):
            # urlsplit checks IPv6 structure. Check IPvFuture characters and
            # authority boundaries too; scoped IPv6 is outside RFC 3987.
            if not _IP_HOST.fullmatch(host_port):
                raise ValueError('invalid bracketed host')
        else:
            host, colon, port = host_port.partition(':')
            if (not _valid_component(host)
                    or (colon and not re.fullmatch(r'[0-9]*', port))):
                raise ValueError('invalid host or port')
        if (not _valid_component(parts.path, ':@/')
                or not _valid_component(parts.query, ':@/?', private=True)
                or not _valid_component(parts.fragment, ':@/?')):
            raise ValueError('invalid character or percent escape')
    except ValueError as error:
        raise NamespaceError(f'Invalid HTTP(S) IRI {value!r}: {error}') from error
    return value


def _valid_local_name(value: str) -> bool:
    categories = [unicodedata.category(char) for char in value]
    return bool(value) and (
        value[0] == '_' or categories[0].startswith('L') or categories[0] == 'Nd'
    ) and all(char in '_-' or category[0] in ('L', 'M') or category == 'Nd'
              for char, category in zip(value, categories))


class NamespaceMap:
    '''A snapshot of prefix bindings for explicit semantic identifiers.

    This is not an ordinary-link classifier: unknown prefixes raise here.
    Markdown's later adapter decides which links request semantic resolution.
    Duplicate YAML keys must be rejected before constructing this mapping.
    '''

    def __init__(self, bindings: Optional[Mapping[str, str]] = None):
        if bindings is None:
            bindings = {}
        if not isinstance(bindings, Mapping):
            raise NamespaceError('Prefix bindings must be a mapping')
        validated = {}
        for prefix, namespace in bindings.items():
            if (not isinstance(prefix, str)
                    or (prefix and not _PREFIX.fullmatch(prefix))):
                raise NamespaceError(f'Invalid prefix: {prefix!r}')
            if prefix.lower() in _RESERVED:
                raise NamespaceError(f'Reserved URI scheme cannot be a prefix: {prefix!r}')
            try:
                validated[prefix] = _http_iri(namespace)
            except NamespaceError as error:
                raise NamespaceError(f'Invalid namespace for prefix {prefix!r}: {error}') from error
        self._bindings = MappingProxyType(validated)

    @property
    def bindings(self) -> Mapping[str, str]:
        '''Read-only bindings; callers cannot mutate the captured context.'''
        return self._bindings

    def with_overrides(self, bindings: Mapping[str, str]) -> 'NamespaceMap':
        '''Return a fresh context without changing this one.'''
        if not isinstance(bindings, Mapping):
            raise NamespaceError('Prefix overrides must be a mapping')
        overrides = NamespaceMap(bindings)
        return NamespaceMap({**self._bindings, **overrides.bindings})

    def expand(self, reference: str) -> str:
        '''Expand a compact ID by exact concatenation, or preserve a full IRI.'''
        if not isinstance(reference, str) or not reference:
            raise NamespaceError('Expected a nonempty resource identifier string')
        prefix, colon, local = reference.partition(':')
        if prefix.lower() in ('http', 'https'):
            return _http_iri(reference)
        if not colon or not _valid_local_name(local):
            raise NamespaceError(f'Invalid compact identifier: {reference!r}')
        if prefix not in self._bindings:
            raise NamespaceError(f'Undefined prefix {prefix!r} in {reference!r}')
        return _http_iri(self._bindings[prefix] + local)
