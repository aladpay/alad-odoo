from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment.tests.http_common import PaymentHttpCommon
from odoo.addons.payment_alad.controllers.main import AladController
from odoo.addons.payment_alad.tests.common import AladCommon

REQUEST = 'odoo.addons.payment_alad.models.payment_provider.PaymentProvider._alad_make_request'
# Odoo 20 processes recorded payment data in a cron; run it inline in tests.
RECORD = 'odoo.addons.payment.models.payment_transaction.PaymentTransaction._record'


def _process_now(tx, payment_data):
    tx.with_context(payment_safe_write=True)._process(payment_data)


@tagged('post_install', '-at_install')
class TestProcessingFlows(AladCommon, PaymentHttpCommon):

    def setUp(self):
        super().setUp()
        patcher = patch(RECORD, new=_process_now)
        patcher.start()
        self.addCleanup(patcher.stop)

    @mute_logger('odoo.addons.payment_alad.controllers.main')
    def test_return_fetches_checkout_and_confirms(self):
        tx = self._create_transaction(flow='redirect', provider_reference='LK100')
        url = self._build_url(AladController._return_url)
        with patch(REQUEST, return_value=self.checkout_response('paid')) as request_mock:
            self._make_http_get_request(url, params={'reference': tx.reference})
        self.assertEqual(request_mock.call_args.args, ('GET', '/api/v1/checkouts/LK100'))
        self.assertEqual(tx.state, 'done')

    @mute_logger('odoo.addons.payment_alad.controllers.main')
    def test_webhook_payload_is_not_trusted(self):
        """A webhook claiming 'paid' must not confirm a checkout the API reports as pending."""
        tx = self._create_transaction(flow='redirect', provider_reference='LK100')
        url = self._build_url(AladController._webhook_url)
        with patch(REQUEST, return_value=self.checkout_response('pending', amount=0)):
            self._make_json_request(url, data={
                'order_id': 'LK100', 'status': 'paid', 'metadata': {'odoo_reference': tx.reference},
            })
        self.assertNotEqual(tx.state, 'done')

    @mute_logger('odoo.addons.payment_alad.controllers.main')
    def test_webhook_finds_transaction_by_alad_order_id(self):
        tx = self._create_transaction(flow='redirect', provider_reference='LK100')
        url = self._build_url(AladController._webhook_url)
        with patch(REQUEST, return_value=self.checkout_response('paid')):
            response = self._make_json_request(url, data={'order_id': 'LK100', 'status': 'paid'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(tx.state, 'done')

    @mute_logger('odoo.addons.payment_alad.controllers.main')
    def test_webhook_asks_for_retry_when_api_is_down(self):
        tx = self._create_transaction(flow='redirect', provider_reference='LK100')
        url = self._build_url(AladController._webhook_url)
        with patch(REQUEST, side_effect=ValidationError("Alad: down")):
            response = self._make_json_request(url, data={'nonce': tx.reference})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(tx.state, 'draft')

    @mute_logger('odoo.addons.payment_alad.controllers.main')
    def test_webhook_for_unknown_order_is_acknowledged(self):
        url = self._build_url(AladController._webhook_url)
        with patch(REQUEST) as request_mock:
            response = self._make_json_request(url, data={'order_id': 'NOPE'})
        self.assertEqual(response.status_code, 200)
        request_mock.assert_not_called()
