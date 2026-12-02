# Alad payment provider for Odoo

`payment_alad` adds [Alad](https://alad.et) to Odoo's payment providers, so customers can pay
with Telebirr, CBE and other Ethiopian banks and wallets on the website shop, customer portal
and invoice payment links. Alad confirms each payment with the bank or wallet before Odoo marks
the transaction as done.

| Odoo | Branch |
|---|---|
| 20.0 | [`20.0`](https://github.com/aladpay/alad-odoo/tree/20.0) |
| 19.0 | [`19.0`](https://github.com/aladpay/alad-odoo/tree/19.0) |
| 18.0 | [`18.0`](https://github.com/aladpay/alad-odoo/tree/18.0) |

Community and Enterprise are both supported. The module only depends on `payment`.

## Install

```bash
git clone -b 19.0 https://github.com/aladpay/alad-odoo.git   # use your Odoo version's branch
# add the clone to addons_path in odoo.conf, restart Odoo, then:
odoo -d <db> -i payment_alad
```

Or use **Apps → Update Apps List**, search for *Alad* and install **Payment Provider: Alad**.

## Configure

1. Make sure the **Ethiopian Birr (ETB)** currency is active. Alad only accepts ETB.
2. Go to **Invoicing/Website → Configuration → Payment Providers → Alad**.
3. Paste your API key from the [Alad dashboard](https://dashboard.alad.et), set the state to
   **Enabled** (or **Test** with a sandbox API URL), and publish it.

Alad is not offered at checkout until an API key is set.

## How it works

1. When a customer picks Alad, Odoo creates an Alad checkout session and redirects them to it.
   The Odoo transaction reference is sent as the Alad `nonce` and in `metadata.odoo_reference`.
2. The customer pays with their bank or wallet. Alad verifies the payment at the source.
3. Alad notifies `/payment/alad/webhook`, and the customer comes back through
   `/payment/alad/return`. Both fetch the checkout session from the Alad API and update the
   transaction from that answer. The webhook payload itself is never trusted, because Alad
   webhooks are unsigned.

| Alad checkout status | Odoo transaction |
|---|---|
| `paid` / `completed` (amount and currency must match) | Done |
| `pending` | Pending |
| `cancelled` / `expired` | Canceled |
| `failed` | Error |

The webhook answers `503` when the Alad API can't be reached, so Alad retries later.
Database neutralization (`odoo neutralize`) clears the API key.

## Development

CI installs each branch's Odoo from source with PostgreSQL, then installs the module and runs
its tests:

```bash
odoo-bin -d alad_test --addons-path=odoo/addons,. -i payment_alad \
  --test-tags /payment_alad --stop-after-init
```

## License

LGPL-3.0
