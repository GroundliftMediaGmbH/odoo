{
    'name': 'GROUNDLIFT Veranstaltungskalkulation',
    'version': '19.0.1.1.1', 'category': 'Events', 'license': 'LGPL-3',
    'author': 'GROUNDLIFT',
    'depends': ['event_sale','pos_event','pos_sale','hr_attendance','gl_event_guestlist',
                'gl_home_assistant_control','gl_service_staff_event_costs','gl_event_ticket_revenue_sync','gl_gross_sales_price'],
    'data': ['security/ir.model.access.csv','security/deal_ticket_share_security.xml','views/event_views.xml','data/cron.xml'],
    'installable': True, 'application': False,
}
