# See LICENSE file for full copyright and licensing details.


class ShopifyRefreshTokenRevoked(Exception):
    """Shopify no longer honours the refresh token: the merchant has to authorize the app again."""


class ShopifyApiError(Exception):

    pass


class ShopifyResourceNotFoundError(Exception):

    pass
