# See LICENSE file for full copyright and licensing details.

from odoo.tests import tagged

from .init_integration_shopify import IntegrationShopifyBase
from .patch import ShopifyAPIClientPatchTest


PRODUCT_GID = 'gid://shopify/Product/100'
VARIANT_S_GID = 'gid://shopify/ProductVariant/501'
VARIANT_M_GID = 'gid://shopify/ProductVariant/502'


@tagged('post_install', '-at_install')
class TestShopifyVariantSaleChannels(IntegrationShopifyBase):
    """Variant sales channels reach the export and the import only while their field mapping is active."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        Channel = cls.env['external.sale.channel']
        cls.other_integration = cls.integration.copy({'name': 'Other Shopify store'})

        cls.channel_online = Channel.create_or_update(cls.integration.id, '1001', 'Online Store')
        cls.channel_pos = Channel.create_or_update(cls.integration.id, '1002', 'Point of Sale')
        cls.channel_other = Channel.create_or_update(cls.other_integration.id, '2001', 'Online Store')
        cls.channel_none = Channel._ensure_no_channel_exists(cls.integration.id)

        cls.field = cls.env.ref('integration_shopify.shopify_ecommerce_field_variant_sale_channels')

        attribute = cls.env['product.attribute'].create({
            'name': 'Size',
            'value_ids': [(0, 0, {'name': 'S'}), (0, 0, {'name': 'M'})],
        })
        cls.template = cls.env['product.template'].create({
            'name': 'Variant channels template',
            'attribute_line_ids': [(0, 0, {
                'attribute_id': attribute.id,
                'value_ids': [(6, 0, attribute.value_ids.ids)],
            })],
            'shopify_sale_channel_ids': [(6, 0, (cls.channel_online | cls.channel_other).ids)],
        })
        cls.variant_s, cls.variant_m = cls.template.product_variant_ids
        (cls.variant_s | cls.variant_m).integration_ids = [(6, 0, cls.integration.ids)]

    def _set_channel_mapping_active(self, integration, enabled):
        mapping = self.field._ensure_mapping(integration.id, mark_active=False)
        mapping.active = enabled

    def _export_value(self, variant):
        return variant.calculate_export_fields_data(
            self.integration.id, add_domain=[('ecommerce_field_id', '=', self.field.id)],
        )

    def test_inactive_mapping_is_skipped_at_first_export(self):
        self._set_channel_mapping_active(self.integration, False)
        self.variant_s.shopify_variant_sale_channel_ids = self.channel_online
        variant = self.variant_s.with_context(integration_first_time_export=True)

        self.assertEqual(self._export_value(variant), {})

    def test_export_takes_only_channels_of_own_store(self):
        self._set_channel_mapping_active(self.integration, True)
        self.variant_s.shopify_variant_sale_channel_ids = self.channel_online | self.channel_other | self.channel_none

        value = self._export_value(self.variant_s)

        self.assertEqual(value['variant_sale_channels'], ['1001'])
        self.assertEqual(sorted(value['variant_known_sale_channels']), ['1001', '1002'])

    def test_variant_without_channels_is_unpublished_everywhere(self):
        self._set_channel_mapping_active(self.integration, True)
        self.variant_m.shopify_variant_sale_channel_ids = False

        self.assertEqual(self._export_value(self.variant_m)['variant_sale_channels'], [])

    def test_export_is_skipped_for_single_variant_template(self):
        self._set_channel_mapping_active(self.integration, True)
        self.variant_m.integration_ids = False
        self.variant_s.shopify_variant_sale_channel_ids = False

        self.assertEqual(self._export_value(self.variant_s), {'variant_sale_channels': None})

    def test_new_variant_gets_template_channels_even_with_inactive_mapping(self):
        self._set_channel_mapping_active(self.integration, False)
        self._set_channel_mapping_active(self.other_integration, False)

        variant = self.env['product.product'].create({'product_tmpl_id': self.template.id})

        self.assertEqual(variant.shopify_variant_sale_channel_ids, self.channel_online | self.channel_other)

    def test_variants_of_new_template_get_its_channels(self):
        self._set_channel_mapping_active(self.integration, False)
        attribute = self.template.attribute_line_ids.attribute_id

        template = self.env['product.template'].create({
            'name': 'Template created at once',
            'attribute_line_ids': [(0, 0, {
                'attribute_id': attribute.id,
                'value_ids': [(6, 0, attribute.value_ids.ids)],
            })],
            'shopify_sale_channel_ids': [(6, 0, self.channel_online.ids)],
        })

        self.assertEqual(len(template.product_variant_ids), 2)
        for variant in template.product_variant_ids:
            self.assertEqual(variant.shopify_variant_sale_channel_ids, self.channel_online)

    def _patch_publications(self, publications):
        calls = []

        def _get_variant_publications(adapter_self, product_gid):
            calls.append(product_gid)
            return publications

        self.patch(ShopifyAPIClientPatchTest, 'get_variant_publications', _get_variant_publications)

        return calls

    def _import_value(self, variant, variant_gid):
        data = ({'id': PRODUCT_GID, '_variants_count': 2}, {'id': variant_gid})

        return variant.calculate_import_fields_data(
            self.integration.id, *data, add_domain=[('ecommerce_field_id', '=', self.field.id)],
        )

    def test_import_replaces_only_channels_of_own_store(self):
        self._set_channel_mapping_active(self.integration, True)
        self.variant_s.shopify_variant_sale_channel_ids = self.channel_online | self.channel_other
        self._patch_publications({'501': {'1002'}})

        self.variant_s.write(self._import_value(self.variant_s, VARIANT_S_GID))

        self.assertEqual(self.variant_s.shopify_variant_sale_channel_ids, self.channel_pos | self.channel_other)

    def test_import_value_is_the_full_channel_list(self):
        self._set_channel_mapping_active(self.integration, True)
        self.variant_s.shopify_variant_sale_channel_ids = self.channel_online | self.channel_other
        self._patch_publications({'501': {'1001'}})

        value = self._import_value(self.variant_s, VARIANT_S_GID)

        # Same channels as the variant already has still gives the whole list, not an empty change
        expected = sorted((self.channel_online | self.channel_other).ids)
        self.assertEqual(value, {'shopify_variant_sale_channel_ids': [(6, 0, expected)]})

    def test_import_preserves_channels_of_a_missing_variant(self):
        self._set_channel_mapping_active(self.integration, True)
        self.variant_s.shopify_variant_sale_channel_ids = self.channel_online
        self._patch_publications({'502': set()})

        self.assertEqual(self._import_value(self.variant_s, VARIANT_S_GID), {})
        self.variant_m.shopify_variant_sale_channel_ids = self.channel_online
        self.variant_m.write(self._import_value(self.variant_m, VARIANT_M_GID))
        self.assertFalse(self.variant_m.shopify_variant_sale_channel_ids)

    def test_import_is_skipped_while_mapping_is_inactive(self):
        self._set_channel_mapping_active(self.integration, False)
        self._patch_publications({'501': {'1002'}})

        self.assertEqual(self._import_value(self.variant_s, VARIANT_S_GID), {})

    def _map_variants(self):
        template = self.env['integration.product.template.external'].create({
            'integration_id': self.integration.id, 'code': '100', 'name': 'Template', 'external_reference': '100',
        })
        template.create_or_update_mapping(odoo_id=self.template.id)
        for variant, code in ((self.variant_s, '100-501'), (self.variant_m, '100-502')):
            external = self.env['integration.product.product.external'].create({
                'integration_id': self.integration.id,
                'code': code,
                'name': variant.name,
                'external_reference': code,
                'external_product_template_id': template.id,
            })
            external.create_or_update_mapping(odoo_id=variant.id)

    def _export_jobs_count(self):
        return self.env['queue.job'].search_count([('method_name', '=', 'export_template')])

    def test_import_job_replaces_channels_of_mapped_variants(self):
        self._set_channel_mapping_active(self.integration, False)
        self.variant_s.shopify_variant_sale_channel_ids = self.channel_online | self.channel_other
        self.variant_m.shopify_variant_sale_channel_ids = self.channel_online
        self._map_variants()

        calls = self._patch_publications({'501': {'1002'}, '502': set()})
        self.patch(type(self.integration), 'import_sale_channels', lambda x, **kw: self.env['external.sale.channel'])

        self.integration.with_context(queue_job__no_delay=True).import_variant_sale_channels()

        self.assertEqual(calls, ['100'])
        self.assertEqual(self.variant_s.shopify_variant_sale_channel_ids, self.channel_pos | self.channel_other)
        self.assertFalse(self.variant_m.shopify_variant_sale_channel_ids)

    def test_import_job_queues_one_job_per_product(self):
        self._set_channel_mapping_active(self.integration, True)
        self._map_variants()
        calls = self._patch_publications({'501': {'1002'}})
        self.patch(type(self.integration), 'import_sale_channels', lambda x, **kw: self.env['external.sale.channel'])
        company = self.env['res.company'].create({'name': 'Store company'})
        self.integration.company_id = company
        Job = self.env['queue.job']
        domain = [('method_name', '=', 'import_variant_publications')]
        jobs = Job.search_count(domain)

        self.integration.import_variant_sale_channels()

        self.assertEqual(Job.search_count(domain), jobs + 1)
        job = Job.search(domain, order='id desc', limit=1)
        self.assertEqual(job.company_id, company)
        self.assertEqual(job.integration_id, self.integration)
        self.assertEqual(job.external_template_id.code, '100')
        self.assertEqual(job.integration_job_type, 'product')
        self.assertFalse(calls)

    def test_import_job_does_not_export_products(self):
        self.integration.write({'state': 'active', 'export_template_job_enabled': True})
        self._set_channel_mapping_active(self.integration, True)
        self._map_variants()
        self._patch_publications({'501': {'1002'}, '502': {'1001'}})
        self.patch(type(self.integration), 'import_sale_channels', lambda x, **kw: self.env['external.sale.channel'])
        jobs = self._export_jobs_count()

        self.integration.with_context(queue_job__no_delay=True).import_variant_sale_channels()

        self.assertEqual(self.variant_s.shopify_variant_sale_channel_ids, self.channel_pos | self.channel_other)
        self.assertEqual(self._export_jobs_count(), jobs)

    def test_channels_change_exports_product_only_while_mapping_is_active(self):
        self.integration.write({'state': 'active', 'export_template_job_enabled': True})
        self._map_variants()
        # The variant from the template create keeps its create-time context, which skips the export
        variant = self.variant_s.with_env(self.env)
        jobs = self._export_jobs_count()

        self._set_channel_mapping_active(self.integration, False)
        variant.shopify_variant_sale_channel_ids = self.channel_pos
        self.assertEqual(self._export_jobs_count(), jobs)

        self._set_channel_mapping_active(self.integration, True)
        variant.shopify_variant_sale_channel_ids = self.channel_online
        self.assertEqual(self._export_jobs_count(), jobs + 1)

    def test_import_job_is_for_shopify_only(self):
        self.other_integration.type_api = 'woocommerce'
        template = self.env['integration.product.template.external'].create({
            'integration_id': self.other_integration.id, 'code': '100', 'name': 'Template', 'external_reference': '100',
        })

        with self.assertRaises(NotImplementedError):
            template.import_variant_publications()

    def test_import_of_store_channels_is_for_shopify_only(self):
        self.other_integration.type_api = 'woocommerce'
        self.patch(type(self.integration), 'import_sale_channels', lambda x, **kw: self.env['external.sale.channel'])

        with self.assertRaises(NotImplementedError):
            self.other_integration.import_variant_sale_channels()

    def test_import_reads_publications_once_per_product(self):
        self._set_channel_mapping_active(self.integration, True)
        calls = self._patch_publications({'501': {'1002'}, '502': {'1001'}})

        self._import_value(self.variant_s, VARIANT_S_GID)
        self._import_value(self.variant_m, VARIANT_M_GID)

        self.assertEqual(calls, [PRODUCT_GID])

    def test_new_variant_keeps_explicit_channels(self):
        self._set_channel_mapping_active(self.integration, True)

        variant = self.env['product.product'].create({
            'product_tmpl_id': self.template.id,
            'shopify_variant_sale_channel_ids': [(6, 0, self.channel_pos.ids)],
        })

        self.assertEqual(variant.shopify_variant_sale_channel_ids, self.channel_pos)
