{
    'name': 'GROUNDLIFT POS – Bruttopreise und Ticketkarten',
    'version': '19.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'Brutto-Stueckpreise auf POS-Produktkarten und lesbare Veranstaltungstitel',
    'author': 'GROUNDLIFT',
    'license': 'LGPL-3',
    'depends': ['point_of_sale', 'pos_event'],
    'assets': {
        'point_of_sale._assets_pos': [
            'gl_pos_product_card_gross/static/src/app/card_price.js',
            'gl_pos_product_card_gross/static/src/app/product_card_patch.js',
            'gl_pos_product_card_gross/static/src/app/product_card.xml',
            'gl_pos_product_card_gross/static/src/app/product_card.scss',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
