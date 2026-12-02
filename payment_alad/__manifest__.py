{
    'name': "Payment Provider: Alad",
    'version': '20.0.1.0.0',
    'category': 'Accounting/Payment Providers',
    'sequence': 350,
    'summary': "Ethiopian bank and wallet payments (Telebirr, CBE and more), verified at the source.",
    'description': " ",  # Non-empty string to avoid loading the README file.
    'author': "Alad",
    'website': "https://alad.et",
    'depends': ['payment'],
    'data': [
        'views/payment_alad_templates.xml',
        'views/payment_provider_views.xml',
        'data/payment_provider_data.xml',
        'data/payment_method_data.xml',
    ],
    'images': ['static/description/icon.png'],
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
    'license': 'LGPL-3',
}
