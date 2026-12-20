{
 'name': 'GROUNDLIFT Strichliste & Eigenverbrauch', 'version': '19.0.1.0.3',
 'category': 'Inventory/Inventory', 'license': 'LGPL-3', 'author': 'GROUNDLIFT',
 'depends': ['gl_inventory_overview','gl_background_music','project','sale_stock','account','point_of_sale','gl_gross_sales_price'],
 'data': ['security/rules.xml','security/ir.model.access.csv','views/views.xml','views/page.xml'],
 'assets': {'web.assets_backend': ['gl_event_consumption/static/src/music.xml','gl_event_consumption/static/src/music_navigation.css']},
 'application': True, 'installable': True,
}
