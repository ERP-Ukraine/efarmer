#  See LICENSE file for full copyright and licensing details.

import logging
from datetime import timedelta

from odoo import api, models, fields, SUPERUSER_ID, _
from odoo.tools import ormcache, SQL
from odoo.exceptions import UserError, ValidationError
from odoo.addons.integration.tools import expose_for_testing

from ..shopify_api import ShopifyAPIClient, SHOPIFY, RETURNS_REQUIRED_SCOPES
from ..shopify.connection import _SHOPIFY_BATCH_LIMIT
from ..tools import MISSING_SCOPES_ARTICLE_URL
from .shopify_oauth_mixin import _TOKEN_MARGIN_ON_USE


_logger = logging.getLogger(__name__)

# Shopify Payments keeps a refund pending for about a day; a month without completion is a case for a manual look
PENDING_REFUND_MAX_AGE_DAYS = 30


class SaleIntegration(models.Model):
    # Several parents: without an explicit _name Odoo 18 and earlier create a new model, later versions warn
    _name = 'sale.integration'
    _inherit = ['sale.integration', 'shopify.oauth.mixin']

    type_api = fields.Selection(
        selection_add=[(SHOPIFY, 'Shopify')],
        ondelete={
            SHOPIFY: 'cascade',
        },
    )

    use_customer_currency = fields.Boolean(
        string='Import Orders in Customer Currency',
        copy=False,
        help=(
            'Check this option to ensure that imported orders is recorded using the customer\'s '
            'currency, preserving the original currency used during the sale.'
        ),
    )

    order_metafield_mapping_ids = fields.One2many(
        comodel_name='integration.metafield.mapping',
        inverse_name='integration_id',
        string='Order Metafield Mappings',
        domain=[('type', '=', 'order')],
        help=(
            'Defines the mappings between the order metafields in the external system and the '
            'fields in Odoo.'
        ),
    )

    customer_metafield_mapping_ids = fields.One2many(
        comodel_name='integration.metafield.mapping',
        inverse_name='integration_id',
        string='Customer Metafield Mappings',
        domain=[('type', '=', 'customer')],
        help=(
            ' Defines the mappings between the customer metafields in the external system and the '
            'fields in Odoo.'
        ),
    )

    invalid_location_mapping = fields.Boolean(
        string='Invalid Location Mapping',
        compute='_compute_invalid_location_mapping',
    )

    integration_channel_ids = fields.Many2many(
        comodel_name='external.sale.channel',
        string='Sales Channels',
        domain='[("integration_id", "=", id)]',
        help=(
            'Select the sales channels you want to import orders from in this e-commerce store. '
            'Leave this field empty if you want to import orders from all sales channels. '
            'A special "No Channel" option is available to include orders that are not associated '
            'with any specific sales channel. This can be useful for capturing orders that may have '
            'been created outside of the normal channel structure.'
        ),
    )

    integration_business_entity_ids = fields.Many2many(
        comodel_name='external.business.entity',
        string='Merchant Business Entities',
        domain='[("integration_id", "=", id)]',
        help='Select the merchant business entities you want to import orders from in this e-commerce store.',
    )

    # Used only in the form view domains of the two fields above. A domain listing these ids changes after an import,
    # so the tags autocomplete stops reusing its cached empty result and shows the new records without a form reload.
    available_channel_ids = fields.One2many(
        comodel_name='external.sale.channel',
        inverse_name='integration_id',
    )

    available_business_entity_ids = fields.One2many(
        comodel_name='external.business.entity',
        inverse_name='integration_id',
    )

    shopify_customer_language = fields.Selection(
        selection=lambda self: self.env['res.lang'].get_installed(),
        string='Default Customer Language',
        help=(
            'Select the default language for partners. '
            'This language will be used when creating new partners in Odoo.'
        ),
    )

    shopify_personal_id_additional_field_name = fields.Char(
        string='Additional Details Key for Personal ID',
        invalidate_integration_cache=True,
        help=(
            'Specify the name of the additional info field that contains the personal ID number for customers.'
        ),
    )

    shopify_vat_number_additional_field_name = fields.Char(
        string='Additional Details Key for VAT Number',
        invalidate_integration_cache=True,
        help=(
            'Specify the name of the additional info field that contains the VAT number for customers.'
        ),
    )

    translations_sync = fields.Boolean(  # Use the "is_translations_needed()" method instead
        string='Translations Synchronization',
        default=True,
        help=(
            'Select this option to enable the synchronization of translations '
        ),
    )

    catalog_line_ids = fields.One2many(
        comodel_name='integration.catalog.external.line',
        inverse_name='integration_id',
        string='Catalog Lines',
    )

    enable_webhook_hmac_validation = fields.Boolean(
        string='Enable Webhook HMAC Validation',
        default=True,
        help=(
            'When enabled, all incoming webhooks from Shopify will be verified using HMAC-SHA256 '
            'signature. Disable only temporarily if you experience validation issues after '
            'rotating your API secret key. Shopify may take up to 1 hour to start signing '
            'webhooks with a new secret after rotation.'
        ),
    )

    def _get_variant_publications(self, product_id) -> dict:
        """
        Publications of the variants of a product, read once per transaction: the import of a product calls it for
        each of its variants.
        """
        self.ensure_one()
        # The cursor cache is reset with each transaction, `ormcache` would keep stale publications between jobs
        cache = self.env.cr.cache.setdefault('shopify_variant_publications', {})
        key = (self.id, str(product_id))

        if key not in cache:
            cache[key] = self.adapter.get_variant_publications(product_id)

        return cache[key]

    def is_shopify(self):
        self.ensure_one()
        return self.type_api == SHOPIFY

    @property
    def datetime_format(self):
        self.ensure_one()
        if not self.is_integration_shopify:
            return super(SaleIntegration, self).datetime_format
        return '%Y-%m-%dT%H:%M:%SZ'

    @api.depends('last_receive_orders_datetime')
    def _compute_last_receive_orders_datetime_str(self):
        for integration in self:
            if integration.is_integration_shopify and integration.last_receive_orders_datetime:
                integration.last_receive_orders_datetime_str = \
                    integration.last_receive_orders_datetime.strftime(integration.datetime_format)
                continue

            super(SaleIntegration, integration)._compute_last_receive_orders_datetime_str()

    @api.depends('orders_cut_off_datetime')
    def _compute_orders_cut_off_datetime_str(self):
        for integration in self:
            if integration.is_integration_shopify and integration.orders_cut_off_datetime:
                integration.orders_cut_off_datetime_str = \
                    integration.orders_cut_off_datetime.strftime(integration.datetime_format)
                continue

            super(SaleIntegration, integration)._compute_orders_cut_off_datetime_str()

    @api.depends('location_line_ids.erp_location_id', 'location_line_ids.external_location_id')
    def _compute_invalid_location_mapping(self):
        """Flag a warehouse whose locations are mapped to more than one Shopify location.

        Several Odoo locations of one warehouse mapped to the same Shopify location is a valid way to add up
        their stock, so only different Shopify locations behind one warehouse are reported.
        """
        for rec in self:
            value = False

            if rec.is_integration_shopify:
                external_by_warehouse = {}

                for line in rec.location_line_ids:
                    if line.warehouse_id and line.external_location_id:
                        external_by_warehouse.setdefault(line.warehouse_id.id, set()).add(line.external_location_id.id)

                value = any(len(external_ids) > 1 for external_ids in external_by_warehouse.values())

            rec.invalid_location_mapping = value

    @expose_for_testing('Import Tags')
    def integrationApiImportTagsShopify(self, *args, **kw):
        if not self.is_integration_shopify:
            raise NotImplementedError

        tag_list = self.adapter.get_product_tags()

        Tag = self.env['external.integration.tag']
        tags = Tag.browse()

        for name in tag_list:
            tags |= Tag._get_or_create_external_tag(name, 'product', self.id)

        return tags

    @expose_for_testing('Import Taxonomy Categories (Shopify Only)')
    def integrationApiImportTaxonomyCategories(self, *args, **kw):
        if not self.is_integration_shopify:
            raise NotImplementedError

        external_records, _ = self._import_external(
            'external.taxonomy.category',
            'get_taxonomy_categories',
        )

        return external_records

    def is_translations_needed(self, force_import: bool = None, force_export: bool = None):
        self.ensure_one()

        if self.is_integration_shopify:
            add_domain = []

            if force_import is not None:
                if not force_import:
                    add_domain.append(('import_enabled', '=', True))

            if force_export is not None:
                if not force_export:
                    add_domain.append(('export_enabled', '=', True))

            return (
                self.translations_sync
                and self.env['integration.res.lang.mapping'].has_more_than_one_mapping(self.id)
                and self.env['product.ecommerce.field.mapping'].has_translatable_fields(self.id, add_domain)
            )

        return super().is_translations_needed(
            force_import=force_import,
            force_export=force_export,
        )

    def is_integration_cancel_allowed(self):
        if len(self) == 1 and self.is_integration_shopify:
            return True
        return super().is_integration_cancel_allowed()

    def _get_cancel_order_view_id(self):
        if self.is_integration_shopify:
            return self.env.ref('integration_shopify.sale_order_cancel_integration_shopify_view_form').id
        return super()._get_cancel_order_view_id()

    def _set_default_template_reference_id(self):
        if self.is_shopify():
            self.template_reference_id = self.env.ref(
                'integration_shopify.shopify_template_reference_private').id
            return bool(self.template_reference_id)
        return super()._set_default_template_reference_id()

    def _set_default_product_reference_id(self):
        if self.is_shopify():
            self.product_reference_id = self.env.ref(
                'integration_shopify.shopify_ecommerce_field_variant_default_code').id
            return bool(self.product_reference_id)
        return super()._set_default_product_reference_id()

    def _set_default_template_barcode_id(self):
        if self.is_shopify():
            self.template_barcode_id = self.env.ref(
                'integration_shopify.shopify_template_barcode_private').id
            return bool(self.template_barcode_id)
        return super()._set_default_template_barcode_id()

    def _set_default_product_barcode_id(self):
        if self.is_shopify():
            self.product_barcode_id = self.env.ref(
                'integration_shopify.shopify_ecommerce_field_variant_barcode').id
            return bool(self.product_barcode_id)
        return super()._set_default_product_barcode_id()

    def _get_integration_auth_action(self, add_default_context: bool = True) -> dict:
        if self.is_integration_shopify:
            action = self.sudo().env.ref(
                'integration_shopify.action_view_shopify_integration_authentication').read()[0]

            if add_default_context:
                action['context'] = {
                    'default_integration_id': self.id,
                    'default_url': self.get_settings_value('url'),
                    'default_key': self.get_settings_value('key'),
                    'default_use_oauth': self.get_settings_value('use_oauth'),
                    'default_client_id': self.get_settings_value('client_id'),
                    'default_secret_key': self.get_settings_value('secret_key'),
                    'default_access_granted': self.get_settings_value('access_granted'),
                }

            return action

        return super()._get_integration_auth_action()

    def get_class(self):
        self.ensure_one()
        if self.is_shopify():
            return ShopifyAPIClient

        return super(SaleIntegration, self).get_class()

    def _update_crons_activity(self):
        super()._update_crons_activity()

        for rec in self.filtered(lambda x: x.is_integration_shopify):
            if not rec.export_prices_cron_id:
                rec._create_sync_shopify_prices_cron()

    def _update_cron_names(self):
        super()._update_cron_names()

        for rec in self.filtered(lambda x: x.is_integration_shopify):
            if rec.export_prices_cron_id:
                rec.export_prices_cron_id.sudo().name = rec._get_cron_name('Sync Shopify Prices')

    def _create_sync_shopify_prices_cron(self):
        cron = self.sudo().env['ir.cron'].create({
            'active': False,
            'name': self._get_cron_name('Sync Shopify Prices'),
            'model_id': self.env.ref('integration.model_sale_integration').id,
            'interval_type': 'days',
            'interval_number': 1,
            'code': f'model.browse({self.id}).cron_calculation_and_export_prices()',
            'user_id': SUPERUSER_ID,
        })
        self.with_context(skip_write_actions=True).export_prices_cron_id = cron.id

    def cron_calculation_and_export_prices(self):
        """
        Calculate prices for all mapped products"""
        self.ensure_one()

        if not self.is_integration_shopify:
            return super().cron_calculation_and_export_prices()

        # 1. Remove old calculations with sql query
        self._unlink_product_pricelist_batches()

        # 3. Calculate prices for each pricelist-line
        for rec in self.catalog_line_ids:
            rec.create_price_batches_with_delay()

        return True

    def _unlink_product_pricelist_batches(self):
        return self.env['integration.product.pricelist.batch'].search([
            ('integration_id', '=', self.id),
            ('state', 'in', ['done', 'cancelled', False, '']),
        ]).unlink()

    def _get_pairs_of_external_and_odoo_products(self):
        self.env.cr.execute(SQL("""
            SELECT
                ippe.code,
                ippm.product_id
            FROM integration_product_product_external AS ippe
            JOIN integration_product_product_mapping AS ippm
                ON ippe.id = ippm.external_product_id
                AND ippe.integration_id = %(integration_id)s
                AND ippm.integration_id = %(integration_id)s
            JOIN product_product AS pp
                ON ippm.product_id = pp.id
        """, integration_id=self.id))

        return self.env.cr.fetchall() or []

    def to_dictionary(self):
        result = super(SaleIntegration, self).to_dictionary()

        if self.is_integration_shopify:
            result.update(
                debug_mode=bool(self.get_settings_value('debug_mode')),
                graphql_version=self._get_graphql_version(),
                use_customer_currency=self.use_customer_currency,
                enable_returns_refunds_sync=self.enable_returns_refunds_sync,
                vat_number_additional_field_name=self.shopify_vat_number_additional_field_name,
                personal_id_additional_field_name=self.shopify_personal_id_additional_field_name,
            )

        return result

    @ormcache()
    def _get_graphql_version(self):
        return self.env['ir.config_parameter'].sudo().get_param('integration.graphql_version')

    def get_external_block_limit(self):
        if self.is_integration_shopify:
            return _SHOPIFY_BATCH_LIMIT
        return super(SaleIntegration, self).get_external_block_limit()

    @expose_for_testing('Fetch Shopify Catalogs')
    def fetch_shopify_catalogs(self):
        title = _('Import Markets and Catalogs')

        if not self.is_integration_shopify:
            return self.display_integration_notification(
                _('This action is only available for Shopify integrations.'), title=title, ttype='warning',
            )

        data_list = self.adapter.get_catalogs()

        catalogs = self.env['integration.catalog.external']
        for data in data_list:
            catalogs |= catalogs.browse().create_or_update(self.id, data)

        return self.display_integration_notification(_('%s catalog(s) synced.') % len(catalogs), title=title)

    def export_sale_order_status(self, order):
        res = super(SaleIntegration, self).export_sale_order_status(order)

        if not res or not self.is_integration_shopify:
            return res

        vals = order._prepare_vals_for_sale_order_status()

        if vals['status'] == 'paid':
            for rec in res:
                rec['internal_status'] = 'done'
            order._apply_values_from_external({'payment_transactions': res})

        return res

    def export_tracking(self, pickings):
        """Redefined method in order to apply external fulfillments"""
        res = super(SaleIntegration, self).export_tracking(pickings)
        if not self.is_integration_shopify:
            return res

        if res:
            order = pickings.mapped('sale_id')
            order._apply_values_from_external({'order_fulfillments': res})
            order.external_fulfillment_ids.mark_done()

        return res

    def _ensure_settings(self):
        if self.is_integration_shopify:
            self._ensure_not_null_setting(['url', 'key'])

        return super()._ensure_settings()

    def advanced_inventory(self):
        if self.is_integration_shopify:
            return True
        return super(SaleIntegration, self).advanced_inventory()

    def is_importable_order_status(self, statuses: list[str]) -> bool:
        if not self.is_integration_shopify:
            return super().is_importable_order_status(statuses)

        # TODO: add filtering by sale channel
        financial_status, fulfillment_status = statuses
        financial_status_ok = fulfillment_status_ok = False

        fin_state_list, fulf_state_list = self.get_importable_order_statuses()

        if financial_status in fin_state_list:
            financial_status_ok = True

        if fulfillment_status in fulf_state_list:
            fulfillment_status_ok = True

        return (financial_status_ok and fulfillment_status_ok)

    def get_importable_order_statuses(self) -> tuple[list[str], list[str]]:
        if not self.is_integration_shopify:
            return super().get_importable_order_statuses()

        financial_statuses = self.get_settings_value('receive_order_financial_statuses') or ''
        fulfillment_statuses = self.get_settings_value('receive_order_fulfillment_statuses') or ''

        financial_statuses_list = [s.strip() for s in financial_statuses.split(',') if s.strip()]
        fulfillment_statuses_list = [s.strip() for s in fulfillment_statuses.split(',') if s.strip()]

        if not financial_statuses_list:
            raise ValidationError(
                _('Invalid configuration: Financial status filter is not configured. '
                  'Please configure "Order financial statuses" in the integration settings.')
            )

        if not fulfillment_statuses_list:
            raise ValidationError(
                _('Invalid configuration: Fulfillment status filter is not configured. '
                  'Please configure "Order fulfillment statuses" in the integration settings.')
            )

        return (financial_statuses_list, fulfillment_statuses_list)

    def is_importable_product(self, product_data: dict) -> bool:
        """Check if a product from webhook data passes the Shopify import filter.

        The filter setting (eval=True) is a Python dict where keys are product
        fields and values are comma-separated lists of allowed values.

        Examples of import_products_filter setting::

            {"status": "active"}
            {"status": "active,draft"}

        Args:
            product_data: Raw product data from the webhook POST body.

        Returns:
            True if the product passes the filter (or no filter is set),
            False otherwise.
        """
        if not self.is_integration_shopify:
            return super().is_importable_product(product_data)

        filter_dict = self.get_settings_value('import_products_filter') or {}

        for key, allowed_values_str in filter_dict.items():
            allowed_values = [v.strip() for v in str(allowed_values_str).split(',') if v.strip()]
            product_value = str(product_data.get(key, ''))
            if allowed_values and product_value not in allowed_values:
                return False

        return True

    def _handle_mapping_data(self, template_id: int, t_mapping: dict, v_mapping_list: list) -> tuple:
        result = super(SaleIntegration, self) \
            ._handle_mapping_data(template_id, t_mapping, v_mapping_list)

        if self.is_integration_shopify:
            # 1. Create attributes mappings
            options = t_mapping['attribites_data']['formatted_options']
            if options:
                external_attribute_ids, __ = self._import_external(
                    'integration.product.attribute.external',
                    '',
                    external_data=options,
                )
                external_attribute_ids._map_external(options)

            # 2. Create attribute-values mappings
            option_values = t_mapping['attribites_data']['formatted_option_values']
            if option_values:
                external_attribute_value_ids, __ = self._import_external(
                    'integration.product.attribute.value.external',
                    '',
                    external_data=option_values,
                )
                external_attribute_value_ids._map_external(option_values)

        return result

    def write(self, vals):
        # Captured before the write so the transition off -> on can be told from a plain re-save.
        enabling = self.env['sale.integration']
        toggling = self.env['sale.integration']

        if 'enable_returns_refunds_sync' in vals:
            value = bool(vals['enable_returns_refunds_sync'])
            toggling = self.filtered(
                lambda rec: rec.is_integration_shopify and rec.enable_returns_refunds_sync != value
            )
            if value:
                enabling = toggling

        res = super(SaleIntegration, self).write(vals)

        for integration in enabling:
            integration._ensure_returns_scopes_granted()

        for integration in toggling:
            integration._refresh_returns_webhooks()

        return res

    def _ensure_returns_scopes_granted(self):
        """Block enabling Returns & Refunds sync when the store has not granted the scopes.

        Enabling the feature is the one moment the connector can tell the user about the missing
        permission while they are still looking at the setting, rather than letting it surface
        later as a failed import job.
        """
        self.ensure_one()

        try:
            granted = self.adapter.shop.get_access_scopes()
        except Exception as error:
            # An unreachable store must not stop the user from saving; it only means the check
            # could not run. Say so where they will see it instead of failing silently.
            _logger.warning(
                '%s: could not verify the returns access scopes: %s', self.name, error, exc_info=True,
            )
            self.message_post(body=_(
                'Returns & Refunds sync was enabled, but the Shopify access permissions could not '
                'be verified (%s).\n\n'
                'If the "%s" permission has not been granted, order imports will fail. Please open '
                'the Quick Configuration wizard and check the access permissions.'
            ) % (error, ', '.join(RETURNS_REQUIRED_SCOPES)))
            return

        missing = [scope for scope in RETURNS_REQUIRED_SCOPES if scope not in granted]

        if missing:
            raise UserError(_(
                'Returns & Refunds sync needs the Shopify API permissions "%s", which your app has '
                'not been granted.\n\n'
                'To add them:\n'
                '1. Go to your app settings on https://dev.shopify.com/\n'
                '2. Create a new release and add needed permissions\n'
                '3. Go to Shopify and update the app (Live link)\n\n'
                'For a detailed step-by-step guide, see our article:\n'
                '%s'
            ) % (', '.join(missing), MISSING_SCOPES_ARTICLE_URL))

    def _refresh_returns_webhooks(self):
        """Re-register webhooks after the returns switch moved.

        The subscribed topics depend on the setting, so leaving the old set in place would mean
        either missing return events or subscriptions the store no longer has scope for. Only
        integrations that already use webhooks are touched — registering them for someone who
        deliberately has none is not this method's business.
        """
        self.ensure_one()

        if not self.webhook_line_ids:
            return

        try:
            self.create_webhooks(raise_original=True)
        except Exception as error:
            # Same reasoning as the scope check: visible, but not a blocked save.
            _logger.warning(
                '%s: could not re-register webhooks after the returns switch moved: %s',
                self.name, error, exc_info=True,
            )
            self.message_post(body=_(
                'The Returns & Refunds sync setting changed, but the Shopify webhooks could not be '
                're-registered (%s).\n\n'
                'Please press "Create Webhooks" on this integration so the subscribed topics match '
                'the new setting.'
            ) % error)

    def _retrieve_webhook_routes(self):
        if self.is_integration_shopify:
            routes = {
                'orders': [
                    ('Order Create', 'ORDERS_CREATE'),
                    ('Order Paid', 'ORDERS_PAID'),
                    ('Order Cancel', 'ORDERS_CANCELLED'),
                    ('Order Fullfill', 'ORDERS_FULFILLED'),
                    ('Order Partially Fullfill', 'ORDERS_PARTIALLY_FULFILLED'),
                ],
                'products': [
                    ('Product Create', 'PRODUCTS_CREATE'),
                    ('Products Update', 'PRODUCTS_UPDATE'),
                    ('Products Delete', 'PRODUCTS_DELETE'),
                ],
            }

            # Return topics need the returns access scopes, and their handlers do nothing while
            # the feature is off. Refund topics need no extra scope but are kept on the same
            # switch: one setting should not leave half the feature subscribed.
            if self.enable_returns_refunds_sync:
                routes['refunds'] = [
                    ('Refund Create', 'REFUNDS_CREATE'),
                ]
                routes['returns'] = [
                    ('Return Request', 'RETURNS_REQUEST'),
                    ('Return Approve', 'RETURNS_APPROVE'),
                    ('Return Cancel', 'RETURNS_CANCEL'),
                    ('Return Close', 'RETURNS_CLOSE'),
                    ('Return Decline', 'RETURNS_DECLINE'),
                    ('Return Update', 'RETURNS_UPDATE'),
                ]

            return routes

        return super(SaleIntegration, self)._retrieve_webhook_routes()

    def _periodic_refresh_pending_refunds(self):
        """Periodic task: bring in the refunds Shopify has completed since Odoo read them.

        Shopify Payments keeps a refund transaction pending for about a day and sends no event when it completes.
        Only the refunds that wait are read, and only those no longer pending are applied, which queues the standard
        processing of their orders.

        :return: False when the store does not sync refunds, True otherwise
        """
        self.ensure_one()

        if not self.enable_returns_refunds_sync:
            return False

        transactions = self.env['external.order.transaction'].search([
            ('erp_order_id.integration_id', '=', self.id),
            ('kind', '=', 'refund'),
            ('external_status', '=', 'pending'),
            ('create_date', '>=', fields.Datetime.now() - timedelta(days=PENDING_REFUND_MAX_AGE_DAYS)),
            ('external_refund_id.internal_status', 'in', ['draft', 'failed']),
        ])
        refunds = {x.external_str_id: x for x in transactions.external_refund_id}
        if not refunds:
            return True

        data_by_order = {}
        for answer in self.adapter.receive_refunds(list(refunds)):
            if any(x['external_status'] == 'pending' for x in answer['payment_transactions']):
                continue

            order = refunds[answer['order_refund']['external_str_id']].erp_order_id
            data = data_by_order.setdefault(order, {'order_refunds': [], 'payment_transactions': []})
            data['order_refunds'].append(answer['order_refund'])
            data['payment_transactions'].extend(answer['payment_transactions'])

        for order, data in data_by_order.items():
            order._apply_values_from_external(data)

        return True

    def _build_adapter(self):
        # Not when disconnected, like the cron: the refresh token is dead, and each try would ask Shopify again
        if (
            self.is_integration_shopify
            and self.api_access_granted
            and self._shopify_token_expires_before(_TOKEN_MARGIN_ON_USE)
        ):
            try:
                self._shopify_refresh_access_token(_TOKEN_MARGIN_ON_USE)
            except Exception as ex:
                # The request that follows fails on its own if the token is really gone; the cron tries again
                _logger.warning('Shopify "%s": access token refresh failed --> %s', self.name, ex)

        return super()._build_adapter()

    def force_set_inactive(self):
        if self.is_integration_shopify:
            return {'status': 'draft'}
        return super(SaleIntegration, self).force_set_inactive()

    def fill_original_url(self):
        """Store the myshopify domain Shopify signs webhooks with, as Test Connection does.

        Runs as a job queued by the upgrade, so a failing request is retried instead of stopping it.
        """
        self.ensure_one()

        if not self.is_integration_shopify:
            raise NotImplementedError

        self.set_settings_value('original_url', self.adapter.shop.myshopifyDomain)

    def _get_error_webhook_message(self, error):
        if not self.is_integration_shopify:
            return super(SaleIntegration, self)._get_error_webhook_message(error)

        return _('Shopify Webhook Error: %s') % error.args[0]

    def _get_weight_integration_fields(self):
        if not self.is_integration_shopify:
            return super(SaleIntegration, self)._get_weight_integration_fields()

        return [
            'integration_shopify.shopify_ecommerce_field_variant_weight',
        ]

    def import_metafields(self):
        """
        Update metafields associated with customers from the external system (e.g., Shopify).
        """
        if not self.is_integration_shopify:
            return False

        meta_type = self.env.context.get('external_entity')
        if not meta_type:
            raise UserError(_(
                'Missing required context variable: "external_entity". This is a technical error. '
                'Please contact our support team at https://support.ventor.tech/ if the issue persists'
            ))

        metafield_list = self.adapter.get_metafields(meta_type)
        title = _('Update Metafields')

        if not metafield_list:
            return self.display_integration_notification(
                _('There are no %s metafields in your Shopify store.') % meta_type.title(),
                title=title, ttype='warning',
            )

        MetaField = self.env['external.metafield']
        actual_metafields = MetaField.browse()
        domain = [('integration_id', '=', self.id), ('type', '=', meta_type)]

        for data in metafield_list:
            record = MetaField.search([
                *domain,
                ('metafield_key', '=', data['metafield_key']),
                ('metafield_namespace', '=', data['metafield_namespace']),
            ])

            if record:
                record.write(data)
            else:
                record = MetaField.create({**{k: v for k, _, v in domain}, **data})

            actual_metafields |= record

        # Delete meta fields that don't exist in Shopify
        (MetaField.search(domain) - actual_metafields).unlink()

        return self.display_integration_notification(
            _('%s metafields have been updated.') % meta_type.title(), title=title,
        )

    def import_sale_channels(self, remove_existing_records=False):
        """SaleChannel |=
        Import sales channels from Shopify.
        """
        SaleChannel = self.env['external.sale.channel']

        if not self.is_integration_shopify:
            return SaleChannel

        # 1. Optionally remove existing channels except "No Channel"
        if remove_existing_records:
            SaleChannel.search([('integration_id', '=', self.id)]).unlink()

        # 2. Fetch sales channels from Shopify
        data_list = self.adapter.get_sale_channels()

        # 3. Ensure 'No Channel' exists
        channels = SaleChannel._ensure_no_channel_exists(self.id)

        # 4. Create or update sales channels
        for data in data_list:
            channels |= SaleChannel.create_or_update(self.id, data['channel_id'], data['channel_name'])

        return channels

    def action_import_sale_channels(self):
        """Button entry point for `import_sale_channels`: import and show a confirmation toast."""
        self.ensure_one()
        channels = self.import_sale_channels()
        return self.display_integration_notification(
            _('%s sales channel(s) imported.') % len(channels), title=_('Import Sales Channels'),
        )

    def action_import_variant_sale_channels(self):
        """Button entry point: queue `import_variant_sale_channels`, as a store can hold many products."""
        self.ensure_one()
        job_kwargs = self._job_kwargs_import_variant_sale_channels()
        self.with_context(
            company_id=self.company_id.id,
            job_integration_id=self.id,
            job_integration_job_type='product',
        ).with_delay(**job_kwargs).import_variant_sale_channels()

        return self.display_integration_notification(
            _('Import of variant sales channels is queued.'), title=_('Import Variant Sales Channels'),
        )

    def _job_kwargs_import_variant_sale_channels(self):
        return {
            'identity_key': f'import_variant_sale_channels-{self.id}',
            'description': f'{self.name}: Import Variant Sales Channels',
        }

    def _job_kwargs_import_variant_publications(self, external_id, name):
        return {
            'identity_key': f'import_variant_publications-{self.id}-{external_id}',
            'description': f'{self.name}: Import Variant Sales Channels of "{name}" [{external_id}]',
        }

    def import_variant_sale_channels(self):
        """Queue the import of the actual Shopify publications for each linked product of this store."""
        self.ensure_one()
        if not self.is_integration_shopify:
            raise NotImplementedError

        self.import_sale_channels()

        mappings = self.env['integration.product.product.mapping'].search([
            ('integration_id', '=', self.id),
            ('product_id', '!=', False),
        ])

        for external_template in mappings.external_product_id.external_product_template_id:
            # A single-variant product is published with the channels of the product
            if len(external_template.external_product_variant_ids) < 2:
                continue

            # A job per product: one failing request must not roll back the products already imported
            job_kwargs = self._job_kwargs_import_variant_publications(external_template.code, external_template.name)
            external_template.with_context(
                company_id=self.company_id.id,
                job_integration_id=self.id,
                job_integration_job_type='product',
                job_external_template_id=external_template.id,
            ).with_delay(**job_kwargs).import_variant_publications()

    def import_business_entities(self, remove_existing_records=False):
        """BusinessEntity |=
        Import business entities from Shopify.
        """
        BusinessEntity = self.env['external.business.entity']

        if not self.is_integration_shopify:
            return BusinessEntity

        # 1. Optionally remove existing business entities
        if remove_existing_records:
            BusinessEntity.search([('integration_id', '=', self.id)]).unlink()

        # 2. Fetch business entities from Shopify
        entities = self.adapter.gql.BusinessEntity.get_batch()

        # 3. Create or update business entities
        records = BusinessEntity.browse()
        for entity in entities:
            records |= BusinessEntity.create_or_update(self.id, entity.id_str, entity.name)

        return records

    def action_import_business_entities(self):
        """Button entry point for `import_business_entities`: import and show a confirmation toast."""
        self.ensure_one()
        entities = self.import_business_entities()

        if len(entities) == 1:
            message = _('1 business entity imported.')
        else:
            message = _('%s business entities imported.') % len(entities)

        return self.display_integration_notification(
            message, title=_('Import Merchant Business Entities'),
        )

    def _filter_orders_shopify(self, external_orders_data_list: list):
        """
        General method to filter Shopify orders.
        This method will find and apply specific Shopify filtering methods.

        Args:
            external_orders_data_list (list): List of orders data.

        Returns:
            list: List of filtered external orders data.
        """

        filtered = []
        # The reasons go to the logs, which support reads, so they are always in English
        english_self = self.with_context(lang='en_US')

        for raw in external_orders_data_list:
            data = raw['data']

            passed, reason = english_self._verify_order_filters(raw)
            if not passed:
                self._log_order_import(
                    'Order filtered out',
                    f'order {data.get("name") or data.get("id")} skipped: {reason}')
                continue

            filtered.append(raw)

        return filtered

    def _verify_order_filters(self, order_data: dict) -> tuple[bool, str]:
        """
        Check an order against the sales channel and business entity filters.

        Args:
            order_data (dict): The order as received from the adapter, Shopify JSON under 'data'.

        Returns:
            tuple: (passed, reason). The reason says why the order does not pass, empty when it does.
        """
        if not self.is_integration_shopify:
            return super()._verify_order_filters(order_data)

        data = order_data['data']

        passed, reason = self._verify_channel_filter(data)
        if not passed:
            return False, reason

        return self._verify_business_entity_filter(data)

    def _verify_channel_filter(self, data: dict) -> tuple[bool, str]:
        """
        Check an order against the configured sales channels.

        Args:
            data (dict): Raw order data (Shopify JSON under 'data').

        Returns:
            tuple: (passed, reason). The reason says why the order does not pass, empty when it does.
        """

        def _extract_channel_id(data: dict):
            publication = data.get('publication') or {}
            return publication.get('id').split('/')[-1] if publication.get('id') else None

        channels = self.integration_channel_ids
        if not channels:
            return True, ''

        external_channel_ids = channels.mapped('external_id')
        include_no_channel = any(x.is_no_channel for x in channels)

        channel_id = _extract_channel_id(data)

        if channel_id:
            if channel_id in external_channel_ids:
                return True, ''

            channel = self.env['external.sale.channel'].get_record(self.id, channel_id, raise_error=False)

            return False, _(
                'its sales channel (%(channel)s) is not selected in the Sales Channels setting (%(selected)s).'
            ) % {'channel': channel.name or channel_id, 'selected': ', '.join(channels.mapped('name'))}

        if include_no_channel:
            return True, ''

        return False, _('it has no sales channel, and "No Channel" is not selected in the Sales Channels setting.')

    def _verify_business_entity_filter(self, data: dict) -> tuple[bool, str]:
        """
        Check an order against the configured business entities.

        Args:
            data (dict): Raw order data (Shopify JSON under 'data').

        Returns:
            tuple: (passed, reason). The reason says why the order does not pass, empty when it does.
        """

        def _extract_entity_id(data: dict):
            entity = data.get('merchantBusinessEntity') or {}
            return entity.get('id').split('/')[-1] if entity.get('id') else None

        entities = self.integration_business_entity_ids
        if not entities:
            return True, ''

        entity_id = _extract_entity_id(data)

        if entity_id in entities.mapped('external_id'):
            return True, ''

        selected = ', '.join(sorted(entities.mapped('name')))
        if not entity_id:
            return False, _(
                'it has no business entity, but the Merchant Business Entities setting allows only: %s.'
            ) % selected

        entity = self.env['external.business.entity'].search([
            ('integration_id', '=', self.id),
            ('external_id', '=', entity_id),
        ], limit=1)

        return False, _(
            'its business entity (%(entity)s) is not selected in the Merchant Business Entities setting '
            '(%(selected)s).'
        ) % {'entity': entity.name or entity_id, 'selected': selected}
