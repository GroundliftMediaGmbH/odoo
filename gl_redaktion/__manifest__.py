{
    'name': 'Redaktion',
    'summary': 'Geschütztes Redaktionsportal für TV- und Podcast-Produktionen',
    'version': '19.0.1.0.0',
    'category': 'Productivity',
    'author': 'GROUNDLIFT',
    'license': 'LGPL-3',
    'depends': ['base', 'web'],
    'external_dependencies': {'python': ['cryptography']},
    'data': ['security/ir.model.access.csv', 'views/backend.xml', 'views/portal.xml'],
    'application': True,
    'installable': True,
}
