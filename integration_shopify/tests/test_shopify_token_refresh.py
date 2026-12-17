# See LICENSE file for full copyright and licensing details.

import json
from datetime import datetime, timedelta
from unittest.mock import patch as mock_patch

import requests

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import DEFAULT_SERVER_DATETIME_FORMAT, file_open, mute_logger

from .init_integration_shopify import IntegrationShopifyBase
from ..models import sale_integration, shopify_oauth_mixin
from ..tools import utc_now
from ..wizard import integration_auth_shopify


REFRESHED = {
    'access_token': 'shpua_new_access',
    'refresh_token': 'shprt_new_refresh',
    'expires_in': 3600,
    'refresh_token_expires_in': 7776000,
}

_FIVE_MINUTES = timedelta(minutes=5)


@tagged('post_install', '-at_install', 'test_shopify_token_refresh')
class TestShopifyTokenRefresh(IntegrationShopifyBase):
    """Expiring offline tokens live one hour, so the connector has to swap them for a new pair before they lapse."""

    def setUp(self):
        super().setUp()

        # The refresh runs in a cursor of its own; in the test it has to be the cursor of the test
        self.enterContext(self.enter_registry_test_mode())

        # Connections that already live in the database must not take part in the cron tests
        others = self.env['sale.integration'].search([('type_api', '=', 'shopify'), ('id', '!=', self.integration.id)])
        for other in others.filtered(lambda x: x.get_settings_value('refresh_token', '')):
            other.set_settings_value('refresh_token', '')

        self._connect(self.integration)
        self._set_expiry(minutes=3)

    def _connect(self, integration, access='shpua_old_access', refresh='shprt_old_refresh'):
        integration.set_settings_value('url', 'test-store')
        integration.set_settings_value('client_id', 'test-client-id')
        integration.set_settings_value('secret_key', 'test-client-secret')
        integration.set_settings_value('key', access)
        integration.set_settings_value('refresh_token', refresh)
        integration.set_settings_value('access_granted', 'True')
        self.env.flush_all()

    def _set_expiry(self, minutes, integration=None):
        value = (utc_now() + timedelta(minutes=minutes)).strftime(DEFAULT_SERVER_DATETIME_FORMAT)
        (integration or self.integration).set_settings_value('token_expires_at', value)
        self.env.flush_all()

    def _response(self, status_code, body):
        response = requests.Response()
        response.status_code = status_code
        response._content = json.dumps(body).encode()

        return response

    def _post(self, status_code=200, body=None):
        return mock_patch.object(
            requests, 'post', return_value=self._response(status_code, REFRESHED if body is None else body),
        )

    def _refresh_fails(self, status, body=None):
        """Run a refresh that Shopify answers with an error; return what it raised."""
        # Not assertRaises: it rolls back what the block wrote, and a disconnection is such a write
        with self._post(status, body or {}):
            try:
                self.integration._shopify_refresh_access_token(_FIVE_MINUTES)
            except (UserError, requests.HTTPError) as error:
                return error

    def _authorized_meanwhile(self, status_code, body):
        """A response of Shopify that arrives after an authorization has stored a new pair."""
        def post(*args, **kwargs):
            self.integration.set_settings_value('key', 'shpua_authorized')
            self.integration.set_settings_value('refresh_token', 'shprt_authorized')
            self.env.flush_all()
            return self._response(status_code, body)

        return mock_patch.object(requests, 'post', side_effect=post)

    def test_refresh_requests_new_pair_and_saves_it(self):
        before = self.integration.get_hash()

        with self._post() as post:
            self.integration._shopify_refresh_access_token(_FIVE_MINUTES)

        post.assert_called_once()
        self.assertEqual(post.call_args.args[0], 'https://test-store.myshopify.com/admin/oauth/access_token')
        self.assertEqual(post.call_args.kwargs['headers'], {'Accept': 'application/json'})
        self.assertEqual(post.call_args.kwargs['json'], {
            'client_id': 'test-client-id',
            'client_secret': 'test-client-secret',
            'grant_type': 'refresh_token',
            'refresh_token': 'shprt_old_refresh',
        })

        self.assertEqual(self.integration.get_settings_value('key'), 'shpua_new_access')
        self.assertEqual(self.integration.get_settings_value('refresh_token'), 'shprt_new_refresh')

        expires_at = datetime.strptime(
            self.integration.get_settings_value('token_expires_at'), DEFAULT_SERVER_DATETIME_FORMAT,
        )
        self.assertAlmostEqual((expires_at - utc_now()).total_seconds(), 3600, delta=60)

        # The adapter cache is keyed on the settings, so the new token reaches the next adapter call
        self.assertNotEqual(self.integration.get_hash(), before)

    def test_only_a_refused_refresh_token_disconnects_the_app(self):
        sibling = self.integration.copy({'name': 'Shopify, second company'})
        self._connect(sibling)

        for status in (400, 500):
            with self.subTest(status=status):
                self.assertIsInstance(self._refresh_fails(status), requests.HTTPError)
                self.assertTrue(self.integration.api_access_granted)
                self.assertTrue(sibling.api_access_granted)

        # Shopify answers 401 for a dead refresh token; the error code is `invalid_grant`, not the documented one
        error = self._refresh_fails(401, {'error': 'invalid_grant'})

        # The siblings were written by another environment
        self.env.invalidate_all()

        self.assertIsInstance(error, UserError)
        self.assertFalse(self.integration.api_access_granted)
        self.assertFalse(sibling.api_access_granted)
        self.assertEqual(self.integration.get_settings_value('key'), 'shpua_old_access')

    def test_refusal_after_a_new_authorization_does_not_disconnect(self):
        # The old refresh token is dead, which says nothing about the pair the authorization has stored
        with self._authorized_meanwhile(401, {'error': 'invalid_grant'}):
            self.integration._shopify_refresh_access_token(_FIVE_MINUTES)

        self.assertTrue(self.integration.api_access_granted)
        self.assertEqual(self.integration.get_settings_value('key'), 'shpua_authorized')

    def test_answer_after_a_new_authorization_is_dropped(self):
        # It was issued before the authorization, which has retired it
        with self._authorized_meanwhile(200, REFRESHED):
            self.integration._shopify_refresh_access_token(_FIVE_MINUTES)

        self.assertEqual(self.integration.get_settings_value('key'), 'shpua_authorized')
        self.assertEqual(self.integration.get_settings_value('refresh_token'), 'shprt_authorized')

    def test_adapter_is_built_with_a_refreshed_token(self):
        # The cron may not have run yet, for example after downtime
        with self._post() as post:
            self.integration._build_adapter()

        post.assert_called_once()
        self.assertEqual(self.integration.get_settings_value('key'), 'shpua_new_access')

    def test_adapter_is_built_even_if_the_refresh_fails(self):
        with mute_logger(sale_integration.__name__), self._post(500, {}):
            self.integration._build_adapter()

        self.assertEqual(self.integration.get_settings_value('key'), 'shpua_old_access')

    def test_connection_test_renews_the_token_and_keeps_it(self):
        # The cron is off in a neutralized copy; the wizard holds the token it was opened with
        self.integration.set_settings_value('use_oauth', 'True')
        wizard = self.integration.create_auth_wizard()

        with self._post() as post, mock_patch.object(integration_auth_shopify, 'ShopifyGraphQL') as gql:
            gql.return_value.Shop.myshopifyDomain = 'test-store.myshopify.com'
            wizard.test_connection()

        self.assertFalse(wizard.error_message)
        post.assert_called_once()
        self.assertEqual(gql.call_args.args[1], 'shpua_new_access')
        self.assertEqual(self.integration.get_settings_value('key'), 'shpua_new_access')

    def test_cron_refreshes_only_integrations_that_need_it(self):
        fresh = self.integration.copy({'name': 'Shopify with a fresh token'})
        legacy = self.integration.copy({'name': 'Shopify with a token that never expires'})
        self._connect(fresh)
        self._connect(legacy)
        fresh.set_settings_value('client_id', 'fresh-client-id')
        legacy.set_settings_value('client_id', 'legacy-client-id')

        self._set_expiry(minutes=120, integration=fresh)
        legacy.set_settings_value('refresh_token', '')
        self.env.flush_all()

        with self._post() as post:
            self.env['sale.integration']._shopify_refresh_access_tokens_cron()

        self.assertEqual(post.call_count, 1)
        self.assertEqual(self.integration.get_settings_value('key'), 'shpua_new_access')
        self.assertEqual(fresh.get_settings_value('key'), 'shpua_old_access')
        self.assertEqual(legacy.get_settings_value('key'), 'shpua_old_access')

    def test_cron_goes_on_after_a_failure(self):
        other = self.integration.copy({'name': 'Shopify, second store'})
        self._connect(other, refresh='shprt_other')
        other.set_settings_value('url', 'other-store')
        self._set_expiry(minutes=5, integration=other)

        # Records come back in id order: the test integration first, the copy second
        with mute_logger(shopify_oauth_mixin.__name__), \
                mock_patch.object(requests, 'post', side_effect=[
                    self._response(401, {'error': 'invalid_grant'}), self._response(200, REFRESHED),
                ]):
            self.env['sale.integration']._shopify_refresh_access_tokens_cron()

        self.assertFalse(self.integration.api_access_granted)
        self.assertEqual(other.get_settings_value('key'), 'shpua_new_access')

        # A disconnected integration is not asked again, neither on the next run nor when a job builds its adapter
        with self._post() as post:
            self.env['sale.integration']._shopify_refresh_access_tokens_cron()
            self.integration._build_adapter()

        post.assert_not_called()

    def test_neutralization_drops_refresh_tokens_of_shopify_integrations_only(self):
        other_type = self.env['sale.integration'].search([('type_api', '!=', 'shopify')], limit=1)
        if other_type:
            other_type.set_settings_value('refresh_token', 'token-of-another-platform')

        self.env.flush_all()

        with file_open('integration_shopify/data/neutralize.sql') as f:
            self.env.cr.execute(f.read())

        self.env.invalidate_all()

        self.assertEqual(self.integration.get_settings_value('refresh_token'), '')
        self.assertEqual(self.integration.get_settings_value('key'), 'shpua_old_access')
        # The copy has to be authorized with an app of its own
        self.assertFalse(self.integration.api_access_granted)

        if other_type:
            self.assertEqual(other_type.get_settings_value('refresh_token'), 'token-of-another-platform')

    def test_export_leaves_out_the_refresh_token(self):
        wizard = self.env['import.export.integration.wizard'].create({'integration_id': self.integration.id})

        wizard.action_export()

        exported = json.loads(wizard.output)['fields']
        self.assertNotIn('refresh_token', exported)
        self.assertEqual(exported['key']['value'], 'shpua_old_access')
