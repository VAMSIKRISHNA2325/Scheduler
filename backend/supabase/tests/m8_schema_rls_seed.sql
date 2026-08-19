begin;

select plan(34);

select is(
    (select count(*)::integer from information_schema.tables
     where table_schema = 'public'
       and table_name = any(array[
           'profiles','factories','factory_members','membership_invites','skills',
           'resource_calendars','calendar_exceptions','machines','workers','worker_skills',
           'products','product_operations','operation_machine_options',
           'operation_skill_requirements','orders','order_operations','schedule_runs',
           'scheduled_operations','schedule_metrics','disruptions','simulation_runs','audit_logs',
           'idempotency_records','import_previews'
       ])),
    24,
    'all 24 canonical application tables exist'
);
select is(
    (select count(*)::integer from pg_class c join pg_namespace n on n.oid = c.relnamespace
     where n.nspname = 'public' and c.relrowsecurity
       and c.relname = any(array[
           'profiles','factories','factory_members','membership_invites','skills',
           'resource_calendars','calendar_exceptions','machines','workers','worker_skills',
           'products','product_operations','operation_machine_options',
           'operation_skill_requirements','orders','order_operations','schedule_runs',
           'scheduled_operations','schedule_metrics','disruptions','simulation_runs','audit_logs',
           'idempotency_records','import_previews'
       ])),
    24,
    'RLS is enabled on every application table'
);
select is(
    (select count(*)::integer from information_schema.role_table_grants
     where table_schema = 'public' and grantee = 'anon'
       and privilege_type in ('SELECT','INSERT','UPDATE','DELETE')),
    0,
    'anon has no operational table privileges'
);
select is(
    (select count(*)::integer from information_schema.role_table_grants
     where table_schema = 'public' and grantee = 'authenticated'
       and privilege_type in ('SELECT','INSERT','UPDATE','DELETE')),
    0,
    'authenticated has no operational table privileges'
);
select is(
    (select count(*)::integer from information_schema.columns
     where table_schema = 'public'
       and column_name ~ '(password|refresh_token|access_token|secret_key|invite_token)'),
    0,
    'public schema has no credential-shaped columns'
);

select is((select count(*)::integer from public.factories where code = 'DEMO-JOBSHOP'), 1,
    'seed has one demo factory');
select is((select count(*)::integer from public.resource_calendars), 3,
    'seed has standard, MILL-01, and worker calendars including overtime');
select is((select count(*)::integer from public.machines), 6, 'seed has six machines');
select is((select count(*)::integer from public.workers), 10, 'seed has ten workers');
select is((select count(*)::integer from public.skills), 6, 'seed has six skills');
select is((select count(*)::integer from public.worker_skills), 18,
    'demo workers have the documented varied deterministic skill set');
select is((select count(*)::integer from public.products), 5, 'seed has five products');
select is((select count(*)::integer from public.product_operations), 22,
    'five products have the documented three-to-six-step routes');
select is((select count(*)::integer from public.operation_machine_options), 26,
    'lathe operations provide alternatives and other operations have a valid machine');
select is((select count(*)::integer from public.operation_skill_requirements), 22,
    'every route operation has one skill requirement');
select is((select count(*)::integer from public.orders), 30, 'seed has thirty orders');
select is((select count(*)::integer from public.order_operations), 132,
    'released orders contain 132 immutable operation snapshots');
select is(
    (select jsonb_object_agg(notes, class_count)
     from (select notes, count(*)::integer as class_count from public.orders group by notes) classes),
    '{"LOOSE":6,"MEDIUM":15,"TIGHT":9}'::jsonb,
    'orders have the documented 30/50/20 tightness mix'
);

select throws_ok(
    $$update public.orders set quantity = quantity + 1 where order_code = 'ORD-001'$$,
    '23514',
    'released order routing snapshot is immutable',
    'released order quantity/routing snapshot cannot be mutated'
);
select throws_ok(
    $$update public.order_operations set operation_name = 'Changed' where id = md5('demo-order-operation-1-1')::uuid$$,
    '23514',
    'order operation routing snapshot is immutable',
    'instantiated operation snapshot cannot be mutated'
);

create temporary table m8_snapshot_before as
select routing_snapshot from public.orders where order_code = 'ORD-001';
update public.products set name = 'Edited master name' where product_code = 'P-001';
select is(
    (select routing_snapshot from public.orders where order_code = 'ORD-001'),
    (select routing_snapshot from m8_snapshot_before),
    'master product edits do not change released routing snapshots'
);

select has_index(
    'public', 'membership_invites', 'membership_invites_pending_email_uidx',
    'pending membership invitations have partial uniqueness'
);
select has_index(
    'public', 'schedule_runs', 'schedule_runs_one_published_factory_uidx',
    'only one schedule can be current/published per factory'
);
select has_function(
    'public', 'accept_membership_invite', array['uuid', 'uuid'],
    'trusted invitation acceptance function exists'
);
select has_function(
    'public', 'publish_schedule_run', array['uuid', 'uuid'],
    'transactional schedule publication function exists'
);
select is(
    (select count(*)::integer from pg_policies where schemaname = 'public'),
    0,
    'no browser data policies bypass the FastAPI-only operational boundary'
);
select is(
    (select min(quantity)::text || ':' || max(quantity)::text || ':'
            || count(*) filter (where status = 'RELEASED')::text from public.orders),
    '5:19:30',
    'all orders are released and deterministic quantities stay within 5 to 25'
);
select is(
    (select count(*)::integer from public.order_operations
     where jsonb_array_length(machine_options_snapshot) < 1),
    0,
    'every order operation snapshot has a machine alternative'
);
select is(
    (select count(*)::integer
     from public.order_operations operation
     where not exists (
         select 1
         from jsonb_array_elements(operation.skill_requirements_snapshot) requirement
         join public.worker_skills worker_skill
           on worker_skill.skill_id = (requirement ->> 'skillId')::uuid
          and worker_skill.level >= (requirement ->> 'minimumLevel')::integer
     )),
    0,
    'every order operation has at least one qualified worker candidate'
);
select is(
    (select count(*)::integer from (
        select factory_id, order_code from public.orders group by factory_id, order_code having count(*) > 1
    ) duplicates),
    0,
    'factory-scoped order codes remain unique'
);

select has_table('public', 'idempotency_records',
    'server-side idempotency records exist');
select has_table('public', 'import_previews',
    'single-use import previews exist');
select has_index('public', 'idempotency_records', 'idempotency_records_expiry_idx',
    'idempotency expiry cleanup is indexed');
select has_index('public', 'import_previews', 'import_previews_factory_expiry_idx',
    'unconsumed factory import previews are indexed');

select * from finish();
rollback;
