begin;

create or replace function public.protect_schedule_run()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    if new.id <> old.id
        or new.factory_id <> old.factory_id
        or new.created_by_user_id <> old.created_by_user_id
        or new.source_schedule_run_id is distinct from old.source_schedule_run_id
        or new.algorithm <> old.algorithm
        or new.objective_mode <> old.objective_mode
        or new.planning_start_at <> old.planning_start_at
        or new.horizon_minutes <> old.horizon_minutes
        or new.schema_version <> old.schema_version
        or new.algorithm_version <> old.algorithm_version
        or new.objective_version <> old.objective_version
        or new.input_hash <> old.input_hash
        or new.problem_snapshot <> old.problem_snapshot
        or new.parameters <> old.parameters
        or new.objective_weights <> old.objective_weights
        or new.random_seed <> old.random_seed
        or new.search_workers <> old.search_workers
        or new.created_at <> old.created_at
    then
        raise exception 'schedule run provenance is immutable' using errcode = '23514';
    end if;
    if old.status in (
        'OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'TIME_LIMIT_NO_SOLUTION',
        'MODEL_INVALID', 'FAILED', 'ARCHIVED'
    ) and new.status <> old.status and new.status <> 'ARCHIVED' then
        raise exception 'completed schedule status is immutable' using errcode = '23514';
    end if;
    return new;
end;
$$;

create trigger schedule_runs_protect_provenance
before update on public.schedule_runs
for each row execute function public.protect_schedule_run();

create or replace function public.protect_schedule_artifact()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
    run_id uuid;
    run_status public.schedule_status;
begin
    run_id := case when tg_op = 'DELETE' then old.schedule_run_id else new.schedule_run_id end;
    select status into run_status from public.schedule_runs where id = run_id;
    if run_status in (
        'OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'TIME_LIMIT_NO_SOLUTION',
        'MODEL_INVALID', 'FAILED', 'ARCHIVED'
    ) then
        raise exception 'completed schedule artifacts are immutable' using errcode = '23514';
    end if;
    return case when tg_op = 'DELETE' then old else new end;
end;
$$;

create trigger scheduled_operations_protect_completed_run
before insert or update or delete on public.scheduled_operations
for each row execute function public.protect_schedule_artifact();
create trigger schedule_metrics_protect_completed_run
before insert or update or delete on public.schedule_metrics
for each row execute function public.protect_schedule_artifact();

create or replace function public.protect_audit_log()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    raise exception 'audit logs are append-only' using errcode = '23514';
end;
$$;

create trigger audit_logs_append_only
before update or delete on public.audit_logs
for each row execute function public.protect_audit_log();

create or replace function public.publish_schedule_run(p_factory_id uuid, p_schedule_run_id uuid)
returns void
language plpgsql
set search_path = ''
as $$
declare
    selected_status public.schedule_status;
begin
    perform 1 from public.factories where id = p_factory_id for update;
    select status into selected_status
    from public.schedule_runs
    where id = p_schedule_run_id and factory_id = p_factory_id
    for update;
    if selected_status is null or selected_status not in ('OPTIMAL', 'FEASIBLE') then
        raise exception 'schedule is not publishable' using errcode = '23514';
    end if;
    update public.schedule_runs
    set is_published = false
    where factory_id = p_factory_id and is_published and id <> p_schedule_run_id;
    update public.schedule_runs
    set is_published = true
    where factory_id = p_factory_id and id = p_schedule_run_id;
end;
$$;

create or replace function public.accept_membership_invite(p_invite_id uuid, p_auth_user_id uuid)
returns void
language plpgsql
set search_path = ''
as $$
declare
    invite public.membership_invites%rowtype;
    profile_email text;
begin
    select * into invite
    from public.membership_invites
    where id = p_invite_id and status = 'PENDING' and expires_at > statement_timestamp()
    for update;
    select email into profile_email from public.profiles where id = p_auth_user_id and active;
    if invite.id is null or profile_email is null or invite.email <> profile_email then
        raise exception 'invitation unavailable' using errcode = 'P0001';
    end if;
    insert into public.factory_members (factory_id, user_id, role, active)
    values (invite.factory_id, p_auth_user_id, invite.role, true)
    on conflict (factory_id, user_id) do update
    set role = excluded.role, active = true, updated_at = statement_timestamp();
    update public.membership_invites
    set status = 'ACCEPTED', auth_user_id = p_auth_user_id,
        accepted_at = statement_timestamp(), updated_at = statement_timestamp()
    where id = p_invite_id;
end;
$$;

alter table public.profiles enable row level security;
alter table public.factories enable row level security;
alter table public.factory_members enable row level security;
alter table public.membership_invites enable row level security;
alter table public.skills enable row level security;
alter table public.resource_calendars enable row level security;
alter table public.calendar_exceptions enable row level security;
alter table public.machines enable row level security;
alter table public.workers enable row level security;
alter table public.worker_skills enable row level security;
alter table public.products enable row level security;
alter table public.product_operations enable row level security;
alter table public.operation_machine_options enable row level security;
alter table public.operation_skill_requirements enable row level security;
alter table public.orders enable row level security;
alter table public.order_operations enable row level security;
alter table public.schedule_runs enable row level security;
alter table public.scheduled_operations enable row level security;
alter table public.schedule_metrics enable row level security;
alter table public.disruptions enable row level security;
alter table public.simulation_runs enable row level security;
alter table public.audit_logs enable row level security;

revoke all privileges on all tables in schema public from anon, authenticated;
alter default privileges for role postgres in schema public
    revoke all privileges on tables from anon, authenticated;

revoke all on function public.handle_new_auth_user() from public, anon, authenticated;
revoke all on function public.set_updated_at() from public, anon, authenticated;
revoke all on function public.protect_released_order_snapshot() from public, anon, authenticated;
revoke all on function public.protect_order_operation_snapshot() from public, anon, authenticated;
revoke all on function public.protect_schedule_run() from public, anon, authenticated;
revoke all on function public.protect_schedule_artifact() from public, anon, authenticated;
revoke all on function public.protect_audit_log() from public, anon, authenticated;
revoke all on function public.publish_schedule_run(uuid, uuid) from public, anon, authenticated;
revoke all on function public.accept_membership_invite(uuid, uuid) from public, anon, authenticated;

comment on function public.publish_schedule_run(uuid, uuid) is
    'Atomically maintains at most one current published feasible schedule per factory.';
comment on function public.accept_membership_invite(uuid, uuid) is
    'Trusted backend invitation acceptance; verifies active profile email and never receives a token.';

commit;
