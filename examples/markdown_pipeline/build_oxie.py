'''Build a regular Oxie site from prepared Markdown, routing its sibling links.'''
import argparse
import json
import posixpath
import shutil
from pathlib import Path
from urllib.parse import quote, urlsplit

from markdown.extensions import Extension
from markdown.treeprocessors import Treeprocessor


class PublishedLinks(Extension):
    '''Resolve links to the host's included sibling pages during HTML rendering.'''

    def __init__(self, routes):
        super().__init__()
        self.routes = dict(routes)

    def extendMarkdown(self, md):
        routes = self.routes

        class RouteLinks(Treeprocessor):
            def run(self, root):
                for link in root.iter('a'):
                    href = link.get('href', '')
                    path, hash_mark, fragment = href.partition('#')
                    path, question, query = path.partition('?')
                    target = routes.get(path.removeprefix('./'))
                    if target is not None:
                        link.set('href', target + question + query + hash_mark + fragment)

        md.treeprocessors.register(RouteLinks(md), 'published_sibling_pages', -5)


def build_site(destination, inputs, *, linked_data=None, site_url='https://example.org'):
    from oxie.config import SiteConfig
    from oxie.scaffold import init_site
    from oxie.site import Site
    from oxie.seo import jsonld_script

    root = Path(destination).resolve()
    inputs = tuple(Path(path) for path in inputs)
    routes = {path.name: path.with_suffix('.html').name for path in inputs}
    if not inputs or len(routes) != len(inputs) or any(p.suffix != '.md' or not p.is_file() for p in inputs):
        raise ValueError('supply prepared Markdown files with distinct filenames')
    # Oxie rebuilds the output directory. Only initialize an empty demo site.
    if root.exists() and any(root.iterdir()):
        raise ValueError(f'choose an empty directory for the example site: {root}')
    files = {}
    inline = {}
    if linked_data is not None:
        data = Path(linked_data)
        files['dataset.jsonld'] = (data / 'dataset.jsonld').read_bytes()
        expected_names = set()
        for path in inputs:
            name = 'documents/' + path.stem
            if not (data / (name + '.jsonld')).exists() and not (data / (name + '.ttl')).exists():
                continue
            for suffix in ('.jsonld', '.ttl'):
                files[name + suffix] = (data / (name + suffix)).read_bytes()
            route = '/page/' + routes[path.name]
            public = site_url.rstrip('/') + quote(route)
            expected_names.update((public + '#assertions', public + '#mentions'))
            inline[route] = jsonld_script(json.loads(files[name + '.jsonld']))
        dataset_names = {node['@id'] for node in json.loads(files['dataset.jsonld'])}
        if dataset_names != expected_names:
            raise ValueError('dataset identities must match the supplied pages and --site-url')
        if (data / 'entities/index.html').is_file():
            for path in (data / 'entities').glob('*.html'):
                files['entities/' + path.name] = path.read_bytes()
    init_site(str(root), title='Film programme', link=site_url)
    for path in inputs:
        shutil.copyfile(path, root / 'source' / 'page' / path.name)
    config = SiteConfig(source_dir=root / 'source', template_dir=root / 'src',
                        output_dir=root / 'docs', meta_data_file=root / 'src/meta_data.json',
                        css_build_command=None)
    config.markdown_extensions.append(PublishedLinks(routes))
    if files:
        sidecars = root / 'source/linked-data'
        for name, content in files.items():
            target = sidecars / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        config.collect_dirs[str(sidecars)] = str(config.output_dir / 'linked-data')
        template = config.template_dir / 'base.html'
        content = template.read_text(encoding='utf-8')
        if content.count('</head>') != 1:
            raise ValueError('expected one closing head tag in the fresh Oxie scaffold')
        fragment = ('{% if link is defined and link in markdown_ld_jsonld %}'
                    '<script type="application/ld+json">{{ markdown_ld_jsonld[link]|safe }}</script>'
                    '{% endif %}\n</head>')
        content = content.replace('</head>', fragment)
        if 'entities/index.html' in files:
            if content.count('</nav>') != 1:
                raise ValueError('expected one navigation menu in the fresh Oxie scaffold')
            content = content.replace('</nav>', '<a href="{{ catalogue_href(canonical) }}">'
                                      'Entity catalogue</a>\n    </nav>')
        template.write_text(content, encoding='utf-8')
    site = Site(config)
    site.env.globals['markdown_ld_jsonld'] = inline
    if 'entities/index.html' in files:
        site_path = urlsplit(site_url).path.rstrip('/')
        def catalogue_href(canonical):
            directory = posixpath.dirname(urlsplit(canonical).path) if canonical else site_path
            return posixpath.relpath(site_path + '/linked-data/entities/index.html', directory or '/')
        site.env.globals['catalogue_href'] = catalogue_href
    site.build()
    return root / 'docs'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path, help='new or empty site directory')
    parser.add_argument('inputs', type=Path, nargs='+', help='prepared pages to publish together')
    parser.add_argument('--linked-data', type=Path, help='sidecar directory produced with --public-base')
    parser.add_argument('--site-url', default='https://example.org', help='published site root URL')
    args = parser.parse_args()
    print(build_site(args.destination, args.inputs, linked_data=args.linked_data, site_url=args.site_url))
