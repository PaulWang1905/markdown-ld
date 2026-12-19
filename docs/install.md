# Install

Markdown-LD is published on PyPI as
[`markdown-ld`](https://pypi.org/project/markdown-ld/). You import it as
`markdown_ld`.

## Requirements

- Python 3.9 or newer, on any operating system.
- The core library depends on Python-Markdown, PyYAML and markdown-it-py,
  which pip installs automatically.

## Install with pip

Create a virtual environment for your project, then install into it:

=== "Linux and macOS"

    ```bash
    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install markdown-ld
    ```

=== "Windows"

    ```powershell
    py -m venv .venv
    .venv\Scripts\activate
    python -m pip install markdown-ld
    ```

## Install with uv

In a project managed by [uv](https://docs.astral.sh/uv/), add it as a
dependency:

```bash
uv add markdown-ld
```

To install into an existing environment instead, use
`uv pip install markdown-ld`.

## Optional extras

The core library compiles Markdown, renders HTML and writes Turtle and JSON-LD.
Three extras add features that need larger dependencies:

| Extra | Installs | Adds |
| --- | --- | --- |
| `rdf` | PyOxigraph | Turtle written in `markdown-ld` fences |
| `markdown` | PyMdown Extensions | The `portable-markdown-v2` output profile: strikethrough, math, footnotes and more |
| `shacl` | pySHACL, RDFLib and PyOxigraph | Graph validation with `validate_shacl` |

Name the extras in square brackets. The quotes stop shells such as zsh from
reading the brackets as a file pattern:

```bash
python -m pip install 'markdown-ld[rdf]'
python -m pip install 'markdown-ld[rdf,markdown,shacl]'   # everything
uv add 'markdown-ld[rdf,markdown,shacl]'
```

You can add an extra later. If a document uses a feature whose extra is
missing, the compiler stops with an error that names the extra, for example
`a markdown-ld fence requires the markdown-ld[rdf] extra`.

## Check the installation

Print the installed version, and see which extras are available:

```bash
python -c "from importlib.metadata import version; print(version('markdown-ld'))"
python -c "from importlib.util import find_spec as f; print({e: bool(f(m)) for e, m in [('rdf', 'pyoxigraph'), ('markdown', 'pymdownx'), ('shacl', 'pyshacl')]})"
```

Then compile a one-line document. It needs no workspace and no extras:

```python
from markdown_ld.compiler import DocumentInput
from markdown_ld.markdown_output import compile_markdown

note = DocumentInput('hello.md', 'Hello, [world](https://example.org/world){.entity}.', 'LinkedData: {version: 1}')
result = compile_markdown([note]).documents[0]

assert result.markdown == 'Hello, [world](<https://example.org/world>).'
assert result.mentions[0].mention.iri == 'https://example.org/world'
```

If those lines run without an error, Markdown-LD is ready. Continue with
[Get started](getting-started.md).

## Pre-releases and pinning

Version 0.1.0a1 is an alpha, and the API may change between pre-1.0 releases.
While only pre-releases exist, `pip install markdown-ld` installs the newest
one. Once a stable version is published, pip installs that instead; add
`--pre` to choose a newer pre-release.

Pin the exact version in applications so an update never changes your output
unexpectedly:

```text title="requirements.txt"
markdown-ld[rdf]==0.1.0a1
```

Read the [changelog](changelog.md) before you raise a pin.

## Upgrade and uninstall

```bash
python -m pip install --upgrade markdown-ld
python -m pip uninstall markdown-ld
```

Uninstalling removes Markdown-LD only. Dependencies installed with it, such as
the extras' packages, stay until you remove them or delete the virtual
environment.

## Troubleshooting

`requires a different Python`
:   Your Python is older than 3.9. Check it with `python --version`, and create
    the virtual environment with a newer interpreter.

`No matching distribution found for markdown-ld`
:   Check the spelling: the name on PyPI is `markdown-ld`, with a hyphen. Also
    check that pip can reach PyPI; behind a proxy, pass `--proxy` or set
    `HTTPS_PROXY`.

`ModuleNotFoundError: No module named 'markdown_ld'`
:   The package is installed in a different environment from the Python that
    runs your code. Activate the virtual environment, or run
    `python -m pip install markdown-ld` with the same `python` you use to run
    your program.

An error that names `markdown-ld[rdf]`, `[markdown]` or `[shacl]`
:   Install that [extra](#optional-extras).

To work on Markdown-LD itself, install from a source checkout instead; see
[Work on these docs](contributing.md) and the project README.
