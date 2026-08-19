begin;

create table public.skills (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    code varchar(32) not null,
    name varchar(120) not null,
    description text null,
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint skills_code_format_check check (code = upper(code) and length(code) > 0),
    unique (factory_id, code),
    unique (id, factory_id)
);

create table public.resource_calendars (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    name varchar(120) not null,
    timezone varchar(64) not null,
    weekly_pattern jsonb not null,
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint resource_calendars_pattern_object_check check (jsonb_typeof(weekly_pattern) = 'object'),
    unique (factory_id, name),
    unique (id, factory_id)
);

create table public.calendar_exceptions (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    calendar_id uuid not null,
    action public.calendar_exception_action not null,
    start_at timestamptz not null,
    end_at timestamptz not null,
    reason_code varchar(64) null,
    note text null,
    created_at timestamptz not null default now(),
    constraint calendar_exceptions_interval_check check (end_at > start_at),
    constraint calendar_exceptions_calendar_fk foreign key (calendar_id, factory_id)
        references public.resource_calendars(id, factory_id) on delete restrict
);

create table public.machines (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    machine_code varchar(32) not null,
    name varchar(120) not null,
    machine_type varchar(80) not null,
    calendar_id uuid not null,
    hourly_cost_paise integer not null default 0,
    default_setup_minutes integer not null default 0,
    active boolean not null default true,
    notes text null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint machines_code_format_check check (
        machine_code = upper(machine_code) and length(machine_code) > 0
    ),
    constraint machines_hourly_cost_check check (hourly_cost_paise >= 0),
    constraint machines_setup_check check (default_setup_minutes >= 0),
    constraint machines_calendar_fk foreign key (calendar_id, factory_id)
        references public.resource_calendars(id, factory_id) on delete restrict,
    unique (factory_id, machine_code),
    unique (id, factory_id)
);

create table public.workers (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    worker_code varchar(32) not null,
    display_name varchar(120) not null,
    calendar_id uuid not null,
    regular_capacity_minutes_per_day integer not null,
    max_overtime_minutes_per_day integer not null default 0,
    hourly_cost_paise integer not null default 0,
    risk_exposure_limit_per_day integer not null,
    active boolean not null default true,
    notes text null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint workers_code_format_check check (
        worker_code = upper(worker_code) and length(worker_code) > 0
    ),
    constraint workers_regular_capacity_check check (regular_capacity_minutes_per_day > 0),
    constraint workers_overtime_check check (max_overtime_minutes_per_day >= 0),
    constraint workers_hourly_cost_check check (hourly_cost_paise >= 0),
    constraint workers_risk_limit_check check (risk_exposure_limit_per_day > 0),
    constraint workers_calendar_fk foreign key (calendar_id, factory_id)
        references public.resource_calendars(id, factory_id) on delete restrict,
    unique (factory_id, worker_code),
    unique (id, factory_id)
);

create table public.worker_skills (
    factory_id uuid not null references public.factories(id) on delete restrict,
    worker_id uuid not null,
    skill_id uuid not null,
    level smallint not null,
    certified_until date null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint worker_skills_level_check check (level between 1 and 5),
    constraint worker_skills_worker_fk foreign key (worker_id, factory_id)
        references public.workers(id, factory_id) on delete restrict,
    constraint worker_skills_skill_fk foreign key (skill_id, factory_id)
        references public.skills(id, factory_id) on delete restrict,
    primary key (worker_id, skill_id)
);

create index skills_factory_active_idx on public.skills (factory_id, active, code);
create index resource_calendars_factory_active_idx
    on public.resource_calendars (factory_id, active, name);
create index calendar_exceptions_calendar_start_idx
    on public.calendar_exceptions (factory_id, calendar_id, start_at);
create index machines_factory_active_idx on public.machines (factory_id, active, machine_code);
create index workers_factory_active_idx on public.workers (factory_id, active, worker_code);
create index worker_skills_factory_skill_idx on public.worker_skills (factory_id, skill_id);

create trigger skills_set_updated_at before update on public.skills
for each row execute function public.set_updated_at();
create trigger resource_calendars_set_updated_at before update on public.resource_calendars
for each row execute function public.set_updated_at();
create trigger machines_set_updated_at before update on public.machines
for each row execute function public.set_updated_at();
create trigger workers_set_updated_at before update on public.workers
for each row execute function public.set_updated_at();
create trigger worker_skills_set_updated_at before update on public.worker_skills
for each row execute function public.set_updated_at();

comment on column public.resource_calendars.weekly_pattern is
    'Application-validated local-time weekly segments; midnight-spanning shifts are pre-split.';
comment on column public.workers.risk_exposure_limit_per_day is
    'Scheduling exposure index threshold, not a medical measurement.';

commit;
