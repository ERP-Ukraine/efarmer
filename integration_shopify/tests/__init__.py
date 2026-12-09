# See LICENSE file for full copyright and licensing details.

from . import patch
from . import json_data
from . import init_integration_shopify

from . import test_integration_shopify
from . import test_receive_orders_pagination
from . import test_apply_external_fulfillments
from . import test_is_importable_order_status
from . import test_is_importable_product
from . import test_shopify_refund_return_ingestion
from . import test_shopify_return_export
from . import test_shopify_returns_scope_guard
from . import test_shopify_webhook_subscription
from . import test_shopify_delivery_countries
from . import test_shopify_collection_create
from . import test_shopify_customer_contact
from . import test_shopify_shop_contact
from . import test_shopify_inventory_item_variants
from . import test_shopify_return_reason_definition
from . import test_shopify_publication_name
from . import test_shopify_catalog_pricelist_min_qty
from . import test_shopify_market_catalogs
from . import test_shopify_query_cost_debug
from . import test_location_mapping_warning
from . import test_shopify_shipping_discount
from . import test_shopify_pickup_fulfillment
from . import test_shopify_auth_wizard
from . import test_shopify_oauth_callback
from . import test_shopify_token_refresh
from . import test_shopify_webhook_shop_domain
from . import test_shopify_original_url_fill
from . import test_shopify_variant_images
from . import test_shopify_product_handle
