# See LICENSE file for full copyright and licensing details.

from typing import Dict, Optional, Tuple

from odoo import api, fields, models, _
from odoo.modules.registry import Registry

from ..exceptions import ApiImportError, ErrorStore as es, NotMappedFromExternal
from ..tools import freeze_arguments


FIELDS_TO_COPY = [
    'person_name', 'company_name', 'company_reg_number', 'street', 'street2',
    'country', 'state', 'city', 'country_code', 'state_code', 'zip', 'phone',
]


class IntegrationResPartnerFactory(models.TransientModel):
    _name = 'integration.res.partner.factory'
    _description = 'Integration Res Partner Factory'

    integration_id = fields.Many2one(
        string='E-Commerce Store',
        comodel_name='sale.integration',
        required=True,
    )

    proxy_ids = fields.One2many(
        string='Proxies',
        comodel_name='integration.res.partner.proxy',
        inverse_name='factory_id',
        help=(
            'Proxies associated with this factory.'
        ),
    )

    is_initial_import = fields.Boolean(
        string='Initial Import',
        help='Flag indicating whether this is the initial import.',
    )

    input_file_id = fields.Many2one(
        comodel_name='sale.integration.input.file',
        string='Input File',
    )

    @property
    def customer_proxy(self):
        return self.proxy_ids.filtered(lambda r: r.type == 'customer')

    @property
    def shipping_proxy(self):
        return self.proxy_ids.filtered(
            lambda proxy: proxy.type == 'shipping_address' and not proxy.is_additional_address
        )

    @property
    def billing_proxy(self):
        return self.proxy_ids.filtered(
            lambda proxy: proxy.type == 'billing_address' and not proxy.is_additional_address
        )

    @property
    def additional_proxies(self):
        return self.proxy_ids.filtered('is_additional_address')

    @property
    def customer_id(self):
        return self.customer_proxy.partner_id

    @property
    def uses_manual_mapping(self):
        """A guest has no customer id in the store to map, so its contact is created from the order."""
        return bool(self.integration_id.use_manual_customer_mapping and self.customer_proxy.external_id)

    def _log_factory_trace(self, event_name, message):
        """Write a customer-type log linked to the source input file if available."""
        input_file = self.input_file_id
        self.env['integration.logging'].write_log(
            integration=self.integration_id,
            event_type='customer',
            event_name=event_name,
            message=message,
            res_model='sale.integration.input.file' if input_file else None,
            res_id=input_file.id if input_file else None,
        )

    @api.model
    @freeze_arguments('customer_data', 'billing_data', 'shipping_data', 'additional_addresses_data')
    def create_factory(
            self, integration_id: int, customer_data: Optional[Dict], *,
            billing_data: Optional[Dict] = None, shipping_data: Optional[Dict] = None,
            additional_addresses_data: Optional[list[Dict]] = None,
            is_initial_import: bool = False, input_file_id: Optional[int] = None,
    ) -> models.Model:
        """
        Creates a new factory and associated proxies.

        Args:
            integration_id : ID of the integration.
            customer_data: Customer data for creating customer proxy.
            billing_data: Billing data for creating billing proxy.
            shipping_data: Shipping data for creating shipping proxy.
            additional_addresses_data: Additional addresses with invoice, delivery, or other type.
                Missing or empty types default to other.
            is_initial_import: Flag indicating if this is an initial import.
        Returns:
            models.Model: The created factory instance.
        """
        Proxy = self.env['integration.res.partner.proxy']
        factory = self.create({
            'integration_id': integration_id,
            'is_initial_import': is_initial_import,
            'input_file_id': input_file_id,
        })

        # Helper function to create proxy
        def create_proxy_from_data(proxy_type: str, data: Dict) -> models.Model:
            return Proxy.create_proxy(proxy_type, integration_id, factory.id, data)

        # If the data is empty, we consider that there is no data
        if billing_data and all(not v for v in billing_data.values()):
            billing_data = None

        if shipping_data and all(not v for v in shipping_data.values()):
            shipping_data = None

        # Use shipping_data as billing_data fallback if billing_data is missing or empty
        # This is because billing_data is used to create the partner, so if it's not available,
        # we fallback to shipping_data (if it's filled).
        if not billing_data and shipping_data:
            billing_data = shipping_data

        # Update customer data with billing data if available
        customer_data = self._update_customer_data(customer_data, billing_data, shipping_data)

        # Create proxies
        # Use billing_data if customer_data is empty to create a partner for guest orders
        customer_proxy_data = customer_data or billing_data
        if customer_proxy_data:
            create_proxy_from_data('customer', customer_proxy_data)

        if billing_data:
            create_proxy_from_data('billing_address', billing_data)

        if shipping_data:
            create_proxy_from_data('shipping_address', shipping_data)

        address_proxy_types = {
            'invoice': 'billing_address',
            'delivery': 'shipping_address',
            'other': 'other_address',
        }
        for address_data in additional_addresses_data or []:
            if not address_data or not any(address_data.values()):
                continue

            address_type = address_data.get('type')
            if address_type is None or address_type is False or address_type == '':
                address_type = 'other'

            if (
                not isinstance(address_type, str)
                or address_type not in address_proxy_types
            ):
                es.raise_error(
                    err_code='E116',
                    err_msg=_('Unsupported additional address type: %s') % address_type,
                    support_contact=False,
                )

            proxy = create_proxy_from_data(address_proxy_types[address_type], address_data)
            if proxy:
                proxy.is_additional_address = True

        return factory

    def _update_customer_data(
        self,
        customer_data: Optional[Dict],
        billing_data: Optional[Dict],
        shipping_data: Optional[Dict],
    ) -> Dict:
        """
            Update customer data with billing data if available.
            Args:
                customer_data: Customer data.
                billing_data: Billing data.
                shipping_data: Shipping data. Shipping data is not used in this method. For overriding this method.
        """
        # To correct process orders customer data should be present
        if not customer_data:
            if billing_data:
                return billing_data
            return shipping_data

        # Save information about company and person in customer data
        if billing_data:
            customer_data['person_id_number'] = billing_data.get('person_id_number', '')

            # Update company-related fields from billing data if available
            company_name = billing_data.get('company_name', '')
            company_reg_number = billing_data.get('company_reg_number', '')
            if company_name:
                customer_data['company_name'] = company_name
                # Get the country or country_code from the billing data to validation VAT for the company
                customer_data['country'] = billing_data.get('country', '')
                customer_data['country_code'] = billing_data.get('country_code', '')

            # The VAT can identify a company even when the store sends no company name
            if company_name or company_reg_number:
                customer_data['company_reg_number'] = company_reg_number

            # Compare names the way they are saved: extra spaces are collapsed in the contact name
            customer_name = ' '.join(str(customer_data.get('person_name', '')).split()).lower()
            billing_name = ' '.join(str(billing_data.get('person_name', '')).split()).lower()

            # Update customer data with billing data if email and person_name matches (assume that the person who is
            # placing the order is the same as the person who is being billed)
            if (
                str(customer_data.get('email', '')).lower() == str(billing_data.get('email', '')).lower() and  # NOQA
                customer_name == billing_name
            ):
                for field in FIELDS_TO_COPY:
                    customer_data[field] = billing_data.get(field, '')

        return customer_data

    @api.model
    def get_partner_and_addresses(self) -> Tuple[models.Model, Dict]:
        """
        Create or retrieve the customer and all related address records.

        Returns:
            Tuple[models.Model, Dict]:
                Customer partner and a dictionary containing:
                - billing: billing address partner
                - shipping: shipping address partner
                - additional: additional address partners of any supported type
        """
        self.validate_data()

        start_message = (
            f'Customer external_id: {self.customer_proxy.external_id or "N/A"}\n'
            f'Customer name: {self.customer_proxy.person_name or "N/A"}\n'
            f'Customer company: {self.customer_proxy.company_name or "N/A"}\n'
            f'Has billing proxy: {bool(self.billing_proxy)}\n'
            f'Has shipping proxy: {bool(self.shipping_proxy)}'
        )

        additional_proxies = self.additional_proxies
        if additional_proxies:
            start_message += f'\nAdditional proxies: {len(additional_proxies)}'

        self._log_factory_trace('Contact handling started', start_message)

        customer = self.integration_id.default_customer

        if self.customer_proxy:
            if self.uses_manual_mapping:
                customer = self.customer_proxy.get_customer()
            else:
                customer = self.customer_proxy.get_or_create_partner()

            self.customer_proxy._post_update_partner(customer)

        # Resolve the customer once. Billing, shipping, and additional addresses
        # reuse matching contacts or resolve their own company/contact according
        # to the integration settings, without changing the customer mapping.
        if self.billing_proxy:
            billing = self.billing_proxy._get_or_create_address()
        else:
            billing = customer

        if self.shipping_proxy:
            shipping = self.shipping_proxy._get_or_create_address()
        else:
            shipping = customer

        # Odoo applies no fiscal position when the customer has no country. Copy only the country: the billing or
        # shipping address may belong to another person. The VAT is not re-checked, but Odoo re-formats a stored Tax
        # ID for the country. Used by the order import and the customer import.
        country = billing.country_id or shipping.country_id
        if not customer.country_id and country:
            customer.with_context(no_vat_validation=True).country_id = country
            self._log_factory_trace(
                'Customer country set',
                f'Customer "{customer.display_name}" (ID: {customer.id}) has no country '
                f'→ set "{country.name}" from its billing or shipping address',
            )

        additional = self.env['res.partner']
        for proxy in additional_proxies:
            additional |= proxy._get_or_create_address()

        complete_message = (
            f'Customer: {customer.display_name} (ID: {customer.id}) '
            f'{"[default]" if customer == self.integration_id.default_customer else ""}\n'
            f'Billing:  {billing.display_name} (ID: {billing.id})\n'
            f'Shipping: {shipping.display_name} (ID: {shipping.id})'
        )

        if additional:
            additional_info = ', '.join(
                f'{partner.display_name} (ID: {partner.id})'
                for partner in additional
            )
            complete_message += f'\nAdditional: {additional_info}'

        self._log_factory_trace('Contact handling complete', complete_message)

        return customer, {'shipping': shipping, 'billing': billing, 'additional': additional}

    def validate_data(self):
        """
        Validate the data before processing it.
        This method performs basic validation on the data provided.
        If the import is flagged as an initial import, additional validation specific to initial
        imports is performed. Otherwise, validation for sales orders is executed.
        """
        if self.is_initial_import:
            self._validate_for_initial_import()
        else:
            self._validate_for_sales_orders()

    def _validate_for_initial_import(self):
        """
        Validate data specific to initial imports.
        This method checks if the customer has an external ID, raising an error if it's missing.
        """
        if not self.customer_proxy.external_id:
            raise ApiImportError(
                _(
                    'Technical error: Customer external ID is missing during the initial import process. '
                    'This may indicate improper usage of the method or a bug.\n'
                    'Please contact support team for further investigation: https://support.ventor.tech'
                )
            )

        mapping = self.env['res.partner'].get_mapping(
            self.integration_id,
            self.customer_proxy.external_id,
        )

        # Handle manual partner mapping enabled case.
        if self.integration_id.use_manual_customer_mapping and not mapping.partner_id:
            # Create a new open mapping for the current external ID
            self.customer_proxy._create_or_update_mapping(with_new_cursor=True)

            # Raise an NotMappedFromExternal with a message indicating the failure in
            # mapping customers.
            raise NotMappedFromExternal(
                _(
                    'Manual customer mapping is enabled for the integration "%s".\n'
                    'The partner "%s" with external ID "%s" has not been mapped yet.\n\n'
                    'Please go to the "Mappings → Contacts" menu and manually map the partner.'
                ) % (
                    self.integration_id.name,
                    self.customer_proxy.person_name,
                    self.customer_proxy.external_id,
                ),
                model_name='integration.res.partner.mapping',
                code=self.customer_proxy.external_id,
                integration=self.integration_id,
            )

    def _validate_for_sales_orders(self) -> bool:
        """
        Validate data for sales orders.
        This method ensures that the customer, shipping, and billing information is available.
        If any of them is missing and the default customer setting is not enabled, it raises an
        error.
        """
        if not self.customer_proxy and not self.integration_id.default_customer:
            raise ApiImportError(
                _(
                    'Missing required customer or address information for the sales order.\n'
                    'In Odoo, sales orders cannot be created without Customer, Invoice Address, '
                    'and Delivery Address.\n\n'
                    'To resolve this issue, please enable the "Default Customer" setting in '
                    'the "Sales Order Defaults" tab:\n'
                    '1. Go to "E-Commerce Integrations → %s".\n'
                    '2. Navigate to the "Sales Orders" tab.\n'
                    '3. Select the "Default Customer" setting.\n\n'
                    'Once this is done, requeue the job, and the selected default partner will be used '
                    'to create the order.'
                ) % self.integration_id.name
            )

        # Handle manual partner mapping enabled case.
        if self.uses_manual_mapping and not self.customer_proxy.get_customer(False):
            # Notify about the failure in mapping customers
            self._notify_about_missed_customer_mapping()

            # Create a new open mapping for the current external ID
            self.customer_proxy._create_or_update_mapping(with_new_cursor=True)

            # Raise an NotMappedFromExternal with a message indicating the failure in
            # mapping customers.
            raise NotMappedFromExternal(
                _(
                    'Manual customer mapping is enabled for the integration "%s".\n'
                    'The partner "%s" with external ID "%s" has not been mapped yet; notification emails '
                    'have been sent.\n\n'
                    'Please map partners in the "Mappings → Contacts" menu.'
                ) % (
                    self.integration_id.name,
                    self.customer_proxy.person_name,
                    self.customer_proxy.external_id,
                ),
                model_name='integration.res.partner.mapping',
                code=self.customer_proxy.external_id,
                integration=self.integration_id,
            )

        return True

    def _notify_about_missed_customer_mapping(self):
        """
        Sends notification emails about failed customer mapping using a separate database cursor.
        This ensures that the email is sent reliably, even if the main transaction is rolled back.
        """
        db_registry = Registry(self.env.cr.dbname)
        with db_registry.cursor() as new_cr:
            new_env = api.Environment(new_cr, self.env.uid, {})
            mail_template = new_env.ref('integration.mail_template_notify_failed_mapping')

            menu_id = new_env.ref('integration.menu_contacts_mapping').id
            model_name = 'integration_res_partner_mapping'
            url_menu = f'/web#view_type=list&model=integration.{model_name}&view_id=integration.' \
                       f'{model_name}_view_tree&menu_id={menu_id}'

            ctx = dict(self.env.context)
            ctx.update({
                'person_name': self.customer_proxy.person_name,
                'email': self.customer_proxy.email,
                'url_menu': url_menu,
            })

            for email in self.integration_id.emails_for_failed_mapping_notifications.split(','):
                email_values = {
                    'email_from': self.env.user.email_formatted,
                    'email_to': email,
                }

                mail_template.with_context(ctx).send_mail(
                    self.integration_id.id,
                    email_values=email_values,
                    force_send=True,
                )

        return True
