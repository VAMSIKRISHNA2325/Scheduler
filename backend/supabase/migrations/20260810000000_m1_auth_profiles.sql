begin;

create table if not exists public.profiles (
    id uuid primary key references auth.users(id) on delete restrict,
    email varchar(320) not null unique,
    display_name varchar(160) not null,
    active boolean not null default true,
    last_seen_at timestamptz null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

comment on table public.profiles is
    'Application identity profile linked to Supabase Auth; contains no credentials.';

create or replace function public.handle_new_auth_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
    safe_name text;
begin
    safe_name := nullif(trim(coalesce(new.raw_user_meta_data ->> 'display_name', '')), '');
    insert into public.profiles (id, email, display_name)
    values (
        new.id,
        lower(coalesce(new.email, new.id::text || '@pending.invalid')),
        left(coalesce(safe_name, split_part(coalesce(new.email, 'Pending user'), '@', 1)), 160)
    )
    on conflict (id) do update
    set email = excluded.email,
        updated_at = now();
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
after insert on auth.users
for each row execute function public.handle_new_auth_user();

alter table public.profiles enable row level security;
revoke all on table public.profiles from anon, authenticated;

commit;

