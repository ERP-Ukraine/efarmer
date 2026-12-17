# See LICENSE file for full copyright and licensing details.

from unittest.mock import patch

from odoo.tests import tagged

from .config.integration_init import OdooIntegrationBase


@tagged('post_install', '-at_install', 'test_kit_stock_export')
class TestKitStockExport(OdooIntegrationBase):
    """A stock or BoM change exports the changed variants and the kits whose stock is computed from them."""

    def setUp(self):
        super().setUp()

        self.store_1 = self.env.ref('integration.integration_no_api_1')
        self.store_2 = self.env.ref('integration.integration_no_api_2')
        self.stores = self.store_1 | self.store_2
        for store in self.stores:
            store.export_inventory_job_enabled = True

        self.white = self.product_attribute_value_white
        self.black = self.product_attribute_value_black

        # A kit per chain colour, each variant with its own BoM; a set made of the kits by one BoM with a line
        # per colour; a machine manufactured from the white chain; an old kit whose BoM is archived.
        self.chain = self._create_template('Chain', storable=True)
        self.kit = self._create_template('Kit')
        self.set = self._create_template('Set')
        self.machine = self._create_template('Machine', storable=True, colours=False)
        self.old_kit = self._create_template('Old kit', storable=True, colours=False)

        self.kit_boms = {}
        for value in (self.white, self.black):
            self.kit_boms[value] = self.env['mrp.bom'].create({
                'product_tmpl_id': self.kit.id,
                'product_id': self._variant(self.kit, value).id,
                'type': 'phantom',
                'bom_line_ids': [(0, 0, {'product_id': self._variant(self.chain, value).id, 'product_qty': 1})],
            })

        self.env['mrp.bom'].create({
            'product_tmpl_id': self.set.id,
            'type': 'phantom',
            'bom_line_ids': [(0, 0, {
                'product_id': self._variant(self.kit, value).id,
                'product_qty': 1,
                'bom_product_template_attribute_value_ids': [(6, 0, self._template_value(self.set, value).ids)],
            }) for value in (self.white, self.black)],
        })

        self.env['mrp.bom'].create({
            'product_tmpl_id': self.machine.id,
            'type': 'normal',
            'bom_line_ids': [(0, 0, {'product_id': self._variant(self.chain, self.white).id, 'product_qty': 1})],
        })

        self.env['mrp.bom'].create({
            'product_tmpl_id': self.old_kit.id,
            'type': 'phantom',
            'active': False,
            'bom_line_ids': [(0, 0, {'product_id': self._variant(self.chain, self.white).id, 'product_qty': 1})],
        })

        self.env.cr.flush()
        self.env['queue.job'].search([]).unlink()

    def _create_template(self, name, storable=False, colours=True, in_store=True):
        vals = {
            'name': name,
            'type': 'consu',
            'is_storable': storable,
            'integration_ids': [(6, 0, self.stores.ids)],
        }
        if colours:
            vals['attribute_line_ids'] = [(0, 0, {
                'attribute_id': self.product_attribute_color.id,
                'value_ids': [(6, 0, (self.white | self.black).ids)],
            })]

        template = self.env['product.template'].with_context(skip_product_export=True).create(vals)
        if in_store:
            for store in self.stores:
                for variant in template.product_variant_ids:
                    variant.create_mapping(store, f'{template.id}-{variant.id}', extra_vals={'name': name})

        return template

    def _template_value(self, template, value):
        return template.attribute_line_ids.product_template_value_ids.filtered(
            lambda x: x.product_attribute_value_id == value
        )

    def _variant(self, template, value):
        return template.product_variant_ids.filtered(
            lambda x: x.product_template_attribute_value_ids.product_attribute_value_id == value
        )

    def _exported(self, store):
        """Flush the transaction and return the variants with a stock export job for the store."""
        self.env.cr.flush()
        jobs = self.env['queue.job'].search([
            ('integration_id', '=', store.id),
            ('method_name', '=', 'export_inventory_for_variant_with_delay'),
        ])

        variants = self.env['product.product']
        for job in jobs:
            variants |= job.args[0]

        return variants

    def test_stock_change_exports_the_variant_and_the_kits_built_from_it(self):
        self.store_2.update_stock_for_manufacture_boms = True
        white_chain = self._variant(self.chain, self.white)

        self.env['stock.quant']._update_available_quantity(white_chain, self.env.ref('stock.stock_location_stock'), 5)

        expected = white_chain | self._variant(self.kit, self.white) | self._variant(self.set, self.white)
        self.assertEqual(
            self._exported(self.store_1), expected,
            'Only the white chain and the white kit and set built from it must be exported, not the old kit',
        )
        self.assertEqual(
            self._exported(self.store_2), expected | self.machine.product_variant_id,
            'The manufactured product must be exported to the store that computes its stock from components',
        )

    def test_a_transaction_exports_each_template_once_per_store(self):
        location = self.env.ref('stock.stock_location_stock')
        template_class = type(self.env['product.template'])
        export = template_class._export_inventory_on_template

        with patch.object(template_class, '_export_inventory_on_template', autospec=True, side_effect=export) as mock:
            # A delivery writes each quant several times
            for value in (self.white, self.white, self.black):
                self.env['stock.quant']._update_available_quantity(self._variant(self.chain, value), location, 1)

            self.assertFalse(mock.called, 'The stock must not be exported before the transaction ends')
            self.env.cr.flush()

        exports = [(call.args[0], call.args[1]) for call in mock.call_args_list]
        self.assertEqual(len(exports), len(set(exports)), 'Each template must be exported once per store')
        self.assertEqual(
            self._exported(self.store_1),
            self.chain.product_variant_ids | self.kit.product_variant_ids | self.set.product_variant_ids,
            'The export must cover every variant changed in the transaction and the kits built from them',
        )

    def test_bom_change_exports_the_kit_to_stores_with_real_time_export(self):
        self.store_2.export_inventory_job_enabled = False

        self.kit_boms[self.white].bom_line_ids.product_id = self._variant(self.chain, self.black)

        self.assertEqual(
            self._exported(self.store_1), self._variant(self.kit, self.white) | self._variant(self.set, self.white),
            'A changed component must export the kit and the set built from it',
        )
        self.assertFalse(self._exported(self.store_2), 'A store without real-time stock export must get no job')

    def test_a_kit_that_is_not_in_the_store_yet_gets_no_job(self):
        new_kit = self._create_template('New kit', colours=False, in_store=False)

        self.env['mrp.bom'].create({
            'product_tmpl_id': new_kit.id,
            'type': 'phantom',
            'bom_line_ids': [(0, 0, {'product_id': self._variant(self.chain, self.white).id, 'product_qty': 1})],
        })

        self.assertFalse(self._exported(self.store_1), 'The store does not know the kit, so the job would fail')

    def test_moving_a_component_to_another_bom_exports_both_kits(self):
        self.kit_boms[self.white].bom_line_ids.bom_id = self.kit_boms[self.black]

        self.assertEqual(
            self._exported(self.store_1), self.kit.product_variant_ids | self.set.product_variant_ids,
            'A component moved to another BoM must export the kits of both BoMs',
        )

    def test_removing_a_component_or_a_bom_exports_the_kits(self):
        # The kit keeps the BoM of its black variant: a consumable without a BoM has no stock to export.
        expected = self._variant(self.kit, self.white) | self._variant(self.set, self.white)

        self.kit_boms[self.white].bom_line_ids.unlink()
        self.assertEqual(self._exported(self.store_1), expected, 'A removed component must export the kits')

        self.env['queue.job'].search([]).unlink()
        self.kit_boms[self.white].unlink()
        self.assertEqual(self._exported(self.store_1), expected, 'A removed BoM must export the kits')

    def test_both_syncs_send_kits_and_manufactured_consumables_by_the_same_rule(self):
        self.store_2.update_stock_for_manufacture_boms = True
        tool = self._create_template('Tool', colours=False)
        self.env['mrp.bom'].create({
            'product_tmpl_id': tool.id,
            'type': 'normal',
            'bom_line_ids': [(0, 0, {'product_id': self._variant(self.chain, self.white).id, 'product_qty': 1})],
        })

        self.assertNotIn(
            tool.product_variant_id, self._exported(self.store_1),
            'The real-time export must not send a manufactured consumable to a store that does not compute its stock',
        )
        self.assertIn(tool.product_variant_id, self._exported(self.store_2), 'The other store must get its stock')

        products = self.store_1._export_inventory()
        self.assertIn(self._variant(self.kit, self.white), products, 'Kits must be in the scheduled stock sync')
        self.assertNotIn(
            tool.product_variant_id, products,
            'A manufactured consumable must be left out for a store that does not compute its stock',
        )

        self.assertIn(
            tool.product_variant_id, self.store_2._export_inventory(),
            'A manufactured consumable must be in the scheduled stock sync of a store that computes its stock',
        )
