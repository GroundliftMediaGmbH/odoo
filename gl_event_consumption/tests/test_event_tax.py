from odoo import Command
from odoo.tests import TransactionCase, tagged
from ..models.consumption import invoice_unit_price, tax_signature, tax_signature_matches, _legacy_tax_signature
from ..models.event_tax import EVENT_GROSS_KEY


@tagged('post_install', '-at_install')
class TestEventTax(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.currency = cls.company.currency_id
        cls.product = cls.env['product.product'].create({'name': 'GL Test Helles'})
        country = cls.company.account_fiscal_country_id or cls.company.country_id
        cls.group = cls.env['account.tax.group'].create({'name': 'GL Test USt', 'company_id': cls.company.id, 'country_id': country.id})
        cls.common = {'type_tax_use': 'sale', 'company_id': cls.company.id, 'tax_group_id': cls.group.id, 'country_id': country.id}
        cls.tax = cls.env['account.tax'].create(dict(cls.common, name='GL Test VAT 19', amount=19, amount_type='percent', price_include_override='tax_excluded'))

    def _summary(self, taxes, mode, quantity):
        price, extra = invoice_unit_price(taxes, self.product, self.currency, mode, 3.78, 4.50)
        engine = self.env['account.tax']
        base = engine._prepare_base_line_for_taxes_computation(None, currency_id=self.currency, tax_ids=taxes, product_id=self.product, price_unit=price, quantity=quantity, **extra)
        engine._add_tax_details_in_base_lines([base], self.company)
        engine._round_base_lines_tax_details([base], self.company)
        return engine._get_tax_totals_summary([base], self.currency, self.company), extra

    def test_normal_and_base_affected_vat(self):
        for include_base in (False, True):
            self.tax.include_base_amount = include_base
            for rounding in ('round_per_line', 'round_globally'):
                self.company.tax_calculation_rounding_method = rounding
                for quantity in (1, 2, 3, 19, 100):
                    summary, extra = self._summary(self.tax, 'gross', quantity)
                    self.assertAlmostEqual(summary['total_amount_currency'], 4.50 * quantity, places=2)
                    self.assertEqual(extra['computation_key'], EVENT_GROSS_KEY if include_base else 'gl_pos_fixed_gross_v1')
                    summary, extra = self._summary(self.tax, 'net', quantity)
                    self.assertAlmostEqual(summary['base_amount_currency'], 3.78 * quantity, places=2)
                    self.assertFalse(extra)

    def test_grouped_vat(self):
        group_tax = self.env['account.tax'].create(dict(self.common, name='GL Gruppe 19', amount_type='group', children_tax_ids=[Command.set(self.tax.ids)]))
        snapshot = tax_signature(group_tax)
        self.assertTrue(tax_signature_matches(group_tax, snapshot))
        self.assertTrue(tax_signature_matches(group_tax, _legacy_tax_signature(group_tax)))
        for rounding in ('round_per_line', 'round_globally'):
            self.company.tax_calculation_rounding_method = rounding
            summary, extra = self._summary(group_tax, 'gross', 3)
            self.assertAlmostEqual(summary['total_amount_currency'], 13.50, places=2)
            self.assertEqual(extra['computation_key'], EVENT_GROSS_KEY)
        self.tax.amount = 7
        self.assertFalse(tax_signature_matches(group_tax, snapshot))

    def test_tax_included_and_no_tax(self):
        self.tax.price_include_override = 'tax_included'
        self.company.tax_calculation_rounding_method = 'round_per_line'
        summary, extra = self._summary(self.tax, 'gross', 3)
        self.assertAlmostEqual(summary['total_amount_currency'], 13.50, places=2)
        self.assertFalse(extra)
        self.assertEqual(invoice_unit_price(self.env['account.tax'], self.product, self.currency, 'gross', 4.50, 4.50), (4.50, {}))
