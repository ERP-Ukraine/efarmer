# See LICENSE file for full copyright and licensing details.

from odoo.tests import tagged
from odoo.addons.integration.tools import ExternalImage, ProductType

from .init_integration_shopify import IntegrationShopifyBase
from .patch import ShopifyAPIClientPatchTest
from ..shopify.exceptions import ShopifyApiError


TEMPLATE_CODE = '10203545100500'
MEDIA_CODE = 'gid://shopify/MediaImage/1001'
OLD_SRC = 'https://cdn.shopify.com/old.jpg?v=1'
NEW_SRC = 'https://cdn.shopify.com/new.jpg?v=2'


@tagged('post_install', '-at_install', 'test_shopify_image_import')
class TestShopifyImageImport(IntegrationShopifyBase):

    def _image(self, src):
        return ExternalImage(
            integration_id=self.integration.id,
            code=MEDIA_CODE,
            name=src.rsplit('/', 1)[-1],
            src=src,
            is_cover=True,
            template_code=TEMPLATE_CODE,
            ttype=ProductType.PRODUCT_TEMPLATE,
        )

    def test_reimport_refreshes_image_source_before_download(self):
        external_template, __, __, __ = self.integration._import_external_product(
            [TEMPLATE_CODE],
            try_to_map=False,
            raise_error=False,
        )
        template = external_template.import_one_product(import_images=False)

        # The first import stores the URL the media had at that moment.
        external_template._process_images_in([self._image(OLD_SRC)])

        image_b64 = self._get_test_image('can_of_cola.png')

        def _get_image_data(adapter_self, src):
            if src != NEW_SRC:
                raise ShopifyApiError('404: Page not found')
            return image_b64

        self.patch(ShopifyAPIClientPatchTest, 'get_image_data', _get_image_data)

        # Shopify reissued the URL for the same media id; the image job must not
        # download the stale address stored by the previous import.
        external_template.with_context(queue_job__no_delay=1) \
            ._process_images_in([self._image(NEW_SRC)], receive_binaries=True)

        external_image = external_template.all_image_external_ids
        self.assertEqual(external_image.src, NEW_SRC)
        self.assertEqual(template.image_1920, image_b64)
