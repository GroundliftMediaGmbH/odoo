{
    "name": "GROUNDLIFT POS – Zahlungsterminals verwalten",
    "version": "19.0.1.0.0",
    "summary": "Zahlungsterminal-Buttons lokal je Kassengerät ein- und ausblenden",
    "category": "Sales/Point of Sale",
    "author": "GROUNDLIFT",
    "license": "LGPL-3",
    "depends": ["point_of_sale"],
    "assets": {
        "point_of_sale._assets_pos": [
            "gl_pos_terminal_visibility/static/src/js/visibility_policy.js",
            "gl_pos_terminal_visibility/static/src/js/terminal_visibility.js",
            "gl_pos_terminal_visibility/static/src/xml/terminal_visibility.xml",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": False,
}
