{
    'name': 'Groundlift – Kanban E-Mail-Antwortstatus',
    'version': '19.0.1.1.0',
    'category': 'Productivity',
    'summary': 'Farbige Kanban-Rahmen für CRM, Kundendienst und Projekte',
    'author': 'Groundlift',
    'license': 'LGPL-3',
    'depends': ['web', 'mail', 'crm', 'helpdesk', 'project'],
    'assets': {'web.assets_backend': [
        'gl_kanban_reply_status/static/src/js/reply_status.js',
        'gl_kanban_reply_status/static/src/scss/reply_status.scss',
    ]},
    'installable': True,
    'application': True,
    'auto_install': False,
}
