==============================
Odoo E-Commerce Connector Core
==============================

Get Support & Access Documentation
----------------------------------

Having trouble or want to explore detailed documentation? Visit our support portal for in-depth guides, FAQs, and the ability to contact our support team: https://support.ventor.tech/

Release Notes
-------------

* 2.5.0 (2026-12-17)
    - [NEW] Added "Periodic Tasks" under "Configuration": checks that the connector runs on a schedule, each with an on/off switch, an interval and "Run Now". For example, "Check Webhooks" runs every hour and reports a webhook that the store turned off or removed as a failed job.
    - [NEW] Added "Orders", "Unprocessed", "Products" and "Failed Jobs" buttons to the store form, with the same counters as the store card in "Stores".
    - [IMP] Improved the speed of stock changes, such as validating a delivery, for products used in many kits: only the changed variants and the kits built from them are exported, not all variants of the related products.
    - [IMP] Improved "Search Companies by VAT Number Only": the company is now also found when the customer left the company name empty in the store. If several companies have this VAT number, the import stops and lists them.
    - [IMP] Improved 'Calculate Stock for "Manufacture" BoMs': products with a "Subcontracting" BoM are now counted too.
    - [IMP] Removed "Re-fetch on Next Process" from external orders that already have a sales order, where it had no effect.
    - [FIX] Fixed "Export Inventory Now", "Scheduled Inventory Sync", "Export Stock to Stores" and order cancellation failing with "Expected singleton: job.log(...)" when several products are involved (Odoo 17.0 and 18.0 only).
    - [FIX] Fixed payments and refunds being registered in the wrong currency ("Auto-Apply Payments from E-Commerce System", "Enable Returns & Refunds Sync") when the payment journal has another currency: for example, DKK 2,800 became EUR 2,800.
    - [FIX] Fixed an order without a company name going to a company or to one of its contacts, for example when the customer had ordered for that company before. Such orders now go to a separate contact.
    - [FIX] Fixed imported orders getting no fiscal position when the billing name differs from the customer name: a customer without a country now gets the country of its billing or shipping address (Odoo 19.0 and 20.0 only).
    - [FIX] Fixed a second contact with the same name being created when the billing name differs from the customer name only in spaces.
    - [FIX] Fixed "Order Total Difference Correction" not being applied to orders with a total of 0, for example orders paid in full with a coupon or a gift card.
    - [FIX] Fixed import of guest orders failing when "Enable Manual Customer Mapping" is on. A guest has no account in the store to map, so the customer and the addresses are now created from the order.
    - [FIX] Fixed order import failing with "'res.partner' object has no attribute 'simple_vat_check'" for a company VAT number from outside the EU when "VAT Number Validation" is installed (Odoo 19.0 only).
    - [FIX] Fixed kit stock not being exported by "Scheduled Inventory Sync" and "Export Inventory Now", or after a change to a Bill of Materials. A changed Bill of Materials no longer sends stock to stores with "Real-Time Inventory Updates" off.
    - [FIX] Fixed 'Calculate Stock for "Manufacture" BoMs' sending too much stock when the product has a BoM that is not used, such as a BoM of another variant, or when a component is on several BoM lines.
    - [FIX] Fixed translated texts of products, categories and attributes being replaced on import by the text of a store language that has no language in Odoo.
    - [FIX] Fixed further payments of an order being skipped with "No unpaid invoices found for this order" when an earlier payment left the invoice "In Payment" with an amount still to pay (Odoo 18.0, 19.0 and 20.0 only).
    - [FIX] Fixed credit notes created from refunds being lower than the refund when the order line has a discount and "Add Discounts as a Separate Order Lines" is off: the discount was applied a second time.
    - [FIX] Fixed an order imported already shipped and returned getting stuck: the delivery from the store failed with "Cannot validate this delivery: ... has returns that have not been processed yet".
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.

* 2.4.1 (2026-12-09)
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.

* 2.4.0 (2026-11-03)
    - [NEW] Added a "Total Mismatch with Store" filter to Quotations and Sales Orders, listing the orders whose total differs from the total in the store.
    - [IMP] Improved webhook handling: when Odoo cannot process a webhook, it now returns an error to the store instead of reporting success. Shopify and WooCommerce switch a webhook off after repeated failures: if that happens, fix the cause and click "Create Webhooks".
    - [IMP] Improved order import on stores with many tax rates: a tax unknown to Odoo is now requested on its own instead of downloading the whole tax table. The same applies to Action > "Import Taxes" on External Taxes.
    - [IMP] Removed the "Dynamic Attribute Import Mode" setting. Variant attributes created by import now always use "Instantly", and existing attributes keep their mode. To keep an attribute dynamic, create it in Odoo before the import.
    - [IMP] Improved the background jobs that apply imported stock levels: the title names the product and location, and the result shows the new stock level or why the product was skipped (kit, not tracked, tracked by lots or serial numbers).
    - [FIX] Fixed credit notes created from refunds being lower than the refund by the tax amount when the product's tax is included in the price.
    - [FIX] Fixed "Export Stock to Stores" on a product sending stock to stores where stock synchronization is turned off. The notification now lists the skipped stores.
    - [FIX] Fixed "Run Validation Test" checking the products of all companies in multi-company databases, which could time out and report false duplicated references.
    - [FIX] Fixed "Open External", "Open Mappings" and "Import External Records From E-Commerce System" on a failed job not working for connector-specific records, such as PrestaShop feature values. Buttons that cannot work are now hidden.
    - [FIX] Fixed stock export jobs started by "Export Stock to Stores" or by the scheduled stock export not being listed in "View Synchronization History" of the product.
    - [FIX] Fixed translations being exported in the wrong language when two store languages, such as en_US and en_GB, are mapped to the same Odoo language. The store language with the same code as the Odoo language is now used.
    - [FIX] Fixed the status menu in the top bar stacking breadcrumbs with every click, and showing an empty frame when there are no active stores. It now offers a "Go to Stores" button in that case.
    - [FIX] Fixed the configuration check asking to add extension modules, such as Shopify Payout Reports, to "server_wide_modules" in "odoo.conf".
    - [FIX] Fixed the empty "External Company Name" field being shown when adding a contact or address on the partner form.
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.

* 2.3.1 (2026-10-22)
    - [FIX] The "Payment Method" set on an external payment method is now also used for advance payments registered by "Register Advance Payment" when the store sends no payment transactions, and for store transactions that do not name a payment gateway, which now take the payment method of the order. Before, these payments were registered with the default payment method of the journal.
    - [FIX] Importing a customer whose addresses belong to different companies no longer moves the customer to the company of its last address. The customer and its company are now decided by its default billing and shipping addresses, and each further address is imported as an address of type "Other" under its own company. If a customer was already imported with this problem, importing it again moves it back to its main company and adds the address of the other company once more, as an "Other" address next to the contact created earlier.
    - [FIX] When the delivery address of an imported order belongs to a different company than the customer, it is now created under that company, even if its street is the same as the customer's address. Before, such a delivery address was merged into the customer.
    - [FIX] "Auto-Export Shipments & Tracking" no longer skips a validated delivery when the operation type prints documents on validation, for example with "Auto Print Delivery Slip" or "Auto Print Carrier Labels" enabled. Before, such an order was not marked as shipped in the store and its tracking number was not sent.
    - [FIX] Removed the "Create Products in Odoo (Using External Records)" method from the "Execute Method (Debug)" list on the Testing tab of the store connection. It was available only in developer mode and failed with an error on every run. To create Odoo products from the products already imported from the store, use "Create in Odoo" on the product mappings. All other debug methods are unchanged.
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.

* 2.3.0 (2026-09-29)
    - [NEW] Added Returns & Refunds synchronization. Refunds and returns raised in your e-commerce store are now reflected in Odoo automatically: a refund creates a credit note against the original invoice and registers the refund payment, and a return creates a return transfer so the goods come back into stock. The feature is configured on a new "Returns & Refunds" tab on the store connection and is switched off by default — existing connections keep working exactly as before until you enable it.
    - [NEW] Added a "Default Return Location" setting used when a returned item has no location mapping of its own. Return transfers otherwise follow the existing external location mapping, so goods return to the warehouse that matches the store location they were sent from.
    - [NEW] Added a "Refund Product" setting, used on credit note lines when the store sends a refund as a flat amount with no line-item breakdown.
    - [NEW] Added a "Refund Adjustment Product" setting for refunds whose total does not match the sum of the refunded items — for example when a merchant refunds 20 for items worth 29 after retaining a restocking fee. When the product is set, the difference is recorded as a separate credit note line so accounting balances; when it is left empty, the refund stops with an explicit error instead, which is the safer choice for strict accounting.
    - [NEW] Imported refunds and returns are visible as external records alongside fulfillments and transactions, each showing its processing status, the documents it produced, and the reason it is waiting or failed.
    - [NEW] The "Returns & Refunds" tab is now visible on every store connection, not only Shopify and WooCommerce. Connectors that do not support the feature yet show a short explanation instead of the settings, with a way to tell us what you would expect from it.
    - [IMP] Refund and return processing refuses to guess. A refund needs a posted invoice covering the full original order amount before it can be turned into a credit note, and processing waits for that rather than inventing one — creating an invoice for only the refunded portion would silently misstate the original sale. Exchanges stop with an explanatory message rather than being recorded incorrectly, since they are not yet supported and need manual handling. Every such message names what to fix and the job can be retried once it is. A refund paid by gift card or store credit goes through the same credit note and payment path as any other refund — Odoo has no journal to represent that money, so booking it correctly is left to the merchant.
    - [IMP] Validating an outgoing delivery for an order that still has an unresolved return is now blocked, since shipping against a pending return risks sending the goods twice. The warning lists the returns involved and offers a Skip action when the return is genuinely unrelated.
    - [IMP] Refund processing waits for the original invoice to be paid before creating the credit note. Posting a credit note against an unpaid invoice makes Odoo consume the invoice's outstanding balance instead of refunding the customer, which leaves both documents looking settled while no money moves.
    - [IMP] A skipped refund or return can now be applied manually with its "Apply" button, for example after validating a delivery that was blocked by the return. The button is now available to all users, not only in developer mode. Skipped records are still never processed automatically.
    - [IMP] Buttons that start an action now show a confirmation message saying what happened, for example that background jobs were created or that there was nothing to do. This applies to "Export to Stores", "Create Webhooks", "Import Taxes", "Import Categories", "Import Customers" and "Import Stock Levels". Previously many of these buttons gave no feedback at all.
    - [FIX] Selecting order statuses that belong to different store connections in the bulk wizard for configuring order-status automation is now rejected with a clear message. Previously the wizard could silently apply the configuration using another store's invoice journal.
    - [FIX] Fixed the Quick Configuration wizard getting stuck on the connection step for already authorized stores. Credential fields that are hidden once access is granted no longer block the wizard as "required".
    - [FIX] "Delete Webhooks" no longer removes the webhook records in Odoo when removing them from the store fails. You can retry, or remove them in the store manually.
    - [FIX] Fixed a promotional price being exported for products that no rule of the "Sale Pricelist for Product Export" applies to. Odoo returned the product's regular price as the pricelist price, and the connector sent it as a sale price. Now a promotional price is exported only when a pricelist rule actually matches.
    - [FIX] Fixed products being matched by barcode during import when "Variant Barcode Validation" is turned off, which could link a store product to the wrong Odoo product.
    - [FIX] Fixed real-time stock export failing when the stock change was made by a user without access to all companies whose warehouses are used for the store's stock.
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.

* 2.2.1 (2026-08-17)
    - [IMP] A failed auto-workflow step is now also reported as a failed background job with the same error message shown on the "Order Automation" form, so stuck orders are visible in the Job Queue and in any job failure notifications you have configured. Retrying or skipping the step is still done from the "Order Automation" form.
    - [IMP] Retrying a failed automation step no longer leaves its earlier failed background jobs behind — once the step succeeds or is skipped, previous attempts are cancelled automatically. Steps that are not part of a status's automation no longer create background jobs at all.
    - [IMP] The background jobs of the order automation are now listed under "View Related Jobs" on the external order, alongside the import jobs.
    - [IMP] A manual "Import Orders" run no longer tries to fetch an unlimited backlog in one request: after 50 pages the rest is handed over to background jobs, preventing timeouts on large backlogs such as an initial import or a long connector downtime. Background runs are bounded too, so a store API that never signals the last page can no longer produce an endless chain of jobs.
    - [FIX] Fixed the "Automation Status" column showing "Running" for external orders whose automation had not started yet — they are now shown as "Pending". Existing orders are corrected automatically when installing this version.
    - [FIX] Fixed an error when clicking "Run Again" on the "Order Automation" form, which failed instead of restarting the automation.
    - [FIX] Fixed a remaining case where an order could be missed during a multi-page import run: an order modified in the store while the run was in progress changed position in the result set, so the order at a page boundary was never fetched. Pages are now read by a stable, immutable key, and the resume date only moves forward once the whole run has completed — an interrupted run re-reads its orders instead of skipping them.
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.

* 2.2.0 (2026-08-07)
    - [BREAKING] Order status export behavior change: the Cancelled / Paid / Shipped status exports now work on their own, without the former master "status export" toggle. A store that had one of them enabled while the master option was disabled will start sending that status after the upgrade — review each store's Automation Jobs settings after updating.
    - [NEW] Added a "Default Invoice Date" setting to the Auto-Workflow configuration (per e-commerce order status, next to "Create Invoice"), letting you choose whether invoices created by the connector use the Sales Order date ("Order Date", default — previous behavior) or the date the invoice is actually created.
    - [NEW] Added a "Consistency Wizard" on the Data Import tab (available in debug mode) to detect discrepancies between the external records stored in Odoo and the actual data in the e-commerce store. For the selected entity — products, attributes, categories, taxes, shipping and payment methods, and more — it reports which records no longer exist in the store, which are not mapped to an Odoo record, and, for products, which have a variant mismatch. Obsolete external records can be deleted right from the wizard.
    - [NEW] Added a "Refresh Stock from Store" action on the product form, allowing users to pull current stock levels from an e-commerce store for a single product on demand. The wizard asks which store to read from and which Odoo location to apply the quantities to, then applies them to the product's variants via an inventory adjustment. This replaces existing quantities in the mapped locations, so it is intended for controlled stock alignment rather than routine synchronization.
    - [NEW] Added a "Payment Method" field on external payment methods, next to "Payment Journal", allowing e-commerce payment methods to be mapped to Odoo payment methods. It is applied to all payments created by the connector; when left empty, the journal's default is used.
    - [NEW] Added detailed order import trace logs, showing which pages were fetched, how many orders each contained, and how the import resume date moved. To enable, activate the "Save Logs" checkbox on the Testing tab and add "Orders Import" to the Log Types.
    - [IMP] Reworked product → store synchronization to clearly separate linking a product from publishing it. Selecting a store on a product no longer immediately publishes or overwrites its content and images in the store. Publishing is now always an explicit action: the new "Export to Stores" button on the product, or "Link & export now" in the redesigned "Manage Store Connections" mass action, which offers per-store choices (Link only / Link & export now / Unlink) and a confirmation step before anything is sent — preventing accidental overwrites of live listings. "Auto-Export Product Updates" now does only what its name implies: it keeps already-published products up to date and never performs the first publish.
    - [IMP] Reworked "Auto-Export New Products" (per store). When enabled, newly created products are automatically linked to the store and published — but only once they satisfy that store's "Required Fields for Initial Export" (e.g. internal reference / SKU), so incomplete products are never sent. Until a product is ready it is shown as pending first export, with a banner listing what is still missing. Existing connections keep their previous setting on upgrade.
    - [IMP] Unified order fulfillment and status export so each event works on its own. "Auto-Export Shipments & Tracking" now marks orders as shipped/fulfilled in the store on all platforms when a delivery is validated in Odoo (the tracking number is optional), and the Cancelled, Paid/Invoiced and Shipped status exports each push on their own dedicated option, while "Auto-Export Manual Status Changes" now covers only status changes made by hand on an order. The Automation Jobs tab was reorganized to match: clearer option names, each setting grouped with its related option, lighter inline help, and a quick link to configure when the paid status is sent per payment method.
    - [IMP] Redesigned the auto-workflow ("Order Automation") form around a clear summary of what happened: the current state of every step, which step the automation stopped at, and the error itself shown directly on the form. A failed step no longer produces a separate failing background job with an unexplained error message — instead, the step can be retried or, when it is safe to do so, skipped right from the form, so most failures can be resolved without contacting support.
    - [IMP] Reworked the per-order-status automation configuration. The order statuses list now shows a "Will Do" column summarizing what each status triggers (individual step checkboxes are hidden by default), and the status form previews the effective sequence of steps that will actually run, taking dependencies between them into account — so it is clear upfront that, for example, enabling payment registration also requires an invoice. A new bulk wizard allows configuring the same automation steps for several order statuses at once.
    - [IMP] Cleaned up the external order form and list. A new "Automation Status" field (Done / Running / Failed / Skipped / Cancelled) replaces the previous unreliable error indicator and is shown as a colored column in the list, making it easy to spot orders whose automation needs attention. The unexplained pipeline buttons were removed from the form — automation is now managed from the "Order Automation" form itself — and the remaining fields were regrouped for readability.
    - [IMP] Improved the product catalog validation test ("Run Validation Test"). Validation now runs through the import wizard and offers a new "Run Validation in Background" option that fetches the catalog in batches via background jobs — preventing request timeouts when validating large or slow stores.
    - [IMP] Product export validation now lists all missing required fields at once, each with both its user-friendly label and technical name (e.g. "Internal Reference" (default_code)), making products easier to fix before export.
    - [IMP] Added the ability to delete a single webhook directly from the Webhooks list, instead of only removing all of them at once. The webhook is deleted both in Odoo and in the e-commerce store after confirmation; if the store's API rejects the request, the webhook is kept in Odoo and the error is shown to the user.
    - [IMP] Multiple small UI/UX improvements across connector views, including in-context guidance on the product and store-connection screens explaining what each action does.
    - [FIX] Fixed a critical issue where orders could be skipped or missed when a single import run had to fetch more than one page of orders (typically 250+ orders — after a long connector downtime, an initial import, or a bulk update in the store).
    - [FIX] Fixed an issue where order import failed when an order line referenced a product variant that could not be found in Odoo. The configured "Fallback Product" is now applied in this case as well, instead of only for lines with missing SKU or ID details.
    - [FIX] Fixed a misleading result message for the "Auto-Link" action on product mappings, which reported a successful import even when no Odoo product was actually linked. The action now returns a proper Auto-Link summary and can be run on several selected products at once.
    - [FIX] Fixed an issue where duplicating a product field definition via Odoo's standard "Duplicate" action created a broken, non-editable record. It now produces the same editable copy as the "Duplicate to Edit" button.
    - [FIX] Fixed an issue where webhooks stopped working on databases named "odoo". Since Odoo 18.0 the standard web client is served from /odoo, which conflicted with the connector's webhook URLs. Webhook endpoints have been moved to a dedicated path that cannot clash with Odoo's own routes; previously registered webhooks keep working, so no reconfiguration is needed.
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability. 

* 2.1.6 (2026-06-23)
    - [IMP] Added a "Store Mappings" smart button on product field definitions, showing how many store-specific mappings use the definition and opening them in one click.
    - [IMP] Aligned the column order in mapping lists so the external (e-commerce) record is always shown before the Odoo record, matching the rest of the mapping views.
    - [FIX] Improved contact matching during order import to prevent duplicate contacts. A previously mapped contact that has no parent company is no longer reused when the order requires a company (B2B) context, and company assignment changes are now detected correctly — avoiding wrongly reused or duplicated contacts.
    - [FIX] Fixed an issue where e-commerce payments registered in a currency different from the order currency were recorded without conversion, resulting in an incorrect payment amount. The amount is now correctly converted from the external currency into the order currency.
    - [FIX] Fixed an issue where matching existing Odoo records by name during import used the current user's language instead of the integration's store language. In multi-language setups this could fail to find existing records (attributes, categories, delivery carriers, taxes, pricelists, order sub-statuses) and create duplicates. Matching now consistently uses the integration language.
    - [FIX] Fixed an issue where a block-level export job could be linked to the wrong record — a product template ID was stored in the field meant for the e-commerce store — causing the job to reference an incorrect record.
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.

* 2.1.4 (2026-05-27)
    - [IMP] Added "Auto-Link" button for attribute values, allowing users to quickly map external attribute values to existing Odoo attribute values — particularly useful when working with custom attribute mappings.
    - [IMP] Improved VIES VAT validation handling when the service is temporarily unavailable or overloaded. The connector now automatically retries the request up to 3 times before proceeding — and if the service remains unavailable, the order is imported successfully with a note added to the contact's chatter to flag the unvalidated VAT number.
    - [FIX] Fixed an issue where product export used incorrect company context in multi-company setups. When a product was shared between multiple companies, the connector could export data (such as taxes and cost price) from the wrong company instead of the one associated with the integration, resulting in incorrect values being sent to the e-commerce store.
    - [FIX] Fixed an issue where external records created during product export were assigned the name "False" instead of the actual product name from the e-commerce store. This occurred when the connector detected an existing matching product and switched to import mode — the product name is now correctly retrieved and stored on the external record.
    - [FIX] Fixed an issue where product webhooks did not respect the product import filters configured in the integration settings (e.g. "import active products only"). Products received via webhooks are now validated against the same filters as the regular import process, preventing unwanted products from being created in Odoo.
    - [FIX] Fixed an issue where product export failed with a "Duplicate internal reference" error in multi-company setups when two companies had products with the same SKU. The connector now correctly scopes the duplicate SKU check to the integration's company, allowing products with identical SKUs across different companies to be exported without conflict.
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.

* 2.1.3 (2026-04-08)
    - [IMP] The Transaction Date imported from the e-commerce store is now used as the Payment Date when creating payments in Odoo, ensuring payment records accurately reflect the original transaction date rather than the date of import.
    - [IMP] The "Allow Multi-Company Inventory Calculation" setting has been removed. Multi-company stock calculation per location is now always enabled automatically with the correct company context applied, simplifying configuration.
    - [IMP] API credentials (access tokens, secret keys, passwords) are now masked in connector authentication wizards, preventing sensitive information from being accidentally exposed.
    - [IMP] When using the "Auto-Link" button on a product mapping, the result is now displayed in a dialog instead of silently failing or showing a raw error message.
    - [IMP] Multiple small UI/UX improvements across connector views to enhance usability and overall user experience.
    - [FIX] Fixed an issue where product variants remained archived in Odoo after the product was unarchived via webhook, causing the product to appear active while its variants were still inactive.
    - [FIX] Fixed an issue where inventory export in multi-company setups could ignore configured stock locations belonging to a different company than the one set on the store connection, causing incorrect stock quantities to be sent to the e-commerce store.
    - [FIX] Fixed a critical issue where preprocessing scripts in "Order and Delivery Attribute Import Mapping" silently failed on Odoo 19.0, returning empty values instead of the computed result. The failure was caused by an incompatible argument in the script execution engine and was not visible to the user — only a hidden warning log was generated. All attribute import mappings that use preprocessing scripts are now working correctly.
    - [FIX] Fixed an issue where custom field mappings were incorrectly marked as system fields after migrating from version 1.X.X to 2.X.X.
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.

* 2.1.2 (2026-03-20)
    - [NEW] Added detailed contact handling trace logs during order import to help diagnose how customers, delivery addresses, and invoice addresses are resolved. To enable, activate the "Save Logs" checkbox on the Testing tab and add "Customers Sync" to the Log Types. A "View Contact Trace" button on the external order form provides quick access to the saved trace for each imported order.
    - [NEW] Added support for "Create Advance Payments (Before Invoice)" — a new option in the Sales Orders tab (requires "Auto-Apply Payments from E-Commerce System" to be enabled). When active, the connector registers payments directly on the Sales Order at import time, before any invoice is created, using the OCA sale_advance_payment module. The auto-workflow payment step is fully compatible — it will skip payment creation if the advance payment already covers the invoice, or register only the remaining balance if partially covered.
    - [IMP] Added partial Spanish language translation for the connector interface (65% complete). We welcome community contributions to help translate the connector into other languages - if you'd like to help, please reach out to us at support@ventor.tech.
    - [FIX] Fixed an issue where customer matching during order import incorrectly fell back to name-based search when the configured search fields (e.g. email) had no value in the incoming order. This could cause orders without an email address to be incorrectly linked to an existing contact with the same name, leading to wrong order assignments and data privacy issues. The connector now respects the configured search fields strictly and creates a new contact instead of falling back to default matching criteria.
    - [FIX] Fixed an issue where real-time inventory synchronization was not triggered after completing a manufacturing order when "Forecasted Quantity" was selected as the Inventory Quantity Source Field, causing the produced product's stock level to remain outdated in the e-commerce store.
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.

* 2.1.1 (2026-03-01)
    - [NEW] Added "Export Inventory Now" button to the Inventory tab, allowing users to manually trigger a full inventory export for all products at any time — regardless of the Scheduled Inventory Sync setting. The export runs in batches as background jobs, the same way the scheduled action does.
    - [NEW] Added "Run Now" button on background jobs (available in debug mode), allowing jobs to be executed in real time instead of being queued. This is primarily intended to simplify debugging and issue investigation.
    - [IMP] Added pre-defined filters "Mapped to Store(s)" and "Not Mapped to any Store" on the product list, making it easier to identify which products are synchronized with your e-commerce store and which still require mapping.
    - [FIX] Fixed an issue where external records for newly created categories did not have the parent category set, causing inconsistency with imported categories where the parent was correctly assigned.
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.

* 2.1.0 (2026-02-18)
    - [IMP] Enhanced UI/UX across connector views, based on customer feedback. The Status menu is now more functional, with quick access to unmapped records, store connections, and other key areas. The connections Kanban view was also improved, including a small 7-day orders chart and overall usability refinements to make daily monitoring and navigation more efficient.
    - [IMP] Improved initial product import batching logic. When importing products in batches, the connector now processes all valid products even if some items contain errors (e.g., missing or duplicated SKU). Problematic products are automatically grouped into a separate background job with a clear error message, allowing users to fix issues and requeue only the affected records - without blocking the entire batch.
    - [IMP] Improved multi-company product synchronization logic. The connector now validates the company on products during synchronization, ensuring that only products belonging to the integration’s company (or with no company set) are used. A new "Apply Company on Product" option was also added (disabled by default). When enabled, newly created products will automatically inherit the connection’s company, helping maintain clean and consistent multi-company data separation.
    - [FIX] Resolved an issue in the auto-workflow picking validation that could cause an infinite loop when button_validate() returned a wizard instead of completing the transfer. The connector now correctly stops auto-validation in such cases, preventing repeated background job execution while preserving normal validation behavior.
    - [FIX] Improved contact handling during order import. If a previously mapped Odoo contact is archived, the connector now ignores the existing mapping and creates a new active contact instead of assigning the archived one to the Sales Order.
    - [FIX] Improved translation handling on imported Sales Orders. Order lines now consistently use the customer’s language (not the Odoo UI language), including product names and discount line descriptions (e.g., "Discount for ..."). The connector also includes safe fallbacks when customer language or translations are missing.
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.

* 2.0.0 (2026-01-23)
    - [BREAKING] This is a major release with backward-incompatible changes. Please review the `release notes <https://ecosystem.ventor.tech/faq/release-notes/>`__ before upgrading.
    - [IMP] Product field mapping engine fully refactored. The connector now supports flexible and extensible product field mappings, including custom Python-based transformation logic configurable directly from the Odoo UI.
    - [IMP] Improved handling of missing or custom order items. When an order line references a product that no longer exists or represents a custom item and a fallback product is used, the connector now preserves the original product name and SKU from the e-commerce order in the Sales Order Line description.
    - [IMP] Improved automatic cleanup of connector-generated logs. Connector logs (including webhook-related entries) are now cleaned up using a dedicated Odoo cleanup mechanism with a configurable retention period, helping reduce database noise and improve long-term performance.
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.

* 1.19.2 (2025-12-13)
    - [FIX] Fixed an issue with order status export where multiple rapid status changes could be ignored. The connector now creates a separate background job for each status update, ensuring all changes are exported in the correct sequence to the e-commerce store.

* 1.19.1 (2025-11-27)
    - [NEW] Added option to leave the Salesperson field empty on imported Sales Orders. Previously, orders were assigned to Administrator by default. This behavior now matches Odoo's website_sale flow and provides more flexibility for teams that prefer assigning Salespersons manually.
    - [IMP] The "Import Orders" setting is now preserved when Sale Integration is disabled, ensuring the selected value is restored when reactivated. Internal automation checks were also refined for more consistent behavior.
    - [FIX] Fixed an issue in the configuration validation wizard that caused validation to fail when using the Integration Queue Job module (VentorTech fork of Job Queue). The wizard now works correctly with the updated job management logic in Odoo 19.0.
    - [FIX] Order webhooks now correctly respect the "Orders Cut-off Date" setting. Orders created before the cut-off date will no longer be imported or updated when webhook events are received.
    - [FIX] Improved contact matching logic and resolved several edge-case issues that could create duplicate contacts in specific scenarios. Synchronization is now more accurate and consistent.
    - [FIX] Numerous background improvements and fixes implemented to boost overall performance, stability, and reliability.

* 1.19.0 (2025-10-27)
    - [NEW] Redesigned Import Wizard that unifies and simplifies all data import processes. Whether performing an initial setup or importing new records later, users can now follow a clear, step-by-step workflow to bring products, customers, and orders from their e-commerce store into Odoo with ease. This overhaul makes the entire import process faster, more reliable, and beginner-friendly.
    - [NEW] Added “Failed Job Notifications” checkbox on user profiles to control who receives alerts about failed jobs. Enabled by default for users with Job Queue Manager rights.
    - [IMP] Redesigned UI/UX for a smoother, more intuitive experience. Views and menus were reorganized for faster navigation, with new actions, clearer tooltips, and many small visual improvements.
    - [IMP] Improved webhook stability and data accuracy across all connectors. Fixed issues that could cause missing product details and enhanced order webhook logic to respect importable order statuses — preventing unwanted imports of orders in undesired states.
    - [IMP] Improved handling of external fulfillments and payments from e-commerce stores. These records are now applied not only during automated workflows but also when users perform actions manually — such as confirming orders or creating invoices in Odoo. This change provides greater flexibility and ensures external data stays synchronized regardless of how the workflow is triggered.
    - [IMP] Enhanced contact matching logic to prevent duplicates. The connector now uses normalized email and phone values when searching for existing Odoo contacts and addresses, significantly reducing the creation of duplicate records during synchronization.
    - [IMP] Status menu visibility is now limited to users with connector configuration access, keeping the interface clean and focused for regular users.
    - [FIX] Resolved issues with BoM quantity calculations for products using Bills of Materials. The connector now correctly computes stock levels in complex BoM scenarios, ensuring accurate quantity synchronization based on customer feedback.
    - [FIX] Updated sales dashboard analytics to exclude cancelled orders from statistics, ensuring more accurate sales and performance insights.
    - [FIX] Numerous background improvements and fixes implemented to boost overall performance, stability, and reliability.

* 1.18.2 (2025-07-23)
    - [IMP] Improved order webhook handling: the connector now checks for missing orders and triggers import if needed before processing status updates.
    - [FIX] Resolved issue where delivery notes were not added to PICK transfers in 2-step delivery operations.
    - [FIX] Resolved issue with Invoices API where credit notes and some invoices were not returned when requested by the e-commerce system.
    - [FIX] Over 30 background improvements and fixes implemented to boost overall performance, stability, and reliability.

* 1.18.1 (2025-05-27)
    - [NEW] Added advanced attribute mapping: Now it is possible to map values from external order JSON (e.g. order.store_name) to custom fields on Sales Orders and Deliveries. Includes support for optional Python transformations. Configuration is available in debug mode under Sales Orders → Order & Delivery Attribute Import Mapping.
    - [IMP] Refactored all error and warning messages to provide clearer explanations, actionable steps, and configuration guidance. Users can now troubleshoot common issues independently without needing to contact support.
    - [IMP] Improved: updated priority logic for background jobs (How the Connector Prioritizes Background Jobs).
    - [IMP] Improved consistency: all scheduled actions and webhooks are now executed under the OdooBot user.
    - [IMP] Added new Receive webhook gap (sec) setting to delay webhook event processing when needed.
    - [IMP] Added shortcut to external order on Sales Order form.
    - [FIX] Fixed: webhooks now respect product and order import filters set in the connection configuration.
    - [FIX] Fixed issue where product images could be deleted in Odoo when webhooks were active.
    - [FIX] Fixed issues with default customer configuration when customer data is missing.
    - [FIX] Fixed edge cases where customer info was incomplete or missing in imported orders.
    - [FIX] Made several small improvements to enhance overall performance and stability.

* 1.18.0 (2025-03-26)
    - [NEW] Launched a dynamic sales dashboard that displays key metrics - total sales, order trends, top products, and customer insights (new vs. returning and country stats) - in an intuitive, easy-to-understand format.
    - [NEW] Added "Ignore BoMs for Product Export" checkbox to skip export of components for products with attached Bill of Materials, useful for synchronizing products as simple items without bundles/kits.
    - [NEW] Added support for synchronizing stock levels for products with "Manufacture" BoMs based on component quantities and BOM records; can be enabled via the "Calculate Stock for 'Manufacture' BoMs" checkbox in the Inventory tab.
    - [NEW] Added support for formulas in pricelist items for both regular and sale price synchronization using Odoo pricelists, enabling export of formula-based prices to e-commerce stores.
    - [NEW] Added Getting Started wizard with introduction videos to enhance user experience.
    - [NEW] Added ability to specify default values for "Tag Group", "Account", and "Tax Scope" fields when creating new Odoo taxes via the connector.
    - [NEW] Added automatic tests for orders import and auto-workflow features in connector.
    - [IMP] Refactored image synchronization logic to use mappings, improving performance and preventing unnecessary deletion and creation of images.
    - [IMP] Improved contact creation logic by preventing duplicate child address contacts when billing and shipping addresses are identical, writing the address directly on the customer/company contact.
    - [IMP] Added button in debug mode to open product variant from the product templates view for templates with a single product variant.
    - [IMP] Improved customer matching during order creation by performing case-insensitive comparisons for name and surname fields to avoid duplicates (previously applied only for addresses).
    - [FIX] Fixed issue with images preview in product view (Odoo 18.0).
    - [FIX] Fixed issues causing standard Odoo tests to fail due to connectors.
    - [FIX] Fixed issues with real-time stock export during quantity updates using Ventor PRO application.
    - [FIX] Made several small improvements to enhance overall performance and stability.

* 1.17.2 (2024-11-18)
    - [NEW] Added a checkbox to force the application of fiscal positions to imported orders. This ensures accurate tax calculation even when order line taxes differ from product default taxes. By default, the connector will only set the correct fiscal position without recalculating taxes.
    - Added the ability to import orders with a configurable delay. This is useful when you need to wait for payment confirmation or other custom actions before importing orders into Odoo.
    - Resolved the issue where incorrect prices were set on product variants during the initial import from the e-commerce system to Odoo.
    - Made several small improvements to enhance overall performance and stability.

* 1.17.1 (2024-09-19)
    - Resolved the issue where incorrect pricelist and currency were set for imported orders.
    - Resolved the issue with the website_sale module dependency in Odoo 17.0.
    - Resolved the issue related to exporting images for templates with variants that are excluded from synchronization.
    - Improved customers import: The connector will use default billing information from the e-commerce store during the initial customer import process, if it is available.
    - Made several small improvements to enhance overall performance and stability.

* 1.17.0 (2024-08-02)
    - NEW! Added the ability to process orders from guests who haven't created an account on e-commerce store.
    - Fixed issues with orders containing fallback or removed products.
    - Resolved deprecation warnings that occurred during tests on Odoo.sh.
    - Corrected incorrect stock quantity updates when using the Internal Transfer feature in Ventor.
    - Made several small improvements to enhance overall performance and stability.

* 1.16.1 (2024-05-18)
    - NEW! Added the option to ignore VAT validation when saving customer information to Odoo (Customers → Ignore VAT validation).
    - NEW! Added the option to disable order total difference correction during order import. This prevents the addition of price difference lines when the order total doesn't match between your e-commerce store and Odoo (Sales Order → Order Total Difference Correction).
    - NEW! Added the option to disable order imports entirely from your e-commerce system to Odoo (Automation Jobs → Enable Order Import).
    - NEW! Introduced the ability to customize customer search during import. The "Search Customer Fields" setting (Testing tab) allows you to specify which fields are used to match customers. (Caution: Incorrect settings could lead to duplicate customers or mismatched orders.)
    - Fixed an issue with applying fiscal positions to imported orders.
    - Resolved a VAT validation problem for non-EU countries.
    - Corrected an error ("You cannot create recursive Partner hierarchies") that occurred in certain scenarios.
    - Improved compatibility with Odoo.sh builds by resolving warnings.
    - Other small improvements and fixes.

* 1.16.0 (2024-04-05)
    - NEW! We've improved how our connector manages customer information coming from your e-commerce system. This includes more flexible contact creation, better address handling, and various optimizations. For more details and examples, including benefits for B2B, see our FAQ.
    - NEW! For B2B customers with a manageable number of clients, we've added the ability to manually map customers between your e-commerce system and Odoo. This provides you with additional control.
    - NEW! You now have the option to designate a specific product as a placeholder for order lines with removed products or custom items, ensuring smoother order processing.
    - NEW! You now have the option to switch between different discount application methods. Choose to add discounts as separate order lines (default), or apply them directly to product lines using the 'Discount' field. This can be set from the 'Add discounts as a separate order line' setting on your integration settings.
    - NEW! We've introduced a new post-installation wizard that automatically guides you through the steps needed to ensure your Odoo setup is optimized for our connector. This will help you get up and running quickly and smoothly.
    - We've added a new feature for developers to customize how products are linked between your e-commerce system and Odoo. This allows you to use specific fields other than the default SKU or Barcode for product synchronization. Important Note: This feature is intended for developers with a technical understanding of Odoo and your e-commerce platform.
    - We've fixed an issue that was preventing product quantities from updating correctly on your e-commerce store when changes were made in the Ventor application.
    - We've resolved an issue where product internal references in Odoo were still being updated after disabling import in the mapping table.
    - We've enhanced how our connector imports categories from your e-commerce store, especially when multiple categories share the same name. This resolves previous errors and ensures more accurate category matching in Odoo.
    - We've resolved a dependency issue in Odoo 17.0 that caused a “TypeError: Model 'product.image' does not exist in registry.” error. Our connector is now fully compatible with the latest Odoo version.
    - We've resolved an issue that prevented updating already mapped products with archived or draft variants. Your product data will now synchronize smoothly from your e-commerce system.
    - We've also made several additional fixes and enhancements for a better overall experience.

* 1.15.3 (2024-01-05)
    - NEW! On odoo.sh when the backup is restored on the staging branch, disable automatic all sales integrations, disable on integrations critical functions (export of products, order statuses, product inventory) and delete webhooks.
    - Refactored logic of mapping products.
    - Improved orders processing: imported orders data will be marked as "require update" to make sure that the latest updates will be downloaded during Sales Order creation in Odoo.
    - Fixed an issue with stock synchronization for products with zero stock.
    - Fixed for order cancellation: orders cancelled in external e-commerce system will be automatically cancelled if they were imported to Odoo.
    - Other small fixes and improvements.

* 1.15.2 (2023-11-22)
    - Fixed tests (failed on Odoo.sh when MRP module isn't available).
    - Fixed issue with module upgrade (Odoo raised an exception while extracting translations due to icons in views).
    - Fixed issue with translation string when cancelling orders.
    - Other small fixes and improvements.

* 1.15.1 (2023-11-08)
    - Other small fixes and improvements.

* 1.15.0 (2023-11-05)
    - Improved logic of states auto-mapping.
    - Improved connectors' UI/UX.
    - Improved image naming logic for products with lengthy names or with special symbols in product names.
    - Fixed issue with products serialization for export to e-commerce system when 'en_US' language is inactive in Odoo.
    - Fixed export of translatable fields with empty values.
    - Improved calculation of discount on prices with includes taxes.
    - Fixed issue with export of images and stock during the first-time export.
    - Improved detection of changes in product attributes, including images, to trigger product export.
    - Added integration settings export/import wizard.
    - Fixed issue with mapping product attributes / features values.
    - Added support of discounts for delivery lines in Odoo.
    - Other small fixes and improvements.

* 1.14.1 (2023-09-29)
    - Fixed issue with auto-workflow not executing all tasks

* 1.14.0 (2023-09-19)
    - NEW! Added the ability to exclude specific products from Stock Synchronization with the use of special checkbox in the E-commerce tab on the product form. `(watch video) <https://www.youtube.com/watch?v=l9Mu3eCPBds>`__
    - Fixed issue with updating translatable fields when default ERP language different to E-Commerce System language.
    - Fixed issue with missed orders.
    - Fixed issue with exporting tracking number for pickings with product kits.
    - Added unit tests for testing field mapping logic within the integration module.
    - Other small improvements and fixes.

* 1.13.0 (2023-08-14)
    - NEW! Add setting for export prices via pricelist from Odoo to Magento 2. Configurable based on integration. `(watch video) <https://www.youtube.com/watch?v=Q9Hh1okL3bw&ab_channel=VentorTech>`__
    - NEW! Import prices via pricelist from Odoo to e-commerce system.
    - NEW! Improve automatic mapping of country states to Odoo country states.
    - Added basic automated tests for the Integration module.

* 1.12.0 (2023-07-19)
    - NEW! Allow excluding specific product attributes to synchronize from Odoo to external system. Can be configured in “Sales - Configuration - Attributes“.
    - NEW! Added setting to automatically create products on SO Import in case products doesn’t exist yet in Odoo. Configurable based on integration.
    - NEW! During initial import, the connector will generate only product variants that exist in E-Commerce Systems. For this purpose, all Attributes that are created by the connector are now created with “Creation Mode“ = Dynamic.
    - NEW! Add new behavior on empty tax “Take from the Product“. When selected, if the downloaded sales order line will not have defined taxes, it will insert on the sales order line customer tax defined on the product.
    - NEW! In case it is configured not to download the barcode field from E-Commerce System will not analyze external products for duplicated barcodes.
    - NEW! Discount for individual products is added as a separate line on Odoo Sales Order for proper financial records.
    - NEW! Allow switching on and off validation of missing barcodes on product variants. When “Validate missing barcodes for variants“ is enabled then the connector will validate that either all variants should have barcodes, or neither of the variants should have barcodes (the mix is not allowed). Available only in Debug mode on the “Product Defaults“ tab.
    - Improved logic for inventory initial import.
    - Now field with the integrations list is also tracked for changes, so changing it will trigger product export.
    - Do not send inactive product variants when exporting product to E-Commerce Systems.
    - Download orders by batches to avoid timeout of “Receive Orders” job.
    - Added to sales integration list of global fields that are monitored for changes. So when the product is updated and these fields are changed, then we also trigger the export of the product.
    - Product attributes are synchronized according to their sequence to preserve the same order as in Odoo.
    - Added basic automated tests for the Integration module.
    - Other small improvements and fixes.

* 1.11.2 (2023-04-04)
    - Fix issue with duplicated product price for products with variants on initial product import.

* 1.11.1 (2023-03-23)
    - Fix issue with impossibility to cancel sales order (in some cases) or register payment.

* 1.11.0 (2023-03-13)
    - NEW! Added “Exclude from Synchronisation” settings on the product to exclude specific products and all their variants totally from sync and all related logic (validation, auto-mapping)
    - NEW! Contacts that were created by the connector will have a special Tag with the name of the sales integration it was created from. That allows us to easier find all contacts created from specific integration
    - Copy “E-Commerce Payment Method” from Sales Order to the related Customer Invoice
    - Sales Orders with a non-valid EU VAT number will be created. But a warning message will be added in Internal Note for the created Sales Order informing the user about this problem
    - Convert weight on import/export of products in case UoM in Odoo is different from UoM in E-Commerce System (kgs vs lbs).
    - Other small fixes and improvements.

* 1.10.0 (2023-02-17)
    - NEW! Reworked product import and export mechanism to allow flexible configuration of product fields that are downloaded from external system to Odoo and that are exported from Odoo to external system.
    - NEW! Trigger products export only if fields that are marked with “Send field for updating“ are updated.
    - NEW! Now it is possible to see everything that happened to a specific Product or Sales Order in a quick way in the Jobs menu or by navigating from a specific Product or Sales Order.
    - NEW! Define the date and time from which you need to synchronize orders.
    - Improved performance of requests to e-commerce system.
    - Moved Export of images and inventory to a separate jobs to easily debug issues with it.
    - Make ZIP code non-required field for contacts during sales order creation as some countries do not require it.
    - Other small improvements and fixes.

* 1.9.2 (2023-01-24)
    - Fix Customer VAT (Registration) number import.

* 1.9.1 (2023-01-06)
    - Fix issue when en_US language is deactivated.
    - Add Sale Integration in product on Import Product From External.

* 1.9.0 (2022-12-28)
    - NEW! Add a setting to send products from Odoo on initial export in “inactive“ status, so they can be reviewed and published manually.
    - NEW! Mark Sales Order as Paid on E-Commerce System in case all related invoices are Paid.
    - NEW! Allow defining payment terms that will be used instead of the standard.
    - NEW! Trigger new products export only if product has non-empty fields mandatory for a product export.
    - NEW! Send "Paid" status to external system either after all invoices are validated or all invoices are marked as paid (depending on "Send payment status when" property on the payment method).
    - NEW! Added global config to allow sending tax included sales price.
    - NEW! Allow defining special ZERO tax that will be used in case there are no taxes defined on the imported sales order line.
    - Improve connector to allow exporting more then 10K products.
    - Added new field on the customer to have Company Name. This field is also used when displaying customer address on Odoo and on printed forms.
    - Fix for applying discounts from Shopify.
    - Fix for performing automatic workflow tasks manually in a standard way.
    - Now order date is the same in external system and in Odoo. Taking into account sales order time zone.
    - Added controller to allow retrieving PDF Invoices from Odoo with API Key by external system Order ID.
    - Fix auto-workflow action “Validate Picking“ not validating pickings in case of multi-step delivery.
    - Force sending products to the external e-commerce system is now working also if automatic products export from Odoo is disabled.
    - Fixed known vulnerabilities in handling webhooks.
    - More verbose webhooks logging.
    - Improved performing "receive orders" function (including webhooks).
    - Export tracking number in case it is added after Picking is moved to "Done" state.

* 1.8.6 (2022-12-16)
    - Fixed bug when importing with value assignment in different languages.

* 1.8.5 (2022-12-14)
    - Fixed creation of mappings during the initial product import.

* 1.8.4 (2022-11-25)
    - Fixed import or products when there are duplicate product attributes.

* 1.8.3 (2022-11-07)
    - Added compatibility with partner_firstname module from OCA.
    - Fixed import of gift line.

* 1.8.2 (2022-10-28)
    - Fixed Feature Value creation.
    - Fixed “Import External Records“ running for Product Variants from Jobs.
    - Fixed calculation of discount in Odoo if there are several taxes in sales order.

* 1.8.1 (2022-10-18)
    - Import customers functionality was not working with all queue_job module versions.

* 1.8.0 (2022-10-10)
    - NEW! Allow exporting of product quantities both in real-time and by cron. Make it configurable on the “Inventory“ tab on sales integration.
    - NEW! Allow defining which field should be synchronized when sending the stock to the e-commerce system. Allowing 3 options: “Free To Use Quantity“, “On Hand Quantity” and  “Forecasted Quantity”.
    - NEW! Implemented wizard allowing to import customers based on the last update date.
    - NEW! Implementing Gift Wrap synchronization from Prestashop to Odoo as a separate line in sales orders.
    - NEW! Added setting to allow automatic creation of Delivery Carrier and Taxes in Odoo if the existing mapping is not found (during initial import and during Sales Order Import).
    - NEW! Implemented discount handling for Magento 2 "Cart Rules" to be porperly synchronized into Odoo (coupon code will be added to description of the product line).
    - Make email non-required (as Shopify can have either email or phone).
    - When guessing the partner search by email if it exists, if no email try to add Phone to search criteria.
    - Fix issue with auto-workflow failing in some cases when SO status is changing on webhook.
    - When an order is created with an existing partner make sure to also emulate the selection of partner on the Odoo interface so needed fields from the partner will be filled in (Payment Terms, Fiscal Positions and etc.).
    - TECHNICAL! Improve the retry mechanism for importing products and executing workflow actions to workaround concurrent update errors in some cases (e.g. sales order was not auto-confirmed and remained in draft state).
    - Do not create webhooks automatically in case integration is activated. Users need to do it manually by clicking the “Create Webhooks“ button on “Webhooks“ tab inside integration.
    - Set the proper fiscal position on automatic order import according to Fiscal Position settings.
    - Improved manual mapping of product variants and product templates in case template has only 1 variant.

* 1.7.1 (2022-09-08)
    - Added possibility to specify additional field where Sales Order reference from external e-commerce system will be added (for example "Client Reference" field on SO).
    - "Product Defaults" tab on integration now visible for all integrations.
    - Improve functionality for partners creation to adapt it to Shopify needs.

* 1.7.0 (2022-09-05)
    - NEW! Major feature. Introduced auto workflow that allows based on sales order status: to validate sales order, create and validate invoice for it and register payment on created invoice. Configuration is flexible and can be done individually for every SO status.
    - NEW! Added logic to allow creating webhooks on e-commerce system for automatic tracking of the order status changes.
    - Implemented separate functionality of products mapping (trying to map with existing Odoo Product) from products import (trying to map and if not found create product in Odoo).
    - Add possibility to call "Try Map Products" from External -> Products and External -> Mappings menus.
    - During creation of sales order if mapping for product was not found trying to auto-map by reference OR barcode with existing Odoo Product before failing creation of sales order.
    - Send tracking numbers only when sales order is fully shipped (all related pickings are either "done" or "cancelled" and there are at least some delivered items).
    - Made improvements for connector to support 50 000 Products.
    - Fixing issue with synchronizing records with special symbols in their name ("%", "_" , etc.).
    - Allow to disable export of product images from Odoo to E-Commerce Systems.

* 1.6.0 (2022-07-21)
    - Added possibility to define Cancel action for the integration.
    - Added Product Features / Product Feature values related models (to be used in specific connectors).
    - Added possibility to define “Default Sales Person” on sales integration. So it will be automatically set when new received SO is created.
    - Saving external e-commerce system sales order reference to separate field “E-Commerce Order Reference“ on Sales Order.
    - Allow to select only Sales Taxes in “Mappings - Taxes” menu.
    - Try automatically map products not only by internal reference, but also by barcode (if it exists).
    - Added the ability to work both with the Manufacturing module and without it.
    - Added the ability to work both with the eCommerce module and without it.
    - Not Allow to define for 2 integrations same “Sales order prefix“.
    - If sales order prefix is used, don't generate standard SOXXX and use PREFIX/Order_name instead.
    - Added hierarchy to External Categories view for easier navigation.
    - TECHNICAL: Added possibility to easily extend module for adding custom fields.

* 1.5.5 (2022-06-16)
    - Fixed incorrect name of constraint for internal records.
    - Automatically cleanup non-existing external product and product variants records (in case not found in external system).
    - Do not fail job in case images or inventory where not exported properly during Export Template job. That helps to avoid duplicates in external system.
    - Before exporting products from Odoo to external system double check that same product already exists in external e-commerce system. If exists then map it automatically by internal reference.

* 1.5.4 (2022-06-12)
    - Group taxes and tax groups together according to the integration.
    - Link external product variants and product templates.
    - Link external product attributes to corresponding external attribute values.
    - When exporting product from Odoo to Prestashop make sure to export also External Reference.
    - Added functionality to auto-create missing integration settings (so we have flexibility to add them without migrations).

* 1.5.3 (2022-06-09)
    - Give ability define allowed sales integrations separately for every product variant.
    - Add quick filters for product variants/templates list to be able to quickly find which product belongs to which integration.
    - Add mass action on product variants/templates to change integration product is attached to.
    - Allow to define if product should be automatically attached to the specific integration on its creation with special checkbox on sales integration object.
    - Add to the integration possibility to associate all mapped products with this integration (in action "Link All Mapped Products").

* 1.5.2 (2022-06-02)
    - Added possibility to import payment transactions.
    - When creating taxes from integration, set link to the specific integration from Odoo Tax (to know from which integration tax was created).

* 1.5.1 (2022-05-16)
    - Solve issue with multi-company setup and automatic sales order download.
    - Set proper currency on Sales Order if it is different from company standard.
    - Multi-step delivery: Send tracking number ONLY for outgoing picking.

* 1.5.0 (2022-05-01)
    - Added Quick Configuration Wizard.
    - Added taxes and tax groups quick manual import.
    - Version of prestapyt library changed to 0.10.1
    - Fixed initial payment methods import.
    - Fixed import BOMs with no product variant components.
    - Fixed incorrect tax rate applied to order shipping line.
    - When importing sales order, payment method is also created if it doesn't exist.
    - When integration is deleted, also delete related Sales Order download Scheduled Action.

* 1.4.4 (2022-04-20)
    - Added filter by active countries and states in initial import.
    - Fixed order import when line has several taxes.
    - Fixed product import.

* 1.4.3 (2022-03-31)
    - Added import of payment method before creating an order if it does not exists.
    - Added integration info in Queue Job for errors with mapping.
    - Added possibility to import product categories by action “Import Categories“ in menus “External → Categories“ and “Mappings → Categories“.
    - Added button "Import Product" on unmapped products in menu “Mapping → Products“.
    - Fixed issue with export new products.
    - Fixed product and product variant mapping in initial import.
    - Fixed empty external names after export products and import orders.

* 1.4.2 (2022-03-11)
    - Sale order line description for discount and price difference is assigned from product.

* 1.4.1 (2022-03-01)
    - Fix issue with difference per cent of the total order amount.

* 1.4.0 (2022-02-17)
    - Added possibility to import product attributes and values by action “Import Products Attributes“ in menus “External → Product Attributes“ and “Mappings → Product Attributes“.
    - Added creation of Order Discount from E-Commerce System as a separate product line in a sell order.
    - Fix issue with trying to send stock to E-Commerce System for products that has disabled integration.
    - Fix bug of mapping modification for users without role Job Queue Manager.

* 1.3.5 (2021-12-31)
    - Added button "Import Stock Levels" to “Initial Import“ tab that tries to download stock levels for storable products.
    - Fixed bug of delivery line tax calculation.

* 1.3.4 (2021-12-24)
    - Added “Initial Import“ tab with two separate buttons into “Sale Integration“:
        - “Import Master Data“ - download and try to map common data.
        - “Import products“ - try to import products from E-Commerce System to Odoo (with pre-validation step).
    - Added possibility to import products by action Import Products in menu “External → Products“.
    - Import of products is run in jobs separately for each product.

* 1.3.3 (2021-11-22)
    - Downloaded sales order now is moved from file to JSON format and can be edited/viewed in menu “E-Commerce Integrations → External Orders“.

* 1.3.2 (2021-10-27)
    - Synchronize tracking only after it is added to the stock picking. Some carrier connectors.

* 1.3.1 (2021-10-18)
    - Added synchronization of partner language and partner email (to delivery and shipping address).

* 1.3 (2021-10-02)
    - Automapping of the Countries, Country States, Languages, Payment Methods.
    - Added Default Sales Team to Sales Order created via E-Commerce Integrations.
    - Added synchronization of VAT and Personal Identification Number field.
    - In case purchase is done form the company, create Company and Contact inside Odoo.

* 1.2 (2021-09-20)
    - Added possibility to define field mappings and specify if field should be updatable or not.
    - Avoid creation of duplicated products under some conditions.

* 1.1 (2021-06-28)
    - Add field for Delivery Notes on Sales Order.
    - Added configuration to define on Sales Integration which fields should be used on SO and Delivery Order for Delivery Notes.
    - Allow to specify which product should be exported to which channel.
    - If E-Commerce Product Name is not empty, send it instead of standard Product Name.

* 1.0.5 (2021-06-25)
    - Fixed a bug of creating duplicate sale orders.

* 1.0.4 (2021-06-01)
    - FIX: Prestashop should send name of the product, not display_name.

* 1.0.3 (2021-05-28)
    - Fixed warnings on Odoo.sh with empty description on new models.

* 1.0.2 (2021-04-21)
    - Added statistics widget
    - Create missing mappings on receiving of orders.
    - Requeue needed jobs when mappings are fixed.

* 1.0.1 (2021-04-13)
    - Added Check Connection.

* 1.0 (2021-03-23)
    - Initial implementation.

|
