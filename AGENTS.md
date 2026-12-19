# Working on markdown-ld

This is a standalone Markdown/linked-data library extracted from Oxie. Keep
site-generator concepts, templates, CLI scaffolding, and file discovery outside
the core package. The distribution is `markdown-ld` and the import package is
`markdown_ld`. Before the first release they were `oxield` and `oxie_linked_data`;
historical notes keep the old names.

- The owner stages and commits. Do not run `git commit`, `git push`, or `git tag`.
- Work in small, reviewable checkpoints, with relevant tests and updated notes.
- Preserve authored source and explicit roles. Never infer predicates from labels
  or feed generated display text into semantic analysis.
- Keep tests offline. The expanded Markdown profile is a test fixture in
  `tests/_markdown_profile.py`, not a dependency on Oxie's configuration module.
- Use the standard library for core models; keep Markdown/YAML imports at adapter
  boundaries. Preserve compatibility with the declared Python requirement.
- Keep single-quoted triple docstrings and the surrounding `typing` conventions.
- Run `.venv/bin/python -m unittest discover -s tests -v` for full verification.
- Historical `LINKED_DATA*.md` files preserve the original Oxie planning context.
  Read `dev_notes/EXTRACTION.md` before applying old integration directions.
