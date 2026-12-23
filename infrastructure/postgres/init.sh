#!/bin/sh
set -eu
psql --username "$POSTGRES_USER" --dbname postgres --set ON_ERROR_STOP=on <<'SQL'
\getenv idpass IDENTITY_PASSWORD
\getenv orderpass ORDERS_PASSWORD
\getenv mailpass NOTIFICATIONS_PASSWORD
CREATE ROLE identity LOGIN PASSWORD :'idpass';
CREATE ROLE orders LOGIN PASSWORD :'orderpass';
CREATE ROLE notifications LOGIN PASSWORD :'mailpass';
CREATE DATABASE identity OWNER identity;
CREATE DATABASE orders OWNER orders;
CREATE DATABASE notifications OWNER notifications;
REVOKE ALL ON DATABASE identity,orders,notifications FROM PUBLIC;
SQL
