-- The publisher states May 2008 - Nov 2010; checks the inferred years.
select * from (select min(call_period) lo, max(call_period) hi from {{ ref('int_bank_calendar') }})
where lo <> 200805 or hi <> 201011
