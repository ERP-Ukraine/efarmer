# See LICENSE file for full copyright and licensing details.

from unittest.mock import patch

from odoo.tests import tagged

from .config.returns_refunds_base import ReturnsRefundsAccountingTestBase


@tagged('post_install', '-at_install', 'test_external_order_transaction')
class TestExternalOrderTransaction(ReturnsRefundsAccountingTestBase):
    """Applying external payment transactions to the order invoice."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.integration = cls._create_test_integration(
            'Transaction Test Integration',
            enable_returns_refunds_sync=False,
        )
        external_payment_method = cls.env['integration.sale.order.payment.method.external'].create({
            'integration_id': cls.integration.id,
            'code': 'test-gateway',
            'name': 'Test Gateway',
            'payment_journal_id': cls.bank_journal.id,
        })
        cls.env['integration.sale.order.payment.method.mapping'].create({
            'integration_id': cls.integration.id,
            'external_payment_method_id': external_payment_method.id,
            'payment_method_id': cls.env['sale.order.payment.method'].create({'name': 'Test Gateway'}).id,
        })
        cls.product = cls.env['product.product'].with_company(cls.company).create({
            'name': 'Transaction Test Product',
            'type': 'service',
            'invoice_policy': 'order',
            'taxes_id': [(5, 0, 0)],
        })

    def _create_transaction(self, order, external_str_id, amount):
        return self.env['external.order.transaction'].create({
            'erp_order_id': order.id,
            'external_str_id': external_str_id,
            'external_status': 'success',
            'kind': 'sale',
            'amount': str(amount),
            'currency': order.currency_id.name,
            'gateway': 'test-gateway',
        })

    def _create_order(self, *prices):
        # Enterprise `accountant` behaviour: no outstanding account -> the payment creates no journal entry.
        self.bank_journal.inbound_payment_method_line_ids.payment_account_id = False
        order = self.env['sale.order'].with_company(self.company).create({
            'partner_id': self.partner.id,
            'integration_id': self.integration.id,
            'company_id': self.company.id,
            'order_line': [
                (0, 0, {'product_id': self.product.id, 'price_unit': price, 'tax_ids': [(5, 0, 0)]})
                for price in prices
            ],
        })
        order.action_confirm()

        return order

    def test_transactions_applied_to_in_payment_invoice_with_amount_left(self):
        """Payments without a journal entry leave the invoice 'in_payment' with its full residual. Further
        transactions apply until those payments cover it, and are skipped after that."""
        order = self._create_order(100.0)
        invoice = order._create_invoices()
        invoice.action_post()

        with patch.object(type(invoice), '_get_invoice_in_payment_state', return_value='in_payment'):
            first, second, extra = (
                self._create_transaction(order, ext_id, amount)
                for ext_id, amount in (('tx-1', 60.0), ('tx-2', 40.0), ('tx-3', 10.0))
            )
            first._validate()
            self.assertEqual(invoice.payment_state, 'in_payment')

            second._validate()
            extra._validate()

        self.assertTrue(second.is_done)
        self.assertEqual(second.payment_ids.amount, 40.0)
        self.assertEqual(extra.internal_status, 'skipped')
        self.assertEqual(invoice.invoice_amount_to_pay, 0.0)

    def test_unpaid_invoice_preferred_over_in_payment_invoice(self):
        """An 'in_payment' invoice is left out while the order has an unpaid one: with both, the wizard would
        pay each residual in full instead of the transaction amount."""
        order = self._create_order(100.0, 100.0)
        first_invoice = order._create_invoices()
        first_invoice.invoice_line_ids[1:].unlink()
        first_invoice.action_post()

        with patch.object(type(first_invoice), '_get_invoice_in_payment_state', return_value='in_payment'):
            self._create_transaction(order, 'tx-1', 60.0)._validate()
            second_invoice = order._create_invoices()
            second_invoice.action_post()

            transaction = self._create_transaction(order, 'tx-2', 80.0)
            transaction._validate()

        self.assertEqual(transaction.payment_ids.mapped('amount'), [80.0])
        self.assertEqual(first_invoice.invoice_amount_to_pay, 40.0)
        self.assertEqual(second_invoice.invoice_amount_to_pay, 20.0)

    def test_transaction_applied_to_one_of_several_in_payment_invoices(self):
        """With several 'in_payment' invoices and no unpaid one, the transaction pays one of them by its amount."""
        order = self._create_order(100.0, 100.0)
        first_invoice = order._create_invoices()
        first_invoice.invoice_line_ids[1:].unlink()
        first_invoice.action_post()

        with patch.object(type(first_invoice), '_get_invoice_in_payment_state', return_value='in_payment'):
            self._create_transaction(order, 'tx-1', 60.0)._validate()
            second_invoice = order._create_invoices()
            second_invoice.action_post()
            self._create_transaction(order, 'tx-2', 60.0)._validate()

            transaction = self._create_transaction(order, 'tx-3', 30.0)
            transaction._validate()

        self.assertEqual(transaction.payment_ids.mapped('amount'), [30.0])
        self.assertEqual(sorted(x.invoice_amount_to_pay for x in first_invoice | second_invoice), [10.0, 40.0])
