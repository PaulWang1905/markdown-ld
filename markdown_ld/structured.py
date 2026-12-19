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


def read_structured_body(document, metadata, *, extensions=(), extension_configs=None, references_only=False,
                         tab_length=4):
    '''Consume marked Turtle blocks, keeping literal examples and their offsets intact.'''
    body = document.body
    if 'markdown-ld' not in body:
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
    consumed = []
    assertions = []
    labels = []
    previous = 0
    # Block parsing needs LF lines, but its default normalization also changes
    # U+0000 into U+FFFD, including inside authored Turtle literal values.
    block_source = body.replace('\r\n', '\n').replace('\r', '\n')
    tokens = MarkdownIt('commonmark').disable(['normalize', 'inline']).parse(block_source)
    candidates = [token for token in tokens
                  if token.type == 'fence' and token.info.strip().split()[:1] == ['markdown-ld']]
    if not candidates:
        return StructuredBody(body)
    visible = visible_fences(body, candidates, offsets, extensions, extension_configs, source=document.source,
                             tab_length=tab_length)
    # Items nested on one line end with the outermost of them.
    item_ends = {}
    for t in tokens:
        if t.type == 'list_item_open':
            item_ends[t.map[0]] = max(item_ends.get(t.map[0], 0), t.map[1])
    # The earliest first line of any list with an item starting on each line.
    item_lists = {}
    lists = []
    for t in tokens:
        if t.type in ('bullet_list_open', 'ordered_list_open'):
            lists.append(t.map[0])
        elif t.type in ('bullet_list_close', 'ordered_list_close'):
            lists.pop()
        elif t.type == 'list_item_open':
            item_lists[t.map[0]] = min(item_lists.get(t.map[0], lists[-1]), lists[-1])
    items = [t for t in tokens if t.type == 'list_item_open']
    starts = {t.map[0] for t in candidates}
    # Lists that CommonMark lets interrupt a paragraph: bullets, or ordered
    # lists starting at 1, whose first item has text on its opening line.
    interrupting = set()
    for index, t in enumerate(tokens[:-2]):
        if t.type in ('bullet_list_open', 'ordered_list_open') and t.map[0] not in interrupting:
            content = tokens[index + 2]
            if ((t.type == 'bullet_list_open' or str(t.attrGet('start') or 1) == '1')
                    and content.type == 'paragraph_open' and content.map[0] == t.map[0]):
                interrupting.add(t.map[0])

    paragraph_ends = {t.map[1]: t for t in tokens if t.type == 'paragraph_open'}
    # Blocks that text after them can never continue, by their last line.
    closed_ends = {t.map[1]: t for t in tokens if t.type in ('fence', 'hr', 'heading_open', 'code_block')}
    quotes = [t for t in tokens if t.type == 'blockquote_open']
    blocks = {}
    for t in tokens:
        if t.map is not None and t.nesting >= 0 and t.type not in ('inline', 'list_item_open'):
            blocks.setdefault(t.map[0], t)

    def continues_item_text(token, first, stop, following):
        '''Whether a fence between text of one list item can go without a separator.

        A tight item renders a paragraph before the fence and one after it as one
        run of text either way, and a block that may interrupt a paragraph still
        starts after the text. A blank line would loosen the list instead, and
        Python-Markdown would end the list at a shallow continuation.
        '''
        # Only text directly inside the item: a quote in it keeps its own rules.
        if not any(t.map[0] < first and stop < t.map[1] and t.level + 1 == token.level for t in items):
            return False
        before, after = paragraph_ends.get(first) or closed_ends.get(first), blocks.get(stop)
        if before is None or after is None or before.level != token.level or after.level != token.level:
            return False
        if before.type != 'paragraph_open':
            # Whatever follows already followed a block that is not text.
            return True
        if after.type == 'paragraph_open':
            # A line of = or - would underline the text before it as a heading.
            return (before.hidden and after.hidden
                    and not re.fullmatch(r'[> \t]*(?:=+|-+)[ \t]*(?:\r\n|[\r\n])?', following))
        if after.type in ('bullet_list_open', 'ordered_list_open'):
            return stop in interrupting
        if after.type == 'heading_open':
            return after.markup.startswith('#')
        if after.type == 'hr':
            return not after.markup.startswith('-')
        return after.type in ('blockquote_open', 'fence')

    for token in candidates:
        first, stop = token.map
        if first not in visible:
            continue
        line = first + 1
        if references_only:
            raise ValueError(f'{document.source}:{line}: a markdown-ld fence requires statement compilation')
        if token.info.strip() != 'markdown-ld':
            raise ValueError(f'{document.source}:{line}: unexpected options on markdown-ld fence')
        content_lines = token.content.count('\n') + int(bool(token.content and not token.content.endswith('\n')))
        if stop - first != content_lines + 2:
            raise ValueError(f'{document.source}:{line}: unclosed markdown-ld fence')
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
        edit_end = end
        separator = breaks[first].group()
        item_end = item_ends.get(first, stop)
        masked = re.sub(r'[^\r\n]', ' ', original)
        container = original[:original.index(token.markup)]
        if item_end > stop and body[end:offsets[item_end]].strip('> \t\r\n'):
            # The fence opens a list item with more content. Pull that content
            # onto the marker line: an item whose first line is empty cannot
            # interrupt a paragraph, and Python-Markdown drops its nested blocks.
            indent = re.sub(r'[-+*]|[0-9]{1,9}[.)]', lambda m: ' ' * len(m.group()), container)
            following = stop
            while not body[offsets[following]:offsets[following + 1]].strip('> \t\r\n'):
                following += 1
            text = body[offsets[following]:offsets[following + 1]][len(indent):]
            if (not body.startswith(indent, offsets[following]) or text[:1] in (' ', '\t')
                    or following in starts
                    or re.fullmatch(r'(?:=+|-+|(?:[-*_][ \t]*){3,})[ \t]*(?:\r\n|[\r\n])?', text)):
                raise ValueError(f'{document.source}:{following + 1}: after a markdown-ld fence that opens a '
                                 'list item, start the item text at its content column')
            replacement = container
            edit_end = offsets[following] + len(indent)
            # Keep the list item open in the same-width source mask so indented
            # continuation lines remain list prose rather than indented code.
            masked = container + 'x' + masked[len(container) + 1:]
        elif first_content < start and end < last_content:
            preceding = body[offsets[first - 1]:start]
            following = body[end:offsets[stop + 1]] if stop + 1 < len(offsets) else body[end:]
            # Quotes holding the fence, outermost first, and how many continue.
            enclosing = [t for t in quotes if t.map[0] <= first and stop <= t.map[1]]
            continuing = sum(1 for t in enclosing if t.map[1] > stop)

            def quote_markers(count):
                position = 0
                for _ in range(count):
                    position = container.index('>', position) + 1
                return container[:position]

            def quote_blank(line, inside):
                return inside and bool(enclosing) and not line.replace('>', '').strip()

            marker_only = (first - 1 in item_ends and re.fullmatch(
                r'[> \t]*(?:[-+*]|[0-9]{1,9}[.)])[ \t]*(?:\r\n|[\r\n])?', preceding))
            if not preceding.strip() or not following.strip() or marker_only:
                # A blank line already separates the neighbours, or the fence
                # follows a list marker that has nothing else on its line.
                replacement = ''
            elif continuing < len(enclosing):
                # A quote holding the fence ends after it. Close it, keeping
                # the markers of the quotes that continue.
                replacement = quote_markers(continuing) + separator
            elif any(t.map[0] == first for t in enclosing):
                # A quote opened by the fence now opens on the next line.
                # Python-Markdown would read it as part of the block above.
                replacement = quote_markers(sum(1 for t in enclosing if t.map[0] < first)) + separator
            elif (quote_blank(preceding, all(t.map[0] < first for t in enclosing)) or quote_blank(following, True)
                  or item_lists.get(stop, stop) < first or continues_item_text(token, first, stop, following)):
                # A blank quote line or the next item of an earlier list already
                # separates them, or the list item's text simply continues.
                replacement = ''
            else:
                # Keep the neighbours apart, inside every quote that continues.
                replacement = quote_markers(len(enclosing)) + separator
        pieces.extend((body[previous:start], masked))
        edits.append(MarkdownEdit(start, edit_end, replacement))
        consumed.append((first, edits[-1]))
        previous = end
    if not edits:
        return StructuredBody(body)
    pieces.append(body[previous:])
    prose = _apply_edits(body, edits, document.source)

    def changes_blocks(selected):
        text = _apply_edits(body, [edit for _, edit in selected], document.source)
        parsed = MarkdownIt('commonmark').disable(['normalize', 'inline']).parse(
            text.replace('\r\n', '\n').replace('\r', '\n'))
        return _block_skeleton(tokens, {line for line, _ in selected}) != _block_skeleton(parsed)

    if changes_blocks(consumed):
        line = next((line for line, edit in consumed if changes_blocks([(line, edit)])), consumed[0][0])
        raise ValueError(f'{document.source}:{line + 1}: removing this markdown-ld fence would merge or move '
                         'the Markdown blocks around it; separate it from neighbouring lists, code and text')
    return StructuredBody(prose, tuple(edits), tuple(assertions), tuple(labels), ''.join(pieces))


def _block_skeleton(tokens, consumed=frozenset()):
    '''Return the block structure without consumed fences, for comparing documents.

    Containers left empty disappear and the paragraphs of a tight list item
    that met across a removed fence join. Tight or loose spacing is ignored.
    '''
    closing = {'list_item_close': 'list_item_open', 'bullet_list_close': 'bullet_list_open',
               'ordered_list_close': 'ordered_list_open', 'blockquote_close': 'blockquote_open'}
    result = []
    for t in tokens:
        if t.type == 'inline' or (t.type == 'fence' and t.map[0] in consumed):
            continue
        entry = ((t.type, t.hidden) if t.type in ('paragraph_open', 'paragraph_close')
                 else (t.type, t.tag) if t.type == 'heading_open'
                 else (t.type, t.info) if t.type == 'fence' else (t.type,))
        if entry[0] in closing and result and result[-1][0] == closing[entry[0]]:
            result.pop()
        elif entry == ('paragraph_open', True) and result and result[-1] == ('paragraph_close', True):
            result.pop()
        else:
            result.append(entry)
    return [entry[:1] if entry[0].startswith('paragraph') else entry for entry in result]
