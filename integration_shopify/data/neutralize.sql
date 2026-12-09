-- Without its refresh token the copy works only until the access token expires: show it as not connected, so
-- that the user authorizes a separate app. Old apps without a refresh token keep their token that never expires
UPDATE  sale_integration_api_field
SET     value = 'False'
WHERE   name = 'access_granted'
        AND sia_id IN (
            SELECT  sia_id
            FROM    sale_integration_api_field
            WHERE   name = 'refresh_token'
                    AND COALESCE(value, '') != ''
        )
        AND sia_id IN (SELECT id FROM sale_integration WHERE type_api = 'shopify');

-- A copy that renews the tokens of the working store makes Shopify retire the refresh token of the original database
UPDATE  sale_integration_api_field
SET     value = ''
WHERE   name = 'refresh_token'
        AND sia_id IN (SELECT id FROM sale_integration WHERE type_api = 'shopify');
