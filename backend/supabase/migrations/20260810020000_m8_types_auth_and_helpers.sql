begin;

create type public.calendar_segment_kind as enum ('REGULAR', 'OVERTIME');
create type public.calendar_exception_action as enum ('BLOCK', 'ADD_REGULAR', 'ADD_OVERTIME');
create type public.order_status as enum ('DRAFT', 'RELEASED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED');
create type public.operation_execution_status as enum (
    'PENDING', 'READY', 'IN_PROGRESS', 'COMPLETED', 'BLOCKED', 'CANCELLED'
);
create type public.schedule_algorithm as enum (
    'FCFS', 'SPT', 'EDD', 'CRITICAL_RATIO', 'MACHINE_OPTIMIZED',
    'HUMAN_CENTRIC_OPTIMIZED', 'LOCAL_REPAIR', 'FREEZE_WINDOW_REPAIR', 'FULL_RESCHEDULE'
);
create type public.schedule_status as enum (
    'CREATED', 'VALIDATING', 'SOLVING', 'OPTIMAL', 'FEASIBLE', 'INFEASIBLE',
    'TIME_LIMIT_NO_SOLUTION', 'MODEL_INVALID', 'FAILED', 'ARCHIVED'
);
create type public.objective_mode as enum ('DELIVERY', 'WORKER', 'COST', 'BALANCED', 'RECOVERY', 'CUSTOM');
create type public.disruption_type as enum (
    'MACHINE_BREAKDOWN', 'WORKER_ABSENCE', 'MATERIAL_DELAY', 'URGENT_ORDER',
    'PLANNED_MAINTENANCE', 'REWORK'
);
create type public.interruption_policy as enum (
    'KEEP_RUNNING_IF_UNAFFECTED', 'RESUME_REMAINING_AFTER_RECOVERY',
    'RESTART_FULL_OPERATION_AFTER_RECOVERY'
);
create type public.membership_invite_status as enum ('PENDING', 'ACCEPTED', 'EXPIRED', 'REVOKED');

alter table public.factories
    add column regular_labour_multiplier_bp integer not null default 10000,
    add column overtime_labour_multiplier_bp integer not null default 15000,
    add constraint factories_code_format_check check (code = upper(code) and length(code) between 1 and 32),
    add constraint factories_currency_code_check check (currency_code = upper(currency_code)),
    add constraint factories_regular_multiplier_check check (regular_labour_multiplier_bp > 0),
    add constraint factories_overtime_multiplier_check check (overtime_labour_multiplier_bp > 0);

alter table public.profiles
    add constraint profiles_email_normalized_check check (email = lower(trim(email)));

create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at := statement_timestamp();
    return new;
end;
$$;

create trigger profiles_set_updated_at
before update on public.profiles
for each row execute function public.set_updated_at();

create trigger factories_set_updated_at
before update on public.factories
for each row execute function public.set_updated_at();

create trigger factory_members_set_updated_at
before update on public.factory_members
for each row execute function public.set_updated_at();

create table public.membership_invites (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    email varchar(320) not null,
    role public.factory_role not null,
    status public.membership_invite_status not null default 'PENDING',
    invited_by_user_id uuid not null references public.profiles(id) on delete restrict,
    auth_user_id uuid null references public.profiles(id) on delete restrict,
    expires_at timestamptz not null,
    accepted_at timestamptz null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint membership_invites_email_normalized_check check (email = lower(trim(email))),
    constraint membership_invites_expiry_check check (expires_at > created_at),
    constraint membership_invites_acceptance_check check (
        (status = 'ACCEPTED' and accepted_at is not null and auth_user_id is not null)
        or (status <> 'ACCEPTED' and accepted_at is null)
    )
);

create unique index membership_invites_pending_email_uidx
    on public.membership_invites (factory_id, email)
    where status = 'PENDING';
create index membership_invites_auth_user_idx on public.membership_invites (auth_user_id);

create trigger membership_invites_set_updated_at
before update on public.membership_invites
for each row execute function public.set_updated_at();

comment on table public.membership_invites is
    'Application access invitation metadata; invite tokens and password material are prohibited.';
comment on function public.set_updated_at() is
    'Maintains mutable-row timestamps from the database clock.';

commit;
