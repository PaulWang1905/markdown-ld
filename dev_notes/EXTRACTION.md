# Oxield extraction checkpoint

Historical snapshot: packaging was subsequently committed as `6bb60a9`, and
Oxie cleanup/reset is complete. See [HANDOVER.md](HANDOVER.md) for current status
and next steps; the pending commit/cleanup instructions below are superseded.

Oxield is a standalone package extracted from Oxie. This checkpoint preserves
the implemented behavior and makes it independently installable and testable.
Removing the original copy from Oxie is a separate, subsequent review step.

## Repository and history

- Destination: `../oxield`, alongside `../oxie`.
- Distribution: `oxield`, initial development version `0.1.0a1`.
- Python imports: `oxie_linked_data`, retained to avoid combining the extraction
  with a public API rename.
- Source Oxie HEAD: `1833a633f735536f148da5e85e8e307438f38119`.
- Filtered HEAD: `c0e25ebd469cb80bfb1b1072b64938faf9710797`.
- All 20 linked-data feature commits after `cb83e2a` survive, together with the
  two commits affecting the retained licence. Author and committer identities,
  timestamps, and full messages were compared against the original repository.
- Commit hashes change because the trees and parent history change. Use the
  [commit map](EXTRACTION_COMMIT_MAP.txt) for old references in historical notes.
  Zero mappings denote omitted unrelated commits.
- Oxie's release tags and remote are absent from the new repository. No new
  commit, tag, remote repository, or package publication was created.

The extraction used the locally installed Debian `git-filter-repo` package in a
fresh temporary clone. Its file selection was:

```text
oxie_linked_data/
tests/test_linked_data*.py
dev_notes/LINKED_DATA*.md
LICENSE
```

A subsequent clone with `--no-tags --single-branch` retained the filtered main
history without carrying Oxie's release tags. The extraction never rewrote the
original Oxie repository. Old commits remain historical snapshots; the new
packaging and test decoupling are an uncommitted checkpoint for owner review.

## What changed

The 19 library modules are byte-for-byte identical to Oxie's source. All 20
linked-data test modules were carried over. Ten imports of `oxie.config` now
read the same two constants from `tests/_markdown_profile.py`. That fixture
copies the extension names and settings exactly; test assertions did not change.

All eight `LINKED_DATA*.md` documents were copied without edits, including the
seven documents that were still untracked in Oxie. Their references to Oxie,
old commit hashes, test totals, and temporary logs describe the historical
development context. See the [notes index](README.md). The
[manifest](EXTRACTION_MANIFEST.json) records the source hashes before the ten
test import substitutions; it is not a hash manifest of the final edited tests.

New packaging declares only Markdown and PyYAML as runtime dependencies.
PyMdown and Pygments are test extras for the expanded compatibility profile.
The package has no dependency on Oxie's generator, templates, CLI, Jinja,
Pillow, pandas, or frontmatter. Markdown/YAML adapters retain their existing
lazy imports. No runtime features were added.

The new README includes an executable example. The package also has its own
ignore rules, contributor instructions, source-distribution manifest, and CI
workflow. CI is configured for Python 3.10, 3.11, and 3.12; it has not yet run
on a remote service.

## Verification

Both full test runs used a built wheel in fresh virtual environments where Oxie
was absent. The runner executed outside either repository with Python's isolated
mode, verified that the library loaded from the environment's `site-packages`,
and added only the test directory to its import path. Existing subprocess tests
that deliberately inspect source isolation retained that behavior.

| Check | Result |
| --- | --- |
| Markdown 3.10.3, PyMdown 11.0.1, Pygments 2.20.0, PyYAML 6.0.3 | 714 tests passed; no failures, errors, or skips |
| Markdown 3.6, PyMdown 10.0, Pygments 2.17.0, PyYAML 6.0.3 | 714 tests passed; no failures, errors, or skips |
| Runtime-only wheel environment | Installed only Oxield, Markdown, and PyYAML; example triple, statement analysis, forward label discovery, and ordinary Markdown passed |
| Source integrity | 19 library modules, eight documents, and licence match the originals; only the ten described test imports differ |
| History integrity | All 20 feature commits preserve identities, timestamps, and messages |
| Python syntax | Library and test files parse with Python 3.9 grammar |
| Original repository | HEAD, working-tree status, and recorded file hashes unchanged |

These runtime checks used Python 3.12.14. The older dependency run exercises the
declared Markdown/PyMdown/Pygments floors, but not PyYAML 6.0 specifically.
Python 3.9 syntax checking is not a substitute for execution on Python 3.9.
Dependencies came from existing local caches; the test runs were offline.

Wheel and source-distribution builds passed. The wheel contains only the 19
library modules, distribution metadata, and licence; its dependency metadata
matches the runtime/test split above. The source archive includes the library,
all tests and their fixture, and all design and extraction notes. Archive
contents were compared with the corresponding checkout files. The final library
payload matches the wheel used for the two full test runs. `git diff --check`
also passed.

## Review and next checkpoint

From the new repository, a fresh local development setup is:

```bash
uv venv
uv pip install -e '.[test]'
.venv/bin/python -m unittest discover -s tests -v
git diff --check
git status --short
```

The migration preserves the `oxie_linked_data` import namespace. Until Oxie's
packaging stops shipping its original copy, keep the two distributions in
separate virtual environments to avoid overlapping installed files.

Review and commit this new repository first. Suggested owner commands:

```bash
git add .github .gitignore AGENTS.md MANIFEST.in README.md pyproject.toml tests dev_notes
git commit -m "Package oxield independently of Oxie"
```

Then make a separate cleanup commit in Oxie: remove the duplicated library,
linked-data tests and notes, remove the package entry from its build settings,
and update the generator documentation. Preserve unrelated local edits and run
the generator's tests and packaging checks. Keep Oxie's existing history;
there is no need to revert all 20 commits or reset the generator to an older
revision. An optional Oxie adapter and any public import rename can be reviewed
later as distinct changes.
