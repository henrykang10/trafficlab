from collections import Counter


def render(out, stats, rows, bad, start):
    heatmap(out, stats)
    counts = Counter(row[-1] for row in bad)
    html = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>TrafficLab | Corridor review</title>
<style>body{margin:5% auto;padding:0 4%;max-width:1050px;font:16px/1.55 system-ui;color:#163448;background:#f5f7f8}header{color:#126963;font:bold 13px monospace;letter-spacing:2px}h1{font-size:clamp(28px,4vw,44px);line-height:1.1;margin:18px 0}h2{font-size:19px;margin-top:32px}section{overflow:auto}table{width:100%;border-spacing:3px;font:13px monospace;text-align:center}td{min-width:29px;height:38px;border-radius:4px}th{padding:6px}small{color:#446074}article{background:white;padding:20px;border-left:4px solid #087974;margin:18px 0}b{font-weight:650}footer{margin:28px 0;color:#456}button{font:inherit;border:1px solid #126963;padding:6px 12px;color:#126963;background:white;border-radius:6px;cursor:pointer}</style>
<header>TRAFFICLAB &nbsp; / &nbsp; SYNTHETIC REPLAY</header>"""
    worst = max(stats, key=lambda r: r[4] / r[2])
    road, hr, n, total, slow = worst
    html += (
        f"""<h1>{road} had the highest share of slow readings at {hr}:00 UTC</h1>
<small>{start.date()} · Six simulated road segments · Four sensor readings per minute per segment</small>
<article>{slow} of {n} readings on {road} during this hour fell below half the posted speed limit. Average speed was <b>{total/n:.1f} km/h</b>. The simulation includes a one-hour slowdown on R03 starting at 16:00 UTC.</article>
<h2>Share of readings below half the speed limit (%)</h2>
<p>Hours run from 00 to 23 UTC. Darker cells indicate more slow readings. Hover over a cell for average speed.</p>
<section><table><tr><th>Road</th>"""
        + "".join(f"<th>{h:02}</th>" for h in range(24))
        + "</tr>"
    )
    for road, h, n, total, slow in stats:
        if h == 0:
            html += f"<tr><th>{road}</th>"
        pct = round(100 * slow / n)
        bg = (
            "#dbeae8"
            if pct == 0
            else "#f7cc91" if pct < 25 else "#dd823b" if pct < 50 else "#902d24"
        )
        html += f'<td style="background:{bg};color:{"white" if pct>=50 else "#163448"}" title="{road} · {h}:00 UTC · {total/n:.1f} km/h · {slow}/{n} slow">{pct}</td>'
        if h == 23:
            html += "</tr>"
    html += f"""</table></section><h2>Data quality</h2><p>{len(rows):,} received · {len(rows)-len(bad):,} accepted · {len(bad)} excluded</p>
<p>{counts["duplicate"]} duplicate IDs, {counts["invalid_speed"]} speeds outside the permitted range and {counts["unmatched"]} observations farther than 50 metres from any road segment.</p>
<footer>Each observation carries equal weight. The data comes from simulated sensors. One vehicle could pass several sensors.</footer></html>"""
    (out / "report.html").write_text(html, encoding="utf-8")


def heatmap(out, stats):
    """Draw one cell for every road and hour, with the percentage printed in each nonzero cell."""
    roads = sorted({row[0] for row in stats})
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 352" font-family="system-ui,sans-serif" fill="#193550">',
        "<title>Percentage of speed readings below half the limit, by road and UTC hour</title>",
        '<rect width="1000" height="352" rx="14" fill="#f4f8fb"/>',
        '<text x="26" y="39" font-size="22" font-weight="bold">Readings below half the speed limit (%)</text>',
        '<text x="974" y="38" text-anchor="end" font-size="15">Simulated day · UTC</text>',
    ]
    for h in range(24):
        svg.append(
            f'<text x="{96+h*38}" y="76" text-anchor="middle" font-size="14">{h:02}</text>'
        )
    for i, road in enumerate(roads):
        svg.append(f'<text x="26" y="{111+i*37}" font-size="16">{road}</text>')
    for road, h, n, _, slow in stats:
        x, y = 78 + h * 38, 88 + roads.index(road) * 37
        pct = round(100 * slow / n)
        color = (
            "#dae6ec"
            if not pct
            else "#96d9cf" if pct < 25 else "#14746e" if pct < 50 else "#a0361a"
        )
        svg.append(
            f'<rect x="{x}" y="{y}" width="35" height="34" rx="4" fill="{color}"/>'
        )
        if pct:
            ink = "white" if pct >= 25 else "#193550"
            svg.append(
                f'<text x="{x+17.5}" y="{y+22}" text-anchor="middle" fill="{ink}" font-size="14">{pct}</text>'
            )
    svg.append(
        '<text x="26" y="335" font-size="14">Blank cells indicate 0% after rounding. Each hour contains 240 readings per road.</text></svg>'
    )
    (out / "hourly.svg").write_text("\n".join(svg), encoding="utf-8")
