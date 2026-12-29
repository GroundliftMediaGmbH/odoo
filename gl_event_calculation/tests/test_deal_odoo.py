from datetime import datetime, timedelta

from odoo.tests import TransactionCase, tagged
from odoo.fields import Command


@tagged('post_install', '-at_install')
class TestGroundliftDeal(TransactionCase):
    def _event(self, **kwargs):
        now = datetime.now() + timedelta(days=30)
        vals = dict(name='GL test Doordeal', date_begin=now, date_end=now+timedelta(hours=2),
                    company_id=self.env.company.id)
        vals.update(kwargs)
        return self.env['event.event'].create(vals)

    def test_new_and_existing_opt_in(self):
        new = self._event()
        self.assertTrue(new.gl_calc_deal_enabled)
        legacy = self._event(gl_calc_deal_enabled=False)
        self.assertFalse(legacy.gl_calc_deal_enabled)
        legacy.write({'gl_calc_deal_enabled': True})
        self.assertTrue(legacy.gl_calc_deal_enabled)
        self.assertIsNotNone(legacy.gl_calc_deal_backup)

    def test_gross_price_edit_and_ak_fee(self):
        company = self.env.company
        if company.currency_id != self.env.ref('base.EUR'):
            self.skipTest('Example uses EUR')
        country = company.account_fiscal_country_id or company.country_id
        tax_group = self.env['account.tax.group'].create({
            'name': 'GL event VAT test', 'company_id': company.id, 'country_id': country.id,
        })
        tax = self.env['account.tax'].create({
            'name': 'GL event VAT 7', 'amount': 7, 'amount_type': 'percent', 'type_tax_use': 'sale',
            'price_include_override': 'tax_excluded', 'company_id': company.id,
            'tax_group_id': tax_group.id, 'country_id': country.id,
        })
        product = self.env['product.product'].create({
            'name': 'GL Ticket Test', 'type': 'service', 'lst_price': 20,
            'taxes_id': [Command.set(tax.ids)],
        })
        event = self._event()
        model = self.env['event.event.ticket']
        ticket = model.create({
            'name': 'GL VVK', 'event_id': event.id, 'product_id': product.id, 'price': 20,
        })
        ticket.write({'gl_deal_gross_price': 12})
        self.assertAlmostEqual(ticket.price_incl, 12, places=2)
        ticket.write({'gl_deal_gross_price': 32})
        self.assertAlmostEqual(ticket.price, 32/1.07, places=4)
        self.assertAlmostEqual(ticket.price_incl, 32, places=2)
        self.assertAlmostEqual(ticket.gl_deal_net_price, 28.50, places=2)
        self.assertAlmostEqual(ticket.gl_deal_vvk_fee, 1.50, places=2)
        ticket.write({'gl_deal_sale_channel': 'ak', 'gl_deal_gross_price': 28})
        self.assertAlmostEqual(ticket.price_incl, 28, places=2)
        self.assertAlmostEqual(ticket.gl_deal_net_price, 26.17, places=2)
        self.assertEqual(ticket.gl_deal_vvk_fee, 0)
        self.assertEqual(product.lst_price, 20)

    def test_combined_event_view(self):
        view = self.env['event.event'].get_view(
            view_id=self.env.ref('event.view_event_form').id, view_type='form')
        for field in ('gl_calc_deal_sales_display','gl_calc_deal_artist_display',
                      'gl_deal_gross_price','gl_deal_net_price','gl_deal_vvk_fee'):
            self.assertIn('name="%s"' % field, view['arch'])

    def test_contract_selection_and_overrides_when_studio_present(self):
        Event = self.env['event.event']
        if not {'x_studio_doordeal','x_studio_garantiegage'} <= set(Event._fields):
            self.skipTest('Studio fields exist on the Groundlift staging database only')
        event = self._event(x_studio_doordeal='0.7', x_studio_garantiegage=300,
                            gl_calc_deal_artist_vat=7)
        self.assertTrue(event.gl_calc_deal_artist_valid)
        self.assertEqual(event.gl_calc_deal_artist_gross, 300)
        self.assertAlmostEqual(event.gl_calc_deal_artist_net, 280.37, places=2)
        self.assertAlmostEqual(event._gl_calc_values()['ist_artist'], 280.37, places=2)
        # Reproduce the actual automatic source update used by paid sales.
        event.sudo().write({'gl_ticket_gross_source': 816, 'gl_ticket_net_source': 762.63,
                            'gl_ticket_source_known': True, 'gl_ticket_vvk_gross_source': 736.5,
                            'gl_ticket_ak_gross_source': 79.5, 'gl_ticket_vvk_fee_source': 40.5})
        self.assertAlmostEqual(event.gl_calc_deal_artist_gross, 542.85, places=2)
        self.assertEqual(event._gl_calc_values()['ist_gross'], 816)
        event.write({'x_studio_doordeal': '0.5', 'x_studio_garantiegage': 500})
        self.assertEqual(event.gl_calc_deal_artist_gross, 500)
        event.write({'x_studio_garantiegage': 0})
        self.assertAlmostEqual(event.gl_calc_deal_artist_gross, 387.75, places=2)
        event.write({'x_studio_doordeal': '0'})
        self.assertTrue(event.gl_calc_deal_artist_valid)
        self.assertEqual(event.gl_calc_deal_artist_gross, 0)
        event.write({'x_studio_doordeal': False})
        self.assertFalse(event.gl_calc_deal_artist_valid)
        self.assertIn('Doordeal fehlt', event.gl_calc_deal_warning)
