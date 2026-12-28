-- A purchase implies a visit, and spend is positive exactly when there is a purchase.
select customer_id from {{ ref('stg_hillstrom') }}
where (conversion = 1 and visit = 0) or ((spend_usd > 0) <> (conversion = 1))
