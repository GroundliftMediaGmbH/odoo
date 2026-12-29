# -*- coding: utf-8 -*-
{
    'name': 'Groundlift Künstler- & Agenturportal',
    'version': '19.0.2.0.18',
    'category': 'Marketing/Events',
    'summary': 'Bestandsportal für Gästelisten; erweiterter Medien- und Einladungsworkflow nur für neue Events',
    'description': """
Groundlift Künstler- & Agenturportal
====================================

Erweitert Veranstaltungen in der Phase „Angekündigt“ um eine token-geschützte
öffentliche Seite für Künstler und Agenturen. Dort können kostenlose
Gästelistenplätze sowie an der Abendkasse zu zahlende Tickets eingetragen und
aktuelle Ticketstände eingesehen werden.

Die Einträge werden direkt in der bestehenden App „Groundlift Event Gästeliste“
als gl.event.guestlist.line gespeichert und verwenden deren Kapazitätsprüfung.
    """,
    'author': 'Groundlift Media GmbH',
    'website': 'https://www.groundlift.de',
    'license': 'LGPL-3',
    'depends': [
        'gl_event_guestlist',
        'gl_event_calculation',
        'groundlift_graphics',
        'mail',
        'website',
    ],
    'data': [
        'security/ir.model.access.csv',
        'security/ticket_summary_security.xml',
        'data/artist_portal_data.xml',
        'views/event_artist_portal_views.xml',
        'views/res_config_settings_views.xml',
        'views/artist_portal_templates.xml',
        'views/ticket_summary_views.xml',
        'views/ticket_summary_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'gl_event_artist_portal/static/src/css/artist_portal.css',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
