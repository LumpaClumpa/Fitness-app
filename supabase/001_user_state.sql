-- KAJZEN Training Club: one row per member with their whole profile (0.73)
-- Run once in the Supabase SQL editor. Row Level Security: a member reads and writes only their own row.

create table if not exists public.user_state (
  user_id uuid primary key default auth.uid() references auth.users (id) on delete cascade,
  data jsonb not null,
  app_version text,
  updated_at timestamptz not null default now(),
  constraint user_state_size check (pg_column_size(data) < 5000000)
);

alter table public.user_state enable row level security;

drop policy if exists "own row: read" on public.user_state;
drop policy if exists "own row: add" on public.user_state;
drop policy if exists "own row: change" on public.user_state;
drop policy if exists "own row: delete" on public.user_state;
create policy "own row: read" on public.user_state for select to authenticated using ((select auth.uid()) = user_id);
create policy "own row: add" on public.user_state for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "own row: change" on public.user_state for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "own row: delete" on public.user_state for delete to authenticated using ((select auth.uid()) = user_id);

revoke all on public.user_state from anon;
grant select, insert, update, delete on public.user_state to authenticated;

-- Delete my account: removes the member's login, and with it their row (on delete cascade)
create or replace function public.delete_my_account() returns void
language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null then raise exception 'not signed in'; end if;
  delete from auth.users where id = auth.uid();
end;
$$;
revoke all on function public.delete_my_account() from public, anon;
grant execute on function public.delete_my_account() to authenticated;
