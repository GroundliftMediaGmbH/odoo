def migrate(cr, version):
    # The requested installation default is enabled; individual data sharing
    # still requires Android permission and a verified reciprocal connection.
    cr.execute("UPDATE gl_app_settings SET friends_enabled=TRUE, friends_contact_enabled=TRUE")
