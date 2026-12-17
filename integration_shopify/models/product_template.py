# See LICENSE file for full copyright and licensing details.

import logging
from collections import defaultdict

import requests

from odoo import api, models, fields


_logger = logging.getLogger(__name__)

PRODUCT_IMAGE_CODE_PREFIX = 'ProductImage'


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    continue_selling_without_stock = fields.Selection(
        selection=[
            ('CONTINUE', 'Continue'),
            ('DENY', 'Deny'),
        ],
        string='Continue Selling Without Stock',
        help='Continue selling the product even if it is out of stock.',
        default='DENY',
    )

    taxonomy_category_id = fields.Many2one(
        comodel_name='external.taxonomy.category',
        string='Shopify Product Category',
        domain="[('is_archived', '=', False)]",
        help='The taxonomy category of the product in the external E-Commerce Store.',
    )

    shopify_sale_channel_ids = fields.Many2many(
        comodel_name='external.sale.channel',
        string='Sales Channels',
        help='The sale channels in the external E-Commerce Store where the product is available.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        templates = super().create(vals_list)
        for template, vals in zip(templates, vals_list):
            if not vals.get('shopify_sale_channel_ids') or vals.get('product_variant_ids'):
                continue

            # Attribute lines can generate variants before the template's channels have been written.
            channels = template.shopify_sale_channel_ids.filtered(lambda channel: not channel.is_no_channel)
            if channels:
                variants = template.product_variant_ids.filtered(
                    lambda variant: not variant.shopify_variant_sale_channel_ids
                )
                variants.with_context(skip_product_export=True).shopify_variant_sale_channel_ids = channels

        return templates

    def to_export_format(self, integration: 'models.Model'):
        result = super().to_export_format(integration)

        if integration.is_integration_shopify:
            # Update external_id
            external_id = result['external_id']
            if external_id:
                adapter = integration.adapter
                value = adapter.gql.Product.create_gid(external_id)
            else:
                value = external_id

            result['gid'] = value

            # Serialize the attributes taken from the serialized variants
            attribute_values = defaultdict(set)
            for variant in result['products']:
                for attribute in variant['attribute_values']:
                    attribute_values[attribute['optionName']].add(attribute['name'])

            result['attribute_values'] = [
                {
                    'name': option_name,
                    'values': [{'name': v} for v in value_names],
                } for option_name, value_names in attribute_values.items()
            ]

        return result

    def import_template_hook(self, integration_id: int, force_import: bool = False) -> None:
        integration = self.env['sale.integration'].browse(integration_id)

        if integration.is_integration_shopify and (
            integration.is_translations_needed(force_import=force_import)
        ):
            job_kwargs = self._job_kwargs_import_template_translations(integration_id)
            self \
                .with_context(
                    job_integration_id=integration_id,
                    company_id=integration.company_id.id,
                ) \
                .with_delay(**job_kwargs) \
                .integration_import_translations(integration_id, force_import)

    def export_template_hook(self, integration_id: int, force_export: bool = False) -> None:
        integration = self.env['sale.integration'].browse(integration_id)

        if not integration.is_integration_shopify:
            return

        if integration.is_translations_needed(force_export=force_export):
            job_kwargs = self._job_kwargs_export_template_translations(integration_id)
            self \
                .with_context(
                    job_integration_id=integration_id,
                    company_id=integration.company_id.id,
                ) \
                .with_delay(**job_kwargs) \
                .integration_export_translations(integration_id, force_export)

    def integration_import_translations(self, integration_id: int, force_import: bool) -> 'models.Model':
        integration = self.env['sale.integration'].browse(integration_id)

        if not integration.is_integration_shopify:
            raise NotImplementedError

        external_template = self.to_external_record(integration)
        return external_template.import_translations(force_import)

    def integration_export_translations(self, integration_id: int, force_export: bool = False):
        integration = self.env['sale.integration'].browse(integration_id)

        if not integration.is_integration_shopify:
            raise NotImplementedError

        external_template = self.to_external_record(integration)
        return external_template.push_translations(force_export)

    def _job_kwargs_export_template_translations(self, integration_id: int):
        integration = self.env['sale.integration'].browse(integration_id)
        return {
            'priority': 18,
            'identity_key': f'export_translations-{integration_id}-{self}',
            'description': f'{integration.name}: Export Translations for the Product "{self.display_name}"',
        }

    def _job_kwargs_import_template_translations(self, integration_id: int):
        integration = self.env['sale.integration'].browse(integration_id)
        return {
            'priority': 19,
            'identity_key': f'import_translations-{integration_id}-{self}',
            'description': f'{integration.name}: Import Translations for the Product "{self.display_name}"',
        }

    def to_images_export_format(self, integration: 'models.Model'):
        if integration.is_integration_shopify:
            if not self._perform_shopify_images_migration(integration):
                # If something happened - drop all maggings and perform export from the scratch
                external_template = self.to_external_record(integration)
                external_template.all_image_external_ids.unlink()

        return super().to_images_export_format(integration)

    def _perform_shopify_images_migration(self, integration: 'models.Model'):
        """Migration of the Shopify images gids from <ProductImage> to <MediaImage>"""
        external_template = self.to_external_record(integration)
        external_images = external_template.all_image_external_ids.filtered('code')

        if any((PRODUCT_IMAGE_CODE_PREFIX in x.code) for x in external_images):
            adapter = integration.adapter

            # Get credentials
            headers = adapter._graphql.headers
            url = adapter._graphql._site.rsplit('/', 1)[0] + f'/2025-10/products/{external_template.code}/images.json'

            # Make a request to get the images
            try:
                response = requests.get(url, params={'fields': 'id,admin_graphql_api_id'}, headers=headers)
            except Exception as ex:
                _logger.error(ex)
                return False

            if not response.ok:
                _logger.error(response.text)
                return False

            try:
                mappings = {
                    str(x['id']): x['admin_graphql_api_id'] for x in response.json()['images']
                }
            except Exception as ex:
                _logger.error(ex)
                return False

            # Update codes
            for record in external_images.filtered(lambda x: PRODUCT_IMAGE_CODE_PREFIX in x.code):
                code = record.code.rsplit('/', 1)[-1]
                if code in mappings:
                    record.code = mappings[code]

        return True
