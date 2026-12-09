# See LICENSE file for full copyright and licensing details.

from odoo import models, _


class ImportExportIntegrationWizard(models.TransientModel):
    _inherit = 'import.export.integration.wizard'

    def action_export(self):
        action = super().action_export()

        # Old apps have no refresh token: their token never expires, so the copy is not limited to one hour
        if self.integration_id.is_integration_shopify and self.integration_id.get_settings_value('refresh_token'):
            self.message = _(
                'The copy can use this Shopify connection for up to one hour: the export does not include the '
                'token that renews access. Do not authorize the same Shopify app in the copy, or this database '
                'loses access to the store.'
            )

        return action

    def _get_exported_settings(self):
        settings = super()._get_exported_settings()

        if not self.integration_id.is_integration_shopify:
            return settings

        # A copy that renews the token would make the original database lose access to the store
        return settings.filtered(lambda x: x.name != 'refresh_token')
