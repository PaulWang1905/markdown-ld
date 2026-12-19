# Supported syntax and limits

Markdown-LD supports a deliberately narrow set of forms. Anything outside them
is either left as plain text with a diagnostic or refused with an error. This
page lists the exact boundaries.

## Sentences that state facts

- A sentence states a fact only in the `registered_phrases` or `marked` mode,
  in a paragraph or list item, as a complete *subject phrase object.* with
  semantic references for the subject and object. The phrase must be
  [registered](configuration.md#relation-phrases) for a property.
- The final ASCII period must follow the object reference immediately and be
  followed by whitespace or the end of the paragraph. Every sentence keeps its
  whole text: `:felix is in :garden today.` is refused, not shortened.
- Ordinary sentences may share a paragraph with facts. A period after a word,
  followed by whitespace, ends a sentence. A period after a single letter or a
  common abbreviation such as `Dr.`, `Mr.`, `No.` or `etc.` does not, so
  `Mr. :felix is in :garden.` states nothing.
  - A capitalised word matches the abbreviation list in any case (`Cf.`,
    `Ibid.`).
  - An all-capital word must be a personal title or rank (`MR.`, `SGT.`), so
    `CA.` and `NO.` end sentences.
  - An all-lowercase word must be a listed lowercase form, so `no.` and `sat.`
    end sentences. `al` counts only in `et al.`.
- A neighbouring sentence is never read as a qualifier:
  `:felix is in :garden. Allegedly.` still states the location. Write doubted
  or negated relationships as ordinary prose.
- Prose may use commas, semicolons, colons, dashes and apostrophes inside
  words. Questions, exclamations, ellipses, quotes and brackets make a
  paragraph unsupported.
- Sentences inside block quotes never state facts. Annotated whole sentences
  are the exception, because their attributes are explicit.
- Unsupported sentences become diagnostics. In a paragraph with a
  `{.predicate}` marker they are errors.
- Neither mode interprets open-ended English or infers a missing relation.

## Annotated whole sentences

- The document language must be `en`, and the bracketed text must be one
  complete declarative clause ending in a period.
- The attributes must give exactly one each of `about`, `property` and
  `resource`. Nested annotations, missing roles, fragments and several
  sentences are errors.
- Negation words in the wording produce an `rdfa_wording` diagnostic but do
  not change the fact.

## Terms and literals

- Subjects and objects in sentences are HTTP(S) IRIs.
- Turtle blocks accept any absolute RDF IRI scheme, language-tagged and typed
  literals, and blank nodes. Literal objects in prose sentences are not
  supported.
- RDF 1.2 terms, RDF/XML and quoted triples are not supported.

## Portable Markdown

Under `portable-markdown-v1`, an active document is refused with
`MarkdownOutputError` if it contains:

- raw HTML
- reference definitions that are spread over several lines, missing or
  duplicated, or that share a paragraph with prose
- math delimiters, strikethrough or triple emphasis
- free-standing attribute lists or `class=` link attributes
- other bracket forms, or unescaped `<`, `$` or braces in prose
- YAML headers with a flow-style root, anchors or aliases

`portable-markdown-v2` adds list continuations, triple emphasis,
strikethrough, math, footnotes placed after the main text, multiline reference
titles and lowercase `class=` roles. Under both profiles:

- A footnote defined inside another footnote's text raises
  `MarkdownFootnoteError`, because Python-Markdown cannot render it.
- Removing a `markdown-ld` block must leave the surrounding lists, quotes and
  paragraphs as CommonMark reads them. When it would merge or move them, the
  compiler stops and names the block. When a block opens a list item, the
  item's next line moves onto the marker line. If that line is indented
  further or is a rule, restructure the item.

Documents without `LinkedData` are never refused.

## HTML rendering

- `render_statements` renders one document. Pass a catalogue from
  `prepare_catalog` for names declared elsewhere.
- Raw HTML blocks are left as written. A paragraph, list item, table cell or
  heading with inline raw HTML states no facts and keeps its bare references
  as written, with a `raw_html` diagnostic. A marked predicate or an RDFa
  sentence there is an error.
- Pass `tab_length` when your converter does not use Python-Markdown's
  default of 4, so nested lists are read the way they render.
