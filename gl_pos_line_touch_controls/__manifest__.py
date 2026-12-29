{
    'name': 'GROUNDLIFT POS – Touch-Mengensteuerung',
    'version': '19.0.1.0.3',
    'category': 'Sales/Point of Sale',
    'summary': 'Touch-Mengensteuerung, direktes Stornieren und Trinkgeld oben im Zahlungsbildschirm',
    'author': 'GROUNDLIFT',
    'license': 'LGPL-3',
    'depends': ['point_of_sale'],
    'assets': {
        'point_of_sale._assets_pos': [
            'gl_pos_line_touch_controls/static/src/js/order_summary.js',
            'gl_pos_line_touch_controls/static/src/xml/orderline_controls.xml',
            'gl_pos_line_touch_controls/static/src/xml/quick_actions.xml',
            'gl_pos_line_touch_controls/static/src/css/orderline_controls.css',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
