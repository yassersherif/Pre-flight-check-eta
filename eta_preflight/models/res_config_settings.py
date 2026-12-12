# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    eta_preflight_mode = fields.Selection(
        related='company_id.eta_preflight_mode',
        readonly=False,
        string="Pre-flight check mode",
    )
    eta_preflight_scope = fields.Selection(
        related='company_id.eta_preflight_scope',
        readonly=False,
        string="Pre-flight check scope",
    )
