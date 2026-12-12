{
    'name': 'Groundlift – Live-Anwesenheitszähler',
    'version': '19.0.1.0.0',
    'category': 'Marketing/Events',
    'summary': 'Live-Anzeige von anwesenden und fehlenden Teilnehmern inkl. Gästeliste',
    'author': 'Groundlift Media GmbH',
    'website': 'https://www.groundlift.de',
    'license': 'LGPL-3',
    'depends': ['web', 'gl_event_guestlist'],
    'assets': {
        'web.assets_backend': [
            'gl_event_attendance_live/static/src/attendance.js',
            'gl_event_attendance_live/static/src/attendance.xml',
            'gl_event_attendance_live/static/src/attendance.scss',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}
