DEFAULT_API_URL = 'https://api.alad.et'

# Alad settles in Ethiopian Birr only.
SUPPORTED_CURRENCIES = ('ETB',)

DEFAULT_PAYMENT_METHOD_CODES = {'alad'}

# Mapping of transaction states to Alad checkout session statuses.
PAYMENT_STATUS_MAPPING = {
    'pending': ('pending', 'open', 'created', 'processing', 'awaiting_payment'),
    'done': ('paid', 'completed'),
    'cancel': ('cancelled', 'canceled', 'expired'),
    'error': ('failed',),
}


def first_str(data, *keys):
    """Return the first non-empty string value among `keys`."""
    for key in keys:
        value = data.get(key)
        if isinstance(value, str) and value:
            return value
    return ''


def first_number(data, *keys):
    """Return the first numeric value among `keys`, as a float."""
    for key in keys:
        value = data.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
    return 0.0


def normalize_checkout(data):
    """Map the field spellings used across Alad endpoints onto one shape."""
    data = data if isinstance(data, dict) else {}
    return {
        'order_id': first_str(data, 'order_id', 'sessionId', 'session_id'),
        'token': first_str(data, 'token'),
        'status': first_str(data, 'status').lower(),
        'amount': first_number(data, 'amount', 'totalAmount', 'total_amount'),
        'currency': first_str(data, 'currency').upper(),
        'payment_method': first_str(data, 'payment_method'),
        'payment_reference': first_str(data, 'payment_reference'),
        'pay_url': first_str(data, 'pay_url', 'paymentUrl', 'payment_url'),
    }
