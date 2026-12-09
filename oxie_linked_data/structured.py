'''Structured Markdown inputs with locations in the untouched body snapshot.'''
import json
import re
from dataclasses import dataclass
from hashlib import sha256
from typing import Optional, Tuple

from .labels import LabelCandidate, LabelKind
from .python_markdown_fences import visible_fences
from .python_markdown_source import MarkdownEdit, _apply_edits
from .rdf_adapter import parse_turtle
from .rdf_terms import RdfLiteral
from .statements import AssertionOccurrence


@dataclass(frozen=True)
class LocatedAssertion(AssertionOccurrence):
    '''An explicit assertion with a half-open body range and one-based line.'''

    start: int = 0
    end: int = 0
    line: int = 1
    syntax: str = 'turtle'


@dataclass(frozen=True)
class StructuredBody:
    '''Prose for rendering and a separate original-width view for source mapping.'''

    prose: str
    edits: Tuple[MarkdownEdit, ...] = ()
    assertions: Tuple[LocatedAssertion, ...] = ()
    labels: Tuple[LabelCandidate, ...] = ()
    source_mask: Optional[str] = None


_RDF_LABELS = {
    'http://www.w3.org/2004/02/skos/core#prefLabel': LabelKind.SKOS_PREFERRED,
    'http://www.w3.org/2000/01/rdf-schema#label': LabelKind.RDFS_LABEL,
}


def read_structured_body(document, metadata, *, extensions=(), extension_configs=None, references_only=False):
    '''Consume marked Turtle blocks, keeping literal examples and their offsets intact.'''
    body = document.body
    if 'oxie-rdf' not in body:
        return StructuredBody(body)
    from markdown_it import MarkdownIt

    breaks = list(re.finditer(r'\r\n|[\r\n]', body))
    offsets = [0, *(match.end() for match in breaks)]
    if offsets[-1] != len(body):
        offsets.append(len(body))
    first_content = len(body) - len(body.lstrip())
    last_content = len(body.rstrip())
    pieces = []
    edits = []
    assertions = []
    labels = []
    previous = 0
    # Block parsing needs LF lines, but its default normalization also changes
    # U+0000 into U+FFFD, including inside authored Turtle literal values.
    block_source = body.replace('\r\n', '\n').replace('\r', '\n')
    tokens = MarkdownIt('commonmark').disable(['normalize', 'inline']).parse(block_source)
    candidates = [token for token in tokens
                  if token.type == 'fence' and token.info.strip().split()[:1] == ['oxie-rdf']]
    if not candidates:
        return StructuredBody(body)
    visible = visible_fences(body, candidates, offsets, extensions, extension_configs, source=document.source)
    # Innermost list items override enclosing items when both start on one line.
    item_ends = {t.map[0]: t.map[1] for t in tokens if t.type == 'list_item_open'}
    for token in candidates:
        first, stop = token.map
        if first not in visible:
            continue
        line = first + 1
        if references_only:
            raise ValueError(f'{document.source}:{line}: oxie-rdf requires statement compilation')
        if token.info.strip() != 'oxie-rdf':
            raise ValueError(f'{document.source}:{line}: unexpected options on oxie-rdf fence')
        content_lines = token.content.count('\n') + int(bool(token.content and not token.content.endswith('\n')))
        if stop - first != content_lines + 2:
            raise ValueError(f'{document.source}:{line}: unclosed oxie-rdf fence')
        start, end = offsets[first], offsets[stop]
        original = body[start:end]
        identity = json.dumps((document.canonical_iri, document.source, start), ensure_ascii=True)
        scope = sha256(identity.encode()).hexdigest()
        content = token.content
        if '\r' in original:
            # CommonMark has stripped list and quote prefixes. Restore each
            # original line ending, which is significant inside a long string.
            content = ''.join(part + br.group() for part, br in
                              zip(content.split('\n'), breaks[first + 1:stop - 1]))
        triples = parse_turtle(content, metadata.namespaces, document.canonical_iri,
                               scope, document.source, line)
        for triple in triples:
            assertions.append(LocatedAssertion(triple, document.source, len(assertions) + 1,
                                               (), start, end, line, 'turtle'))
            kind = _RDF_LABELS.get(triple.predicate)
            obj = triple.object
            if (kind and isinstance(triple.subject, str) and isinstance(obj, RdfLiteral)
                    and obj.datatype is None and obj.value.strip()):
                labels.append(LabelCandidate(triple.subject, obj.value, obj.language or 'und',
                                             kind, f'{document.source}:turtle:{line}'))
        # Keep neighbouring paragraphs separate when the fence divides them.
        replacement = ''
        separator = breaks[first].group()
        item_end = item_ends.get(first, stop)
        masked = re.sub(r'[^\r\n]', ' ', original)
        if item_end > stop and body[end:offsets[item_end]].strip('> \t\r\n'):
            # The opening line can also introduce a list item whose remaining
            # prose needs that marker. Preserve its list/quote prefix.
            prefix = original[:original.index(token.markup)]
            replacement = prefix + separator
            # Keep the list item open in the same-width source mask so indented
            # continuation lines remain list prose rather than indented code.
            masked = prefix + 'x' + masked[len(prefix) + 1:]
        elif first_content < start and end < last_content:
            replacement = separator
        pieces.extend((body[previous:start], masked))
        edits.append(MarkdownEdit(start, end, replacement))
        previous = end
    if not edits:
        return StructuredBody(body)
    pieces.append(body[previous:])
    return StructuredBody(_apply_edits(body, edits, document.source), tuple(edits), tuple(assertions),
                          tuple(labels), ''.join(pieces))
