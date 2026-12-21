\set ON_ERROR_STOP on
create schema t; grant usage on schema t to anon, authenticated;
create function t.denied(q text) returns void language plpgsql as $$
begin
  begin execute q; exception when insufficient_privilege then return; end;
  raise exception 'NOT DENIED: %', q;
end $$;
create function t.ok(v boolean, what text) returns void language plpgsql as $$
begin if v is not true then raise exception 'FAILED: %', what; end if; end $$;
insert into auth.users (id, email, raw_user_meta_data) values
  ('00000000-0000-0000-0000-00000000000a', 'owner@example.test', '{"first":"O"}'),
  ('00000000-0000-0000-0000-00000000000b', 'member@example.test', '{"first":"M","role":"admin"}'),
  ('00000000-0000-0000-0000-00000000000c', 'late@example.test', '{}');
insert into auth.sessions (user_id) values ('00000000-0000-0000-0000-00000000000b');
insert into private.admins (user_id) values ('00000000-0000-0000-0000-00000000000a');
insert into private.admins (user_id, enroll_until) values ('00000000-0000-0000-0000-00000000000c', now() - interval '1 hour');
insert into auth.mfa_factors values ('00000000-0000-0000-0000-00000000000b', 'verified'), ('00000000-0000-0000-0000-00000000000c', 'verified');

create function t.all_denied() returns void language plpgsql as $$
begin
  perform t.denied('select public.online_admin_dashboard()');
  perform t.denied('select public.online_admin_users()');
  perform t.denied('select public.online_admin_save(''{"announcement":"hacked"}'')');
  perform t.denied('select public.online_admin_set_disabled(''00000000-0000-0000-0000-00000000000b'', true)');
  perform t.denied('select * from private.admins');
  perform t.denied('select * from private.admin_log');
  perform t.denied('insert into private.admins (user_id) values (auth.uid())');
  perform t.denied('select private.require_admin()');
  perform t.denied('update public.app_settings set announcement = ''hacked''');
  perform t.denied('delete from public.app_settings');
  perform t.denied('insert into public.app_settings (id) values (true)');
end $$;

-- nobody signed in
set role anon; select set_config('request.jwt.claims', '', false);
select t.all_denied(), t.denied('select public.online_admin_status()');
select t.ok((select count(*) = 1 from public.app_settings), 'anyone reads the settings');
-- a member who wrote role=admin in their own profile and has a code
set role authenticated;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-00000000000b","aal":"aal2","user_metadata":{"role":"admin"}}', false);
select t.all_denied(), t.ok((public.online_admin_status() ->> 'admin') = 'false', 'member is not admin');
-- the admin with a password only
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-00000000000a","aal":"aal1"}', false);
select t.all_denied(), t.ok(public.online_admin_status() = '{"admin":true,"code_ok":false}', 'status before the code');
-- an admin whose code was added after the time limit
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-00000000000c","aal":"aal2"}', false);
select t.all_denied();
-- the admin with a code
reset role; insert into auth.mfa_factors values ('00000000-0000-0000-0000-00000000000a', 'verified'); set role authenticated;
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-00000000000a","aal":"aal2"}', false);
select t.ok(public.online_admin_save('{"announcement":" Hi ","video_studio":false}') ->> 'announcement' = 'Hi', 'save');
select t.ok((select announcement = 'Hi' and not video_studio and tagline = '' from public.app_settings), 'saved, the rest untouched');
select t.ok(jsonb_array_length(public.online_admin_users()) = 3 and jsonb_array_length(public.online_admin_users('MEMBER@')) = 1
  and jsonb_array_length(public.online_admin_users('%')) = 0, 'user list and search');
select public.online_admin_set_disabled('00000000-0000-0000-0000-00000000000b', true);
select t.denied('select public.online_admin_set_disabled(''00000000-0000-0000-0000-00000000000a'', true)');
select t.ok((public.online_admin_dashboard() ->> 'disabled')::int = 1 and jsonb_array_length(public.online_admin_dashboard() -> 'log') = 2, 'dashboard and log');
reset role;
select t.ok((select count(*) = 0 from auth.sessions) and (select banned_until > now() + interval '99 years' from auth.users where email like 'member%'), 'signed out and banned');
-- an admin that was banned loses access at once
update auth.users set banned_until = now() + interval '1 day' where email like 'owner%'; set role authenticated;
select t.all_denied();
reset role; select 'ALL ONLINE ADMIN CHECKS PASSED' as result;
