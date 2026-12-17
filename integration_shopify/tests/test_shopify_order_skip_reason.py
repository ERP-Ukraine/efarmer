# See LICENSE file for full copyright and licensing details.

from unittest.mock import MagicMock, patch

from odoo.tests import tagged, TransactionCase


@tagged('post_install', '-at_install')
class TestShopifyOrderSkipReason(TransactionCase):
    """The job that fetches one order says why a skipped order was not imported."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.integration = cls.env['sale.integration'].create({
            'name': 'Skip Reason',
            'type_api': 'shopify',
        })
        Channel = cls.env['external.sale.channel']
        cls.own_channel = Channel.create({
            'integration_id': cls.integration.id,
            'external_id': '100',
            'name': 'Online Store',
        })
        cls.no_channel = Channel.create({
            'integration_id': cls.integration.id,
            'external_id': 'no_channel',
            'name': 'No Channel',
        })
        cls.other_channel = Channel.create({
            'integration_id': cls.integration.id,
            'external_id': '200',
            'name': 'Point of Sale',
        })
        Entity = cls.env['external.business.entity']
        cls.entity = Entity.create({
            'integration_id': cls.integration.id,
            'external_id': '7',
            'name': 'Main Entity',
        })
        cls.other_entity = Entity.create({
            'integration_id': cls.integration.id,
            'external_id': '8',
            'name': 'Other Entity',
        })

    def _fetch_job_result(self, data):
        order = {'id': '1001', 'data': data, 'updated_at': '2026-06-22T05:00:00Z'}
        adapter = MagicMock()
        adapter.receive_order.return_value = order
        with patch.object(type(self.integration), '_build_adapter', return_value=adapter):
            return self.integration.fetch_order_by_id_and_report('1001')

    def test_job_result_names_the_filter_that_skipped_the_order(self):
        self.integration.integration_channel_ids = self.own_channel
        result = self._fetch_job_result({'publication': {'id': 'gid://shopify/Publication/200'}})
        self.assertIn('sales channel (Point of Sale)', result)
        self.assertIn('Sales Channels setting', result)
        self.assertIn('(Online Store)', result)

        # A channel Odoo has not imported yet can only be named by its ID
        result = self._fetch_job_result({'publication': {'id': 'gid://shopify/Publication/300'}})
        self.assertIn('sales channel (300)', result)

        result = self._fetch_job_result({})
        self.assertIn('no sales channel', result)

        self.integration.integration_channel_ids = self.own_channel | self.no_channel
        self.integration.integration_business_entity_ids = self.entity
        result = self._fetch_job_result({'merchantBusinessEntity': {'id': 'gid://shopify/BusinessEntity/8'}})
        self.assertIn('business entity (Other Entity)', result)
        self.assertIn('Merchant Business Entities setting', result)
        self.assertIn('(Main Entity)', result)

        result = self._fetch_job_result({})
        self.assertIn('no business entity', result)
        self.assertNotIn('None', result)

    def test_order_filter_log_is_in_english_for_any_user_language(self):
        self.env['res.lang']._activate_lang('fr_FR')
        languages = []

        def verify(integration, order_data):
            languages.append(integration.env.lang)
            return False, 'skipped'

        with patch.object(type(self.integration), '_verify_order_filters', verify):
            self.integration.with_context(lang='fr_FR')._filter_orders_shopify([{'id': '1001', 'data': {}}])

        self.assertEqual(languages, ['en_US'])
