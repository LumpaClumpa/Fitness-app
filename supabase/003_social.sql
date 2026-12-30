-- KAJZEN Training Club: friends, leaderboards, feed and duels (0.76)
-- Run once in the Supabase SQL editor, after 002_usernames.sql.
-- Everything goes through the functions below (security definer). The tables themselves are closed to the app:
-- a member can only reach other members through these functions, and only what they chose to show.

create table if not exists public.members (
  user_id uuid primary key references auth.users (id) on delete cascade,
  card_id text not null unique check (card_id ~ '^[a-z0-9]{6,12}$'),
  username text,
  name text not null default '' check (length(name) <= 40),
  w int not null default 0,            -- punches on the card
  total int,                           -- workouts, null when hidden from friends
  since int not null default 2026,
  st int,                              -- weekly streak, null when hidden
  rt int, rd int,                      -- overall rank (tier 0-6, division 1-3), null when hidden
  score real,                          -- overall rank score 0-21 for the boards, null when hidden
  lifts jsonb not null default '{}',   -- { liftId: score } for the lift boards, empty when hidden
  board boolean not null default false,-- on the global boards (public profile with ranks shown)
  live jsonb,                          -- { day, start } while training
  split jsonb,                         -- the active split, when friends may see splits
  profile jsonb,                       -- 0.77: the profile as a friend sees it (only what they chose; never body weight)
  updated_at timestamptz not null default now()
);
alter table public.members add column if not exists profile jsonb;
create table if not exists public.friendships (
  a uuid not null references auth.users (id) on delete cascade,
  b uuid not null references auth.users (id) on delete cascade,
  a_mutes boolean not null default false, b_mutes boolean not null default false,
  at timestamptz not null default now(),
  primary key (a, b), check (a < b)
);
create table if not exists public.friend_requests (
  id uuid primary key default gen_random_uuid(),
  from_id uuid not null references auth.users (id) on delete cascade,
  to_id uuid not null references auth.users (id) on delete cascade,
  at timestamptz not null default now(),
  unique (from_id, to_id), check (from_id <> to_id)
);
create table if not exists public.duels (
  id uuid primary key default gen_random_uuid(),
  a uuid not null references auth.users (id) on delete cascade,   -- who challenged
  b uuid not null references auth.users (id) on delete cascade,
  kind text not null check (kind in ('att', 'str')), lift text, len text not null check (len in ('week', 'month')),
  state text not null default 'invite' check (state in ('invite', 'live', 'done', 'no')),
  start bigint, "end" bigint,                                    -- ms, set when the duel is taken
  a_stat jsonb, b_stat jsonb,                                    -- att: { n, days }, str: { pct } (never weights)
  at timestamptz not null default now()
);
create table if not exists public.feed (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  key text not null, kind text not null check (kind in ('workout', 'rank', 'card')),
  at bigint not null, title text not null default '', sub text not null default '', rank jsonb, card int,
  unique (user_id, key)
);
create table if not exists public.reactions (
  feed_id uuid not null references public.feed (id) on delete cascade,
  user_id uuid not null references auth.users (id) on delete cascade,
  kind text not null check (kind in ('fire', 'strong', 'clap')),
  primary key (feed_id, user_id)
);
alter table public.members enable row level security;
alter table public.friendships enable row level security;
alter table public.friend_requests enable row level security;
alter table public.duels enable row level security;
alter table public.feed enable row level security;
alter table public.reactions enable row level security;
revoke all on public.members, public.friendships, public.friend_requests, public.duels, public.feed, public.reactions from anon, authenticated;

-- helpers
create or replace function public.k_uid_of(card text) returns uuid language sql stable security definer set search_path = '' as $$
  select user_id from public.members where card_id = card $$;
create or replace function public.k_friends(me uuid) returns setof uuid language sql stable security definer set search_path = '' as $$
  select case when a = me then b else a end from public.friendships where a = me or b = me $$;
create or replace function public.k_card(m public.members) returns jsonb language sql immutable set search_path = '' as $$
  select jsonb_build_object('id', m.card_id, 'user', coalesce(m.username, ''), 'name', m.name, 'w', m.w, 'all', m.total, 'since', m.since, 'st', m.st, 'rt', m.rt, 'rd', m.rd,
    'live', m.live, 't', (extract(epoch from m.updated_at) * 1000)::bigint) $$;
revoke all on function public.k_uid_of(text), public.k_friends(uuid), public.k_card(public.members) from public, anon, authenticated;

-- your card and numbers, as the app works them out (only what you let others see); new feed events; your side of your duels
create or replace function public.publish_me(m jsonb, events jsonb default '[]', duel_stats jsonb default '[]') returns void
language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); e jsonb; d jsonb;
begin
  if me is null then raise exception 'not signed in'; end if;
  insert into public.members (user_id, card_id, username, name, w, total, since, st, rt, rd, score, lifts, board, live, split, profile, updated_at)
  values (me, m->>'id', (select username from public.usernames where user_id = me), left(coalesce(m->>'name', ''), 40), coalesce((m->>'w')::int, 0), (m->>'all')::int,
    coalesce((m->>'since')::int, 2026), (m->>'st')::int, (m->>'rt')::int, (m->>'rd')::int, (m->>'score')::real, coalesce(m->'lifts', '{}'), coalesce((m->>'board')::boolean, false),
    case when jsonb_typeof(m->'live') = 'object' then m->'live' end, case when jsonb_typeof(m->'split') = 'object' then m->'split' end, case when jsonb_typeof(m->'profile') = 'object' and length((m->'profile')::text) < 20000 then m->'profile' end, now())
  on conflict (user_id) do update set card_id = excluded.card_id, username = excluded.username, name = excluded.name, w = excluded.w, total = excluded.total, since = excluded.since,
    st = excluded.st, rt = excluded.rt, rd = excluded.rd, score = excluded.score, lifts = excluded.lifts, board = excluded.board, live = excluded.live, split = excluded.split, profile = excluded.profile, updated_at = now();
  for e in select * from jsonb_array_elements(coalesce(events, '[]')) loop
    insert into public.feed (user_id, key, kind, at, title, sub, rank, card)
    values (me, left(e->>'key', 80), e->>'kind', (e->>'at')::bigint, left(coalesce(e->>'title', ''), 80), left(coalesce(e->>'sub', ''), 120), e->'rank', (e->>'card')::int)
    on conflict (user_id, key) do nothing;
  end loop;
  delete from public.feed where user_id = me and at < (extract(epoch from now() - interval '60 days') * 1000)::bigint;
  for d in select * from jsonb_array_elements(coalesce(duel_stats, '[]')) loop
    update public.duels set a_stat = case when a = me then d->'stat' else a_stat end, b_stat = case when b = me then d->'stat' else b_stat end,
      state = case when state = 'live' and "end" < (extract(epoch from now()) * 1000)::bigint then 'done' else state end
    where id = (d->>'id')::uuid and (a = me or b = me) and state in ('live', 'done');
  end loop;
end $$;

-- everything the app shows about other people, in the shape of NET.data
create or replace function public.social() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare me uuid := auth.uid(); res jsonb; fr uuid[]; nowms bigint := (extract(epoch from now()) * 1000)::bigint;
begin
  if me is null then raise exception 'not signed in'; end if;
  select coalesce(array_agg(f), '{}') into fr from public.k_friends(me) f;
  res := jsonb_build_object(
    'friends', coalesce((select jsonb_agg(public.k_card(m) || jsonb_build_object('profile', m.profile)) from public.members m where m.user_id = any(fr)), '[]'),
    'requests', coalesce((select jsonb_agg(jsonb_build_object('id', r.id, 'from', public.k_card(m), 'at', (extract(epoch from r.at) * 1000)::bigint))
      from public.friend_requests r join public.members m on m.user_id = r.from_id where r.to_id = me), '[]'),
    'duels', coalesce((select jsonb_agg(jsonb_build_object('id', d.id, 'kind', d.kind, 'lift', d.lift, 'len', d.len, 'start', coalesce(d.start, (extract(epoch from d.at) * 1000)::bigint),
        'end', coalesce(d."end", 0), 'state', case when d.state = 'live' and d."end" < nowms then 'done' else d.state end, 'by', case when d.a = me then 'me' else 'them' end,
        'friend', public.k_card(m), 'them', case when d.kind = 'str' then jsonb_build_object('from', 100, 'to', 100 + coalesce(((case when d.a = me then d.b_stat else d.a_stat end)->>'pct')::real, 0))
          else coalesce(case when d.a = me then d.b_stat else d.a_stat end, '{"n":0,"days":[]}') end))
      from public.duels d join public.members m on m.user_id = case when d.a = me then d.b else d.a end
      where (d.a = me or d.b = me) and d.state <> 'no' and d.at > now() - interval '60 days'), '[]'),
    'feed', coalesce((select jsonb_agg(x order by (x->>'at')::bigint desc) from (select jsonb_build_object('id', p.id, 'friend', public.k_card(m), 'kind', p.kind, 'at', p.at, 'title', p.title, 'sub', p.sub,
        'rank', p.rank, 'card', p.card,
        'reacts', jsonb_build_object('fire', (select count(*) from public.reactions r where r.feed_id = p.id and r.kind = 'fire'), 'strong', (select count(*) from public.reactions r where r.feed_id = p.id and r.kind = 'strong'), 'clap', (select count(*) from public.reactions r where r.feed_id = p.id and r.kind = 'clap')),
        'mine', (select r.kind from public.reactions r where r.feed_id = p.id and r.user_id = me)) x
      from public.feed p join public.members m on m.user_id = p.user_id
      where p.user_id = any(fr) and not exists (select 1 from public.friendships f where ((f.a = me and f.b = p.user_id and f.a_mutes) or (f.b = me and f.a = p.user_id and f.b_mutes)))
      order by p.at desc limit 60) q), '[]'),
    'together', null,
    'splits', '{}'::jsonb,
    'board', jsonb_build_object('global', public.k_boards(me, false), 'friends', public.k_boards(me, true)));
  return res;
end $$;

-- the boards: overall, streak and one per lift. Global: members who show their ranks publicly. Friends: you and your friends.
create or replace function public.k_board_list(me uuid, ids uuid[], key text) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare res jsonb; mine jsonb; total int;
begin
  if key = 'streak' then
    with l as (select m.user_id, m.name, m.username, m.st as n, m.w, rank() over (order by m.st desc) as pos from public.members m where m.user_id = any(ids) and coalesce(m.st, 0) > 0)
    select coalesce(jsonb_agg(jsonb_build_object('name', coalesce(nullif(l.name, ''), '@' || l.username), 'n', l.n, 'w', l.w, 'pos', l.pos, 'you', l.user_id = me) order by l.pos) filter (where l.pos <= 50), '[]'),
      (select jsonb_build_object('pos', x.pos, 'n', x.n) from l x where x.user_id = me), count(*) into res, mine, total from l;
  else
    with l as (select m.user_id, m.name, m.username, m.w, m.card_id, (case when key = 'overall' then m.score else (m.lifts->>key)::real end) as score from public.members m where m.user_id = any(ids)),
      r as (select *, rank() over (order by score desc) as pos from l where score is not null)
    select coalesce(jsonb_agg(jsonb_build_object('name', coalesce(nullif(r.name, ''), '@' || r.username), 'score', r.score, 'pos', r.pos, 'w', r.w, 'id', r.card_id, 'you', r.user_id = me) order by r.pos) filter (where r.pos <= 50), '[]'),
      (select jsonb_build_object('pos', x.pos, 'score', x.score) from r x where x.user_id = me), count(*) into res, mine, total from r;
  end if;
  return jsonb_build_object('entries', res, 'me', mine, 'total', total);
end $$;
create or replace function public.k_boards(me uuid, friends boolean) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare ids uuid[]; out jsonb := '{}'; k text;
begin
  if friends then select array_append(coalesce(array_agg(f), '{}'), me) into ids from public.k_friends(me) f;
  else select coalesce(array_agg(user_id), '{}') into ids from public.members where board or user_id = me; end if;
  out := jsonb_build_object('overall', public.k_board_list(me, ids, 'overall'), 'streak', public.k_board_list(me, ids, 'streak'));
  for k in select distinct jsonb_object_keys(lifts) from public.members where user_id = any(ids) loop
    out := out || jsonb_build_object(k, public.k_board_list(me, ids, k));
  end loop;
  return out;
end $$;
revoke all on function public.k_board_list(uuid, uuid[], text), public.k_boards(uuid, boolean) from public, anon, authenticated;

-- find people by username (the start of it), up to 10, never yourself
create or replace function public.search_users(q text) returns jsonb language sql stable security definer set search_path = '' as $$
  select coalesce(jsonb_agg(jsonb_build_object('id', m.card_id, 'user', m.username, 'name', m.name, 'w', m.w, 'rt', m.rt, 'rd', m.rd)), '[]')
  from (select * from public.members where auth.uid() is not null and username like replace(replace(lower(left(q, 20)), '%', ''), '_', '\_') || '%' and user_id <> auth.uid() order by username limit 10) m $$;

-- ask to be friends with a card id or username. Asking someone who already asked you makes you friends at once
create or replace function public.friend_ask(who text) returns text language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); them uuid;
begin
  if me is null then raise exception 'not signed in'; end if;
  select user_id into them from public.members where card_id = who or username = lower(ltrim(who, '@')) limit 1;
  if them is null or them = me then return 'none'; end if;
  if exists (select 1 from public.friendships where a = least(me, them) and b = greatest(me, them)) then return 'friends'; end if;
  if exists (select 1 from public.friend_requests where from_id = them and to_id = me) then
    delete from public.friend_requests where (from_id = them and to_id = me) or (from_id = me and to_id = them);
    insert into public.friendships (a, b) values (least(me, them), greatest(me, them)) on conflict do nothing; return 'friends';
  end if;
  insert into public.friend_requests (from_id, to_id) values (me, them) on conflict do nothing; return 'asked';
end $$;
create or replace function public.friend_answer(req uuid, yes boolean) returns void language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); them uuid;
begin
  delete from public.friend_requests where id = req and to_id = me returning from_id into them;
  if yes and them is not null then insert into public.friendships (a, b) values (least(me, them), greatest(me, them)) on conflict do nothing; end if;
end $$;
create or replace function public.friend_remove(card text) returns void language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); them uuid := public.k_uid_of(card);
begin delete from public.friendships where a = least(me, them) and b = greatest(me, them); end $$;
create or replace function public.friend_mute(card text) returns void language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); them uuid := public.k_uid_of(card);
begin update public.friendships set a_mutes = case when a = me then true else a_mutes end, b_mutes = case when b = me then true else b_mutes end where a = least(me, them) and b = greatest(me, them); end $$;
-- a friend's split, when they let friends see it
create or replace function public.friend_split(card text) returns jsonb language sql stable security definer set search_path = '' as $$
  select m.split from public.members m where m.card_id = card and m.user_id in (select public.k_friends(auth.uid())) $$;

-- duels
create or replace function public.duel_new(card text, kind text, lift text, len text) returns uuid language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); them uuid := public.k_uid_of(card); id uuid;
begin
  if them is null or them not in (select public.k_friends(me)) then raise exception 'not a friend'; end if;
  insert into public.duels (a, b, kind, lift, len) values (me, them, kind, case when kind = 'str' then lift end, len) returning duels.id into id; return id;
end $$;
create or replace function public.duel_answer(duel uuid, yes boolean) returns void language plpgsql security definer set search_path = '' as $$
declare nowms bigint := (extract(epoch from now()) * 1000)::bigint;
begin
  update public.duels set state = case when yes then 'live' else 'no' end, start = case when yes then nowms end,
    "end" = case when yes then nowms + (case when len = 'month' then 30 else 7 end) * 86400000 end
  where id = duel and b = auth.uid() and state = 'invite';
end $$;
create or replace function public.feed_react(item uuid, kind text) returns void language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid();
begin
  if not exists (select 1 from public.feed p where p.id = item and p.user_id in (select public.k_friends(me))) then return; end if;
  delete from public.reactions where feed_id = item and user_id = me;
  if kind is not null then insert into public.reactions (feed_id, user_id, kind) values (item, me, kind); end if;
end $$;

revoke all on function public.publish_me(jsonb, jsonb, jsonb), public.social(), public.search_users(text), public.friend_ask(text), public.friend_answer(uuid, boolean),
  public.friend_remove(text), public.friend_mute(text), public.friend_split(text), public.duel_new(text, text, text, text), public.duel_answer(uuid, boolean), public.feed_react(uuid, text) from public, anon;
grant execute on function public.publish_me(jsonb, jsonb, jsonb), public.social(), public.search_users(text), public.friend_ask(text), public.friend_answer(uuid, boolean),
  public.friend_remove(text), public.friend_mute(text), public.friend_split(text), public.duel_new(text, text, text, text), public.duel_answer(uuid, boolean), public.feed_react(uuid, text) to authenticated;
