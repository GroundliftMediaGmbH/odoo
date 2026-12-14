def migrate(cr, version):
    if not version:
        return
    cr.execute("""
        UPDATE gl_app_content SET media_push_queued = TRUE
        WHERE kind = 'video' AND published IS TRUE
        AND (publish_from IS NULL OR publish_from <= (now() AT TIME ZONE 'UTC'))
    """)
