-- KAJZEN Training Club: a lighter server (0.80)
-- Run in the Supabase SQL editor, after 003_social.sql. Safe to run again: it only adds, and replaces functions with the same name.
-- What it does (see docs/SERVER.md, "Hastighed (005_speed.sql)"):
--   1. Indexes for the lookups the functions make.
--   2. A stamp per member that moves only when something they can see changes (triggers). social_v2(known) answers {same: true} when it has not.
--   3. publish_me writes only what really changed (old apps keep calling it the same way).
--   4. The global leaderboards are worked out once for everyone, at most every 3 minutes, and kept in a table.
--   5. social_v2(known, boards): the same shape as social(), plus stamp and reacted; boards only when asked; reactions counted in one query.
--   6. Limits against spam on friend_ask, feed_react, duel_new and search_users (error code KZ429, message "rate_limited").
-- social() from 003 is not changed: phones with an older app keep working.

-- ---------- 1. indexes ----------
create index if not exists friendships_b_idx on public.friendships (b);                  -- k_friends: "a = me or b = me" (a is covered by the primary key)
create index if not exists friend_requests_to_idx on public.friend_requests (to_id);      -- requests to you (from_id is covered by unique (from_id, to_id))
create index if not exists duels_a_idx on public.duels (a, at desc);
create index if not exists duels_b_idx on public.duels (b, at desc);
create index if not exists feed_user_at_idx on public.feed (user_id, at desc);           -- friends' feed, newest first, and the 60-day clean-up
create index if not exists reactions_user_idx on public.reactions (user_id);              -- (feed_id is covered by the primary key (feed_id, user_id))
create index if not exists members_board_score_idx on public.members (score desc) where board;
create index if not exists members_username_idx on public.members (username text_pattern_ops); -- search_users: username like 'abc%'

-- ---------- 2. the stamp: one number per member that moves when something they see changes ----------
create sequence if not exists public.k_stamp_seq;
create table if not exists public.k_changes (
  user_id uuid primary key references auth.users (id) on delete cascade,
  stamp bigint not null
);
alter table public.k_changes enable row level security;
revoke all on public.k_changes from anon, authenticated;
revoke all on sequence public.k_stamp_seq from public, anon, authenticated;

-- move the stamp of these members (never of an account that is being deleted)
create or replace function public.k_bump(ids uuid[]) returns void language sql security definer set search_path = '' as $$
  insert into public.k_changes (user_id, stamp)
  select u, nextval('public.k_stamp_seq') from (select distinct u from unnest(ids) u where u is not null) x
  where exists (select 1 from auth.users au where au.id = x.u)
  on conflict (user_id) do update set stamp = excluded.stamp $$;
-- who sees a member's card: friends, people with a request between you, and duel partners of the last 60 days
create or replace function public.k_related(who uuid) returns uuid[] language sql stable security definer set search_path = '' as $$
  select coalesce(array_agg(distinct u), '{}') from (
    select case when f.a = who then f.b else f.a end as u from public.friendships f where f.a = who or f.b = who
    union all select r.to_id from public.friend_requests r where r.from_id = who
    union all select r.from_id from public.friend_requests r where r.to_id = who
    union all select case when d.a = who then d.b else d.a end from public.duels d where (d.a = who or d.b = who) and d.at > now() - interval '60 days') x $$;

create or replace function public.k_trg_members() returns trigger language plpgsql security definer set search_path = '' as $$
begin
  perform public.k_bump(public.k_related(case when tg_op = 'DELETE' then old.user_id else new.user_id end));
  return null;
end $$;
create or replace function public.k_trg_pair() returns trigger language plpgsql security definer set search_path = '' as $$
declare r record;
begin
  if tg_op = 'DELETE' then r := old; else r := new; end if;
  if tg_table_name = 'friendships' or tg_table_name = 'duels' then perform public.k_bump(array[r.a, r.b]);
  elsif tg_table_name = 'friend_requests' then perform public.k_bump(array[r.from_id, r.to_id]); end if;
  return null;
end $$;
create or replace function public.k_trg_feed() returns trigger language plpgsql security definer set search_path = '' as $$
declare who uuid := case when tg_op = 'DELETE' then old.user_id else new.user_id end;
begin
  perform public.k_bump(array_append(array(select public.k_friends(who)), who));
  return null;
end $$;
create or replace function public.k_trg_reactions() returns trigger language plpgsql security definer set search_path = '' as $$
declare item uuid := case when tg_op = 'DELETE' then old.feed_id else new.feed_id end; poster uuid;
begin
  select p.user_id into poster from public.feed p where p.id = item;
  if poster is not null then perform public.k_bump(array_append(array(select public.k_friends(poster)), poster)); end if;
  return null;
end $$;

drop trigger if exists k_changes_members on public.members;
create trigger k_changes_members after insert or delete on public.members for each row execute function public.k_trg_members();
drop trigger if exists k_changes_members_upd on public.members;
create trigger k_changes_members_upd after update on public.members for each row when (old.* is distinct from new.*) execute function public.k_trg_members();
drop trigger if exists k_changes_friendships on public.friendships;
create trigger k_changes_friendships after insert or update or delete on public.friendships for each row execute function public.k_trg_pair();
drop trigger if exists k_changes_requests on public.friend_requests;
create trigger k_changes_requests after insert or update or delete on public.friend_requests for each row execute function public.k_trg_pair();
drop trigger if exists k_changes_duels on public.duels;
create trigger k_changes_duels after insert or delete on public.duels for each row execute function public.k_trg_pair();
drop trigger if exists k_changes_duels_upd on public.duels;
create trigger k_changes_duels_upd after update on public.duels for each row when (old.* is distinct from new.*) execute function public.k_trg_pair();
drop trigger if exists k_changes_feed on public.feed;
create trigger k_changes_feed after insert or delete on public.feed for each row execute function public.k_trg_feed();
drop trigger if exists k_changes_reactions on public.reactions;
create trigger k_changes_reactions after insert or delete on public.reactions for each row execute function public.k_trg_reactions();

-- ---------- 3. publish_me: the same call as in 003, but a row is only written when a value changed ----------
create or replace function public.publish_me(m jsonb, events jsonb default '[]', duel_stats jsonb default '[]') returns void
language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); e jsonb; d jsonb; nowms bigint := (extract(epoch from now()) * 1000)::bigint;
begin
  if me is null then raise exception 'not signed in'; end if;
  insert into public.members as t (user_id, card_id, username, name, w, total, since, st, rt, rd, score, lifts, board, live, split, profile, updated_at)
  values (me, m->>'id', (select username from public.usernames where user_id = me), left(coalesce(m->>'name', ''), 40), coalesce((m->>'w')::int, 0), (m->>'all')::int,
    coalesce((m->>'since')::int, 2026), (m->>'st')::int, (m->>'rt')::int, (m->>'rd')::int, (m->>'score')::real, coalesce(m->'lifts', '{}'), coalesce((m->>'board')::boolean, false),
    case when jsonb_typeof(m->'live') = 'object' then m->'live' end, case when jsonb_typeof(m->'split') = 'object' then m->'split' end, case when jsonb_typeof(m->'profile') = 'object' and length((m->'profile')::text) < 20000 then m->'profile' end, now())
  on conflict (user_id) do update set card_id = excluded.card_id, username = excluded.username, name = excluded.name, w = excluded.w, total = excluded.total, since = excluded.since,
    st = excluded.st, rt = excluded.rt, rd = excluded.rd, score = excluded.score, lifts = excluded.lifts, board = excluded.board, live = excluded.live, split = excluded.split, profile = excluded.profile, updated_at = now()
  where (t.card_id, t.username, t.name, t.w, t.total, t.since, t.st, t.rt, t.rd, t.score, t.lifts, t.board, t.live, t.split, t.profile)
    is distinct from (excluded.card_id, excluded.username, excluded.name, excluded.w, excluded.total, excluded.since, excluded.st, excluded.rt, excluded.rd, excluded.score, excluded.lifts, excluded.board, excluded.live, excluded.split, excluded.profile);
  for e in select * from jsonb_array_elements(coalesce(events, '[]')) loop
    insert into public.feed (user_id, key, kind, at, title, sub, rank, card)
    values (me, left(e->>'key', 80), e->>'kind', (e->>'at')::bigint, left(coalesce(e->>'title', ''), 80), left(coalesce(e->>'sub', ''), 120), e->'rank', (e->>'card')::int)
    on conflict (user_id, key) do nothing;
  end loop;
  delete from public.feed where user_id = me and at < (extract(epoch from now() - interval '60 days') * 1000)::bigint;
  for d in select * from jsonb_array_elements(coalesce(duel_stats, '[]')) loop
    update public.duels set a_stat = case when a = me then d->'stat' else a_stat end, b_stat = case when b = me then d->'stat' else b_stat end,
      state = case when state = 'live' and "end" < nowms then 'done' else state end
    where id = (d->>'id')::uuid and (a = me or b = me) and state in ('live', 'done')
      and ((a = me and a_stat is distinct from d->'stat') or (b = me and b_stat is distinct from d->'stat') or (state = 'live' and "end" < nowms));
  end loop;
end $$;

-- ---------- 4. the global boards, once for everyone ----------
create table if not exists public.k_board_meta (id int primary key default 1 check (id = 1), at timestamptz not null);
create table if not exists public.k_board_cache (key text primary key, entries jsonb not null, total int not null);
create table if not exists public.k_board_pos (                 -- every member's place on each board (among the members on the global boards)
  user_id uuid not null references auth.users (id) on delete cascade, key text not null,
  val real not null, pos int not null, board boolean not null, primary key (user_id, key)
);
alter table public.k_board_meta enable row level security;
alter table public.k_board_cache enable row level security;
alter table public.k_board_pos enable row level security;
revoke all on public.k_board_meta, public.k_board_cache, public.k_board_pos from anon, authenticated;

create or replace function public.k_board_entry(m public.members, key text, val real, pos int) returns jsonb language sql immutable set search_path = '' as $$
  select case when key = 'streak'
    then jsonb_build_object('name', coalesce(nullif(m.name, ''), '@' || m.username), 'n', val::int, 'w', m.w, 'pos', pos, 'id', m.card_id, 'you', false)
    else jsonb_build_object('name', coalesce(nullif(m.name, ''), '@' || m.username), 'score', val, 'pos', pos, 'w', m.w, 'id', m.card_id, 'you', false) end $$;

-- work the boards out again when they are older than 3 minutes (one caller does it; the others read the copy there is)
create or replace function public.k_board_refresh(force boolean default false) returns void language plpgsql security definer set search_path = '' as $$
begin
  if not force and exists (select 1 from public.k_board_meta where id = 1 and at > now() - interval '3 minutes') then return; end if;
  if not pg_try_advisory_xact_lock(4207005) then return; end if;
  if not force and exists (select 1 from public.k_board_meta where id = 1 and at > now() - interval '3 minutes') then return; end if;
  delete from public.k_board_pos where true;
  insert into public.k_board_pos (user_id, key, val, board, pos)
  with v as (
    select m.user_id, 'overall'::text as key, m.score as val, m.board from public.members m where m.score is not null
    union all select m.user_id, 'streak', m.st::real, m.board from public.members m where coalesce(m.st, 0) > 0
    union all select m.user_id, l.key, (l.value #>> '{}')::real, m.board from public.members m, jsonb_each(m.lifts) l where jsonb_typeof(l.value) = 'number')
  select user_id, key, val, board,
    1 + count(*) filter (where board) over (partition by key order by val desc range between unbounded preceding and current row exclude group) -- board members strictly ahead
  from v;
  delete from public.k_board_cache where true;
  insert into public.k_board_cache (key, entries, total)
  select p.key, coalesce(jsonb_agg(public.k_board_entry(m, p.key, p.val, p.pos) order by p.pos, m.card_id) filter (where p.pos <= 50), '[]'), count(*)
  from public.k_board_pos p join public.members m on m.user_id = p.user_id where p.board group by p.key;
  insert into public.k_board_meta (id, at) values (1, now()) on conflict (id) do update set at = excluded.at;
end $$;

-- the global boards as you see them: the shared copy, with your own place worked out now from your card
-- (with you marked, or put in when your ranks are not public, as in 003)
create or replace function public.k_boards_global(me uuid) returns jsonb language plpgsql security definer set search_path = '' as $$
declare out jsonb := '{}'; r record; mm public.members; ents jsonb; vk text; myval real; mypos int; incache boolean;
begin
  perform public.k_board_refresh(false);
  select * into mm from public.members where user_id = me;
  for r in
    select c.key, c.entries, c.total from public.k_board_cache c
    union all select k, '[]'::jsonb, 0 from unnest(array['overall', 'streak']) k where not exists (select 1 from public.k_board_cache c where c.key = k)
    union all select l.key, '[]'::jsonb, 0 from jsonb_each(coalesce(mm.lifts, '{}')) l
      where jsonb_typeof(l.value) = 'number' and l.key not in ('overall', 'streak') and not exists (select 1 from public.k_board_cache c where c.key = l.key)
  loop
    vk := case when r.key = 'streak' then 'n' else 'score' end;
    myval := case when mm.user_id is null then null when r.key = 'overall' then mm.score when r.key = 'streak' then nullif(coalesce(mm.st, 0), 0)::real
      when jsonb_typeof(mm.lifts->r.key) = 'number' then (mm.lifts->>r.key)::real end;
    incache := exists (select 1 from public.k_board_pos p where p.user_id = me and p.key = r.key and p.board);
    -- your entry in the shared copy, if any, goes: it is put back below as it is now
    select coalesce(jsonb_agg(x.e order by x.o), '[]') into ents from jsonb_array_elements(r.entries) with ordinality x(e, o) where mm.user_id is null or x.e->>'id' is distinct from mm.card_id;
    if myval is null then
      out := out || jsonb_build_object(r.key, jsonb_build_object('entries', ents, 'me', null, 'total', r.total - case when incache then 1 else 0 end));
      continue;
    end if;
    select 1 + count(*) into mypos from public.k_board_pos p where p.key = r.key and p.board and p.val > myval and p.user_id <> me;
    select coalesce(jsonb_agg(e order by (e->>'pos')::int, o), '[]') into ents from (
      select case when (x.e->>vk)::real < myval then jsonb_set(x.e, '{pos}', to_jsonb((x.e->>'pos')::int + 1)) else x.e end as e, x.o from jsonb_array_elements(ents) with ordinality x(e, o)
      union all select jsonb_set(public.k_board_entry(mm, r.key, myval, mypos), '{you}', 'true'), 0 where mypos <= 50) y
    where (e->>'pos')::int <= 50;
    out := out || jsonb_build_object(r.key, jsonb_build_object('entries', ents,
      'me', jsonb_build_object('pos', mypos, vk, case when r.key = 'streak' then to_jsonb(myval::int) else to_jsonb(myval) end), 'total', r.total + case when incache then 0 else 1 end));
  end loop;
  return out;
end $$;
create index if not exists k_board_pos_key_idx on public.k_board_pos (key, val desc) where board;

-- ---------- 6. limits against spam ----------
create table if not exists public.k_hits (user_id uuid not null references auth.users (id) on delete cascade, kind text not null, target text, at timestamptz not null default now());
create index if not exists k_hits_idx on public.k_hits (user_id, kind, at desc);
alter table public.k_hits enable row level security;
revoke all on public.k_hits from anon, authenticated;
-- at most n in the window (for one target when it is given), else the error KZ429 "rate_limited"
create or replace function public.k_limit(me uuid, what text, tgt text, win interval, n int) returns void language plpgsql security definer set search_path = '' as $$
begin
  if (select count(*) from public.k_hits h where h.user_id = me and h.kind = what and h.at > now() - win and (tgt is null or h.target = tgt)) >= n then
    raise exception 'rate_limited' using errcode = 'KZ429', hint = what;
  end if;
end $$;
create or replace function public.k_hit(me uuid, what text, tgt text) returns void language sql security definer set search_path = '' as $$
  delete from public.k_hits where user_id = me and kind = what and at < now() - interval '2 days';
  insert into public.k_hits (user_id, kind, target) values (me, what, tgt) $$;

-- friend_ask: as in 003; a new request counts: 30 a day, and the same person at most once in 10 minutes and 3 times a day
create or replace function public.friend_ask(who text) returns text language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); them uuid;
begin
  if me is null then raise exception 'not signed in'; end if;
  perform public.k_limit(me, 'ask_any', null, interval '1 hour', 120);
  perform public.k_hit(me, 'ask_any', null);
  select user_id into them from public.members where card_id = who or username = lower(ltrim(who, '@')) limit 1;
  if them is null or them = me then return 'none'; end if;
  if exists (select 1 from public.friendships where a = least(me, them) and b = greatest(me, them)) then return 'friends'; end if;
  if exists (select 1 from public.friend_requests where from_id = them and to_id = me) then
    delete from public.friend_requests where (from_id = them and to_id = me) or (from_id = me and to_id = them);
    insert into public.friendships (a, b) values (least(me, them), greatest(me, them)) on conflict do nothing; return 'friends';
  end if;
  if exists (select 1 from public.friend_requests where from_id = me and to_id = them) then return 'asked'; end if;
  perform public.k_limit(me, 'ask', null, interval '1 day', 30);
  perform public.k_limit(me, 'ask', them::text, interval '10 minutes', 1);
  perform public.k_limit(me, 'ask', them::text, interval '1 day', 3);
  insert into public.friend_requests (from_id, to_id) values (me, them) on conflict do nothing;
  perform public.k_hit(me, 'ask', them::text);
  return 'asked';
end $$;
-- feed_react: as in 003; at most 6 changes a minute on one post and 120 an hour in all
create or replace function public.feed_react(item uuid, kind text) returns void language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid();
begin
  if not exists (select 1 from public.feed p where p.id = item and p.user_id in (select public.k_friends(me))) then return; end if;
  if (select r.kind from public.reactions r where r.feed_id = item and r.user_id = me) is not distinct from feed_react.kind then return; end if; -- nothing changes
  perform public.k_limit(me, 'react', item::text, interval '1 minute', 6);
  perform public.k_limit(me, 'react', null, interval '1 hour', 120);
  delete from public.reactions where feed_id = item and user_id = me;
  if kind is not null then insert into public.reactions (feed_id, user_id, kind) values (item, me, kind); end if;
  perform public.k_hit(me, 'react', item::text);
end $$;
-- duel_new: as in 003; at most 10 challenges a day, 3 to the same friend
create or replace function public.duel_new(card text, kind text, lift text, len text) returns uuid language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); them uuid := public.k_uid_of(card); id uuid;
begin
  if them is null or them not in (select public.k_friends(me)) then raise exception 'not a friend'; end if;
  perform public.k_limit(me, 'duel', null, interval '1 day', 10);
  perform public.k_limit(me, 'duel', them::text, interval '1 day', 3);
  insert into public.duels (a, b, kind, lift, len) values (me, them, kind, case when kind = 'str' then lift end, len) returning duels.id into id;
  perform public.k_hit(me, 'duel', them::text);
  return id;
end $$;
-- search_users: as in 003; at most 30 searches a minute
create or replace function public.search_users(q text) returns jsonb language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); res jsonb;
begin
  if me is null then return '[]'::jsonb; end if;
  perform public.k_limit(me, 'search', null, interval '1 minute', 30);
  perform public.k_hit(me, 'search', null);
  select coalesce(jsonb_agg(jsonb_build_object('id', m.card_id, 'user', m.username, 'name', m.name, 'w', m.w, 'rt', m.rt, 'rd', m.rd)), '[]') into res
  from (select * from public.members where username like replace(replace(lower(left(q, 20)), '%', ''), '_', '\_') || '%' and user_id <> me order by username limit 10) m;
  return res;
end $$;

-- ---------- 5. social_v2 ----------
-- known: the stamp from your last answer. When nothing you see has changed since, the answer is {same: true, stamp} (and the boards, when asked).
-- boards: send the leaderboards (global from the shared copy, friends worked out now). Otherwise the answer has no board.
create or replace function public.social_v2(known bigint default null, boards boolean default true) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); stp bigint; res jsonb; fr uuid[]; muted uuid[]; nowms bigint := (extract(epoch from now()) * 1000)::bigint;
begin
  if me is null then raise exception 'not signed in'; end if;
  select c.stamp into stp from public.k_changes c where c.user_id = me;
  if stp is null then
    insert into public.k_changes (user_id, stamp) values (me, nextval('public.k_stamp_seq'))
    on conflict (user_id) do update set stamp = public.k_changes.stamp returning stamp into stp;
  end if;
  if known is not null and known = stp then
    res := jsonb_build_object('same', true, 'stamp', stp);
    if boards then res := res || jsonb_build_object('board', jsonb_build_object('global', public.k_boards_global(me), 'friends', public.k_boards(me, true))); end if;
    return res;
  end if;
  select coalesce(array_agg(f), '{}') into fr from public.k_friends(me) f;
  select coalesce(array_agg(case when f.a = me then f.b else f.a end), '{}') into muted from public.friendships f where (f.a = me and f.a_mutes) or (f.b = me and f.b_mutes);
  res := jsonb_build_object(
    'stamp', stp,
    'friends', coalesce((select jsonb_agg(public.k_card(m) || jsonb_build_object('profile', m.profile)) from public.members m where m.user_id = any(fr)), '[]'),
    'requests', coalesce((select jsonb_agg(jsonb_build_object('id', r.id, 'from', public.k_card(m), 'at', (extract(epoch from r.at) * 1000)::bigint))
      from public.friend_requests r join public.members m on m.user_id = r.from_id where r.to_id = me), '[]'),
    'duels', coalesce((select jsonb_agg(jsonb_build_object('id', d.id, 'kind', d.kind, 'lift', d.lift, 'len', d.len, 'start', coalesce(d.start, (extract(epoch from d.at) * 1000)::bigint),
        'end', coalesce(d."end", 0), 'state', case when d.state = 'live' and d."end" < nowms then 'done' else d.state end, 'by', case when d.a = me then 'me' else 'them' end,
        'friend', public.k_card(m), 'them', case when d.kind = 'str' then jsonb_build_object('from', 100, 'to', 100 + coalesce(((case when d.a = me then d.b_stat else d.a_stat end)->>'pct')::real, 0))
          else coalesce(case when d.a = me then d.b_stat else d.a_stat end, '{"n":0,"days":[]}') end))
      from public.duels d join public.members m on m.user_id = case when d.a = me then d.b else d.a end
      where (d.a = me or d.b = me) and d.state <> 'no' and d.at > now() - interval '60 days'), '[]'),
    'feed', coalesce((
      with posts as (select p.* from public.feed p where p.user_id = any(fr) and not (p.user_id = any(muted)) order by p.at desc limit 60),
        rc as (select r.feed_id, count(*) filter (where r.kind = 'fire') as fire, count(*) filter (where r.kind = 'strong') as strong, count(*) filter (where r.kind = 'clap') as clap,
          max(r.kind) filter (where r.user_id = me) as mine from public.reactions r join posts on posts.id = r.feed_id group by r.feed_id)
      select jsonb_agg(jsonb_build_object('id', p.id, 'friend', public.k_card(m), 'kind', p.kind, 'at', p.at, 'title', p.title, 'sub', p.sub, 'rank', p.rank, 'card', p.card,
          'reacts', jsonb_build_object('fire', coalesce(rc.fire, 0), 'strong', coalesce(rc.strong, 0), 'clap', coalesce(rc.clap, 0)), 'mine', rc.mine) order by p.at desc)
      from posts p join public.members m on m.user_id = p.user_id left join rc on rc.feed_id = p.id), '[]'),
    'reacted', coalesce((select jsonb_agg(jsonb_build_object('post', p.id, 'key', p.key, 'title', p.title, 'friend', public.k_card(m)) order by p.at desc)
      from public.feed p join public.reactions r on r.feed_id = p.id join public.members m on m.user_id = r.user_id
      where p.user_id = me and r.user_id <> me and r.user_id = any(fr)), '[]'),
    'together', null,
    'splits', '{}'::jsonb);
  if boards then res := res || jsonb_build_object('board', jsonb_build_object('global', public.k_boards_global(me), 'friends', public.k_boards(me, true))); end if;
  return res;
end $$;

-- ---------- who may call what (as in 003: the app only reaches the functions, and only when signed in) ----------
revoke all on function public.k_bump(uuid[]), public.k_related(uuid), public.k_trg_members(), public.k_trg_pair(), public.k_trg_feed(), public.k_trg_reactions(),
  public.k_board_entry(public.members, text, real, int), public.k_board_refresh(boolean), public.k_boards_global(uuid),
  public.k_limit(uuid, text, text, interval, int), public.k_hit(uuid, text, text) from public, anon, authenticated;
revoke all on function public.social_v2(bigint, boolean), public.publish_me(jsonb, jsonb, jsonb), public.friend_ask(text), public.feed_react(uuid, text),
  public.duel_new(text, text, text, text), public.search_users(text) from public, anon;
grant execute on function public.social_v2(bigint, boolean), public.publish_me(jsonb, jsonb, jsonb), public.friend_ask(text), public.feed_react(uuid, text),
  public.duel_new(text, text, text, text), public.search_users(text) to authenticated;

-- the boards once now, so the first caller does not wait
select public.k_board_refresh(true);
