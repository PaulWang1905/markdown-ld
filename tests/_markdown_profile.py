'''Compatibility profile copied from Oxie at extraction; no generator import.'''

DEFAULT_MARKDOWN_EXTENSIONS = ['pymdownx.tilde',
 'pymdownx.emoji',
 'tables',
 'meta',
 'footnotes',
 'md_in_html',
 'extra',
 'pymdownx.arithmatex',
 'pymdownx.highlight',
 'pymdownx.superfences']

DEFAULT_MARKDOWN_EXTENSION_CONFIGS = {'pymdownx.arithmatex': {'generic': True},
 'pymdownx.highlight': {'use_pygments': True, 'noclasses': False}}
