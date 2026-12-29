{
    'name': 'GROUNDLIFT - Chatter Button Labels',
    'summary': 'Mail an Kunden und Interne Notiz im Odoo-Chatter',
    'version': '19.0.1.0.0',
    'category': 'Productivity/Discuss',
    'author': 'GROUNDLIFT',
    'license': 'LGPL-3',
    'depends': ['mail'],
    'assets': {
        'web.assets_backend': [
            'gl_chatter_button_labels/static/src/xml/chatter.xml',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}
