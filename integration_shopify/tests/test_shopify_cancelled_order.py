# See LICENSE file for full copyright and licensing details.

import copy
import json
import os

from odoo.tests import tagged

from .init_integration_shopify import IntegrationShopifyBase


FIXTURE_DIR = os.path.join(
    os.path.dirname(__file__), 'fixtures', 'order_payloads',
)


def _load_order(filename):
    with open(os.path.join(FIXTURE_DIR, filename)) as f:
        return json.load(f)['data']['order']


@tagged('post_install', '-at_install', 'test_shopify_cancelled_order')
class TestShopifyCancelledOrder(IntegrationShopifyBase):
    """An order already cancelled in Shopify is imported with its original lines and totals, then cancelled.

    The payload is order #1237 from the test store, cancelled before its first import: its line has
    quantity 1 but currentQuantity 0, its only fulfillment order is CLOSED with zero quantities, and
    currentTotalPriceSet is 0 while totalPriceSet is 15.0.
    """

    FIXTURE = 'order1237-cancelled.json'
    LINE_ID = '33150645960996'
    LOCATION_ID = '80295690532'

    def _order(self, order_data, enable_returns_refunds_sync=False):
        order = self.adapter.gql.Order.set(**order_data)
        order.update_props(
            use_customer_currency=False,
            enable_returns_refunds_sync=enable_returns_refunds_sync,
        )
        return order

    def _order_with_discount_tax_and_duty(self):
        """The fixture with two units, a 6.00 discount, a 23% tax line and a 4.00 duty on its line.

        The test store has no cancelled order with all of these, so they are added to the real payload.
        Cancelling leaves them as they were for the original quantity, which is what the parser must
        scale from.
        """
        order_data = _load_order(self.FIXTURE)
        line = order_data['lineItems'][0]

        def money(amount):
            value = {'amount': amount, 'currencyCode': 'PLN'}
            return {'shopMoney': value, 'presentmentMoney': value}

        line['quantity'] = 2
        line['discountAllocations'] = [{
            'allocatedAmountSet': money('6.0'),
            'discountApplication': {'code': 'SAVE6'},
        }]
        line['taxLines'] = [{
            'rate': 0.23,
            'ratePercentage': 23.0,
            'source': 'Shopify',
            'title': 'PL VAT',
            'priceSet': money('5.52'),
        }]
        line['duties'] = [{
            'id': 'gid://shopify/Duty/1',
            'countryCodeOfOrigin': 'PL',
            'harmonizedSystemCode': None,
            'price': money('4.0'),
            'taxLines': [],
        }]
        return order_data

    def test_lines_use_original_quantity(self):
        lines = self._order(_load_order(self.FIXTURE)).parse_lines()

        self.assertEqual(len(lines), 1)
        line = lines[0]
        self.assertEqual(line['id'], self.LINE_ID)
        self.assertEqual(line['product_id'], '7994572898596-43765526364452')
        self.assertEqual(line['product_uom_qty'], 1)
        self.assertEqual(line['price_unit'], 15.0)
        self.assertEqual(line['external_location_id'], self.LOCATION_ID)

    def test_location_with_multiple_fulfillment_orders(self):
        cases = [(self.LOCATION_ID, self.LOCATION_ID), ('80295690533', False), (None, self.LOCATION_ID)]
        for location_id, expected_location in cases:
            with self.subTest(location_id=location_id):
                order_data = _load_order(self.FIXTURE)
                order_data['lineItems'][0]['quantity'] = 2
                fulfillment_orders = order_data['fulfillmentOrders']
                second_order = copy.deepcopy(fulfillment_orders[0])
                second_order['id'] = 'gid://shopify/FulfillmentOrder/11678756241701'
                second_order['lineItems'][0]['id'] = 'gid://shopify/FulfillmentOrderLineItem/33192561377573'
                second_order['assignedLocation']['location']['id'] = (
                    f'gid://shopify/Location/{location_id}' if location_id else None
                )
                fulfillment_orders.insert(0, second_order)

                lines = self._order(order_data).parse_lines()

                self.assertEqual(len(lines), 1)
                self.assertEqual(lines[0]['product_uom_qty'], 2)
                self.assertEqual(lines[0]['external_location_id'], expected_location)

    def test_total_is_original(self):
        order_data = _load_order(self.FIXTURE)

        self.assertEqual(self._order(order_data).parse_price_total(), 15.0)
        self.assertEqual(
            self._order(copy.deepcopy(order_data), enable_returns_refunds_sync=True).parse_price_total(),
            15.0,
        )

    def test_discount_tax_and_duty_use_original_quantity(self):
        lines = self._order(self._order_with_discount_tax_and_duty()).parse_lines()

        self.assertEqual(len(lines), 1)
        line = lines[0]
        self.assertEqual(line['product_uom_qty'], 2)

        self.assertEqual(line['discount']['discount_amount'], 6.0)
        self.assertEqual(line['discount']['discount_allocations'], [{
            'code': 'SAVE6',
            'discount_amount': 6.0,
            'discount_amount_tax_incl': 0,
        }])
        self.assertEqual(len(line['taxes']), 1)
        self.assertEqual([x['amount'] for x in line['duties']], [4.0])

    def test_import_creates_cancelled_order_with_lines(self):
        """Import the payload end to end. With the total difference correction on and no correction
        products set, any gap between the lines and the Shopify total fails the import."""
        self.integration.use_order_total_difference_correction = True
        self.integration.positive_price_difference_product_id = False
        self.integration.negative_price_difference_product_id = False

        order_data = _load_order(self.FIXTURE)
        # Point the line at a variant mapped in the test data.
        line = order_data['lineItems'][0]
        line['product'] = {'id': 'gid://shopify/Product/9154587918000'}
        line['variant']['id'] = 'gid://shopify/ProductVariant/49620724449000'
        line['variant']['product'] = {'id': 'gid://shopify/Product/9154587918000'}

        input_file = self.integration._create_input_file_from_received_data({
            'id': '10901396980004',
            'data': order_data,
        })
        input_file.update_required = False
        input_file = self._set_permissions(input_file)

        order = self.integration.create_order_from_input(input_file.id)

        self.assertEqual(order.state, 'cancel')
        self.assertEqual(order.order_line.product_id, self.product1)
        self.assertEqual(order.order_line.product_uom_qty, 1.0)
        self.assertEqual(order.order_line.price_unit, 15.0)
        self.assertEqual(order.amount_total, 15.0)
