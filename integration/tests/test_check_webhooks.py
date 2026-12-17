# See LICENSE file for full copyright and licensing details.

from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged, TransactionCase


@tagged('post_install', '-at_install', 'test_check_webhooks')
class TestCheckWebhooks(TransactionCase):
    """The webhook check fails when the store has disabled or removed a webhook that Odoo still relies on."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.integration = cls.env['sale.integration'].create({
            'name': 'Check Webhooks Integration',
            'type_api': 'no_api',
            'company_id': cls.env.company.id,
        })
        cls.integration.create_integration_webhook_lines({
            ('orders', 'Order Created', 'order.created'): '11',
            ('orders', 'Order Updated', 'order.updated'): '12',
            ('refunds', 'Order Refunded', 'order.refunded'): '13',
        })
        cls.line_created, cls.line_updated, cls.line_refunded = cls.integration.webhook_line_ids.sorted('external_ref')

    def _patch_store(self, statuses):
        """Replace the adapter of the integration with a store that answers with the given statuses."""
        calls = []

        class Store:

            def get_webhook_statuses(self, external_ids):
                calls.append(external_ids)
                return statuses

        # The "no_api" adapter cannot be built at all, so the adapter property itself is replaced
        patcher = patch.object(type(self.integration), 'adapter', property(lambda integration: Store()))
        patcher.start()
        self.addCleanup(patcher.stop)

        return calls

    def test_disabled_and_removed_webhooks_fail_the_check(self):
        self.line_created.is_active = False  # muted in Odoo: not checked
        calls = self._patch_store({'12': 'disabled'})

        with self.assertRaises(UserError) as cm:
            self.integration._periodic_check_webhooks()

        message = cm.exception.args[0]
        self.assertIn('E525', message)
        self.assertIn('Order Updated (disabled)', message)
        self.assertIn('Order Refunded (removed)', message)
        self.assertNotIn('Order Created', message, 'A muted webhook is not reported')
        self.assertEqual(sorted(calls[0]), ['12', '13'], 'Only webhooks used by Odoo are read')

    def test_active_webhooks_pass_and_store_without_webhooks_is_skipped(self):
        calls = self._patch_store({'11': 'active', '12': 'active', '13': 'active'})

        self.assertTrue(self.integration._periodic_check_webhooks())

        self.integration.webhook_line_ids.unlink()
        self.assertFalse(self.integration._periodic_check_webhooks())
        self.assertEqual(len(calls), 1, 'A store without webhooks is not asked')
