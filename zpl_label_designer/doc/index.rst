===================
 ZPL Label Designer
===================


On-premise installation
=======================

1. Our ZPL Label Designer is need to be installed as server wide module. Below is quick summary of what you need to add or modify in your odoo.conf file:

| ``server_wide_modules = base,web,zpl_label_designer``

2. Restart your Odoo server.

odoo.sh installation
====================

.. important::
    Please, try to install and use the module without these instructions. In most cases it will work without any additional steps.

1. For odoo.sh you need to login in your account. There will be multiple options like History, Mails, Shell, Editor. Click on the Shell tab.

.. image:: images/docs-1.png
   :align: center
   :class: w-100
   :alt: Click on Shell button

2. Then you will get a shell access of Odoo.sh. Now you need to add the module in the server wide modules. For that you need to open the odoo.conf file:

3. In order to get your config file you can go through the below path:

| ``/home/odoo/.config/odoo/odoo.conf``

4. Add or change the following line:

| ``server_wide_modules = base,web,zpl_label_designer``

|

.. image:: images/docs-2.png
   :align: center
   :class: w-100
   :alt: Add of modify server_wide_modules

5. Now you need to restart the server. Run the following command in the shell:

| ``odoosh-restart``

Feedback
========

- If you have any feedback, please contact us at support@ventor.tech.
- Don't forget to share your experience! :)

Change Log
==========

|

* 2.2.0 (2026-12-02)
    - [NEW] Templates: start a label from a ready-made template, choosing your printer's resolution, the label name and an Odoo connection to a version the template supports; the templates customers create the most labels from come first.
    - [NEW] Print images from Odoo fields with Photo/Graphics modes and right-angle rotation; requires Odoo 17 or later and the latest Label Designer PRO module.
    - [NEW] A GS1-128 barcode's data can be put together in a dialog: choose what the barcode holds, such as the GTIN, the lot and the expiry date, and the field each one comes from.
    - [NEW] A text, rectangle or line can print only when a field has a value, so an empty field leaves no caption, frame or gap on the label.
    - [NEW] GS1-128 barcodes can follow GS1's rules: the GTIN gets its leading zeros, dates print as YYMMDD, an identifier whose field is empty is left out, and scanners can tell where a lot or serial number ends.
    - [NEW] Barcodes can be EAN-13, EAN-8, UPC-A, ITF-14, GS1-128, Code 39 or Code 128 with long numbers printed narrower, with the readable text below, above or hidden.
    - [NEW] Field values can be formatted without a formula: numbers with set decimal places and separators, dates in several styles including YYMMDD for GS1 barcodes, uppercase or shortened text.
    - [NEW] A text can show the print date, the day the label is printed, in the time zone of the user who prints.
    - [NEW] Text in the Condensed font can be narrow or wide: narrow fits a long name on a small label, wide makes a bold price or number.
    - [NEW] Text can print inverted: white where it crosses a black shape and black elsewhere, for white text on black bars and badges.
    - [IMP] Create a new Odoo connection when creating or duplicating a label, without leaving the form.
    - [IMP] Rectangles can have rounded corners, from slightly rounded to half circles at the ends, for badges and soft frames.
    - [IMP] Barcodes, QR codes and Data Matrix codes are drawn as codes on the label in the editor, at about the size they print, instead of as the field's name.
    - [IMP] A notice asks to update the Odoo module when a connection runs a version without the latest security fix: it names each connection with the version to install and opens the connection to paste the new API key.
    - [FIX] Making the font of a text larger no longer cuts the printed text off at the bottom: its frame grows with the font.
    - [FIX] A label that was already deleted in Odoo can now be deleted in the designer too.
    - [FIX] Fixed formulas with double quotes, such as doc.name or "x", failing when the label is published.

* 2.1.0 (2026-11-09)
    - [BREAKING] ACTION REQUIRED: After the upgrade, copy the new key from "API key for the integration with Label Designer PRO" in the settings into "API key" of your connection in the designer: the upgrade replaces the key, and the designer can't connect until it has the new one. Do not use "Connect to Designer" for this: it creates a new connection. Printing is not affected.
    - [BREAKING] Changed formulas to only read and format values of the record and its related records: a formula that does more can be refused when the label is saved. Labels saved earlier keep printing.
    - [NEW] Added product attributes to product labels: use doc._get_attribute('Size') in a formula to print the value of an attribute, in any installed language. Formulas need "Enable Formulas" in the settings.
    - [NEW] Added alignment of Code 128 barcodes: "Alignment" of a barcode in the designer now places it at the left, center or right of its field.
    - [FIX] Fixed a security issue: we recommend updating as soon as possible.
    - [FIX] Fixed formulas that use time, such as time.strftime('%Y'), failing in the label preview of the designer.
    - [FIX] Fixed labels with an apostrophe in the name failing to download when "Report Name" is empty.
    - [FIX] Other improvements and fixes implemented to boost overall performance, stability, and reliability.
    - [NOTE] Run "Publish" from the "Action" menu once on published labels with an apostrophe in the name, so that the fix reaches them.
    - [NOTE] Barcodes that already have "Center" or "Right" alignment set start following it after the label is published again.

* 2.0.0 (2026-06-02)
    - [NEW] Added support for Python formulas, enabling advanced formatting, data transformations, calculations, and date formatting directly within labels.
    - [NEW] Introduced ZPL Label Designer + PDF Converter for generating PDF versions of ZPL labels.
    - [NEW] Added one-click connection setup between Odoo and the Designer server, automatically filling in all required settings.
    - [NEW] Added the ability to configure default labels in the "Print Labels" wizard, including both standard Odoo labels and labels created with ZPL Label Designer (via Odoo Direct Print PRO + ZPL Label Designer PRO module).
    - [IMP] Rebuilt the designer interface with a modern, mobile-friendly user experience.
    - [IMP] Added visual label previews in the labels list, making it easier to identify and select the correct label.
    - [IMP] Improved the label deletion workflow.
    - [IMP] Refactored API key validation logic to further reduce the risk of sensitive data exposure.
    - [FIX] Added support for using computed fields in ZPL Label Designer (Odoo 19.0 only).
    - [FIX] Improved overall performance, stability, and reliability.

* 1.3.5 (2026-03-02)
    - [IMP] Improved compatibility with Odoo 19 and integration with Direct Print.
    - [FIX] Fixed minor internal issues to improve overall reliability.

* 1.3.4 (2026-01-28)
    - [NEW] Added support for Data Matrix barcodes.
    - [NEW] Allowed regular users (not only managers) to print ZPL labels.
    - [IMP] Moved the ZPL Label Designer setting to the company level.
    - [IMP] Improved image rendering quality and image compatibility on labels.

* 1.3.3 (2025-04-18)
    - [NEW] Added possibility to print ZPL labels for Workorder (Print Labels button).
    - [NEW] Added a "Duplicate label" button in the designer.
    - [NEW] Added support for Report Rules to define the default printer for "Print Labels".
    - [IMP] Reworked allowed-models storage with automatic data migration.
    - [IMP] Added a quality check for label mapping.
    - [FIX] Fixed minor issues.

* 1.3.2 (2024-04-12)
    - [NEW] Added support of printing custom ZPL labels for product lots in "Print Labels" wizard on transfers.
    - [FIX] Fixed printing of label lines with lots.

* 1.3.1 (2024-03-20)
    - [NEW] Allowed nested labels to be stacked vertically.
    - [NEW] Added ReCAPTCHA to registration, password-restore and resend-confirmation.
    - [IMP] Show the technical field name in the "Add Nested Label" dialog.
    - [FIX] Fixed issue with selection of custom ZPL Labels in "Print Labels" wizard on transfers.
    - [FIX] Fixed issue with missing fields in label preview.

* 1.3.0 (2023-04-16)
    - [NEW] Added support for many2many and one2many fields.
    - [FIX] Fixed publishing of labels containing images, special symbols and centered text.

* 1.2.0 (2023-02-23)
    - [NEW] Moved designer to a separate UI: labels.ventor.tech.
    - [NEW] Migrated to a new framework (Konva.js).
    - [NEW] Added support for different encodings.
    - [NEW] Added possibility to change barcode and QR code size.
    - [NEW] Added possibility to change font size.
    - [FIX] Fixed some small issues that were affecting the user experience.

* 1.1.0 (2022-12-06)
    - [NEW] Added possibility to render lines.
    - [NEW] Added possibility to select models to be used while creating labels (in module Settings).
    - [NEW] Added possibility to select nested fields to add to the label.
    - [NEW] Added snap feature to simplify the positioning of elements.
    - [NEW] Added grid feature (can be enabled/disabled with special checkbox).
    - [FIX] Fixed issue with duplicating labels.
    - [FIX] Fixed odoo.sh warnings while installing the module.
    - [FIX] Fixed issue with rotation of barcodes.
    - [FIX] Fixed issue with compatibility with Direct Print for Odoo 15.0.

* 1.0.0 (2022-09-05)
    - [NEW] Initial version of module.

|
