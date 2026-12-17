# See LICENSE file for full copyright and licensing details.

from unittest.mock import patch

from odoo.tests import tagged, TransactionCase

from odoo.addons.integration_shopify.shopify.connection import ClientOptions
from odoo.addons.integration_shopify.shopify.resources.product import Product
from odoo.addons.integration_shopify.shopify.shopify_graphql import ShopifyGraphQL


@tagged('post_install', '-at_install')
class TestShopifyMetafieldsLimit(TransactionCase):
    """A read never follows a metafields cursor, so it asks for the largest page Shopify allows."""

    LIMIT = 'metafields(first: 250)'

    def _gql(self):
        return ShopifyGraphQL(
            'shopifytestsite.myshopify.com',
            'shpat_test',
            '2026-07',
            False,
            ClientOptions(),
        )

    def test_product_read_requests_the_largest_page_for_the_product_and_its_variants(self):
        gid = 'gid://shopify/Product/1'
        product = self._gql().Product.set(id=gid)

        with patch.object(Product, 'execute', return_value={'data': {'product': {'id': gid}}}) as execute_mock:
            product.read()

        query = execute_mock.call_args.args[0]
        self.assertEqual(query.count(self.LIMIT), 2)
        self.assertNotIn('metafields(first: 50', query)

    def test_get_metafields_requests_the_largest_page_for_each_resource(self):
        gql = self._gql()

        for resource, root, gid in (
            (gql.Product, 'product', 'gid://shopify/Product/1'),
            (gql.ProductVariant, 'productVariant', 'gid://shopify/ProductVariant/11'),
            (gql.Order, 'order', 'gid://shopify/Order/2'),
            (gql.Customer, 'customer', 'gid://shopify/Customer/3'),
        ):
            with self.subTest(root=root):
                record = resource.set(id=gid)
                response = {'data': {root: {'id': gid, 'metafields': {'nodes': []}}}}

                with patch.object(type(record), 'execute', return_value=response) as execute_mock:
                    record.get_metafields()

                self.assertIn(self.LIMIT, execute_mock.call_args.args[0])
