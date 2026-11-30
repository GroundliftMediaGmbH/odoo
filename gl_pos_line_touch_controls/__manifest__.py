{
    'name': 'GROUNDLIFT POS – Touch-Mengensteuerung',
    'version': '19.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'Plus, Minus und Löschen direkt in jeder POS-Produktzeile',
    'author': 'GROUNDLIFT',
    'license': 'LGPL-3',
    'depends': ['point_of_sale'],
    'assets': {
        'point_of_sale._assets_pos': [
            'gl_pos_line_touch_controls/static/src/js/order_summary.js',
            'gl_pos_line_touch_controls/static/src/xml/orderline_controls.xml',
            'gl_pos_line_touch_controls/static/src/scss/orderline_controls.scss',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
