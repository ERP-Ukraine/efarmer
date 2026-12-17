# See LICENSE file for full copyright and licensing details.

from odoo.tests import tagged, TransactionCase
from odoo.tools import mute_logger

LOGGER_NAME = 'odoo.addons.integration.models.product_pricelist'


@tagged('post_install', '-at_install', 'test_product_pricelist_import')
class TestProductPricelistImport(TransactionCase):
    """Import of the external pricelist items of one product.

    PrestaShop stores a rule without any effect (no fixed price, no reduction) for a customer group,
    for example when the price of a group is only "reserved". Such a rule must not stop the import of
    the other rules of the same product."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.integration = cls.env['sale.integration'].create({
            'name': 'Pricelist Import Integration',
            'type_api': 'no_api',
            'company_id': cls.env.company.id,
        })
        cls.pricelist = cls.env['product.pricelist'].create({'name': 'Pricelist Import'})
        cls.template = cls.env['product.template'].create({'name': 'Pricelist Import Product'})

        cls.external_template = cls.env['integration.product.template.external'].create({
            'integration_id': cls.integration.id,
            'code': '3732',
            'name': 'Pricelist Import Product',
        })
        cls.env['integration.product.template.mapping'].create({
            'integration_id': cls.integration.id,
            'template_id': cls.template.id,
            'external_template_id': cls.external_template.id,
        })

    @staticmethod
    def _external_item(item_id, fixed_price=0.0, reduction=0.0, reduction_type='amount', has_fixed_price=None):
        item = {
            'id': item_id,
            'fixed_price': fixed_price,
            'reduction': reduction,
            'reduction_type': reduction_type,
            'min_quantity': 0.0,
            'date_end': False,
            'date_start': False,
            'reduction_tax_included': False,
        }
        # Jobs queued before the flag existed do not have it, so `None` leaves the key out
        if has_fixed_price is not None:
            item['has_fixed_price'] = has_fixed_price

        return item

    def _import(self, items):
        return self.pricelist._create_integration_items(self.integration, ('3732', '0'), items)

    def _external_ids(self):
        return self.env['integration.product.pricelist.item.external'].search([
            ('integration_id', '=', self.integration.id),
        ]).mapped('external_item_id')

    def test_rule_without_effect_is_skipped(self):
        # `assertLogs` also keeps the expected warning out of the build log
        with self.assertLogs(LOGGER_NAME, level='WARNING') as logs:
            items = self._import([self._external_item(91389)])

        self.assertFalse(items)
        self.assertFalse(self._external_ids())
        self.assertEqual(len(logs.records), 1)
        self.assertIn('91389', logs.output[0])

    def test_zero_fixed_price_is_imported(self):
        """A real price 0 (free) is a valid fixed price, unlike the "no price" marker of the rule."""
        items = self._import([self._external_item(91500, fixed_price=0.0, has_fixed_price=True)])

        self.assertEqual(len(items), 1)
        self.assertEqual(items.compute_price, 'fixed')
        self.assertEqual(items.fixed_price, 0.0)
        self.assertEqual(self._external_ids(), [91500])

    @mute_logger(LOGGER_NAME)
    def test_marked_rule_without_price_is_skipped(self):
        """The flag says that the rule has no price: a 0.0 next to it is not a price."""
        items = self._import([self._external_item(91501, fixed_price=0.0, has_fixed_price=False)])

        self.assertFalse(items)
        self.assertFalse(self._external_ids())

    def test_queued_job_without_flag_keeps_old_behavior(self):
        """A job queued before the flag existed cannot tell price 0 from "no price": 0.0 stays skipped
        (retrying such a job must not make the product free), a positive price is still imported."""
        with self.assertLogs(LOGGER_NAME, level='WARNING'):
            items = self._import([
                self._external_item(91502, fixed_price=0.0),
                self._external_item(91503, fixed_price=7.5),
            ])

        self.assertEqual(items.mapped('fixed_price'), [7.5])
        self.assertEqual(self._external_ids(), [91503])

    @mute_logger(LOGGER_NAME)
    def test_rule_without_effect_does_not_block_other_rules(self):
        items = self._import([
            self._external_item(91428),
            self._external_item(91429),
            self._external_item(91430, reduction=0.6, reduction_type='percentage'),
            self._external_item(91431, fixed_price=12.5),
        ])

        self.assertEqual(len(items), 2)
        self.assertEqual(
            sorted(items.mapped('compute_price')),
            ['fixed', 'percentage'],
        )
        self.assertEqual(sorted(self._external_ids()), [91430, 91431])
        self.assertEqual(
            self.env['product.pricelist.item'].search_count([
                ('pricelist_id', '=', self.pricelist.id),
                ('product_tmpl_id', '=', self.template.id),
            ]),
            2,
        )
