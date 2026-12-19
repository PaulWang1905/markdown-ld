'''Execute the public guide against the installed package and its selected extras.'''
import re
from importlib.util import find_spec
from pathlib import Path

import markdown_ld


if __name__ == '__main__':
    assert 'site-packages' in Path(markdown_ld.__file__).parts
    readme = (Path(__file__).resolve().parents[1] / 'README.md').read_text(encoding='utf-8')
    snippets = re.findall(r'^```python\n(.*?)^```$', readme, re.MULTILINE | re.DOTALL)
    assert snippets, 'expected runnable README examples'
    scope = {}
    for snippet in snippets:
        requirements = (('```markdown-ld', 'pyoxigraph', 'rdf'), ("profile='portable-markdown-v2'", 'pymdownx', 'markdown'),
                        ('from markdown_ld.validation import', 'pyshacl', 'shacl'))
        missing = next((extra for marker, module, extra in requirements
                        if marker in snippet and find_spec(module) is None), None)
        try:
            exec(compile(snippet, 'README.md', 'exec'), scope)
        except ValueError as error:
            if missing is None or f'markdown-ld[{missing}]' not in str(error):
                raise
        else:
            assert missing is None, f'expected a missing {missing} extra diagnostic'
