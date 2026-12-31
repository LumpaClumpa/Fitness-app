-- KAJZEN Training Club: check 004_together.sql (0.80)
-- Run in the Supabase SQL editor after 004_together.sql. It makes three test accounts (t004a, t004b, t004c, emails @example.invalid),
-- acts as each of them, and deletes them again at the end. Real members are not touched.
-- A and B are friends and train together. C is A's friend too, but does not train with A, and is not B's friend.
-- The last table shows one row per check: ok = true. Any false row says which part does not work.

create temp table k004 (n serial, check_name text, ok boolean);
grant all on k004 to authenticated, anon; grant all on sequence k004_n_seq to authenticated, anon;
create function pg_temp.ok(c text, b boolean) returns void language sql as $$ insert into k004 (check_name, ok) values (c, coalesce(b, false)) $$;
create function pg_temp.as_user(u uuid) returns void language sql as $$ select set_config('request.jwt.claims', json_build_object('sub', u, 'role', 'authenticated')::text, false) $$;
create function pg_temp.member(card text) returns jsonb language sql as $$
  select jsonb_build_object('id', card, 'name', 'Test ' || card, 'w', 10, 'all', 10, 'since', 2026, 'st', 1, 'rt', 2, 'rd', 1, 'score', 5, 'lifts', '{}'::jsonb, 'board', false, 'live', null, 'split', null, 'profile', '{"v":1}'::jsonb) $$;
-- a workout line as the app sends it, always with kg in it: the server must drop the kg unless shared
create function pg_temp.line(kg numeric) returns jsonb language sql as $$
  select jsonb_build_object('day', 'Push A', 'cur', 0, 'set', 2, 'resting', false, 'ex', jsonb_build_array(
    jsonb_build_object('id', 'bench', 's', jsonb_build_array(jsonb_build_object('r', 6, 'kg', kg, 'd', true), jsonb_build_object('r', 6, 'kg', kg))),
    jsonb_build_object('id', 'ohp', 's', jsonb_build_array(jsonb_build_object('r', 8, 'kg', kg / 2))))) $$;
create function pg_temp.has_kg(j jsonb) returns boolean language sql as $$ select coalesce(j::text like '%"kg"%' or j::text like '%"vol"%', false) $$;

delete from auth.users where email like 't004%@example.invalid';
insert into auth.users (instance_id, id, aud, role, email) values
  ('00000000-0000-0000-0000-000000000000', 'a0040000-0000-4000-8000-00000000000a', 'authenticated', 'authenticated', 't004a@example.invalid'),
  ('00000000-0000-0000-0000-000000000000', 'a0040000-0000-4000-8000-00000000000b', 'authenticated', 'authenticated', 't004b@example.invalid'),
  ('00000000-0000-0000-0000-000000000000', 'a0040000-0000-4000-8000-00000000000c', 'authenticated', 'authenticated', 't004c@example.invalid');
-- the cards, and the friendships A-B and A-C (made directly: the friend requests are tested in test_005.sql)
insert into public.members (user_id, card_id, name) values
  ('a0040000-0000-4000-8000-00000000000a', 't004aaaa', 'Test A'), ('a0040000-0000-4000-8000-00000000000b', 't004bbbb', 'Test B'), ('a0040000-0000-4000-8000-00000000000c', 't004cccc', 'Test C');
insert into public.friendships (a, b) values ('a0040000-0000-4000-8000-00000000000a', 'a0040000-0000-4000-8000-00000000000b'), ('a0040000-0000-4000-8000-00000000000a', 'a0040000-0000-4000-8000-00000000000c');

-- A starts training together with B, weights hidden. B has not said yes yet: A sees nothing of B
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000a'); set role authenticated;
select pg_temp.ok('A trains with B before B does: A sees nothing of B yet', public.together_put('t004bbbb', 1000, false, pg_temp.line(100)) is null);
reset role;
select pg_temp.ok('A''s weights hidden: no kg is stored in A''s row', not pg_temp.has_kg((select line from public.k_together where user_id = 'a0040000-0000-4000-8000-00000000000a')));
select pg_temp.ok('nothing of it is in members.live (the friends list)', (select live is null from public.members where user_id = 'a0040000-0000-4000-8000-00000000000a'));
-- B is not training together with A yet: B cannot read A
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000b'); set role authenticated;
select pg_temp.ok('B is not training with A yet: B cannot read A''s line', public.together_get('t004aaaa') is null);
-- B trains together with A and shares weights
do $$ declare v jsonb := public.together_put('t004aaaa', 2000, true, pg_temp.line(140)); begin
  perform pg_temp.ok('B trains with A: B sees A''s exercise, sets and reps', v->>'friend' = 't004aaaa' and v->'line'->'ex'->0->>'id' = 'bench' and (v->'line'->'ex'->0->'s'->0->>'r')::int = 6 and (v->'line'->'ex'->0->'s'->0->>'d')::boolean);
  perform pg_temp.ok('A hides weights: B gets no kg of A, and share = false', not pg_temp.has_kg(v) and not (v->>'share')::boolean);
end $$;
reset role;
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000a'); set role authenticated;
do $$ declare v jsonb := public.together_get('t004bbbb'); begin
  perform pg_temp.ok('B shares: A sees B''s kg (140) while they train together', (v->'line'->'ex'->0->'s'->0->>'kg')::numeric = 140 and (v->>'share')::boolean);
end $$;
-- A turns weights on: B sees them. A turns them off again: gone for B and from the row
do $$ begin perform public.together_put('t004bbbb', 1000, true, pg_temp.line(100)); end $$;
reset role;
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000b'); set role authenticated;
select pg_temp.ok('A turns weights on: B sees A''s kg (100)', (public.together_get('t004aaaa')->'line'->'ex'->0->'s'->0->>'kg')::numeric = 100);
reset role;
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000a'); set role authenticated;
do $$ begin perform public.together_put('t004bbbb', 1000, false, pg_temp.line(100)); end $$;
reset role;
select pg_temp.ok('A turns weights off: the kg is deleted from A''s row at once', not pg_temp.has_kg((select line from public.k_together where user_id = 'a0040000-0000-4000-8000-00000000000a')));
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000b'); set role authenticated;
select pg_temp.ok('A turns weights off: B gets no kg of A any more', not pg_temp.has_kg(public.together_get('t004aaaa')));
reset role;

-- C: A's friend, but not training with A, and not B's friend. C reads nothing
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000c'); set role authenticated;
select pg_temp.ok('third user C (A''s friend, not training with A) cannot read A', public.together_get('t004aaaa') is null);
select pg_temp.ok('third user C cannot read B (not friends)', public.together_get('t004bbbb') is null);
select pg_temp.ok('C points at A on its own: still nothing, A does not train with C', public.together_put('t004aaaa', 3000, true, pg_temp.line(60)) is null);
do $$ begin perform public.together_put('t004bbbb', 3000, true, pg_temp.line(60)); perform pg_temp.ok('C cannot train with B (not friends)', false);
exception when raise_exception then perform pg_temp.ok('C cannot train with B (not friends)', true); end $$;
do $$ begin perform count(*) from public.k_together; perform pg_temp.ok('C cannot read the table', false);
exception when insufficient_privilege then perform pg_temp.ok('C cannot read the table', true); end $$;
do $$ begin perform public.k_tog_view('a0040000-0000-4000-8000-00000000000c', 'a0040000-0000-4000-8000-00000000000a'); perform pg_temp.ok('C cannot call the helper functions', false);
exception when insufficient_privilege then perform pg_temp.ok('C cannot call the helper functions', true); end $$;
select public.together_stop();
reset role;
select pg_temp.ok('together_stop: C''s row is gone', not exists (select 1 from public.k_together where user_id = 'a0040000-0000-4000-8000-00000000000c'));
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000a'); set role authenticated;
select pg_temp.ok('A still trains with B, and A did not see C', public.together_get('t004cccc') is null and public.together_get('t004bbbb') is not null);
reset role;
set role anon;
do $$ begin perform public.together_get('t004aaaa'); perform pg_temp.ok('without a login the functions cannot be called', false);
exception when insufficient_privilege then perform pg_temp.ok('without a login the functions cannot be called', true); end $$;
reset role;

-- B finishes first (sharing): the line is deleted, the summary stays for A. A finishes (not sharing): both see the end, then both rows go
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000b'); set role authenticated;
do $$ declare v jsonb := public.together_end('t004aaaa', true, '{"time": 3600000, "sets": 17, "vol": 13120, "best": {"ex": "bench", "kg": 140, "reps": 6}}'::jsonb); begin
  perform pg_temp.ok('B ends while A still trains: B still sees A''s line, without kg', v->'line' is not null and v->'done' = 'null'::jsonb and not pg_temp.has_kg(v));
end $$;
reset role;
select pg_temp.ok('B ended: B''s workout line is deleted, only the summary is kept', (select line = '{}'::jsonb and done is not null from public.k_together where user_id = 'a0040000-0000-4000-8000-00000000000b'));
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000a'); set role authenticated;
do $$ declare v jsonb := public.together_get('t004bbbb'); begin
  perform pg_temp.ok('A sees B''s summary with volume and best lift (B shared)', (v->'done'->>'sets')::int = 17 and (v->'done'->>'vol')::numeric = 13120 and (v->'done'->'best'->>'kg')::numeric = 140);
end $$;
do $$ declare v jsonb := public.together_end('t004bbbb', false, '{"time": 3800000, "sets": 15, "vol": 8940, "best": {"ex": "bench", "kg": 100, "reps": 6}}'::jsonb); begin
  perform pg_temp.ok('A ends: A gets B''s summary', (v->'done'->>'sets')::int = 17);
end $$;
reset role;
select pg_temp.ok('A ended without sharing: no volume or best lift stored for A', not pg_temp.has_kg((select done from public.k_together where user_id = 'a0040000-0000-4000-8000-00000000000a')) and not exists (select 1 from public.k_together where user_id = 'a0040000-0000-4000-8000-00000000000a' and done ? 'best'));
select pg_temp.ok('B''s summary is deleted once A has seen it', not exists (select 1 from public.k_together where user_id = 'a0040000-0000-4000-8000-00000000000b'));
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000b'); set role authenticated;
do $$ declare v jsonb := public.together_get('t004aaaa'); begin
  perform pg_temp.ok('B sees A''s summary: time and sets, no volume or best lift', (v->'done'->>'sets')::int = 15 and not pg_temp.has_kg(v) and not (v->'done') ? 'best');
end $$;
reset role;
select pg_temp.ok('after both have seen the end, nothing is left on the server', not exists (select 1 from public.k_together where user_id in ('a0040000-0000-4000-8000-00000000000a', 'a0040000-0000-4000-8000-00000000000b')));

-- old rows expire after 6 hours
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000a'); set role authenticated; select public.together_put('t004bbbb', 5000, true, pg_temp.line(100)); reset role;
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000b'); set role authenticated; select public.together_put('t004aaaa', 6000, true, pg_temp.line(100)); reset role;
update public.k_together set at = now() - interval '7 hours' where user_id = 'a0040000-0000-4000-8000-00000000000a';
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000b'); set role authenticated;
select pg_temp.ok('a row older than 6 hours is not shown', public.together_get('t004aaaa') is null);
reset role;
select pg_temp.ok('and it is deleted', not exists (select 1 from public.k_together where user_id = 'a0040000-0000-4000-8000-00000000000a'));
-- no longer friends: nothing, even while training together
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000a'); set role authenticated; select public.together_put('t004bbbb', 5000, true, pg_temp.line(100)); reset role;
delete from public.friendships where a = 'a0040000-0000-4000-8000-00000000000a' and b = 'a0040000-0000-4000-8000-00000000000b';
select pg_temp.as_user('a0040000-0000-4000-8000-00000000000b'); set role authenticated;
select pg_temp.ok('removed as friends: B reads nothing of A', public.together_get('t004aaaa') is null);
reset role;

-- clean up: the test accounts go, and everything they made with them
delete from auth.users where email like 't004%@example.invalid';
select pg_temp.ok('clean: the test rows are gone with the accounts', not exists (select 1 from public.k_together where user_id::text like 'a0040000%'));
select n, check_name, ok from k004 order by n;
