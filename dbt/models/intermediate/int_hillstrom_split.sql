-- Reproducible split: depends only on the customer id and a salt, not on row order or a random generator.
select *,
    case when cast('0x' || substr(md5('{{ var("salt") }}-' || customer_id), 1, 8) as bigint) % 100
              < {{ var("train_pct") }} then 'train' else 'test' end as split
from {{ ref('stg_hillstrom') }}
