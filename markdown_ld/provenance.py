'''Reproducible identifiers and original-body coordinates for a compiled document.'''
import json
import re
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from html import unescape
from importlib.metadata import version
from typing import Optional, Tuple

from .statements import AssertionOccurrence


_TERMINATOR = re.compile(r'\.|\\\.|&(?:#[0-9]+|#[xX][0-9a-fA-F]+|[a-zA-Z]+);')


@dataclass(frozen=True)
class SourceAssertion:
    '''Half-open Unicode character range in the original body and one-based line.'''

    occurrence: AssertionOccurrence
    start: int
    end: int
    line: int
    syntax: str
    authored_anchor: Optional[str] = None

    @property
    def anchor(self) -> Optional[str]:
        '''Fragment identifier available in anchored HTML for visible prose claims.'''
        return None if self.syntax == 'turtle' else f'markdown-ld-assertion-{self.occurrence.ordinal}'


@dataclass(frozen=True)
class DocumentProvenance:
    '''SHA-256 digests of input snapshots and resolved assertion configuration.'''

    body_digest: str
    metadata_digest: str
    configuration_digest: str
    parser_versions: Tuple[Tuple[str, str], ...]
    workspace_digest: Optional[str] = None


@lru_cache(maxsize=None)
def _versions(has_turtle, expanded_markdown):
    names = ['Markdown', 'markdown-it-py', 'PyYAML']
    if has_turtle:
        names.append('pyoxigraph')
    if expanded_markdown:
        names.append('pymdown-extensions')
    return tuple((name, version(name)) for name in names)


def provenance(document, analysis, output_profile, has_turtle, workspace):
    def digest(value):
        return sha256(value.encode('utf-8')).hexdigest()

    metadata = analysis.metadata
    from .python_markdown_source import EXPANDED_PROFILE

    parsers = _versions(has_turtle, output_profile == EXPANDED_PROFILE)
    configuration = (output_profile, analysis.segmentation_profile, 'explicit-clause-en-v1', parsers,
                     document.canonical_iri, metadata.sentence_mode, metadata.language,
                     dict(metadata.namespaces.bindings), sorted((r.predicate, r.language, r.phrases)
                                                              for r in metadata.relations))
    return DocumentProvenance(digest(document.body), digest(document.metadata),
                              digest(json.dumps(configuration, sort_keys=True)), parsers,
                              workspace.content_digest if workspace else None)


def locate_assertions(body, rendered, references, spans, fences, source):
    from .python_markdown_source import MarkdownOutputError

    assertions = {item.ordinal: item for item in rendered.assertions}
    rows = []
    breaks = [m.end() for m in re.finditer(r'\r\n|[\r\n]', body)]

    def record(occurrence, start, end, syntax, anchor=None):
        line = 1 + bisect_right(breaks, start)
        rows.append(SourceAssertion(occurrence, start, end, line, syntax, anchor))

    for ordinal, first, last in rendered.claim_references:
        start, stop = references[first - 1].start, references[last - 1].end
        terminator = _TERMINATOR.match(body, stop)
        if not terminator or unescape(terminator.group()).lstrip('\\') != '.':
            raise MarkdownOutputError('cannot locate the authored sentence terminator', source)
        syntax = 'marked' if any(r.role == 'predicate' for r in references[first - 1:last]) else 'registered'
        record(assertions[ordinal], start, terminator.end(), syntax)
    explicit = iter(rendered.analysis.explicit_assertions)
    for fence in fences:
        record(next(explicit), fence.start, fence.end, 'turtle')
    for start, end, triple, anchor in spans:
        record(next(explicit), start, end, 'rdfa', anchor)
    return tuple(sorted(rows, key=lambda row: (row.start, row.occurrence.ordinal)))
