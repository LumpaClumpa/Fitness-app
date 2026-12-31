-- KAJZEN Training Club: train together, with weights only when the owner shares them (0.80)
-- Run in the Supabase SQL editor after 003_social.sql. It works the same before or after 005_speed.sql.
-- It only adds (one table and a few functions) and can be run more than once.
--
-- Rules:
--  · Each person has at most one row: who they train with now, and their workout as a short line
--    (exercise, sets, reps, which set is done). The weight is only stored when the owner turned on
--    "Show my weights", and it is removed from the row as soon as it is turned off.
--  · A friend reads the line only while you are friends and train together now: both rows point at each other.
--  · When the workout ends the line is deleted and only a short summary is kept (time, sets, and volume and
--    best lift only when shared), until the friend has seen it. Every row is gone after 6 hours at the latest.
--  · Nothing here goes into members.live, so a weight never reaches the friends list (k_card).

create table if not exists public.k_together (
  user_id uuid primary key references auth.users (id) on delete cascade,
  friend uuid not null references auth.users (id) on delete cascade,
  start bigint not null default 0,          -- when the owner's workout started (ms)
  share boolean not null default false,     -- the owner shows the weights
  met boolean not null default false,       -- the friend trained together with the owner in this workout
  line jsonb not null default '{}',         -- the workout now (see k_tog_clean), '{}' once it ended
  done jsonb,                               -- the summary once the workout ended (see k_tog_sum)
  at timestamptz not null default now(),
  check (user_id <> friend)
);
create index if not exists k_together_friend on public.k_together (friend);
alter table public.k_together enable row level security;
revoke all on public.k_together from public, anon, authenticated;

-- the line as the app sends it, with only known fields; kg only when shared
-- { day, cur, set, resting, ex: [{ id, s: [{ r, kg, d, w }] }] }  (r: reps, d: done, w: warm-up)
create or replace function public.k_tog_clean(l jsonb, share boolean) returns jsonb language sql immutable set search_path = '' as $$
  select case when jsonb_typeof(l) <> 'object' then '{}'::jsonb else jsonb_strip_nulls(jsonb_build_object(
    'day', left(coalesce(l->>'day', ''), 60),
    'cur', case when jsonb_typeof(l->'cur') = 'number' then least(greatest((l->>'cur')::numeric, -1), 40)::int end,
    'set', case when jsonb_typeof(l->'set') = 'number' then least(greatest((l->>'set')::numeric, 0), 40)::int end,
    'resting', (l->'resting') = 'true'::jsonb,
    'ex', coalesce((select jsonb_agg(jsonb_build_object('id', left(coalesce(e->>'id', ''), 40),
        's', coalesce((select jsonb_agg(jsonb_strip_nulls(jsonb_build_object(
            'r', case when jsonb_typeof(s->'r') = 'number' then least(greatest((s->>'r')::numeric, 0), 9999) end,
            'kg', case when share and jsonb_typeof(s->'kg') = 'number' then round(least(greatest((s->>'kg')::numeric, -1000), 2000), 2) end,
            'd', case when (s->'d') = 'true'::jsonb then true end,
            'w', case when (s->'w') = 'true'::jsonb then true end)) order by j)
          from jsonb_array_elements(case when jsonb_typeof(e->'s') = 'array' then e->'s' else '[]'::jsonb end) with ordinality y(s, j)
          where j <= 30 and jsonb_typeof(s) = 'object'), '[]'::jsonb)) order by i)
      from jsonb_array_elements(case when jsonb_typeof(l->'ex') = 'array' then l->'ex' else '[]'::jsonb end) with ordinality x(e, i)
      where i <= 40 and jsonb_typeof(e) = 'object'), '[]'::jsonb))) end $$;

-- the summary at the end: { time, sets, vol, best: { ex, kg, reps } }; volume and best lift only when shared
create or replace function public.k_tog_sum(d jsonb, share boolean) returns jsonb language sql immutable set search_path = '' as $$
  select case when jsonb_typeof(d) <> 'object' then '{}'::jsonb else jsonb_strip_nulls(jsonb_build_object(
    'time', case when jsonb_typeof(d->'time') = 'number' then least(greatest((d->>'time')::numeric, 0), 86400000)::bigint end,
    'sets', case when jsonb_typeof(d->'sets') = 'number' then least(greatest((d->>'sets')::numeric, 0), 999)::int end,
    'vol', case when share and jsonb_typeof(d->'vol') = 'number' then round(least(greatest((d->>'vol')::numeric, 0), 10000000)) end,
    'best', case when share and jsonb_typeof(d->'best') = 'object' and jsonb_typeof(d->'best'->'kg') = 'number' then jsonb_build_object(
      'ex', left(coalesce(d->'best'->>'ex', ''), 40), 'kg', round(least(greatest((d->'best'->>'kg')::numeric, -1000), 2000), 2),
      'reps', case when jsonb_typeof(d->'best'->'reps') = 'number' then least(greatest((d->'best'->>'reps')::numeric, 0), 9999)::int end) end)) end $$;

-- what `me` may see of `them`: null unless friends, their row points at me, and either we both train together now
-- (both rows live and pointing at each other) or their workout ended after we trained together
create or replace function public.k_tog_view(me uuid, them uuid) returns jsonb language plpgsql security definer set search_path = '' as $$
declare t public.k_together; mine public.k_together; card text;
begin
  if me is null or them is null or me = them then return null; end if;
  if not exists (select 1 from public.k_friends(me) f where f = them) then return null; end if;
  select * into t from public.k_together where user_id = them and friend = me and at > now() - interval '6 hours';
  if not found then return null; end if;
  select * into mine from public.k_together where user_id = me;
  select card_id into card from public.members where user_id = them;
  if t.done is null then
    if mine.user_id is not null and mine.friend = them and mine.done is not null and t.met then -- you are done, they still train: how far they are, never weights
      return jsonb_build_object('friend', card, 'share', false, 'start', t.start, 'line', public.k_tog_clean(t.line, false), 'done', null, 'at', (extract(epoch from t.at) * 1000)::bigint);
    end if;
    if mine.user_id is null or mine.friend <> them or mine.done is not null then return null; end if; -- not training together now
    return jsonb_build_object('friend', card, 'share', t.share, 'start', t.start, 'line', public.k_tog_clean(t.line, t.share), 'done', null, 'at', (extract(epoch from t.at) * 1000)::bigint);
  end if;
  if not t.met then return null; end if;
  -- their workout ended: seen once by a friend who is not training any more, it goes
  if mine.user_id is null or mine.friend <> them or mine.done is not null then delete from public.k_together where user_id = them; end if;
  return jsonb_build_object('friend', card, 'share', t.share, 'start', t.start, 'line', null, 'done', public.k_tog_sum(t.done, t.share), 'at', (extract(epoch from t.at) * 1000)::bigint);
end $$;
revoke all on function public.k_tog_clean(jsonb, boolean), public.k_tog_sum(jsonb, boolean), public.k_tog_view(uuid, uuid) from public, anon, authenticated;

-- every 20 seconds while you train together: your line (weights only when share), and back what you may see of your friend
create or replace function public.together_put(card text, start bigint, share boolean, line jsonb) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); them uuid := public.k_uid_of(card); back boolean;
begin
  if me is null then raise exception 'not signed in'; end if;
  delete from public.k_together where at < now() - interval '6 hours';
  if them is null or not exists (select 1 from public.k_friends(me) f where f = them) then raise exception 'not friends'; end if;
  if length(coalesce(line, '{}'::jsonb)::text) > 30000 then raise exception 'too long'; end if;
  back := exists (select 1 from public.k_together where user_id = them and friend = me and done is null);
  insert into public.k_together as k (user_id, friend, start, share, met, line, done, at)
  values (me, them, coalesce(start, 0), coalesce(share, false), back, public.k_tog_clean(line, coalesce(share, false)), null, now())
  on conflict (user_id) do update set friend = excluded.friend, start = excluded.start, share = excluded.share,
    met = case when k.friend = excluded.friend and k.start = excluded.start then k.met or excluded.met else excluded.met end,
    line = excluded.line, done = null, at = now();
  if back then update public.k_together set met = true where user_id = them and friend = me and not met; end if;
  return public.k_tog_view(me, them);
end $$;

-- your friend's side, without sending your own (the summary screen asks this while your friend still trains)
create or replace function public.together_get(card text) returns jsonb language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid();
begin
  if me is null then raise exception 'not signed in'; end if;
  delete from public.k_together where at < now() - interval '6 hours';
  return public.k_tog_view(me, public.k_uid_of(card));
end $$;

-- your workout ended: the line is deleted, a short summary stays until your friend has seen it (6 hours at most)
create or replace function public.together_end(card text, share boolean, summary jsonb) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare me uuid := auth.uid(); them uuid := public.k_uid_of(card);
begin
  if me is null then raise exception 'not signed in'; end if;
  delete from public.k_together where at < now() - interval '6 hours';
  update public.k_together set line = '{}'::jsonb, share = coalesce(together_end.share, false), done = public.k_tog_sum(summary, coalesce(together_end.share, false)), at = now()
  where user_id = me and friend = them;
  if not found then return null; end if;
  return public.k_tog_view(me, them);
end $$;

-- stop training together (or log out): your row goes at once
create or replace function public.together_stop() returns void language sql security definer set search_path = '' as $$
  delete from public.k_together where user_id = auth.uid() $$;

revoke all on function public.together_put(text, bigint, boolean, jsonb), public.together_get(text), public.together_end(text, boolean, jsonb), public.together_stop() from public, anon;
grant execute on function public.together_put(text, bigint, boolean, jsonb), public.together_get(text), public.together_end(text, boolean, jsonb), public.together_stop() to authenticated;
