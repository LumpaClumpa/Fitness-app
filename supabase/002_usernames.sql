-- KAJZEN Training Club: unique usernames (0.76)
-- Run once in the Supabase SQL editor, after 001_user_state.sql.
-- A username belongs to one account. The first account that takes it keeps it; the check ignores capital letters.
-- Nobody can list the table: the app only asks "is this name free?" and "give me this name".

create table if not exists public.usernames (
  username text primary key check (username ~ '^[a-z0-9._]{3,20}$'),
  user_id uuid not null unique references auth.users (id) on delete cascade,
  created_at timestamptz not null default now()
);

alter table public.usernames enable row level security;
drop policy if exists "own name: read" on public.usernames;
create policy "own name: read" on public.usernames for select to authenticated using ((select auth.uid()) = user_id);
revoke all on public.usernames from anon, authenticated;
grant select on public.usernames to authenticated;

-- Is the name free? true, or false when another account has it (your own name counts as free)
create or replace function public.username_free(name text) returns boolean
language sql stable security definer set search_path = '' as $$
  select not exists (select 1 from public.usernames u where u.username = lower(name) and u.user_id is distinct from auth.uid());
$$;

-- Take the name for your account, in place of the one you had. false when another account has it.
create or replace function public.claim_username(name text) returns boolean
language plpgsql security definer set search_path = '' as $$
declare n text := lower(name);
begin
  if auth.uid() is null then raise exception 'not signed in'; end if;
  if n !~ '^[a-z0-9._]{3,20}$' then raise exception 'bad username'; end if;
  if exists (select 1 from public.usernames where username = n and user_id <> auth.uid()) then return false; end if;
  delete from public.usernames where user_id = auth.uid() and username <> n;
  insert into public.usernames (username, user_id) values (n, auth.uid()) on conflict (username) do nothing;
  return exists (select 1 from public.usernames where username = n and user_id = auth.uid());
end;
$$;

revoke all on function public.username_free(text) from public;
revoke all on function public.claim_username(text) from public, anon;
grant execute on function public.username_free(text) to anon, authenticated;
grant execute on function public.claim_username(text) to authenticated;
