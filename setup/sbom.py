"""The list of every open-source part in FULATO with its licence (SBOM, CycloneDX 1.6): docs/sbom.cdx.json.

    .venv\\Scripts\\python setup\\sbom.py          write it again, after a package changed (on the PC, where they are installed)
    python setup/sbom.py --check                 CI: the list is up to date and no licence breaks the rules below

Rules: the app that people download (npm and Rust parts) may only hold permissive or weak file-level licences. The
Python packages are installed separately by the person, so LGPL and GPL are allowed there only when written up in ALLOW.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "sbom.cdx.json"
BAD = re.compile(r"AGPL|(?<!L)GPL|GNU General Public|GNU Affero|SSPL|BUSL|Business Source|Commons Clause|CC-BY-NC|Non-?Commercial|Proprietary", re.I)
WEAK = re.compile(r"LGPL|Lesser General", re.I)
# Python packages with a copyleft licence that were looked at by hand: name -> why it is fine
ALLOW: dict[str, str] = json.loads((ROOT / "setup" / "licence-allow.json").read_text(encoding="utf-8"))


def norm(n: str) -> str:
    return re.sub(r"[-_.]+", "-", n).lower()


def wanted() -> dict[str, tuple[str, str, str]]:
    """purl -> (kind, name, version) from the three lock files"""
    out = {}
    for line in (ROOT / "setup" / "requirements-lock.txt").read_text(encoding="utf-8").splitlines():
        if "==" in line and not line.startswith("#"):
            n, v = line.strip().split("==")
            out[f"pkg:pypi/{norm(n)}@{v}"] = ("python", norm(n), v)
    for key, p in json.loads((ROOT / "app" / "package-lock.json").read_text(encoding="utf-8"))["packages"].items():
        if key and p.get("version") and not p.get("dev"):  # build tools are not in the app
            n = key.split("node_modules/")[-1]
            out[f"pkg:npm/{n.replace('@', '%40')}@{p['version']}"] = ("npm", n, p["version"])
    for block in (ROOT / "app" / "src-tauri" / "Cargo.lock").read_text(encoding="utf-8").split("[[package]]")[1:]:
        n, v = re.search(r'name = "(.+?)"', block)[1], re.search(r'version = "(.+?)"', block)[1]
        if "source = " in block:
            out[f"pkg:cargo/{n}@{v}"] = ("cargo", n, v)
    return out


def licences() -> dict[str, str]:
    """What the installed packages say about themselves"""
    import importlib.metadata as md
    out = {}
    for d in md.distributions():
        m = d.metadata
        cl = [c.split("::")[-1].strip() for c in m.get_all("Classifier") or [] if c.startswith("License ::") and c.count("::") > 1]
        text = (m.get("License") or "").strip()
        out["python", norm(m["Name"])] = m.get("License-Expression") or "; ".join(cl) or (text if 0 < len(text) < 90 else text.split("\n")[0][:90])
    for key, p in json.loads((ROOT / "app" / "package-lock.json").read_text(encoding="utf-8"))["packages"].items():
        lic = p.get("license")
        if key and not lic:
            f = ROOT / "app" / key / "package.json"
            lic = json.loads(f.read_text(encoding="utf-8")).get("license") if f.is_file() else ""
            if not lic and (g := f.with_name("LICENSE")).is_file() and "Permission is hereby granted, free of charge" in g.read_text(encoding="utf-8"):
                lic = "MIT"
        out["npm", key.split("node_modules/")[-1]] = lic if isinstance(lic, str) else (lic or {}).get("type", "")
    for f in (Path.home() / ".cargo" / "registry" / "src").glob("*/*/Cargo.toml"):
        t = f.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'^license\s*=\s*"(.+?)"', t, re.M)
        out["cargo", f.parent.name] = m[1] if m else "see licence file" if re.search(r"^license-file", t, re.M) else ""
    return out


def problems(parts: list[dict]) -> list[str]:
    out = []
    for c in parts:
        lic, kind = c["licenses"][0]["license"]["name"], c["purl"].split(":")[1].split("/")[0]
        free = [x for x in re.split(r"\s+OR\s+|/", lic) if x and not BAD.search(x)]  # "MIT OR GPL-2.0": the free choice counts
        if kind == "pypi" and c["name"] in ALLOW:
            continue
        if not free or (WEAK.search(lic) and kind != "pypi" and all(WEAK.search(x) for x in free)):
            out.append(f"{c['name']} {c['version']}: {lic}")
        if lic == "unknown":
            out.append(f"{c['name']} {c['version']}: the licence is not known")
    return out


def main() -> int:
    want = wanted()
    if "--check" in sys.argv:
        have = json.loads(OUT.read_text(encoding="utf-8"))["components"]
        lost, extra = set(want) - {c["purl"] for c in have}, {c["purl"] for c in have} - set(want)
        bad = problems(have)
        for t, x in (("missing from the list", lost), ("no longer used", extra), ("licence", bad)):
            for i in sorted(x):
                print(f"{t}: {i}")
        if lost or extra:
            print("Run: .venv\\Scripts\\python setup\\sbom.py")
        print(f"{len(have)} parts, {len(lost) + len(extra)} out of date, {len(bad)} licence problems")
        return 1 if lost or extra or bad else 0
    old = {c["purl"]: c["licenses"][0]["license"]["name"] for c in json.loads(OUT.read_text(encoding="utf-8"))["components"]} if OUT.exists() else {}
    lic = licences()
    parts = [{"type": "library", "name": n, "version": v, "purl": purl,
              "licenses": [{"license": {"name": lic.get((k, f"{n}-{v}" if k == "cargo" else n)) or old.get(purl) or "unknown"}}]}
             for purl, (k, n, v) in sorted(want.items())]
    ver = json.loads((ROOT / "app" / "package.json").read_text(encoding="utf-8"))["version"]
    OUT.write_text(json.dumps({"bomFormat": "CycloneDX", "specVersion": "1.6", "version": 1, "metadata": {"component": {
        "type": "application", "name": "FULATO", "version": ver, "licenses": [{"license": {"id": "MIT"}}]}},
        "components": parts}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    for p in problems(parts):
        print("look at:", p)
    print(f"{len(parts)} parts written to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
