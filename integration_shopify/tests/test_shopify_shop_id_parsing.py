# See LICENSE file for full copyright and licensing details.

from odoo.exceptions import UserError
from odoo.tests import tagged, TransactionCase

from odoo.addons.integration_shopify.tools import parse_shopify_shop_id, prepare_shopify_url


@tagged('post_install', '-at_install')
class TestShopifyShopIdParsing(TransactionCase):
    """The auth wizard accepts the usual ways of naming a store and keeps only its ID."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.integration = cls.env['sale.integration'].create({
            'name': 'Shop ID Parsing',
            'type_api': 'shopify',
        })

    def _wizard(self, url):
        return self.env['integration.auth.shopify'].create({
            'integration_id': self.integration.id,
            'url': url,
            'use_oauth': True,
            'client_id': 'test-client-id',
            'secret_key': 'test-secret',
        })

    def test_recognised_inputs_give_the_same_id(self):
        inputs = [
            'odoo-connector-demo15',
            '  Odoo-Connector-Demo15  ',
            'odoo-connector-demo15/',
            'https://admin.shopify.com/store/odoo-connector-demo15',
            'admin.shopify.com/store/odoo-connector-demo15/products/123?tab=all',
            'HTTPS://ADMIN.SHOPIFY.COM/store/Odoo-Connector-Demo15/',
            'odoo-connector-demo15.myshopify.com',
            'https://odoo-connector-demo15.myshopify.com',
            'http://odoo-connector-demo15.myshopify.com/admin/orders',
            'Odoo-Connector-Demo15.MyShopify.com/',
        ]
        for value in inputs:
            with self.subTest(value=value):
                self.assertEqual(parse_shopify_shop_id(value), 'odoo-connector-demo15')

    def test_unrecognised_inputs_give_none(self):
        inputs = [
            False,
            '',
            '   ',
            'www.awesome-shop.com',
            'https://awesome-shop.com/collections/all',
            'https://admin.shopify.com/',
            'https://admin.shopify.com/settings/general',
            'sub.awesome-shop.myshopify.com',
            'awesome shop',
            'awesome_shop',
            '-awesome-shop',
        ]
        for value in inputs:
            with self.subTest(value=value):
                self.assertIsNone(parse_shopify_shop_id(value))

    def test_oauth_link_uses_parsed_id(self):
        wizard = self._wizard('https://admin.shopify.com/store/odoo-connector-demo15')

        action = wizard.connect_to_shopify_oauth()

        self.assertEqual(wizard.url, 'odoo-connector-demo15')
        self.assertTrue(action['url'].startswith('https://odoo-connector-demo15.myshopify.com/admin/oauth/authorize?'))

    def test_saved_setting_is_parsed_id(self):
        wizard = self._wizard('odoo-connector-demo15.myshopify.com')

        wizard.connect_to_shopify_oauth()
        wizard.save_credentials()

        self.assertEqual(self.integration.get_settings_value('url'), 'odoo-connector-demo15')

    def test_unrecognised_input_raises_before_redirect(self):
        for value in ('www.awesome-shop.com', 'not a store'):
            with self.subTest(value=value):
                wizard = self._wizard(value)

                with self.assertRaises(UserError) as cm:
                    wizard.connect_to_shopify_oauth()

                self.assertIn('E614', cm.exception.args[0])
                self.assertFalse(wizard.authentication_redirected)
                self.assertEqual(wizard.url, value)

    def test_legacy_connect_raises_on_unrecognised_input(self):
        wizard = self._wizard('www.awesome-shop.com')
        wizard.use_oauth = False

        with self.assertRaises(UserError) as cm:
            wizard.connect_to_ecommerce_store()

        self.assertIn('E614', cm.exception.args[0])

    def test_onchange_shows_parsed_id_and_keeps_unrecognised_input(self):
        wizard = self._wizard('https://admin.shopify.com/store/odoo-connector-demo15')
        wizard._onchange_url()
        self.assertEqual(wizard.url, 'odoo-connector-demo15')

        wizard = self._wizard('www.awesome-shop.com')
        wizard._onchange_url()
        self.assertEqual(wizard.url, 'www.awesome-shop.com')

    def test_existing_setting_untouched_until_reconnect(self):
        self.integration.set_settings_value('url', 'Legacy-Shop.myshopify.com')

        action = self.integration._get_integration_auth_action()
        wizard = self.env['integration.auth.shopify'].with_context(**action['context']).create({})
        wizard.reset_credentials()

        self.assertEqual(self.integration.get_settings_value('url'), 'Legacy-Shop.myshopify.com')
        # The API client still resolves both forms to the same domain
        self.assertEqual(prepare_shopify_url('Legacy-Shop.myshopify.com'), 'legacy-shop.myshopify.com')
        self.assertEqual(prepare_shopify_url('legacy-shop'), 'legacy-shop.myshopify.com')
