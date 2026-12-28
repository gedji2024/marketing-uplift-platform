select arm, count(*) as customers, avg(visit) as visit_rate, avg(conversion) as conversion_rate,
       avg(spend_usd) as spend_per_customer
from {{ ref('int_hillstrom_split') }}
group by arm order by arm
