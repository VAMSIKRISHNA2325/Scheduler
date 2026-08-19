begin;

select plan(4);

select has_table('public', 'profiles', 'profiles table exists');
select has_column('public', 'profiles', 'id', 'profiles has auth-linked id');
select has_column('public', 'profiles', 'active', 'profiles has application status');
select isnt_empty(
    $$select 1 from pg_class where oid = 'public.profiles'::regclass and relrowsecurity$$,
    'profiles has row-level security enabled'
);

select * from finish();
rollback;

