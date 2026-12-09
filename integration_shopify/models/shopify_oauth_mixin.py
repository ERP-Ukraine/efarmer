# See LICENSE file for full copyright and licensing details.

import logging
from datetime import timedelta
from typing import Union

from psycopg2.errors import SerializationFailure

from odoo import api, models, _
from odoo.exceptions import UserError

from ..shopify_api import SHOPIFY
from ..shopify.exceptions import ShopifyRefreshTokenRevoked
from ..shopify.oauth import refresh_tokens, token_expires_before
from ..tools import prepare_shopify_url, utc_now


_logger = logging.getLogger(__name__)

# An access token lives one hour. On use it is renewed when less than 5 minutes are left. The cron runs every
# 15 minutes, so it renews tokens with less than 30 minutes left, before they expire between two runs.
_TOKEN_MARGIN_ON_USE = timedelta(minutes=5)
_TOKEN_MARGIN_ON_CRON = timedelta(minutes=30)


class ShopifyOauthMixin(models.AbstractModel):
    """Everything `sale.integration` does about Shopify OAuth: the redirect URL and the renewal of expiring access
    tokens. Mixed into `sale.integration`; it relies on its settings helpers."""

    _name = 'shopify.oauth.mixin'
    _description = 'Shopify OAuth Mixin'

    def _prepare_shopify_oauth_redirect_url(self):
        return self._build_integration_route(
            'shopify',
            self.id,
            'oauth',
        )

    @api.model
    def _shopify_refresh_access_tokens_cron(self):
        """Renew the expiring access token of every connected Shopify integration that is about to lapse."""
        handled = self.browse()

        for integration in self.search([('type_api', '=', SHOPIFY)]):
            if integration in handled or not integration.api_access_granted:
                continue

            if not integration._shopify_token_expires_before(_TOKEN_MARGIN_ON_CRON):
                continue

            # Integrations of one app and store share the token pair, so one refresh serves them all
            handled |= integration._shopify_token_group()

            try:
                integration._shopify_refresh_access_token(_TOKEN_MARGIN_ON_CRON)
            except Exception as ex:
                # One integration must not stop the others
                _logger.error('Shopify "%s": access token refresh failed --> %s', integration.name, ex)

    def _shopify_is_app_of_original_database(self, client_id: str) -> bool:
        """Tell whether this is a neutralized copy and `client_id` is the app it was copied with.

        Its authorization would retire the refresh token of the original database. `neutralize.sql` clears the
        refresh token, so a stored one means the copy is already connected to an app of its own, which it may
        authorize again.

        :param client_id: Client ID of the app about to be authorized
        :return: True when the authorization must be refused
        """
        self.ensure_one()

        if not self.env['ir.config_parameter'].sudo().get_param('database.is_neutralized'):
            return False

        return (
            client_id == self.get_settings_value('client_id', '')
            and not self.get_settings_value('refresh_token', '')
        )

    def _shopify_token_expires_before(self, margin: timedelta) -> bool:
        """Quick check on the values this transaction sees. The refresh checks the saved values again."""
        self.ensure_one()

        return token_expires_before(
            self.get_settings_value('refresh_token', ''),
            self.get_settings_value('token_expires_at', ''),
            utc_now() + margin,
        )

    def _shopify_refresh_access_token(self, margin: timedelta):
        """Get a new token pair from Shopify and save it, unless another worker has just done it.

        The pair is saved and committed at once, so that other workers use it and a long job does not lock the
        settings. Two workers may refresh at the same time: both pairs work, so it does not matter which one is saved.

        :param margin: refresh only if the saved token expires within this time
        :raises UserError: Shopify refused the refresh token; the integrations of the app are disconnected
        """
        self.ensure_one()

        stored = self._read_stored_settings(
            'url', 'client_id', 'secret_key', 'refresh_token', 'token_expires_at',
        )

        if token_expires_before(stored['refresh_token'], stored['token_expires_at'], utc_now() + margin):
            try:
                tokens = refresh_tokens(
                    prepare_shopify_url(stored['url']),
                    stored['client_id'],
                    stored['secret_key'],
                    stored['refresh_token'],
                )
            except ShopifyRefreshTokenRevoked:
                disconnected = self._shopify_store_tokens_if_not_beaten(stored['refresh_token'], None)
                self._shopify_load_stored_tokens()

                # Not when an authorization has stored a new pair while Shopify was answering
                if disconnected:
                    raise UserError(_(
                        'The integration "%s" has lost access to Shopify. Open the integration and authorize it again.'
                    ) % self.name)

                return

            self._shopify_store_tokens_if_not_beaten(stored['refresh_token'], tokens)

        # The caller goes on with the token that is stored now, not the one its cache still holds
        self._shopify_load_stored_tokens()

    def _shopify_store_tokens_if_not_beaten(self, sent_refresh_token: str, tokens: Union[dict, None]) -> bool:
        """Like `_shopify_store_tokens`, but when another worker has saved its pair first, keep that one.

        Postgres refuses the second write with a serialization failure. Both pairs work, so nothing is lost.
        """
        try:
            return self._shopify_store_tokens(sent_refresh_token, tokens)
        except SerializationFailure:
            _logger.info('Shopify "%s": another worker stored its token pair first, using that one.', self.name)
            return False

    def _shopify_store_tokens(self, sent_refresh_token: str, tokens: Union[dict, None]) -> bool:
        """Save the new token pair for all integrations of the app, or disconnect them when `tokens` is None.

        :param sent_refresh_token: the refresh token sent to Shopify. If another one is saved by now, an authorization
            has saved a new pair meanwhile, and this answer is dropped
        :param tokens: values from `parse_token_response`, or None to disconnect
        :return: whether the answer was applied
        """
        # New cursor: committed at once, and it reads the saved refresh token, not the old copy this transaction sees
        with self.env.registry.cursor() as cr:
            integration = self.with_env(self.env(cr=cr, su=True))

            if integration.get_settings_value('refresh_token', '') != sent_refresh_token:
                return False

            for member in integration._shopify_token_group():
                if tokens is None:
                    member.set_settings_value('access_granted', 'False')
                    continue

                for key, value in tokens.items():
                    member.set_settings_value(key, value)

        return True

    def _shopify_load_stored_tokens(self):
        """Show this transaction the token pair that another transaction has just saved.

        Reading again with the ORM would not help: this transaction keeps seeing the data as it was when it began.
        """
        stored = self._read_stored_settings('key', 'refresh_token', 'token_expires_at', 'access_granted')

        for key, value in stored.items():
            # Not a write: Postgres would refuse to update a row that another transaction has changed meanwhile
            self.get_settings_field(key)._update_cache({'value': value})

        # Computed from the `access_granted` setting, whose cache was just replaced
        self.invalidate_recordset(['api_access_granted'])

    def _shopify_token_group(self):
        """Integrations that share one Shopify app on one store, and so one token pair (this one included)."""
        self.ensure_one()

        shop = prepare_shopify_url(self.get_settings_value('url', ''))
        client_id = self.get_settings_value('client_id', '')
        if not shop or not client_id:
            return self

        # sudo: the integrations of one app can belong to companies the current user does not see
        members = self.env['sale.integration.api.field'].sudo().search([
            ('name', '=', 'client_id'),
            ('value', '=', client_id),
        ]).sia_id.filtered(
            lambda x: x.type_api == SHOPIFY and prepare_shopify_url(x.get_settings_value('url', '')) == shop
        )

        return self | members

    def _shopify_sync_token_group(self):
        """Copy the token pair of this integration to the other integrations of the same app and store.

        A new authorization retires all other refresh tokens of the app, so their old pairs would stop working.
        Written in the transaction of the authorization, so that both are saved together.
        """
        self.ensure_one()

        values = {
            key: self.get_settings_value(key, '')
            for key in ('key', 'refresh_token', 'token_expires_at', 'access_granted')
        }

        for other in (self._shopify_token_group() - self).sudo():
            for key, value in values.items():
                other.set_settings_value(key, value)
