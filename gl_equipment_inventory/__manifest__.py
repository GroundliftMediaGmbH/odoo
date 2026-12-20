{
    'name': 'GROUNDLIFT Inventar & DGUV V3',
    'version': '19.0.1.0.9',
    'category': 'Inventory/Inventory',
    'summary': 'Foto-Inventar, Lagerplatzscanner und elektrische Prüfprotokolle',
    'author': 'GROUNDLIFT',
    'license': 'LGPL-3',
    'depends': ['base', 'web', 'stock'],
    'data': ['security/groups.xml', 'security/ir.model.access.csv', 'views/views.xml', 'views/portal.xml', 'views/labels.xml'],
    'external_dependencies': {'python': ['reportlab']},
    'application': True,
    'installable': True,
}
