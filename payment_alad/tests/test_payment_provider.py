from odoo.tests import tagged

from odoo.addons.payment_alad.tests.common import AladCommon


@tagged('post_install', '-at_install')
class TestPaymentProvider(AladCommon):

    def test_only_etb_is_supported(self):
        self.assertEqual(self.alad._get_supported_currencies().mapped('name'), ['ETB'])

    def test_default_payment_method(self):
        self.assertEqual(self.alad._get_default_payment_method_codes(), {'alad'})
        self.assertIn('alad', self.alad.payment_method_ids.mapped('code'))

    def test_provider_without_api_key_is_not_offered(self):
        compatible = self.env['payment.provider']._find_available_providers(
            self.company.id, self.partner.id, self.amount, currency_id=self.currency.id
        )
        self.assertIn(self.alad, compatible)

        # The ORM refuses an empty key on an enabled provider, so clear it in SQL to simulate a
        # provider whose key was removed (e.g. by database neutralization).
        self.env.cr.execute(
            "UPDATE payment_provider SET alad_api_key = NULL WHERE id = %s", [self.alad.id]
        )
        self.alad.invalidate_recordset(['alad_api_key'])
        compatible = self.env['payment.provider']._find_available_providers(
            self.company.id, self.partner.id, self.amount, currency_id=self.currency.id
        )
        self.assertNotIn(self.alad, compatible)
