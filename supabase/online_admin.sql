-- FULATO online admin. Run once in the Supabase SQL editor (safe to run again).
-- The app only has the public key, so every rule is enforced here, not in the app:
--   * an online admin is a row in private.admins, added by the project owner in this editor
--   * every admin action also needs a session signed in with an authenticator code (aal2)
--   * the authenticator must have been set up within a day of becoming admin, so a stolen password alone
--     can never add its own code later
-- This role has no power over anyone's PC.

create schema if not exists private;
revoke all on schema private from public, anon, authenticated;

create table if not exists private.admins (
  user_id uuid primary key references auth.users (id) on delete cascade,
  enroll_until timestamptz not null default now() + interval '1 day',
  added_at timestamptz not null default now()
);

create table if not exists private.admin_log (
  id bigint generated always as identity primary key,
  at timestamptz not null default now(),
  admin_id uuid not null,
  action text not null,
  detail jsonb not null default '{}'
);

create table if not exists public.app_settings (
  id boolean primary key default true check (id),
  announcement text not null default '' check (length(announcement) <= 300),
  tagline text not null default '' check (length(tagline) <= 80),
  headline text not null default '' check (length(headline) <= 90),
  subline text not null default '' check (length(subline) <= 220),
  video_studio boolean not null default true,
  updated_at timestamptz not null default now()
);
insert into public.app_settings (id) values (true) on conflict do nothing;

alter table private.admins enable row level security;
alter table private.admin_log enable row level security;
alter table public.app_settings enable row level security;
drop policy if exists "everyone reads the app settings" on public.app_settings;
create policy "everyone reads the app settings" on public.app_settings for select to anon, authenticated using (true);
revoke all on public.app_settings from public, anon, authenticated;
grant select on public.app_settings to anon, authenticated;

create or replace function private.require_admin() returns uuid
language plpgsql stable security definer set search_path = '' as $$
declare me uuid := auth.uid();
begin
  if me is null or coalesce(auth.jwt() ->> 'aal', '') <> 'aal2' or not exists (
    select 1 from private.admins a
    join auth.users u on u.id = a.user_id and (u.banned_until is null or u.banned_until < now())
    join auth.mfa_factors f on f.user_id = a.user_id and f.status = 'verified' and f.created_at <= a.enroll_until
    where a.user_id = me
  ) then
    raise exception 'Only an online admin can do this.' using errcode = '42501';
  end if;
  return me;
end $$;

-- Tells the signed-in person whether to show the admin page. Gives no access by itself.
create or replace function public.online_admin_status() returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object(
    'admin', exists (select 1 from private.admins where user_id = auth.uid()),
    'code_ok', coalesce(auth.jwt() ->> 'aal', '') = 'aal2')
$$;

create or replace function public.online_admin_dashboard() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
  perform private.require_admin();
  return (select jsonb_build_object(
    'users', count(*),
    'new_week', count(*) filter (where created_at > now() - interval '7 days'),
    'active_week', count(*) filter (where last_sign_in_at > now() - interval '7 days'),
    'disabled', count(*) filter (where banned_until > now()),
    'log', (select coalesce(jsonb_agg(jsonb_build_object('at', l.at, 'action', l.action, 'detail', l.detail) order by l.id desc), '[]')
            from (select * from private.admin_log order by id desc limit 20) l)
  ) from auth.users);
end $$;

create or replace function public.online_admin_users(p_search text default '', p_offset int default 0) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare q text := lower(trim(coalesce(p_search, '')));
begin
  perform private.require_admin();
  return (select coalesce(jsonb_agg(jsonb_build_object(
      'id', t.id, 'email', t.email, 'first', left(coalesce(t.raw_user_meta_data ->> 'first', ''), 40),
      'last', left(coalesce(t.raw_user_meta_data ->> 'last', ''), 40), 'created', t.created_at,
      'last_sign_in', t.last_sign_in_at, 'confirmed', t.email_confirmed_at is not null,
      'disabled', coalesce(t.banned_until > now(), false),
      'admin', exists (select 1 from private.admins a where a.user_id = t.id)) order by t.created_at desc), '[]')
    from (select * from auth.users u
          where q = '' or position(q in lower(coalesce(u.email, '') || ' ' || coalesce(u.raw_user_meta_data ->> 'first', '')
                                              || ' ' || coalesce(u.raw_user_meta_data ->> 'last', ''))) > 0
          order by u.created_at desc limit 50 offset greatest(coalesce(p_offset, 0), 0)) t);
end $$;

create or replace function public.online_admin_set_disabled(p_user uuid, p_disabled boolean) returns void
language plpgsql security definer set search_path = '' as $$
declare me uuid := private.require_admin();
begin
  if exists (select 1 from private.admins where user_id = p_user) then
    raise exception 'An admin account cannot be turned off here.' using errcode = '42501';
  end if;
  update auth.users set banned_until = case when p_disabled then now() + interval '100 years' end where id = p_user;
  if not found then raise exception 'No such account.' using errcode = 'P0002'; end if;
  if p_disabled then delete from auth.sessions where user_id = p_user; end if;
  insert into private.admin_log (admin_id, action, detail)
    values (me, case when p_disabled then 'account off' else 'account on' end, jsonb_build_object('user', p_user));
end $$;

create or replace function public.online_admin_save(p jsonb) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare me uuid := private.require_admin();
begin
  update public.app_settings set
    announcement = trim(coalesce(p ->> 'announcement', announcement)),
    tagline = trim(coalesce(p ->> 'tagline', tagline)),
    headline = trim(coalesce(p ->> 'headline', headline)),
    subline = trim(coalesce(p ->> 'subline', subline)),
    video_studio = coalesce((p ->> 'video_studio')::boolean, video_studio),
    updated_at = now()
  where id;
  insert into private.admin_log (admin_id, action, detail) values (me, 'settings', p - 'id');
  return (select to_jsonb(s) from public.app_settings s);
end $$;

revoke all on all tables in schema private from public, anon, authenticated;
revoke execute on function private.require_admin(), public.online_admin_status(), public.online_admin_dashboard(),
  public.online_admin_users(text, int), public.online_admin_set_disabled(uuid, boolean), public.online_admin_save(jsonb)
  from public, anon, authenticated;
grant execute on function public.online_admin_status(), public.online_admin_dashboard(),
  public.online_admin_users(text, int), public.online_admin_set_disabled(uuid, boolean), public.online_admin_save(jsonb)
  to authenticated;
