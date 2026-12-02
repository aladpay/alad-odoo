import logging
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit

from odoo import models
from odoo.exceptions import ValidationError

from odoo.addons.payment_alad import const
from odoo.addons.payment_alad.controllers.main import AladController

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _get_specific_rendering_values(self, processing_values):
        """Override of `payment` to create an Alad checkout and redirect the customer to it.

        Note: self.ensure_one() from `_get_processing_values`
        """
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != 'alad':
            return res

        base_url = self.provider_id.get_base_url()
        return_url = urljoin(base_url, AladController._return_url) + '?' + urlencode(
            {'reference': self.reference}
        )
        payload = {
            'amount': self.amount,
            'items': [{'name': self.reference, 'quantity': 1, 'price': self.amount}],
            'success_url': return_url,
            'failure_url': return_url,
            'cancel_url': return_url,
            'callback_url': urljoin(base_url, AladController._webhook_url),
            'nonce': self.reference,
            'name': self.partner_name,
            'phone': self.partner_phone,
            'email': self.partner_email,
            'metadata': {'source': 'odoo', 'odoo_reference': self.reference},
        }
        payload = {k: v for k, v in payload.items() if v not in (None, False, '')}

        try:
            content = self.provider_id._alad_make_request(
                'POST', '/api/v1/checkout/session', payload=payload
            )
        except ValidationError as error:
            self._set_error(str(error))
            return {}

        data = dict(content.get('data') or {})
        for key in ('order_id', 'pay_url'):
            if key not in data and key in content:
                data[key] = content[key]
        checkout = const.normalize_checkout(data)
        if not checkout['pay_url']:
            self._set_error("Alad: " + self.env._("The API did not return a payment page."))
            return {}

        self.provider_reference = checkout['order_id'] or checkout['token']

        # A GET form drops the query string of its action, so pass it as hidden inputs.
        parts = urlsplit(checkout['pay_url'])
        return {
            'api_url': urlunsplit((parts.scheme, parts.netloc, parts.path, '', '')),
            'url_params': dict(parse_qsl(parts.query)),
        }

    def _alad_fetch_payment_data(self):
        """Fetch the checkout session from Alad. Webhooks are unsigned, so the transaction is only
        ever updated from data returned by the API itself.

        Note: self.ensure_one()

        :return: The normalized payment data, including the transaction `reference`.
        :rtype: dict
        :raise ValidationError: If the API cannot be reached.
        """
        self.ensure_one()
        if not self.provider_reference:
            raise ValidationError("Alad: " + self.env._("The transaction has no Alad checkout yet."))
        content = self.provider_id._alad_make_request(
            'GET', '/api/v1/checkouts/' + quote(self.provider_reference, safe='')
        )
        checkout = content.get('checkout') or content.get('data') or {}
        payment_data = const.normalize_checkout(checkout)
        if payment_data['order_id'] and payment_data['order_id'] != self.provider_reference \
                and payment_data['token'] != self.provider_reference:
            raise ValidationError("Alad: " + self.env._("The API returned a different checkout session."))
        payment_data['reference'] = self.reference
        return payment_data

    def _extract_amount_data(self, payment_data):
        """Override of `payment` to extract the amount and currency from the payment data."""
        if self.provider_code != 'alad':
            return super()._extract_amount_data(payment_data)
        if payment_data.get('status') not in const.PAYMENT_STATUS_MAPPING['done']:
            return None  # Nothing has been paid yet: there is no amount to check.
        return {
            'amount': payment_data.get('amount'),
            'currency_code': payment_data.get('currency') or self.currency_id.name,
        }

    def _apply_updates(self, payment_data):
        """Override of `payment` to update the transaction based on the payment data."""
        if self.provider_code != 'alad':
            return super()._apply_updates(payment_data)

        if payment_data.get('order_id'):
            self.provider_reference = payment_data['order_id']

        status = payment_data.get('status') or ''
        if status in const.PAYMENT_STATUS_MAPPING['done']:
            details = [payment_data.get('payment_method'), payment_data.get('payment_reference')]
            self._set_done(state_message=" / ".join(d for d in details if d) or None)
        elif not status or status in const.PAYMENT_STATUS_MAPPING['pending']:
            self._set_pending()
        elif status in const.PAYMENT_STATUS_MAPPING['cancel']:
            self._set_canceled(state_message=self.env._("The Alad checkout was %s.", status))
        elif status in const.PAYMENT_STATUS_MAPPING['error']:
            self._set_error(self.env._("The payment failed at Alad. Please try again."))
        else:
            _logger.warning(
                "Received data with invalid payment status (%s) for transaction %s.",
                status, self.reference,
            )
            self._set_error("Alad: " + self.env._("Unknown payment status: %s", status))
