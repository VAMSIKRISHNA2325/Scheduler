begin;

create table public.idempotency_records (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    user_id uuid not null references public.profiles(id) on delete restrict,
    endpoint varchar(120) not null,
    idempotency_key varchar(160) not null,
    request_hash char(64) not null,
    status varchar(24) not null default 'IN_PROGRESS',
    result_type varchar(40) null,
    result_id uuid null,
    response_snapshot jsonb null,
    expires_at timestamptz not null default (now() + interval '24 hours'),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint idempotency_records_key_check check (length(trim(idempotency_key)) between 8 and 160),
    constraint idempotency_records_hash_check check (request_hash ~ '^[0-9a-f]{64}$'),
    constraint idempotency_records_status_check check (status in ('IN_PROGRESS','COMPLETE','FAILED')),
    constraint idempotency_records_response_check check (
        response_snapshot is null or jsonb_typeof(response_snapshot) = 'object'
    ),
    unique (factory_id, user_id, endpoint, idempotency_key)
);

create table public.import_previews (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    user_id uuid not null references public.profiles(id) on delete restrict,
    import_type varchar(40) not null,
    mode varchar(24) not null,
    file_hash char(64) not null,
    normalized_rows jsonb not null,
    validation_errors jsonb not null default '[]'::jsonb,
    consumed_at timestamptz null,
    expires_at timestamptz not null default (now() + interval '30 minutes'),
    created_at timestamptz not null default now(),
    constraint import_previews_type_check check (
        import_type in ('machines','skills','workers','worker_skills','products','orders')
    ),
    constraint import_previews_mode_check check (mode in ('create_only','upsert')),
    constraint import_previews_hash_check check (file_hash ~ '^[0-9a-f]{64}$'),
    constraint import_previews_rows_check check (jsonb_typeof(normalized_rows) = 'array'),
    constraint import_previews_errors_check check (jsonb_typeof(validation_errors) = 'array')
);

create index idempotency_records_expiry_idx on public.idempotency_records (expires_at);
create index import_previews_factory_expiry_idx
    on public.import_previews (factory_id, user_id, expires_at) where consumed_at is null;

create trigger idempotency_records_set_updated_at
before update on public.idempotency_records
for each row execute function public.set_updated_at();

alter table public.idempotency_records enable row level security;
alter table public.import_previews enable row level security;
revoke all privileges on public.idempotency_records, public.import_previews from anon, authenticated;

comment on table public.idempotency_records is
    'Backend-only mutation deduplication; same key with a different canonical hash is rejected.';
comment on table public.import_previews is
    'Short-lived normalized CSV preview owned by one user/factory; raw files and credentials are not stored.';

commit;
