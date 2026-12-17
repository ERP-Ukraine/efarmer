# See LICENSE file for full copyright and licensing details.

from odoo import api, models, fields


class ProductProduct(models.Model):
    _inherit = 'product.product'

    continue_selling_without_stock = fields.Selection(
        selection=[
            ('from_template', 'Use Value From Template'),
            ('CONTINUE', 'Continue'),
            ('DENY', 'Deny'),
        ],
        string='Continue Selling Without Stock',
        default='from_template',
        help='Continue selling the product even if it is out of stock.',
    )

    shopify_variant_sale_channel_ids = fields.Many2many(
        comodel_name='external.sale.channel',
        relation='shopify_variant_sale_channel_rel',
        column1='product_id',
        column2='channel_id',
        string='Variant Sales Channels',
        help='Sales channels to publish this variant on when its field mapping is enabled.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        products = super().create(vals_list)

        for vals, product in zip(vals_list, products):
            if 'shopify_variant_sale_channel_ids' in vals:
                continue

            channels = product.product_tmpl_id.shopify_sale_channel_ids.filtered(lambda x: not x.is_no_channel)
            if channels:
                # The export of the new variant is already queued by the creation and reads the channels when it runs
                product.with_context(skip_product_export=True).shopify_variant_sale_channel_ids = channels

        return products

    def _shopify_variant_channels_command(self, integration_id: int, publication_ids) -> list:
        """
        Replace the channels of one integration with the actual publications. The channels of other integrations
        are kept in the list, so they stay as they are.

        :param integration_id: id of the sale.integration
        :param publication_ids: external ids of the sales channels the variant is published on
        :return: command for `shopify_variant_sale_channel_ids`
        """
        self.ensure_one()
        other = self.shopify_variant_sale_channel_ids.filtered(lambda x: x.integration_id.id != integration_id)
        actual = self.env['external.sale.channel'].search([
            ('integration_id', '=', integration_id),
            ('external_id', 'in', list(publication_ids)),
        ])

        return [(6, 0, sorted((other | actual).ids))]

    def _get_integration_cost_price(self, integration_id: int):
        self.ensure_one()
        if self.product_tmpl_id.product_variant_count > 1:
            return self.standard_price
        return self.product_tmpl_id.standard_price

    def to_export_format(self, integration: 'models.Model'):
        result = super().to_export_format(integration)

        if integration.is_integration_shopify:
            # Update external_id
            external_id = result['external_id']
            if external_id:
                adapter = integration.adapter
                value = adapter.gql.ProductVariant.create_gid(external_id.rsplit('-', 1)[-1])
            else:
                value = external_id

            result['gid'] = value

            # Update attribute_values to match Shopify format
            attribute_values = result.pop('attribute_values', False) or []
            result['attribute_values'] = [{'optionName': x['key'], 'name': x['value']} for x in attribute_values]

        return result
