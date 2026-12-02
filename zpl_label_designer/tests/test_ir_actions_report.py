# Copyright 2026 VentorTech OU
# See LICENSE file for full copyright and licensing details.

from odoo.tests import tagged
from PIL import Image

from .. import utils_image
from ..models import ir_actions_report
from .common import TestZldCommon


@tagged('post_install', '-at_install', 'zld_ir_actions_report')  # can be run by test-tag
class TestIrActionsReport(TestZldCommon):
    """
    Tests of rendering labels with image fields
    """

    @classmethod
    def setUpClass(cls):
        super(TestIrActionsReport, cls).setUpClass()

        cls._create_image_records()
        cls.label = cls._create_label('product.product', 'image_1920', {})

        cls.product_with_wide_image = cls.env['product.product'].create({
            'name': 'Test Product With Wide Image',
            'image_1920': cls._image_value(Image.new('L', (60, 20))),
        })

    def _render_label(self, docids, data=None):
        """
        ZPL of the label printed for the records
        """
        zpl, _format = self.env['ir.actions.report']._render_qweb_text(
            self.label.action_report_id.report_name, docids, data)

        return zpl.decode()

    def test_print_label_images(self):
        """
        Test that each printed label has the image of its record, and that a record without
        an image prints the label without it
        """
        image_zpl = self._get_label_image_zpl(self.product_with_image.image_1920)
        wide_image_zpl = self._get_label_image_zpl(self.product_with_wide_image.image_1920)
        self.assertTrue(image_zpl, 'The square image must produce ZPL')
        self.assertTrue(wide_image_zpl, 'The wide image must produce ZPL')
        self.assertNotEqual(image_zpl, wide_image_zpl, 'Different images must produce different ZPL')

        zpl = self._render_label([
            self.product_with_image.id,
            self.product_with_wide_image.id,
            self.product_without_image.id,
        ])

        self.assertEqual(
            zpl, f'^XA{image_zpl}^XZ^XA{wide_image_zpl}^XZ^XA^XZ',
            'Each label must contain its own record image, or no image for an empty field',
        )

    def test_print_label_image_mode_and_rotation(self):
        # A grey top half distinguishes graphics mode and a clockwise turn from the defaults.
        image = Image.new('L', (60, 60), 255)
        image.paste(128, (0, 0, 60, 30))
        self.product_with_image.image_1920 = self._image_value(image)
        value = self.product_with_image.image_1920

        for mode, rotation in ((utils_image.GRAPHICS_MODE, 0), (utils_image.PHOTO_MODE, 90)):
            with self.subTest(mode=mode, rotation=rotation):
                self.label = self._create_label(
                    'product.product', 'image_1920', {}, mode=mode, rotation=rotation)

                zpl = self._render_label([self.product_with_image.id])
                image_zpl = self._get_label_image_zpl(value, mode, rotation)

                self.assertEqual(zpl, f'^XA{image_zpl}^XZ', 'Report rendering must pass the frame mode and rotation')
                self.assertNotEqual(
                    image_zpl, self._get_label_image_zpl(value), 'The fixture must distinguish non-default settings')

    def test_zld_image_logs_failed_conversion_once(self):
        mock_image_to_zpl = self._create_patch_object(ir_actions_report, 'image_to_zpl')
        mock_image_to_zpl.return_value = ''
        zld_image = self.env['ir.actions.report']._get_zld_image_function()

        with self.assertLogs(ir_actions_report.__name__, 'WARNING') as logs:
            for _copy in range(2):
                self.assertEqual(zld_image(
                    self.product_with_image, 'image_1920', 10, 20, 50, 50, utils_image.PHOTO_MODE, 0,
                ), '', 'A failed image conversion must not break printing')

        self.assertEqual(len(logs.output), 1, 'Copies reuse the cached failure without repeating the warning')
        self.assertIn('image_1920', logs.output[0], 'The warning must identify the image field')
        self.assertIn(str(self.product_with_image), logs.output[0], 'The warning must identify the record')
        mock_image_to_zpl.assert_called_once()

    def test_zld_image_cache_by_mode_and_rotation(self):
        """
        Test that an image is converted once per mode and rotation in one render
        """
        mock_image_to_zpl = self._create_patch_object(ir_actions_report, 'image_to_zpl')
        mock_image_to_zpl.side_effect = utils_image.image_to_zpl
        zld_image = self.env['ir.actions.report']._get_zld_image_function()

        frames = [
            (utils_image.PHOTO_MODE, 0),
            (utils_image.GRAPHICS_MODE, 0),
            (utils_image.PHOTO_MODE, 90),
            (utils_image.PHOTO_MODE, 0),
        ]
        for mode, rotation in frames:
            zld_image(self.product_with_image, 'image_1920', 10, 20, 50, 50, mode, rotation)

        self.assertEqual(mock_image_to_zpl.call_count, 3, 'Each mode and rotation needs a separate cached conversion')

    def test_print_label_image_cache(self):
        """
        Test that an image is converted once for all copies of a product in one print,
        and again in the next print
        """
        mock_image_to_zpl = self._create_patch_object(ir_actions_report, 'image_to_zpl')
        mock_image_to_zpl.side_effect = utils_image.image_to_zpl

        # The product label wizard prints a product once per copy
        data = {
            'is_zld_product_label': True,
            'quantity_by_product': {
                self.product_with_image.id: 3,
                self.product_with_wide_image.id: 2,
            },
        }

        zpl = self._render_label([], data)

        self.assertEqual(zpl.count('^XA'), 5, 'The wizard must print all requested copies')
        self.assertEqual(mock_image_to_zpl.call_count, 2, 'All copies must reuse one conversion per product')

        self._render_label([], data)

        self.assertEqual(mock_image_to_zpl.call_count, 4, 'A new print must start a new image conversion cache')
