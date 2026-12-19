'''Run the documentation's examples so the published guide stays executable.

Each page under docs/ runs in its own temporary directory and namespace. A code
block with ``title="path"`` is written to that relative path first, so an
example can read the files the page shows. ``python`` blocks without a title
then run in page order. Pages that need an optional extra are skipped when it is
not installed. The source distribution leaves docs/ out, so nothing runs there.
'''
import os
import re
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path


DOCS = Path(__file__).resolve().parents[1] / 'docs'
_OPENING = re.compile(r'(?P<fence>`{3,}|~{3,})(?P<info>[^`\n]*)$')
_TITLE = re.compile(r'title="(?P<title>[^"]+)"')
# Text that marks a page as needing an optional extra, and the module it needs.
_EXTRAS = (('```markdown-ld', 'pyoxigraph'), ('markdown_ld.validation', 'pyshacl'),
           ("profile='portable-markdown-v2'", 'pymdownx'))


def code_blocks(text):
    '''Yield (language, title, content) for top-level fenced blocks, in order.'''
    lines = text.split('\n')
    index = 0
    while index < len(lines):
        opening = _OPENING.match(lines[index])
        index += 1
        if opening is None:
            continue
        fence = opening['fence']
        closing = re.compile(re.escape(fence[0]) + '{' + str(len(fence)) + r',}\s*$')
        body = []
        while index < len(lines) and not closing.match(lines[index]):
            body.append(lines[index])
            index += 1
        index += 1
        info = opening['info'].strip()
        title = _TITLE.search(info)
        yield info.split()[0] if info else '', title['title'] if title else None, '\n'.join(body) + '\n'


class TestDocumentationExamples(unittest.TestCase):
    def test_every_page_runs(self):
        pages = sorted(DOCS.rglob('*.md')) if DOCS.is_dir() else []
        if not pages:
            self.skipTest('docs/ is not part of this distribution')
        executed = 0
        for page in pages:
            text = page.read_text(encoding='utf-8')
            blocks = list(code_blocks(text))
            if not any(language == 'python' and title is None for language, title, _ in blocks):
                continue
            with self.subTest(page=str(page.relative_to(DOCS))):
                missing = [module for marker, module in _EXTRAS if marker in text and find_spec(module) is None]
                if missing:
                    self.skipTest(f'{page.name} needs {", ".join(missing)}')
                self.run_page(page, blocks)
                executed += 1
        self.assertGreater(executed, 0)

    def test_configuration_reference_lists_every_relation_phrase(self):
        page = DOCS / 'reference' / 'configuration.md'
        if not page.is_file():
            self.skipTest('docs/ is not part of this distribution')
        from markdown_ld.relations import _ENGLISH_FRAMES

        section = page.read_text(encoding='utf-8').split('### Relation phrases', 1)[1].split('\n## ', 1)[0]
        self.assertEqual(set(re.findall(r'`([a-z -]+)`', section)), set(_ENGLISH_FRAMES))

    def run_page(self, page, blocks):
        previous = os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                for _, title, content in blocks:
                    if title is not None:
                        path = Path(directory, title)
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text(content, encoding='utf-8')
                scope = {'__name__': '__docs__'}
                for number, (language, title, content) in enumerate(blocks, 1):
                    if language == 'python' and title is None:
                        exec(compile(content, f'{page.relative_to(DOCS)} block {number}', 'exec'), scope)
            finally:
                os.chdir(previous)
