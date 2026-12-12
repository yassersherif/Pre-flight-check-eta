# -*- coding: utf-8 -*-
from odoo import models


class AccountEdiFormat(models.Model):
    _inherit = 'account.edi.format'

    def _check_move_configuration(self, invoice):
        """Add the pre-flight failures to the errors that block the EDI flow.

        Odoo raises these errors when the invoice is confirmed and when the EDI
        document is prepared for sending, so a failing invoice never reaches the
        ETA portal.
        """
        errors = super()._check_move_configuration(invoice)
        if self.code != 'eg_eta' or not invoice:
            return errors
        if invoice.company_id.eta_preflight_mode != 'block':
            return errors
        failures = invoice._eta_preflight_blocking_failures()
        for failure in failures:
            errors.append(
                invoice.env._("Pre-flight check - %(check)s: %(message)s", check=failure['name'], message=failure['message'])
            )
        return errors
