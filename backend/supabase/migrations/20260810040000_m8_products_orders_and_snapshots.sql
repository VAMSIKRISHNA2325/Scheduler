begin;

create table public.products (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    product_code varchar(32) not null,
    name varchar(160) not null,
    family_code varchar(32) null,
    route_version integer not null default 1,
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint products_code_format_check check (
        product_code = upper(product_code) and length(product_code) > 0
    ),
    constraint products_route_version_check check (route_version > 0),
    unique (factory_id, product_code),
    unique (id, factory_id)
);

create table public.product_operations (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    product_id uuid not null,
    sequence_no integer not null,
    operation_code varchar(32) not null,
    name varchar(160) not null,
    ergonomic_risk_score smallint not null,
    notes text null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint product_operations_product_fk foreign key (product_id, factory_id)
        references public.products(id, factory_id) on delete restrict,
    constraint product_operations_sequence_check check (sequence_no > 0),
    constraint product_operations_code_format_check check (
        operation_code = upper(operation_code) and length(operation_code) > 0
    ),
    constraint product_operations_risk_check check (ergonomic_risk_score between 1 and 5),
    unique (product_id, sequence_no),
    unique (product_id, operation_code),
    unique (id, factory_id)
);

create table public.operation_machine_options (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    product_operation_id uuid not null,
    machine_id uuid not null,
    setup_minutes integer not null default 0,
    run_minutes_per_unit integer not null,
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint operation_machine_options_operation_fk
        foreign key (product_operation_id, factory_id)
        references public.product_operations(id, factory_id) on delete restrict,
    constraint operation_machine_options_machine_fk foreign key (machine_id, factory_id)
        references public.machines(id, factory_id) on delete restrict,
    constraint operation_machine_options_setup_check check (setup_minutes >= 0),
    constraint operation_machine_options_run_check check (run_minutes_per_unit > 0),
    unique (product_operation_id, machine_id),
    unique (id, factory_id)
);

create table public.operation_skill_requirements (
    factory_id uuid not null references public.factories(id) on delete restrict,
    product_operation_id uuid not null,
    skill_id uuid not null,
    minimum_level smallint not null,
    constraint operation_skill_requirements_operation_fk
        foreign key (product_operation_id, factory_id)
        references public.product_operations(id, factory_id) on delete restrict,
    constraint operation_skill_requirements_skill_fk foreign key (skill_id, factory_id)
        references public.skills(id, factory_id) on delete restrict,
    constraint operation_skill_requirements_level_check check (minimum_level between 1 and 5),
    primary key (product_operation_id, skill_id)
);

create table public.orders (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    order_code varchar(40) not null,
    product_id uuid not null,
    quantity integer not null,
    release_at timestamptz not null,
    material_ready_at timestamptz not null,
    due_at timestamptz not null,
    priority smallint not null default 3,
    late_penalty_paise_per_minute integer not null default 0,
    status public.order_status not null default 'DRAFT',
    routing_version_snapshot integer not null,
    routing_snapshot jsonb not null default '{}'::jsonb,
    notes text null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint orders_product_fk foreign key (product_id, factory_id)
        references public.products(id, factory_id) on delete restrict,
    constraint orders_code_format_check check (
        order_code = upper(order_code) and length(order_code) > 0
    ),
    constraint orders_quantity_check check (quantity > 0),
    constraint orders_due_check check (due_at > release_at),
    constraint orders_priority_check check (priority between 1 and 5),
    constraint orders_penalty_check check (late_penalty_paise_per_minute >= 0),
    constraint orders_route_version_check check (routing_version_snapshot > 0),
    constraint orders_routing_object_check check (jsonb_typeof(routing_snapshot) = 'object'),
    constraint orders_released_snapshot_check check (
        status = 'DRAFT' or routing_snapshot <> '{}'::jsonb
    ),
    unique (factory_id, order_code),
    unique (id, factory_id)
);

create table public.order_operations (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    order_id uuid not null,
    sequence_no integer not null,
    operation_code varchar(32) not null,
    operation_name varchar(160) not null,
    ergonomic_risk_score smallint not null,
    machine_options_snapshot jsonb not null,
    skill_requirements_snapshot jsonb not null,
    execution_status public.operation_execution_status not null default 'PENDING',
    actual_machine_id uuid null,
    actual_worker_id uuid null,
    actual_start_at timestamptz null,
    actual_end_at timestamptz null,
    remaining_minutes integer null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint order_operations_order_fk foreign key (order_id, factory_id)
        references public.orders(id, factory_id) on delete restrict,
    constraint order_operations_actual_machine_fk foreign key (actual_machine_id, factory_id)
        references public.machines(id, factory_id) on delete restrict,
    constraint order_operations_actual_worker_fk foreign key (actual_worker_id, factory_id)
        references public.workers(id, factory_id) on delete restrict,
    constraint order_operations_sequence_check check (sequence_no > 0),
    constraint order_operations_risk_check check (ergonomic_risk_score between 1 and 5),
    constraint order_operations_machine_snapshot_check check (
        jsonb_typeof(machine_options_snapshot) = 'array'
        and jsonb_array_length(machine_options_snapshot) > 0
    ),
    constraint order_operations_skill_snapshot_check check (
        jsonb_typeof(skill_requirements_snapshot) = 'array'
    ),
    constraint order_operations_remaining_check check (remaining_minutes is null or remaining_minutes >= 0),
    constraint order_operations_actual_interval_check check (
        actual_end_at is null or (actual_start_at is not null and actual_end_at > actual_start_at)
    ),
    unique (order_id, sequence_no),
    unique (id, factory_id)
);

create index products_factory_active_idx on public.products (factory_id, active, product_code);
create index product_operations_factory_product_idx
    on public.product_operations (factory_id, product_id, sequence_no);
create index operation_machine_options_factory_machine_idx
    on public.operation_machine_options (factory_id, machine_id, active);
create index operation_skill_requirements_factory_skill_idx
    on public.operation_skill_requirements (factory_id, skill_id);
create index orders_factory_status_due_idx on public.orders (factory_id, status, due_at);
create index order_operations_factory_status_idx
    on public.order_operations (factory_id, execution_status, order_id, sequence_no);

create trigger products_set_updated_at before update on public.products
for each row execute function public.set_updated_at();
create trigger product_operations_set_updated_at before update on public.product_operations
for each row execute function public.set_updated_at();
create trigger operation_machine_options_set_updated_at before update on public.operation_machine_options
for each row execute function public.set_updated_at();
create trigger orders_set_updated_at before update on public.orders
for each row execute function public.set_updated_at();
create trigger order_operations_set_updated_at before update on public.order_operations
for each row execute function public.set_updated_at();

create or replace function public.protect_released_order_snapshot()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    if old.status <> 'DRAFT' and (
        new.product_id <> old.product_id
        or new.quantity <> old.quantity
        or new.routing_version_snapshot <> old.routing_version_snapshot
        or new.routing_snapshot <> old.routing_snapshot
    ) then
        raise exception 'released order routing snapshot is immutable' using errcode = '23514';
    end if;
    return new;
end;
$$;

create trigger orders_protect_released_snapshot
before update on public.orders
for each row execute function public.protect_released_order_snapshot();

create or replace function public.protect_order_operation_snapshot()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    if new.factory_id <> old.factory_id
        or new.order_id <> old.order_id
        or new.sequence_no <> old.sequence_no
        or new.operation_code <> old.operation_code
        or new.operation_name <> old.operation_name
        or new.ergonomic_risk_score <> old.ergonomic_risk_score
        or new.machine_options_snapshot <> old.machine_options_snapshot
        or new.skill_requirements_snapshot <> old.skill_requirements_snapshot
    then
        raise exception 'order operation routing snapshot is immutable' using errcode = '23514';
    end if;
    return new;
end;
$$;

create trigger order_operations_protect_snapshot
before update on public.order_operations
for each row execute function public.protect_order_operation_snapshot();

comment on column public.orders.routing_snapshot is
    'Immutable canonical routing copy after release; master routing edits cannot change it.';
comment on column public.order_operations.machine_options_snapshot is
    'Immutable machine-option copy used to reproduce scheduling candidates.';

commit;
