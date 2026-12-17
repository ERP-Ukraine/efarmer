# See LICENSE file for full copyright and licensing details.

from odoo.tests import tagged

from .init_integration_shopify import IntegrationShopifyBase


@tagged('post_install', '-at_install', 'test_shopify_order_fulfillment_status')
class TestShopifyOrderFulfillmentStatus(IntegrationShopifyBase):
    """A fulfillment status reported by a newer Shopify API version must not stop an import."""

    def test_order_without_fulfillable_items_is_unfulfilled(self):
        order = self.adapter.gql.Order.set(
            id='gid://shopify/Order/1',
            displayFinancialStatus='PAID',
            displayFulfillmentStatus='FULFILLMENT_NOT_REQUIRED',
        )

        self.assertEqual(order.parse_workflow_states(), ['paid', 'unfulfilled'])

    def test_not_required_status_is_not_offered_for_selection(self):
        status_ids = [x['id'] for x in self.adapter.get_sale_order_statuses()]

        self.assertIn('unfulfilled', status_ids)
        self.assertNotIn('fulfillment_not_required', status_ids)
