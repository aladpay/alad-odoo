from odoo.addons.payment.tests.common import PaymentCommon


class AladCommon(PaymentCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Odoo 20's PaymentCommon mocks `_process`; these tests need the real processing.
        cls.enable_process_patcher = False
        cls.currency = cls._enable_currency('ETB')
        cls.alad = cls._prepare_provider('alad', update_values={
            'alad_api_key': 'lk_test_key',
            'alad_api_url': 'https://api.alad.test',
        })
        cls.provider = cls.alad
        cls.payment_method = cls.alad.payment_method_ids[:1]
        cls.payment_method_id = cls.payment_method.id
        cls.amount = 250.0

        cls.create_response = {
            'success': True,
            'order_id': 'LK100',
            'pay_url': 'https://pay.alad.et/LK100?lang=am',
            'data': {'sessionId': 'LK100', 'token': 'tok_100', 'totalAmount': 250, 'currency': 'ETB'},
        }

    @classmethod
    def checkout_response(cls, status, amount=250, order_id='LK100', **extra):
        checkout = {
            'order_id': order_id,
            'token': 'tok_100',
            'status': status,
            'amount': amount,
            'currency': 'ETB',
        }
        checkout.update(extra)
        return {'checkout': checkout}
