#!/usr/bin/env bash
# Hadoop Streaming, LocalJobRunner. The input is pre-matched by Python.
set -euo pipefail
cd /tmp
command -v awk >/dev/null
home="${HADOOP_HOME:-/opt/hadoop}"
jar=$(find "$home/share/hadoop/tools/lib" -name 'hadoop-streaming-*.jar' -print -quit)
test -f "$jar"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"$home/bin/hadoop" jar "$jar" -D mapreduce.framework.name=local -D fs.defaultFS=file:/// -D mapreduce.job.reduces=1 \
  -input /lab/output/stream.csv -output "$tmp/results" \
  -mapper 'awk -f /lab/mapper.awk' -reducer 'awk -f /lab/reducer.awk' >&2
cat "$tmp"/results/part-* | awk '{sub(/[[:space:]]+$/,"");print}'
