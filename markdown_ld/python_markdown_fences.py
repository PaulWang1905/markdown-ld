'''Protect fenced examples left over after the selected Markdown preprocessors.'''
import re
from copy import deepcopy
from hashlib import sha256
from html import escape
from pathlib import PurePath
from traceback import extract_tb


class MarkdownFootnoteError(ValueError):
    '''Python-Markdown's footnotes extension cannot render this footnote layout.'''


def check_tab_length(value):
    '''Return a Python-Markdown tab length: the columns of one indentation level.

    Hosts pass the value their own converter uses, so nested lists and code
    blocks inside list items are read the way the host renders them.
    '''
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError('tab_length must be a positive integer')
    return value


def convert_markdown(converter, text, source=None):
    '''Convert with Python-Markdown, reporting its footnote failure as invalid input.

    Python-Markdown's footnotes extension parses each footnote while iterating
    over the footnote table, so a definition nested in another footnote's text
    that is followed by more footnotes raises ``RuntimeError`` mid-iteration.
    Stock Python-Markdown fails the same way, so the layout is refused rather
    than rendered. Any other ``RuntimeError`` propagates unchanged.
    '''
    try:
        return converter.convert(text)
    except RuntimeError as error:
        frames = extract_tb(error.__traceback__)
        if not any(PurePath(frame.filename).parts[-3:] == ('markdown', 'extensions', 'footnotes.py')
                   for frame in frames):
            raise
        prefix = f'{source}: ' if source else ''
        raise MarkdownFootnoteError(prefix + 'a footnote definition inside the text of another footnote is '
                                    'unsupported; move it to the end of the document') from error


def visible_fences(body, candidates, offsets, extensions, configs, *, source=None, tab_length=4):
    '''Confirm each CommonMark source range is prose in the caller's Markdown profile.'''
    import markdown
    from markdown.treeprocessors import Treeprocessor

    prefix = 'MarkdownLdFence' + sha256(body.encode()).hexdigest() + 'X'
    chunks = []
    previous = 0
    markers = {}
    for token in candidates:
        first, stop = token.map
        start, end = offsets[first], offsets[stop]
        opening = body[start:offsets[first + 1]]
        # Preserve list/quote/indent structure around the recognition probe.
        marker = prefix + str(first) + 'Z'
        markers[marker] = first
        chunks.extend((body[previous:start], opening[:opening.index(token.markup)], marker, '\n'))
        # A fenced block ends before a following setext underline. Replacing
        # it with plain marker text must not turn that marker into a heading.
        if stop + 1 < len(offsets):
            following = body[end:offsets[stop + 1]].rstrip('\r\n')
            if re.fullmatch(r'[> \t]*(?:-+|=+)[ \t]*', following):
                chunks.append('\n')
        previous = end
    chunks.append(body[previous:])
    visible = set()
    pattern = re.compile(prefix + r'[0-9]+Z')

    class Inspect(Treeprocessor):
        def run(self, root):
            def visit(node, eligible=True):
                if node.tag in ('pre', 'code', 'script', 'style', 'math') or 'arithmatex' in (
                        node.get('class') or '').split():
                    return
                eligible = eligible and node.tag in ('div', 'p', 'li', 'ul', 'ol', 'blockquote')
                if node.tag in ('p', 'li'):
                    content = ''.join(node.itertext()).strip()
                    if any(content.startswith(a) and content.endswith(b) for a, b in
                           (('$$', '$$'), (r'\[', r'\]'))):
                        return
                for value in (node.text, *(child.tail for child in node)):
                    for marker in pattern.findall(value or ''):
                        first = markers[marker]
                        if source and (not eligible or node.tag not in ('p', 'li')):
                            raise ValueError(f'{source}:{first + 1}: unsupported markdown-ld fence container')
                        visible.add(first)
                for child in node:
                    visit(child, eligible)
            visit(root)

    profile = [name for name in extensions if name not in (
        'meta', 'markdown.extensions.meta', 'markdown.extensions.meta:MetaExtension')]
    # Extensions may keep or change their configuration; never share the caller's.
    converter = markdown.Markdown(extensions=profile, extension_configs=deepcopy(configs) if configs else {},
                                  tab_length=tab_length)
    converter.treeprocessors.register(Inspect(converter), 'linked_data_fence_context', -20)
    convert_markdown(converter, ''.join(chunks), source)
    return visible


def install_fence_fallback(converter, source):
    '''Keep ordinary fence contents out of inline and statement parsing.

    Native highlighting and SuperFences run first. CommonMark
    supplies bounded source ranges for remaining examples, including a fence
    opened on a list or quote marker. Stash its escaped code before the block
    parser can split its contents into independent prose paragraphs.
    '''
    from markdown.preprocessors import Preprocessor

    class FencedExamples(Preprocessor):
        def run(self, lines):
            body = '\n'.join(lines)
            if '```' not in body and '~~~' not in body:
                return lines
            from markdown_it import MarkdownIt

            tokens = [token for token in MarkdownIt('commonmark').disable('inline').parse(body)
                      if token.type == 'fence']
            # An HTML block can span blank lines in Python-Markdown. Check the
            # location independently before replacing a fence near raw HTML.
            visible = None
            if tokens and '<' in body:
                offsets = [0, *(m.end() for m in re.finditer('\n', body)), len(body)]
                visible = visible_fences(body, tokens, offsets, (), {}, tab_length=self.md.tab_length)
            result = []
            previous = 0
            for token in tokens:
                first, stop = token.map
                if visible is not None and first not in visible:
                    continue
                # A math extension owns its complete block, including anything
                # inside that happens to resemble Markdown fences.
                if 'arithmatex-block' in self.md.parser.blockprocessors:
                    left, right = first, stop
                    while left and lines[left - 1].strip():
                        left -= 1
                    while right < len(lines) and lines[right].strip():
                        right += 1
                    if self.md.parser.blockprocessors['arithmatex-block'].test(
                            None, '\n'.join(lines[left:right])):
                        continue
                if any(ch in token.content or ch in token.info for ch in ('\x02', '\x03')):
                    raise ValueError(f'{source}: overlapping Markdown fence processors prevent literal rendering')
                info = token.info.split()
                attr = ' class="language-' + escape(info[0], quote=True) + '"' if info else ''
                code = '<pre><code' + attr + '>' + escape(token.content, quote=False) + '</code></pre>'
                prefix = lines[first].split(token.markup, 1)[0]
                result.extend(lines[previous:first])
                result.append(prefix + self.md.htmlStash.store(code))
                previous = stop
            result.extend(lines[previous:])
            return result

    converter.preprocessors.register(FencedExamples(converter), 'linked_data_code_examples', 24)
