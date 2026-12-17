# See LICENSE file for full copyright and licensing details.

from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .init_integration_shopify import IntegrationShopifyBase
from .patch import ShopifyAPIClientPatchTest
from .patch.resources_patch.product import Product
from ..shopify.resources.product_variant import ProductVariant


PRODUCT_GID = 'gid://shopify/Product/100'
VARIANT_A_GID = 'gid://shopify/ProductVariant/501'
VARIANT_B_GID = 'gid://shopify/ProductVariant/502'


@tagged('post_install', '-at_install')
class TestShopifyVariantPublication(IntegrationShopifyBase):
    """Sales channels of a variant reach Shopify as a diff against its actual publications."""

    def setUp(self):
        super().setUp()
        self.calls = []
        self.actual = {}

        shopify_variants = [
            {'id': VARIANT_A_GID, 'sku': 'S1', 'product': {'id': PRODUCT_GID}},
            {'id': VARIANT_B_GID, 'sku': 'S2', 'product': {'id': PRODUCT_GID}},
        ]
        self.dispatched = []

        def _update_product(adapter_self, external_id, data):
            self.dispatched.append(data)
            return adapter_self.gql.Product.set(id=PRODUCT_GID, variants=shopify_variants)

        def _get_by_pk(product_self, pk, **kw):
            return product_self.set(id=PRODUCT_GID, variants=shopify_variants)

        def _get_variant_publications(adapter_self, product_gid):
            self.calls.append(('get', product_gid))
            return self.actual

        def _update_publications(variant_self, publish_ids, unpublish_ids):
            self.calls.append(('set', variant_self.gid, sorted(publish_ids), sorted(unpublish_ids)))

        self.patch(
            ShopifyAPIClientPatchTest, 'access_scopes', ['write_products', 'read_publications', 'write_publications'],
        )
        self.patch(Product, '_serialize_to_mappings', lambda product_self, data: [])
        self.patch(Product, 'get_by_pk', _get_by_pk)
        self.patch(ShopifyAPIClientPatchTest, '_update_product', _update_product)
        self.patch(ShopifyAPIClientPatchTest, 'get_variant_publications', _get_variant_publications)
        self.patch(ProductVariant, 'update_publications', _update_publications)

    def _variant(self, record_id, gid, sku, channels, known=('1', '2')):
        return {
            'id': record_id,
            'odoo_external_id': record_id,
            'gid': gid,
            'external_id': '',
            'reference_api_field': 'sku',
            'reference': sku,
            'attribute_values': [],
            'fields': {'variant_sale_channels': channels, 'variant_known_sale_channels': list(known)},
        }

    def _data(self, variants):
        return {
            'id': 1,
            'odoo_external_id': 1,
            'gid': PRODUCT_GID,
            'fields': {},
            'attribute_values': [],
            'variants_count': len(variants),
            'products': variants,
        }

    def _published_sets(self):
        return [x for x in self.calls if x[0] == 'set']

    def test_variant_channels_key_is_not_sent_to_shopify(self):
        data = self._data([
            self._variant(11, VARIANT_A_GID, 'S1', ['1']),
            self._variant(12, VARIANT_B_GID, 'S2', None),
        ])
        self.actual = {'501': {'1'}}

        self.adapter.export_template(data)

        for variant in self.dispatched[0]['products']:
            self.assertNotIn('variant_sale_channels', variant['fields'])
            self.assertNotIn('variant_known_sale_channels', variant['fields'])

    def test_variant_is_published_and_unpublished_by_difference(self):
        data = self._data([
            self._variant(11, VARIANT_A_GID, 'S1', ['1', '2']),
            self._variant(12, VARIANT_B_GID, 'S2', []),
        ])
        self.actual = {'501': {'1'}, '502': {'1', '2'}}

        self.adapter.export_template(data)

        self.assertEqual(self._published_sets(), [
            ('set', VARIANT_A_GID, ['2'], []),
            ('set', VARIANT_B_GID, [], ['1', '2']),
        ])

    def test_publication_unknown_to_odoo_is_not_unpublished(self):
        data = self._data([self._variant(11, VARIANT_A_GID, 'S1', ['1'])])
        self.actual = {'501': {'1', '9'}}

        self.adapter.export_template(data)

        self.assertEqual(self._published_sets(), [])

    def test_equal_publications_make_no_mutation(self):
        data = self._data([self._variant(11, VARIANT_A_GID, 'S1', ['1', '2'])])
        self.actual = {'501': {'1', '2'}}

        self.adapter.export_template(data)

        self.assertEqual(self._published_sets(), [])

    def test_variants_without_value_are_not_read_or_changed(self):
        data = self._data([
            self._variant(11, VARIANT_A_GID, 'S1', None),
            self._variant(12, VARIANT_B_GID, 'S2', None),
        ])

        self.adapter.export_template(data)

        self.assertEqual(self.calls, [])

    def test_new_variant_is_matched_by_reference(self):
        data = self._data([self._variant(12, '', 'S2', ['2'])])
        self.actual = {'502': {'1'}}

        self.adapter.export_template(data)

        self.assertEqual(self._published_sets(), [('set', VARIANT_B_GID, ['2'], ['1'])])

    def test_variant_not_found_in_shopify_is_skipped_with_warning(self):
        data = self._data([
            self._variant(13, '', 'MISSING', ['1']),
            self._variant(11, VARIANT_A_GID, 'S1', ['2']),
        ])
        self.actual = {'501': {'1'}}

        with self.assertLogs('odoo.addons.integration_shopify.shopify_api', level='WARNING') as logs:
            self.adapter.export_template(data)

        self.assertIn('MISSING', logs.output[0])
        self.assertEqual(self._published_sets(), [('set', VARIANT_A_GID, ['2'], ['1'])])

    def test_export_without_variant_channels_needs_no_publication_scope(self):
        self.patch(ShopifyAPIClientPatchTest, 'access_scopes', ['write_products'])
        data = self._data([self._variant(11, VARIANT_A_GID, 'S1', None)])

        self.adapter.export_template(data)

        self.assertEqual(len(self.dispatched), 1)

    @mute_logger('odoo.tools.translate')
    def test_missing_publication_scope_stops_export_before_product_is_changed(self):
        self.patch(ShopifyAPIClientPatchTest, 'access_scopes', ['write_products'])
        data = self._data([self._variant(11, VARIANT_A_GID, 'S1', ['1'])])

        with self.assertRaises(ValidationError):
            self.adapter.export_template(data)

        self.assertEqual(self.dispatched, [])

    def test_variants_are_published_before_product_channels(self):
        data = self._data([self._variant(11, VARIANT_A_GID, 'S1', ['2'])])
        data['fields']['sale_channels'] = ['2']
        self.actual = {'501': {'1'}}

        def _update_product_sale_channels(adapter_self, product, sale_channels):
            self.calls.append(('product_channels', sale_channels))

        self.patch(ShopifyAPIClientPatchTest, '_update_product_sale_channels', _update_product_sale_channels)

        self.adapter.export_template(data)

        self.assertEqual([x[0] for x in self.calls], ['get', 'set', 'product_channels'])


@tagged('post_install', '-at_install')
class TestShopifyVariantPublicationRequests(IntegrationShopifyBase):
    """Variant publications are read and changed with the Shopify publishable mutations."""

    def test_variant_publications_are_read_from_shopify(self):
        response = {
            'data': {
                'product': {
                    'variants': {
                        'nodes': [
                            {
                                'id': VARIANT_A_GID,
                                'resourcePublicationsV2': {'nodes': [
                                    {'publication': {'id': 'gid://shopify/Publication/1'}},
                                    {'publication': {'id': 'gid://shopify/Publication/2'}},
                                ]},
                            },
                            {'id': VARIANT_B_GID, 'resourcePublicationsV2': {'nodes': []}},
                        ],
                        'pageInfo': {'hasNextPage': False, 'endCursor': None},
                    },
                },
            },
        }

        for product_id in (PRODUCT_GID, 100, '100'):
            with self.subTest(product_id=product_id), patch.object(Product, 'execute', return_value=response) as run:
                result = self.adapter.get_variant_publications(product_id)

                self.assertIn(f'product(id: "{PRODUCT_GID}")', run.call_args.args[0])
                self.assertEqual(result, {'501': {'1', '2'}, '502': set()})

    def test_variant_publications_of_deleted_product_are_empty(self):
        with patch.object(Product, 'execute', return_value={'data': {'product': None}}):
            result = self.adapter.get_variant_publications(PRODUCT_GID)

        self.assertEqual(result, {})

    def test_variant_publication_mutations_carry_publication_gids(self):
        variant = self.adapter.gql.ProductVariant.set(id=VARIANT_A_GID)

        with patch.object(ProductVariant, 'execute', return_value={}) as mocked:
            variant.update_publications(['2'], ['1'])

        queries = {c.args[0].split('(')[0].split()[-1]: c.kwargs['variables'] for c in mocked.call_args_list}

        self.assertEqual(queries, {
            'publishablePublish': {
                'id': VARIANT_A_GID,
                'input': [{'publicationId': 'gid://shopify/Publication/2'}],
            },
            'publishableUnpublish': {
                'id': VARIANT_A_GID,
                'input': [{'publicationId': 'gid://shopify/Publication/1'}],
            },
        })
