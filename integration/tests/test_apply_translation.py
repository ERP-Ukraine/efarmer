# See LICENSE file for full copyright and licensing details.

from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from .config.integration_init import OdooIntegrationInit, load_xml


NL_CODE = 'nl'
NL_CODE_FULL = 'nl_NL'
EN_CODE = 'en'
EN_CODE_FULL = 'en_US'
DE_CODE = 'de'
DE_CODE_FULL = 'de_DE'
IT_CODE = 'it'
IT_CODE_FULL = 'it_IT'
PL_CODE = 'pl'
PL_CODE_FULL = 'pl_PL'


@tagged('post_install', '-at_install', 'test_integration_core')
class TestTranslations(OdooIntegrationInit):

    @classmethod
    def setUpClass(cls):
        super(TestTranslations, cls).setUpClass()

        # Load base integration XML data first (needed for refs)
        load_xml(
            cls.env,
            module='integration',
            path_file='tests/data',
            filename='init_sale_integration.xml',
        )

        cls.lang_en = cls.env.ref('base.lang_en')
        cls.lang_nl = cls.env.ref('base.lang_nl')
        cls.lang_de = cls.env.ref('base.lang_de')
        cls.lang_it = cls.env.ref('base.lang_it')
        cls.lang_pl = cls.env.ref('base.lang_pl')

        lang_ids = [
            cls.lang_en.id,
            cls.lang_nl.id,
            cls.lang_de.id,
            cls.lang_it.id,
            cls.lang_pl.id,
        ]
        wizard_vals = dict(lang_ids=[(6, 0, lang_ids)])
        wizard = cls.env['base.language.install'].create(wizard_vals)
        wizard.lang_install()

        assert cls.lang_en.active is True
        assert cls.lang_en.code == EN_CODE_FULL
        assert cls.lang_en.iso_code == EN_CODE

        assert cls.lang_nl.active is True
        assert cls.lang_nl.code == NL_CODE_FULL
        assert cls.lang_nl.iso_code == NL_CODE

        assert cls.lang_de.active is True
        assert cls.lang_de.code == DE_CODE_FULL
        assert cls.lang_de.iso_code == DE_CODE

        assert cls.lang_it.active is True
        assert cls.lang_it.code == IT_CODE_FULL
        assert cls.lang_it.iso_code == IT_CODE

        assert cls.lang_pl.active is True
        assert cls.lang_pl.code == PL_CODE_FULL
        assert cls.lang_pl.iso_code == PL_CODE

        cls.translation_vals = {
            'name': 'Test Translation Product updated',
            'website_short_description': {
                'language': {
                    cls.lang_en.id: 'Description-X EN',
                    cls.lang_nl.id: 'Description-X NL'
                }
            }
        }

        # Access integration via env.ref since it's set up in parent's setUp (instance method)
        integration_no_api_1 = cls.env.ref('integration.integration_no_api_1')
        integration_no_api_1.integration_lang_id = cls.lang_en.id

    def test_context_language_no_matter(self):
        tmp_user = self.env['res.users'].create({
            'name': 'TempUser',
            'login': 'temp_user',
            'email': 'temp_user@mail.com',
            'password': 'password',
            'lang': NL_CODE_FULL,
            'company_id': self.company_id_1.id,
            'company_ids': self.company_id_1.ids,
            'group_ids': [(6, 0, [
                self.env.ref('sales_team.group_sale_manager').id,
                self.env.ref('stock.group_stock_manager').id,
                self.env.ref('account.group_account_manager').id,
            ])],
        })

        # Context has default EN language
        integration = self.integration_no_api_1

        # The tmp_user has NL language
        self.assertEqual(tmp_user.name, 'TempUser')
        self.assertEqual(tmp_user.lang, NL_CODE_FULL)

        # The integration_user has DE language
        self.integration_user.lang = DE_CODE_FULL
        self.assertEqual(self.integration_user.lang, DE_CODE_FULL)

        def _get_default_lang_patch(*args, **kw):
            return PL_CODE_FULL

        # The e-commerce shop has PL language
        self.patch(type(integration), 'get_shop_lang_code', _get_default_lang_patch)

        # Tests for the `get_integration_lang_code` method

        # 1. Change lang in context --> no matter
        code = integration.get_integration_lang_code()
        self.assertEqual(code, EN_CODE_FULL)

        code = integration.with_context(lang=IT_CODE_FULL).get_integration_lang_code()
        self.assertEqual(code, EN_CODE_FULL)

        # 2. Change lang for environment user --> no matter
        code = integration.with_context({}) \
            .with_user(self.integration_user.id).get_integration_lang_code()
        self.assertEqual(code, EN_CODE_FULL)

        code = integration.with_context({}).with_user(tmp_user.id).get_integration_lang_code()
        self.assertEqual(code, EN_CODE_FULL)

        # 3. Get code from e-commerce shop --> no matter
        self.integration_user.lang = False
        self.assertEqual(self.integration_user.lang, False)

        code = integration.with_context({}) \
            .with_user(self.integration_user.id).get_integration_lang_code()
        self.assertEqual(code, EN_CODE_FULL)

        tmp_user.lang = False
        self.assertEqual(tmp_user.lang, False)

        code = integration.with_context({}).with_user(tmp_user.id).get_integration_lang_code()
        self.assertEqual(code, EN_CODE_FULL)

    def test_apply_translation_external_lang_not_eq_erp_language(self):
        integration = self.integration_no_api_1

        # 1. Prepare product
        vals = dict(
            name='Test Translation Product',
            default_code='test-translation-product',
            integration_ids=[(6, 0, integration.ids)],
            website_short_description='Default Description EN',
        )
        template = integration.env['product.template'] \
            .with_user(self.integration_administrator).create(vals)

        self.assertEqual(template.default_code, 'test-translation-product')
        self.assertEqual(template.integration_ids, integration)

        # 2. Patch objects

        def _from_external_patch(*args, **kw):
            return self.lang_nl

        def _get_adapter_lang_code_patch(*args, **kw):
            return NL_CODE

        def _get_default_lang_patch(*args, **kw):
            return NL_CODE_FULL

        res_lang = template.env['res.lang']
        self.patch(type(res_lang), 'from_external', _from_external_patch)

        self.patch(type(integration), 'get_adapter_lang_code', _get_adapter_lang_code_patch)
        self.patch(type(integration), 'get_shop_lang_code', _get_default_lang_patch)

        self.assertTrue(
            integration.get_adapter_lang_code() == NL_CODE
        )
        self.assertTrue(
            integration.get_shop_lang_code() == NL_CODE_FULL
        )
        self.assertTrue(
            res_lang.from_external(integration, NL_CODE) == self.lang_nl
        )

        # 3. Tests
        self.assertEqual(
            template.with_context(lang=EN_CODE_FULL).website_short_description,
            'Default Description EN',
        )
        self.assertEqual(
            template.with_context(lang=EN_CODE_FULL).name,
            'Test Translation Product',
        )
        self.assertEqual(
            template.with_context(lang=NL_CODE_FULL).website_short_description,
            'Default Description EN',
        )
        self.assertEqual(
            template.with_context(lang=NL_CODE_FULL).name,
            'Test Translation Product',
        )

        External = template.env['integration.external.mixin']

        template_updated = External.create_or_update_with_translations(
            integration.id,
            template.with_context(skip_product_export=True),
            self.translation_vals,
        )

        self.assertEqual(
            str(template_updated.with_context(lang=NL_CODE_FULL).website_short_description),
            'Description-X NL',
        )
        self.assertEqual(
            template.with_context(lang=NL_CODE_FULL).name,
            'Test Translation Product updated',
        )
        self.assertEqual(
            str(template_updated.with_context(lang=EN_CODE_FULL).website_short_description),
            'Description-X EN',
        )
        self.assertEqual(
            template.with_context(lang=EN_CODE_FULL).name,
            'Test Translation Product updated',
        )

    def test_apply_translation_external_lang_eq_erp_language(self):
        integration = self.integration_no_api_1

        # 1. Prepare product
        vals = dict(
            name='Test Translation Product',
            default_code='test-translation-product',
            integration_ids=[(6, 0, integration.ids)],
            website_short_description='Default Description EN',
        )
        template = integration.env['product.template'] \
            .with_user(self.integration_administrator).create(vals)

        self.assertEqual(template.default_code, 'test-translation-product')
        self.assertEqual(template.integration_ids, integration)

        # 2. Patch objects

        def _from_external_patch(*args, **kw):
            return self.lang_en

        def _get_adapter_lang_code_patch(*args, **kw):
            return EN_CODE

        def _get_default_lang_patch(*args, **kw):
            return EN_CODE_FULL

        res_lang = template.env['res.lang']
        self.patch(type(res_lang), 'from_external', _from_external_patch)

        self.patch(type(integration), 'get_adapter_lang_code', _get_adapter_lang_code_patch)
        self.patch(type(integration), 'get_shop_lang_code', _get_default_lang_patch)

        self.assertTrue(
            integration.get_adapter_lang_code() == EN_CODE
        )
        self.assertTrue(
            integration.get_shop_lang_code() == EN_CODE_FULL
        )
        self.assertTrue(
            res_lang.from_external(integration, EN_CODE) == self.lang_en
        )

        # 3. Tests
        self.assertEqual(
            template.with_context(lang=EN_CODE_FULL).website_short_description,
            'Default Description EN',
        )
        self.assertEqual(
            template.with_context(lang=EN_CODE_FULL).name,
            'Test Translation Product',
        )
        self.assertEqual(
            template.with_context(lang=NL_CODE_FULL).website_short_description,
            'Default Description EN',
        )
        self.assertEqual(
            template.with_context(lang=NL_CODE_FULL).name,
            'Test Translation Product',
        )

        External = template.env['integration.external.mixin']

        template_updated = External.create_or_update_with_translations(
            integration.id,
            template.with_context(skip_product_export=True),
            self.translation_vals,
        )

        self.assertEqual(
            str(template_updated.with_context(lang=NL_CODE_FULL).website_short_description),
            'Description-X NL',
        )
        self.assertEqual(
            template.with_context(lang=NL_CODE_FULL).name,
            'Test Translation Product updated',
        )
        self.assertEqual(
            str(template_updated.with_context(lang=EN_CODE_FULL).website_short_description),
            'Description-X EN',
        )
        self.assertEqual(
            template.with_context(lang=EN_CODE_FULL).name,
            'Test Translation Product updated',
        )

    def test_get_integration_lang_context(self):
        """`get_integration_lang_context` must never raise.

        It binds the integration language for name matching when one is configured, and falls
        back to an empty context (the current language) when it is not - the exact situation hit
        during the Quick Configuration wizard, before the language step is reached, where
        `get_integration_lang_code` raises "Integration language is not defined" instead.
        """
        integration = self.integration_no_api_1

        # 1. Language configured -> bind it for name matching.
        integration.integration_lang_id = self.lang_en.id
        self.assertEqual(
            integration.get_integration_lang_context(),
            {'lang': EN_CODE_FULL},
        )

        # 2. Language not configured (fresh store, before the wizard language step) ->
        #    fall back to the current context language instead of raising.
        integration.integration_lang_id = False
        self.assertEqual(integration.get_integration_lang_context(), {})

        # The hard accessor still raises in the same state - this is what used to crash the wizard.
        with self.assertRaises(UserError):
            integration.get_integration_lang_code()

    def test_export_sends_only_own_translations_when_the_connector_asks(self):
        integration = self.integration_no_api_1
        LangMapping = self.env['integration.res.lang.mapping']
        LangMapping.search([('integration_id', '=', integration.id)]).unlink()
        for code, language in (
            ('en', self.lang_en), ('pl', self.lang_pl), ('de', self.lang_de), ('it', self.lang_it), ('xx', False),
        ):
            LangMapping.create({
                'integration_id': integration.id,
                'language_id': language and language.id,
                'external_language_id': self.env['integration.res.lang.external'].create({
                    'name': code,
                    'integration_id': integration.id,
                    'code': code,
                }).id,
            })

        template = self.env['product.template'].create({
            'name': 'T-Shirt',
            'default_code': 'TS',
            'website_description': '<p>Soft cotton</p>',
        })
        template.with_context(lang=PL_CODE_FULL).name = 'Koszulka'
        template.with_context(lang=IT_CODE_FULL).name = 'T-Shirt'  # a real translation, equal to the English text
        template.flush_recordset()
        # Odoo keeps a translation that waits for a review under the code with `_`
        self.env.cr.execute(
            """UPDATE product_template SET name = name || '{"_de_DE": "T-Shirt?"}' WHERE id = %s""", (template.id,),
        )
        self.env.invalidate_all()

        def _export(record, field_name, main_lang='en'):
            with patch.object(type(integration), 'get_adapter_lang_code', return_value=main_lang):
                return integration.build_external_language_translations(record, field_name)['language']

        # PrestaShop and others: a value for every store language
        every_language = {'en': 'T-Shirt', 'pl': 'Koszulka', 'de': 'T-Shirt', 'it': 'T-Shirt', 'xx': 'T-Shirt'}
        self.assertEqual(_export(template, 'name'), every_language)

        own_only = {'en': 'T-Shirt', 'pl': 'Koszulka', 'it': 'T-Shirt'}
        with patch.object(type(integration), '_send_own_translations_only', return_value=True):
            self.assertEqual(_export(template, 'name'), own_only)
            # The name of a variant is stored on its template
            self.assertEqual(_export(template.product_variant_id, 'name'), own_only)
            # The store language always has a value
            self.assertEqual(_export(template, 'name', main_lang='de'), {**own_only, 'de': 'T-Shirt'})
            # One value for all languages
            self.assertEqual(_export(template, 'default_code'), dict.fromkeys(('en', 'pl', 'de', 'it'), 'TS'))

            # An emptied translation would wipe the text in the store
            template.with_context(lang=PL_CODE_FULL).name = ''
            self.assertNotIn('pl', _export(template, 'name'))
            template.with_context(lang=PL_CODE_FULL).website_description = '<p><br></p>'
            self.assertNotIn('pl', _export(template, 'website_description'))

    def test_convert_external_translations_skips_unmapped_language(self):
        """A store language without an Odoo language must not overwrite the text of the mapped one."""
        integration = self.integration_no_api_1
        LangMapping = self.env['integration.res.lang.mapping']
        spanish = self.env['integration.res.lang.external'].create({
            'name': 'Spanish',
            'integration_id': integration.id,
            'code': '2',
            'external_reference': 'es_es',
        })
        LangMapping.create({'integration_id': integration.id, 'external_language_id': spanish.id})
        value = {'language': [
            {'attrs': {'id': '1'}, 'value': 'T-Shirt'},
            {'attrs': {'id': '2'}, 'value': 'Camiseta'},
        ]}

        result = LangMapping.convert_external_translations(integration.id, value)
        self.assertEqual(result, {'language': {self.env.ref('base.lang_en_GB').id: 'T-Shirt'}})

        # No language mapped at all (a store whose language is not active in Odoo): the store text is kept
        LangMapping.search([('integration_id', '=', integration.id)]).language_id = False
        result = LangMapping.convert_external_translations(integration.id, value)
        self.assertEqual(set(result['language']), {False})
