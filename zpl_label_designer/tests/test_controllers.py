# Copyright 2026 VentorTech OU
# See LICENSE file for full copyright and licensing details.

from odoo.tests import tagged

from .common import TestZldHttpCommon


API_KEY = 'test-zld-api-key'


@tagged('post_install', '-at_install', 'zld_controllers')  # can be run by test-tag
class TestZldController(TestZldHttpCommon):
    """
    Tests of the Designer API for image fields
    """

    @classmethod
    def setUpClass(cls):
        super(TestZldController, cls).setUpClass()

        # The auth='none' routes are served on a readonly cursor, and add_env opens a read/write
        # one inside it. Test cursors cannot nest like that, so run as a server without a read
        # replica.
        cls.set_registry_readonly_mode(False)

        cls._create_image_records()
        cls.env['ir.config_parameter'].sudo().set_param('zpl_label_designer.api_key', API_KEY)

        # Lot label as the Designer asks for its preview
        cls.lot_preview_request = {
            'model': 'stock.lot',
            'fields': {'name': None, 'ref': None},
        }
        cls.lot_image = {
            'key': '1729412345678',
            'field': 'product_id.image_1920',
            'x': 10,
            'y': 20,
            'width': 50,
            'height': 50,
        }

    def _call_api(self, path, data=None):
        """
        Call the Designer API of the test database: GET, or POST if there is data to send
        """
        return self.url_open(
            f'/zld/{self.env.cr.dbname}/{path}',
            json=data,
            headers={'ZLD-API-KEY': API_KEY},
        )

    def test_ping_features(self):
        """
        Test that ping reports image fields among the features, which the Designer checks
        instead of the module version
        """
        response = self._call_api('ping')

        self.assertEqual(response.status_code, 200, 'The designer must be able to query supported features')
        self.assertEqual(response.json()['data']['features'], ['image_fields'], 'Advertise Binary image support')

    def test_fields_binary(self):
        """
        Test that binary fields are offered for labels
        """
        response = self._call_api('fields/product.product')

        self.assertEqual(response.status_code, 200, 'The designer must be able to query product fields')
        self.assertIn(
            {'name': 'image_1920', 'label': 'Image', 'type': 'binary', 'comodel': None},
            response.json()['data'],
            'The designer must be offered Binary image fields',
        )

    def test_preview_images(self):
        """
        Test that the preview returns the ZPL of each image under "IMAGE:<key>", made of
        a record with an image
        """
        preview_request = dict(self.lot_preview_request, images=[self.lot_image])

        response = self._call_api('preview', preview_request)

        self.assertEqual(response.status_code, 200, 'The designer must receive image preview data')
        self.assertEqual(response.json()['data'], {
            'name': 'ZLD-0002',
            'ref': 'Test Lot With Image',
            'IMAGE:1729412345678': self._get_label_image_zpl(self.product_with_image.image_1920),
        }, 'The response must include image ZPL under the requested key')

    def test_preview_without_images(self):
        """
        Test that the preview without images works as before: data of the first found record
        """
        response = self._call_api('preview', self.lot_preview_request)

        self.assertEqual(response.status_code, 200, 'Preview requests without images must remain supported')
        self.assertEqual(response.json()['data'], {
            'name': 'ZLD-0001',
            'ref': 'Test Lot Without Image',
        }, 'The response without images must retain the original field-only format')
