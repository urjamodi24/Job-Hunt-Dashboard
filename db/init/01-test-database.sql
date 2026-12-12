-- Runs once, the first time the MySQL container starts with an empty volume.
-- Creates the separate database that pytest uses, so tests never touch your real data.
CREATE DATABASE IF NOT EXISTS jobhunt_test;
GRANT ALL PRIVILEGES ON jobhunt_test.* TO 'jobhunt'@'%';
