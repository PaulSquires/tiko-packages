#!/usr/bin/env python3
"""Build the index's Pages site: python tools/site.py <out dir>

The site is what the compiler reads -- config.toml, packages/<owner>/<name>.toml as they are
in the repository, and search.toml (one [[package]] per entry: name, description, keywords,
latest; 'tiko search' reads it) -- plus index.html, a browse page that filters as you type,
and one page per package, packages/<owner>/<name>.html. Python's tomllib reads the entries:
tiko's std has no TOML reader yet (PACKAGES-0.2.1 §4.1).
"""
import html
import json
import os
import re
import shutil
import sys
import tomllib

SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+.*)?$")


def semkey(v):
    m = SEMVER.match(v)
    if not m:
        return (-1, -1, -1, 0, ())
    pre = m.group(4)
    # A release sorts above its pre-releases; identifiers compare numerically when numeric.
    ids = tuple((0, int(x), "") if x.isdigit() else (1, 0, x) for x in pre.split(".")) if pre else ()
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), 0 if pre else 1, ids)


def toml_str(s):
    return json.dumps(s, ensure_ascii=False)


def load_entries(root):
    out = []
    base = os.path.join(root, "packages")
    for owner in sorted(os.listdir(base)):
        d = os.path.join(base, owner)
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".toml"):
                continue
            with open(os.path.join(d, fn), "rb") as f:
                doc = tomllib.load(f)
            pkg = doc.get("package", {})
            vers = doc.get("version", [])
            live = [v for v in vers if not v.get("yanked")]
            latest = max(live or vers, key=lambda v: semkey(v["v"]))["v"] if vers else ""
            out.append({
                "name": pkg.get("name", f"{owner}/{fn[:-5]}"),
                "description": pkg.get("description", ""),
                "repository": pkg.get("repository", ""),
                "keywords": list(pkg.get("keywords", [])),
                "latest": latest,
                "versions": sorted(vers, key=lambda v: semkey(v["v"]), reverse=True),
                "rel": f"packages/{owner}/{fn}",
            })
    return out


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
:root{{color-scheme:light dark;--fg:#1d1f23;--muted:#62666d;--line:#d9dbe0;--bg:#fff;--acc:#2a5bd7}}
@media (prefers-color-scheme:dark){{:root{{--fg:#e6e7ea;--muted:#9a9ea6;--line:#33363c;--bg:#16181b;--acc:#7ea2ff}}}}
body{{font:16px/1.5 system-ui,sans-serif;color:var(--fg);background:var(--bg);max-width:52rem;margin:2rem auto;padding:0 1rem}}
a{{color:var(--acc)}} h1{{font-size:1.6rem;margin:0 0 .25rem}} .muted{{color:var(--muted)}}
input{{font:inherit;width:100%;padding:.5rem .75rem;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg);box-sizing:border-box}}
ul.pk{{list-style:none;padding:0}} ul.pk li{{padding:.75rem 0;border-bottom:1px solid var(--line)}}
code,pre{{font-family:ui-monospace,Consolas,monospace;font-size:.92em}} pre{{background:rgba(127,127,127,.1);padding:.75rem;border-radius:6px;overflow:auto}}
table{{border-collapse:collapse;width:100%}} td,th{{text-align:left;padding:.35rem .5rem;border-bottom:1px solid var(--line)}}
.kw{{font-size:.8rem;border:1px solid var(--line);border-radius:999px;padding:0 .5rem;margin-right:.25rem}}
</style></head><body>
{body}
</body></html>
"""


def index_page(entries):
    items = []
    for e in entries:
        kws = "".join(f'<span class="kw">{html.escape(k)}</span>' for k in e["keywords"])
        hay = " ".join([e["name"], e["description"]] + e["keywords"]).lower()
        items.append(f'<li data-s="{html.escape(hay)}"><a href="{html.escape(e["rel"][:-5])}.html"><b>{html.escape(e["name"])}</b></a> '
                     f'<span class="muted">{html.escape(e["latest"])}</span><br>{html.escape(e["description"])} {kws}</li>')
    body = f"""<h1>tiko packages</h1>
<p class="muted">{len(entries)} package{'' if len(entries) == 1 else 's'}. Add one to a project with <code>tiko add owner/name</code>;
publish your own with <code>tiko publish --check --open-pr</code> (<a href="https://github.com/PaulSquires/tiko-packages">how</a>).</p>
<input id="q" type="search" placeholder="Filter by name, description or keyword" autofocus>
<ul class="pk" id="list">{''.join(items)}</ul>
<p class="muted" id="none" hidden>No package matches.</p>
<script>
const q=document.getElementById('q'),li=[...document.querySelectorAll('#list li')],none=document.getElementById('none');
q.addEventListener('input',()=>{{const w=q.value.toLowerCase().split(/\\s+/).filter(Boolean);let n=0;
for(const e of li){{const ok=w.every(x=>e.dataset.s.includes(x));e.hidden=!ok;n+=ok}}none.hidden=n>0}});
</script>"""
    return PAGE.format(title="tiko packages", body=body)


def package_page(e):
    rows = []
    for v in e["versions"]:
        deps = ", ".join(f"{html.escape(k)} = {html.escape(str(x))}" for k, x in (v.get("deps") or {}).items()) or "—"
        state = "yanked" if v.get("yanked") else ""
        nat = v.get("natives") or {}
        natives = (", ".join(html.escape(t) for t in sorted(nat))
                   + " (" + html.escape(", ".join(v.get("native-licenses") or [])) + ")") if nat else "—"
        rows.append(f"<tr><td>{html.escape(v['v'])}</td><td>{html.escape(str(v.get('tiko', '')))}</td>"
                    f"<td>{html.escape(str(v.get('published', '')))}</td><td>{deps}</td><td>{natives}</td><td>{state}</td></tr>")
    repo = f'<p><a href="{html.escape(e["repository"])}">{html.escape(e["repository"])}</a></p>' if e["repository"].startswith("https://") else ""
    lname = e["name"].split("/")[-1]
    body = f"""<p><a href="../../index.html">← all packages</a></p>
<h1>{html.escape(e['name'])}</h1>
<p>{html.escape(e['description'])}</p>{repo}
<pre>tiko add {html.escape(e['name'])}</pre>
<p class="muted">or in tiko.toml: <code>{html.escape(lname)} = {{ pkg = "{html.escape(e['name'])}", version = "{html.escape(e['latest'])}" }}</code></p>
<table><tr><th>version</th><th>tiko</th><th>published</th><th>deps</th><th>prebuilt natives (licences)</th><th></th></tr>{''.join(rows)}</table>
<p class="muted"><a href="{html.escape(e['rel'].split('/')[-1])}">the index entry</a></p>"""
    return PAGE.format(title=f"{e['name']} — tiko packages", body=body)


def main():
    out = sys.argv[1]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    shutil.copytree(os.path.join(root, "packages"), os.path.join(out, "packages"),
                    ignore=shutil.ignore_patterns(".gitkeep"))
    for f in ("config.toml", "CNAME"):
        shutil.copy(os.path.join(root, f), out)
    entries = load_entries(root)
    with open(os.path.join(out, "search.toml"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# Generated by tools/site.py from packages/: what 'tiko search' reads.\n")
        for e in entries:
            f.write(f"\n[[package]]\nname = {toml_str(e['name'])}\ndescription = {toml_str(e['description'])}\n"
                    f"keywords = [{', '.join(toml_str(k) for k in e['keywords'])}]\nlatest = {toml_str(e['latest'])}\n")
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(index_page(entries))
    for e in entries:
        with open(os.path.join(out, e["rel"][:-5] + ".html"), "w", encoding="utf-8", newline="\n") as f:
            f.write(package_page(e))
    # No Jekyll: Pages serves the files as they are.
    open(os.path.join(out, ".nojekyll"), "w").close()
    print(f"site: {len(entries)} packages -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
