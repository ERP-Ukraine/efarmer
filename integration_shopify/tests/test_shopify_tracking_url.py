# See LICENSE file for full copyright and licensing details.

import json
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'test_shopify_tracking_url')
class TestShopifyTrackingUrl(TransactionCase):

    def test_tracking_url_plain_and_multi_parcel(self):
        """Shopify gets one url whether the carrier returns a plain url or a JSON list of [number, url] pairs.

        An empty list sends none.
        """
        product = self.env['product.product'].create({'name': 'Delivery', 'type': 'service'})
        carrier = self.env['delivery.carrier'].create({
            'name': 'Carrier',
            'product_id': product.id,
            'integration_send_tracking_url': True,
        })
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.env.ref('stock.picking_type_out').id,
            'carrier_id': carrier.id,
            'carrier_tracking_ref': 'TRK1,TRK2',
        })
        cases = [
            ('https://track.example/TRK1', 'https://track.example/TRK1'),
            (json.dumps([['TRK1', 'https://track.example/TRK1']]), 'https://track.example/TRK1'),
            (
                json.dumps([['TRK1', 'https://track.example/TRK1'], ['TRK2', 'https://track.example/TRK2']]),
                'https://track.example/TRK1',
            ),
            ('[]', False),
        ]

        for link, expected in cases:
            with self.subTest(link=link), patch.object(type(carrier), 'get_tracking_link', return_value=link):
                picking.invalidate_recordset(['carrier_tracking_url'])

                self.assertEqual(picking.carrier_tracking_url_prop, expected)
