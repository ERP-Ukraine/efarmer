#  See LICENSE file for full copyright and licensing details.

import json
import logging

from werkzeug.wrappers import Response

from odoo import _
from odoo.http import request
from odoo.exceptions import ValidationError

from .utils import (
    with_webhook_context,
    WEBHOOK_OK,
    WEBHOOK_SKIPPED,
    WEBHOOK_BAD_REQUEST,
    WEBHOOK_UNAUTHORIZED,
)


_logger = logging.getLogger(__name__)


class IntegrationWebhook:

    SHOP_NAME = ''
    TOPIC_NAME = ''

    @property
    def integration_type(self):
        return None

    def get_webhook_topic(self):
        headers = self._get_headers()
        return headers.get(self.TOPIC_NAME, False)

    def check_essential_headers(self):
        return not self._get_missing_headers()

    def _get_missing_headers(self):
        headers = self._get_headers()
        essential_headers = self._get_essential_headers()
        return [h for h in essential_headers if not headers.get(h)]

    def get_shop_domain(self, integration):
        headers = self._get_headers()
        return headers.get(self.SHOP_NAME, False)

    def _verify_shop_domain(self, integration):
        """
        Verify that the shop domain in the webhook request matches the configured integration URL.

        Override in connector-specific subclasses to skip or customise this check
        when the connector does not send a shop domain header.

        Returns (True, message) on success or (False, error_message) on failure.
        """
        name = integration.name
        shop_domain = self.get_shop_domain(integration)
        settings_url = integration._truncate_settings_url()
        original_shop_domain = integration.get_settings_value('original_url', '')

        if shop_domain not in (settings_url, original_shop_domain):
            return False, '%s webhook invalid shop domain "%s".' % (name, shop_domain)

        return True, '%s webhook shop domain verified.' % name

    def verify_webhook(self, integration):
        """
        Check whether the incoming request may be processed.

        :return: tuple (is_verified, message, http_status). States Odoo is in on purpose
            answer 2xx, so the store keeps the subscription.
        """
        name = integration.name
        # 1. Verify integration activation
        if not integration.is_active:
            return False, '%s integration is inactive.' % name, WEBHOOK_SKIPPED

        # 2. Verify headers
        missing_headers = self._get_missing_headers()
        if missing_headers:
            message = '%s webhook missing required headers: %s.' % (name, ', '.join(missing_headers))
            return False, message, WEBHOOK_BAD_REQUEST

        # 3. Verify forwarded host
        domain_ok, domain_msg = self._verify_shop_domain(integration)
        if not domain_ok:
            return False, domain_msg, WEBHOOK_BAD_REQUEST

        # 4. Verify integration webhook-lines
        if not integration.webhook_line_ids:
            return False, '%s webhooks not specified.' % name, WEBHOOK_SKIPPED

        # 5. Verify webhook-line activation
        topic = self.get_webhook_topic()
        webhook_line_id = integration.webhook_line_ids.filtered(lambda x: x.technical_name == topic)
        if not webhook_line_id.is_active:
            return False, 'Disabled %s webhook in Odoo "%s".' % (name, topic), WEBHOOK_SKIPPED

        # 6. Verify webhook digital sign
        sign_ok = self._check_webhook_digital_sign(integration)
        if not sign_ok:
            return False, 'Wrong %s webhook digital signature.' % name, WEBHOOK_UNAUTHORIZED

        return True, '%s: webhook has been verified.' % name, WEBHOOK_OK

    def _get_headers(self):
        return request.httprequest.headers

    def _get_post_data(self):
        try:
            return json.loads(request.httprequest.data)
        except (json.JSONDecodeError) as e:
            _logger.warning('Invalid JSON data: %s', e)
            raise ValueError(_('Invalid JSON data'))

    def _check_webhook_digital_sign(self, integration):
        raise NotImplementedError

    def _get_hook_name_method(self):
        headers = self._get_headers()
        return headers[self.TOPIC_NAME]

    def _get_essential_headers(self):
        raise NotImplementedError

    def _prepare_pipeline_data(self, *args, **kwargs):
        raise NotImplementedError

    def _prepare_webhook_log_data(self, *args, **kw):
        try:
            post_data = self._get_post_data()
        except Exception as e:
            post_data = '<failed to parse POST data: %s>' % e

        message_dict = {
            'ARGS: ': args,
            'KWARGS: ': kw,
            'HEADERS: ': dict(self._get_headers()),
            'POST-DATA: ': post_data,
        }
        message = json.dumps(message_dict, indent=4, default=str)

        try:
            event_name = self._get_hook_name_method()
        except Exception as e:
            event_name = '<unknown topic: %s>' % e

        return event_name, message

    def _process_event(self, integration, external_id):
        """
        Process the webhook event generically based on event mapping.
        """
        topic = self.get_webhook_topic()
        event_mapping = self._get_events_mapping()

        # Match the topic to a method
        method_name = event_mapping.get(topic)
        if not method_name:
            _logger.warning(
                'No method mapped for topic "%s" in integration "%s".',
                topic,
                integration.name,
            )
            return Response(f'No method for topic "{topic}".')

        # Check if the method exists and call it
        if not hasattr(self, method_name):
            _logger.error(
                'Mapped method "%s" for topic "%s" not found in "%s".',
                method_name,
                topic,
                self.__class__.__name__,
            )
            return Response(f'Method "{method_name}" not implemented.')

        method = getattr(self, method_name)
        return method(integration, external_id)

    def _get_value_from_post_data(self, key):
        post_data = self._get_post_data()

        if key in post_data:
            return post_data.get(key)

        raise ValidationError(
            _('%s: "%s" not found in the post data') % (self.integration_type, key)
        )

    def _get_events_mapping(self):
        """
        Return events mapping for the specific integration type.
        This should be overridden in child classes.
        """
        raise NotImplementedError('Subclasses must define _get_events_mapping')

    # Handle orders
    @with_webhook_context
    def _process_create_order(self, integration, external_order_id):
        """
        Process create order event
        """
        _logger.info(f'Call {integration.name} webhook controller: _process_create_order')

        if not integration.is_order_import_enabled:
            message = f'Order import is disabled for integration {integration.name} or integration is not active.'
            integration._log_webhook_skip(message)
            return Response(message)

        data = self._prepare_pipeline_data(integration, external_order_id)

        if not integration.is_importable_order_status(data['integration_workflow_states']):
            message = f'Order with code={external_order_id} is not in the expected status.'
            integration._log_webhook_skip(message)
            return Response(message)

        # Check cut-off date if configured
        date_order = data.get('date_order')
        if not integration.is_importable_order_date(date_order):
            message = (
                f'Order with code={external_order_id} was created before the cut-off date '
                f'({integration.orders_cut_off_datetime}). Order creation date: {date_order}.'
            )
            integration._log_webhook_skip(message)
            return Response(message)

        integration.fetch_order_by_id_with_delay(external_order_id)

        return Response(f'Job created for order with code={external_order_id}. Action: create order')

    @with_webhook_context
    def _process_update_status_order(self, integration, external_order_id):
        """
        Process update order status event
        """
        _logger.info(f'Call {integration.name} webhook controller: _process_update_status_order')

        if not integration.is_order_import_enabled:
            message = f'Order import is disabled for integration {integration.name} or integration is not active.'
            integration._log_webhook_skip(message)
            return Response(message)

        data = self._prepare_pipeline_data(integration, external_order_id)
        status_codes = data['integration_workflow_states']

        # Handle order existence check
        should_import, message = integration._handle_missing_order(external_order_id, status_codes, data['date_order'])
        if should_import is not None:
            return Response(message)

        # Order exists, proceed with status update logic
        if integration.is_canceled_order_status(status_codes[0]):
            integration.cancel_order_by_id_with_delay(external_order_id, data)
            return Response(f'Job created for order with code={external_order_id}. Action: cancel order')

        integration.update_order_status_by_id_with_delay(external_order_id, data)
        return Response(f'Job created for order with code={external_order_id}. Action: update order status')

    def _get_product_name(self, integration):
        """
        Get product name from post data
        """
        raise NotImplementedError(_('%s: Method "_get_product_name" not implemented!') % integration.name)

    def _check_importable_product(self, integration, external_product_id):
        """
        Check whether the product from the webhook passes the import filter.

        Returns:
            bool: True if the product is importable, False otherwise.
        """
        try:
            product_data = self._get_post_data()
        except Exception:
            # If we can't parse the data, let it through — the actual handler
            # will raise a proper error with full context.
            return True

        if integration.is_importable_product(product_data):
            return True

        message = (
            f'Product with code={external_product_id} does not match '
            'the import products filter. Webhook skipped.'
        )
        integration.env['integration.logging'].write_log(
            integration,
            'webhook',
            'product_filtered',
            message,
            log_level='info',
        )
        return False

    @with_webhook_context
    def _process_create_product(self, integration, external_product_id):
        """
        Process create product event
        """
        _logger.info(f'Call {integration.name} webhook controller: _process_create_product')

        if not self._check_importable_product(integration, external_product_id):
            return Response(
                f'Product with code={external_product_id} filtered out. Action: create product'
            )

        name = self._get_product_name(integration)

        integration \
            .with_context(external_product_name=name) \
            .update_product_by_id_with_delay(external_product_id, check_hook_gap=True)
        # Right, Update it! Product creating may be invoked from update function if the product does not exist in Odoo.

        return Response(f'Job created for product with code={external_product_id}. Action: create product')

    @with_webhook_context
    def _process_update_product(self, integration, external_product_id):
        """
        Process update product event
        """
        _logger.info(f'Call {integration.name} webhook controller: _process_update_product')

        if not self._check_importable_product(integration, external_product_id):
            return Response(
                f'Product with code={external_product_id} filtered out. Action: update product'
            )

        name = self._get_product_name(integration)

        integration \
            .with_context(external_product_name=name) \
            .update_product_by_id_with_delay(external_product_id, check_hook_gap=True)

        return Response(f'Job created for product with code={external_product_id}. Action: update product')

    @with_webhook_context
    def _process_delete_product(self, integration, external_product_id):
        """
        Process delete product event
        """
        _logger.info(f'Call {integration.name} webhook controller: _process_delete_product')

        integration.delete_product_by_id_with_delay(external_product_id)

        return Response(f'Job created for product with code={external_product_id}. Action: delete product')
