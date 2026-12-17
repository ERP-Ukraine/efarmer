# See LICENSE file for full copyright and licensing details.

from odoo.tests import tagged

from .config.integration_init import OdooIntegrationInit


@tagged('post_install', '-at_install', 'test_integration_core')
class TestOrderTotalDifferenceCorrection(OdooIntegrationInit):
    """The correction closes the difference between the total of the store and the total calculated in Odoo.
    It is skipped only when the store did not send a total; a total of 0 is a real one.
    """

    def setUp(self):
        super(TestOrderTotalDifferenceCorrection, self).setUp()
        self.integration = self.integration_no_api_1
        self.positive_product = self.env['product.product'].create({'name': 'Difference +', 'type': 'service'})
        self.negative_product = self.env['product.product'].create({'name': 'Difference -', 'type': 'service'})
        self.integration.write({
            'use_order_total_difference_correction': True,
            'positive_price_difference_product_id': self.positive_product.id,
            'negative_price_difference_product_id': self.negative_product.id,
        })
        self.partner = self.env['res.partner'].create({'name': 'Correction Customer'})
        self.product = self.env['product.product'].create({
            'name': 'Correction Product',
            'list_price': 10.0,
            'taxes_id': [(5, 0, 0)],
        })

    def _import_with_total(self, **order_data):
        """Run the last step of the order import for an order of 10.0 in Odoo."""
        order = self.env['sale.order'].with_context(skip_dispatch_to_external=True).create({
            'partner_id': self.partner.id,
            'integration_id': self.integration.id,
            'order_line': [(0, 0, {'product_id': self.product.id, 'product_uom_qty': 1, 'price_unit': 10.0})],
        })
        factory = self.env['integration.sale.order.factory'].new({'integration_id': self.integration.id})
        factory._create_order_additional_lines(order, {
            'delivery_data': {'carrier': {}},
            'gift_data': {},
            'discount_data': {},
            **order_data,
        })

        return order

    def _correction_lines(self, order):
        return order.order_line.filtered(lambda x: x.product_id in (self.positive_product | self.negative_product))

    def test_zero_total_is_corrected(self):
        """A fully discounted order (100% coupon, gift card, store credit) has the total 0 in the store."""
        order = self._import_with_total(amount_total=0.0)

        self.assertEqual(order.amount_total, 0.0)
        self.assertEqual(self._correction_lines(order).product_id, self.negative_product)
        self.assertEqual(self._correction_lines(order).price_unit, -10.0)

    def test_other_totals_and_missing_total(self):
        cases = {
            'higher total': (dict(amount_total=12.0), 12.0, self.positive_product),
            'lower total': (dict(amount_total=7.5), 7.5, self.negative_product),
            'same total': (dict(amount_total=10.0), 10.0, self.env['product.product']),
            'total is None': (dict(amount_total=None), 10.0, self.env['product.product']),
            'no total': (dict(), 10.0, self.env['product.product']),
        }

        for name, (order_data, expected_total, expected_product) in cases.items():
            with self.subTest(name):
                order = self._import_with_total(**order_data)

                self.assertEqual(order.amount_total, expected_total)
                self.assertEqual(self._correction_lines(order).product_id, expected_product)
