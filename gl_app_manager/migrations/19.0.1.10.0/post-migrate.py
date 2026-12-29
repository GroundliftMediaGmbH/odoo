def migrate(cr,version):
    # Existing configured event menus remain individual. Empty single menus
    # inherit the initially empty defaults; explicitly configured multiple
    # menus, including empty ones, remain individual.
    cr.execute("""UPDATE event_event e SET gl_preorder_offer_mode='custom'
                  WHERE e.gl_preorder_bar_mode='multiple'
                  OR EXISTS (SELECT 1 FROM gl_event_preorder_product_rel r WHERE r.event_id=e.id)
                  OR EXISTS (SELECT 1 FROM gl_app_preorder_menu m WHERE m.event_id=e.id)""")
