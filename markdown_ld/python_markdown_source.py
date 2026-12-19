'''Verified authored source ranges for the portable Markdown output profiles.'''
import re
from dataclasses import dataclass
from html import escape, unescape
from html.parser import HTMLParser
from typing import Optional

from .bare import _OPEN, _START, _iter_bare_candidates
from .python_markdown import _semantic
from .python_markdown_bare import _attribute_ranges
from .python_markdown_fences import convert_markdown, install_fence_fallback
from .rdfa import parse_roles


OUTPUT_PROFILE = 'portable-markdown-v1'
OUTPUT_EXTENSIONS = ('fenced_code', 'tables', 'attr_list')
EXPANDED_PROFILE = 'portable-markdown-v2'
EXPANDED_EXTENSIONS = (*OUTPUT_EXTENSIONS, 'footnotes', 'pymdownx.tilde', 'pymdownx.arithmatex')
_ROLES = frozenset(('entity', 'predicate', 'ordinary'))
_URL = re.compile(r'(?:https?://|mailto:|tel:|urn:)\S+', re.IGNORECASE)
_ATTRIBUTE = re.compile(r'''[.#][\w-]+|[\w-]+(?:=(?:"[^"\n]*"|'[^'\n]*'|[^\s{}]+))?''')
_DEFINITION_START = re.compile(r' {0,3}\[[^\[\]\r\n]+\]:')
_INDENTED_TITLE = re.compile(r'''[ \t]+(?:"[^\r\n]*"|'[^\r\n]*'|\([^\r\n]*\))[ \t]*(?:[\r\n]|$)''')
_LINE = re.compile(r'[^\r\n]*(?:\r\n|[\r\n])|[^\r\n]+$')
# YAML 1.1 line breaks as recognized by PyYAML; CRLF counts as one break.
_YAML_BREAKS = '\r\n\x85  '
_YAML_BREAK = re.compile('\r\n|[\r\n\x85  ]')
_YAML_NULL = 'tag:yaml.org,2002:null'


class MarkdownOutputError(ValueError):
    '''The source cannot be rewritten reliably under the selected output profile.'''

    def __init__(self, message: str, source: str):
        self.source = source
        super().__init__(f'{source}: {message}')


def output_extensions(profile):
    if profile == OUTPUT_PROFILE:
        return OUTPUT_EXTENSIONS
    if profile == EXPANDED_PROFILE:
        try:
            import pymdownx
        except ImportError as error:
            raise ValueError(f'{profile} requires the markdown-ld[markdown] extra') from error
        return EXPANDED_EXTENSIONS
    raise ValueError(f'unknown Markdown output profile {profile!r}')


@dataclass(frozen=True)
class MarkdownEdit:
    '''One replacement in the original body, using half-open character offsets.'''

    start: int
    end: int
    replacement: str


@dataclass(frozen=True)
class _LinkDefinition:
    destination: str
    start: int
    end: int
    title: str


@dataclass(frozen=True)
class _SourceReference:
    kind: str
    spelling: str
    start: int
    end: int
    target_start: int
    target_end: int
    role: str = 'entity'
    definition: Optional[_LinkDefinition] = None
    shortcut: bool = False


def _plain_markdown(text):
    '''Encode generated punctuation so downstream Markdown cannot interpret it.

    Keep ordinary letters, numbers and spaces readable. Character references
    also protect newlines, Markdown delimiters, extension syntax and HTML.
    '''
    return ''.join(char if char.isalnum() or char == ' ' or ord(char) >= 160
                   else f'&#{ord(char)};' for char in text)


def _escaped_colons(text, start, end, code_spans=True):
    '''Return offsets of backslash-escaped colons, skipping code spans where they apply.

    The compiler's own Markdown reads ``\\:`` in text and inline titles as a
    colon; the portable profiles do not, so each is written as ``&#58;``.
    Reference definition titles keep their backslash in both.
    '''
    found = []
    cursor = start
    while cursor < end:
        char = text[cursor]
        if char == '\\':
            if cursor + 1 < end and text[cursor + 1] == ':':
                found.append(cursor)
            cursor += 2
        elif char == '`' and code_spans:
            width = len(text[cursor:end]) - len(text[cursor:end].lstrip('`'))
            marker = '`' * width
            closing = text.find(marker, cursor + width, end)
            while closing >= 0 and closing + width < end and text[closing + width] == '`':
                closing = text.find(marker, closing + width + 1, end)
            cursor = closing + width if closing >= 0 else cursor + width
        else:
            cursor += 1
    return found


def _apply_edits(text, edits, source):
    parts = []
    previous = 0
    for edit in sorted(edits, key=lambda item: (item.start, item.end)):
        if not 0 <= previous <= edit.start <= edit.end <= len(text):
            raise MarkdownOutputError('overlapping or invalid Markdown source edits', source)
        parts.extend((text[previous:edit.start], edit.replacement))
        previous = edit.end
    return ''.join((*parts, text[previous:]))


def _nested_item_starts(text):
    '''Locate explicit nested item markers without treating indented code as prose.'''
    marker = re.compile(r'^[ \t]+(?:[-+*]|[0-9]+\.)[ \t]+', re.M)
    if not marker.search(text):
        return set()
    from markdown_it import MarkdownIt

    starts = [0, *(m.end() for m in re.finditer(r'\r\n|[\r\n]', text))]
    tokens = MarkdownIt('commonmark').disable('inline').parse(text)
    nested = set()
    depth = 0
    for index, token in enumerate(tokens):
        if token.type == 'list_item_close':
            depth -= 1
        elif token.type == 'list_item_open':
            depth += 1
            first = token.map[0]
            offset = starts[first]
            match = marker.match(text, offset)
            # Python-Markdown's portable profile indents one level by four
            # columns. A real inline paragraph must begin on that very line.
            if (depth > 1 and match and tokens[index + 1].type == 'paragraph_open'
                    and tokens[index + 1].map[0] == first):
                prefix = re.match(r'[ \t]+', match.group()).group()
                if len(prefix.expandtabs(4)) == 4 * (depth - 1):
                    nested.add(offset)
    return nested


def _protected_lines(text, source, profile):
    '''Return the line indices of CommonMark fences and rules, in any list or quote.

    The fence fallback renders exactly these fence ranges as code, and a rule is
    never prose, whatever its indentation or container prefix.
    '''
    if ('```' not in text and '~~~' not in text
            and not re.search(r'^[> \t]*(?:[*_-][ \t]*){3,}\r?$', text, re.M)):
        return frozenset()
    from markdown_it import MarkdownIt

    lines = set()
    for token in MarkdownIt('commonmark').disable('inline').parse(text):
        if token.type == 'fence':
            first, stop = token.map
            content_lines = token.content.count('\n') + int(bool(token.content) and not token.content.endswith('\n'))
            if stop - first != content_lines + 2:
                raise MarkdownOutputError('unclosed code fence (' + profile + ')', source)
            lines.update(range(first, stop))
        elif token.type == 'hr':
            lines.update(range(*token.map))
    return lines


def _source_runs(text, source):
    '''Yield inline source ranges between blank lines, code blocks and rules.'''
    cursor = 0
    run_start = 0
    nested = _nested_item_starts(text)
    fenced = _protected_lines(text, source, OUTPUT_PROFILE)
    for index, line in enumerate(_LINE.findall(text)):
        end = cursor + len(line)
        indented_code = line.startswith(('    ', '\t')) and cursor not in nested
        protected = bool(index in fenced or indented_code or re.fullmatch(
            r' {0,3}(?:(?:\*[ \t]*){3,}|(?:_[ \t]*){3,}|(?:-[ \t]*){3,})(?:\r?\n)?', line))
        if protected or not line.strip():
            if run_start < cursor:
                yield run_start, cursor
            run_start = end
        cursor = end
    if run_start < len(text):
        yield run_start, len(text)


def _definition_blocks(text, source):
    '''Collect single-line definitions before scanning uses, including forward uses.'''
    from markdown.blockprocessors import ReferenceProcessor

    definitions = {}
    prose = []
    for start, end in _source_runs(text, source):
        if not _DEFINITION_START.match(text, start, end):
            prose.append((start, end))
            continue
        for line in _LINE.findall(text[start:end]):
            match = ReferenceProcessor.RE.fullmatch(line.rstrip('\r\n'))
            if match is None:
                raise MarkdownOutputError('put single-line link definitions in a separate block', source)
            # An indented continuation can be a title even though the scanner
            # normally protects indented lines as code.
            if match[3] is None and _INDENTED_TITLE.match(text, start + len(line)):
                raise MarkdownOutputError('put the reference title on the definition line', source)
            key = match[1].strip().lower()
            target = match[2]
            if key in definitions:
                raise MarkdownOutputError(f'duplicate link definition {key!r}', source)
            if not re.fullmatch(r'<[^<>\\]+>|[^<>\\]+', target):
                raise MarkdownOutputError('unsupported reference definition destination', source)
            definitions[key] = _LinkDefinition(unescape(target.strip('<>')), start + match.start(2),
                                                start + match.end(2), match[5] or match[6] or '')
            start += len(line)
    return definitions, prose


def _expanded_blocks(text, source):
    '''Map v2 code, link definitions and footnote labels before scanning the prose.'''
    from markdown.blockprocessors import ReferenceProcessor
    from markdown_it import MarkdownIt

    lines = _LINE.findall(text)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    tokens = MarkdownIt('commonmark', {'inline_definitions': True}).disable('inline').parse(text)
    protected = set()
    definitions = {}
    for token in tokens:
        if token.type not in ('fence', 'code_block', 'hr', 'definition'):
            continue
        first, stop = token.map
        if token.type == 'fence':
            content_lines = token.content.count('\n') + int(bool(token.content) and not token.content.endswith('\n'))
            if stop - first != content_lines + 2:
                raise MarkdownOutputError('unclosed code fence (' + EXPANDED_PROFILE + ')', source)
        if token.type == 'definition':
            if re.match(r' {0,3}\[\^', lines[first]):
                continue
            raw = text[offsets[first]:offsets[stop]].rstrip('\r\n')
            pattern = ReferenceProcessor.RE.pattern.replace(r'\n', r'(?:\r\n|[\r\n])')
            match = re.fullmatch(pattern, raw)
            if not match or not re.fullmatch(r'<[^<>\\]+>|[^<>\\]+', match[2]):
                raise MarkdownOutputError('unsupported reference definition layout', source)
            key = match[1].strip().lower()
            if key in definitions:
                raise MarkdownOutputError(f'duplicate link definition {key!r}', source)
            definitions[key] = _LinkDefinition(unescape(match[2].strip('<>')), offsets[first] + match.start(2),
                                                offsets[first] + match.end(2), match[5] or match[6] or '')
        protected.update(range(first, stop))
    prose = []
    footnotes = set()
    start = None
    in_notes = False
    for index, line in enumerate(lines):
        if index not in protected and line.strip():
            note = re.match(r' {0,3}\[\^([^\]\s]+)\]:', line)
            if note:
                in_notes = True
                footnotes.add(note.group(1))
            elif in_notes and not line.startswith(('    ', '\t')):
                raise MarkdownOutputError('place footnote definitions at the end for portable source ranges', source)
            if start is None:
                start = offsets[index]
        elif start is not None:
            prose.append((start, offsets[index]))
            start = None
    if start is not None:
        prose.append((start, len(text)))
    return definitions, prose, frozenset(footnotes)


def _scan_source(text, namespaces, source, profile=OUTPUT_PROFILE):
    '''Recognize bounded source syntax without deriving offsets from rendered text.

    The caller must also validate against the original Markdown parser's ordered
    references and verify downstream rendering. This scanner rejects unsupported
    syntax; it is not a general Markdown parser or an assertion analyzer.
    '''
    references = []
    spans = []
    edits = []

    def fail(message):
        raise MarkdownOutputError(message + ' (' + profile + ')', source)

    if any(ord(char) < 32 and char not in '\n\r\t' for char in text):
        fail('control characters are unsupported in authored Markdown')

    expanded = profile == EXPANDED_PROFILE
    if expanded:
        definitions, prose, footnotes = _expanded_blocks(text, source)
    else:
        (definitions, prose), footnotes = _definition_blocks(text, source), frozenset()
    if expanded:
        from pymdownx import arithmatex
        math = re.compile('|'.join((arithmatex.RE_DOLLAR_BLOCK, arithmatex.RE_BRACKET_BLOCK,
                                    arithmatex.RE_SMART_DOLLAR_INLINE, arithmatex.RE_BRACKET_INLINE)))
    literal_definitions = set()

    def attributes(position, end):
        if position >= end or text[position] != '{':
            return position, set()
        span = next(_attribute_ranges(text[position:end]), None)
        if span is None or span[0] != 0:
            fail('unclosed link attribute list')
        closing = position + span[1] - 1
        kept = []
        roles = set()
        cursor = position + 1
        while cursor < closing:
            if text[cursor].isspace():
                cursor += 1
                continue
            match = _ATTRIBUTE.match(text, cursor, closing)
            if match is None or (match.end() < closing and not text[match.end()].isspace()):
                fail('unsupported link attribute syntax')
            token = match.group()
            if token.partition('=')[0].lower() == 'class':
                if not expanded or not token.startswith('class='):
                    fail('use dot class markers instead of this class attribute')
                raw = token[6:]
                quoted = len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ('"', "'")
                quote = raw[0] if quoted else '"'
                names = (raw[1:-1] if quoted else raw).split()
                roles.update(_ROLES.intersection(names))
                remaining = [name for name in names if name not in _ROLES]
                if len(names) == len(remaining):
                    kept.append(token)
                elif remaining:
                    value = ' '.join(remaining)
                    if quote in value:
                        quote = "'" if quote == '"' else '"'
                    if quote in value:
                        fail('unsupported class attribute quoting')
                    kept.append('class=' + quote + value + quote)
            elif token.startswith('.') and token[1:] in _ROLES:
                roles.add(token[1:])
            else:
                kept.append(token)
            cursor = match.end()
        if roles:
            edits.append(MarkdownEdit(position, closing + 1, '{' + ' '.join(kept) + '}' if kept else ''))
        return closing + 1, roles

    def link(position, end, image=False):
        opening = position + int(image)
        cursor = opening + 1
        depth = 1
        while cursor < end and depth:
            if text[cursor] == '\\':
                cursor += 2
                continue
            if text[cursor] == '[':
                depth += 1
            elif text[cursor] == ']':
                depth -= 1
            cursor += 1
        if depth:
            fail('unclosed link wording')
        annotation = parse_roles(text, cursor, end, namespaces, source)
        if annotation is not None:
            if image:
                fail('RDFa sentences cannot be images')
            triple, stop, anchor = annotation
            spans.append((position, stop, triple, anchor))
            edits.extend((MarkdownEdit(position, opening + 1, f'<span id="{anchor}">' if anchor else ''),
                          MarkdownEdit(cursor - 1, stop, '</span>' if anchor else '')))
            inline(opening + 1, cursor - 1)
            return stop
        edits.extend(MarkdownEdit(i, i + 2, '&#58;') for i in _escaped_colons(text, opening + 1, cursor - 1))
        definition = None
        shortcut = False
        wording = text[opening + 1:cursor - 1]
        if text.startswith('[', cursor, end):
            closing = text.find(']', cursor + 1, end)
            key = text[cursor + 1:closing] if closing >= 0 else ''
            key = key or wording
            if closing < 0 or not key or any(char in key for char in '[\\\r\n'):
                fail('reference links require a single-line identifier')
            definition = definitions.get(re.sub(r'\s+', ' ', key.lower()))
            if definition is None:
                fail(f'missing single-line link definition for {key!r}')
            target_start, target_end = cursor, closing + 1
            destination = definition.destination
            cursor = target_end
        elif text.startswith('(', cursor, end):
            target_start, target_end, destination, cursor = inline_destination(cursor + 1, end)
        else:
            definition = definitions.get(re.sub(r'\s+', ' ', wording.lower()))
            if definition is None:
                fail(f'missing single-line link definition for {wording!r}')
            shortcut = True
            target_start, target_end = cursor - 1, cursor
            destination = definition.destination
        cursor, roles = attributes(cursor, end)
        if image and roles:
            fail('semantic markers on images are unsupported')
        if not image and 'ordinary' not in roles and (roles.intersection(('entity', 'predicate'))
                                                       or _semantic(destination, namespaces)):
            references.append(_SourceReference('link', destination, position, cursor, target_start, target_end,
                                                'predicate' if 'predicate' in roles else 'entity', definition, shortcut))
        elif definition is not None:
            literal_definitions.add(definition)
        return cursor

    def inline_destination(cursor, end):
        while cursor < end and text[cursor].isspace():
            cursor += 1
        target_start = cursor
        angled = cursor < end and text[cursor] == '<'
        if angled:
            closing = text.find('>', cursor + 1, end)
            if closing < 0:
                fail('unclosed angle link destination')
            destination = text[cursor + 1:closing]
            cursor = closing + 1
        else:
            depth = 0
            while cursor < end:
                char = text[cursor]
                if char.isspace() or (char == ')' and depth == 0):
                    break
                if char == '(':
                    depth += 1
                elif char == ')':
                    depth -= 1
                cursor += 1
            destination = text[target_start:cursor]
        target_end = cursor
        if '\\' in destination or any(char.isspace() for char in destination):
            fail('escaped or whitespace-containing link destinations need source mapping')
        while cursor < end and text[cursor].isspace():
            cursor += 1
        if cursor < end and text[cursor] in ('"', "'"):
            quote = text[cursor]
            cursor += 1
            title = cursor
            while cursor < end and text[cursor] != quote:
                cursor += 2 if text[cursor] == '\\' else 1
            edits.extend(MarkdownEdit(i, i + 2, '&#58;')
                         for i in _escaped_colons(text, title, min(cursor, end), code_spans=False))
            cursor += 1
            while cursor < end and text[cursor].isspace():
                cursor += 1
        if cursor >= end or text[cursor] != ')':
            fail('unsupported inline link or title syntax')
        return target_start, target_end, unescape(destination), cursor + 1

    def inline(start, end):
        cursor = start
        while cursor < end:
            char = text[cursor]
            if expanded:
                if char in '$\\':
                    expr = math.match(text, cursor, end)
                    if expr:
                        cursor = expr.end()
                        continue
                if text.startswith('[^', cursor):
                    note = re.match(r'\[\^([^\]\s]+)\]', text[cursor:end])
                    # Python-Markdown reads [^x] as a footnote only when x is
                    # defined. Otherwise [^x][cat] and [^x](url) are links, and
                    # a lone [^x] stays literal text.
                    # Python-Markdown also allows one whitespace character
                    # before a reference label: [^x] [ref] is one link.
                    if (note and note.group(1) not in footnotes
                            and re.match(r'\s\[', text[cursor + note.end():end])):
                        fail('an undefined footnote label before a spaced reference link is ambiguous')
                    if note and (note.group(1) in footnotes
                                 or not text.startswith(('[', '('), cursor + note.end())):
                        cursor += note.end()
                        continue
                if text.startswith('~~', cursor):
                    closing = text.find('~~', cursor + 2, end)
                    if closing < 0:
                        fail('unclosed strikethrough')
                    inline(cursor + 2, closing)
                    cursor = closing + 2
                    continue
            if char == '\\':
                if cursor + 1 < end and text[cursor + 1] == ':':
                    edits.append(MarkdownEdit(cursor, cursor + 2, '&#58;'))
                elif cursor + 1 < end and text[cursor + 1] in '([':
                    fail('math-style delimiters need a separate output profile')
                cursor += 2
                continue
            if char == '`':
                width = len(text[cursor:end]) - len(text[cursor:end].lstrip('`'))
                marker = '`' * width
                closing = text.find(marker, cursor + width, end)
                while closing >= 0 and closing + width < end and text[closing + width] == '`':
                    closing = text.find(marker, closing + width + 1, end)
                if closing < 0:
                    fail('unclosed code span')
                cursor = closing + width
                continue
            if char == '[' or text.startswith('![', cursor):
                cursor = link(cursor, end, char == '!')
                continue
            if char in '<${}' or text.startswith('~~', cursor):
                fail('raw HTML, math, free-standing attributes or strikethrough need a separate output profile')
            url = _URL.match(text, cursor, end)
            if url:
                cursor = url.end()
                continue
            if (cursor == start or text[cursor - 1].isspace() or text[cursor - 1] in _OPEN):
                if _START.match(text, cursor, end):
                    candidate = next(_iter_bare_candidates(text, source=source, start=cursor, end=end), None)
                    if candidate is not None and candidate.start == cursor and not candidate.escaped:
                        prefix = candidate.spelling.partition(':')[0]
                        if not prefix or prefix in namespaces.bindings:
                            references.append(_SourceReference('bare', candidate.spelling,
                                                                cursor, candidate.end, cursor, candidate.end))
                        cursor = candidate.end
                        continue
            if char in '*_':
                line_start = text.rfind('\n', start, cursor) + 1
                if char == '*' and re.fullmatch(r' {0,3}(?:> ?)*', text[line_start:cursor]) and text[cursor + 1:cursor + 2].isspace():
                    cursor += 1
                    continue
                if char == '_' and cursor > start and text[cursor - 1].isalnum() and text[cursor + 1:cursor + 2].isalnum():
                    cursor += 1
                    continue
                width = 2 if text.startswith(char * 2, cursor) else 1
                if text.startswith(char * 3, cursor):
                    if not expanded:
                        fail('combined triple emphasis needs source mapping')
                    width = 3
                marker = char * width
                closing = text.find(marker, cursor + width, end)
                if closing >= 0 and not text[cursor + width:cursor + width + 1].isspace():
                    inline(cursor + width, closing)
                    cursor = closing + width
                    continue
            cursor += 1

    for start, end in prose:
        inline(start, end)
    return references, edits, literal_definitions, spans


def _html_shape(html, semantic=False, marker_ids=None):
    '''Compare rendered structures; this does not analyze generated text for facts.'''
    class Shape(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.items = []
            self.span_wrappers = []

        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            if tag == 'span':
                wrapper = set(attributes) <= ({'id', 'about', 'property', 'resource'} if semantic else {'id'})
                self.span_wrappers.append(wrapper)
                if wrapper:
                    if 'id' in attributes:
                        value = attributes['id']
                        if marker_ids is not None and value in marker_ids:
                            marker_ids[value] += 1
                        else:
                            self.items.append(('anchor', value))
                    return
            if semantic and 'class' in attributes:
                # HTMLParser reports a valueless attribute as None.
                classes = [name for name in (attributes['class'] or '').split() if name not in _ROLES]
                if classes:
                    attributes['class'] = ' '.join(classes)
                else:
                    del attributes['class']
            self.items.append(('start', tag, tuple(sorted(attributes.items()))))

        def handle_endtag(self, tag):
            if tag == 'span' and self.span_wrappers.pop():
                return
            self.items.append(('end', tag))

        def handle_data(self, data):
            if self.items and self.items[-1][0] == 'text':
                self.items[-1] = ('text', self.items[-1][1] + data)
            else:
                self.items.append(('text', data))

    result = Shape()
    result.feed(html)
    result.close()
    return tuple(result.items)


def _render_output(body, profile, source):
    '''Render prepared Markdown as analysis read it, including list and quote fences.'''
    import markdown

    converter = markdown.Markdown(extensions=output_extensions(profile))
    install_fence_fallback(converter, source)
    return convert_markdown(converter, body, source)


def _verify_markers(body, marked, anchors, profile, source):
    counts = dict.fromkeys(anchors, 0)
    before = _html_shape(_render_output(body, profile, source))
    after = _html_shape(_render_output(marked, profile, source), marker_ids=counts)
    if before != after or any(count != 1 for count in counts.values()):
        raise MarkdownOutputError('occurrence anchors change the prepared Markdown rendering', source)


def _rewrite_body(document, rendered, structured=None, profile=OUTPUT_PROFILE):
    '''Validate source ranges against original parsed references before rewriting.'''
    source = document.source
    references, edits, literal_definitions, spans = _scan_source(
        structured.source_mask if structured and structured.source_mask is not None else document.body,
        rendered.analysis.metadata.namespaces, source, profile)
    if structured:
        edits.extend(structured.edits)
    parsed = [(item.kind, item.spelling, role) for item, role in zip(rendered.mentions, rendered.mention_roles)]
    authored = [(item.kind, item.spelling, item.role) for item in references]
    if len(parsed) != len(rendered.mentions) or parsed != authored:
        raise MarkdownOutputError('source references disagree with the Markdown parser; unsupported source layout', source)
    if tuple(triple for _, _, triple, _ in spans) != rendered.analysis.projection.rdfa:
        raise MarkdownOutputError('RDFa source ranges disagree with the Markdown parser', source)
    edited_definitions = set()
    for reference, mention in zip(references, rendered.mentions):
        replacement = (_plain_markdown(mention.label.text) if reference.kind == 'bare'
                       else '<' + escape(mention.iri, quote=False) + '>')
        definition = reference.definition
        if definition is not None:
            if definition.destination == mention.iri or definition in edited_definitions:
                continue
            if definition not in literal_definitions:
                edits.append(MarkdownEdit(definition.start, definition.end, replacement))
                edited_definitions.add(definition)
                continue
            # A literal link or image still needs the authored definition.
            title = ' "' + definition.title.replace('"', '&quot;') + '"' if definition.title else ''
            replacement = ('](' if reference.shortcut else '(') + replacement + title + ')'
        edits.append(MarkdownEdit(reference.target_start, reference.target_end, replacement))
    edits = tuple(sorted(edits, key=lambda item: (item.start, item.end)))
    body = _apply_edits(document.body, edits, source)
    if _html_shape(_render_output(body, profile, source)) != _html_shape(rendered.html, semantic=True):
        raise MarkdownOutputError('prepared Markdown changes rendering; unsupported source layout or label', source)
    return body, references, edits, spans


def _line_end(text, index):
    '''Return the offset after the YAML line break ending the line at ``index``.'''
    match = _YAML_BREAK.search(text, index)
    return len(text) if match is None else match.end()


def _yaml_shape(node):
    '''Compare composed YAML by tag, value and order, ignoring source style.'''
    if not isinstance(node.value, list):
        return node.tag, node.value
    return node.tag, tuple(tuple(map(_yaml_shape, item)) if isinstance(item, tuple)
                           else _yaml_shape(item) for item in node.value)


def _root_fields(node):
    '''Return composed root fields, ``()`` for an empty header, or ``None``.'''
    if node is None or (node.tag == _YAML_NULL and node.value == ''):
        return ()
    if node.id == 'mapping':
        return tuple((_yaml_shape(name), _yaml_shape(item)) for name, item in node.value)
    return None


def _rewrite_metadata(text, source):
    '''Remove a validated top-level LinkedData block without dumping other fields.'''
    import yaml
    from yaml.tokens import AliasToken, AnchorToken, DocumentEndToken, DocumentStartToken

    root = yaml.compose(text, Loader=yaml.SafeLoader)
    tokens = tuple(yaml.scan(text))
    if root.flow_style or any(isinstance(token, (AliasToken, AnchorToken)) for token in tokens):
        raise MarkdownOutputError('flow-style metadata roots and YAML aliases need a separate output profile', source)
    key, value = next((key, value) for key, value in root.value if key.value == 'LinkedData')
    if key.start_mark.column:
        raise MarkdownOutputError('LinkedData must start at the beginning of a metadata line', source)
    start = key.start_mark.index
    # Block-node end marks include comments before the following field. Stop at
    # the last concrete YAML token so those unrelated comments remain untouched.
    end = max(token.end_mark.index for token in tokens
              if start <= token.start_mark.index < token.end_mark.index <= value.end_mark.index)
    if text[end - 1] not in _YAML_BREAKS:
        end = _line_end(text, end)
    if value.id == 'mapping' and not value.flow_style:
        # A directly following indented comment stays inside the removed field.
        # Column-zero comments and document-end comments belong to the host.
        trailing = re.match(r'(?:(?:[ \t]*(?:\r\n|[\r\n\x85\u2028\u2029]))*'
                            r'[ \t]+#[^\r\n\x85\u2028\u2029]*(?:\r\n|[\r\n\x85\u2028\u2029]|$))+', text[end:])
        if trailing:
            end += trailing.end()
    edits = [MarkdownEdit(start, end, '')]
    kept = tuple((_yaml_shape(name), _yaml_shape(item)) for name, item in root.value if name is not key)
    if not kept and not any(isinstance(token, DocumentStartToken) for token in tokens):
        # PyYAML rejects a document-end marker after an empty implicit document.
        for token in tokens:
            if isinstance(token, DocumentEndToken):
                stop = _line_end(text, token.end_mark.index)
                if text[token.end_mark.index:stop].strip():
                    stop = token.end_mark.index
                edits.append(MarkdownEdit(token.start_mark.index, stop, ''))
    header = _apply_edits(text, edits, source)
    def preserves_fields(candidate):
        try:
            return _root_fields(yaml.compose(candidate, Loader=yaml.SafeLoader)) == kept
        except yaml.YAMLError:
            return False

    if preserves_fields(header):
        return header
    # Removing a field between a keep-chomped scalar and a blank separator
    # can append that separator to the preceding scalar. Consume the separator
    # only when the composed YAML proves that its original value is restored.
    separator = re.match(r'(?:[ \t]*(?:\r\n|[\r\n\x85\u2028\u2029]))+', text[end:])
    if separator:
        edits[0] = MarkdownEdit(start, end + separator.end(), '')
        header = _apply_edits(text, edits, source)
        if preserves_fields(header):
            return header
    raise MarkdownOutputError('removing LinkedData would change other metadata; unsupported header layout', source)
