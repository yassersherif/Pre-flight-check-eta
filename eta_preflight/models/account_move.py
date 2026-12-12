# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command


class AccountMove(models.Model):
    _inherit = 'account.move'

    # ------------------------------------------------------------------
    # Scope and helpers
    # ------------------------------------------------------------------
    def _eta_preflight_is_in_scope(self):
        """True when this document is one the module must check."""
        self.ensure_one()
        if self.move_type not in ('out_invoice', 'out_refund'):
            return False
        if self.company_id.eta_preflight_scope == 'all':
            return True
        return 'EG' in (self.journal_id.country_code, self.company_id.country_code, self.country_code)

    def _eta_preflight_results(self):
        self.ensure_one()
        return self.env['eta.preflight.engine'].check_invoice(self)

    def _eta_preflight_blocking_failures(self):
        self.ensure_one()
        return self.env['eta.preflight.engine'].get_blocking_failures(self)

    def _eta_preflight_problems(self):
        self.ensure_one()
        return self.env['eta.preflight.engine'].get_problems(self)

    def _eta_preflight_should_block(self):
        self.ensure_one()
        return (
            self._eta_preflight_is_in_scope()
            and self.company_id.eta_preflight_mode == 'block'
            and bool(self._eta_preflight_blocking_failures())
        )

    def _eta_preflight_label(self):
        self.ensure_one()
        if self.name and self.name != '/':
            return self.name
        return self.env._(
            "%(partner)s dated %(date)s",
            partner=self.partner_id.display_name or self.env._("no customer"),
            date=self.invoice_date or self.env._("no date"),
        )

    def _eta_preflight_error_message(self, failures):
        self.ensure_one()
        lines = [
            "• %s: %s" % (failure['name'], failure['message'])
            for failure in failures
        ]
        return self.env._(
            "The pre-flight check found %(count)s problem(s) on %(invoice)s, so it cannot be confirmed or sent "
            "to the ETA yet:\n\n%(problems)s\n\n"
            "Fix them, or open the invoice and use the \"Pre-flight check\" button for the full report.",
            count=len(failures), invoice=self._eta_preflight_label(), problems="\n".join(lines),
        )

    def _eta_preflight_warn_body(self, problems):
        self.ensure_one()
        rows = ''.join(
            "<li><b>%s</b>: %s%s</li>" % (
                problem['name'],
                problem['message'],
                (" <i>%s</i>" % problem['fix']) if problem['fix'] else '',
            )
            for problem in problems
        )
        return self.env._(
            "<p>The pre-flight check for Egyptian e-invoicing found %(count)s problem(s) on %(invoice)s. "
            "The invoice was posted anyway because the mode is \"Warn only\", but the ETA may reject it:</p>"
            "<ul>%(rows)s</ul>",
            count=len(problems), invoice=self._eta_preflight_label(), rows=rows,
        )

    def _eta_preflight_raise(self, failures):
        raise UserError(self._eta_preflight_error_message(failures))

    # ------------------------------------------------------------------
    # Confirmation gate
    # ------------------------------------------------------------------
    def _post(self, soft=True):
        to_warn = []
        first_blocking = None
        for move in self:
            if not move._eta_preflight_is_in_scope():
                continue
            problems = move._eta_preflight_problems()
            if not problems:
                continue
            failures = [p for p in problems if p['status'] == 'fail' and p['severity'] == 'error']
            if failures and move.company_id.eta_preflight_mode == 'block':
                if first_blocking is None:
                    first_blocking = (move, failures)
            else:
                to_warn.append((move, problems))
        if first_blocking:
            blocking_move, failures = first_blocking
            blocking_move._eta_preflight_raise(failures)

        posted = super()._post(soft=soft)

        for move, problems in to_warn:
            if move.state == 'posted':
                move.message_post(body=move._eta_preflight_warn_body(problems))
        return posted

    # ------------------------------------------------------------------
    # Guards on the ETA actions
    # ------------------------------------------------------------------
    def _eta_preflight_guard(self):
        blocking = self.browse()
        for move in self:
            if move._eta_preflight_should_block():
                blocking |= move
        if blocking:
            failures = blocking[:1]._eta_preflight_blocking_failures()
            blocking[:1]._eta_preflight_raise(failures)

    def action_post_sign_invoices(self):
        self._eta_preflight_guard()
        parent = super()
        if hasattr(parent, 'action_post_sign_invoices'):
            return parent.action_post_sign_invoices()
        return True

    def write(self, vals):
        # The ETA signing action stamps the signing time right before it builds
        # and signs the document. Guarding that write blocks the signing even
        # when the Egyptian localization is loaded after this module.
        if vals.get('l10n_eg_signing_time'):
            self._eta_preflight_guard()
        return super().write(vals)

    def button_process_edi_web_services(self):
        self._eta_preflight_guard()
        return super().button_process_edi_web_services()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_eta_preflight_check(self):
        """Run the checks and open the report (one invoice or a selection)."""
        moves = self.filtered(lambda move: move.move_type in ('out_invoice', 'out_refund'))
        if not moves:
            raise UserError(self.env._(
                "The pre-flight check only applies to customer invoices, credit notes and debit notes."
            ))
        run = self.env['eta.preflight.run'].create({
            'move_ids': [Command.set(moves.ids)],
            'mode': moves[:1].company_id.eta_preflight_mode,
        })
        engine = self.env['eta.preflight.engine']
        vals_list = []
        for move in moves:
            for sequence, result in enumerate(engine.check_invoice(move), start=1):
                vals_list.append({
                    'run_id': run.id,
                    'move_id': move.id,
                    'sequence': sequence,
                    'rule_code': result['code'],
                    'rule_name': result['name'],
                    'status': result['status'],
                    'severity': result['severity'],
                    'message': result['message'],
                    'fix': result['fix'],
                })
        if vals_list:
            self.env['eta.preflight.line'].create(vals_list)
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Pre-flight check"),
            'res_model': 'eta.preflight.run',
            'res_id': run.id,
            'view_mode': 'form',
            'target': 'new',
        }
