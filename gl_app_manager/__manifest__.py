{
 'name': 'Groundlift App Manager', 'version': '19.0.1.11.0', 'category': 'Marketing',
 'summary': 'Öffentliche App-Inhalte, Push und freiwillige Nutzungsstatistik',
 'depends': ['base', 'web', 'sale', 'payment', 'event_sale', 'website_event_sale', 'portal'], 'data': ['security/security.xml','security/ir.model.access.csv','data/cron.xml','data/preorder_bars.xml','views/views.xml','views/location.xml','views/moments.xml','views/event_announcement.xml','views/preorder.xml','views/preorder_bars.xml','views/gifts.xml','views/friends.xml','data/app_text_catalog.xml','data/app_tile_catalog.xml','views/app_text.xml','views/app_text_manager.xml','views/default_menu.xml'],
 'assets': {'web.assets_frontend': ['gl_app_manager/static/src/app_checkout.js']},
 'application': True, 'installable': True, 'license': 'LGPL-3',
}
