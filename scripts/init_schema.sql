-- init_schema.sql
-- Run automatically by the postgres Docker container on first start.
-- Creates the ds schema and grants permissions.

CREATE SCHEMA IF NOT EXISTS ds;
GRANT ALL ON SCHEMA ds TO fintech;
