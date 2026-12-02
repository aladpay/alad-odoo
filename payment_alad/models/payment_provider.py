import logging

import requests

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.payment_alad import const

_logger = logging.getLogger(__name__)

USER_AGENT = 'alad-odoo/20.0.1.0.0'


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    code = fields.Selection(selection_add=[('alad', "Alad")], ondelete={'alad': 'set default'})
    alad_api_key = fields.Char(
        string="Alad API Key",
        help="Create an API key in the Alad dashboard (https://dashboard.alad.et).",
        required_if_provider='alad',
        groups='base.group_system',
    )
    alad_api_url = fields.Char(
        string="Alad API URL",
        help="Change only to use an Alad sandbox.",
        default=const.DEFAULT_API_URL,
        groups='base.group_system',
    )

    # === BUSINESS METHODS === #

    @api.model
    def _find_available_providers(self, *args, report=None, **kwargs):
        """Override of `payment` to hide Alad providers that have no API key yet."""
        providers = super()._find_available_providers(*args, report=report, **kwargs)
        return providers.filtered(lambda p: p.code != 'alad' or p.sudo().alad_api_key)

    def _get_supported_currencies(self):
        """Override of `payment` to return the supported currencies."""
        supported_currencies = super()._get_supported_currencies()
        if self.code == 'alad':
            supported_currencies = supported_currencies.filtered(
                lambda c: c.name in const.SUPPORTED_CURRENCIES
            )
        return supported_currencies

    def _get_default_payment_method_codes(self):
        """Override of `payment` to return the default payment method codes."""
        self.ensure_one()
        if self.code != 'alad':
            return super()._get_default_payment_method_codes()
        return const.DEFAULT_PAYMENT_METHOD_CODES

    def _alad_make_request(self, method, endpoint, payload=None):
        """Make a request to the Alad API.

        Note: self.ensure_one()

        :param str method: The HTTP method.
        :param str endpoint: The path, starting with a slash.
        :param dict payload: The JSON body, for POST requests.
        :return: The decoded JSON response.
        :rtype: dict
        :raise ValidationError: If the API cannot be reached or answers with an error.
        """
        self.ensure_one()
        provider = self.sudo()
        url = (provider.alad_api_url or const.DEFAULT_API_URL).rstrip('/') + endpoint
        headers = {
            'Authorization': f'Bearer {provider.alad_api_key}',
            'Accept': 'application/json',
            'User-Agent': USER_AGENT,
        }
        try:
            response = requests.request(method, url, json=payload, headers=headers, timeout=30)
        except requests.exceptions.RequestException:
            _logger.exception("Unable to reach Alad endpoint at %s", url)
            raise ValidationError("Alad: " + self.env._("Could not establish the connection to the API.")) from None

        try:
            content = response.json()
        except ValueError:
            content = {}
        if not isinstance(content, dict):
            content = {}

        if not response.ok:
            message = const.first_str(content, 'msg', 'error', 'message') or str(response.status_code)
            _logger.warning("Alad API error at %s: %s", url, message)
            raise ValidationError("Alad: " + self.env._(
                "The communication with the API failed. Alad gave us the following information: '%s'",
                message,
            ))
        return content
