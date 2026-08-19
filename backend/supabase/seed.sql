-- Deterministic credential-free demonstration data aligned with docs/09.
-- Login-capable Auth users and memberships are created only by scripts/seed_demo.py.

insert into public.factories (
    id, code, name, timezone, currency_code, default_horizon_minutes,
    default_solver_limit_seconds, regular_labour_multiplier_bp,
    overtime_labour_multiplier_bp, active
)
values (
    md5('demo-factory')::uuid, 'DEMO-JOBSHOP',
    'Human-Centric Scheduling Demonstration Plant', 'Asia/Kolkata', 'INR',
    4320, 20, 10000, 15000, true
)
on conflict (id) do update
set name = excluded.name,
    timezone = excluded.timezone,
    currency_code = excluded.currency_code,
    default_horizon_minutes = excluded.default_horizon_minutes,
    default_solver_limit_seconds = excluded.default_solver_limit_seconds,
    regular_labour_multiplier_bp = excluded.regular_labour_multiplier_bp,
    overtime_labour_multiplier_bp = excluded.overtime_labour_multiplier_bp,
    active = true;

with calendar_rows(id_key, name) as (
    values
        ('demo-calendar-machine', 'Standard machine calendar'),
        ('demo-calendar-mill', 'MILL-01 calendar with maintenance'),
        ('demo-calendar-worker', 'Worker day and overtime calendar')
), standard_pattern as (
    select '{
      "monday":[{"start":"08:00","end":"13:00","kind":"REGULAR"},{"start":"14:00","end":"17:00","kind":"REGULAR"},{"start":"17:00","end":"19:00","kind":"OVERTIME"}],
      "tuesday":[{"start":"08:00","end":"13:00","kind":"REGULAR"},{"start":"14:00","end":"17:00","kind":"REGULAR"},{"start":"17:00","end":"19:00","kind":"OVERTIME"}],
      "wednesday":[{"start":"08:00","end":"13:00","kind":"REGULAR"},{"start":"14:00","end":"17:00","kind":"REGULAR"},{"start":"17:00","end":"19:00","kind":"OVERTIME"}],
      "thursday":[{"start":"08:00","end":"13:00","kind":"REGULAR"},{"start":"14:00","end":"17:00","kind":"REGULAR"},{"start":"17:00","end":"19:00","kind":"OVERTIME"}],
      "friday":[{"start":"08:00","end":"13:00","kind":"REGULAR"},{"start":"14:00","end":"17:00","kind":"REGULAR"},{"start":"17:00","end":"19:00","kind":"OVERTIME"}],
      "saturday":[{"start":"08:00","end":"13:00","kind":"REGULAR"}],
      "sunday":[]
    }'::jsonb as pattern
)
insert into public.resource_calendars (
    id, factory_id, name, timezone, weekly_pattern, active
)
select md5(id_key)::uuid, md5('demo-factory')::uuid, name, 'Asia/Kolkata', pattern, true
from calendar_rows cross join standard_pattern
on conflict (id) do update
set name = excluded.name,
    timezone = excluded.timezone,
    weekly_pattern = excluded.weekly_pattern,
    active = true;

insert into public.calendar_exceptions (
    id, factory_id, calendar_id, action, start_at, end_at, reason_code, note
)
values (
    md5('demo-maintenance-exception')::uuid,
    md5('demo-factory')::uuid,
    md5('demo-calendar-mill')::uuid,
    'BLOCK',
    '2026-08-14T06:30:00Z',
    '2026-08-14T08:30:00Z',
    'PLANNED_MAINTENANCE',
    'MILL-01 deterministic second-day maintenance scenario'
)
on conflict (id) do nothing;

with skill_catalog(item, code, name) as (
    values
        (1, 'CUTTING', 'Cutting operation'),
        (2, 'LATHE', 'Lathe operation'),
        (3, 'MILLING', 'Milling operation'),
        (4, 'DRILLING', 'Drilling operation'),
        (5, 'INSPECTION', 'Quality inspection'),
        (6, 'MATERIAL', 'Material handling')
)
insert into public.skills (id, factory_id, code, name, description, active)
select md5('demo-skill-' || item)::uuid, md5('demo-factory')::uuid,
       code, name, 'Deterministic demonstration scheduling capability', true
from skill_catalog
on conflict (id) do update set name = excluded.name, description = excluded.description, active = true;

with machine_catalog(item, code, name, machine_type, hourly_cost_paise, calendar_key) as (
    values
        (1, 'CUT-01', 'Band Saw 1', 'CUTTING', 45000, 'demo-calendar-machine'),
        (2, 'LATHE-01', 'CNC Lathe 1', 'LATHE', 75000, 'demo-calendar-machine'),
        (3, 'LATHE-02', 'Conventional Lathe 2', 'LATHE', 60000, 'demo-calendar-machine'),
        (4, 'MILL-01', 'Milling Centre 1', 'MILLING', 90000, 'demo-calendar-mill'),
        (5, 'DRILL-01', 'Drill Press 1', 'DRILLING', 40000, 'demo-calendar-machine'),
        (6, 'QC-01', 'Inspection Station 1', 'INSPECTION', 30000, 'demo-calendar-machine')
)
insert into public.machines (
    id, factory_id, machine_code, name, machine_type, calendar_id,
    hourly_cost_paise, default_setup_minutes, active
)
select md5('demo-machine-' || item)::uuid, md5('demo-factory')::uuid,
       code, name, machine_type, md5(calendar_key)::uuid, hourly_cost_paise, 0, true
from machine_catalog
on conflict (id) do update
set machine_code = excluded.machine_code,
    name = excluded.name,
    machine_type = excluded.machine_type,
    calendar_id = excluded.calendar_id,
    hourly_cost_paise = excluded.hourly_cost_paise,
    default_setup_minutes = excluded.default_setup_minutes,
    active = true;

with worker_catalog(item, overtime_minutes, hourly_cost_paise, risk_limit) as (
    values
        (1,120,21000,1260),(2,120,26000,1260),(3,120,24000,1260),(4,90,28000,1200),
        (5,120,22000,1260),(6,120,25000,1260),(7,60,27000,1050),(8,120,21000,1260),
        (9,120,22000,1260),(10,90,23000,1150)
)
insert into public.workers (
    id, factory_id, worker_code, display_name, calendar_id,
    regular_capacity_minutes_per_day, max_overtime_minutes_per_day,
    hourly_cost_paise, risk_exposure_limit_per_day, active
)
select md5('demo-worker-' || item)::uuid, md5('demo-factory')::uuid,
       'W-' || lpad(item::text, 2, '0'), 'Worker ' || lpad(item::text, 2, '0'),
       md5('demo-calendar-worker')::uuid, 420, overtime_minutes,
       hourly_cost_paise, risk_limit, true
from worker_catalog
on conflict (id) do update
set worker_code = excluded.worker_code,
    display_name = excluded.display_name,
    calendar_id = excluded.calendar_id,
    regular_capacity_minutes_per_day = excluded.regular_capacity_minutes_per_day,
    max_overtime_minutes_per_day = excluded.max_overtime_minutes_per_day,
    hourly_cost_paise = excluded.hourly_cost_paise,
    risk_exposure_limit_per_day = excluded.risk_exposure_limit_per_day,
    active = true;

with worker_skill_catalog(worker_no, skill_no, level) as (
    values
        (1,1,4),(1,6,3),
        (2,2,5),(2,5,2),
        (3,2,4),(3,4,3),
        (4,3,5),
        (5,4,4),(5,1,2),
        (6,2,3),(6,3,3),
        (7,5,5),
        (8,6,4),(8,5,2),
        (9,4,3),(9,6,2),
        (10,5,3),(10,6,3)
)
insert into public.worker_skills (factory_id, worker_id, skill_id, level, certified_until)
select md5('demo-factory')::uuid,
       md5('demo-worker-' || worker_no)::uuid,
       md5('demo-skill-' || skill_no)::uuid,
       level, date '2028-12-31'
from worker_skill_catalog
on conflict (worker_id, skill_id) do update
set level = excluded.level, certified_until = excluded.certified_until;

with product_catalog(item, code, name, family) as (
    values
        (1,'P-100','Stepped Shaft','SHAFT'),
        (2,'P-200','Flanged Bush','BUSH'),
        (3,'P-300','Mounting Plate','PLATE'),
        (4,'P-400','Coupling Hub','COUPLING'),
        (5,'P-500','Precision Pin','PIN')
)
insert into public.products (
    id, factory_id, product_code, name, family_code, route_version, active
)
select md5('demo-product-' || item)::uuid, md5('demo-factory')::uuid,
       code, name, family, 1, true
from product_catalog
on conflict (id) do update
set product_code = excluded.product_code, name = excluded.name,
    family_code = excluded.family_code, active = true;

with route_catalog(product_no, sequence_no, operation_code, operation_name, risk_score) as (
    values
        (1,1,'CUT','Raw cutting',2),(1,2,'TURN','Turning',3),(1,3,'DRILL','Drilling',3),(1,4,'INSPECT','Inspection',1),
        (2,1,'CUT','Raw cutting',2),(2,2,'TURN','Turning',3),(2,3,'MILL','Milling',4),(2,4,'DRILL','Drilling',3),(2,5,'INSPECT','Inspection',1),
        (3,1,'CUT','Raw cutting',2),(3,2,'MILL','Milling',4),(3,3,'DRILL','Drilling',3),(3,4,'INSPECT','Inspection',1),
        (4,1,'CUT','Raw cutting',2),(4,2,'TURN','Turning',3),(4,3,'MILL','Milling',4),(4,4,'DRILL','Drilling',3),(4,5,'INSPECT','Inspection',1),
        (5,1,'CUT','Raw cutting',2),(5,2,'TURN','Turning',3),(5,3,'MILL','Milling',4),(5,4,'INSPECT','Inspection',1)
)
insert into public.product_operations (
    id, factory_id, product_id, sequence_no, operation_code, name, ergonomic_risk_score
)
select md5('demo-product-operation-' || product_no || '-' || sequence_no)::uuid,
       md5('demo-factory')::uuid, md5('demo-product-' || product_no)::uuid,
       sequence_no, operation_code, operation_name, risk_score
from route_catalog
on conflict (id) do update
set operation_code = excluded.operation_code,
    name = excluded.name,
    ergonomic_risk_score = excluded.ergonomic_risk_score;

with route_catalog(product_no, sequence_no, operation_code) as (
    values
        (1,1,'CUT'),(1,2,'TURN'),(1,3,'DRILL'),(1,4,'INSPECT'),
        (2,1,'CUT'),(2,2,'TURN'),(2,3,'MILL'),(2,4,'DRILL'),(2,5,'INSPECT'),
        (3,1,'CUT'),(3,2,'MILL'),(3,3,'DRILL'),(3,4,'INSPECT'),
        (4,1,'CUT'),(4,2,'TURN'),(4,3,'MILL'),(4,4,'DRILL'),(4,5,'INSPECT'),
        (5,1,'CUT'),(5,2,'TURN'),(5,3,'MILL'),(5,4,'INSPECT')
), machine_option_catalog(operation_code, option_no, machine_no, setup_minutes, run_minutes) as (
    values
        ('CUT',1,1,8,2),
        ('TURN',1,2,12,5),('TURN',2,3,10,6),
        ('MILL',1,4,12,3),
        ('DRILL',1,5,6,2),
        ('INSPECT',1,6,3,1)
)
insert into public.operation_machine_options (
    id, factory_id, product_operation_id, machine_id, setup_minutes,
    run_minutes_per_unit, active
)
select md5('demo-machine-option-' || route.product_no || '-' || route.sequence_no || '-' || option.option_no)::uuid,
       md5('demo-factory')::uuid,
       md5('demo-product-operation-' || route.product_no || '-' || route.sequence_no)::uuid,
       md5('demo-machine-' || option.machine_no)::uuid,
       case when route.product_no = 1 and route.operation_code = 'CUT'
            then 10 else option.setup_minutes end,
       case when route.product_no = 1 and route.operation_code = 'CUT'
            then 4 else option.run_minutes end,
       true
from route_catalog route
join machine_option_catalog option using (operation_code)
on conflict (id) do update
set machine_id = excluded.machine_id, setup_minutes = excluded.setup_minutes,
    run_minutes_per_unit = excluded.run_minutes_per_unit, active = true;

with route_catalog(product_no, sequence_no, operation_code) as (
    values
        (1,1,'CUT'),(1,2,'TURN'),(1,3,'DRILL'),(1,4,'INSPECT'),
        (2,1,'CUT'),(2,2,'TURN'),(2,3,'MILL'),(2,4,'DRILL'),(2,5,'INSPECT'),
        (3,1,'CUT'),(3,2,'MILL'),(3,3,'DRILL'),(3,4,'INSPECT'),
        (4,1,'CUT'),(4,2,'TURN'),(4,3,'MILL'),(4,4,'DRILL'),(4,5,'INSPECT'),
        (5,1,'CUT'),(5,2,'TURN'),(5,3,'MILL'),(5,4,'INSPECT')
), skill_map(operation_code, skill_no, minimum_level) as (
    values ('CUT',1,2),('TURN',2,3),('MILL',3,3),('DRILL',4,2),('INSPECT',5,2)
)
insert into public.operation_skill_requirements (
    factory_id, product_operation_id, skill_id, minimum_level
)
select md5('demo-factory')::uuid,
       md5('demo-product-operation-' || route.product_no || '-' || route.sequence_no)::uuid,
       md5('demo-skill-' || skill_map.skill_no)::uuid,
       skill_map.minimum_level
from route_catalog route join skill_map using (operation_code)
on conflict (product_operation_id, skill_id) do update set minimum_level = excluded.minimum_level;

with generated_orders as (
    select
        item,
        1 + ((item - 1) % 5) as product_no,
        5 + ((item * 7) % 21) as quantity,
        case when item <= 9 then 'TIGHT' when item <= 24 then 'MEDIUM' else 'LOOSE' end as due_class,
        case when item <= 15 then 0 else 1440 end + ((item - 1) % 5) * 30 as release_minute,
        case when item <= 9 then 1200 when item <= 24 then 2600 else 4100 end as due_minute
    from generate_series(1, 30) item
), routing_documents as (
    select generated_orders.*,
        jsonb_build_object(
            'schemaVersion','1.0',
            'productCode',(select product_code from public.products where id = md5('demo-product-' || product_no)::uuid),
            'productName',(select name from public.products where id = md5('demo-product-' || product_no)::uuid),
            'routeVersion',1,
            'operations',(
                select jsonb_agg(
                    jsonb_build_object(
                        'sequenceNo',operation.sequence_no,
                        'operationCode',operation.operation_code,
                        'name',operation.name,
                        'riskScore',operation.ergonomic_risk_score,
                        'machineOptions',(
                            select jsonb_agg(jsonb_build_object(
                                'machineId',option.machine_id,'machineCode',machine.machine_code,
                                'setupMinutes',option.setup_minutes,
                                'runMinutesPerUnit',option.run_minutes_per_unit
                            ) order by machine.machine_code)
                            from public.operation_machine_options option
                            join public.machines machine on machine.id = option.machine_id
                            where option.product_operation_id = operation.id and option.active
                        ),
                        'skillRequirements',(
                            select jsonb_agg(jsonb_build_object(
                                'skillId',requirement.skill_id,'skillCode',skill.code,
                                'minimumLevel',requirement.minimum_level
                            ) order by skill.code)
                            from public.operation_skill_requirements requirement
                            join public.skills skill on skill.id = requirement.skill_id
                            where requirement.product_operation_id = operation.id
                        )
                    ) order by operation.sequence_no
                ) from public.product_operations operation
                where operation.product_id = md5('demo-product-' || product_no)::uuid
            )
        ) as routing_snapshot
    from generated_orders
)
insert into public.orders (
    id, factory_id, order_code, product_id, quantity, release_at,
    material_ready_at, due_at, priority, late_penalty_paise_per_minute,
    status, routing_version_snapshot, routing_snapshot, notes
)
select md5('demo-order-' || item)::uuid, md5('demo-factory')::uuid,
       'ORD-' || lpad(item::text,3,'0'), md5('demo-product-' || product_no)::uuid,
       quantity,
       '2026-08-12T02:30:00Z'::timestamptz + release_minute * interval '1 minute',
       '2026-08-12T02:30:00Z'::timestamptz + (release_minute + ((item - 1) % 4) * 20) * interval '1 minute',
       '2026-08-12T02:30:00Z'::timestamptz + due_minute * interval '1 minute',
       case when item in (1,7,13,19,25) then 5 else 1 + ((item - 1) % 4) end,
       100 + (case when item in (1,7,13,19,25) then 5 else 1 + ((item - 1) % 4) end) * 50,
       'RELEASED',1,routing_snapshot,due_class
from routing_documents
on conflict (id) do nothing;

insert into public.order_operations (
    id, factory_id, order_id, sequence_no, operation_code, operation_name,
    ergonomic_risk_score, machine_options_snapshot, skill_requirements_snapshot,
    execution_status
)
select md5('demo-order-operation-' || order_no || '-' || operation.sequence_no)::uuid,
       md5('demo-factory')::uuid, md5('demo-order-' || order_no)::uuid,
       operation.sequence_no, operation.operation_code, operation.name,
       operation.ergonomic_risk_score,
       (select jsonb_agg(jsonb_build_object(
            'machineId',option.machine_id,'machineCode',machine.machine_code,
            'setupMinutes',option.setup_minutes,'runMinutesPerUnit',option.run_minutes_per_unit
        ) order by machine.machine_code)
        from public.operation_machine_options option
        join public.machines machine on machine.id = option.machine_id
        where option.product_operation_id = operation.id and option.active),
       (select jsonb_agg(jsonb_build_object(
            'skillId',requirement.skill_id,'skillCode',skill.code,
            'minimumLevel',requirement.minimum_level
        ) order by skill.code)
        from public.operation_skill_requirements requirement
        join public.skills skill on skill.id = requirement.skill_id
        where requirement.product_operation_id = operation.id),
       'PENDING'
from generate_series(1,30) order_no
join public.product_operations operation
  on operation.product_id = md5('demo-product-' || (1 + ((order_no - 1) % 5)))::uuid
on conflict (id) do nothing;

-- Expected deterministic business counts after any number of seed replays:
-- 1 factory, 3 calendars, 1 MILL-01 exception, 6 machines, 10 workers, 6 skills,
-- 18 worker-skill rows, 5 products, 22 routing operations, 30 released orders,
-- 132 order operations, 9 tight/15 medium/6 loose due classes, and quantities 5..25.
