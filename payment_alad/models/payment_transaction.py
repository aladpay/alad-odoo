import logging
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit

from odoo import _, models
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
            self._set_error("Alad: " + _("The API did not return a payment page."))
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
            raise ValidationError("Alad: " + _("The transaction has no Alad checkout yet."))
        content = self.provider_id._alad_make_request(
            'GET', '/api/v1/checkouts/' + quote(self.provider_reference, safe='')
        )
        checkout = content.get('checkout') or content.get('data') or {}
        payment_data = const.normalize_checkout(checkout)
        if payment_data['order_id'] and payment_data['order_id'] != self.provider_reference \
                and payment_data['token'] != self.provider_reference:
            raise ValidationError("Alad: " + _("The API returned a different checkout session."))
        payment_data['reference'] = self.reference
        return payment_data

    def _get_tx_from_notification_data(self, provider_code, notification_data):
        """Override of `payment` to find the transaction based on Alad data.

        :raise ValidationError: If the data match no transaction.
        """
        tx = super()._get_tx_from_notification_data(provider_code, notification_data)
        if provider_code != 'alad' or len(tx) == 1:
            return tx

        reference = notification_data.get('reference')
        tx = self.search([('reference', '=', reference), ('provider_code', '=', 'alad')])
        if not tx:
            raise ValidationError("Alad: " + _(
                "No transaction found matching reference %s.", reference
            ))
        return tx

    def _process_notification_data(self, notification_data):
        """Override of `payment` to process the transaction based on Alad data.

        Note: self.ensure_one()
        """
        super()._process_notification_data(notification_data)
        if self.provider_code != 'alad':
            return

        if notification_data.get('order_id'):
            self.provider_reference = notification_data['order_id']

        status = notification_data.get('status') or ''
        if status in const.PAYMENT_STATUS_MAPPING['done']:
            amount = notification_data.get('amount') or 0.0
            currency = notification_data.get('currency') or self.currency_id.name
            if currency != self.currency_id.name                     or self.currency_id.compare_amounts(amount, self.amount) != 0:
                _logger.warning(
                    "Alad reported %s %s paid for transaction %s of %s %s.",
                    amount, currency, self.reference, self.amount, self.currency_id.name,
                )
                self._set_error("Alad: " + _(
                    "The paid amount (%(amount)s %(currency)s) does not match the transaction.",
                    amount=amount, currency=currency,
                ))
                return
            details = [notification_data.get('payment_method'), notification_data.get('payment_reference')]
            self._set_done(state_message=" / ".join(d for d in details if d) or None)
        elif not status or status in const.PAYMENT_STATUS_MAPPING['pending']:
            self._set_pending()
        elif status in const.PAYMENT_STATUS_MAPPING['cancel']:
            self._set_canceled(state_message=_("The Alad checkout was %s.", status))
        elif status in const.PAYMENT_STATUS_MAPPING['error']:
            self._set_error(_("The payment failed at Alad. Please try again."))
        else:
            _logger.warning(
                "Received data with invalid payment status (%s) for transaction %s.",
                status, self.reference,
            )
            self._set_error("Alad: " + _("Unknown payment status: %s", status))
