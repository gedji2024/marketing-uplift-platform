select
    customer_id, split, arm,
    recency_months,
    ln(history_usd)                          as log_history,
    bought_mens, bought_womens, is_new,
    cast(zip_area = 'suburban' as integer)   as zip_suburban,
    cast(zip_area = 'urban' as integer)      as zip_urban,
    cast(channel = 'phone' as integer)       as channel_phone,
    cast(channel = 'web' as integer)         as channel_web,
    visit, conversion, spend_usd,
    -- raw attributes, replayed as events by the streaming test
    history_usd, zip_area, channel
from {{ ref('int_hillstrom_split') }}
order by customer_id
