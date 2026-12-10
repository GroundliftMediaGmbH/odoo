def migrate(cr, version):
    # Disable legacy switches before updating the registry. New fields are not
    # available yet in the pre phase. Transactional: no commits inside upgrades.
    cr.execute('''UPDATE gl_cleverreach_newsletter_config
                  SET active = false, biweekly_enabled = false,
                      weekly_enabled = false, spontaneous_enabled = false,
                      auto_push_to_cleverreach = false,
                      remote_watchdog_active = false''')
    # Preserve the actual saved date (previous versions treated it as the
    # authoritative anchor) and align the displayed weekday before ORM checks.
    for prefix in ('biweekly', 'weekly', 'spontaneous'):
        cr.execute(f"""UPDATE gl_cleverreach_newsletter_config
                       SET {prefix}_weekday = (EXTRACT(ISODOW FROM {prefix}_next_due_date)::int - 1)::text
                       WHERE {prefix}_next_due_date IS NOT NULL
                         AND {prefix}_weekday IS DISTINCT FROM (EXTRACT(ISODOW FROM {prefix}_next_due_date)::int - 1)::text""")
