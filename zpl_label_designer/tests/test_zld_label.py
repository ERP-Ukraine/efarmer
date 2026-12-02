# Copyright 2026 VentorTech OU
# See LICENSE file for full copyright and licensing details.

import base64

from odoo.exceptions import AccessError, UserError
from odoo.service.model import call_kw
from odoo.tests import tagged
from PIL import Image

from .. import utils_image
from ..models import zld_label
from .common import TestZldCommon


@tagged('post_install', '-at_install', 'zld_label')  # can be run by test-tag
class TestZldLabel(TestZldCommon):
    """
    Tests of selecting a record for the label preview (_get_preview_domain),
    validating label fields (_validate_label_fields) and the label preview with image fields
    """

    @classmethod
    def setUpClass(cls):
        super(TestZldLabel, cls).setUpClass()

        cls._create_image_records()
        cls.Label = cls.env['zld.label']

        # Lot label as the Designer asks for its preview
        cls.lot_fields = {'name': None, 'ref': None}
        cls.lot_image = {
            'key': '1729412345678',
            'field': 'product_id.image_1920',
            'x': 10,
            'y': 20,
            'width': 50,
            'height': 50,
        }
        cls.preview_files = cls.env['ir.attachment'].create([
            {'name': 'Empty'},
            {'name': 'SVG', 'datas': base64.b64encode(b'<svg xmlns="http://www.w3.org/2000/svg"/>')},
            {'name': 'PNG', 'datas': cls._image_value(Image.new('L', (8, 8)))},
            {'name': 'Unused', 'datas': cls._image_value(Image.new('L', (8, 8)))},
        ])

    def test_get_preview_domain_fields(self):
        """
        Test that the domain requires stored fields used in the label to be set
        """

        domain = self.Label._get_preview_domain(self.env['product.product'], {
            'default_code': None,
            'FORMULA:doc.barcode[:5]': None,
            'FORMULA:doc.barcode or doc.default_code': None,
            # Fields not stored in the product variant table can't be used in the search domain
            'display_name': None,
            'FORMULA:doc.name[:5]': None,
        })

        self.assertEqual(domain, [
            ('default_code', '!=', False),
            ('barcode', '!=', False),
        ])

    def test_get_preview_domain_attributes(self):
        """
        Test that the domain requires all attributes used in the label, including attributes
        that don't create variants
        """

        fields = {
            "FORMULA:doc._get_attribute('Test Diameter')": None,
            'FORMULA:doc._get_attribute("Test Length")': None,
            # The same attribute in another formula doesn't add a condition
            "FORMULA:doc._get_attribute( 'Test Diameter' )[:2]": None,
        }

        for record, record_without_attributes in [
            (self.product_size_m, self.product_without_attributes),
            (self.product_tmpl, self.product_without_attributes.product_tmpl_id),
        ]:
            with self.subTest(model=record._name):
                Model = self.env[record._name]
                domain = self.Label._get_preview_domain(Model, fields)

                self.assertEqual(domain, [
                    ('attribute_line_ids.attribute_id', 'in', self.attribute_diameter.ids),
                    ('attribute_line_ids.attribute_id', 'in', self.attribute_length.ids),
                ])

                records = Model.search(domain)
                self.assertIn(record, records)
                self.assertNotIn(record_without_attributes, records)

    def test_get_preview_domain_translated_attribute(self):
        """
        Test that an attribute is found by its name in another installed language
        """

        fields = {"FORMULA:doc._get_attribute('Test Diámetro')": None}
        expected_domain = [('attribute_line_ids.attribute_id', 'in', self.attribute_diameter.ids)]

        domain = self.Label._get_preview_domain(self.env['product.product'], fields)
        self.assertEqual(domain, expected_domain)

        # An English name with a Spanish translation is found in the Spanish context as well
        domain = self.Label.with_context(lang='es_ES')._get_preview_domain(
            self.env['product.product'].with_context(lang='es_ES'),
            {"FORMULA:doc._get_attribute('Test Diameter')": None},
        )
        self.assertEqual(domain, expected_domain)

    def test_get_preview_domain_unknown_attribute(self):
        """
        Test that an unknown attribute doesn't add a condition
        """

        domain = self.Label._get_preview_domain(self.env['product.product'], {
            "FORMULA:doc._get_attribute('Test Unknown')": None,
            'default_code': None,
        })

        self.assertEqual(domain, [('default_code', '!=', False)])

    def test_get_preview_domain_other_models(self):
        """
        Test that attributes add no condition for models other than products
        """

        domain = self.Label._get_preview_domain(self.env['stock.lot'], {
            "FORMULA:doc.product_id._get_attribute('Test Diameter')": None,
        })

        self.assertEqual(domain, [('product_id', '!=', False)])

    def test_get_preview_domain_queries(self):
        """
        Test that attributes are searched by one query when their names are in the current
        language
        """

        fields = {
            "FORMULA:doc._get_attribute('Test Diameter')": None,
            "FORMULA:doc._get_attribute('Test Size')": None,
            "FORMULA:doc._get_attribute('Test Length')": None,
        }
        # Installed languages are cached on the first call
        self.env['res.lang'].get_installed()

        with self.assertQueryCount(1):
            domain = self.Label._get_preview_domain(self.env['product.product'], fields)

        self.assertEqual(len(domain), 3)

    def test_validate_label_fields_invalid_formula(self):
        """
        Test that a formula with invalid syntax is rejected, including formulas in related fields
        """

        # A valid formula passes
        self.Label._validate_label_fields('product.product', {
            "FORMULA:doc._get_attribute('Test Diameter')[:2]": None,
        })

        for fields in [
            {"FORMULA:doc._get_attribute('Test Diameter)": None},
            {'FORMULA:doc.name[:5': None},
            {'categ_id': {'FORMULA:doc.name[:5': None}},
        ]:
            with self.subTest(fields=fields):
                with self.assertRaises(UserError) as err:
                    self.Label._validate_label_fields('product.product', fields)

                self.assertIn('is invalid', str(err.exception))

    def test_validate_label_fields_rejects_binary_text(self):
        for model, fields in [
            ('product.product', {'image_1920': None}),
            ('stock.lot', {'product_id': {'image_1920': None}}),
            ('product.template', {'product_variant_ids': [{'image_1920': None}]}),
        ]:
            with self.subTest(model=model), self.assertRaises(UserError, msg='Binary fields cannot be printed as text'):
                self.Label._validate_label_fields(model, fields)

    def test_find_record_with_image_stops_at_first_printable_image(self):
        read_image = self._create_patch_object(zld_label, 'get_image_value')
        read_image.side_effect = utils_image.get_image_value

        record = self.Label._find_record_with_image(self.preview_files, ['datas'])

        self.assertEqual(record, self.preview_files[2], 'Skip empty fields and unsupported image formats')
        probes = [call.args[0] for call in read_image.call_args_list]
        self.assertEqual([probe.id for probe in probes], self.preview_files[:3].ids, 'Stop at the first image')

    def test_find_record_with_image_fallback(self):
        for records, expected in [
            (self.preview_files[:2], self.preview_files[1]),
            (self.preview_files[:1], self.preview_files[0]),
            (self.preview_files[:0], self.preview_files[:0]),
        ]:
            with self.subTest(records=records.ids):
                self.assertEqual(
                    self.Label._find_record_with_image(records, ['datas']), expected,
                    'Prefer a non-empty value, then the first record, including an empty recordset',
                )

    def test_get_preview_data_images(self):
        """
        Test that the preview has the ZPL of each image under its key, made of the first found
        record with an image
        """
        small_image = dict(self.lot_image, key='small', width=20, height=20)

        data = self.Label._get_preview_data(
            'stock.lot', self.lot_fields, [self.lot_image, small_image])

        image = self.product_with_image.image_1920
        self.assertEqual(data, {
            'name': 'ZLD-0002',
            'ref': 'Test Lot With Image',
            'IMAGE:1729412345678': utils_image.image_to_zpl(image, 10, 20, 50, 50),
            'IMAGE:small': utils_image.image_to_zpl(image, 10, 20, 20, 20),
        }, 'Each preview frame must use its own key and size on a record with an image')

    def test_get_preview_data_image_mode_and_rotation(self):
        """
        Test that each preview image is converted in its mode and rotation, and without them
        as an unrotated photo
        """
        # A grey top half: dithered as a photo, solid as graphics, on the right turned by 90 degrees
        image = Image.new('L', (60, 60), 255)
        image.paste(128, (0, 0, 60, 30))
        self.product_with_image.image_1920 = self._image_value(image)
        graphics_image = dict(self.lot_image, key='graphics', mode=utils_image.GRAPHICS_MODE)
        rotated_image = dict(self.lot_image, key='rotated', rotation=90)

        data = self.Label._get_preview_data(
            'stock.lot', self.lot_fields, [self.lot_image, graphics_image, rotated_image])

        value = self.product_with_image.image_1920
        images_zpl = {
            'IMAGE:1729412345678': utils_image.image_to_zpl(value, 10, 20, 50, 50),
            'IMAGE:graphics': utils_image.image_to_zpl(
                value, 10, 20, 50, 50, utils_image.GRAPHICS_MODE),
            'IMAGE:rotated': utils_image.image_to_zpl(value, 10, 20, 50, 50, rotation=90),
        }
        for key, zpl in images_zpl.items():
            self.assertEqual(data[key], zpl, 'Preview conversion must receive each frame mode and rotation')
        self.assertEqual(len(set(images_zpl.values())), 3, 'The fixture must distinguish all three frame settings')

    def test_get_preview_data_no_record_with_image(self):
        """
        Test that the preview is made of the first found record when no record has an image
        """
        self.product_with_image.image_1920 = False

        data = self.Label._get_preview_data('stock.lot', self.lot_fields, [self.lot_image])

        self.assertEqual(data, {
            'name': 'ZLD-0001',
            'ref': 'Test Lot Without Image',
            'IMAGE:1729412345678': '',
        }, 'Without any image, preview must use the first record and leave the image empty')

    def test_get_preview_data_rejects_non_image_value(self):
        unsupported_image = self.preview_files[1]
        find_record = self._create_patch_object(type(self.Label), '_get_random_record')
        find_record.return_value = unsupported_image
        image = dict(self.lot_image, field='datas')

        with self.assertRaises(UserError, msg='A non-image file must be rejected in preview') as error:
            self.Label._get_preview_data('ir.attachment', {}, [image])

        self.assertIn("'datas'", str(error.exception), 'Identify the field that holds the unsupported file')
        self.assertIn(unsupported_image.display_name, str(error.exception), 'Identify the preview record')

    def test_invalid_image_fields_are_rejected(self):
        """
        Test that preview and publishing reject missing fields and invalid image field types.
        """
        errors = {
            'product_id.no_image': "Field 'no_image' does not exist",
            'ref.image_1920': "Field 'ref' is not many2one field",
            'product_id.name': "Field 'name' is not a binary field",
        }
        for field, error in errors.items():
            with self.subTest(field=field), self.assertRaisesRegex(
                UserError, error, msg='Preview must reject invalid image paths',
            ):
                self.Label._get_preview_data(
                    'stock.lot', self.lot_fields, [dict(self.lot_image, field=field)])
            with self.subTest(field=field, action='publish'), self.assertRaisesRegex(
                UserError, error, msg='Publishing must reject invalid image paths',
            ):
                self._create_label('stock.lot', field, self.lot_fields)

    def test_null_image_fields_are_empty(self):
        attrs = {
            'qweb_xml': '<t/>',
            'model': 'product.product',
            'label_fields': {},
            'image_fields': None,
        }

        _qweb_xml, _label_fields, image_fields, _attrs = self.Label._prepare_data_for_label(attrs)

        self.assertEqual(image_fields, [], 'Null image_fields must be treated as an empty list')

    def test_preview_data_cannot_be_called_through_rpc(self):
        Label = self.Label.with_user(self.user)
        args = ['stock.lot', self.lot_fields]

        with self.assertRaises(AttributeError, msg='The former public preview method must be absent'):
            call_kw(Label, 'get_preview_data', args, {})
        with self.assertRaises(AccessError, msg='RPC must refuse the private preview method'):
            call_kw(Label, '_get_preview_data', args, {})

    def test_preview_rejects_invalid_image_frames(self):
        invalid_images = [{}, [self.lot_image] * (zld_label.PREVIEW_IMAGES_LIMIT + 1), [None], [{}]]
        for changes in (
            {'width': True}, {'width': 0},
            {'height': utils_image.IMAGE_MAX_FRAME_SIZE + 1},
        ):
            invalid_images.append([dict(self.lot_image, **changes)])

        for images in invalid_images:
            with self.subTest(images=images), self.assertRaises(UserError, msg='Preview must reject invalid frames'):
                self.Label._get_preview_data('stock.lot', self.lot_fields, images)

    def test_publish_and_update_label_preview_image(self):
        """
        Test that publishing and updating a label use image_fields to select its preview record.
        """
        label = self._create_label('stock.lot', 'product_id.image_1920', {
            'ref': None,
        })

        image_zpl = self._get_label_image_zpl(self.product_with_image.image_1920)
        self.assertEqual(label.preview, f'^XA{image_zpl}^XZ', 'Publishing must render a preview with an image')

        self.Label._update_label(label.id, {
            'model': 'stock.lot',
            'qweb_xml': label.view_id.arch_db,
            'label_fields': {'ref': None},
            'image_fields': ['product_id.image_1920'],
        })

        self.assertEqual(label.preview, f'^XA{image_zpl}^XZ', 'Updating must also select a record with an image')

    def test_preview_formula_can_use_time(self):
        """
        Test that a formula gets the time module in the preview, as it does when the label is printed
        """
        self.company.enable_formulas = True
        formula = "FORMULA:time.strftime('%Y') if doc.display_name else ''"

        data = self.Label._get_preview_data('product.product', {formula: None})

        self.assertTrue(data[formula])
