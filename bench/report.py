"""Turn results/*.json into results/summary.md and results/benchmark.svg."""
import json
import math
from pathlib import Path

RESULTS = Path(__file__).parent.parent / "results"
SETUPS = {  # key: (name, light color, dark color, shape)
    "view": ("View, no text index", "#8a8a8a", "#8a8a8a", "square"),
    "trigram": ("View + trigram indexes", "#00b894", "#00a888", "triangle"),
    "fulltext": ("View + full-text indexes", "#f47230", "#e76624", "diamond"),
    "opensearch": ("OpenSearch + Postgres lookup", "#257de0", "#338ced", "circle"),
}
SCOPES = {"all records": "Search across all records", "largest tenant": "Search inside the largest tenant",
          "1% tenant": "Search inside a tenant with about 1% of the records"}
PANELS = [("all records", "Search across all records"), ("largest tenant", "Search inside the largest tenant")]
WIDTH, PAD, LEFT, RIGHT, ROW = 480, 16, 132, 458, 32


def fmt(ms):
    if ms >= 1000:
        return f"{ms / 1000:.1f} s"
    return f"{ms:.0f} ms" if ms >= 10 else f"{ms:.1f} ms"


def tables(data):
    head = "| Search | " + " | ".join(SETUPS[s][0] for s in data) + " |\n|---|" + "---:|" * len(data)
    out = [f"Rows: {data['view']['rows']:,}. Each cell is the median, then the slowest, of "
           f"{data['view']['one_client']['all records']['record number']['samples']} searches.\n"]
    for scope, label in SCOPES.items():
        out += [f"### {label}\n", head]
        for kind in data["view"]["one_client"][scope]:
            cells = [d["one_client"][scope][kind] for d in data.values()]
            out.append(f"| {kind} | " + " | ".join(f"{fmt(c['median_ms'])} / {fmt(c['max_ms'])}" for c in cells) + " |")
        out.append("")
    clients = data["view"]["many_clients"]["clients"]
    out += [f"### {clients} clients at the same time, inside the largest tenant\n", head.replace("Search", "", 1)]
    for name, key in (("median", "median_ms"), ("95th percentile", "p95_ms")):
        out.append(f"| {name} | " + " | ".join(fmt(d["many_clients"][key]) for d in data.values()) + " |")
    out.append("| searches per second | " + " | ".join(str(d["many_clients"]["searches_per_second"]) for d in data.values()) + " |")
    out += ["", "### Size on disk\n", "| | Tables | Indexes |\n|---|---:|---:|"]
    for key, d in data.items():
        if key == "opensearch":
            out.append(f"| OpenSearch index | | {d['opensearch_bytes'] / 1e9:.1f} GB |")
        else:
            out.append(f"| {SETUPS[key][0]} | {d['postgres_table_bytes'] / 1e9:.1f} GB | {d['postgres_index_bytes'] / 1e9:.1f} GB |")
    return "\n".join(out) + "\n"


def mark(shape, x, y, cls):
    if shape == "circle":
        return f'<circle class="m {cls}" cx="{x:.1f}" cy="{y:.1f}" r="6.5"/>'
    points = {
        "square": [(-5.5, -5.5), (5.5, -5.5), (5.5, 5.5), (-5.5, 5.5)],
        "triangle": [(0, -7.5), (7.5, 5.5), (-7.5, 5.5)],
        "diamond": [(0, -7.5), (7.5, 0), (0, 7.5), (-7.5, 0)],
    }[shape]
    return f'<polygon class="m {cls}" points="' + " ".join(f"{x + a:.1f},{y + b:.1f}" for a, b in points) + '"/>'


def chart(data):
    """Dot plot on a log scale: every gridline is ten times slower."""
    one = {s: d["one_client"] for s, d in data.items()}
    many = {s: d["many_clients"] for s, d in data.items()}
    clients = many["view"]["clients"]
    panels = [(title, [(kind.capitalize(), {s: one[s][scope][kind]["median_ms"] for s in data}) for kind in one["view"][scope]])
              for scope, title in PANELS]
    panels.append((f"{clients} people searching at once, largest tenant",
                   [("Median", {s: many[s]["median_ms"] for s in data}), ("95th percentile", {s: many[s]["p95_ms"] for s in data})]))
    values = [v for _, rows in panels for _, row in rows for v in row.values()]
    low, high = math.floor(math.log10(min(values))), math.log10(max(values) * 1.6)
    x = lambda ms: LEFT + (math.log10(ms) - low) / (high - low) * (RIGHT - LEFT)
    body, y = [], 150
    for title, rows in panels:
        body.append(f'<text class="h" x="{PAD}" y="{y}">{title}</text>')
        top = y + 12
        bottom = top + ROW * len(rows) + 2
        for e in range(low, math.floor(high) + 1):
            tick = 10 ** e
            label = f"{tick:g} ms" if tick < 1000 else f"{tick // 1000:g} s"
            body.append(f'<line class="g" x1="{x(tick):.1f}" x2="{x(tick):.1f}" y1="{top}" y2="{bottom}"/>'
                        f'<text class="t" text-anchor="middle" x="{x(tick):.1f}" y="{bottom + 17}">{label}</text>')
        y = top + ROW / 2 + 1
        for name, row in rows:
            body.append(f'<text class="k" x="{PAD}" y="{y + 4.5:.1f}">{name}</text>'
                        f'<line class="r" x1="{x(min(row.values())):.1f}" x2="{x(max(row.values())):.1f}" y1="{y}" y2="{y}"/>')
            placed = []
            for s, v in sorted(row.items(), key=lambda item: item[1]):
                near = bool(placed) and x(v) - placed[-1][1] < 12
                if near:
                    placed[-1][2] = y - 6.5
                placed.append([s, x(v), y + 6.5 if near else y])
            body += [mark(SETUPS[s][3], px, py, s) for s, px, py in placed]
            y += ROW
        y = bottom + 58
    legend = []
    for i, (key, (name, *_, shape)) in enumerate(SETUPS.items()):
        lx, ly = PAD + 8 + (i % 2) * 212, 88 + (i // 2) * 24
        legend.append(mark(shape, lx, ly, key) + f'<text class="l" x="{lx + 14}" y="{ly + 4.5}">{name}</text>')
    height = y - 26
    colors = lambda i: "".join(f".{k}{{fill:{v[i]}}}" for k, v in SETUPS.items())
    million = data["view"]["rows"] / 1e6
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" role="img" aria-labelledby="title desc">
<title id="title">Median search time over {million:.1f} million generated records</title>
<desc id="desc">Dot plot on a logarithmic scale that compares four ways to run the same searches: a Postgres view without a text index, the view with trigram indexes, the view with full-text indexes, and OpenSearch with a lookup in Postgres.</desc>
<style>
text{{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;font-size:13px}}
.bg{{fill:#fff}}.H,.h,.k,.l{{fill:#191919}}.H{{font-size:18px;font-weight:600}}.h{{font-size:14.5px;font-weight:600}}
.t{{fill:#5c5c5c;font-size:12.5px}}.g{{stroke:#e2e2e2}}.r{{stroke:#bdbdbd}}.m{{stroke:#fff;stroke-width:2;paint-order:stroke}}{colors(1)}
@media (prefers-color-scheme:dark){{.bg{{fill:#191919}}.H,.h,.k,.l{{fill:#efefef}}.t{{fill:#a6a6a6}}.g{{stroke:#333}}.r{{stroke:#505050}}.m{{stroke:#191919}}{colors(2)}}}
</style>
<rect class="bg" width="{WIDTH}" height="{height}" rx="8"/>
<text class="H" x="{PAD}" y="32">Median search time, {million:.1f} million records</text>
<text class="t" x="{PAD}" y="54">Generated data. Logarithmic scale: each gridline is 10 times slower.</text>
{''.join(legend)}
{chr(10).join(body)}
</svg>
"""


if __name__ == "__main__":
    data = {s: json.loads((RESULTS / f"{s}.json").read_text()) for s in SETUPS if (RESULTS / f"{s}.json").exists()}
    (RESULTS / "summary.md").write_text(tables(data))
    (RESULTS / "benchmark.svg").write_text(chart(data))
    print((RESULTS / "summary.md").read_text())
