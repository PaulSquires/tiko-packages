#!/usr/bin/env python3
"""Build the index's Pages site: python tools/site.py <out dir>

The site is what the compiler reads -- config.toml, packages/<owner>/<name>.toml as they are
in the repository, and search.toml (one [[package]] per entry: name, description, keywords,
latest; 'tiko search' reads it) -- plus index.html, a browse page that filters as you type,
and one page per package, packages/<owner>/<name>.html. web/ holds what those pages share (the
stylesheet, the script, the logos) and is served as assets/. Python's tomllib reads the entries:
tiko's std has no TOML reader yet (PACKAGES-0.2.1 §4.1).
"""
import hashlib
import html
import json
import os
import re
import shutil
import sys
import tomllib
from urllib.parse import quote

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
<meta name="description" content="{description}">
<link rel="icon" href="{root}assets/tiko-mark.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
<script>try{{var t=localStorage.getItem("tiko-theme");if(t)document.documentElement.setAttribute("data-theme",t)}}catch(e){{}}</script>
<link rel="stylesheet" href="{root}assets/site.css?{stamp}">
</head><body>
<header class="nav"><div class="wrap">
<a class="brand" href="https://tiko-lang.net/" aria-label="tiko home"><img class="on-light" src="{root}assets/tiko-logo-on-light.svg" alt="tiko"><img class="on-dark" src="{root}assets/tiko-logo-on-dark.svg" alt="tiko"></a>
<ul>
<li class="wide-only"><a href="https://tiko-lang.net/#learn">Learn</a></li>
<li><a href="https://tiko-lang.net/book/">Book</a></li>
<li><a href="https://tiko-lang.net/by-example/">By Example</a></li>
<li><a href="https://github.com/PaulSquires/tiko-lang/wiki">Docs</a></li>
<li><a href="{root}index.html" aria-current="{current}">Packages</a></li>
<li class="wide-only"><a href="https://tiko-lang.net/controls.html">tkControls</a></li>
</ul>
<a class="gh" href="https://github.com/PaulSquires/tiko-packages">GitHub</a>
<button class="theme" data-theme-toggle aria-label="Toggle light or dark theme">
<svg class="on-light" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
<svg class="on-dark" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>
</button>
</div></header>
<main>
{body}
</main>
<footer class="site"><div class="wrap"><span>The package index of the tiko programming language.</span>
<nav aria-label="Footer"><a href="https://tiko-lang.net/">tiko-lang.net</a><a href="{repo}#publishing-a-package">Publishing</a><a href="{repo}#rules">Index rules</a><a href="{root}search.toml">search.toml</a></nav></div></footer>
<script src="{root}assets/site.js?{stamp}"></script>
</body></html>
"""

REPO = "https://github.com/PaulSquires/tiko-packages"
esc = html.escape


def web_stamp(root):
    """A hash of web/, in the assets' URLs: a changed stylesheet is never the cached one."""
    h = hashlib.sha256()
    for fn in ("site.css", "site.js"):
        with open(os.path.join(root, "web", fn), "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:10]


def name_html(name):
    owner, _, short = name.partition("/")
    return f'<span class="owner">{esc(owner)}/</span>{esc(short)}'


def keywords_html(e, root):
    kws = "".join(f'<a class="kw" href="{root}index.html?q={esc(quote(k, safe=""))}">{esc(k)}</a>' for k in e["keywords"])
    return f'<div class="kws">{kws}</div>' if kws else ""


def latest_version(e):
    return next((v for v in e["versions"] if v["v"] == e["latest"]), {})


def code(text):
    return (f'<div class="code"><pre><code>{esc(text)}</code></pre>'
            f'<button class="copy" type="button" data-copy="{esc(text)}">Copy</button></div>')


def index_page(entries, stamp):
    items = []
    for e in entries:
        v = latest_version(e)
        hay = " ".join([e["name"], e["description"]] + e["keywords"]).lower()
        meta = [str(v["license"])] if v.get("license") else []
        if v.get("natives"):
            meta.append("prebuilt natives")
        if v.get("published"):
            meta.append(f"published {v['published']}")
        items.append(f'<li class="card" data-s="{esc(hay)}"><header><h2><a href="{esc(e["rel"][:-5])}.html">{name_html(e["name"])}</a></h2>'
                     f'<span class="ver">{esc(e["latest"])}</span></header><p>{esc(e["description"])}</p>'
                     f'{keywords_html(e, "")}<p class="meta">{esc(" · ".join(meta))}</p></li>')
    n = f"{len(entries)} package{'' if len(entries) == 1 else 's'}"
    body = f"""<section class="hero"><div class="wrap">
<h1>tiko packages</h1>
<p class="lede">Libraries you can add to a tiko project with one command.</p>
<img class="mascot" src="assets/tiko-mascot.svg" alt="">
<div class="search"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>
<input id="q" type="search" aria-label="Filter packages" placeholder="Filter by name, description or keyword" autocomplete="off" autofocus></div>
</div></section>
<section class="results"><div class="wrap">
<p class="count" id="count" role="status">{n}</p>
<ul class="cards" id="list">{''.join(items)}</ul>
<p class="none" id="none" hidden>No package matches.</p>
</div></section>
<section class="publish"><div class="wrap">
<div><h2>Publish your own</h2>
<p>Push your library to GitHub with a version tag, then run one command. It checks the package and opens the pull request that adds it here.</p>
<a href="{REPO}#publishing-a-package">Read the publishing guide</a></div>
<div class="code"><pre><code><span class="c"># tag the version</span>
git tag v1.0.0 &amp;&amp; git push --tags

<span class="c"># check it and open the pull request</span>
tiko publish --check --open-pr</code></pre></div>
</div></section>"""
    return PAGE.format(title="tiko packages", description="Browse and search packages for the tiko programming language.",
                       root="", current="page", repo=REPO, stamp=stamp, body=body)


def package_page(e, stamp, known):
    def dep(x):   # "owner/name@min"
        name = str(x).partition("@")[0]
        return f'<a href="../../packages/{esc(name)}.html">{esc(str(x))}</a>' if name in known else esc(str(x))

    rows = []
    for v in e["versions"]:
        deps = ", ".join(dep(x) for x in (v.get("deps") or {}).values()) or "—"
        nat = v.get("natives") or {}
        natives = (", ".join(esc(t) for t in sorted(nat))
                   + " (" + esc(", ".join(v.get("native-licenses") or [])) + ")") if nat else "—"
        yanked = bool(v.get("yanked"))
        state = ' <span class="state">yanked</span>' if yanked else ""
        rows.append(f'<tr{" class=yanked" if yanked else ""}><td class="v">{esc(v["v"])}</td><td>{esc(str(v.get("published", "")))}{state}</td>'
                    f'<td>{esc(str(v.get("tiko", "")))}</td><td class="wide">{deps}</td><td class="wide">{natives}</td></tr>')

    v = latest_version(e)
    facts = [("License", esc(str(v.get("license", "")))),
             ("Oldest tiko it builds with", esc(str(v.get("tiko", "")))),
             ("Published", esc(str(v.get("published", "")))),
             ("Prebuilt for", "<br>".join(esc(t) for t in sorted(v.get("natives") or {})))]
    if e["repository"].startswith("https://"):
        facts.append(("Repository", f'<a href="{esc(e["repository"])}">{esc(e["repository"][8:])}</a>'))
    facts.append(("Index entry", f'<a href="{esc(e["rel"].split("/")[-1])}">{esc(e["rel"].split("/")[-1])}</a>'))
    dl = "".join(f"<div><dt>{k}</dt><dd>{x}</dd></div>" for k, x in facts if x)

    line = f'{e["name"].split("/")[-1]} = {{ pkg = "{e["name"]}", version = "{e["latest"]}" }}'
    body = f"""<div class="wrap pkg">
<a class="crumb" href="../../index.html">← All packages</a>
<div class="pkg-head"><h1><span>{name_html(e['name'])}</span> <span class="ver">{esc(e['latest'])}</span></h1>
<p>{esc(e['description'])}</p>{keywords_html(e, "../../")}</div>
<div class="cols"><div>
<h2>Install</h2>
{code("tiko add " + e["name"])}
<p>Or add it to <code>tiko.toml</code> yourself, under <code>[dependencies]</code>:</p>
{code(line)}
<h2>Versions</h2>
<div class="scroll"><table><tr><th>Version</th><th>Published</th><th>tiko</th><th>Dependencies</th><th>Prebuilt natives (licenses)</th></tr>{''.join(rows)}</table></div>
</div>
<aside aria-label="Package details"><dl class="facts">{dl}</dl></aside>
</div></div>"""
    return PAGE.format(title=f"{esc(e['name'])} — tiko packages", description=esc(e["description"]),
                       root="../../", current="true", repo=REPO, stamp=stamp, body=body)


def main():
    out = sys.argv[1]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    shutil.copytree(os.path.join(root, "packages"), os.path.join(out, "packages"),
                    ignore=shutil.ignore_patterns(".gitkeep"))
    shutil.copytree(os.path.join(root, "web"), os.path.join(out, "assets"))
    for f in ("config.toml", "CNAME"):
        shutil.copy(os.path.join(root, f), out)
    entries = load_entries(root)
    stamp = web_stamp(root)
    known = {e["name"] for e in entries}
    with open(os.path.join(out, "search.toml"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# Generated by tools/site.py from packages/: what 'tiko search' reads.\n")
        for e in entries:
            f.write(f"\n[[package]]\nname = {toml_str(e['name'])}\ndescription = {toml_str(e['description'])}\n"
                    f"keywords = [{', '.join(toml_str(k) for k in e['keywords'])}]\nlatest = {toml_str(e['latest'])}\n")
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(index_page(entries, stamp))
    for e in entries:
        with open(os.path.join(out, e["rel"][:-5] + ".html"), "w", encoding="utf-8", newline="\n") as f:
            f.write(package_page(e, stamp, known))
    # No Jekyll: Pages serves the files as they are.
    open(os.path.join(out, ".nojekyll"), "w").close()
    print(f"site: {len(entries)} packages -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
