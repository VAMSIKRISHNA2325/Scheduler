begin;

create type public.factory_role as enum ('VIEWER', 'PLANNER', 'ADMIN');

create table public.factories (
    id uuid primary key default gen_random_uuid(),
    code varchar(80) not null unique,
    name varchar(160) not null,
    timezone varchar(80) not null default 'Asia/Kolkata',
    currency_code char(3) not null default 'INR',
    default_horizon_minutes integer not null default 4320
        check (default_horizon_minutes > 0 and default_horizon_minutes <= 10080),
    default_solver_limit_seconds integer not null default 20
        check (default_solver_limit_seconds between 1 and 50),
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table public.factory_members (
    factory_id uuid not null references public.factories(id) on delete restrict,
    user_id uuid not null references public.profiles(id) on delete restrict,
    role public.factory_role not null,
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    primary key (factory_id, user_id)
);

create index factory_members_user_active_idx
    on public.factory_members (user_id, factory_id)
    where active;

comment on table public.factory_members is
    'Backend-authoritative factory authorization; roles never come from browser state.';

alter table public.factories enable row level security;
alter table public.factory_members enable row level security;

revoke all on table public.factories from anon, authenticated;
revoke all on table public.factory_members from anon, authenticated;

commit;
