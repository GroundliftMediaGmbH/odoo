def migrate(cr, version):
    # Disable legacy switches before updating the registry. New fields are not
    # available yet in the pre phase. Transactional: no commits inside upgrades.
    cr.execute('''UPDATE gl_cleverreach_newsletter_config
                  SET active = false, biweekly_enabled = false,
                      weekly_enabled = false, spontaneous_enabled = false,
                      auto_push_to_cleverreach = false,
                      remote_watchdog_active = false''')
