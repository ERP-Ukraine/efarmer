# See LICENSE file for full copyright and licensing details.

from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    """
    Existing stores get the mapping of the variant sales channels field: the mappings of the default fields are
    created only together with a store, so without it the field would never be exported or imported.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    field = env.ref('integration_shopify.shopify_ecommerce_field_variant_sale_channels', raise_if_not_found=False)

    if not field:
        return

    for integration in env['sale.integration'].search([('type_api', '=', 'shopify')]):
        field._ensure_mapping(integration.id, mark_active=False)
