-- Typed and renamed only; one row per customer.
select
    cast(row_id as integer)      as customer_id,
    cast(recency as integer)     as recency_months,
    cast(history as double)      as history_usd,
    cast(mens as integer)        as bought_mens,
    cast(womens as integer)      as bought_womens,
    lower(replace(zip_code, 'Surburban', 'Suburban')) as zip_area,  -- typo in the source file
    cast(newbie as integer)      as is_new,
    lower(channel)               as channel,
    segment                      as arm,
    cast(visit as integer)       as visit,
    cast(conversion as integer)  as conversion,
    cast(spend as double)        as spend_usd
from {{ source('raw', 'hillstrom') }}
