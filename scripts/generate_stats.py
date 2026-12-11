"""Genera assets/stats.svg con datos reales de GitHub (GraphQL).

Se ejecuta a diario desde .github/workflows/profile.yml.
Variables de entorno: GITHUB_TOKEN (obligatoria), GH_USER (por defecto fpanero).
Sin dependencias: solo librería estándar de Python.
"""
import datetime as dt
import html
import json
import os
import sys
import urllib.request

USER = os.environ.get("GH_USER", "fpanero")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "stats.svg")

# Repos que no cuentan para el reparto de lenguajes
EXCLUDE_REPOS = {"fpanero", "fpanero.github.io", "Rentalytica"}
# Lenguajes de maquetación que distorsionan el reparto
EXCLUDE_LANGS = {"HTML", "CSS", "SCSS"}

MONO = "'JetBrains Mono','Fira Code','SFMono-Regular',Consolas,'Liberation Mono',Menlo,monospace"


def gql(query, variables=None):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise RuntimeError(data["errors"])
    return data["data"]


def fetch():
    base = gql(
        """query($u:String!){ user(login:$u){
            createdAt
            followers{totalCount}
            contributionsCollection{ contributionYears totalCommitContributions }
            repositories(ownerAffiliations:OWNER, isFork:false, first:100, privacy:PUBLIC){
              totalCount
              nodes{ name stargazerCount
                languages(first:12, orderBy:{field:SIZE, direction:DESC}){ edges{ size node{ name color } } } }
            }
        }}""",
        {"u": USER},
    )["user"]
    days = {}
    total = 0
    for year in base["contributionsCollection"]["contributionYears"]:
        frm = f"{year}-01-01T00:00:00Z"
        to = f"{year}-12-31T23:59:59Z"
        cc = gql(
            """query($u:String!,$f:DateTime!,$t:DateTime!){ user(login:$u){
                contributionsCollection(from:$f,to:$t){
                  contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }""",
            {"u": USER, "f": frm, "t": to},
        )["user"]["contributionsCollection"]["contributionCalendar"]
        total += cc["totalContributions"]
        for w in cc["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
    return base, days, total


def streaks(days):
    today = dt.date.today()
    dates = sorted(dt.date.fromisoformat(d) for d in days)
    longest = run = 0
    prev = None
    for d in dates:
        if days[d.isoformat()] > 0:
            run = run + 1 if prev and (d - prev).days == 1 and days[prev.isoformat()] > 0 else 1
            longest = max(longest, run)
        prev = d
    cur = 0
    d = today
    if days.get(d.isoformat(), 0) == 0:  # hoy aún puede no tener contribuciones
        d -= dt.timedelta(days=1)
    while days.get(d.isoformat(), 0) > 0:
        cur += 1
        d -= dt.timedelta(days=1)
    return cur, longest


def languages(base):
    agg = {}
    for r in base["repositories"]["nodes"]:
        if r["name"] in EXCLUDE_REPOS:
            continue
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            n = {"Jupyter Notebook": "Jupyter"}.get(n, n)
            if n in EXCLUDE_LANGS:
                continue
            a = agg.setdefault(n, [0, e["node"]["color"] or "#94a3b8"])
            a[0] += e["size"]
    tot = sum(v[0] for v in agg.values()) or 1
    langs = sorted(((k, v[0] / tot, v[1]) for k, v in agg.items()), key=lambda x: -x[1])
    top = langs[:5]
    rest = sum(p for _, p, _ in langs[5:])
    if rest > 0.005:
        top.append(("Otros", rest, "#475569"))
    return top


def fmt(n):
    return f"{n:,}".replace(",", ".")


def render(stats):
    W, H = 1000, 250
    tiles = [
        (fmt(stats["total"]), "contribuciones", "en total", "#a78bfa"),
        (fmt(stats["commits"]), "commits", f"en {dt.date.today().year}", "#22d3ee"),
        (fmt(stats["repos"]), "repos públicos", f"{fmt(stats['stars'])} estrellas", "#f472b6"),
    ]
    out = []
    for i, (v, l, s, c) in enumerate(tiles):
        x = 32 + i * 150
        out.append(
            f'<g class="in" style="animation-delay:{.2 + i * .12:.2f}s" transform="translate({x},74)">'
            f'<rect width="138" height="140" rx="12" fill="#0f172a" stroke="{c}" stroke-opacity=".35"/>'
            f'<text x="16" y="54" class="big" fill="{c}">{html.escape(v)}</text>'
            f'<text x="16" y="84" class="lb">{html.escape(l)}</text>'
            f'<text x="16" y="104" class="sm">{html.escape(s)}</text></g>'
        )
    # racha: anillo
    cur, lng = stats["streak"], stats["longest"]
    r = 38
    circ = 2 * 3.14159 * r
    frac = min(1, cur / max(lng, 1)) if lng else 0
    out.append(
        f'<g class="in" style="animation-delay:.56s" transform="translate({32 + 3 * 150},74)">'
        f'<rect width="160" height="140" rx="12" fill="#0f172a" stroke="#fbbf24" stroke-opacity=".35"/>'
        f'<circle cx="80" cy="56" r="{r}" fill="none" stroke="#1e293b" stroke-width="7"/>'
        f'<circle cx="80" cy="56" r="{r}" fill="none" stroke="#fbbf24" stroke-width="7" stroke-linecap="round" '
        f'stroke-dasharray="{circ * frac:.1f} {circ:.1f}" transform="rotate(-90 80 56)" class="ring" style="--c:{circ:.1f}"/>'
        f'<text x="80" y="65" text-anchor="middle" class="big" fill="#fbbf24" style="font-size:26px">{cur}</text>'
        f'<text x="80" y="114" text-anchor="middle" class="lb" style="font-size:12px">días de racha</text>'
        f'<text x="80" y="130" text-anchor="middle" class="sm">récord: {lng} días</text></g>'
    )
    # lenguajes
    LX, LW = 666, 302
    out.append(f'<text x="{LX}" y="92" class="lb">Lenguajes más usados</text>')
    x = LX
    bar = []
    for i, (n, p, c) in enumerate(stats["langs"]):
        w = max(2, p * LW)
        bar.append(f'<rect x="{x:.1f}" y="104" width="{w:.1f}" height="10" fill="{c}" class="gw" style="animation-delay:{.5 + i * .1:.2f}s"/>')
        x += w
    out.append('<clipPath id="lb"><rect x="%d" y="104" width="%d" height="10" rx="5"/></clipPath><g clip-path="url(#lb)">%s</g>' % (LX, LW, "".join(bar)))
    for i, (n, p, c) in enumerate(stats["langs"]):
        cx = LX + (i % 2) * 156
        cy = 140 + (i // 2) * 22
        out.append(
            f'<g class="in" style="animation-delay:{.7 + i * .08:.2f}s"><circle cx="{cx + 5}" cy="{cy - 4}" r="5" fill="{c}"/>'
            f'<text x="{cx + 16}" y="{cy}" class="sm" style="fill:#cbd5e1">{html.escape(n)} {p * 100:.1f}%</text></g>'
        )
    upd = dt.datetime.utcnow().strftime("%d/%m/%Y")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{MONO}">
<title>Estadísticas de GitHub de {USER}</title>
<defs><linearGradient id="bd" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#22d3ee"/><stop offset=".55" stop-color="#6366f1"/><stop offset="1" stop-color="#a855f7"/></linearGradient></defs>
<style>
.hd{{font-size:13px;fill:#94a3b8;letter-spacing:2px}}.big{{font-size:32px;font-weight:800}}.lb{{font-size:13px;fill:#e2e8f0;font-weight:700}}.sm{{font-size:11px;fill:#64748b}}
.in{{opacity:0;animation:fi .5s ease-out forwards}}@keyframes fi{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1}}}}
.ring{{stroke-dashoffset:var(--c);animation:rg 1.6s ease-out .7s forwards}}@keyframes rg{{to{{stroke-dashoffset:0}}}}
.gw{{transform-box:fill-box;transform-origin:left;transform:scaleX(0);animation:gw .9s ease-out forwards}}@keyframes gw{{to{{transform:scaleX(1)}}}}
</style>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="16" fill="#0a0f1e" stroke="url(#bd)" stroke-opacity=".7"/>
<text x="32" y="40" class="hd">GITHUB.STATS</text><text x="{W - 32}" y="40" text-anchor="end" class="hd" style="letter-spacing:0">actualizado {upd}</text>
<line x1="32" y1="54" x2="{W - 32}" y2="54" stroke="#1e293b"/>
{chr(10).join(out)}
</svg>"""


def main():
    if not TOKEN:
        sys.exit("Falta GITHUB_TOKEN")
    base, days, total = fetch()
    cur, lng = streaks(days)
    stats = {
        "total": total,
        "commits": base["contributionsCollection"]["totalCommitContributions"],
        "repos": base["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in base["repositories"]["nodes"]),
        "streak": cur,
        "longest": lng,
        "langs": languages(base),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(render(stats))
    print(json.dumps({k: v for k, v in stats.items() if k != "langs"}), [l[0] for l in stats["langs"]])


if __name__ == "__main__":
    main()
