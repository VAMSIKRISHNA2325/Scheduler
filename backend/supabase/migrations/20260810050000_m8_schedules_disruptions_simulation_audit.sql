begin;

create table public.schedule_runs (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    created_by_user_id uuid not null references public.profiles(id) on delete restrict,
    source_schedule_run_id uuid null,
    name varchar(160) not null,
    algorithm public.schedule_algorithm not null,
    objective_mode public.objective_mode not null,
    status public.schedule_status not null default 'CREATED',
    planning_start_at timestamptz not null,
    horizon_minutes integer not null,
    schema_version varchar(20) not null,
    algorithm_version varchar(40) not null,
    objective_version varchar(40) not null,
    solver_service_version varchar(40) null,
    ortools_version varchar(40) null,
    input_hash char(64) not null,
    problem_snapshot jsonb not null,
    parameters jsonb not null,
    objective_weights jsonb not null,
    solver_status_detail varchar(80) null,
    objective_value bigint null,
    best_bound numeric null,
    relative_gap numeric null,
    solve_time_ms integer null,
    random_seed bigint not null,
    search_workers integer not null,
    warnings jsonb not null default '[]'::jsonb,
    diagnostics jsonb not null default '{}'::jsonb,
    error_code varchar(80) null,
    error_message text null,
    is_published boolean not null default false,
    created_at timestamptz not null default now(),
    completed_at timestamptz null,
    constraint schedule_runs_source_fk foreign key (source_schedule_run_id, factory_id)
        references public.schedule_runs(id, factory_id) on delete restrict,
    constraint schedule_runs_horizon_check check (horizon_minutes > 0 and horizon_minutes <= 10080),
    constraint schedule_runs_input_hash_check check (input_hash ~ '^[0-9a-f]{64}$'),
    constraint schedule_runs_problem_object_check check (jsonb_typeof(problem_snapshot) = 'object'),
    constraint schedule_runs_parameters_object_check check (jsonb_typeof(parameters) = 'object'),
    constraint schedule_runs_objective_weights_object_check check (jsonb_typeof(objective_weights) = 'object'),
    constraint schedule_runs_search_workers_check check (search_workers between 1 and 8),
    constraint schedule_runs_seed_check check (random_seed between 0 and 4294967295),
    constraint schedule_runs_time_check check (solve_time_ms is null or solve_time_ms >= 0),
    constraint schedule_runs_gap_check check (relative_gap is null or relative_gap >= 0),
    constraint schedule_runs_warnings_array_check check (jsonb_typeof(warnings) = 'array'),
    constraint schedule_runs_diagnostics_object_check check (jsonb_typeof(diagnostics) = 'object'),
    constraint schedule_runs_completion_check check (
        status in ('CREATED', 'VALIDATING', 'SOLVING') or completed_at is not null
    ),
    unique (id, factory_id)
);

create table public.scheduled_operations (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    schedule_run_id uuid not null,
    order_id uuid not null,
    order_operation_id uuid not null,
    machine_id uuid not null,
    worker_id uuid not null,
    sequence_no integer not null,
    planned_start_minute integer not null,
    planned_end_minute integer not null,
    setup_minutes integer not null,
    processing_minutes integer not null,
    risk_score smallint not null,
    is_frozen boolean not null default false,
    previous_machine_id uuid null,
    previous_worker_id uuid null,
    previous_start_minute integer null,
    machine_changed boolean not null default false,
    worker_changed boolean not null default false,
    start_shift_minutes integer null,
    reason_codes jsonb not null default '[]'::jsonb,
    explanation text null,
    created_at timestamptz not null default now(),
    constraint scheduled_operations_run_fk foreign key (schedule_run_id, factory_id)
        references public.schedule_runs(id, factory_id) on delete restrict,
    constraint scheduled_operations_order_fk foreign key (order_id, factory_id)
        references public.orders(id, factory_id) on delete restrict,
    constraint scheduled_operations_order_operation_fk foreign key (order_operation_id, factory_id)
        references public.order_operations(id, factory_id) on delete restrict,
    constraint scheduled_operations_machine_fk foreign key (machine_id, factory_id)
        references public.machines(id, factory_id) on delete restrict,
    constraint scheduled_operations_worker_fk foreign key (worker_id, factory_id)
        references public.workers(id, factory_id) on delete restrict,
    constraint scheduled_operations_previous_machine_fk foreign key (previous_machine_id, factory_id)
        references public.machines(id, factory_id) on delete restrict,
    constraint scheduled_operations_previous_worker_fk foreign key (previous_worker_id, factory_id)
        references public.workers(id, factory_id) on delete restrict,
    constraint scheduled_operations_sequence_check check (sequence_no > 0),
    constraint scheduled_operations_interval_check check (
        planned_start_minute >= 0 and planned_end_minute > planned_start_minute
    ),
    constraint scheduled_operations_setup_check check (setup_minutes >= 0),
    constraint scheduled_operations_processing_check check (processing_minutes > 0),
    constraint scheduled_operations_risk_check check (risk_score between 1 and 5),
    constraint scheduled_operations_previous_start_check check (
        previous_start_minute is null or previous_start_minute >= 0
    ),
    constraint scheduled_operations_start_shift_check check (
        start_shift_minutes is null or start_shift_minutes >= 0
    ),
    constraint scheduled_operations_reason_codes_check check (jsonb_typeof(reason_codes) = 'array'),
    unique (schedule_run_id, order_operation_id)
);

create table public.schedule_metrics (
    schedule_run_id uuid primary key,
    factory_id uuid not null references public.factories(id) on delete restrict,
    makespan_minutes integer not null,
    total_tardiness_minutes bigint not null,
    weighted_tardiness_score bigint not null,
    late_penalty_paise bigint not null,
    on_time_orders integer not null,
    total_orders integer not null,
    on_time_rate_bp integer not null,
    total_setup_minutes bigint not null,
    total_processing_minutes bigint not null,
    machine_utilisation_mean_bp integer not null,
    machine_utilisation_max_bp integer not null,
    worker_utilisation_mean_bp integer not null,
    worker_utilisation_max_bp integer not null,
    worker_utilisation_range_bp integer not null,
    worker_utilisation_cv_bp integer null,
    scheduled_overtime_minutes bigint not null,
    risk_exposure_total bigint not null,
    risk_exposure_max_worker bigint not null,
    risk_exposure_excess bigint not null,
    machine_changes integer not null default 0,
    worker_changes integer not null default 0,
    start_time_changes integer not null default 0,
    total_abs_start_shift_minutes bigint not null default 0,
    unaffected_operations_changed integer not null default 0,
    estimated_regular_labour_cost_paise bigint not null,
    estimated_overtime_cost_paise bigint not null,
    estimated_machine_cost_paise bigint not null,
    estimated_total_cost_paise bigint not null,
    created_at timestamptz not null default now(),
    constraint schedule_metrics_run_fk foreign key (schedule_run_id, factory_id)
        references public.schedule_runs(id, factory_id) on delete restrict,
    constraint schedule_metrics_nonnegative_check check (
        makespan_minutes >= 0 and total_tardiness_minutes >= 0
        and weighted_tardiness_score >= 0 and late_penalty_paise >= 0
        and on_time_orders >= 0 and total_orders >= 0 and on_time_orders <= total_orders
        and total_setup_minutes >= 0 and total_processing_minutes >= 0
        and scheduled_overtime_minutes >= 0 and risk_exposure_total >= 0
        and risk_exposure_max_worker >= 0 and risk_exposure_excess >= 0
        and machine_changes >= 0 and worker_changes >= 0 and start_time_changes >= 0
        and total_abs_start_shift_minutes >= 0 and unaffected_operations_changed >= 0
        and estimated_regular_labour_cost_paise >= 0 and estimated_overtime_cost_paise >= 0
        and estimated_machine_cost_paise >= 0 and estimated_total_cost_paise >= 0
    ),
    constraint schedule_metrics_basis_points_check check (
        on_time_rate_bp between 0 and 10000
        and machine_utilisation_mean_bp between 0 and 10000
        and machine_utilisation_max_bp between 0 and 10000
        and worker_utilisation_mean_bp between 0 and 10000
        and worker_utilisation_max_bp between 0 and 10000
        and worker_utilisation_range_bp between 0 and 10000
        and (worker_utilisation_cv_bp is null or worker_utilisation_cv_bp >= 0)
    )
);

create table public.disruptions (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    source_schedule_run_id uuid not null,
    created_by_user_id uuid not null references public.profiles(id) on delete restrict,
    type public.disruption_type not null,
    effective_start_at timestamptz not null,
    effective_end_at timestamptz null,
    machine_id uuid null,
    worker_id uuid null,
    order_id uuid null,
    order_operation_id uuid null,
    payload jsonb not null default '{}'::jsonb,
    interruption_policy public.interruption_policy null,
    note text null,
    created_at timestamptz not null default now(),
    constraint disruptions_run_fk foreign key (source_schedule_run_id, factory_id)
        references public.schedule_runs(id, factory_id) on delete restrict,
    constraint disruptions_machine_fk foreign key (machine_id, factory_id)
        references public.machines(id, factory_id) on delete restrict,
    constraint disruptions_worker_fk foreign key (worker_id, factory_id)
        references public.workers(id, factory_id) on delete restrict,
    constraint disruptions_order_fk foreign key (order_id, factory_id)
        references public.orders(id, factory_id) on delete restrict,
    constraint disruptions_order_operation_fk foreign key (order_operation_id, factory_id)
        references public.order_operations(id, factory_id) on delete restrict,
    constraint disruptions_interval_check check (
        effective_end_at is null or effective_end_at > effective_start_at
    ),
    constraint disruptions_payload_object_check check (jsonb_typeof(payload) = 'object'),
    constraint disruptions_typed_reference_check check (
        (type in ('MACHINE_BREAKDOWN', 'PLANNED_MAINTENANCE')
            and machine_id is not null and effective_end_at is not null)
        or (type = 'WORKER_ABSENCE' and worker_id is not null and effective_end_at is not null)
        or (type = 'MATERIAL_DELAY' and order_id is not null)
        or (type = 'URGENT_ORDER' and order_id is not null)
        or (type = 'REWORK' and order_operation_id is not null)
    )
);

create table public.simulation_runs (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid not null references public.factories(id) on delete restrict,
    schedule_run_id uuid not null,
    created_by_user_id uuid not null references public.profiles(id) on delete restrict,
    scenario_name varchar(160) not null,
    config jsonb not null,
    base_seed bigint not null,
    replications integer not null,
    status varchar(40) not null,
    summary_metrics jsonb not null default '{}'::jsonb,
    replication_details jsonb null,
    raw_result_location text null,
    started_at timestamptz not null default now(),
    completed_at timestamptz null,
    error_message text null,
    constraint simulation_runs_schedule_fk foreign key (schedule_run_id, factory_id)
        references public.schedule_runs(id, factory_id) on delete restrict,
    constraint simulation_runs_config_object_check check (jsonb_typeof(config) = 'object'),
    constraint simulation_runs_summary_object_check check (jsonb_typeof(summary_metrics) = 'object'),
    constraint simulation_runs_details_array_check check (
        replication_details is null or jsonb_typeof(replication_details) = 'array'
    ),
    constraint simulation_runs_seed_check check (base_seed between 0 and 4294967295),
    constraint simulation_runs_replications_check check (replications between 1 and 10),
    constraint simulation_runs_status_check check (
        status in ('CREATED', 'RUNNING', 'COMPLETE', 'FAILED')
    )
);

create table public.audit_logs (
    id uuid primary key default gen_random_uuid(),
    factory_id uuid null references public.factories(id) on delete restrict,
    user_id uuid null references public.profiles(id) on delete restrict,
    action varchar(80) not null,
    entity_type varchar(80) not null,
    entity_id uuid null,
    request_id uuid null,
    summary jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    constraint audit_logs_summary_object_check check (jsonb_typeof(summary) = 'object')
);

create index schedule_runs_factory_created_idx on public.schedule_runs (factory_id, created_at desc);
create index schedule_runs_factory_status_idx on public.schedule_runs (factory_id, status);
create index schedule_runs_source_idx on public.schedule_runs (source_schedule_run_id);
create index schedule_runs_input_hash_idx on public.schedule_runs (input_hash);
create unique index schedule_runs_one_published_factory_uidx
    on public.schedule_runs (factory_id) where is_published;
create index scheduled_operations_machine_start_idx
    on public.scheduled_operations (schedule_run_id, machine_id, planned_start_minute);
create index scheduled_operations_worker_start_idx
    on public.scheduled_operations (schedule_run_id, worker_id, planned_start_minute);
create index scheduled_operations_order_sequence_idx
    on public.scheduled_operations (schedule_run_id, order_id, sequence_no);
create index disruptions_factory_created_idx on public.disruptions (factory_id, created_at desc);
create index simulation_runs_factory_started_idx
    on public.simulation_runs (factory_id, started_at desc);
create index audit_logs_factory_created_idx on public.audit_logs (factory_id, created_at desc);
create index audit_logs_request_idx on public.audit_logs (request_id) where request_id is not null;

comment on table public.schedule_runs is
    'Immutable solve provenance and canonical problem snapshot; assignments are stored separately.';
comment on column public.schedule_runs.input_hash is
    'SHA-256 of canonical sorted problem JSON; intentionally not unique so controlled reruns remain possible.';
comment on table public.audit_logs is
    'Bounded redacted event summaries only; secrets and full scheduling snapshots are prohibited.';

commit;
