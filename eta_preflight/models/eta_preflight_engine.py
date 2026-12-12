# -*- coding: utf-8 -*-
"""Pre-flight validation engine for Egyptian e-invoices.

Every check is a method that returns a dict:

    {'status': 'pass' | 'fail' | 'warn' | 'skip', 'message': str, 'fix': str}

The rules are grounded on:

* the ETA eInvoicing document structure (Invoice v1.0 / Credit Note v1.0 /
  Export Invoice v1.0) published in the Egyptian eInvoicing & eReceipt SDK;
* the validation Odoo itself applies in ``l10n_eg_edi_eta``
  (``account.edi.format._check_move_configuration``) and the data it puts in
  the ETA JSON document (``_l10n_eg_eta_prepare_eta_invoice``);
* the Odoo 19 documentation page "Egypt - Fiscal Localization".

A check never raises: a check that cannot run is reported as a warning so the
standard invoicing flow is never broken by this module.
"""

import logging
import re

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

# Egyptian tax registration number: 9 digits.
EG_VAT_RE = re.compile(r'^\d{9}$')
# Egyptian national ID of a natural person: 14 digits.
EG_NATIONAL_ID_RE = re.compile(r'^\d{14}$')
# GS1 / EGS item codes are numeric; GS1 GTIN is 8, 12, 13 or 14 digits.
ITEM_CODE_RE = re.compile(r'^\d{8,14}$')
# Odoo stores the ETA tax code as "<tax type>_<sub type>", e.g. "t1_v009".
TAX_CODE_RE = re.compile(r'^[A-Za-z]\d{1,2}_[A-Za-z]{1,4}\d{2,3}$')

# (code, label, severity, method, needs the Egyptian localization)
RULES = [
    # --- issuer (the company / the branch) -------------------------------
    ('issuer_name', "Issuer name", 'error', '_check_issuer_name', False),
    ('issuer_vat', "Company tax ID", 'error', '_check_issuer_vat', False),
    ('issuer_address', "Issuer address", 'error', '_check_issuer_address', False),
    ('journal_eta_config', "Journal ETA settings", 'error', '_check_journal_eta_config', True),
    ('branch_is_company', "Branch is a company", 'error', '_check_branch_is_company', True),
    # --- document header -------------------------------------------------
    ('document_type', "Document type", 'error', '_check_document_type', False),
    ('invoice_date', "Invoice date", 'error', '_check_invoice_date', False),
    ('invoice_date_future', "Invoice date is not in the future", 'error', '_check_invoice_date_future', False),
    ('invoice_number', "Invoice number", 'error', '_check_invoice_number', False),
    ('invoice_number_unique', "Invoice number is unique", 'warning', '_check_invoice_number_unique', False),
    ('currency', "Currency and exchange rate", 'error', '_check_currency', False),
    ('invoice_total', "Invoice total", 'error', '_check_invoice_total', False),
    # --- invoice lines ---------------------------------------------------
    ('line_count', "At least one invoice line", 'error', '_check_line_count', False),
    ('line_description', "Line descriptions", 'error', '_check_line_description', False),
    ('line_quantity', "Line quantities", 'error', '_check_line_quantity', False),
    ('line_price', "Line unit prices", 'warning', '_check_line_price', False),
    ('line_discount', "Line discounts", 'error', '_check_line_discount', False),
    ('line_unit_code', "Unit of measure code", 'error', '_check_line_unit_code', True),
    ('line_item_code', "Product EGS/GS1 code", 'error', '_check_line_item_code', True),
    ('line_item_code_format', "Product code format", 'warning', '_check_line_item_code_format', True),
    ('line_tax_code', "Tax ETA code", 'error', '_check_line_tax_code', True),
    ('document_taxes', "Taxes on the document", 'error', '_check_document_taxes', False),
    # --- receiver (the customer) -----------------------------------------
    ('receiver_present', "Customer", 'error', '_check_receiver_present', False),
    ('receiver_name', "Customer name", 'error', '_check_receiver_name', False),
    ('receiver_address', "Customer address", 'error', '_check_receiver_address', False),
    ('receiver_vat_required', "Customer tax ID", 'error', '_check_receiver_vat_required', False),
    ('receiver_vat_format', "Customer tax ID format", 'warning', '_check_receiver_vat_format', False),
    ('receiver_not_issuer', "Customer is not the issuer", 'error', '_check_receiver_not_issuer', False),
    # --- export and credit notes -----------------------------------------
    ('export_delivery_date', "Delivery date (export)", 'error', '_check_export_delivery_date', True),
    ('export_weight', "Product weight (export)", 'error', '_check_export_weight', True),
    ('credit_note_origin', "Credit note origin", 'error', '_check_credit_note_origin', False),
    ('credit_note_reference', "Credit note reference", 'warning', '_check_credit_note_reference', True),
    # --- the document Odoo would actually send ---------------------------
    ('eta_json_buildable', "ETA document generation", 'error', '_check_eta_json_buildable', True),
    ('eta_json_complete', "ETA document fields", 'error', '_check_eta_json_complete', True),
    ('eta_json_totals', "ETA document totals", 'warning', '_check_eta_json_totals', True),
]


class EtaPreflightEngine(models.AbstractModel):
    _name = 'eta.preflight.engine'
    _description = "Pre-flight check engine for Egyptian e-invoices"

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    @api.model
    def get_rules(self):
        return [
            {'code': code, 'name': name, 'severity': severity, 'method': method, 'eta_only': eta_only}
            for (code, name, severity, method, eta_only) in RULES
        ]

    @api.model
    def check_invoice(self, move):
        """Run every check on ``move`` and return the list of results."""
        ctx = self._prepare_context(move)
        results = []
        for rule in self.get_rules():
            if rule['eta_only'] and not ctx['eta']:
                result = self._skip(
                    "Not checked: the Egyptian e-invoicing module (l10n_eg_edi_eta) is not installed."
                )
            else:
                try:
                    result = getattr(self, rule['method'])(move, ctx) or self._ok()
                except Exception as error:  # noqa: BLE001 - a check must never break invoicing
                    _logger.warning("eta_preflight: check %s failed on %s", rule['code'], move.display_name, exc_info=True)
                    result = self._warn(
                        "This check could not run on this invoice: %s" % error,
                        "Report this message if it keeps happening.",
                    )
            results.append({
                'code': rule['code'],
                'name': rule['name'],
                'severity': rule['severity'],
                'status': result['status'],
                'message': result.get('message') or '',
                'fix': result.get('fix') or '',
            })
        return results

    @api.model
    def get_blocking_failures(self, move):
        return [r for r in self.check_invoice(move) if r['status'] == 'fail' and r['severity'] == 'error']

    @api.model
    def get_problems(self, move):
        return [r for r in self.check_invoice(move) if r['status'] in ('fail', 'warn')]

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _ok(self, message=''):
        return {'status': 'pass', 'message': message, 'fix': ''}

    def _fail(self, message, fix=''):
        return {'status': 'fail', 'message': message, 'fix': fix}

    def _warn(self, message, fix=''):
        return {'status': 'warn', 'message': message, 'fix': fix}

    def _skip(self, message):
        return {'status': 'skip', 'message': message, 'fix': ''}

    def _normalize_vat(self, vat):
        return re.sub(r'[^0-9A-Za-z]', '', vat or '').upper()

    def _line_label(self, line, index):
        return line.product_id.display_name or line.name or "line %s" % (index + 1)

    def _prepare_context(self, move):
        eta = 'l10n_eg_branch_identifier' in self.env['account.journal']._fields
        journal = move.journal_id
        lines = move.invoice_line_ids.filtered(lambda line: line.display_type == 'product')
        ctx = {
            'eta': eta,
            'journal': journal,
            'company': move.company_id,
            'partner': move.partner_id,
            'lines': lines,
            'today': fields.Date.context_today(move),
            'eta_json': None,
            'eta_json_error': None,
            'eta_json_loaded': False,
        }
        if eta:
            ctx['branch'] = journal.l10n_eg_branch_id or move.company_id.partner_id
            ctx['document_type'] = move._get_l10n_eg_eta_document_type()
            ctx['is_export'] = move._l10n_eg_eta_is_export()
            ctx['partner_type'] = self.env['account.edi.format']._l10n_eg_get_partner_tax_type(move.partner_id)
            ctx['threshold'] = move.company_id.l10n_eg_invoicing_threshold
        else:
            ctx['branch'] = move.company_id.partner_id
            ctx['document_type'] = {'out_invoice': 'i', 'out_refund': 'c'}.get(move.move_type, '')
            ctx['is_export'] = (move.partner_id.country_id.code or 'EG') != 'EG'
            ctx['partner_type'] = 'B' if move.partner_id.is_company else 'P'
            ctx['threshold'] = 0.0
        return ctx

    def _get_eta_json(self, move, ctx):
        """Build the ETA document Odoo would send, and remember any error."""
        if ctx['eta_json_loaded']:
            return ctx['eta_json']
        ctx['eta_json_loaded'] = True
        try:
            ctx['eta_json'] = self.env['account.edi.format']._l10n_eg_eta_prepare_eta_invoice(move)
        except Exception as error:  # noqa: BLE001
            ctx['eta_json_error'] = error
            _logger.debug("eta_preflight: could not build the ETA document of %s", move.display_name, exc_info=True)
        return ctx['eta_json']

    # ------------------------------------------------------------------
    # Issuer (company / branch)
    # ------------------------------------------------------------------
    def _check_issuer_name(self, move, ctx):
        if not (ctx['branch'].name or '').strip():
            return self._fail(
                "The issuer name is empty.",
                "Fill in the name of the company or of the branch contact.",
            )
        return self._ok()

    def _check_issuer_vat(self, move, ctx):
        vat = self._normalize_vat(ctx['branch'].vat)
        if not vat:
            return self._fail(
                "The company tax registration number (Tax ID) is empty.",
                "Set the Tax ID on the branch contact, or on the company if the journal has no branch.",
            )
        if not EG_VAT_RE.match(vat):
            return self._fail(
                "The company tax registration number \"%s\" is not a 9-digit Egyptian registration number." % vat,
                "Use the 9-digit registration number shown on the ETA taxpayer profile.",
            )
        return self._ok()

    def _check_issuer_address(self, move, ctx):
        partner = ctx['branch']
        missing = []
        if not partner.country_id:
            missing.append("country")
        elif partner.country_id.code != 'EG':
            missing.append("country is not Egypt (EG)")
        if not partner.state_id:
            missing.append("governorate")
        if not partner.city:
            missing.append("city")
        if not partner.street:
            missing.append("street")
        if ctx['eta'] and not partner.l10n_eg_building_no:
            missing.append("building number")
        if missing:
            return self._fail(
                "The issuer address is incomplete: %s." % ", ".join(missing),
                "Complete the address of the branch contact (or of the company if the journal has no branch).",
            )
        return self._ok()

    def _check_journal_eta_config(self, move, ctx):
        journal = ctx['journal']
        missing = []
        if not journal.l10n_eg_branch_id:
            missing.append("Branch")
        if not journal.l10n_eg_branch_identifier:
            missing.append("ETA Branch ID (use 0 when you have a single branch)")
        if not journal.l10n_eg_activity_type_id:
            missing.append("ETA Activity Code")
        if missing:
            return self._fail(
                "The sales journal is missing ETA settings: %s." % ", ".join(missing),
                "Open the journal (Accounting > Configuration > Journals), Advanced Settings, and fill in the "
                "Egyptian ETA settings.",
            )
        return self._ok()

    def _check_branch_is_company(self, move, ctx):
        branch = ctx['journal'].l10n_eg_branch_id
        if not branch:
            return self._skip("No branch contact set on the journal.")
        if not branch.is_company:
            return self._fail(
                "The branch contact \"%s\" is an individual." % branch.display_name,
                "Create the branch as a Company contact, with its address and Tax ID.",
            )
        return self._ok()

    # ------------------------------------------------------------------
    # Document header
    # ------------------------------------------------------------------
    def _check_document_type(self, move, ctx):
        if not ctx['document_type']:
            return self._fail(
                "This document type (%s) is not an invoice, a credit note or a debit note the ETA accepts."
                % move.move_type,
                "Use a customer invoice, a credit note or a debit note.",
            )
        return self._ok()

    def _check_invoice_date(self, move, ctx):
        if not move.invoice_date:
            return self._fail(
                "The invoice date is empty.",
                "Set the invoice date; the ETA refuses a document without an issue date.",
            )
        return self._ok()

    def _check_invoice_date_future(self, move, ctx):
        if move.invoice_date and move.invoice_date > ctx['today']:
            return self._fail(
                "The invoice date (%s) is in the future." % move.invoice_date,
                "Use today's date or an earlier one; the ETA refuses a document dated in the future.",
            )
        return self._ok()

    def _check_invoice_number(self, move, ctx):
        if move.state == 'draft' and not move.name:
            return self._ok("The number is assigned when the invoice is confirmed.")
        if not move.name or move.name == '/':
            return self._fail(
                "The invoice has no number.",
                "Check the journal sequence, then confirm the invoice again.",
            )
        return self._ok()

    def _check_invoice_number_unique(self, move, ctx):
        if not move.name or move.name == '/':
            return self._skip("The invoice has no number yet.")
        duplicates = self.env['account.move'].search_count([
            ('name', '=', move.name),
            ('company_id', '=', move.company_id.id),
            ('id', '!=', move.id),
            ('state', '!=', 'cancel'),
        ])
        if duplicates:
            return self._warn(
                "Another document of this company already uses the number \"%s\"." % move.name,
                "The ETA identifies a document by its number; use a unique number.",
            )
        return self._ok()

    def _check_currency(self, move, ctx):
        if not move.currency_id:
            return self._fail("The invoice has no currency.", "Set a currency on the invoice.")
        if move.currency_id.name == 'EGP':
            return self._ok()
        rate = 0.0
        if ctx['eta']:
            rate = move._l10n_eg_edi_exchange_currency_rate()
        elif 'invoice_currency_rate' in move._fields:
            rate = move.invoice_currency_rate
        if not rate:
            return self._fail(
                "The invoice is in %s but there is no exchange rate to EGP." % move.currency_id.name,
                "Set the exchange rate of the currency (Accounting > Configuration > Currencies), then recompute "
                "the invoice.",
            )
        return self._ok()

    def _check_invoice_total(self, move, ctx):
        if move.currency_id and move.currency_id.is_zero(move.amount_total):
            return self._fail(
                "The invoice total is zero.",
                "The ETA refuses an empty document; add the lines or cancel the invoice.",
            )
        return self._ok()

    # ------------------------------------------------------------------
    # Invoice lines
    # ------------------------------------------------------------------
    def _check_line_count(self, move, ctx):
        if not ctx['lines']:
            return self._fail(
                "The invoice has no product line.",
                "Add at least one line with a product, a quantity and a price.",
            )
        return self._ok()

    def _check_line_description(self, move, ctx):
        bad = [self._line_label(line, i) for i, line in enumerate(ctx['lines']) if not (line.name or '').strip()]
        if bad:
            return self._fail(
                "%s line(s) have no description: %s." % (len(bad), ", ".join(bad[:5])),
                "Give every line a description; the ETA requires it on each line.",
            )
        return self._ok()

    def _check_line_quantity(self, move, ctx):
        bad = [self._line_label(line, i) for i, line in enumerate(ctx['lines']) if line.quantity <= 0]
        if bad:
            return self._fail(
                "%s line(s) have a quantity of zero or less: %s." % (len(bad), ", ".join(bad[:5])),
                "Set a quantity greater than zero on every line.",
            )
        return self._ok()

    def _check_line_price(self, move, ctx):
        bad = [self._line_label(line, i) for i, line in enumerate(ctx['lines']) if move.currency_id.is_zero(line.price_unit)]
        if bad:
            return self._warn(
                "%s line(s) have a unit price of zero: %s." % (len(bad), ", ".join(bad[:5])),
                "A zero price is accepted by the ETA but is often a mistake; check it.",
            )
        return self._ok()

    def _check_line_discount(self, move, ctx):
        bad = [self._line_label(line, i) for i, line in enumerate(ctx['lines']) if not (0 <= line.discount <= 100)]
        if bad:
            return self._fail(
                "%s line(s) have a discount outside 0-100%%: %s." % (len(bad), ", ".join(bad[:5])),
                "The ETA only accepts a discount rate between 0 and 100.",
            )
        return self._ok()

    def _check_line_unit_code(self, move, ctx):
        bad = [self._line_label(line, i) for i, line in enumerate(ctx['lines'])
               if not line.product_uom_id.l10n_eg_unit_code_id]
        if bad:
            return self._fail(
                "The unit of measure of %s line(s) has no ETA unit code: %s." % (len(bad), ", ".join(bad[:5])),
                "Set the ETA Unit Code on the unit of measure (Accounting > Configuration > Units of Measure).",
            )
        return self._ok()

    def _check_line_item_code(self, move, ctx):
        bad = []
        for i, line in enumerate(ctx['lines']):
            product = line.product_id
            if not (product.l10n_eg_eta_code or product.barcode):
                bad.append(self._line_label(line, i))
        if bad:
            return self._fail(
                "%s line(s) have a product with no EGS/GS1 code: %s." % (len(bad), ", ".join(bad[:5])),
                "Set the Barcode (GS1 or EGS) or the ETA Item Code on the product.",
            )
        return self._ok()

    def _check_line_item_code_format(self, move, ctx):
        bad = []
        for i, line in enumerate(ctx['lines']):
            product = line.product_id
            code = product.l10n_eg_eta_code or product.barcode
            if code and not ITEM_CODE_RE.match(code):
                bad.append("%s (%s)" % (self._line_label(line, i), code))
        if bad:
            return self._warn(
                "The product code is not a numeric GS1/EGS code on %s line(s): %s." % (len(bad), ", ".join(bad[:5])),
                "The ETA expects a numeric GS1 (8 to 14 digits) or EGS code; check the barcode of these products.",
            )
        return self._ok()

    def _check_line_tax_code(self, move, ctx):
        no_tax, bad_code = [], []
        for i, line in enumerate(ctx['lines']):
            for tax in line.tax_ids:
                code = tax.l10n_eg_eta_code or ''
                if not code:
                    no_tax.append(self._line_label(line, i))
                elif not TAX_CODE_RE.match(code):
                    bad_code.append("%s (%s)" % (tax.display_name, code))
        if no_tax:
            return self._fail(
                "%s line(s) use a tax without an ETA tax code: %s." % (len(no_tax), ", ".join(no_tax[:5])),
                "Set the ETA Code (Egypt) on the tax, or use the taxes of the Egyptian localization.",
            )
        if bad_code:
            return self._fail(
                "The ETA tax code is malformed on: %s." % ", ".join(bad_code[:5]),
                "The ETA tax code must look like T1_V009 (tax type + sub type).",
            )
        return self._ok()

    def _check_document_taxes(self, move, ctx):
        taxes = ctx['lines'].tax_ids
        if not taxes:
            return self._fail(
                "The invoice lines have no tax.",
                "The ETA needs a tax line on the document: use the 14% VAT for taxable sales, or a 0% code "
                "(T1_V003 exempt, T1_V004 not taxable) for the others.",
            )
        return self._ok()

    # ------------------------------------------------------------------
    # Receiver (customer)
    # ------------------------------------------------------------------
    def _check_receiver_present(self, move, ctx):
        if not ctx['partner']:
            return self._fail("The invoice has no customer.", "Set a customer on the invoice.")
        return self._ok()

    def _check_receiver_name(self, move, ctx):
        if not (ctx['partner'].name or '').strip():
            return self._fail("The customer name is empty.", "Fill in the customer name.")
        return self._ok()

    def _check_receiver_address(self, move, ctx):
        partner = ctx['partner']
        if not partner:
            return self._skip("The invoice has no customer.")
        missing = []
        if not partner.country_id:
            missing.append("country")
        if not partner.state_id:
            missing.append("governorate")
        if not partner.city:
            missing.append("city")
        if not partner.street:
            missing.append("street")
        if ctx['eta'] and not partner.l10n_eg_building_no:
            missing.append("building number")
        if missing:
            return self._fail(
                "The customer address is incomplete: %s." % ", ".join(missing),
                "Complete the customer address; the ETA requires it on the document.",
            )
        return self._ok()

    def _check_receiver_vat_required(self, move, ctx):
        partner = ctx['partner']
        if not partner:
            return self._skip("The invoice has no customer.")
        partner_type = ctx['partner_type']
        above_threshold = move.currency_id.compare_amounts(move.amount_total, ctx['threshold']) >= 0
        required = partner_type in ('B', 'F') or above_threshold
        if required and not self._normalize_vat(partner.vat):
            if partner_type == 'F':
                reason = "the customer is outside Egypt, so its foreign VAT ID is required"
            elif partner_type == 'B':
                reason = "the customer is a company"
            else:
                reason = "the invoice total is above the invoicing threshold (%s)" % ctx['threshold']
            return self._fail(
                "The customer tax registration number is missing, and %s." % reason,
                "Set the Tax ID on the customer. For an individual, use the national ID.",
            )
        return self._ok()

    def _check_receiver_vat_format(self, move, ctx):
        partner = ctx['partner']
        vat = self._normalize_vat(partner.vat if partner else '')
        if not vat:
            return self._skip("The customer has no tax registration number.")
        partner_type = ctx['partner_type']
        if partner_type == 'B' and not EG_VAT_RE.match(vat):
            return self._warn(
                "The customer tax registration number \"%s\" is not a 9-digit Egyptian registration number." % vat,
                "Check the Tax ID of the customer against its ETA taxpayer profile.",
            )
        if partner_type == 'P' and not EG_NATIONAL_ID_RE.match(vat):
            return self._warn(
                "The customer registration number \"%s\" is not a 14-digit national ID." % vat,
                "For an individual, the ETA expects the 14-digit national ID.",
            )
        return self._ok()

    def _check_receiver_not_issuer(self, move, ctx):
        issuer_vat = self._normalize_vat(ctx['branch'].vat)
        receiver_vat = self._normalize_vat(ctx['partner'].vat if ctx['partner'] else '')
        if issuer_vat and receiver_vat and issuer_vat == receiver_vat:
            return self._fail(
                "The customer tax registration number is the same as the company's.",
                "The ETA refuses a document where the issuer and the receiver are the same taxpayer.",
            )
        return self._ok()

    # ------------------------------------------------------------------
    # Export and credit notes
    # ------------------------------------------------------------------
    def _check_export_delivery_date(self, move, ctx):
        if not ctx['is_export']:
            return self._skip("Not an export document.")
        if not move.delivery_date:
            return self._fail(
                "The delivery date is empty on an export invoice.",
                "Set the delivery date; the ETA requires it on export documents.",
            )
        return self._ok()

    def _check_export_weight(self, move, ctx):
        if not ctx['is_export']:
            return self._skip("Not an export document.")
        bad = [self._line_label(line, i) for i, line in enumerate(ctx['lines'])
               if line.product_id.type == 'consu' and line.product_id.weight <= 0]
        if bad:
            return self._fail(
                "The product weight is zero on %s line(s) of an export invoice: %s." % (len(bad), ", ".join(bad[:5])),
                "Set a weight greater than zero on these products; the ETA requires it on export documents.",
            )
        return self._ok()

    def _check_credit_note_origin(self, move, ctx):
        if move.move_type != 'out_refund':
            return self._skip("Not a credit note.")
        origin = move.reversed_entry_id
        if not origin:
            return self._fail(
                "This credit note is not linked to the invoice it corrects.",
                "Create the credit note from the original invoice (Credit Notes button on the invoice).",
            )
        return self._ok()

    def _check_credit_note_reference(self, move, ctx):
        if move.move_type != 'out_refund':
            return self._skip("Not a credit note.")
        origin = move.reversed_entry_id
        if not origin:
            return self._skip("The credit note has no origin invoice.")
        if not origin.l10n_eg_uuid:
            return self._warn(
                "The original invoice %s has not been accepted by the ETA yet." % origin.name,
                "Submit the original invoice first; the credit note must reference it.",
            )
        return self._ok()

    # ------------------------------------------------------------------
    # The document Odoo would actually send
    # ------------------------------------------------------------------
    def _check_eta_json_buildable(self, move, ctx):
        eta_json = self._get_eta_json(move, ctx)
        if ctx['eta_json_error']:
            raw = str(ctx['eta_json_error'])
            if 'startswith' in raw:
                reason = "a product line has no EGS/GS1 item code, so Odoo cannot code the line"
            elif 'strftime' in raw:
                reason = "a date the document needs is empty"
            else:
                reason = raw
            return self._fail(
                "Odoo cannot build the ETA document for this invoice: %s." % reason,
                "Fix the data listed by the other failed checks, then run the check again.",
            )
        if not eta_json:
            return self._warn("The ETA document is empty.")
        return self._ok()

    def _check_eta_json_complete(self, move, ctx):
        eta_json = self._get_eta_json(move, ctx)
        if not eta_json:
            return self._skip("The ETA document could not be generated.")
        missing = []

        def require(value, path):
            if not value:
                missing.append(path)

        issuer = eta_json.get('issuer') or {}
        require(issuer.get('id'), "issuer.id")
        require(issuer.get('name'), "issuer.name")
        require(issuer.get('type'), "issuer.type")
        issuer_address = issuer.get('address') or {}
        for key in ('country', 'governate', 'regionCity', 'street', 'buildingNumber', 'branchID'):
            require(issuer_address.get(key), "issuer.address.%s" % key)

        receiver = eta_json.get('receiver') or {}
        require(receiver.get('type'), "receiver.type")
        require(receiver.get('name'), "receiver.name")
        receiver_address = receiver.get('address') or {}
        for key in ('country', 'governate', 'regionCity', 'street', 'buildingNumber'):
            require(receiver_address.get(key), "receiver.address.%s" % key)
        if receiver.get('type') in ('B', 'F') or move.currency_id.compare_amounts(move.amount_total, ctx['threshold']) >= 0:
            require(receiver.get('id'), "receiver.id")

        for key in ('documentType', 'documentTypeVersion', 'dateTimeIssued', 'taxpayerActivityCode'):
            require(eta_json.get(key), key)

        lines = eta_json.get('invoiceLines') or []
        if not lines:
            missing.append("invoiceLines")
        for index, line in enumerate(lines, start=1):
            for key in ('description', 'itemType', 'itemCode', 'unitType', 'unitValue', 'salesTotal', 'netTotal', 'total'):
                require(line.get(key), "invoiceLines[%s].%s" % (index, key))
            if not (line.get('unitValue') or {}).get('currencySold'):
                missing.append("invoiceLines[%s].unitValue.currencySold" % index)
            if not line.get('taxableItems'):
                missing.append("invoiceLines[%s].taxableItems" % index)

        if not eta_json.get('taxTotals'):
            missing.append("taxTotals")
        require(eta_json.get('totalAmount'), "totalAmount")

        if missing:
            return self._fail(
                "The ETA document is missing mandatory data: %s." % ", ".join(missing[:8]),
                "Fill in the missing data, then run the check again.",
            )
        return self._ok()

    def _check_eta_json_totals(self, move, ctx):
        eta_json = self._get_eta_json(move, ctx)
        if not eta_json:
            return self._skip("The ETA document could not be generated.")
        total = eta_json.get('totalAmount') or 0.0
        net = eta_json.get('netAmount') or 0.0
        if move.currency_id.compare_amounts(total, move.amount_total) != 0:
            return self._warn(
                "The total in the ETA document (%s) differs from the invoice total (%s)." % (total, move.amount_total),
                "Check the invoice lines and the taxes; the ETA compares the amounts it receives with the "
                "documents it already knows.",
            )
        if move.currency_id.compare_amounts(net, move.amount_untaxed) != 0:
            return self._warn(
                "The net amount in the ETA document (%s) differs from the invoice untaxed amount (%s)."
                % (net, move.amount_untaxed),
                "Check the invoice lines and the taxes.",
            )
        return self._ok()
