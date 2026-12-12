# Dashboard query performance (Step 3)

**What was measured:** `EXPLAIN ANALYZE` of the 4 queries behind `GET /api/v1/dashboard`, before and after adding the index `ix_app_user_applied (user_id, applied_at)` (migration `8a9ebad93415`).

**Data:** one throwaway user seeded with `python -m scripts.seed --count 10000`: 10,000 applications and 16,416 status changes, spread over 180 days. The seeded user was deleted afterwards.

**Setup:** MySQL 8.4 in Docker Desktop (WSL 2) on a Windows 11 laptop. `ANALYZE TABLE` was run after each schema change so the optimizer had fresh statistics. Each case was run 3 times. Timings are MySQL's `actual time` for the top step of each plan, in milliseconds. They vary from run to run and are only comparable on this machine.

Reproduce: `python -m alembic downgrade -1`, run `python -m scripts.explain_dashboard --range 30d`, then `python -m alembic upgrade head` and run it again.

## Results (ms; each cell is run 1 / run 2 / run 3)

| Case | Q1 applied per day | Q2 interview/offer events | Q3 count per status | Q4 follow-ups due |
| --- | --- | --- | --- | --- |
| 30d, before index | 29.7 / 15.3 / 19.2 | 33.3 / 20.9 / 19.8 | 11.8 / 2.64 / 2.69 | 69.6 / 47.2 / 39.2 |
| 30d, after index | 14.8 / 6.36 / 7.77 | 15.7 / 15.3 / 21.8 | 3.33 / 5.75 / 3.41 | 37.4 / 40.7 / 43.7 |
| 90d, before index | 30.5 / 25.2 / 25.3 | 29.8 / 23.7 / 22.3 | 3.09 / 2.88 / 2.67 | 40 / 34.1 / 32.8 |
| 90d, after index | 25.9 / 35 / 25.3 | 22.1 / 26.4 / 25.6 | 2.63 / 3.35 / 3.46 | 32.2 / 41.3 / 40.8 |

Run 1 of the first case was a cold start (11.8 ms for Q3 against about 2.7 ms afterwards). Only Q1's plan changes; Q2 to Q4 differences are noise.

**Note:** after these measurements, Q3 was changed to `GROUP BY status, platform` (to add the per-platform split), so its numbers above are for the earlier status-only version. It hasn't been re-measured.

## What changed: query 1 on the default 30-day range

**Before:** MySQL used the `user_id` prefix of the unique key, read all 10,000 of the user's rows, and threw away the ones outside the range.
```
-> Table scan on <temporary>  (actual time=15.3..15.3 rows=30 loops=1)
    -> Aggregate using temporary table  (actual time=15.3..15.3 rows=30 loops=1)
        -> Filter: (applications.applied_at >= TIMESTAMP'2026-11-13 00:00:00')  (cost=242 rows=1692) (actual time=0.0727..9.56 rows=1467 loops=1)
            -> Index lookup on applications using uq_app_user_platform_job (user_id=4)  (cost=242 rows=5076) (actual time=0.0673..8.91 rows=10000 loops=1)
```

**After:** a covering range scan on the new index reads only the 1,467 rows in the range. The scan step went from about 8.9 ms to 0.33 ms.
```
-> Table scan on <temporary>  (actual time=6.36..6.36 rows=30 loops=1)
    -> Aggregate using temporary table  (actual time=6.36..6.36 rows=30 loops=1)
        -> Filter: ((applications.user_id = 4) and (applications.applied_at >= TIMESTAMP'2026-11-13 00:00:00'))  (cost=297 rows=1467) (actual time=0.0213..0.516 rows=1467 loops=1)
            -> Covering index range scan on applications using ix_app_user_applied over (user_id = 4 AND '2026-11-13 00:00:00' <= applied_at)  (cost=297 rows=1467) (actual time=0.0191..0.331 rows=1467 loops=1)
```

## What did not change

- **The 90-day range keeps the old plan even with the index.** 4,190 of the 10,000 rows (42%) fall in the range, so the optimizer judges that reading them through the secondary index isn't cheaper. That's a reasonable call, and it's why indexes help most on selective filters.
- **Queries 2 to 4 don't use this index**, so their times are run-to-run noise. Query 4 (follow-ups, about 32 to 70 ms) is now the slowest. It runs a correlated `MAX(changed_at)` per waiting application. A likely next step, not done yet: store a `status_changed_at` column on `applications` when the status changes, and index `(user_id, status, status_changed_at)`.
- **The remaining time in query 1 (about 6 to 15 ms) comes from the `EXISTS` "responded" check per row and the temporary table for `GROUP BY date(...)`.**

## All four plans after the index (30-day range, run 2)

### 1. applied + responded per day

```sql
SELECT date(applications.applied_at) AS day, count(*) AS applied, sum(CASE WHEN (EXISTS (SELECT * 
FROM status_changes 
WHERE status_changes.application_id = applications.id AND status_changes.from_status = 'applied' AND status_changes.to_status IN ('screening', 'interview', 'offer', 'rejected'))) THEN 1 ELSE 0 END) AS responded 
FROM applications 
WHERE applications.user_id = 4 AND applications.applied_at >= '2026-11-13 00:00:00' GROUP BY date(applications.applied_at)
```

```
-> Table scan on <temporary>  (actual time=6.36..6.36 rows=30 loops=1)
    -> Aggregate using temporary table  (actual time=6.36..6.36 rows=30 loops=1)
        -> Filter: ((applications.user_id = 4) and (applications.applied_at >= TIMESTAMP'2026-11-13 00:00:00'))  (cost=297 rows=1467) (actual time=0.0213..0.516 rows=1467 loops=1)
            -> Covering index range scan on applications using ix_app_user_applied over (user_id = 4 AND '2026-11-13 00:00:00' <= applied_at)  (cost=297 rows=1467) (actual time=0.0191..0.331 rows=1467 loops=1)

```

### 2. interview / offer events

```sql
SELECT coalesce(sum(CASE WHEN (status_changes.to_status = 'interview') THEN 1 ELSE 0 END), 0) AS interviews, coalesce(sum(CASE WHEN (status_changes.to_status = 'offer') THEN 1 ELSE 0 END), 0) AS offers 
FROM status_changes INNER JOIN applications ON applications.id = status_changes.application_id 
WHERE applications.user_id = 4 AND status_changes.changed_at >= '2026-11-13 00:00:00'
```

```
-> Aggregate: sum((case when (status_changes.to_status = 'offer') then 1 else 0 end)), sum((case when (status_changes.to_status = 'interview') then 1 else 0 end))  (cost=5822 rows=1) (actual time=15.3..15.3 rows=1 loops=1)
    -> Nested loop inner join  (cost=5002 rows=8192) (actual time=1.38..14.7 rows=3084 loops=1)
        -> Covering index lookup on applications using ix_app_user_status_updated (user_id=4)  (cost=496 rows=4938) (actual time=0.0478..1.65 rows=10000 loops=1)
        -> Index lookup on status_changes using ix_status_changes_app_time (application_id=applications.id), with index condition: (status_changes.changed_at >= TIMESTAMP'2026-11-13 00:00:00')  (cost=0.415 rows=1.66) (actual time=0.00111..0.00119 rows=0.308 loops=10000)

```

### 3. count per status

```sql
SELECT applications.status, count(*) AS n 
FROM applications 
WHERE applications.user_id = 4 GROUP BY applications.status
```

```
-> Group aggregate: count(0)  (cost=990 rows=99.4) (actual time=0.574..5.75 rows=8 loops=1)
    -> Covering index lookup on applications using ix_app_user_status_updated (user_id=4)  (cost=496 rows=4938) (actual time=0.0292..3.98 rows=10000 loops=1)

```

### 4. follow-ups due

```sql
SELECT anon_1.id, anon_1.company, anon_1.`role`, anon_1.status, anon_1.follow_up_on, anon_1.last_change, count(*) OVER () AS total 
FROM (SELECT applications.id AS id, applications.company AS company, applications.`role` AS `role`, applications.status AS status, applications.follow_up_on AS follow_up_on, coalesce((SELECT max(status_changes.changed_at) AS max_1 
FROM status_changes 
WHERE status_changes.application_id = applications.id), applications.created_at) AS last_change 
FROM applications 
WHERE applications.user_id = 4 AND applications.status IN ('applied', 'screening')) AS anon_1 
WHERE anon_1.follow_up_on <= '2026-12-12' OR anon_1.follow_up_on IS NULL AND anon_1.last_change <= '2026-12-05 15:25:41.513318' ORDER BY anon_1.last_change 
 LIMIT 10
```

```
-> Limit: 10 row(s)  (cost=0 rows=10) (actual time=40.7..40.7 rows=10 loops=1)
    -> Window aggregate with buffering: count(0) OVER ()   (cost=0 rows=1234) (actual time=40.7..40.7 rows=10 loops=1)
        -> Sort: anon_1.last_change  (cost=1852..1852 rows=1234) (actual time=34.3..34.8 rows=4193 loops=1)
            -> Filter: ((anon_1.follow_up_on <= DATE'2026-12-12') or ((anon_1.follow_up_on is null) and (anon_1.last_change <= TIMESTAMP'2026-12-05 15:25:41.513318')))  (cost=320..461 rows=1234) (actual time=31.2..32.6 rows=4193 loops=1)
                -> Table scan on anon_1  (cost=320..338 rows=1234) (actual time=31.2..31.9 rows=4467 loops=1)
                    -> Materialize  (cost=320..320 rows=1234) (actual time=31.2..31.2 rows=4467 loops=1)
                        -> Filter: (applications.`status` in ('applied','screening'))  (cost=196 rows=1234) (actual time=0.0728..14.8 rows=4467 loops=1)
                            -> Index lookup on applications using uq_app_user_platform_job (user_id=4)  (cost=196 rows=4938) (actual time=0.0704..12.8 rows=10000 loops=1)
                        -> Select #3 (subquery in projection; dependent)
                            -> Aggregate: max(status_changes.changed_at)  (cost=0.582 rows=1) (actual time=0.00218..0.00221 rows=1 loops=4467)
                                -> Covering index lookup on status_changes using ix_status_changes_app_time (application_id=applications.id)  (cost=0.416 rows=1.66) (actual time=0.00137..0.00169 rows=1.22 loops=4467)

```

