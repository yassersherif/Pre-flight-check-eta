# -*- coding: utf-8 -*-
import unittest
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestEtaPreflight(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            'eta_preflight_mode': 'block',
            'eta_preflight_scope': 'all',
            'vat': '123456789',
            'street': '12 Ahmed Orabi Street',
            'city': 'Tanta',
            'zip': '31111',
        })
        cls.egypt = cls.env.ref('base.eg')
        cls.state = cls.env['res.country.state'].search([('country_id', '=', cls.egypt.id)], limit=1)
        cls.has_eta = 'l10n_eg_branch_identifier' in cls.env['account.journal']._fields
        cls.has_building_no = 'l10n_eg_building_no' in cls.env['res.partner']._fields
        company_vals = {'country_id': cls.egypt.id, 'state_id': cls.state.id}
        if cls.has_building_no:
            company_vals['l10n_eg_building_no'] = '12'
        cls.company.partner_id.write(company_vals)

        cls.journal = cls.env['account.journal'].search(
            [('type', '=', 'sale'), ('company_id', '=', cls.company.id)], limit=1)
        cls.tax = cls.env['account.tax'].create({
            'name': 'VAT 14% test',
            'amount': 14.0,
            'amount_type': 'percent',
            'type_tax_use': 'sale',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Pre-flight test product',
            'type': 'service',
            'list_price': 100.0,
            'barcode': '6221031000091',
            'taxes_id': [(6, 0, cls.tax.ids)],
        })
        partner_vals = {
            'country_id': cls.egypt.id,
            'state_id': cls.state.id,
            'city': 'Tanta',
            'street': '5 El Geish Street',
        }
        if cls.has_building_no:
            partner_vals['l10n_eg_building_no'] = '5'
        cls.customer = cls.env['res.partner'].create(dict(
            partner_vals, name='Pre-flight customer', is_company=True, vat='987654321'))
        cls.customer_no_vat = cls.env['res.partner'].create(dict(
            partner_vals, name='Pre-flight customer without tax id', is_company=True))

        if cls.has_eta:
            # Make the whole company ready for the ETA, so that the only
            # failures a test sees are the ones it creates on purpose.
            cls.tax.l10n_eg_eta_code = 't1_v009'
            cls.env.ref('uom.product_uom_unit').l10n_eg_unit_code_id = cls.env['l10n_eg_edi.uom.code'].search(
                [('code', '=', 'EA')], limit=1)
            cls.branch = cls.env['res.partner'].create({
                'name': 'Pre-flight test branch',
                'is_company': True,
                'vat': '123456789',
                'country_id': cls.egypt.id,
                'state_id': cls.state.id,
                'city': 'Tanta',
                'street': '12 Ahmed Orabi Street',
                'l10n_eg_building_no': '12',
            })
            cls.journal.write({
                'l10n_eg_branch_id': cls.branch.id,
                'l10n_eg_branch_identifier': '0',
                'l10n_eg_activity_type_id': cls.env['l10n_eg_edi.activity.type'].search([], limit=1).id,
            })

    def _invoice(self, partner=None, invoice_date=None, move_type='out_invoice'):
        return self.env['account.move'].create({
            'move_type': move_type,
            'partner_id': (partner or self.customer).id,
            'journal_id': self.journal.id,
            'invoice_date': invoice_date or fields.Date.context_today(self.env.user),
            'invoice_line_ids': [(0, 0, {
                'product_id': self.product.id,
                'quantity': 1,
                'price_unit': 100.0,
                'tax_ids': [(6, 0, self.tax.ids)],
            })],
        })

    def _results(self, invoice):
        return {r['code']: r for r in self.env['eta.preflight.engine'].check_invoice(invoice)}

    # ------------------------------------------------------------------
    # Blocking behaviour
    # ------------------------------------------------------------------
    def test_clean_invoice_is_not_blocked(self):
        invoice = self._invoice()
        invoice.action_post()
        self.assertEqual(invoice.state, 'posted')

    def test_missing_customer_tax_id_blocks(self):
        invoice = self._invoice(partner=self.customer_no_vat)
        with self.assertRaises(UserError):
            invoice.action_post()
        self.assertEqual(invoice.state, 'draft')
        self.assertEqual(self._results(invoice)['receiver_vat_required']['status'], 'fail')

    def test_future_invoice_date_blocks(self):
        invoice = self._invoice(invoice_date=fields.Date.context_today(self.env.user) + timedelta(days=5))
        with self.assertRaises(UserError):
            invoice.action_post()
        self.assertEqual(self._results(invoice)['invoice_date_future']['status'], 'fail')

    def test_warn_mode_posts_and_reports_in_chatter(self):
        # A future invoice date is a check only this module performs, so the
        # invoice can be posted in "warn only" mode on any database.
        self.company.eta_preflight_mode = 'warn'
        invoice = self._invoice(invoice_date=fields.Date.context_today(self.env.user) + timedelta(days=5))
        invoice.action_post()
        self.assertEqual(invoice.state, 'posted')
        self.assertTrue(any('pre-flight' in body for body in invoice.message_ids.mapped('body')))

    def test_vendor_bill_is_out_of_scope(self):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.customer.id,
            'invoice_date': fields.Date.context_today(self.env.user),
            'invoice_line_ids': [(0, 0, {'name': 'Paper', 'quantity': 1, 'price_unit': 100.0})],
        })
        self.assertFalse(bill._eta_preflight_is_in_scope())
        bill.action_post()
        self.assertEqual(bill.state, 'posted')

    # ------------------------------------------------------------------
    # Report
    # ------------------------------------------------------------------
    def test_report_lists_problems(self):
        invoice = self._invoice(partner=self.customer_no_vat)
        action = invoice.action_eta_preflight_check()
        run = self.env['eta.preflight.run'].browse(action['res_id'])
        self.assertEqual(run.result, 'problems')
        self.assertTrue(run.blocking)
        self.assertGreaterEqual(run.error_count, 1)
        self.assertIn('receiver_vat_required', run.problem_line_ids.mapped('rule_code'))

    def test_report_on_a_clean_invoice(self):
        invoice = self._invoice()
        action = invoice.action_eta_preflight_check()
        run = self.env['eta.preflight.run'].browse(action['res_id'])
        self.assertEqual(run.error_count, 0)
        self.assertFalse(run.blocking)

    def test_every_rule_returns_a_result(self):
        invoice = self._invoice()
        results = self.env['eta.preflight.engine'].check_invoice(invoice)
        self.assertEqual(len(results), len(self.env['eta.preflight.engine'].get_rules()))
        for result in results:
            self.assertIn(result['status'], ('pass', 'fail', 'warn', 'skip'))
            self.assertTrue(result['name'])

    # ------------------------------------------------------------------
    # Behaviour that depends on the Egyptian localization
    # ------------------------------------------------------------------
    def test_eta_checks_are_skipped_without_the_localization(self):
        if self.has_eta:
            raise unittest.SkipTest("l10n_eg_edi_eta is installed")
        results = self._results(self._invoice())
        self.assertEqual(results['journal_eta_config']['status'], 'skip')
        self.assertEqual(results['eta_json_complete']['status'], 'skip')
        self.assertEqual(results['line_item_code']['status'], 'skip')

    def test_eta_document_is_built_for_a_clean_invoice(self):
        if not self.has_eta:
            raise unittest.SkipTest("l10n_eg_edi_eta is not installed")
        invoice = self._invoice()
        eta_json = self.env['account.edi.format']._l10n_eg_eta_prepare_eta_invoice(invoice)
        self.assertEqual(eta_json['documentType'], 'i')
        self.assertTrue(eta_json['invoiceLines'][0]['itemCode'])
        results = self._results(invoice)
        self.assertEqual(results['eta_json_complete']['status'], 'pass')
        self.assertEqual(results['eta_json_buildable']['status'], 'pass')
        self.assertEqual(results['line_item_code']['status'], 'pass')
        self.assertEqual(results['journal_eta_config']['status'], 'pass')

    def test_missing_product_code_blocks_with_the_localization(self):
        if not self.has_eta:
            raise unittest.SkipTest("l10n_eg_edi_eta is not installed")
        self.product.barcode = False
        self.product.l10n_eg_eta_code = False
        invoice = self._invoice()
        self.assertEqual(self._results(invoice)['line_item_code']['status'], 'fail')
        with self.assertRaises(UserError):
            invoice.action_post()
