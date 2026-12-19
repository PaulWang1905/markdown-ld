# Validate with SHACL

With the `shacl` extra installed, `validate_shacl` checks a set of triples
against SHACL Core shapes written in Turtle. Use it to stop a build when the
facts that authors stated break a rule, such as every cat needing a location.

```python
from markdown_ld.compiler import DocumentInput
from markdown_ld.markdown_output import compile_markdown
from markdown_ld.validation import validate_shacl
from markdown_ld.workspace import load_workspace

workspace = load_workspace('''
version: 1
language: en
prefixes:
  "": "https://example.org/animals#"
  ont: "https://example.org/vocab#"
sentence_triples:
  relations:
    ont:locatedIn: {phrases: [is in]}
''', source='workspace.yaml')
HEADER = 'LinkedData: {version: 1, sentence_triples: {mode: registered_phrases}}'

shapes = '''
@prefix sh: <http://www.w3.org/ns/shacl#> .
<urn:shapes:location> a sh:NodeShape ;
    sh:targetNode <https://example.org/animals#felix> ;
    sh:property [ sh:path <https://example.org/vocab#locatedIn> ; sh:minCount 1 ] .
'''


def check(body):
    batch = compile_markdown([DocumentInput('note.md', body, HEADER)], workspace=workspace)
    return validate_shacl((item.triple for item in batch.assertions), shapes, source='shapes.ttl')


assert check(':felix is in :garden.').conforms
report = check('We have not seen :felix today.')
assert not report.conforms
assert 'ValidationReport' in report.turtle
```

The returned `ShaclReport` has three fields:

- `conforms`: whether every constraint holds.
- `turtle`: the SHACL validation report as sorted N-Triples, identical across
  runs, so you can store or compare it.
- `text`: pySHACL's summary for people. The order of its results can vary
  between runs.

## What the validator accepts

The shapes are a Turtle string, never a file path or URL, and validation runs
offline. Pass `base_iri` when the shapes use relative IRIs, and `source` to
name the shapes in error messages.

Only SHACL Core is supported. Shapes that import other graphs or run code
(`owl:imports`, SPARQL constraints, SHACL-JS, custom targets and rules) are
refused before validation, and so are malformed shapes, both with a
`ValueError`. pySHACL also writes the details of malformed shapes to stderr.
To silence it, set `logging.getLogger('pyshacl-validate').disabled = True`.

[W3C SHACL Core components](https://www.w3.org/TR/shacl/#core-components)
