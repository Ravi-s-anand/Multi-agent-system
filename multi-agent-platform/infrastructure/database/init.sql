-- Runs once, when the PostgreSQL volume is first initialised.
-- Tables, indexes and the agent seed rows are created by the backend at startup
-- (SQLAlchemy metadata.create_all - idempotent). This script only hardens the database.

-- Nobody except the application owner may create objects in the public schema.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- Sensible defaults for the application database and role.
DO $$
BEGIN
  EXECUTE format('ALTER DATABASE %I SET timezone TO %L', current_database(), 'UTC');
  EXECUTE format('ALTER ROLE %I SET statement_timeout = %L', current_user, '30s');
END
$$;
