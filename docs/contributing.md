# Work on these docs

The documentation lives in the repository next to the code and goes through the
same review and checks. Pages are Markdown files in `docs/`, the site is built
with [Zensical](https://zensical.org), and the API reference is generated from
docstrings by [mkdocstrings](https://mkdocstrings.github.io/).

| Path | Contents |
| --- | --- |
| `docs/` | One Markdown file per page |
| `zensical.toml` | Site name, navigation, theme and Markdown extensions |
| `tests/test_docs_examples.py` | Runs every Python example in the docs |
| `.github/workflows/docs.yml` | Builds every change and publishes `main` to GitHub Pages |

## Preview while you write

The documentation tools need Python 3.11 or newer and live in their own
dependency group, separate from the library's requirements:

```bash
uv sync --group docs
.venv/bin/zensical serve
```

Open <http://localhost:8000>. The page reloads when you save a file in
`docs/`. To add a page, create the file and add it to `nav` in
`zensical.toml`.

## Check a change

Run the same two checks as CI before you commit:

```bash
.venv/bin/zensical build --strict --clean
.venv/bin/python -m unittest tests.test_docs_examples -v
```

The strict build fails on broken internal links, missing pages and API
reference errors. The example test runs every page's Python examples, so a
guide can never document behaviour that the code no longer has.

## Write runnable examples

The test treats each page as one script:

- A `python` code block runs, in page order, in a namespace shared with the
  page's other blocks.
- A code block with a `title`, such as
  ```` ```markdown title="notes/cats.md" ````, is written to that path in a
  temporary folder before the page runs. Use it for note files, workspaces
  and shapes that the Python examples read.
- Blocks in any other language, such as `bash` or untitled `yaml`, are shown
  but never run.
- A page that needs an optional extra is skipped when the extra is missing.
  The test detects this from a `markdown-ld` block, an import of
  `markdown_ld.validation` or the `portable-markdown-v2` profile.

End examples with `assert` statements that show the result, rather than
`print` output that nobody checks.

## Write for readers

- Lead each page with what the reader can do after reading it.
- Show the author's file before the code that compiles it.
- Name things the way the API does, and link to the
  [configuration](reference/configuration.md) and [API](reference/api.md)
  reference rather than repeating them.

## Publish

On every push to `main`, the docs workflow builds the site and deploys it to
GitHub Pages. Before the first deployment, open the repository settings, go to
*Pages*, and set the source to *GitHub Actions*. Pull requests run the strict
build without deploying.
