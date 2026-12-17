# See LICENSE file for full copyright and licensing details.

from unittest.mock import patch

from odoo.tests import tagged, TransactionCase

from odoo.addons.integration_shopify.shopify.connection import ClientOptions, GraphQLClient
from odoo.addons.integration_shopify.shopify.exceptions import ShopifyApiError


LOGGER = 'odoo.addons.integration.models.sale_integration'


@tagged('post_install', '-at_install')
class TestShopifyUnconfiguredIntegration(TransactionCase):
    """An integration without the store connection settings must not crash while it is built or removed."""

    def _client(self):
        return GraphQLClient('', '', '2026-07', False, ClientOptions())

    def test_client_without_store_url_is_built(self):
        client = self._client()

        self.assertIsNone(client.url)

    def test_client_without_store_url_refuses_to_send(self):
        with patch('odoo.addons.integration_shopify.shopify.connection.requests.post') as post:
            with self.assertRaises(ShopifyApiError):
                self._client().execute('{ shop { name } }')

        post.assert_not_called()

    def test_unconfigured_integration_is_removed_without_errors(self):
        integration = self.env['sale.integration'].create({'name': 'Unconfigured Shopify', 'type_api': 'shopify'})

        with self.assertNoLogs(LOGGER, 'ERROR'):
            integration.unlink()
