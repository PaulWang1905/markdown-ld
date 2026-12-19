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

```markdown-ld
:felix a ont:Cat ;
       rdfs:label "Felix"@en ;
       ont:locatedIn :garden .
:garden a ont:Place .
```
