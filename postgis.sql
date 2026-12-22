-- This file runs inside a disposable database created by postgres_test.sh.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE TABLE road_input(road text PRIMARY KEY,x1 int,y1 int,x2 int,y2 int,limit_kmh int);
CREATE TABLE raw_events(seq bigint GENERATED ALWAYS AS IDENTITY,event_id int,minute int,x int,y int,speed int);
\copy road_input FROM '/input/roads.csv' WITH (FORMAT csv, HEADER)
\copy raw_events(event_id,minute,x,y,speed) FROM '/input/events.csv' WITH (FORMAT csv, HEADER)
CREATE TABLE roads(road text PRIMARY KEY, limit_kmh integer NOT NULL CHECK(limit_kmh>0),
 geom geometry(LineString,26918) NOT NULL);
INSERT INTO roads
SELECT road,limit_kmh,ST_SetSRID(ST_MakeLine(ST_MakePoint(x1,y1),ST_MakePoint(x2,y2)),26918)
FROM road_input;
CREATE INDEX road_shape ON roads USING gist(geom);
ANALYZE roads;
CREATE TABLE readings(event_id int PRIMARY KEY,minute int NOT NULL CHECK(minute BETWEEN 0 AND 1439),
 road text NOT NULL REFERENCES roads,speed int NOT NULL CHECK(speed BETWEEN 0 AND 180));
-- A LATERAL lookup selects at most one road per point. Resolve distance ties by road ID.
CREATE PROCEDURE ingest() LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO readings(event_id,minute,road,speed)
 SELECT DISTINCT ON (e.event_id) e.event_id,e.minute,nearest.road,e.speed
 FROM (SELECT *,ST_SetSRID(ST_MakePoint(x,y),26918) AS pt FROM raw_events
       WHERE minute BETWEEN 0 AND 1439 AND speed BETWEEN 0 AND 180) e
 CROSS JOIN LATERAL (
    SELECT r.road FROM roads r WHERE ST_DWithin(r.geom,e.pt,50)
    ORDER BY r.geom <-> e.pt,r.road LIMIT 1
 ) nearest
 ORDER BY e.event_id,e.seq
 ON CONFLICT (event_id) DO NOTHING;
END;
$$;
CALL ingest();
CALL ingest();
DO $$
BEGIN
 IF (SELECT count(*) FROM readings) <> 34560 THEN RAISE EXCEPTION 'Unexpected accepted count'; END IF;
END;
$$;
ANALYZE readings;
EXPLAIN (ANALYZE,BUFFERS) SELECT avg(speed) FROM readings WHERE road='R03' AND minute>=960 AND minute<1020;
CREATE INDEX readings_road_time ON readings(road,minute) INCLUDE(speed);
ANALYZE readings;
EXPLAIN (ANALYZE,BUFFERS) SELECT avg(speed) FROM readings WHERE road='R03' AND minute>=960 AND minute<1020;
CREATE VIEW hourly AS
 SELECT road,minute/60 AS hour_utc,count(*) AS samples,sum(speed) AS total_speed,
 count(*) FILTER (WHERE speed*2 < limit_kmh) AS slow
 FROM readings JOIN roads USING(road) GROUP BY road,minute/60;
