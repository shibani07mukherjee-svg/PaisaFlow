begin;
select plan(15);

insert into auth.users (id, aud, role, email, encrypted_password, email_confirmed_at,
                        raw_app_meta_data, raw_user_meta_data, created_at, updated_at)
values
  ('10000000-0000-0000-0000-000000000001', 'authenticated', 'authenticated', 'owner-a@test.invalid', '', now(), '{}', '{}', now(), now()),
  ('20000000-0000-0000-0000-000000000002', 'authenticated', 'authenticated', 'owner-b@test.invalid', '', now(), '{}', '{}', now(), now())
on conflict (id) do nothing;

set local role authenticated;
select set_config('request.jwt.claim.sub', '10000000-0000-0000-0000-000000000001', true);

insert into public.expenses(user_id, date, amount_paise, category, kind)
values ('10000000-0000-0000-0000-000000000001', '2026-12-01', 450000, 'Food', 'expense');
insert into public.monthly_budgets(user_id, month, amount_paise)
values ('10000000-0000-0000-0000-000000000001', '2026-12', 2000000);
insert into public.category_budgets(user_id, month, category, amount_paise)
values ('10000000-0000-0000-0000-000000000001', '2026-12', 'Food', 500000);
insert into public.recurring_rules(user_id, start_date, next_due, amount_paise, category, cadence)
values ('10000000-0000-0000-0000-000000000001', '2026-12-01', '2026-12-01', 10000, 'Bills', 'monthly');
insert into public.savings_goals(user_id, name, target_paise)
values ('10000000-0000-0000-0000-000000000001', 'Emergency fund', 1000000);

select is((select count(*)::int from public.expenses), 1, 'owner reads own transactions');
select is((select count(*)::int from public.monthly_budgets), 1, 'owner reads own overall budget');
select is((select count(*)::int from public.category_budgets), 1, 'owner reads own category budget');
select is((select count(*)::int from public.recurring_rules), 1, 'owner reads own recurring rules');
select is((select count(*)::int from public.savings_goals), 1, 'owner reads own savings goals');
select is((select count(*)::int from public.profiles), 1, 'owner reads own profile');

select set_config('request.jwt.claim.sub', '20000000-0000-0000-0000-000000000002', true);
select is((select count(*)::int from public.expenses), 0, 'other user cannot read transactions');
select is((select count(*)::int from public.monthly_budgets), 0, 'other user cannot read overall budgets');
select is((select count(*)::int from public.category_budgets), 0, 'other user cannot read category budgets');
select is((select count(*)::int from public.recurring_rules), 0, 'other user cannot read recurring rules');
select is((select count(*)::int from public.savings_goals), 0, 'other user cannot read savings goals');
select is((select count(*)::int from public.profiles where id = '10000000-0000-0000-0000-000000000001'),
  0, 'other user cannot read another profile');

select throws_ok(
  $$insert into public.expenses(user_id, date, amount_paise, category, kind)
    values ('10000000-0000-0000-0000-000000000001', '2026-12-02', 1, 'Food', 'expense')$$,
  '42501', null, 'other user cannot create a transaction owned by someone else');

select is((with changed as (
  update public.savings_goals set name = 'stolen' where user_id = '10000000-0000-0000-0000-000000000001' returning 1
) select count(*)::int from changed), 0, 'other user cannot update another account goal');
select is((with removed as (
  delete from public.expenses where user_id = '10000000-0000-0000-0000-000000000001' returning 1
) select count(*)::int from removed), 0, 'other user cannot delete another account transaction');

select * from finish();
rollback;
