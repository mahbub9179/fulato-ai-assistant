"""Makes the separate Fulato Studio repository from this one.

The studio lives in two apps: as a section of FULATO, and alone as Fulato Studio. The shared code stays here, and this folder holds only
what differs. Run it again after every change:   python studio-app/build.py "<folder of the fulato-studio repository>"
It writes only the files it made itself (listed in .shared.json) and leaves everything else in that folder alone."""
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = """studio studio_ai studio_deliver studio_fix studio_flow studio_gfx studio_kit studio_live studio_load studio_media studio_mix studio_prod studio_render studio_routes studio_set
studio_shelf studio_smart studio_tools studio_track video cutout asset_packs xxh64 sfx_gen music_gen secure sandbox devices tls hardware voice_out bn_text compat wan_run""".split()
DATA = """asset_packs.json deliver.json effects.json filters.json gfx.js gfx.json gfx3d.js mix.cjs motion.json sound.json studio_sounds.json studio_templates.json studioset.json
textdesign.js textdesign.json textfx.json transitions.json voice_fx.json picture_ask.json""".split()
LEFT_OUT = {"studio/menu/lang/bn.ts", "pictureAsk.ts", "cloudAuth.ts", "Connect.tsx", "localModels.ts"}  # accounts, chat and phone models of FULATO
TEXT = {".py", ".ts", ".tsx", ".css", ".json", ".mjs", ".js", ".cjs", ".html", ".md", ".txt", ".toml", ".yml", ".ps1", ".sh", ".cmd", ".mdc", ""}


def pages() -> set[str]:
    """Every page file the studio needs, found by following its imports; a file of this folder takes the place of the shared one."""
    src, mine = ROOT / "app" / "src", HERE / "app" / "src"
    seen, todo = set(), ["main.tsx", "gfx/export.ts", "gfx/scene3d.export.ts", "gfx/nodes.ts", "sound/render.ts", "sound/types.ts"]
    while todo:
        rel = todo.pop()
        if rel in seen:
            continue
        f = mine / rel if (mine / rel).is_file() else src / rel
        if not f.is_file():
            raise SystemExit(f"missing page file: {rel}")
        seen.add(rel)
        if f.suffix not in (".ts", ".tsx", ".css"):
            continue
        text = plain(f.read_text(encoding="utf-8"), rel)
        for m in re.finditer(r"""(?:from\s*|import\s*\(\s*|import\s+|new URL\(\s*|@import\s+)['"](\.[^'"]+)['"]""", text):
            base = (Path("/", rel).parent / m[1].split("?")[0]).as_posix()
            parts: list[str] = []
            up = 0
            for p in base.split("/"):
                if p == "..":
                    if parts:
                        parts.pop()
                    else:
                        up += 1
                elif p not in ("", ".") and not p.endswith(":"):
                    parts.append(p)
            if up:
                continue  # assistant/*.json or package.json
            q = "/".join(parts)
            hit = next((q + e for e in ("", ".tsx", ".ts", ".css", ".json", ".js", "/index.ts", "/index.tsx") if (mine / (q + e)).is_file() or (src / (q + e)).is_file()), None)
            if not hit:
                raise SystemExit(f"{rel} needs {m[1]}, which was not found")
            todo.append(hit)
    return seen


def plain(text: str, rel: str) -> str:
    """Fulato Studio is for every country: its own words are English only, and letters that are only looked for are written as codes."""
    if rel.endswith("menu/i18n.ts"):
        text = re.sub(r"= \{ bn: \(\) => import\('\./lang/bn'\) \}", "= {}", text)
        text = re.sub(r"(LANGS: \[string, string\]\[\] = \[\['en', 'English'\]), \['bn', '[^']+'\]\]", r"\1]", text)
    if rel.endswith("studioset.json"):  # one language of the page needs no choice
        a, b = text.index('{"name": "Interface", "items": [\n        {"k": "ui"'), text.index('{"name": "Working", "items": [')
        text = (text[:a] + text[b:]).replace('"name": "UI Language"', '"name": "Working"')
    if rel.endswith(("Editor.tsx", "Brand.tsx")):
        text = text.replace("'\u09b6\u09bf\u09b0\u09cb\u09a8\u09be\u09ae'", "'\u0936\u0940\u0930\u094d\u0937\u0915'").replace("'\u0985\u0986'", "'\u0905\u0906'").replace(" \u0985\u0986 ", " ")
    text = re.sub(r"\bBangla\b", "Bengali", text)
    return re.sub("[\u0980-\u09ff]", lambda m: f"\\u{ord(m[0]):04x}", text)


def rename(text: str, rel: str) -> str:
    text = re.sub(r"\bFulato Editor\b", "Fulato Studio", text)
    text = re.sub(r"\bFULATO\b", "Fulato Studio", text)
    if rel.endswith(".py"):
        text = re.sub(r"""(["'`])assistant\.(\w)""", r"\1fulato_studio.\2", text)
        text = re.sub(r"-m assistant\.", "-m fulato_studio.", text)
    if rel.startswith("app/src/"):  # two pages get names of our own here
        text = re.sub(r"\bFusion FX\b", "Effects", text)
        text = re.sub(r"\bFusion\b", "Effects", text)
        text = re.sub(r"\bFairlight\b", "Audio", text)
    text = re.sub(r"(\.\./)assistant/", r"\1fulato_studio/", text)
    text = re.sub(r"\bassistant/(\w+\.(?:json|js|cjs|py))", r"fulato_studio/\1", text)
    text = text.replace("'..', 'assistant')", "'..', 'fulato_studio')").replace("fulato-ai-assistant", "fulato-studio")
    text = text.replace("owner_name: 'Mahbub'", "owner_name: ''").replace('"Music" / "MAHBUB"', '"Music" / "Fulato Studio"').replace('d.name == "MAHBUB"', 'd.name == "Fulato Studio"')
    return text


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    dest = Path(sys.argv[1]).resolve()
    if dest == ROOT or ROOT in dest.parents:
        raise SystemExit("Choose a folder outside this repository.")
    out: dict[str, bytes] = {}

    def put(rel: str, f: Path, shared: bool = True) -> None:
        b = f.read_bytes()
        if f.suffix.lower() in TEXT:
            t = b.decode("utf-8").replace("\r\n", "\n")
            b = (plain(rename(t, rel), rel) if shared else plain(t, rel)).encode("utf-8")
        out[rel] = b

    for n in PY:
        put(f"fulato_studio/{n}.py", ROOT / "assistant" / f"{n}.py")
    for n in DATA:
        put(f"fulato_studio/{n}", ROOT / "assistant" / n)
    for f in sorted((ROOT / "assistant" / "fonts").iterdir()):
        put(f"fulato_studio/fonts/{f.name}", f)
    for rel in sorted(pages()):
        if rel in LEFT_OUT:
            raise SystemExit(f"{rel} belongs to FULATO only, but a page of the studio still needs it")
        if (ROOT / "app" / "src" / rel).is_file() and not (HERE / "app" / "src" / rel).is_file():
            put(f"app/src/{rel}", ROOT / "app" / "src" / rel)
    for rel in ("vite.config.ts", "scripts/gfx.mjs", "public/icon.png", "public/samples/scene-a.svg", "public/samples/scene-b.svg"):
        put(f"app/{rel}", ROOT / "app" / rel)
    put("skills/video-edit/autoedit.py", ROOT / "skills" / "video-edit" / "autoedit.py")
    for f in sorted(HERE.rglob("*")):  # what is only Fulato Studio's
        rel = f.relative_to(HERE).as_posix()
        if f.is_file() and "__pycache__" not in rel and rel != "build.py":
            put(re.sub(r"^engine/", "fulato_studio/", rel), f, shared=False)

    keep = dest / ".shared.json"
    old = json.loads(keep.read_text(encoding="utf-8")) if keep.exists() else {}
    changed = gone = 0
    for rel, b in out.items():
        f = dest / rel
        if f.is_file() and f.read_bytes() == b:
            continue
        if f.is_file() and rel in old and hashlib.sha256(f.read_bytes()).hexdigest() != old[rel]:
            raise SystemExit(f"{rel} was changed in the Fulato Studio folder. Bring that change here first, then delete the file there.")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b)
        changed += 1
    for rel, h in old.items():
        f = dest / rel
        if rel not in out and f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest() == h:
            f.unlink()
            gone += 1
    keep.write_text(json.dumps({k: hashlib.sha256(v).hexdigest() for k, v in sorted(out.items())}, indent=0) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(out)} files, {changed} written, {gone} removed: {dest}")


if __name__ == "__main__":
    main()
