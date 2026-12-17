# See LICENSE file for full copyright and licensing details.

from odoo import models, api


# BoM line fields that change the stock computed for the BoM's products
BOM_LINE_STOCK_FIELDS = {
    'bom_id', 'product_id', 'product_qty', 'product_uom_id', 'bom_product_template_attribute_value_ids',
}


class MrpBomLine(models.Model):
    _inherit = 'mrp.bom.line'

    @api.model_create_multi
    def create(self, vals_list):
        lines = super(MrpBomLine, self).create(vals_list)
        lines.bom_id._trigger_bom_template_export()
        lines.bom_id._triger_bom_inventory_export()
        return lines

    def write(self, vals):
        if 'bom_id' in vals:
            # The BoM the line is moved away from loses a component
            self.bom_id._triger_bom_inventory_export()

        result = super(MrpBomLine, self).write(vals)
        self.bom_id._trigger_bom_template_export()

        if BOM_LINE_STOCK_FIELDS.intersection(vals):
            self.bom_id._triger_bom_inventory_export()

        return result

    def unlink(self):
        self.bom_id._triger_bom_inventory_export()
        return super(MrpBomLine, self).unlink()
