# See LICENSE file for full copyright and licensing details.

from datetime import datetime, timedelta

import requests

from odoo.tools import DEFAULT_SERVER_DATETIME_FORMAT

from .exceptions import ShopifyRefreshTokenRevoked
from ..tools import utc_now


_TIMEOUT = 15
_HTTP_UNAUTHORIZED = 401


def parse_token_response(data: dict) -> dict:
    """
    Pick the settings values out of a response of the Shopify token endpoint.

    A token that never expires comes without `refresh_token` and `expires_in`; both are then left empty.

    :param data: JSON of the response
    :return: values for the `key`, `refresh_token` and `token_expires_at` settings
    """
    expires_at = ''

    if data.get('expires_in'):
        expires_at = (utc_now() + timedelta(seconds=int(data['expires_in']))).strftime(DEFAULT_SERVER_DATETIME_FORMAT)

    return {
        'key': data['access_token'],
        'refresh_token': data.get('refresh_token') or '',
        'token_expires_at': expires_at,
    }


def _request_tokens(shop: str, payload: dict) -> requests.Response:
    # Without `Accept` Shopify answers errors in HTML
    return requests.post(
        f'https://{shop}/admin/oauth/access_token',
        json=payload,
        headers={'Accept': 'application/json'},
        timeout=_TIMEOUT,
    )


def exchange_authorization_code(shop: str, client_id: str, client_secret: str, code: str) -> dict:
    """
    Swap the one-time authorization code for an expiring access token and its refresh token.

    :param shop: `<store>.myshopify.com`
    :return: settings values, see `parse_token_response`
    :raises requests.HTTPError: Shopify refused the code
    """
    response = _request_tokens(shop, {
        'client_id': client_id,
        'client_secret': client_secret,
        'code': code,
        'expiring': 1,
    })
    response.raise_for_status()

    return parse_token_response(response.json())


def refresh_tokens(shop: str, client_id: str, client_secret: str, refresh_token: str) -> dict:
    """
    Swap the refresh token for a new access token and a new refresh token.

    :param shop: `<store>.myshopify.com`
    :return: settings values, see `parse_token_response`
    :raises ShopifyRefreshTokenRevoked: the refresh token is dead (the token endpoint answers 401 only for that;
        a wrong client secret is a 400)
    :raises requests.HTTPError: any other refusal
    """
    response = _request_tokens(shop, {
        'client_id': client_id,
        'client_secret': client_secret,
        'grant_type': 'refresh_token',
        'refresh_token': refresh_token,
    })

    if response.status_code == _HTTP_UNAUTHORIZED:
        raise ShopifyRefreshTokenRevoked(response.text)

    response.raise_for_status()

    return parse_token_response(response.json())


def token_expires_before(refresh_token: str, expires_at: str, moment: datetime) -> bool:
    """
    Tell whether an expiring access token lapses before `moment`.

    :param refresh_token: stored refresh token; empty for a token that never expires, which is never renewed
    :param expires_at: stored expiry (UTC), empty when unknown
    :param moment: UTC time to compare with
    """
    if not refresh_token:
        return False

    try:
        return not expires_at or datetime.strptime(expires_at, DEFAULT_SERVER_DATETIME_FORMAT) < moment
    except ValueError:
        # Edited by hand: renew, the refresh stores a valid expiry again. Raising would stop the cron for every store
        return True
