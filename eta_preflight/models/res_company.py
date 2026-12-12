# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    eta_preflight_mode = fields.Selection(
        selection=[
            ('block', 'Block the invoice'),
            ('warn', 'Warn only'),
        ],
        string="Pre-flight check mode",
        default='block',
        required=True,
        help="Block the invoice: an invoice with failing checks cannot be confirmed or sent to the ETA.\n"
             "Warn only: the invoice is confirmed and sent, and the problems are posted in the chatter.",
    )
    eta_preflight_scope = fields.Selection(
        selection=[
            ('egypt', 'Egyptian invoices only'),
            ('all', 'All customer invoices'),
        ],
        string="Pre-flight check scope",
        default='egypt',
        required=True,
        help="Egyptian invoices only: invoices on a journal or a company located in Egypt.\n"
             "All customer invoices: every customer invoice, credit note and debit note of the company.",
    )
