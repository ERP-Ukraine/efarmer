# See LICENSE file for full copyright and licensing details.

from datetime import timedelta
from unittest.mock import patch as mock_patch

from odoo import fields
from odoo.tests import tagged
from odoo.tools import mute_logger

from .init_integration_shopify import IntegrationShopifyBase
from .patch import ShopifyAPIClientPatchTest
from ..shopify.resources.order_refund import Refund
from ..models.sale_integration import PENDING_REFUND_MAX_AGE_DAYS


EXTERNAL_ORDER_ID = '18919000506660'
SALE_LINE_ID = '50750246289700'
SALE_TXN_ID = '20781096206628'
REFUND_ID = '900000000001'
REFUND_TXN_ID = '900000000002'
OTHER_REFUND_ID = '900000000011'
OTHER_REFUND_TXN_ID = '900000000012'
RETURN_ID = '900000000021'


@tagged('post_install', '-at_install', 'test_shopify_pending_refund_refresh')
class TestShopifyPendingRefundRefresh(IntegrationShopifyBase):
    """Shopify Payments keeps a refund transaction `pending` for about a day and sends no event when it completes.

    The refund must not be processed meanwhile (its amount is not final, and a processed refund is not read again),
    and the periodic task "Refresh Pending Refunds" must bring in the refunds Shopify has completed since.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.integration.write({'enable_returns_refunds_sync': True})

    def setUp(self):
        super().setUp()

        partner = self.env['res.partner'].with_company(self.company).create({'name': 'Pending Refund Customer'})
        self.order = self.env['sale.order'].with_company(self.company).create({
            'partner_id': partner.id,
            'integration_id': self.integration.id,
            'order_line': [(0, 0, {
                'product_id': self.product1.id,
                'product_uom_qty': 1,
                'price_unit': 46.0,
                'integration_external_id': SALE_LINE_ID,
            })],
        })
        self.order.action_confirm()
        self.env['external.order.return'].create({
            'external_str_id': RETURN_ID,
            'erp_order_id': self.order.id,
        })

    def _refund_data(self, refund_id, transaction_id, status, total=0.0, with_return=False):
        """A refund and its only refund transaction, as the connector reads them from Shopify."""
        date = fields.Datetime.now().strftime('%Y-%m-%dT%H:%M:%SZ')

        refund = {
            'external_str_id': refund_id,
            'total_refunded_amount': total,
            'currency_code': 'PLN',
            'note': '',
            'created_at_external': date,
            'linked_return_str_id': RETURN_ID if with_return else '',
            'lines': [{
                'external_line_str_id': SALE_LINE_ID,
                'quantity': 1,
                'restock_type': 'no_restock',
                'external_location_str_id': '',
                'original_unit_price': 46.0,
                'subtotal': 46.0,
                'total_tax': 0.0,
                'currency_code': 'PLN',
                'external_sku': '',
            }],
            'transaction_str_ids': [transaction_id],
        }
        transaction = {
            'name': f'[ID={transaction_id}] shopify_payments',
            'kind': 'refund',
            'amount': 46.0,
            'gateway': 'shopify-payment-shopify_payments',
            'currency': 'PLN',
            'external_str_id': transaction_id,
            'external_status': status,
            'external_order_str_id': EXTERNAL_ORDER_ID,
            'external_parent_str_id': SALE_TXN_ID,
            'external_process_date': date,
            'transaction': '#1.1',
        }

        return {'order_refund': refund, 'payment_transactions': [transaction]}

    def _apply(self, *items):
        self.order._apply_values_from_external({
            'order_refunds': [x['order_refund'] for x in items],
            'payment_transactions': [t for x in items for t in x['payment_transactions']],
        })

    def _patch_store(self, answer):
        """Make Shopify answer the refund query with the given refunds; return the list of asked refund ids."""
        asked = []

        def receive_refunds(adapter, refund_ids):
            asked.append(sorted(refund_ids))
            return answer

        self.patch(ShopifyAPIClientPatchTest, 'receive_refunds', receive_refunds)

        return asked

    @mute_logger('odoo.addons.integration.models.external.external_order_resource')
    def test_refund_waits_while_its_transaction_is_pending(self):
        for with_return in (False, True):
            with self.subTest(with_return=with_return):
                self.order.external_refund_ids.unlink()
                self._apply(self._refund_data(REFUND_ID, REFUND_TXN_ID, 'pending', with_return=with_return))
                refund = self.order.external_refund_ids

                # A zero refund with a return is a "refund later" placeholder, which is skipped for good: not this one
                self.assertTrue(refund.is_ecommerce_ok)
                self.assertFalse(refund.is_placeholder)
                result, _ids = refund.validate()
                self.assertFalse(result)
                self.assertEqual(refund.internal_status, 'draft')
                self.assertIn('E526', refund.internal_info)

                self._apply(self._refund_data(
                    REFUND_ID, REFUND_TXN_ID, 'success', total=46.0, with_return=with_return,
                ))
                refund.validate()
                self.assertNotIn('E526', refund.internal_info or '')

    def test_task_applies_only_refunds_that_are_no_longer_pending(self):
        self._apply(
            self._refund_data(REFUND_ID, REFUND_TXN_ID, 'pending'),
            self._refund_data(OTHER_REFUND_ID, OTHER_REFUND_TXN_ID, 'pending'),
        )
        asked = self._patch_store([
            self._refund_data(REFUND_ID, REFUND_TXN_ID, 'success', total=46.0),
            # Shopify may already report the part that is paid
            self._refund_data(OTHER_REFUND_ID, OTHER_REFUND_TXN_ID, 'pending', total=10.0),
        ])
        enqueued = []
        self.patch(type(self.order), '_enqueue_external_entities_processing', lambda rec: enqueued.append(rec.id))

        self.assertTrue(self.integration._periodic_refresh_pending_refunds())

        self.assertEqual(asked, [[REFUND_ID, OTHER_REFUND_ID]], 'One request for all the waiting refunds')
        refunds = self.order.external_refund_ids
        completed = refunds.filtered(lambda x: x.external_str_id == REFUND_ID)
        waiting = refunds - completed
        self.assertEqual(completed.total_refunded_amount, 46.0)
        self.assertEqual(completed.transaction_ids.external_status, 'success')
        self.assertEqual(waiting.total_refunded_amount, 0.0)
        self.assertEqual(waiting.transaction_ids.external_status, 'pending')
        self.assertEqual(enqueued, self.order.ids, 'The standard processing of the order is queued once')

    def test_task_does_not_ask_shopify_without_a_reason(self):
        self._apply(self._refund_data(REFUND_ID, REFUND_TXN_ID, 'pending'))
        asked = self._patch_store([])

        # The store does not sync refunds
        self.integration.enable_returns_refunds_sync = False
        self.assertFalse(self.integration._periodic_refresh_pending_refunds())

        # The wait is over the age limit
        self.integration.enable_returns_refunds_sync = True
        long_ago = fields.Datetime.now() - timedelta(days=PENDING_REFUND_MAX_AGE_DAYS + 1)
        self.env.cr.execute(
            'UPDATE external_order_transaction SET create_date = %s WHERE erp_order_id = %s',
            [long_ago, self.order.id],
        )
        self.env.invalidate_all()
        self.integration._periodic_refresh_pending_refunds()

        self.assertFalse(asked)

    def test_receive_refunds_reads_refunds_with_their_transactions(self):
        money = {'shopMoney': {'amount': '46.00', 'currencyCode': 'PLN'}}
        answer = {'data': {'nodes': [{
            'id': f'gid://shopify/Refund/{REFUND_ID}',
            'createdAt': '2026-12-14T10:00:00Z',
            'note': None,
            'totalRefundedSet': money,
            'refundLineItems': {'edges': []},
            'refundShippingLines': {'edges': []},
            'transactions': {'edges': [{'node': {
                'id': f'gid://shopify/OrderTransaction/{REFUND_TXN_ID}',
                'order': {'id': f'gid://shopify/Order/{EXTERNAL_ORDER_ID}'},
                'paymentId': 'r1.1',
                'kind': 'REFUND',
                'status': 'SUCCESS',
                'gateway': 'shopify_payments',
                'amountSet': money,
                'parentTransaction': {'id': f'gid://shopify/OrderTransaction/{SALE_TXN_ID}'},
                'processedAt': '2026-12-14T10:01:00Z',
            }}]},
            'return': None,
        }, None]}}  # Shopify answers null for an id it does not know

        with mock_patch.object(Refund, 'execute', lambda *args, **kwargs: answer):
            result = self.integration.adapter.receive_refunds([REFUND_ID, '1'])

        self.assertEqual(len(result), 1)
        refund, transaction = result[0]['order_refund'], result[0]['payment_transactions'][0]
        self.assertEqual((refund['external_str_id'], refund['total_refunded_amount']), (REFUND_ID, 46.0))
        self.assertEqual(refund['transaction_str_ids'], [REFUND_TXN_ID])
        # What the refund keeps from the transaction when it is applied alone
        self.assertEqual(transaction['transaction'], 'r1.1')
        self.assertEqual(transaction['external_order_str_id'], EXTERNAL_ORDER_ID)
        self.assertEqual(transaction['external_status'], 'success')
