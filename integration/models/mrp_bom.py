# See LICENSE file for full copyright and licensing details.

from odoo import models, api


# BoM fields that change the stock computed for the BoM's products. The sequence and the company decide
# which BoM Odoo uses when a product has several.
BOM_STOCK_FIELDS = {
    'product_tmpl_id', 'product_id', 'product_qty', 'product_uom_id', 'type', 'active', 'sequence', 'company_id',
}


class MrpBom(models.Model):
    _inherit = 'mrp.bom'

    @api.model_create_multi
    def create(self, vals_list):
        boms = super(MrpBom, self).create(vals_list)
        boms._trigger_bom_template_export()
        boms._triger_bom_inventory_export()
        return boms

    def write(self, vals):
        if {'product_tmpl_id', 'product_id'}.intersection(vals):
            # The products the BoM is moved away from need their stock exported too
            self._triger_bom_inventory_export()

        result = super(MrpBom, self).write(vals)
        self._trigger_bom_template_export()

        if BOM_STOCK_FIELDS.intersection(vals):
            self._triger_bom_inventory_export()

        return result

    def unlink(self):
        self._triger_bom_inventory_export()
        return super(MrpBom, self).unlink()

    def _trigger_bom_template_export(self):
        self.product_tmpl_id.trigger_export()

    def _triger_bom_inventory_export(self):
        # A BoM for the whole template exports all its variants, even those a changed line does not apply to.
        # BoMs are changed by hand and rarely: a few extra jobs cost less than tracking the variants of each line.
        variants = self.product_id | self.filtered(lambda x: not x.product_id).product_tmpl_id.product_variant_ids
        integrations = self.env['sale.integration'].get_integrations('export_inventory')
        variants._trigger_inventory_export(integrations)
