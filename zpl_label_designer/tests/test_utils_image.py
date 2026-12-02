# Copyright 2026 VentorTech OU
# See LICENSE file for full copyright and licensing details.

import base64
import re

from odoo.tests import tagged
from odoo.tools import file_open
from PIL import Image, ImageFile

from .. import utils_image
from .common import TestZldCommon


LOGGER = 'odoo.addons.zpl_label_designer.utils_image'

# Odoo demo picture: a chair on a white background, JPEG 500x500
CHAIR_IMAGE = 'product/static/img/product_chair.jpg'


@tagged('post_install', '-at_install', 'zld_utils_image')  # can be run by test-tag
class TestUtilsImage(TestZldCommon):
    """
    Tests of converting Binary field images to ZPL
    """

    @classmethod
    def setUpClass(cls):
        super(TestUtilsImage, cls).setUpClass()

        with file_open(CHAIR_IMAGE, 'rb') as chair:
            cls.chair_value = base64.b64encode(chair.read())

    def test_empty_value(self):
        """
        Test that an empty field prints nothing and logs nothing
        """
        for value in (False, None, '', b''):
            with self.subTest(value=value), self.assertNoLogs(LOGGER):
                self.assertFalse(utils_image.is_printable_image(value), 'An empty value is not a printable image')
                self.assertEqual(utils_image.image_to_zpl(value, 0, 0, 100, 100), '', 'Empty fields must add no ZPL')

    def test_not_image(self):
        """
        Test that a field without a printable image prints nothing and logs a warning
        """
        # A wrong byte in the PNG header: its checksum fails
        png = bytearray(base64.b64decode(self._image_value(Image.new('L', (100, 100)))))
        png[20] ^= 0xFF
        values = {
            'pdf': base64.b64encode(b'%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF\n'),
            'svg': base64.b64encode(b'<svg xmlns="http://www.w3.org/2000/svg" width="9"/>'),
            'text': base64.b64encode(b'Not an image'),
            'not base64': 'Not base64!',
            'broken png': base64.b64encode(png),
        }
        for name, value in values.items():
            with self.subTest(value=name), self.assertLogs(LOGGER, 'WARNING'):
                self.assertFalse(utils_image.is_printable_image(value), 'Unsupported files are not printable images')
                self.assertEqual(utils_image.image_to_zpl(value, 0, 0, 100, 100), '', 'Unsupported files add no ZPL')

    def test_is_printable_image_reads_only_header(self):
        value = self._image_value(Image.new('L', (100, 100)))
        mock_load = self._create_patch_object(ImageFile.ImageFile, 'load')

        self.assertTrue(utils_image.is_printable_image(value), 'A PNG header identifies a printable image')
        mock_load.assert_not_called()

    def test_too_large_image(self):
        """
        Test that an image above 50 Mpx prints nothing and is not decoded
        """
        # 7072x7072 = 50.01 Mpx in a 6 KB file
        value = self._image_value(Image.new('1', (7072, 7072)))
        mock_load = self._create_patch_object(ImageFile.ImageFile, 'load')

        with self.assertLogs(LOGGER, 'WARNING') as logs:
            self.assertEqual(utils_image.image_to_zpl(value, 0, 0, 100, 100), '', 'Oversized images must add no ZPL')

        self.assertIn('7072x7072', logs.output[0], 'The warning must identify the oversized image dimensions')
        mock_load.assert_not_called()

    def test_invalid_frame_size_is_not_printed(self):
        for width, height in ((0, 50), (50, utils_image.IMAGE_MAX_FRAME_SIZE + 1)):
            with self.subTest(width=width, height=height), self.assertLogs(LOGGER, 'WARNING'):
                self.assertEqual(
                    utils_image.image_to_zpl(self.chair_value, 0, 0, width, height), '',
                    'Invalid frames must be skipped during printing',
                )

        self.assertTrue(
            utils_image.image_to_zpl(self.chair_value, 0, 0, utils_image.IMAGE_MAX_FRAME_SIZE, 1),
            'The maximum supported side must remain printable',
        )

    def test_transparent_image(self):
        """
        Test that a transparent background is printed white
        """
        # Transparent points are black, a black square in the middle is opaque
        rgba = Image.new('RGBA', (100, 100), (0, 0, 0, 0))
        rgba.paste((0, 0, 0, 255), (25, 25, 75, 75))
        la = Image.new('LA', (100, 100), (0, 0))
        la.paste((0, 255), (25, 25, 75, 75))
        palette = Image.new('P', (100, 100), 0)
        palette.putpalette([0, 0, 0] * 2)
        palette.paste(1, (25, 25, 75, 75))
        # RGB with a transparent colour (tRNS): the background is that colour
        rgb = Image.new('RGB', (100, 100), (0, 0, 0))
        rgb.paste((0, 0, 1), (25, 25, 75, 75))

        values = {
            'RGBA': self._image_value(rgba),
            'LA': self._image_value(la),
            'P': self._image_value(palette, transparency=0),
            'RGB': self._image_value(rgb, transparency=(0, 0, 0)),
        }
        for mode, value in values.items():
            with self.subTest(mode=mode):
                bitmap = self._decode_zpl_image(utils_image.image_to_zpl(value, 0, 0, 100, 100))
                self.assertEqual(bitmap.getbbox(), (25, 25, 75, 75), 'Only the opaque square must be printed')
                self.assertEqual(bitmap.histogram()[255], 50 * 50, 'Transparent pixels must leave the paper white')

    def test_webp_image(self):
        """
        Test that WebP, as Odoo product forms store pictures, is printed
        """
        image = Image.new('RGBA', (100, 50), (0, 0, 0, 0))
        image.paste((0, 0, 0, 255), (0, 0, 50, 50))
        value = self._image_value(image, 'WEBP', lossless=True)

        self.assertTrue(utils_image.is_printable_image(value), 'WebP product images must remain printable')
        bitmap = self._decode_zpl_image(utils_image.image_to_zpl(value, 0, 0, 100, 50))

        self.assertEqual(bitmap.getbbox(), (0, 0, 50, 50), 'WebP must preserve opaque pixels and transparency')

    def test_exif_orientation(self):
        """
        Test that a photo is turned by its EXIF orientation before it is fitted
        """
        # Left half black; Orientation 6 turns it 90 degrees clockwise, so the top half is black
        image = Image.new('L', (64, 32), 255)
        image.paste(0, (0, 0, 32, 32))
        exif = Image.Exif()
        exif[0x0112] = 6
        value = self._image_value(image, 'JPEG', quality=100, exif=exif.tobytes())

        bitmap = self._decode_zpl_image(utils_image.image_to_zpl(value, 0, 0, 32, 64))

        self.assertEqual(bitmap.getbbox(), (0, 0, 32, 32), 'EXIF orientation must place the dark half at the top')

    def test_images_fit_and_center_in_frame(self):
        cases = [
            ((400, 100), (0, 76, 203, 127), 203 * 51),
            ((100, 400), (76, 0, 127, 203), 51 * 203),
            ((30, 10), (0, 67, 203, 135), 203 * 68),
        ]
        for size, box, black_dots in cases:
            with self.subTest(size=size):
                value = self._image_value(Image.new('L', size, 0))
                zpl = utils_image.image_to_zpl(value, 10, 20, 203, 203)

                self.assertTrue(zpl.startswith('^FO10,20^GFA,'), 'The image must start at the frame coordinates')
                bitmap = self._decode_zpl_image(zpl)
                self.assertEqual(bitmap.getbbox(), box, 'Fit and center the image while preserving its proportions')
                self.assertEqual(bitmap.histogram()[255], black_dots, 'Frame margins and padding must stay white')

    def test_grey_and_colour_image(self):
        """
        Test that greys and colours are printed as a density of dots, and near-white as white
        """
        cases = {
            'near-white 240': ((240, 240, 240), 0, 0),
            'grey 128': ((128, 128, 128), 0.45, 0.55),
            'red': ((255, 0, 0), 0.65, 0.75),
        }
        for name, (colour, low, high) in cases.items():
            with self.subTest(colour=name):
                value = self._image_value(Image.new('RGB', (200, 200), colour))

                bitmap = self._decode_zpl_image(utils_image.image_to_zpl(value, 0, 0, 200, 200))

                share = bitmap.histogram()[255] / (200 * 200)
                self.assertGreaterEqual(share, low, 'Dithering must keep the expected density of dark pixels')
                self.assertLessEqual(share, high, 'Dithering must not make the image darker than expected')

    def test_16_bit_grey_png_preserves_transparency_and_midtones(self):
        for transparency in (None, 0, 0x8000):
            with self.subTest(transparency=transparency):
                image = Image.new('I', (200, 100), 0x8000 if transparency is None else transparency)
                image.paste(0x8001, (100, 0, 200, 100))
                params = {} if transparency is None else {'transparency': transparency}
                value = self._image_value(image, **params)

                bitmap = self._decode_zpl_image(utils_image.image_to_zpl(value, 0, 0, 200, 100))

                if transparency is not None:
                    self.assertIsNone(bitmap.crop((0, 0, 100, 100)).getbbox(), 'Transparent pixels must print white')
                share = bitmap.crop((100, 0, 200, 100)).histogram()[255] / (100 * 100)
                self.assertGreaterEqual(share, 0.45, '16-bit mid-grey must print as dots instead of white')
                self.assertLessEqual(share, 0.55, 'Opaque mid-grey must keep its tone')

    def test_graphics_mode(self):
        """
        Test that the graphics mode prints a dark grey drawing solid black, while the photo mode
        dithers it
        """
        # Icons are often drawn in a dark grey, like #2B2B2B
        image = Image.new('L', (100, 100), 255)
        image.paste(43, (25, 25, 75, 75))
        value = self._image_value(image)

        photo = self._decode_zpl_image(utils_image.image_to_zpl(value, 0, 0, 100, 100))
        graphics = self._decode_zpl_image(
            utils_image.image_to_zpl(value, 0, 0, 100, 100, utils_image.GRAPHICS_MODE))

        self.assertLess(photo.histogram()[255], 50 * 50, 'Photo mode must dither the grey square')
        self.assertEqual(graphics.getbbox(), (25, 25, 75, 75), 'Graphics mode must retain the square bounds')
        self.assertEqual(graphics.histogram()[255], 50 * 50, 'Graphics mode must print the grey square solid black')

    def test_graphics_threshold(self):
        """
        Test that the graphics mode splits the image between its own dark and light points:
        the white padding of the frame does not move the threshold
        """
        # Two light greys; with the padding counted the threshold would fall between 220 and 255
        image = Image.new('L', (100, 50), 220)
        image.paste(180, (0, 0, 50, 50))
        value = self._image_value(image)

        bitmap = self._decode_zpl_image(
            utils_image.image_to_zpl(value, 0, 0, 100, 100, utils_image.GRAPHICS_MODE))

        # The image is centred vertically, rows 25-74: its darker half is black
        self.assertEqual(bitmap.getbbox(), (0, 25, 50, 75), 'Find the threshold from the image without frame padding')
        self.assertEqual(bitmap.histogram()[255], 50 * 50, 'Only the darker half must be printed')

    def test_graphics_low_contrast_images_use_fixed_threshold(self):
        for level, peak, black_dots in ((100, 100, 50 * 50), (200, 200, 0), (224, 255, 0)):
            with self.subTest(level=level, peak=peak):
                image = Image.new('L', (50, 50), level)
                image.putpixel((0, 0), peak)
                value = self._image_value(image)

                bitmap = self._decode_zpl_image(
                    utils_image.image_to_zpl(value, 0, 0, 50, 50, utils_image.GRAPHICS_MODE))

                self.assertEqual(
                    bitmap.histogram()[255], black_dots,
                    'Low contrast must preserve dark images and keep light or slightly noisy backgrounds white',
                )

    def test_unknown_mode_and_rotation_use_defaults(self):
        default_zpl = utils_image.image_to_zpl(self.chair_value, 0, 0, 100, 100)

        for setting, value in (('mode', 'dither'), ('rotation', 45)):
            with self.subTest(setting=setting):
                with self.assertLogs(LOGGER, 'WARNING') as logs:
                    zpl = utils_image.image_to_zpl(self.chair_value, 0, 0, 100, 100, **{setting: value})

                self.assertEqual(zpl, default_zpl, 'Unknown settings must fall back to an unrotated photo')
                self.assertIn(str(value), logs.output[0], 'The warning must identify the unsupported setting value')

    def test_rotation(self):
        """
        Test that the image is turned clockwise by the rotation of its frame and fitted into
        the area of the frame on the label
        """
        # A black top-left quarter of a wide image
        image = Image.new('L', (100, 50), 255)
        image.paste(0, (0, 0, 50, 25))
        value = self._image_value(image)

        # Rotation: the area of the frame on the label and where the quarter is in it
        cases = {
            90: (50, 100, (25, 0, 50, 50)),
            180: (100, 50, (50, 25, 100, 50)),
            270: (50, 100, (0, 50, 25, 100)),
        }
        for rotation, (width, height, box) in cases.items():
            with self.subTest(rotation=rotation):
                bitmap = self._decode_zpl_image(
                    utils_image.image_to_zpl(value, 0, 0, width, height, rotation=rotation))

                self.assertEqual(bitmap.getbbox(), box, 'Rotate clockwise and fit within the rotated frame')
                self.assertEqual(bitmap.histogram()[255], 50 * 25, 'Quarter turns must preserve all dark pixels')

    def test_rle_compression(self):
        """
        Test the ZPL compression against a decoder
        """
        # The whole output for an all-black 8x2 image: one byte per row, F to the end, same row
        value = self._image_value(Image.new('L', (8, 2), 0))
        self.assertEqual(
            utils_image.image_to_zpl(value, 10, 20, 8, 2), '^FO10,20^GFA,2,2,1,!:^FS',
            'Compress a solid black row and repeat it with the ZPL row marker',
        )

        rows = [
            '0' * 600,
            '0' * 600,
            'F' * 600,
            'F' * 43 + '1' + '0' * 556,
            '1' + '2' * 500 + '3' * 99,
            ''.join('%X' % (i % 16) for i in range(600)),
        ]
        compressed = utils_image._compress(rows)

        # White row, same row, black row, 43 F = 'hIF', 500 = 419 'zY' + 81 'jG', 99 = 'jY'
        self.assertTrue(compressed.startswith(',:!hIF1,1zY2jG2jY3'), 'Encode row fills, repeats and long runs as ZPL')
        self.assertEqual(
            self._decode_zpl_compression(compressed, 300),
            bytes.fromhex(''.join(rows)),
            'Decoding must restore every source byte',
        )

        # A photo: the decoded data is the bitmap
        bitmap = utils_image._to_bitmap(self._open_image_value(self.chair_value), 406, 406)
        zpl = utils_image._to_graphic_fields(bitmap, 0, 0)
        self.assertEqual(self._decode_zpl_image(zpl).tobytes(), bitmap.tobytes(), 'Compression must preserve bytes')

    def test_stripes(self):
        """
        Test that data above the 99 999 bytes of ^GF is cut into stripes that follow each other
        """
        # 800 dots = 100 bytes a row, so 999 rows a stripe
        zpl = utils_image.image_to_zpl(self.chair_value, 5, 7, 800, 2500)

        self.assertEqual(
            re.findall(r'\^FO(\d+),(\d+)\^GFA,(\d+),', zpl),
            [('5', '7', '99900'), ('5', '1006', '99900'), ('5', '2005', '50200')],
            'Split the image into consecutive stripes within the ZPL byte limit',
        )
        bitmap = utils_image._to_bitmap(self._open_image_value(self.chair_value), 800, 2500)
        self.assertEqual(self._decode_zpl_image(zpl).tobytes(), bitmap.tobytes(), 'Joining stripes must preserve bytes')
