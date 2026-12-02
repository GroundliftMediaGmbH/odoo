{
    'name': 'GROUNDLIFT Inventar',
    'version': '19.0.1.1.0',
    'summary': 'Kompakte Lager-, Liefer- und Bestellübersicht für die Gastronomie',
    'category': 'Inventory/Inventory',
    'author': 'GROUNDLIFT',
    'license': 'LGPL-3',
    'depends': ['web', 'stock', 'point_of_sale', 'mrp', 'pos_mrp'],
    'data': [
        'security/inventory_security.xml',
        'security/ir.model.access.csv',
        'views/inventory_views.xml',
        'views/wizard_views.xml',
        'views/menus.xml',
    ],
    'assets': {'web.assets_backend': [
        'gl_inventory_overview/static/src/receipt_field.js',
        'gl_inventory_overview/static/src/receipt_field.xml',
        'gl_inventory_overview/static/src/receipt_field.scss',
    ]},
    'application': True,
    'installable': True,
}
