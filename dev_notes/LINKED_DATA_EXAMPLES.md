# Linked data authoring examples

Draft examples for the [linked data proposal](LINKED_DATA.md), 2026-11-16.
The semantic syntax is proposed and is not implemented in oxie 0.5.0.
The vocabulary at `example.org/vocab#` is fictional and illustrates author
choices; it is not a published ontology.
Read the [authoring guidelines](LINKED_DATA_GUIDELINES.md) for bare references,
labels defined before or after use, and readable output requirements.

## One document from prose to graph

Assume this document is published at
`https://example.org/post/garden.html`. The entity identifiers use a separate
catalogue at `https://example.org/entities.html`; that catalogue and its
anchors must be published separately until catalogue generation is available.

````markdown
---
Title: A cat in the garden
Authors: Example Author
Date: 2026-11-16
Category: Notes
Summary: An observation about Felix.
Tags: [cats, garden]
LinkedData:
  version: 1
  language: en
  prefixes:
    "": "https://example.org/entities.html#"
    ont: "https://example.org/vocab#"
    schema: "https://schema.org/"
    rdfs: "http://www.w3.org/2000/01/rdf-schema#"
---

There is a [cat](:felix) in the [garden](:garden).

```oxie-rdf
:felix a ont:Cat ;
       rdfs:label "Felix"@en ;
       ont:locatedIn :garden .
:garden a ont:Place .
```
````

The prose should render as ordinary linked words. Attribute ordering and
styling are illustrative, not an exact HTML serialization contract:

```html
<p>There is a <a class="entity" href="https://example.org/entities.html#felix">cat</a>
in the <a class="entity" href="https://example.org/entities.html#garden">garden</a>.</p>
```

The reader sees the authored prose; the data block need not be displayed.
An optional statement inspector could show this table:

| Subject | Predicate | Object |
|---|---|---|
| Felix | type | Cat |
| Felix | label | Felix, language en |
| Felix | locatedIn | garden |
| garden | type | Place |

Labels in that table are presentation choices, falling back to compact names
or full IRIs. They do not create extra graph statements.

### Bare references and forward labels

Given the shared workspace's `Felix` and `the garden` labels, authors can write:

```markdown
:felix is in :garden.
```

The visible text is “Felix is in the garden.” If no Felix label or bound title
exists anywhere in the included inputs, it is “:felix is in the garden.”
The entity identity and registered location predicate remain the same.
In `registered_phrases` mode this yields the location assertion plus two
mentions; without sentence mode it yields only those mentions.

If the only label source is `[Felix](:felix)` later in another included,
opted-in document, earlier bare references also use `Felix`. If both `Felix`
and `the cat` are eligible fallback labels and neither a preferred label nor
a bound title disambiguates them, retain `:felix` with a diagnostic. Explicit
`[the cat](:felix)` always retains its own wording. See
[label resolution](LINKED_DATA_WORKSPACE.md#shared-label-resolution).

### Expected Turtle

The two prose references create two mention triples. The block contributes
four assertions. This six-triple graph excludes unrelated SEO metadata:

```turtle
@prefix : <https://example.org/entities.html#> .
@prefix ont: <https://example.org/vocab#> .
@prefix schema: <https://schema.org/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

<https://example.org/post/garden.html>
    schema:mentions :felix, :garden .

:felix a ont:Cat ;
       rdfs:label "Felix"@en ;
       ont:locatedIn :garden .

:garden a ont:Place .
```

### Expected JSON-LD

This represents the same six triples. All entity identifiers are explicit;
the label has a language tag. No remote JSON-LD context is needed.

```json
{
  "@context": {
    "ont": "https://example.org/vocab#",
    "schema": "https://schema.org/",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#"
  },
  "@graph": [
    {
      "@id": "https://example.org/post/garden.html",
      "schema:mentions": [
        {"@id": "https://example.org/entities.html#felix"},
        {"@id": "https://example.org/entities.html#garden"}
      ]
    },
    {
      "@id": "https://example.org/entities.html#felix",
      "@type": "ont:Cat",
      "rdfs:label": {"@value": "Felix", "@language": "en"},
      "ont:locatedIn": {"@id": "https://example.org/entities.html#garden"}
    },
    {
      "@id": "https://example.org/entities.html#garden",
      "@type": "ont:Place"
    }
  ]
}
```

## References and ordinary links

Assume the prefix map from the complete document above and an opted-in
document unless stated otherwise.

| Source | Expected interpretation |
|---|---|
| `[cat](:felix)` | Mention Felix |
| `[black cat](:felix)` | Same entity, different occurrence label |
| `[cat](:black\_cat)` | Resolve `:black_cat` after Markdown unescaping |
| `[cat](ont:Cat)` | Mention the vocabulary's class; do not create a cat individual |
| `[cat](:cat)` | Mention the distinct resource `entities.html#cat`; do not treat it as Felix |
| `[cat](https://example.org/entities.html#felix){.entity}` | Explicit full-IRI mention |
| `[cat](https://example.org/entities.html#felix)` | Ordinary link with no automatic mention |
| `[source](/page/source.html)` | Ordinary relative link |
| `[email](mailto:author@example.org)` | Ordinary email link |
| `[item](zotero:item-123){.ordinary}` | Ordinary custom-scheme link without a semantic diagnostic |
| `[section](#part:name)` | Ordinary fragment link; the colon is not a namespace separator |
| `[cat](ontt:Cat)` | Ordinary link plus unknown-prefix-or-scheme diagnostic |
| `[cat](ontt:Cat){.entity}` | Error for undefined `ontt` |
| `[cat](:felix){.entity .ordinary}` | Error for conflicting intent markers |
| `[cat](:felix){href="https://elsewhere.example/"}` | Error for overriding a semantic destination |
| `[![cat](cat.png)](:felix)` | One mention from the surrounding link, using the image alt text |
| `![cat](:felix)` | An image, not a mention; namespace expansion does not apply |
| `[cat](:felix)` without a default prefix | Error in an opted-in document |
| `[cat](:felix)` without `LinkedData` | Existing Markdown link behavior |
| `cat(:felix)` | Plain text, no mention |
| `:cat:` | Emoji, no mention |

Reference-style links can keep repeated prose shorter:

```markdown
The [cat][felix] returned. Later, the [same animal][felix] slept.

[felix]: :felix
```

This has two occurrence records but only one document-to-Felix mention triple.
To copy the document into a renderer without Oxie, change the definition to
a full URL in an exported copy. If explicit `{.entity}` markers are present,
remove them in that copy as well; core CommonMark otherwise displays them.

Metadata errors must also be explicit:

| Metadata | Expected interpretation |
|---|---|
| `version: true` | Error; a Boolean is not the integer format version |
| A prefix named `_ont` | Error under the documented Turtle-compatible prefix profile |
| An unquoted YAML prefix key `on` | Error if loaded as a Boolean; quote it as `"on"` |
| Two definitions of `ont` in the same mapping | Error before either duplicate can be discarded |

If the author binds `schema` to a different namespace, explicitly authored
`schema:someTerm` uses that binding. Generated mention triples still use
`https://schema.org/mentions`.

## Code examples and negated prose

These are examples, not semantic input:

````markdown
The syntax `[cat](:felix)` identifies a resource.

```turtle
:felix ont:locatedIn :garden .
```
````

Neither the inline code nor the ordinary Turtle fence creates a mention or
assertion. An `oxie-rdf` fence inside a blockquote still explicitly asserts
data in an opted-in document; use `turtle` to show quoted source data.
A literal bracket sequence can also be escaped:

```markdown
Write \[cat](:felix) to show the syntax literally.
```

This prose only mentions its two entities:

```markdown
The [cat](:felix) is **not** in the [garden](:garden).
```

It does not assert a positive or negative location relationship. A separately
authored positive `oxie-rdf` statement would still be positive even if nearby
prose says otherwise. Oxie cannot validate agreement between arbitrary prose
and formal assertions without a separate interpretation feature.

## Literals and block scope

This standalone Turtle example illustrates additional term types:

```turtle
@prefix : <https://example.org/entities.html#> .
@prefix ont: <https://example.org/vocab#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

:felix rdfs:label "Felix"@en, "菲利克斯"@zh ;
       ont:ageYears 4 ;
       ont:observedOn "2026-11-16"^^xsd:date .
```

The unquoted number is a numeric literal. A quoted `":garden"` would be a
string; `:garden` is an entity identifier. Do not coerce strings to resources
because their contents happen to include a colon.

If two separate `oxie-rdf` fences both use `_:observation`, the blank-node
labels identify separate nodes because each fence is parsed independently.
Use a shared IRI such as `:observation-1` when identity across fences matters.
Each fence starts with the document's prefixes; a block-local redefinition
does not leak into the next block or into prose.

If an identical triple is authored twice, the RDF graph contains one triple,
but its two source occurrences must remain available. Parsing directly into
a graph and then enumerating that graph loses the duplication; capture the
parser's triple emissions before graph insertion.

Similarly, do not canonicalize two independent blank-node graphs separately
and then merge their labels. Identical canonical labels can refer to distinct
nodes from those independent scopes. Assemble with disjoint nodes before
canonicalization and keep graph membership intact when exporting a dataset.

## Dataset provenance

A dataset can keep the mentions and assertions in separate named graphs,
with explicit provenance in its default graph. This is a future aggregate
export example, rather than the flat per-document export above.

```trig
@prefix : <https://example.org/entities.html#> .
@prefix ont: <https://example.org/vocab#> .
@prefix schema: <https://schema.org/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix prov: <http://www.w3.org/ns/prov#> .

<https://example.org/post/garden.html#mentions> {
    <https://example.org/post/garden.html>
        schema:mentions :felix, :garden .
}

<https://example.org/post/garden.html#assertions> {
    :felix a ont:Cat ;
           rdfs:label "Felix"@en ;
           ont:locatedIn :garden .
    :garden a ont:Place .
}

<https://example.org/post/garden.html#mentions>
    a prov:Entity ;
    prov:wasDerivedFrom <https://example.org/post/garden.html> .

<https://example.org/post/garden.html#assertions>
    a prov:Entity ;
    prov:wasDerivedFrom <https://example.org/post/garden.html> .
```

This preserves the six content triples and adds four provenance triples.
Consumers that take only a union of all content graphs lose which document
contributed a fact. A graph's name is an identifier, not by itself an assertion
about its author or truth. See
[RDF datasets](https://www.w3.org/TR/rdf11-concepts/#section-dataset).

## Reported claims

To describe a reported claim without asserting the location triple, use a
statement resource. This is an illustrative RDF 1.1 representation for later
claim authoring; it does not add a second inline syntax now.

```turtle
@prefix : <https://example.org/entities.html#> .
@prefix claim: <https://example.org/claims.html#> .
@prefix ont: <https://example.org/vocab#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix prov: <http://www.w3.org/ns/prov#> .

claim:observation-1 a rdf:Statement ;
    rdf:subject :felix ;
    rdf:predicate ont:locatedIn ;
    rdf:object :garden ;
    prov:wasAttributedTo :witness ;
    prov:wasDerivedFrom <https://example.org/sources/witness-note.html> .
```

This graph has six triples describing and attributing the statement. It does
not contain or entail `:felix ont:locatedIn :garden .` merely by reification.
If the author also endorses that fact, add it explicitly. This distinction
follows [RDF reification semantics](https://www.w3.org/TR/rdf11-mt/#reification).
The exact words of the witness's sentence would need their own text or span
annotation; these triples describe the claim's referents.

## Sentence assertions

The planned explicit sentence form uses RDFa attributes:

```markdown
[Felix is in the garden.]{about=":felix" property="ont:locatedIn" resource=":garden"}
```

Its proposed resolved HTML is:

```html
<span about="https://example.org/entities.html#felix"
      property="https://example.org/vocab#locatedIn"
      resource="https://example.org/entities.html#garden">Felix is in the garden.</span>
```

The resulting assertion is the same location triple as in the data block.
This syntax needs span parsing and semantic processing beyond today's Oxie.
It should have the same assertion model and provenance records as a block,
not a separate interpretation of the RDF terms.

The second sentence form marks the predicate within a complete
subject-relation-object sentence:

```markdown
[Felix](:felix) [is in](ont:locatedIn){.predicate} [the garden](:garden).
```

With the English sentence profile enabled (`marked` or `registered_phrases`)
and `is in` registered for
`ont:locatedIn`, this produces the same location assertion. The first link
is the subject, the marked middle link is the predicate, and the last link
is the object. The links also retain the two subject/object mention records;
the predicate marker does not add a property mention automatically.

The third option uses a shared phrase mapping to reduce typing:

```markdown
[Felix](:felix) is in [the garden](:garden).
:felix is in :garden.
```

With the [workspace example](LINKED_DATA_WORKSPACE.md#a-small-file-backed-workspace)
configured, the document needs only this linked-data section alongside its
normal title and other metadata:

```yaml
LinkedData:
  version: 1
  sentence_triples:
    mode: registered_phrases
```

The shared rule maps `is in` to `ont:locatedIn`; the workspace also supplies
prefixes and `language: en`. The sentence produces the same location triple
and two entity mentions as the marked form. The resulting RDFa could be:

```html
<span about="https://example.org/entities.html#felix"
      property="https://example.org/vocab#locatedIn"
      resource="https://example.org/entities.html#garden"><a href="https://example.org/entities.html#felix">Felix</a> is in <a href="https://example.org/entities.html#garden">the garden</a>.</span>
```

Compare the cases:

| Sentence form | Location assertion |
|---|---|
| `There is a [cat](:felix) in the [garden](:garden).` | None; no predicate is supplied |
| `[Felix](:felix) [is in](ont:locatedIn) [the garden](:garden).` | None; three ordinary links have no assigned statement roles |
| `[Felix](:felix) [is in](ont:locatedIn){.predicate} [the garden](:garden).` | One, after the entire sentence passes the controlled profile |
| `[Felix is in the garden.]{about=":felix" property="ont:locatedIn" resource=":garden"}` | One, explicitly declared by the sentence attributes |
| `[Felix](:felix) is in [the garden](:garden).` in `registered_phrases` mode | One, only with a unique registered mapping and a complete matching sentence |
| `:felix is in :garden.` in the same mode | Same assertion; shared labels affect display, not identity or predicate |
| The same two-link sentence with only `LinkedData.version: 1` | None; entity-reference activation does not enable automatic sentences |
| The same two-link sentence with `is in` mapped to two properties | Ambiguity error in phrase mode; no guessed assertion |

An explicit span covering `Felix is in the garden. He sleeps.` must fail
the one-sentence rule. A marked automatic sentence containing `might be in`,
`is not in`, or an extra `today` must fail the initial affirmative template.
It must not silently drop those words and emit an unqualified location fact.
An unmarked third-option sentence with the same unsupported wording contributes
mentions only, with a diagnostic explaining why extraction did not occur.
An unmarked three-link sentence still does not match option 3: its relation
slot must be plain text, not an unassigned third reference.

See the [sentence extraction design](LINKED_DATA_SENTENCES.md) for the metadata,
full grammar, boundary handling, RDFa terminology, and remaining prototype work.

An occurrence annotation could additionally associate an entity with an exact
quote, surrounding text, and an authored HTML anchor. That is distinct from
using the entire sentence as an assertion. For example, selecting just `cat`
in `There is a cat in the garden.` can identify Felix without making any
claim about location. See the
[Web Annotation text quote selector](https://www.w3.org/TR/annotation-model/#text-quote-selector).
