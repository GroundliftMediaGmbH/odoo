{
    "name": "Grafiken",
    "summary": "Veranstaltungsgrafiken, Getränkekarten und öffentliche Tagesanzeigen für Foyer, Sudhaus und Theater",
    "version": "19.0.1.12.0",
    "category": "Marketing",
    "author": "GROUNDLIFT",
    "website": "https://groundlift.de",
    "license": "LGPL-3",
    "depends": ["base", "web", "event", "event_product", "website_event", "account"],
    "data": [
        "security/ir.model.access.csv",
        "security/graphics_security.xml",
        "data/graphics_template_data.xml",
        "data/drink_card_data.xml",
        "views/graphics_poster_views.xml",
        "views/graphics_template_views.xml",
        "views/event_event_views.xml",
        "views/graphics_menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "groundlift_graphics/static/src/js/graphics_editor_loader.js",
        ],
    },
    "images": ["static/description/icon.png"],
    "application": True,
    "installable": True,
}
