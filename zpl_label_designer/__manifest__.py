# Copyright 2022 VentorTech OU
# See LICENSE file for full copyright and licensing details.

{
    'name': 'Label Designer PRO (ZPL + PDF)',
    'summary': """
        No-code Label Designer PRO (ZPL + PDF) for Odoo. Design and print labels for products,
        inventory, sales, manufacturing, and barcode operations. Supports one-to-many,
        many-to-many fields, dynamic content, and custom formats. Works with Zebra and
        other ZPL-compatible printers. Integrates with Odoo Direct Print PRO for automated printing
        without IoT Box.
        Keywords: ZPL Label Designer | Zebra Label Odoo | Thermal Label Designer |
        Odoo Print Labels | ZPL Editor Odoo | Barcode Label Print | Product Labels Odoo |
        Print from Odoo | Odoo Label Creator |Odoo Zebra Printer | ZPL Template Odoo |
        Odoo Manufacturing Labels | Inventory Labeling Odoo | No-Code Label Design |
        Dynamic ZPL Labels | Custom Labels in Odoo | Direct Print Integration | ZPL Print Odoo |
        Label Generator for Odoo | Odoo Warehouse Labels | ZPL Designer | Create Label | Stock Label |
        Lot Label | Serial Label | Odoo ZPL | Designer Label | Creating Label | Create ZPL |
        Document Label | Package Label | Packaging Label | Price Label | Label Builder |
        PDF | PDF Label | PDF Labels | PDF Label Designer | ZPL to PDF Odoo | ZPL PDF Converter |
        Convert ZPL to PDF | Odoo PDF Labels | PDF Label Generator Odoo | PDF Label Printing Odoo |
        PDF Label Download Odoo | Download Labels as PDF | Print Labels as PDF | ZPL Label PDF |
        Zebra Label PDF | Barcode Label PDF | Product Labels PDF | Inventory Labels PDF |
        Warehouse Labels PDF | Manufacturing Labels PDF | Stock Labels PDF | Lot Labels PDF |
        Serial Labels PDF | Package Labels PDF | Price Labels PDF | Document Labels PDF |
        PDF Report Labels | Export Odoo Labels to PDF | PDF Conversion Odoo | Odoo ZPL PDF |
        Create PDF Labels | PDF Label Builder | PDF Barcode Labels
    """,
    'version': '19.0.2.2.0',
    'category': 'Tools',
    "images": ["static/description/images/banner.gif"],
    'author': 'VentorTech',
    'website': 'https://go.ventor.tech/zldm-zpl-label-designer-ecosystem/',
    'support': 'support@ventor.tech',
    'license': 'OPL-1',
    'live_test_url': 'https://go.ventor.tech/zldm-demo-zpl-label-designer/',
    'price': 104.30,
    'currency': 'EUR',
    'depends': ['base', 'product', 'stock', 'product_expiry'],
    'data': [
        # Data
        'data/ir_config_parameter_data.xml',
        'data/ir_actions_server_data.xml',
        'data/label_allowed_models.xml',
        # Access rights
        'security/security.xml',
        'security/ir.model.access.csv',
        # Root menus
        'views/designer_menus.xml',
        # Views
        'views/label_designer_view.xml',
        'views/res_config_settings_views.xml',
        'wizard/product_label_layout.xml',
        'wizard/stock_lot_label_layout.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'zpl_label_designer/static/src/css/**/*',
            'zpl_label_designer/static/src/js/**/*',
            'zpl_label_designer/static/src/**/*',
        ],
    },
    'installable': True,
    'application': True,
    "cloc_exclude": [
        "**/*",
    ],
    'uninstall_hook': 'uninstall_hook',
    'post_init_hook': 'post_init_hook',
}
