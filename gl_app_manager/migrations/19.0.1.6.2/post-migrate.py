def migrate(cr, version):
    if not version:
        return
    # The previously preferred embed URL becomes the sole paid playback source.
    cr.execute("""UPDATE gl_app_content SET url=embed_url, embed_url=NULL
                  WHERE paywall_product_id IS NOT NULL AND COALESCE(embed_url,'') <> ''""")
