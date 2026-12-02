from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_alad.tests.common import AladCommon

REQUEST = 'odoo.addons.payment_alad.models.payment_provider.PaymentProvider._alad_make_request'


@tagged('post_install', '-at_install')
class TestPaymentTransaction(AladCommon):

    def test_rendering_creates_alad_checkout(self):
        tx = self._create_transaction(flow='redirect')
        with patch(REQUEST, return_value=self.create_response) as request_mock:
            processing_values = tx._get_processing_values()

        method, endpoint = request_mock.call_args.args
        payload = request_mock.call_args.kwargs['payload']
        self.assertEqual((method, endpoint), ('POST', '/api/v1/checkout/session'))
        self.assertEqual(payload['amount'], 250.0)
        self.assertEqual(payload['nonce'], tx.reference)
        self.assertEqual(payload['metadata']['odoo_reference'], tx.reference)
        self.assertTrue(payload['callback_url'].endswith('/payment/alad/webhook'))
        self.assertIn('/payment/alad/return?reference=', payload['success_url'])
        self.assertEqual(tx.provider_reference, 'LK100')

        form_info = self._extract_values_from_html_form(processing_values['redirect_form_html'])
        self.assertEqual(form_info['action'], 'https://pay.alad.et/LK100')
        self.assertEqual(form_info['method'], 'get')
        self.assertDictEqual(form_info['inputs'], {'lang': 'am'})

    @mute_logger('odoo.addons.payment.models.payment_transaction')
    def test_rendering_api_error_sets_error(self):
        tx = self._create_transaction(flow='redirect')
        with patch(REQUEST, side_effect=ValidationError("Alad: invalid api key")):
            tx._get_processing_values()
        self.assertEqual(tx.state, 'error')

    def _process(self, tx, response):
        with patch(REQUEST, return_value=response):
            payment_data = tx._alad_fetch_payment_data()
        # As the payment.processing_cron does.
        tx.with_context(payment_safe_write=True)._process(payment_data)

    def test_paid_checkout_confirms_transaction(self):
        tx = self._create_transaction(flow='redirect', provider_reference='LK100')
        self._process(tx, self.checkout_response(
            'paid', payment_method='telebirr', payment_reference='CH123'
        ))
        self.assertEqual(tx.state, 'done')
        self.assertIn('CH123', tx.state_message or '')

    def test_pending_checkout_sets_pending(self):
        tx = self._create_transaction(flow='redirect', provider_reference='LK100')
        self._process(tx, self.checkout_response('pending', amount=0))
        self.assertEqual(tx.state, 'pending')

    def test_cancelled_and_expired_checkouts_cancel(self):
        for status in ('cancelled', 'expired'):
            tx = self._create_transaction(
                flow='redirect', reference=f'ref-{status}', provider_reference='LK100'
            )
            self._process(tx, self.checkout_response(status))
            self.assertEqual(tx.state, 'cancel', status)

    @mute_logger('odoo.addons.payment.models.payment_transaction')
    def test_failed_checkout_sets_error(self):
        tx = self._create_transaction(flow='redirect', provider_reference='LK100')
        self._process(tx, self.checkout_response('failed'))
        self.assertEqual(tx.state, 'error')

    @mute_logger('odoo.addons.payment.models.payment_transaction')
    def test_underpaid_checkout_is_not_confirmed(self):
        tx = self._create_transaction(flow='redirect', provider_reference='LK100')
        self._process(tx, self.checkout_response('paid', amount=200))
        self.assertNotEqual(tx.state, 'done')

    def test_mismatched_session_is_rejected(self):
        tx = self._create_transaction(flow='redirect', provider_reference='LK100')
        with patch(REQUEST, return_value=self.checkout_response('paid', order_id='LK999')):
            with self.assertRaises(ValidationError):
                tx._alad_fetch_payment_data()
