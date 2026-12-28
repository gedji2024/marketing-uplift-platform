-- Quarantined: only the leak ablation reads this table.
select call_id, call_seconds from {{ ref('stg_bank_calls') }} order by call_id
