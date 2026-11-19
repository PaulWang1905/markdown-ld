'''Conservative source ranges for the first portable Markdown output profile.'''
import re
from dataclasses import dataclass
from html import escape, unescape
from html.parser import HTMLParser

from .bare import _OPEN, _START, _iter_bare_candidates
from .python_markdown import _semantic


OUTPUT_PROFILE = 'portable-markdown-v1'
OUTPUT_EXTENSIONS = ('fenced_code', 'tables', 'attr_list')
_ROLES = frozenset(('entity', 'predicate', 'ordinary'))
_URL = re.compile(r'(?:https?://|mailto:|tel:|urn:)\S+', re.IGNORECASE)
_ATTRIBUTE = re.compile(r'''[.#][\w-]+|[\w-]+(?:=(?:"[^"\n]*"|'[^'\n]*'|[^\s{}]+))?''')
# YAML 1.1 line breaks as recognized by PyYAML; CRLF counts as one break.
_YAML_BREAKS = '\r\n\x85  '
_YAML_BREAK = re.compile('\r\n|[\r\n\x85  ]')
_YAML_NULL = 'tag:yaml.org,2002:null'


class MarkdownOutputError(ValueError):
    '''The source cannot be rewritten reliably under the selected output profile.'''

    def __init__(self, message: str, source: str):
        self.source = source
        super().__init__(f'{source}: {message}')


@dataclass(frozen=True)
class MarkdownEdit:
    '''One replacement in the original body, using half-open character offsets.'''

    start: int
    end: int
    replacement: str


@dataclass(frozen=True)
class _SourceReference:
    kind: str
    spelling: str
    start: int
    end: int
    target_start: int
    target_end: int
    role: str = 'entity'


def _plain_markdown(text):
    '''Encode generated punctuation so downstream Markdown cannot interpret it.

    Keep ordinary letters, numbers and spaces readable. Character references
    also protect newlines, Markdown delimiters, extension syntax and HTML.
    '''
    return ''.join(char if char.isalnum() or char == ' ' or ord(char) >= 160
                   else f'&#{ord(char)};' for char in text)


def _apply_edits(text, edits, source):
    parts = []
    previous = 0
    for edit in sorted(edits, key=lambda item: (item.start, item.end)):
        if not 0 <= previous <= edit.start < edit.end <= len(text):
            raise MarkdownOutputError('overlapping or invalid Markdown source edits', source)
        parts.extend((text[previous:edit.start], edit.replacement))
        previous = edit.end
    return ''.join((*parts, text[previous:]))


def _scan_source(text, namespaces, source):
    '''Recognize bounded source syntax without deriving offsets from rendered text.

    The caller must also validate against the original Markdown parser's ordered
    references and verify downstream rendering. This scanner rejects unsupported
    syntax; it is not a general Markdown parser or an assertion analyzer.
    '''
    references = []
    edits = []

    def fail(message):
        raise MarkdownOutputError(message + ' (' + OUTPUT_PROFILE + ')', source)

    if any(ord(char) < 32 and char not in '\n\r\t' for char in text):
        fail('control characters are unsupported in authored Markdown')

    def attributes(position, end):
        if position >= end or text[position] != '{':
            return position, set()
        closing = text.find('}', position + 1, end)
        if closing < 0:
            fail('unclosed link attribute list')
        tokens = []
        cursor = position + 1
        while cursor < closing:
            if text[cursor].isspace():
                cursor += 1
                continue
            match = _ATTRIBUTE.match(text, cursor, closing)
            if match is None or (match.end() < closing and not text[match.end()].isspace()):
                fail('unsupported link attribute syntax')
            token = match.group()
            if token.startswith('class='):
                fail('use dot class markers instead of class= in portable output')
            tokens.append(token)
            cursor = match.end()
        roles = {token[1:] for token in tokens if token.startswith('.') and token[1:] in _ROLES}
        if roles:
            kept = [token for token in tokens if token not in {'.' + role for role in roles}]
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
        if depth or cursor >= end or text[cursor] != '(':
            fail('only inline Markdown links and images are supported; reference links need source mapping')
        cursor += 1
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
            while cursor < end and text[cursor] != quote:
                cursor += 2 if text[cursor] == '\\' else 1
            cursor += 1
            while cursor < end and text[cursor].isspace():
                cursor += 1
        if cursor >= end or text[cursor] != ')':
            fail('unsupported inline link or title syntax')
        cursor, roles = attributes(cursor + 1, end)
        if image:
            if roles:
                fail('semantic markers on images are unsupported')
            return cursor
        destination = unescape(destination)
        if 'ordinary' not in roles and (roles.intersection(('entity', 'predicate'))
                                        or _semantic(destination, namespaces)):
            references.append(_SourceReference('link', destination, position, cursor,
                                                target_start, target_end,
                                                'predicate' if 'predicate' in roles else 'entity'))
        return cursor

    def inline(start, end):
        cursor = start
        while cursor < end:
            char = text[cursor]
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
                    fail('combined triple emphasis needs source mapping')
                marker = char * width
                closing = text.find(marker, cursor + width, end)
                if closing >= 0 and not text[cursor + width:cursor + width + 1].isspace():
                    inline(cursor + width, closing)
                    cursor = closing + width
                    continue
            cursor += 1

    # Keep complete source slices, including line endings. Fences and indented
    # code never enter the inline scanner. Unsupported container interpretation
    # is caught by the caller's parser/reference and rendering checks.
    cursor = 0
    run_start = 0
    fence = None
    for line in text.splitlines(keepends=True):
        end = cursor + len(line)
        if fence is not None:
            if re.fullmatch(re.escape(fence[0]) + '{' + str(fence[1]) + r',}[ \t]*(?:\r?\n)?', line):
                fence = None
            cursor = end
            run_start = end
            continue
        opening = re.match(r'^(`{3,}|~{3,})[^\r\n]*', line)
        protected = bool(opening or line.startswith(('    ', '\t')) or re.fullmatch(
            r' {0,3}(?:(?:\*[ \t]*){3,}|(?:_[ \t]*){3,}|(?:-[ \t]*){3,})(?:\r?\n)?', line))
        if protected or not line.strip():
            inline(run_start, cursor)
            run_start = end
        if opening:
            marker = opening.group(1)
            fence = (marker[0], len(marker))
        cursor = end
    if fence is not None:
        fail('unclosed code fence')
    inline(run_start, len(text))
    return tuple(references), tuple(edits)


def _html_shape(html, semantic=False):
    '''Compare rendered structures; this does not analyze generated text for facts.'''
    class Shape(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.items = []

        def handle_starttag(self, tag, attrs):
            if semantic and tag == 'span':
                return
            attributes = dict(attrs)
            if semantic and 'class' in attributes:
                classes = [name for name in attributes['class'].split() if name not in _ROLES]
                if classes:
                    attributes['class'] = ' '.join(classes)
                else:
                    del attributes['class']
            self.items.append(('start', tag, tuple(sorted(attributes.items()))))

        def handle_endtag(self, tag):
            if not (semantic and tag == 'span'):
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


def _rewrite_body(document, rendered):
    '''Validate source ranges against original parsed references before rewriting.'''
    source = document.source
    references, edits = _scan_source(document.body, rendered.analysis.metadata.namespaces, source)
    if [(item.kind, item.spelling) for item in references] != [
            (item.kind, item.spelling) for item in rendered.mentions]:
        raise MarkdownOutputError('source references disagree with the Markdown parser; unsupported source layout', source)
    edits = list(edits)
    for reference, mention in zip(references, rendered.mentions):
        replacement = (_plain_markdown(mention.label.text) if reference.kind == 'bare'
                       else '<' + escape(mention.iri, quote=False) + '>')
        edits.append(MarkdownEdit(reference.target_start, reference.target_end, replacement))
    edits = tuple(sorted(edits, key=lambda item: (item.start, item.end)))
    body = _apply_edits(document.body, edits, source)

    import markdown

    output_html = markdown.Markdown(extensions=OUTPUT_EXTENSIONS).convert(body)
    if _html_shape(output_html) != _html_shape(rendered.html, semantic=True):
        raise MarkdownOutputError('prepared Markdown changes rendering; unsupported source layout or label', source)
    return body, references, edits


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
    try:
        remaining = _root_fields(yaml.compose(header, Loader=yaml.SafeLoader))
    except yaml.YAMLError:
        remaining = None
    if remaining != kept:
        raise MarkdownOutputError('removing LinkedData would change other metadata; unsupported header layout', source)
    return header
