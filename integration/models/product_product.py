# See LICENSE file for full copyright and licensing details.

import logging
from collections import defaultdict

from odoo import fields, models, api, _
from odoo.tools import float_is_zero, float_round
from odoo.tools.misc import clean_context


_logger = logging.getLogger(__name__)

INVENTORY_EXPORT_PRECOMMIT_KEY = 'integration.export_inventory'


class ProductProduct(models.Model):
    _name = 'product.product'
    _inherit = [  # Order of items is important
        'product.product',
        'integration.product.mixin',
        'integration.model.mixin',
        'integration.image.mixin',
    ]
    _image_name = 'image_variant_1920'
    _image_names = 'integration_variant_image_ids'
    _internal_reference_field = 'default_code'

    integration_variant_image_ids = fields.One2many(
        comodel_name='ecommerce.product.image',
        inverse_name='product_variant_id',
        string='Additional Variant Images',
    )

    variant_extra_price = fields.Float(
        string='Variant Extra Price',
        digits='Product Price',
    )

    integration_ids = fields.Many2many(
        comodel_name='sale.integration',
        relation='sale_integration_product_variant',
        column1='product_id',
        column2='sale_integration_id',
        domain=[('state', '=', 'active')],
        string='E-Commerce Stores',
        copy=False,
        default=lambda self: self._prepare_default_integration_ids(),
        tracking=True,
        help='Allow to select which channel this product should be synchronized to. '
             'By default it syncs to all.',
    )

    integration_mapping_ids = fields.One2many(
        comodel_name='integration.product.product.mapping',
        inverse_name='product_id',
        string='E-Commerce Store Mappings',
    )

    pending_first_export_warning = fields.Text(
        related='product_tmpl_id.pending_first_export_warning',
        string='Pending First Export Warning',
    )

    mapping_count = fields.Integer(
        string='Mapping Count',
        compute='_compute_mapping_count',
        help='The number of mappings associated with this variant.',
    )

    integration_company_mismatch = fields.Boolean(
        compute='_compute_integration_company_mismatch',
        help='Technical field used to detect multi-company mismatch.'
             'It is True when this product belongs to a company, but at least one of the selected '
             'e-commerce integrations belongs to a different company.'
             'Make sure the product company matches the integration company, or remove mismatching integrations.'
    )

    def _get_view_postprocessed(self, view, arch, **options):
        # Redefined the standard method to update a form-view architecture
        arch, models_ = super()._get_view_postprocessed(view, arch, **options)

        if view.type == 'form':
            arch = self._exclude_convert_to_webp_option(
                arch,
                '//field[@name="image_1920"] | //field[@name="product_variant_image_ids"]',
            )

        return arch, models_

    @property
    def integration_should_export_inventory(self):
        """Determine if the product should be included in inventory export."""
        return (
            (self.is_consumable_storable or (self.type == 'consu' and bool(self.bom_ids)))
            and not self.exclude_from_synchronization
            and not self.exclude_from_synchronization_stock
        )

    @api.depends('company_id', 'integration_ids', 'integration_ids.company_id')
    def _compute_integration_company_mismatch(self):
        """
        Flag variants whose company differs from at least one linked integration's company.

        If the variant is company-less (company_id is False), mismatch is always False.
        """
        for rec in self:
            if not rec.company_id:
                rec.integration_company_mismatch = False
                continue
            mismatched = rec.integration_ids.filtered(
                lambda i: i.company_id and i.company_id != rec.company_id
            )
            rec.integration_company_mismatch = bool(mismatched)

    def _compute_mapping_count(self):
        for rec in self:
            rec.mapping_count = len(rec.integration_mapping_ids)

    def _get_tmpl_id_for_log(self):
        return self.product_tmpl_id.id

    def open_related_jobs(self):
        self.ensure_one()
        return self.product_tmpl_id.open_related_jobs()

    @api.model_create_multi
    def create(self, vals_list):
        # We need to avoid calling export separately from template and variant.
        ctx = dict(self.env.context, from_product_product=True, from_product_create=True)
        from_product_template = ctx.pop('from_product_template', False)

        if from_product_template:
            # Apply integrations from parent template
            # instead of invoking the `_prepare_default_integration_ids()` method
            for vals in vals_list:
                template = self.env['product.template'].browse(vals.get('product_tmpl_id'))
                vals['integration_ids'] = template._prepare_integration_ids()

        products = super(ProductProduct, self.with_context(ctx)).create(vals_list)

        # Creating a variant only links it to the selected stores. When a variant is created standalone (not driven
        # by a template create, which handles this itself), evaluate "Auto-Export New Products" at the template level.
        if not from_product_template and not (ctx.get('skip_product_export') or ctx.get('skip_pending_first_export')):
            templates = products.mapped('product_tmpl_id')
            templates._set_pending_first_export()
            templates._process_pending_first_export()

        return products

    def write(self, vals):
        if self.env.context.get('skip_product_export'):
            return super(ProductProduct, self).write(vals)

        # We need to avoid calling export separately from template and variant.
        ctx = dict(self.env.context, from_product_product=True)
        from_product_template = ctx.pop('from_product_template', False)

        result = super(ProductProduct, self.with_context(ctx)).write(vals)

        # If `from_product_template` flag is True, export will be triggered from parent template.
        # If `from_product_create` flag is True, export will be triggered from parent create method.
        if from_product_template or ctx.get('from_product_create'):
            return result

        # A product marked pending AT CREATION publishes itself once its required fields are filled (a variant
        # write filling the internal reference is the usual trigger), and drops stores that were unlinked /
        # already published. Linking an EXISTING product to a new store never auto-exports here — that first
        # push is a manual action ("Export to Stores" / the linking wizard's "Link & export now").
        if not ctx.get('skip_pending_first_export'):
            pending_templates = self.mapped('product_tmpl_id').filtered('pending_export_integration_ids')
            if pending_templates:
                pending_templates._process_pending_first_export()

        # If there are no integrations with "Auto-Export Product Updates" enabled -> exit
        if not self.env['sale.integration'].get_integrations('export_template'):
            return result

        for template in self.mapped('product_tmpl_id'):
            if not template.product_variant_ids or template.exclude_from_synchronization:
                continue

            template._export_changes_to_mapped_integrations(vals)

        return result

    @property
    def image_checksum(self):
        value = super().image_checksum

        if not value:
            # If the `image_variant_1920` field is empty,
            # we need to use the main image of the parent template - `image_1920`
            value = self.product_tmpl_id.image_checksum

        return value

    def get_b64_data(self):
        value = super().get_b64_data()

        if not value:
            # If the `image_variant_1920` field is empty,
            # we need to use the main image of the parent template - `image_1920`
            value = self.product_tmpl_id.get_b64_data()

        return value

    def is_image_from_parent(self):
        return bool(self.image_1920) and not bool(self.image_variant_1920)

    def action_export_to_stores(self):
        return self.mapped('product_tmpl_id').action_export_to_stores()

    def export_images_to_integration(self):
        return self.product_tmpl_id.export_images_to_integration()

    def change_external_integration_variant(self):
        templates = self.mapped('product_tmpl_id')
        return templates.change_external_integration_template()

    def to_export_format(self, integration: 'models.Model'):
        self.ensure_one()

        attribute_values = []
        for attribute_value in self.product_template_attribute_value_ids:  # product_template_variant_value_ids
            attr_value = attribute_value.product_attribute_value_id
            if attr_value.exclude_from_synchronization:
                continue

            value = attr_value.to_export_format_or_export(integration)
            attribute_values.append(value)

        external_record = self.to_external_record(integration, raise_error=False)

        result = {
            'id': self.id,
            'odoo_external_id': external_record.id,
            'external_id': external_record.code,
            'attribute_values': attribute_values,
            'reference': getattr(self, integration.product_reference_name),
            'reference_api_field': integration.variant_reference_api_name,
            'fields': self.calculate_export_fields_data(integration.id),
        }

        return result

    def get_bom_parent_templates_recursively(self, visited_variants=None):
        """
        This method recursively find all product templates in which these variants are used as BoM components.
        Returns a list of parent product templates.
        """
        if visited_variants is None:
            visited_variants = self
        else:
            visited_variants += self

        boms = self.env['mrp.bom'].search([
            ('bom_line_ids.product_id', 'in', self.ids),
            ('type', 'in', ['phantom', 'normal', 'subcontract']),
        ])

        if not boms:
            return self.env['product.template']

        parent_templates = boms.product_tmpl_id
        child_variants = parent_templates.product_variant_ids - visited_variants
        recursive_templates = child_variants.get_bom_parent_templates_recursively(visited_variants)

        return parent_templates + recursive_templates

    def _get_bom_parent_variants(self, include_manufacture_boms=False):
        """
        Find the variants whose stock is computed from these variants through their BoMs, at any depth.
        A variant with several BoMs counts when any of them uses these variants, whichever one Odoo picks.

        :param include_manufacture_boms: bool, also follow "Manufacture" and "Subcontracting" BoMs, not only kits
        :return: `product.product` recordset, without the variants of `self`
        """
        bom_types = ['phantom', 'normal', 'subcontract'] if include_manufacture_boms else ['phantom']
        parents = self.browse()
        components = self

        # One search per BoM level, going up: it finds only the lines that use the variants found at the level
        # below. A variant already found is not searched again, so a BoM cycle cannot loop.
        while components:
            lines = self.env['mrp.bom.line'].search([
                ('product_id', 'in', components.ids),
                ('bom_id.type', 'in', bom_types),
                ('bom_id.active', '=', True),
            ])

            found_ids = set()
            for line in lines:
                bom = line.bom_id
                for variant in bom.product_id or bom.product_tmpl_id.product_variant_ids:
                    if not line._skip_bom_line(variant):
                        found_ids.add(variant.id)

            components = self.browse(found_ids) - parents - self
            parents |= components

        return parents

    def _trigger_inventory_export(self, integrations):
        """
        Queue a stock export of these variants and of the kits built from them.

        :param integrations: `sale.integration` recordset, the stores to export to
        """
        if not (self and integrations):
            return

        # The export waits for the end of the transaction: one delivery writes each quant several times,
        # and every write would otherwise export the same variants again.
        precommit = self.env.cr.precommit
        if INVENTORY_EXPORT_PRECOMMIT_KEY not in precommit.data:
            precommit.data[INVENTORY_EXPORT_PRECOMMIT_KEY] = defaultdict(set)
            precommit.add(self.browse()._export_triggered_inventory)

        variant_ids_by_integration = precommit.data[INVENTORY_EXPORT_PRECOMMIT_KEY]
        for integration in integrations:
            variant_ids_by_integration[integration.id].update(self.ids)

    def _export_triggered_inventory(self):
        """Create the stock export jobs for the variants collected by `_trigger_inventory_export`."""
        variant_ids_by_integration = self.env.cr.precommit.data.pop(INVENTORY_EXPORT_PRECOMMIT_KEY, {})

        # The variants come from all the changes of the transaction, made by different users and contexts.
        # The env of the first change must not decide which BoMs and variants are found.
        self = self.sudo().with_context(clean_context(self.env.context), active_test=True)

        for integration_id, variant_ids in variant_ids_by_integration.items():
            integration = self.env['sale.integration'].browse(integration_id)
            include_manufacture_boms = integration.update_stock_for_manufacture_boms
            variants = self.browse(variant_ids).exists()
            variants |= variants._get_bom_parent_variants(include_manufacture_boms)
            # A variant that is not in the store yet has no stock there to update
            variants = variants.filtered(lambda x: x.to_external_record(integration, raise_error=False))

            for template in variants.product_tmpl_id:
                if not template.integration_should_export_inventory:
                    continue
                # A consumable that is not a kit has stock only for a store that computes it from its components
                is_kit = 'phantom' in template.bom_ids.mapped('type')
                if not (template.is_consumable_storable or is_kit or include_manufacture_boms):
                    continue
                if template.company_id and template.company_id != integration.company_id:
                    continue

                template._export_inventory_on_template(integration.id, variants & template.product_variant_ids)

    @api.depends('product_template_attribute_value_ids.price_extra', 'variant_extra_price')
    def _compute_product_price_extra(self):
        super(ProductProduct, self)._compute_product_price_extra()

        for product in self:
            product.price_extra += product.variant_extra_price

    def action_force_export_inventory(self):
        integrations = self.env['sale.integration'].search([
            ('state', '=', 'active'),
        ])

        variants = self.filtered(lambda x: x.integration_should_export_inventory)
        title = _('Export Stock to Stores')
        has_jobs = False
        skipped = self.env['sale.integration']

        for integration in integrations:
            # A store with both stock syncs off has not asked for stock to be written to it, and a manual
            # export would overwrite whatever the merchant maintains there. The store-level
            # "Export Inventory Now" button is the explicit way to push stock to such a store.
            if not (
                integration.is_real_time_inventory_export_enabled or integration.is_periodic_inventory_sync_enabled
            ):
                if any(integration in x.integration_ids for x in variants):
                    skipped |= integration
                continue

            if integration.update_stock_for_manufacture_boms:
                tempates_related_to_components = self.get_bom_parent_templates_recursively(variants)
                variants |= tempates_related_to_components.product_variant_ids
            has_jobs = bool(variants.export_inventory_by_jobs(integration)) or has_jobs

        if not skipped and has_jobs:
            return self.display_integration_notification(
                _('Queue Jobs "Export Stock to Stores" are created'), title=title,
            )

        if skipped:
            skipped_names = ', '.join(skipped.mapped('name'))
            if has_jobs:
                message = _(
                    'Queue Jobs "Export Stock to Stores" are created. Skipped stores with stock synchronization '
                    'turned off: %s.'
                ) % skipped_names
            else:
                message = _(
                    'No jobs were created. Stock synchronization is turned off in: %s.'
                ) % skipped_names
        else:
            message = _(
                'No jobs were created. The products are not linked to any active store '
                'or are excluded from stock synchronization.'
            )

        return self.display_integration_notification(message, title=title, ttype='warning', sticky=True)

    def export_inventory_by_jobs(self, integration, cron_operation=False):
        integration.ensure_one()

        products = self.filtered(
            lambda x: not x.exclude_from_synchronization and (integration in x.integration_ids)
        )
        if not products:
            _logger.info('%s: export inventory task was skipped for %s', integration.name, self)
            return None

        block_size = int(
            self.env['ir.config_parameter'].sudo().get_param(
                'integration.export_inventory_block_size',
                50,
            )
        )

        block = 1
        result = list()
        integration = integration.with_context(company_id=integration.company_id.id)
        product_batches = [products[i:i + block_size] for i in range(0, len(products), block_size)]

        for product_batch in product_batches:

            context = {
                'company_id': integration.company_id.id,
                'job_integration_id': integration.id,
                'job_integration_job_type': 'inventory',
                'job_related_record_model': self._name,
                'job_related_record_ids': [p.id for p in product_batch],
            }
            job = integration.with_context(**context).with_delay(
                priority=13,
                description=f'{integration.name}: Export Stock to Stores ({block})',
            ).export_inventory(product_batch, cron_operation=cron_operation)

            result.append(job)

            block += 1

        return result

    def get_quant_integration_location_domain(self, integration):
        locations = integration.get_integration_location()
        domain_quant_loc, _, _ = self.with_context(location=locations.ids)._get_domain_locations()
        return domain_quant_loc

    def _search_pricelist_items(self, p_ids=None, i_ids=None):
        domain = list()  # There is no filed `active` since Odoo-17

        if i_ids:
            domain.append(('id', 'in', i_ids))
        elif p_ids:
            domain.append(('pricelist_id', 'in', p_ids))

        PricelistItem = self.env['product.pricelist.item']

        # 1.  Just for `0_product_variant` applicable option
        add_domain = [
            ('applied_on', '=', '0_product_variant'),
            ('product_id', '=', self.id),
        ]
        variant_item_ids = PricelistItem.search(
            domain + add_domain,
        )
        return variant_item_ids

    def show_variant_mappings(self):
        """TODO: drop it after 1.17.0 release"""
        return {}

    def _get_producible_bom(self):
        """
        Find the BoM that makes this product in the current company: Manufacture first, then Subcontracting.

        :return: mrp.bom record, empty if there is none.
        """
        self.ensure_one()
        Bom = self.env['mrp.bom']

        # 'subcontract' exists only with mrp_subcontracting; without it the search finds nothing.
        for bom_type in ('normal', 'subcontract'):
            bom = Bom._bom_find(self, company_id=self.env.company.id, bom_type=bom_type)[self]
            if bom:
                return bom

        return Bom

    def _get_bom_component_qty(self, bom):
        """
        Sum what one batch of the BoM needs of each component, in the component UoM.

        A component can be on several lines (or also inside a kit of the BoM); checked line by line, each line would
        use all of its stock. Example: lines "Screw 5 Units" and "Screw 1 Dozen" give {Screw: 17.0}, so 60 screws
        make 3 batches; line by line it was min(60 / 5, 60 / 12) = 5.

        :param bom: mrp.bom record that makes this product.
        :return: dict {product.product: quantity in the component UoM}.
        """
        self.ensure_one()
        __, bom_line_data = bom.explode(self, 1.0)
        component_qty = defaultdict(float)

        for bom_line, line_data in bom_line_data:
            component = bom_line.product_id
            component_qty[component] += bom_line.product_uom_id._compute_quantity(
                line_data['qty'], component.uom_id, round=False,
            )

        return component_qty

    def _compute_qty_producible(self, qty_field, visited_products=None, depth=0):
        """
        Compute the maximum quantity of the product that can be manufactured based on available stock.

        Important:
        When modifying this method, please don't forget to update _prepare_calculation_qty_with_bom method also

        :param qty_field: String, name of the field containing available quantity.
        :param visited_products: Set of product IDs already visited in the recursion to avoid cycles.
        :param depth: Internal—current recursion depth (for debugging).
        :return: Integer, maximum quantity that can be manufactured.
        """
        self.ensure_one()

        if visited_products is None:
            visited_products = set()

        # Fetch current available quantity with location and company context
        loc_id = self.env.context.get('location')
        company = self.env.company
        context = {'location': loc_id, 'company_id': company.id}

        product_id = self.id
        product_name = self.display_name

        # Detect recursion cycles
        if product_id in visited_products:
            _logger.warning(f'Cycle detected in BOM for product {product_name} (ID {product_id}) at depth {depth}')
            return 0

        visited_products.add(product_id)

        try:
            # Callers add the product's own stock: without a BoM nothing more can be made.
            bom = self._get_producible_bom()
            if not bom:
                return 0

            # Since we use self, BOM needs to be in the same company context.
            bom = bom.with_company(company)
            min_possible_qty = None

            component_qty = self.with_company(company)._get_bom_component_qty(bom)

            for component, required_component_qty in component_qty.items():
                component_uom = component.uom_id

                # Apply context for component based on selected qty_field
                component = component.with_context(**context)
                available_component_qty = getattr(component, qty_field, 0.0)

                # Skip service components and consumables without BOMs
                if component.type == 'service' or \
                        (component.type == 'consu' and not component.is_storable and not component.bom_ids):
                    continue

                # Recursively compute available quantity if the component has a BOM
                if component.bom_ids and component.type in ('consu', 'product'):
                    producible_from_bom = component._compute_qty_producible(
                        qty_field, visited_products=visited_products, depth=depth + 1,
                    ) or 0.0
                    # Add producible quantity from BOM to available quantity
                    available_component_qty += producible_from_bom

                # Skip components with zero required quantity — they do not constrain production
                if float_is_zero(required_component_qty, precision_digits=6):
                    continue

                # If available_component_qty is 0 or less, we can't produce anything with this component
                is_available_zero = float_is_zero(available_component_qty, precision_rounding=component_uom.rounding)
                if is_available_zero or available_component_qty <= 0:
                    min_possible_qty = 0
                    break

                # Both quantities are in the component UoM: _get_bom_component_qty() converted the BoM lines.
                # float_round, not //: a converted quantity can be a fraction, and 1.0 // 0.1 is 9.0 in Python.
                possible_bom_batches = float_round(
                    available_component_qty / required_component_qty, precision_digits=0, rounding_method='DOWN',
                )

                if min_possible_qty is None:
                    min_possible_qty = possible_bom_batches
                else:
                    min_possible_qty = min(min_possible_qty, possible_bom_batches)

            if min_possible_qty:
                # Calculate the maximum quantity based on the number of BoMs that can be produced
                min_possible_qty = min_possible_qty * bom.product_qty

                # If the UoM of the product is different from the BoM's UoM, convert the quantity
                if (
                    min_possible_qty
                    and self.uom_id != bom.product_uom_id
                ):
                    min_possible_qty = bom.product_uom_id._compute_quantity(
                        min_possible_qty, self.uom_id
                    )
            total_producible = min_possible_qty or 0
            _logger.info(f'Computed producible quantity for {product_name}: {total_producible}')

            return total_producible

        finally:
            # Clean up the visited products to avoid affecting siblings at the same depth
            visited_products.remove(product_id)
