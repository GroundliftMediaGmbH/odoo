def migrate(cr, version):
    # The legacy token table remains only for upgrade compatibility.
    # No new SMS may be created by this addon.
    cr.execute("UPDATE gl_app_contact_verification SET consumed=TRUE WHERE NOT consumed")
