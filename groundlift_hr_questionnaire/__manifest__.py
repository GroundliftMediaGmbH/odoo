{
    'name': 'GROUNDLIFT – Digitale Personalfragebögen',
    'version': '19.0.1.0.1',
    'category': 'Human Resources/Employees',
    'summary': 'Geschützte Personalfragebögen mit Vorlagen, Unterschrift und Stammdatenübernahme',
    'author': 'GROUNDLIFT',
    'license': 'LGPL-3',
    'depends': ['hr', 'mail'],
    'data': ['security/ir.model.access.csv', 'security/rules.xml', 'data/minijob.xml', 'views/questionnaire.xml'],
    'installable': True,
    'application': False,
}
