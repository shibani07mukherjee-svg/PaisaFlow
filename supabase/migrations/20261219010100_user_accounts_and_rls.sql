-- Apply to the Supabase project before using the multi-user application.
-- Passwords are owned by Supabase Auth and are never stored in public tables.

create schema if not exists private;
revoke all on schema private from public, anon, authenticated;

create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text not null default '',
  created_at timestamptz not null default now()
);

create or replace function private.create_profile_for_auth_user()
returns trigger language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (id, display_name)
  values (new.id, coalesce(new.raw_user_meta_data ->> 'display_name', ''))
  on conflict (id) do nothing;
  return new;
end;
$$;

create trigger create_profile_after_signup after insert on auth.users
  for each row execute procedure private.create_profile_for_auth_user();

create table public.recurring_rules (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  legacy_id text,
  start_date date not null,
  next_due date not null,
  end_date date,
  amount_paise bigint not null check (amount_paise > 0),
  category text not null,
  description text not null default '',
  cadence text not null check (cadence in ('weekly', 'monthly')),
  active boolean not null default true,
  unique (id, user_id)
);

create table public.expenses (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  legacy_id text,
  date date not null,
  amount_paise bigint not null check (amount_paise > 0),
  category text not null,
  description text not null default '',
  kind text not null default 'expense' check (kind in ('expense', 'income')),
  recurrence_id uuid,
  foreign key (recurrence_id, user_id) references public.recurring_rules(id, user_id)
);

create table public.monthly_budgets (
  user_id uuid not null references auth.users(id) on delete cascade,
  month text not null check (month ~ '^\d{4}-(0[1-9]|1[0-2])$'),
  amount_paise bigint not null check (amount_paise >= 0),
  primary key (user_id, month)
);

create table public.category_budgets (
  user_id uuid not null references auth.users(id) on delete cascade,
  month text not null check (month ~ '^\d{4}-(0[1-9]|1[0-2])$'),
  category text not null,
  amount_paise bigint not null check (amount_paise >= 0),
  primary key (user_id, month, category)
);

create table public.savings_goals (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  legacy_id text,
  name text not null,
  target_paise bigint not null check (target_paise > 0),
  saved_paise bigint not null default 0 check (saved_paise >= 0),
  target_date date
);

-- Repeat-safe SQLite import keys; IDs are scoped to the authenticated owner.
create unique index expenses_user_legacy_key on public.expenses(user_id, legacy_id) where legacy_id is not null;
create unique index expenses_user_recurring_date_key on public.expenses(user_id, recurrence_id, date) where recurrence_id is not null;
create unique index recurring_user_legacy_key on public.recurring_rules(user_id, legacy_id) where legacy_id is not null;
create unique index goals_user_legacy_key on public.savings_goals(user_id, legacy_id) where legacy_id is not null;
create index expenses_user_date_idx on public.expenses(user_id, date desc);
create index category_budgets_user_month_idx on public.category_budgets(user_id, month);
create index recurring_user_due_idx on public.recurring_rules(user_id, active, next_due);

do $$
declare table_name text;
begin
  foreach table_name in array array['profiles', 'expenses', 'monthly_budgets', 'category_budgets', 'recurring_rules', 'savings_goals'] loop
    execute format('alter table public.%I enable row level security', table_name);
    execute format('revoke all on table public.%I from public, anon, authenticated', table_name);
  end loop;
end $$;

grant select, update on public.profiles to authenticated;
grant select, insert, update, delete on public.expenses, public.monthly_budgets,
  public.category_budgets, public.recurring_rules, public.savings_goals to authenticated;

create policy "profiles are private to their account" on public.profiles
  for select to authenticated using ((select auth.uid()) = id);
create policy "users update their own profile" on public.profiles
  for update to authenticated using ((select auth.uid()) = id) with check ((select auth.uid()) = id);

create policy "expenses belong to their account" on public.expenses
  for all to authenticated using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);
create policy "monthly budgets belong to their account" on public.monthly_budgets
  for all to authenticated using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);
create policy "category budgets belong to their account" on public.category_budgets
  for all to authenticated using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);
create policy "recurring rules belong to their account" on public.recurring_rules
  for all to authenticated using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);
create policy "savings goals belong to their account" on public.savings_goals
  for all to authenticated using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);
