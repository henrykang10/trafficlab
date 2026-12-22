# TrafficLab

Can a single hour of congestion stand out during the evening rush? TrafficLab simulates six road segments for one day and counts how often speeds fall below half the posted limit.

![Hourly share of slow readings. On R03, 100% of readings were slow at 16:00 UTC.](docs/hourly.svg)

The simulation puts a slowdown on R03 from 16:00 to 17:00 UTC. The speed limit there is 70 km/h. All 240 readings fell below 35 km/h during that hour, averaging **14.4 km/h**. In the next hour, 76 of 240 readings were still below the threshold. The hourly breakdown makes it easy to see when the slowdown ended even though rush hour continued.

[Hourly results](docs/hourly.csv) · [Downloadable HTML report](docs/report.html)

## Run locally

Use Python 3.10 or later. The pipeline uses the standard library and starts a temporary HTTP server on 127.0.0.1. It needs no external data or API keys.

```sh
python3 traffic.py
python3 -m unittest -v
bash compare.sh
```

Open `output/report.html` in a browser. Hover over a cell to see the average speed and sample count. Each run replaces the generated files under `output/`. The last command uses Bash, AWK, sort and diff to check all 144 hourly totals against SQLite.

## Where the readings go

Four sensors per road send one reading per minute. A local endpoint replays the synthetic data in pages of 1,000. The input includes deliberate errors to exercise the filters.

| Check | Rows |
| --- | ---: |
| Received | 34,680 |
| Duplicate event IDs | 60 |
| Speeds outside 0–180 km/h | 40 |
| No road within 50 metres | 20 |
| Accepted | 34,560 |

The first valid observation for each event ID wins. The rejected rows and their reasons go into `output/rejected.csv`. The road matcher measures distance to the nearest point on each straight segment, including the endpoints. It handles any orientation and breaks distance ties by road ID. Minutes outside the range 0–1439 are rejected before deduplication. Real intersections and curved roads would need a more detailed model.

SQLite groups the accepted readings by road and UTC hour. The pipeline inserts the same batch twice to check for double counting, then restores a backup to memory and compares both the individual readings and hourly totals. See `output/query_plans.txt` for the same one-hour lookup before and after indexing road and minute.

## Optional Docker checks

Run the Python pipeline first. These commands need Docker Compose and the images listed in [compose.yaml](compose.yaml).

- `bash postgres_test.sh` repeats the spatial match with PostGIS, compares hourly results with SQLite and checks a PostgreSQL dump and restore.
- `bash compare.sh hadoop` runs the AWK mapper and reducer through Hadoop Streaming in local mode. It reads the matched events from disk and uses one reducer.

The sample files in `docs/` come from the Python run. All coordinates and observations are synthetic. The percentages describe sensor readings, not unique vehicles.

## Cross-checking the results

The default synthetic run produced 34,560 matched readings and 144 hourly groups. Two independent checks ran locally, outside Docker.

| Check | What was compared | Result |
| --- | --- | --- |
| Hadoop Streaming 3.4.1 | AWK mapper and reducer running under LocalJobRunner with one reducer | All 144 rows matched the SQLite hourly export after removing the header and trailing whitespace. |
| PostgreSQL 17.12 with PostGIS 3.5 | Spatial match, repeat load, and restore from a database dump | The hourly results matched SQLite. The restored database reproduced all 34,560 matched rows. |

To repeat the streaming check with a local Hadoop installation, set `STREAMING_JAR` to the path of the Hadoop Streaming jar and run the following from the project root after generating the default data.

```bash
set -eo pipefail
run_dir=$(mktemp -d)
hadoop jar "${STREAMING_JAR:?Set STREAMING_JAR first}" \
  -D mapreduce.framework.name=local -D fs.defaultFS=file:/// \
  -D mapreduce.job.reduces=1 -input "$PWD/output/stream.csv" \
  -output "$run_dir/results" -mapper "awk -f $PWD/mapper.awk" \
  -reducer "awk -f $PWD/reducer.awk"
awk '{sub(/[[:space:]]+$/,"");print}' "$run_dir"/results/part-* > "$run_dir/hadoop.csv"
tail -n +2 output/hourly.csv | diff -u - "$run_dir/hadoop.csv"
```

An empty diff means the exports agree. These checks cover correctness on a single machine. They do not measure cluster performance.
