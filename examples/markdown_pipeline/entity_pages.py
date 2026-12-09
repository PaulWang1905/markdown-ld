'''Example host view of a compiled batch, published beside the article directory.'''
import posixpath
from collections import defaultdict
from hashlib import sha256
from html import escape
from pathlib import PurePosixPath
from urllib.parse import quote, urlsplit, urlunsplit

from oxie_linked_data.markdown_output import Backlink
from oxie_linked_data.serialization import serialize_turtle


def entity_pages(batch, page_directory, *, language=None, titles=None):
    '''Return HTML files under linked-data/entities for an explicitly routed batch.'''
    base = urlsplit(page_directory.rstrip('/') + '/')
    directory = posixpath.join(posixpath.dirname(base.path.rstrip('/')) or '/', 'linked-data/entities')
    mentions = defaultdict(list)
    statements = defaultdict(list)
    titles = titles or {}

    def link(href, wording):
        return f'<a href="{escape(href, quote=True)}">{escape(wording)}</a>'

    def article(href, document, occurrence):
        url = urlsplit(href)
        if (url.scheme, url.netloc) != (base.scheme, base.netloc) or not url.path.startswith(base.path):
            raise ValueError(f'published page outside the supplied article directory: {href}')
        path = posixpath.relpath(url.path, directory)
        title = titles.get(document.source) or PurePosixPath(document.source).stem
        return link(urlunsplit(('', '', path, url.query, url.fragment)), f'{title} ({occurrence})')

    for document in batch.documents:
        if document.analysis.metadata is None:
            continue
        public = document.original.canonical_iri
        if public is None:
            raise ValueError(f'{document.source}: entity pages require a canonical article IRI')
        for mention in document.mentions:
            if mention.role == 'entity':
                href = Backlink(document, mention).href
                wording = document.original.body[mention.start:mention.end]
                entry = article(href, document, f'mention {mention.mention.ordinal}')
                mentions[mention.mention.iri].append(f'{entry} <code>{escape(wording)}</code>')
        for row in document.assertion_sources:
            triple = row.occurrence.triple
            anchor = row.authored_anchor or row.anchor
            href = public.partition('#')[0] + ('#' + quote(anchor, safe='-._~:') if anchor else '')
            entry = article(href, document, f'line {row.line}')
            fact = escape(serialize_turtle((triple,)).rstrip())
            for iri in dict.fromkeys((triple.subject, triple.object)):
                if isinstance(iri, str):
                    statements[iri].append(f'<code>{fact}</code> {entry}')

    def listing(items):
        return '<ul>\n' + ''.join(f'<li>{item}</li>\n' for item in items) + '</ul>\n'

    def page(title, content):
        heading = escape(title)
        return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                f'<title>{heading}</title></head><body><main><h1>{heading}</h1>\n'
                f'{content}</main></body></html>\n')

    prefix = 'linked-data/entities/'
    payloads = {}
    catalogue = []
    entities = set(mentions) | set(statements)
    labels = {iri: batch.catalog.resolve(iri, iri, language).text for iri in entities}
    for iri in sorted(entities, key=lambda value: (labels[value].casefold(), value)):
        filename = sha256(iri.encode('utf-8')).hexdigest() + '.html'
        catalogue.append(link(filename, labels[iri]) + f' <code>{escape(iri)}</code>')
        sections = [link('index.html', 'Entity catalogue'), f'<p><code>{escape(iri)}</code></p>']
        if iri in mentions:
            sections.extend(('<h2>Mentioned in</h2>', listing(mentions[iri])))
        if iri in statements:
            sections.extend(('<h2>Statements</h2>', listing(statements[iri])))
        payloads[prefix + filename] = page(labels[iri], '\n'.join(sections))
    payloads[prefix + 'index.html'] = page('Entity catalogue', listing(catalogue))
    return payloads
