from odoo import api, SUPERUSER_ID

def migrate(cr, version):
    env=api.Environment(cr,SUPERUSER_ID,{})
    bar=env.ref('gl_app_manager.preorder_bar_sudhaus')
    # All older app orders went to the shared Sudhaus display. Preserve order IDs,
    # numbers, payments, products, ready/collected status and push history.
    cr.execute("""UPDATE sale_order SET gl_preorder_bar_id=%s, gl_preorder_bar_name=%s
                  WHERE gl_preorder_event_id IS NOT NULL AND gl_preorder_bar_id IS NULL""",
               (bar.id,bar.name))
    cr.execute("""UPDATE event_event SET gl_preorder_bar_id=%s
                  WHERE gl_preorder_bar_id IS NULL""",(bar.id,))
    env.invalidate_all()
