{
    'name': 'GROUNDLIFT – Login & Gerätesicherheit',
    'version': '19.0.1.0.0',
    'category': 'Administration',
    'summary': 'Gerätefreigaben, Sitzungen und Timeout-Richtlinien verwalten',
    'author': 'GROUNDLIFT',
    'license': 'LGPL-3',
    'depends': ['auth_timeout'],
    'data': ['security/ir.model.access.csv', 'security/admin_rules.xml', 'views/security_views.xml'],
    'application': True,
    'installable': True,
}
