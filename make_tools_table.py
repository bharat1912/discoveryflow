#!/usr/bin/env python3
"""Make a TOOLS_AND_CREDITS table from pixi.toml (the tools you chose) and pixi.lock (versions, licences).
Usage: python3 make_tools_table.py <folder with pixi.toml and pixi.lock> > TOOLS_AND_CREDITS_table.md"""
import sys, re, tomllib, yaml
from pathlib import Path
root = Path(sys.argv[1])
toml = tomllib.loads((root/"pixi.toml").read_text())
lock = yaml.safe_load((root/"pixi.lock").read_text())

def deps(tbl):
    return list((tbl or {}).keys())
direct, direct_pypi = {}, {}
def collect(block, where):
    for n in deps(block.get("dependencies")): direct.setdefault(n.lower(), set()).add(where)
    for n in deps(block.get("pypi-dependencies")): direct_pypi.setdefault(n.lower(), set()).add(where)
collect(toml, "core")
for fname, f in (toml.get("feature") or {}).items(): collect(f, fname)

conda = {}
pypi = {}
for p in lock["packages"]:
    if "conda" in p:
        m = re.search(r"/([^/]+)/(linux-64|noarch)/(.+)\.conda$|/([^/]+)/(linux-64|noarch)/(.+)\.tar\.bz2$", p["conda"])
        url = p["conda"]
        chan = url.split("anaconda.org/")[1].split("/")[0]
        fn = url.rsplit("/", 1)[1]
        name = re.sub(r"-[^-]+-[^-]+$", "", re.sub(r"\.(conda|tar\.bz2)$", "", fn))
        conda[name.lower()] = (fn, chan, p.get("license", ""))
    elif "pypi" in p:
        url = p["pypi"]; fn = url.rsplit("/", 1)[1]
        name = re.split(r"-\d", fn)[0].replace("_", "-")
        pypi[name.lower()] = fn

rows = []
for n, where in sorted(direct.items()):
    if n in ("python", "pip"): continue
    if n in conda:
        fn, chan, lic = conda[n]
        ver = fn[len(n)+1:].rsplit("-", 1)[0]
        rows.append((n, ver, lic or "not recorded", f"https://anaconda.org/{chan}/{n}", ", ".join(sorted(where))))
    else:
        rows.append((n, "see lock file", "not recorded", "", ", ".join(sorted(where))))
for n, where in sorted(direct_pypi.items()):
    v = pypi.get(n, "")
    ver = re.sub(r"^.*?-(\d[^-]*?)(-.*)?\.(whl|tar\.gz)$", r"\1", v) if v else "see lock file"
    rows.append((n, ver, "not recorded", f"https://pypi.org/project/{n}/", ", ".join(sorted(where))))
print("| Tool | Version | Licence | Where to find it and its own citation | Used in |")
print("|---|---|---|---|---|")
for n, v, l, u, w in rows:
    print(f"| {n} | {v} | {l} | {u} | {w} |")
