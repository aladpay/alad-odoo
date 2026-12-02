import logging
import pprint

from odoo import http
from odoo.exceptions import ValidationError
from odoo.http import request

_logger = logging.getLogger(__name__)


class AladController(http.Controller):
    _return_url = '/payment/alad/return'
    _webhook_url = '/payment/alad/webhook'

    @http.route(_return_url, type='http', methods=['GET'], auth='public')
    def alad_return_from_checkout(self, reference=None, **data):
        """Handle the customer coming back from the Alad payment page.

        :param str reference: The transaction reference, set by us in the return URL.
        """
        _logger.info("Handling redirection from Alad for reference %s", reference)
        tx_sudo = self._alad_find_transaction(reference=reference)
        if tx_sudo:
            self._alad_sync(tx_sudo)
        return request.redirect('/payment/status')

    @http.route(_webhook_url, type='http', methods=['POST'], auth='public', csrf=False)
    def alad_webhook(self):
        """Handle the webhook Alad sends when a checkout session changes status.

        The payload is not signed, so it is only used to find the transaction; its state is then
        fetched from the Alad API.

        :return: An empty JSON response to acknowledge the notification.
        """
        try:
            data = request.get_json_data()
        except ValueError:
            data = None
        if not isinstance(data, dict):
            return request.make_json_response({'error': 'invalid payload'}, status=400)
        _logger.info("Notification received from Alad with data:\n%s", pprint.pformat(data))

        metadata = data.get('metadata') if isinstance(data.get('metadata'), dict) else {}
        tx_sudo = self._alad_find_transaction(
            reference=metadata.get('odoo_reference') or data.get('nonce'),
            alad_order_id=data.get('order_id') or data.get('sessionId'),
        )
        if tx_sudo and not self._alad_sync(tx_sudo):
            # Ask Alad to retry later.
            return request.make_json_response({'error': 'temporary failure'}, status=503)
        return request.make_json_response('')

    @staticmethod
    def _alad_find_transaction(reference=None, alad_order_id=None):
        """Find the Alad transaction by our reference, or by the Alad order id.

        :return: The sudoed transaction, or an empty recordset.
        """
        Transaction = request.env['payment.transaction'].sudo()
        tx_sudo = Transaction
        if reference and isinstance(reference, str):
            tx_sudo = Transaction._search_by_reference('alad', {'reference': reference})
        if not tx_sudo and alad_order_id and isinstance(alad_order_id, str):
            tx_sudo = Transaction.search([
                ('provider_code', '=', 'alad'), ('provider_reference', '=', alad_order_id),
            ], limit=1)
        return tx_sudo[:1]

    @staticmethod
    def _alad_sync(tx_sudo):
        """Fetch the checkout from Alad and update the transaction.

        :return: Whether the Alad API could be reached.
        :rtype: bool
        """
        try:
            payment_data = tx_sudo._alad_fetch_payment_data()
        except ValidationError:
            _logger.exception("Unable to fetch the Alad checkout for %s", tx_sudo.reference)
            return False
        # Odoo 20 records the data and processes it asynchronously (payment.processing_cron).
        tx_sudo._record(payment_data)
        return True
