# -*- coding: utf-8 -*-
from odoo import api, fields, models


class EtaPreflightLine(models.TransientModel):
    _name = 'eta.preflight.line'
    _description = 'Pre-flight check result'
    _order = 'move_id, sequence, id'

    run_id = fields.Many2one('eta.preflight.run', string="Report", required=True, ondelete='cascade')
    move_id = fields.Many2one('account.move', string="Invoice document", required=True, ondelete='cascade')
    move_label = fields.Char(string="Invoice", compute='_compute_move_label')
    sequence = fields.Integer(default=10)
    rule_code = fields.Char(string="Check code", readonly=True)
    rule_name = fields.Char(string="Check", readonly=True)
    status = fields.Selection(
        selection=[
            ('pass', 'Passed'),
            ('fail', 'Failed'),
            ('warn', 'Warning'),
            ('skip', 'Not checked'),
        ],
        string="Result",
        readonly=True,
    )
    severity = fields.Selection(
        selection=[
            ('error', 'Blocking'),
            ('warning', 'Warning'),
        ],
        string="Severity",
        readonly=True,
    )
    message = fields.Text(string="What the check found", readonly=True)
    fix = fields.Text(string="What to fix", readonly=True)

    @api.depends('move_id', 'move_id.name', 'move_id.partner_id', 'move_id.invoice_date', 'move_id.amount_total')
    def _compute_move_label(self):
        for line in self:
            move = line.move_id
            if move.name and move.name != '/':
                line.move_label = move.name
            else:
                line.move_label = self.env._(
                    "%(partner)s - %(date)s - %(amount)s %(currency)s",
                    partner=move.partner_id.display_name or self.env._("No customer"),
                    date=move.invoice_date or self.env._("no date"),
                    amount=move.amount_total,
                    currency=move.currency_id.name or '',
                )


class EtaPreflightRun(models.TransientModel):
    _name = 'eta.preflight.run'
    _description = 'Pre-flight check report'

    move_ids = fields.Many2many('account.move', string="Invoices", readonly=True)
    line_ids = fields.One2many('eta.preflight.line', 'run_id', string="Checks", readonly=True)
    problem_line_ids = fields.One2many(
        'eta.preflight.line', 'run_id', string="Problems", readonly=True,
        domain=[('status', 'in', ('fail', 'warn'))],
    )
    mode = fields.Selection(
        selection=[
            ('block', 'Block the invoice'),
            ('warn', 'Warn only'),
        ],
        string="Mode", readonly=True,
    )
    result = fields.Selection(
        selection=[
            ('ok', 'Ready to submit'),
            ('problems', 'Problems found'),
        ],
        string="Result", compute='_compute_counts',
    )
    blocking = fields.Boolean(string="Blocked", compute='_compute_counts')
    single_invoice = fields.Boolean(string="One invoice", compute='_compute_counts')
    error_count = fields.Integer(string="Failed checks", compute='_compute_counts')
    warning_count = fields.Integer(string="Warnings", compute='_compute_counts')
    pass_count = fields.Integer(string="Passed checks", compute='_compute_counts')
    skip_count = fields.Integer(string="Not checked", compute='_compute_counts')
    summary = fields.Text(string="Summary", compute='_compute_counts')

    @api.depends('line_ids.status', 'line_ids.severity', 'mode', 'move_ids')
    def _compute_counts(self):
        for run in self:
            lines = run.line_ids
            errors = lines.filtered(lambda l: l.status == 'fail' and l.severity == 'error')
            warnings = lines.filtered(lambda l: l.status == 'warn')
            run.error_count = len(errors)
            run.warning_count = len(warnings)
            run.pass_count = len(lines.filtered(lambda l: l.status == 'pass'))
            run.skip_count = len(lines.filtered(lambda l: l.status == 'skip'))
            run.result = 'problems' if (errors or warnings) else 'ok'
            run.blocking = bool(errors) and run.mode == 'block'
            run.single_invoice = len(run.move_ids) <= 1
            run.summary = run._build_summary(errors, warnings)

    def _build_summary(self, errors, warnings):
        self.ensure_one()
        invoice_count = len(self.move_ids)
        if not errors and not warnings:
            return self.env._("All checks passed on %s invoice(s). Nothing to fix.", invoice_count)
        parts = []
        if errors:
            if self.mode == 'block':
                parts.append(self.env._(
                    "%(count)s blocking problem(s) found. The invoice cannot be confirmed or sent to the ETA "
                    "until they are fixed.", count=len(errors)))
            else:
                parts.append(self.env._(
                    "%(count)s blocking problem(s) found. The mode is 'Warn only', so the invoice can still be "
                    "confirmed and sent, but the ETA may reject it.", count=len(errors)))
        if warnings:
            parts.append(self.env._("%s warning(s) worth checking before submission.", len(warnings)))
        return ' '.join(parts)
