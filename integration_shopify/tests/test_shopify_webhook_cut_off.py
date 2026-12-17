# See LICENSE file for full copyright and licensing details.

from datetime import datetime
from unittest.mock import PropertyMock, patch

from odoo.tests import tagged, TransactionCase

from odoo.addons.integration_shopify.controllers.shopify_webhook import ShopifyWebhook

ORDER_ID = '1001'
BEFORE_CUT_OFF = '2026-10-01T16:48:22Z'
AFTER_CUT_OFF = '2026-12-01T09:15:00Z'


@tagged('post_install', '-at_install')
class TestShopifyWebhookCutOff(TransactionCase):
    """Order webhooks must not import an order created before the cut-off date.

    An order already in Odoo is processed as usual, whatever its creation date.
    """

    HANDLERS = (
        '_process_fulfill_order',
        '_process_partially_fulfill_order',
        '_process_pay_order',
        '_process_cancel_order',
        '_process_refund_create',
        '_process_return_event',
    )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.integration = cls.env['sale.integration'].create({
            'name': 'Webhook Cut-Off',
            'type_api': 'shopify',
            'orders_cut_off_datetime': datetime(2026, 11, 23),
            'save_log': True,
            'log_type_ids': [(6, 0, cls.env.ref('integration.integration_log_type_webhook').ids)],
        })
        cls.controller = ShopifyWebhook()

    def _count_skip_logs(self):
        return self.env['integration.logging'].search_count([
            ('integration_id', '=', self.integration.id),
            ('event_name', '=', 'order_skipped'),
        ])

    def _call(self, handler, order_exists, date_order=BEFORE_CUT_OFF):
        """Run a webhook handler; return its message and the jobs it queued."""
        model = type(self.integration)
        data = {'integration_workflow_states': ['paid', 'fulfilled'], 'date_order': date_order}
        with patch.object(model, 'is_order_import_enabled', new_callable=PropertyMock, return_value=True), \
                patch.object(model, 'is_importable_order_status', return_value=True), \
                patch.object(model, '_get_input_file', return_value=order_exists), \
                patch.object(ShopifyWebhook, '_prepare_pipeline_data', return_value=data), \
                patch.object(ShopifyWebhook, 'get_webhook_topic', return_value='RETURNS_REQUEST'), \
                patch.object(model, 'fetch_order_by_id_with_delay') as fetch_job, \
                patch.object(model, 'process_pipeline_by_id_with_delay') as pipeline_job, \
                patch.object(model, 'cancel_order_by_id_with_delay') as cancel_job:
            response = getattr(self.controller, handler).__wrapped__(self.controller, self.integration, ORDER_ID)

        return response.get_data(as_text=True), fetch_job, pipeline_job, cancel_job

    def test_order_before_cut_off_is_not_imported_by_any_order_webhook(self):
        for handler in self.HANDLERS:
            with self.subTest(handler=handler):
                logs = self._count_skip_logs()

                message, *jobs = self._call(handler, order_exists=False)

                self.assertIn('cut-off date', message)
                for job in jobs:
                    job.assert_not_called()
                self.assertEqual(self._count_skip_logs(), logs + 1)

    def test_order_after_cut_off_is_imported_by_any_order_webhook(self):
        for handler in self.HANDLERS:
            with self.subTest(handler=handler):
                __, fetch_job, *other_jobs = self._call(handler, order_exists=False, date_order=AFTER_CUT_OFF)

                fetch_job.assert_called_once_with(ORDER_ID)
                for job in other_jobs:
                    job.assert_not_called()

    def test_existing_order_is_processed_whatever_its_date(self):
        for handler in self.HANDLERS:
            with self.subTest(handler=handler):
                __, fetch_job, pipeline_job, cancel_job = self._call(handler, order_exists=True)

                fetch_job.assert_not_called()
                self.assertEqual(pipeline_job.call_count + cancel_job.call_count, 1)
