begin;

select plan(8);

select has_table('public', 'factories', 'factories table exists');
select has_table('public', 'factory_members', 'factory_members table exists');
select has_type('public', 'factory_role', 'factory role enum exists');
select col_is_pk(
    'public',
    'factory_members',
    array['factory_id', 'user_id'],
    'factory membership scope is the composite primary key'
);
select isnt_empty(
    $$select 1 from pg_class where oid = 'public.factories'::regclass and relrowsecurity$$,
    'factories has row-level security enabled'
);
select isnt_empty(
    $$select 1 from pg_class where oid = 'public.factory_members'::regclass and relrowsecurity$$,
    'factory_members has row-level security enabled'
);
select table_privs_are(
    'public', 'factories', 'anon', array[]::text[], 'anon has no factory privileges'
);
select table_privs_are(
    'public',
    'factory_members',
    'authenticated',
    array[]::text[],
    'authenticated has no direct membership privileges'
);

select * from finish();
rollback;
