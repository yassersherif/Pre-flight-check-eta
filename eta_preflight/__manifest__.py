# -*- coding: utf-8 -*-
{
    'name': "ETA Invoice Pre-flight Check",
    'version': "19.0.1.0.0",
    'author': "yasser sherif",
    'category': 'Accounting/Localizations',
    'summary': "Check customer invoices against the Egyptian Tax Authority requirements before they are sent",
    'description': """
ETA Invoice Pre-flight Check
============================

Runs a set of validation checks on customer invoices, credit notes and debit
notes before they are confirmed and submitted to the Egyptian Tax Authority
(ETA), and reports what is missing in plain language.

* "Pre-flight check" button on the invoice form and an action on the invoice
  list to check one or many invoices at once.
* A report that lists every check with its result and what to fix.
* A setting to block the invoice (default) or only warn.
* Works with the Odoo Egyptian e-invoicing module (l10n_eg_edi_eta) when it is
  installed, and on a plain Odoo database without it.
""",
    'license': 'LGPL-3',
    'depends': [
        'account',
        'account_edi',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/eta_preflight_run_views.xml',
        'views/account_move_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
}
