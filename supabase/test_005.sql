-- KAJZEN Training Club: check 005_speed.sql (0.80)
-- Run in the Supabase SQL editor after 005_speed.sql. It makes three test accounts (t005a, t005b, t005c, emails @example.invalid),
-- acts as each of them, and deletes them again at the end. Real members are not touched.
-- The last table shows one row per check: ok = true. Any false row says which part does not work.

create temp table k005 (n serial, check_name text, ok boolean);
grant all on k005 to authenticated, anon; grant all on sequence k005_n_seq to authenticated, anon;
create function pg_temp.ok(c text, b boolean) returns void language sql as $$ insert into k005 (check_name, ok) values (c, coalesce(b, false)) $$;
create function pg_temp.as_user(u uuid) returns void language sql as $$ select set_config('request.jwt.claims', json_build_object('sub', u, 'role', 'authenticated')::text, false) $$;
create function pg_temp.member(card text, score real, board boolean, st int) returns jsonb language sql as $$
  select jsonb_build_object('id', card, 'name', 'Test ' || card, 'w', 10, 'all', 10, 'since', 2026, 'st', st, 'rt', 2, 'rd', 1, 'score', score, 'lifts', jsonb_build_object('bench', score), 'board', board, 'live', null, 'split', null, 'profile', '{"v":1}'::jsonb) $$;

delete from auth.users where email like 't005%@example.invalid';
insert into auth.users (instance_id, id, aud, role, email) values
  ('00000000-0000-0000-0000-000000000000', 'a0050000-0000-4000-8000-00000000000a', 'authenticated', 'authenticated', 't005a@example.invalid'),
  ('00000000-0000-0000-0000-000000000000', 'a0050000-0000-4000-8000-00000000000b', 'authenticated', 'authenticated', 't005b@example.invalid'),
  ('00000000-0000-0000-0000-000000000000', 'a0050000-0000-4000-8000-00000000000c', 'authenticated', 'authenticated', 't005c@example.invalid');

-- A, B and C publish their cards. A and B are on the public boards, C is not
select pg_temp.as_user('a0050000-0000-4000-8000-00000000000a'); set role authenticated;
select public.publish_me(pg_temp.member('t005aaaa', 10, true, 3), '[{"key":"wt005","kind":"workout","at":9999999999999,"title":"Push","sub":"5 exercises"}]'::jsonb, '[]'::jsonb);
reset role;
select pg_temp.as_user('a0050000-0000-4000-8000-00000000000b'); set role authenticated;
select public.publish_me(pg_temp.member('t005bbbb', 12, true, 5));
reset role;
select pg_temp.as_user('a0050000-0000-4000-8000-00000000000c'); set role authenticated;
select public.publish_me(pg_temp.member('t005cccc', 5, false, 1));
reset role;

-- A and B become friends; A asks C, C says no, and A may not ask C again at once
select pg_temp.as_user('a0050000-0000-4000-8000-00000000000a'); set role authenticated;
select pg_temp.ok('friend_ask: A asks B', public.friend_ask('t005bbbb') = 'asked');
select pg_temp.ok('friend_ask: A asks C', public.friend_ask('t005cccc') = 'asked');
reset role;
select pg_temp.as_user('a0050000-0000-4000-8000-00000000000b'); set role authenticated;
select pg_temp.ok('friend_ask: B asks A back and they are friends', public.friend_ask('t005aaaa') = 'friends');
reset role;
select pg_temp.as_user('a0050000-0000-4000-8000-00000000000c'); set role authenticated;
select public.friend_answer((select (r->>'id')::uuid from jsonb_array_elements(public.social_v2(null, false)->'requests') r limit 1), false);
reset role;
select pg_temp.as_user('a0050000-0000-4000-8000-00000000000a'); set role authenticated;
do $$ begin perform public.friend_ask('t005cccc'); perform pg_temp.ok('limit: asking C again within 10 minutes is stopped', false);
exception when sqlstate 'KZ429' then perform pg_temp.ok('limit: asking C again within 10 minutes is stopped (KZ429)', true); end $$;

-- A's stamp: the same while nothing changes, new when B changes something A sees
do $$ declare s1 jsonb; s2 jsonb; begin
  s1 := public.social_v2(null, true);
  perform pg_temp.ok('social_v2: has a stamp, B as a friend and the boards', (s1->>'stamp') is not null and jsonb_array_length(s1->'friends') = 1 and s1 ? 'board');
  s2 := public.social_v2((s1->>'stamp')::bigint, false);
  perform pg_temp.ok('social_v2: nothing changed gives {same: true} without boards', (s2->>'same')::boolean and not s2 ? 'board' and not s2 ? 'friends');
end $$;
reset role;
select set_config('k005.stamp', (select stamp::text from public.k_changes where user_id = 'a0050000-0000-4000-8000-00000000000a'), false);
select pg_temp.as_user('a0050000-0000-4000-8000-00000000000b'); set role authenticated;
select public.publish_me(pg_temp.member('t005bbbb', 12, true, 5)); -- the same card again: no write
reset role;
select pg_temp.ok('publish_me: the same card again does not move a friend''s stamp', (select stamp::text from public.k_changes where user_id = 'a0050000-0000-4000-8000-00000000000a') = current_setting('k005.stamp'));
select pg_temp.as_user('a0050000-0000-4000-8000-00000000000b'); set role authenticated;
select public.publish_me(pg_temp.member('t005bbbb', 12, true, 6)); -- a new streak
reset role;
select pg_temp.ok('publish_me: a real change moves the friend''s stamp', (select stamp::text from public.k_changes where user_id = 'a0050000-0000-4000-8000-00000000000a') <> current_setting('k005.stamp'));

-- B reacts on A's workout: 6 changes a minute on one post, the 7th is stopped. A sees who reacted
select pg_temp.as_user('a0050000-0000-4000-8000-00000000000b'); set role authenticated;
do $$ declare p uuid := (select (x->>'id')::uuid from jsonb_array_elements(public.social_v2(null, false)->'feed') x limit 1); k text; i int := 0; begin
  foreach k in array array['fire', null, 'fire', null, 'fire', 'strong'] loop perform public.feed_react(p, k); i := i + 1; end loop;
  perform pg_temp.ok('feed_react: 6 changes on one post go through', i = 6);
  begin perform public.feed_react(p, 'clap'); perform pg_temp.ok('limit: the 7th reaction change in a minute is stopped', false);
  exception when sqlstate 'KZ429' then perform pg_temp.ok('limit: the 7th reaction change in a minute is stopped (KZ429)', true); end;
  perform pg_temp.ok('social_v2: reactions counted (strong 1, mine strong)', (select (x->'reacts'->>'strong')::int = 1 and x->>'mine' = 'strong' from jsonb_array_elements(public.social_v2(null, false)->'feed') x limit 1));
end $$;
reset role;
select pg_temp.as_user('a0050000-0000-4000-8000-00000000000a'); set role authenticated;
select pg_temp.ok('social_v2: reacted shows B on A''s own post', (select count(*) = 1 and bool_and(r->'friend'->>'id' = 't005bbbb' and r->>'key' = 'wt005') from jsonb_array_elements(public.social_v2(null, false)->'reacted') r));
-- challenges: 3 a day to the same friend
do $$ begin
  perform public.duel_new('t005bbbb', 'att', null, 'week'); perform public.duel_new('t005bbbb', 'att', null, 'week'); perform public.duel_new('t005bbbb', 'att', null, 'week');
  begin perform public.duel_new('t005bbbb', 'att', null, 'week'); perform pg_temp.ok('limit: a 4th challenge to the same friend in a day is stopped', false);
  exception when sqlstate 'KZ429' then perform pg_temp.ok('limit: a 4th challenge to the same friend in a day is stopped (KZ429)', true); end;
end $$;
-- search: 30 a minute
do $$ declare i int; begin
  for i in 1..30 loop perform public.search_users('t005'); end loop;
  begin perform public.search_users('t005'); perform pg_temp.ok('limit: the 31st search in a minute is stopped', false);
  exception when sqlstate 'KZ429' then perform pg_temp.ok('limit: the 31st search in a minute is stopped (KZ429)', true); end;
end $$;
reset role;

-- C is not A's friend: C sees nothing of A or B but the public boards, and cannot read the tables
select pg_temp.as_user('a0050000-0000-4000-8000-00000000000c'); set role authenticated;
do $$ declare s jsonb := public.social_v2(null, true); ov jsonb := s->'board'->'global'->'overall'; begin
  perform pg_temp.ok('privacy: C gets no friends, feed, duels or reactions', jsonb_array_length(s->'friends') = 0 and jsonb_array_length(s->'feed') = 0 and jsonb_array_length(s->'duels') = 0 and jsonb_array_length(s->'reacted') = 0);
  perform pg_temp.ok('privacy: C cannot fetch A''s split', public.friend_split('t005aaaa') is null);
  perform pg_temp.ok('boards: C (ranks not public) sees itself on the global board, marked as you', exists (select 1 from jsonb_array_elements(ov->'entries') e where e->>'id' = 't005cccc' and (e->>'you')::boolean) and (ov->'me'->>'pos') is not null);
  begin perform count(*) from public.members; perform pg_temp.ok('privacy: C cannot read the members table', false);
  exception when insufficient_privilege then perform pg_temp.ok('privacy: C cannot read the members table', true); end;
  begin perform count(*) from public.k_board_pos; perform pg_temp.ok('privacy: C cannot read the board tables', false);
  exception when insufficient_privilege then perform pg_temp.ok('privacy: C cannot read the board tables', true); end;
  begin perform public.k_boards_global('a0050000-0000-4000-8000-00000000000a'); perform pg_temp.ok('privacy: C cannot call the helper functions', false);
  exception when insufficient_privilege then perform pg_temp.ok('privacy: C cannot call the helper functions', true); end;
end $$;
reset role;
set role anon;
do $$ begin perform public.social_v2(null, false); perform pg_temp.ok('privacy: without a login social_v2 cannot be called', false);
exception when insufficient_privilege then perform pg_temp.ok('privacy: without a login social_v2 cannot be called', true); end $$;
reset role;

-- clean up: the test accounts go, and everything they made with them
delete from auth.users where email like 't005%@example.invalid';
select public.k_board_refresh(true);
select n, check_name, ok from k005 order by n;
