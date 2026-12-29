-- Run in the target database with psql. Provision a dedicated login separately.
\set ON_ERROR_STOP on
BEGIN;
GRANT USAGE ON SCHEMA public TO :"reader";
GRANT SELECT ("livePhotoVideoId") ON public.asset TO :"reader";
SELECT (has_column_privilege(:'reader','public.asset','livePhotoVideoId','SELECT')
 AND NOT EXISTS (SELECT FROM pg_attribute WHERE attrelid='public.asset'::regclass
 AND attnum>0 AND NOT attisdropped AND attname<>'livePhotoVideoId'
 AND has_column_privilege(:'reader','public.asset',attname,'SELECT'))
 AND NOT has_any_column_privilege(:'reader','public.asset','UPDATE,INSERT')
 AND NOT has_table_privilege(:'reader','public.asset','DELETE,TRUNCATE')) AS narrow \gset
\if :narrow
COMMIT;
\else
ROLLBACK;
\echo unexpected reader privileges
\quit
\endif
