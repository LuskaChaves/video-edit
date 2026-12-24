"""HyperFrames catalog blocks in the script (deck.yaml / edit_plan.json).

    catalog  blocks of github.com/heygen-com/hyperframes/registry — snapshot in hyperframes/catalog.json
             (`scripts/hf_blocks.py catalog --refresh` updates it through the HyperFrames CLI)
    install  `scripts/hf_blocks.py add NAME`  ->  %LOCALAPPDATA%/video-edit/hyperframes/blocks/NAME/
             registry files in their registry layout + vendor/ (CDN modules such as three.js, imports rewritten
             to local paths) + block.json (manifest, declared variables, CONFIG keys, transparency, sha256 of each file).
             Downloads happen ONLY here, on an explicit command (Claude asks the user first).
    render   plan overlay {"component": "hyperframes", "props": {"block": "exploded-stack", "variables": {...}}}
             -> hyperframes.prepare_overlay -> render_block(): an adapted copy in the piece cache —
                GSAP from the local npm copy, remote fonts aliased to the theme fonts (Inter / JetBrains Mono),
                accent CSS variables / accent color variables -> theme primary, `config` merged into the block's
                CONFIG object, exact `replace` edits, extra `css` — rendered OFFLINE at the block's native size;
                the compositor scales it (fit / box / scale), places it (position) and retimes it (timing).

Why the registry layout (not `hyperframes add`): `add` scatters files into a project (compositions/, assets/) for
authoring; a block rendered on its own needs the layout its relative URLs were written against.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import posixpath
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import hyperframes as hf
from .paths import FONTS_DIR, SKILL_ROOT

log = logging.getLogger("engine.hf_blocks")

REGISTRY = os.environ.get("VIDEO_SKILL_HF_REGISTRY", "https://raw.githubusercontent.com/heygen-com/hyperframes/main/registry")
SNAPSHOT = SKILL_ROOT / "hyperframes" / "catalog.json"
ALLOWED_HOSTS = {"raw.githubusercontent.com", "cdn.jsdelivr.net", "unpkg.com"}
LICENSE = "Apache-2.0 (repositório heygen-com/hyperframes)"
MAX_FILE = 12 * 1024 * 1024
MAX_TOTAL = 40 * 1024 * 1024
MAX_FILES = 300
NAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$")
GSAP_CDN = re.compile(r"^https://(?:cdn\.jsdelivr\.net/npm|unpkg\.com)/gsap@[\d.]+/dist/([\w.-]+\.js)$")
FONT_HOSTS = ("fonts.googleapis.com", "fonts.gstatic.com", "cdn.jsdelivr.net/fontsource")
JS_IMPORT = re.compile(r"""(\bimport\s*(?:[\w*{}\s,$]+?\s*from\s*)?|\bexport\s*[\w*{}\s,$]*?\s*from\s*|\bimport\s*\(\s*)(["'])([^"'\n]+)\2""")
SCRIPT_RE = re.compile(r"(<script\b([^>]*)>)(.*?)(</script>)", re.S | re.I)
ATTR_URL = re.compile(r"""(<(?:script|img|link|source|video|audio)\b[^>]*?\b(?:src|href)\s*=\s*)(["'])(https?://[^"']+)\2""", re.I)
CSS_URL = re.compile(r"""url\(\s*(["']?)(https?://[^"')\s]+)\1\s*\)""", re.I)
CONFIG_RE = re.compile(r"\b(?:var|let|const)\s+CONFIG\s*=\s*\{")


# --------------------------------------------------------------------------- paths / catalog
def blocks_dir() -> Path:
    return hf.home() / "blocks"


def _slim(item: dict) -> dict:
    out = {k: item[k] for k in ("name", "title", "description", "tags", "dimensions", "duration") if k in item}
    return out


def catalog(refresh: bool = False, say=print) -> list[dict]:
    """Blocks of the registry (name, title, description, tags, dimensions, duration). Offline unless refresh=True."""
    cache = hf.home() / "catalog.json"
    if refresh:
        if not hf.cli():
            raise RuntimeError("HyperFrames não instalado (scripts/setup_hyperframes.py)")
        r = subprocess.run([str(hf.cli()), "catalog", "--type", "block", "--json"], env=hf.env(), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=600, shell=sys.platform.startswith("win"),
                           cwd=str(hf.cache_dir()))
        raw = r.stdout[r.stdout.find("["):] if "[" in r.stdout else ""
        try:
            items = [_slim(i) for i in json.loads(raw) if i.get("type", "block") == "block"]
        except ValueError:
            raise RuntimeError(f"catálogo ilegível (código {r.returncode}): {(r.stderr or r.stdout)[-600:]}")
        doc = {"fetched": time.strftime("%Y-%m-%d"), "source": REGISTRY, "items": items}
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        say(f"catálogo atualizado: {len(items)} blocos")
        return items
    for p in (cache, SNAPSHOT):
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))["items"]
    return []


def search(words: str = "", tag: str | None = None) -> list[dict]:
    terms = [w for w in words.lower().split() if w]
    out = []
    for it in catalog():
        hay = " ".join([it["name"], it.get("title", ""), it.get("description", ""), " ".join(it.get("tags", []))]).lower()
        if tag and tag not in it.get("tags", []):
            continue
        if all(t in hay for t in terms):
            out.append(it)
    return out


# --------------------------------------------------------------------------- download (explicit `add` only)
def _check_url(url: str) -> urllib.parse.SplitResult:
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or u.hostname not in ALLOWED_HOSTS:
        raise ValueError(f"origem não permitida para blocos: {url} (permitidas: {', '.join(sorted(ALLOWED_HOSTS))})")
    return u


def _get(url: str, limit: int = MAX_FILE) -> bytes:
    _check_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": "video-edit-skill"})
    with urllib.request.urlopen(req, timeout=40) as r:
        _check_url(r.geturl())   # redirects must stay on allowed hosts
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"arquivo acima de {limit // 1048576} MB: {url}")
    return data


def _safe_rel(p: str) -> str:
    if (not p or p.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", p) or "\\" in p
            or any(s in ("", ".", "..") for s in p.split("/"))):
        raise ValueError(f"caminho inseguro no manifesto: {p!r}")
    return p


def _local_for(url: str) -> str:
    """Deterministic local path for a CDN URL (keeps the URL layout so importmap prefixes still resolve)."""
    u = urllib.parse.urlsplit(url)
    path = u.path.lstrip("/")
    if path.endswith("/+esm"):
        path = path[:-5] + "/_esm.js"
    elif path.endswith("+esm"):
        path = path[:-4] + "_esm.js"
    if u.query:
        path += "_" + hashlib.sha1(u.query.encode()).hexdigest()[:8]
    path = re.sub(r"[^A-Za-z0-9._@/-]", "_", path)
    if not posixpath.splitext(path)[1]:
        path += ".js"
    return f"vendor/{u.hostname}/{path}"


def _rel(target: str, referrer: str) -> str:
    r = posixpath.relpath(target, posixpath.dirname(referrer) or ".")
    return r if r.startswith(".") else "./" + r


def _is_font_url(url: str) -> bool:
    return any(h in url for h in FONT_HOSTS)


def _resolve_spec(spec: str, base: str | None, importmap: dict) -> str | None:
    if spec.startswith(("https://", "http://")):
        return spec
    if base and spec.startswith("/"):
        b = urllib.parse.urlsplit(base)
        return f"{b.scheme}://{b.netloc}{spec}"
    if base and spec.startswith(("./", "../")):
        return urllib.parse.urljoin(base, spec)
    if spec in importmap:
        return importmap[spec]
    pref = [k for k in importmap if k.endswith("/") and spec.startswith(k)]
    if pref:
        k = max(pref, key=len)
        return importmap[k] + spec[len(k):]
    return None


def _vendor(root: Path, comp: str, say=print) -> dict:
    """Download every CDN module/file the block loads (except GSAP and fonts) and point the block at the local copies."""
    vendored: dict[str, str] = {}
    total = 0
    gsap_dist = (hf.home() / "node_modules" / "gsap" / "dist")

    def wanted(url: str) -> bool:
        if _is_font_url(url) or "w3.org" in url or urllib.parse.urlsplit(url).path in ("", "/"):
            return False   # fonts -> theme aliases at render; bare origins = preconnect hints
        m = GSAP_CDN.match(url)
        return not (m and (gsap_dist / m.group(1)).exists())

    queue: list[str] = []

    def need(url: str):
        if wanted(url) and url not in vendored and url not in queue:
            queue.append(url)

    texts = {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8", errors="replace")
             for p in root.rglob("*") if p.suffix.lower() in (".html", ".htm", ".js", ".mjs", ".css")}
    importmap: dict[str, str] = {}
    for rel, t in texts.items():
        for m in re.finditer(r"<script\b[^>]*type\s*=\s*[\"']importmap[\"'][^>]*>(.*?)</script>", t, re.S | re.I):
            try:
                importmap.update(json.loads(m.group(1)).get("imports", {}))
            except ValueError:
                pass
    remote_map = {k: v for k, v in importmap.items() if v.startswith("http")}
    bare_used: set[str] = set()
    for rel, t in texts.items():
        for m in ATTR_URL.finditer(t):
            need(m.group(3))
        for m in CSS_URL.finditer(t):
            need(m.group(2))
        for m in JS_IMPORT.finditer(t):
            spec = m.group(3)
            if spec.startswith("http"):
                need(spec)
            elif not spec.startswith((".", "/")):
                bare_used.add(spec)
    for k, v in remote_map.items():
        if not k.endswith("/"):
            need(v)
    # downloaded modules: crawl their imports
    while queue:
        url = queue.pop(0)
        if len(vendored) >= MAX_FILES:
            raise ValueError("dependências demais para vendorizar")
        cached = hf.home() / "vendor-cache" / hashlib.sha1(url.encode()).hexdigest()   # pinned URLs: download once
        if cached.exists():
            data = cached.read_bytes()
        else:
            data = _get(url)
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(data)
        total += len(data)
        if total > MAX_TOTAL:
            raise ValueError("dependências do bloco acima de 40 MB")
        local = _local_for(url)
        vendored[url] = local
        if local.endswith((".js", ".mjs")):
            src = data.decode("utf-8", errors="replace")

            def sub(m, _url=url, _local=local):
                spec = m.group(3)
                if not spec.startswith(("http", "/", ".")):
                    bare_used.add(spec)
                    return m.group(0)
                target = _resolve_spec(spec, _url, remote_map)
                if not target or not wanted(target):
                    return m.group(0)
                need(target)
                return f"{m.group(1)}{m.group(2)}{_rel(_local_for(target), _local)}{m.group(2)}"
            src = JS_IMPORT.sub(sub, src)
            data = src.encode("utf-8")
            for spec in list(bare_used):   # bare specifiers resolved by the page importmap (prefix entries)
                t = _resolve_spec(spec, None, remote_map)
                if t:
                    need(t)
        p = root / local
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        say(f"    + {url}  ({len(data) / 1024:.0f} KB)")
        if not queue:
            for spec in list(bare_used):
                t = _resolve_spec(spec, None, remote_map)
                if t:
                    need(t)
    # rewrite the block's own files to the local copies
    for rel, t in texts.items():
        orig = t

        def attr(m, _rel_=rel):
            u = m.group(3)
            return f"{m.group(1)}{m.group(2)}{_rel(vendored[u], _rel_)}{m.group(2)}" if u in vendored else m.group(0)

        def cssu(m, _rel_=rel):
            u = m.group(2)
            return f"url({m.group(1)}{_rel(vendored[u], _rel_)}{m.group(1)})" if u in vendored else m.group(0)

        def imp(m, _rel_=rel):
            u = m.group(3)
            return f"{m.group(1)}{m.group(2)}{_rel(vendored[u], _rel_)}{m.group(2)}" if u in vendored else m.group(0)

        def imap(m, _rel_=rel):
            try:
                doc = json.loads(m.group(1))
            except ValueError:
                return m.group(0)
            ims = doc.get("imports", {})
            for k, v in list(ims.items()):
                if v in vendored:
                    ims[k] = _rel(vendored[v], _rel_)
                elif k.endswith("/") and v.startswith("http") and wanted(v):
                    ims[k] = _rel(_local_for(v + "x.js")[:-4], _rel_).rstrip("/") + "/"
            return m.group(0).replace(m.group(1), "\n" + json.dumps(doc, indent=2) + "\n")
        t = ATTR_URL.sub(attr, t)
        t = CSS_URL.sub(cssu, t)
        t = JS_IMPORT.sub(imp, t)
        t = re.sub(r"<script\b[^>]*type\s*=\s*[\"']importmap[\"'][^>]*>(.*?)</script>", imap, t, flags=re.S | re.I)
        if t != orig:
            (root / rel).write_text(t, encoding="utf-8")
    return vendored


def _variables(html: str) -> list[dict]:
    m = re.search(r"data-composition-variables\s*=\s*'(\[.*?\])'", html, re.S)
    try:
        return json.loads(m.group(1)) if m else []
    except ValueError:
        return []


def _object_end(src: str, i: int) -> int:
    """Index just past the object literal starting at src[i] == '{' (skips strings and comments)."""
    depth, q, n = 0, None, len(src)
    while i < n:
        c = src[i]
        if q:
            if c == "\\":
                i += 2
                continue
            if c == q:
                q = None
        elif c in "\"'`":
            q = c
        elif c == "/" and src[i + 1:i + 2] == "/":
            i = src.find("\n", i)
            i = n if i < 0 else i
            continue
        elif c == "/" and src[i + 1:i + 2] == "*":
            i = src.find("*/", i + 2)
            i = n if i < 0 else i + 2
            continue
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("objeto CONFIG sem fechamento")


def _config_keys(html: str) -> list[str]:
    m = CONFIG_RE.search(html)
    if not m:
        return []
    lit = html[m.end() - 1:_object_end(html, m.end() - 1)]
    # blank out strings and comments, then read the keys that sit at depth 1
    lit = re.sub(r"/\*.*?\*/|//[^\n]*|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`",
                 lambda x: " " * len(x.group(0)), lit, flags=re.S)
    keys, depth, start = [], 0, True
    i = 0
    while i < len(lit):
        c = lit[i]
        if c in "{[(":
            depth += 1
            start = depth == 1
        elif c in "}])":
            depth -= 1
        elif c == "," and depth == 1:
            start = True
        elif start and depth == 1 and not c.isspace():
            mk = re.match(r"([A-Za-z_$][\w$]*)\s*:", lit[i:])
            if mk:
                keys.append(mk.group(1))
                i += mk.end()
            start = False
            continue
        i += 1
    return keys


def _transparent(html: str, tags: list[str]) -> bool:
    for body in re.findall(r"(?:^|[\s,}])(?:html\s*,\s*)?body\s*\{([^}]*)\}", html):
        m = re.search(r"background(?:-color)?\s*:\s*([^;]+)", body)
        if m:
            return m.group(1).strip().lower().startswith(("transparent", "none", "rgba(0, 0, 0, 0)", "rgba(0,0,0,0)"))
    return bool({"overlay", "lower-third", "caption-style", "captions"} & set(tags))


def _scan_meta(item: dict, root: Path, comp: str) -> dict:
    html = (root / comp).read_text(encoding="utf-8", errors="replace")
    m = re.search(r'data-composition-id="[^"]+"[^>]*', html)
    dims = item.get("dimensions") or {}
    if not dims and m:
        w = re.search(r'data-width="(\d+)"', m.group(0))
        h = re.search(r'data-height="(\d+)"', m.group(0))
        dims = {"width": int(w.group(1)), "height": int(h.group(1))} if w and h else {}
    dur = item.get("duration")
    if not dur and m:
        d = re.search(r'data-duration="([\d.]+)"', m.group(0))
        dur = float(d.group(1)) if d else None
    fonts = sorted({f.split(":")[0] for u in re.findall(r"fonts\.googleapis\.com/css2?\?([^\"')]+)", html)
                    for f in urllib.parse.parse_qs(u.replace("&amp;", "&")).get("family", [])})
    return {"name": item["name"], "title": item.get("title", item["name"]), "description": item.get("description", ""),
            "tags": item.get("tags", []), "dimensions": dims or {"width": 1920, "height": 1080}, "duration": dur or 5.0,
            "composition": comp, "variables": _variables(html), "config_keys": _config_keys(html),
            "transparent": _transparent(html, item.get("tags", [])), "fonts_aliased": fonts}


def install(name: str, force: bool = False, say=print) -> dict:
    """Download one block (+ its CDN modules) into blocks/NAME. Explicit command only — never called by a render."""
    if not NAME_RE.match(name or ""):
        raise ValueError(f"nome de bloco inválido: {name!r}")
    dst = blocks_dir() / name
    if (dst / "block.json").exists() and not force:
        say(f"· {name}: já instalado")
        return load_meta(name)
    item = json.loads(_get(f"{REGISTRY}/blocks/{name}/registry-item.json", 2 * 1024 * 1024))
    if item.get("type") != "hyperframes:block" or item.get("name") != name:
        raise ValueError(f"{name}: não é um bloco do catálogo (type={item.get('type')})")
    if item.get("registryDependencies"):
        raise ValueError(f"{name}: depende de outros itens do registro ({', '.join(item['registryDependencies'])}) — ainda não suportado")
    blocks_dir().mkdir(parents=True, exist_ok=True)
    tmp = blocks_dir() / f".tmp-{name}"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    say(f"· {name}: {item.get('title', name)}")
    files, total = [], 0
    try:
        for f in item["files"]:
            rel = _safe_rel(f["path"])
            url = f.get("url") or f"{REGISTRY}/blocks/{name}/{rel}"
            data = _get(url)
            total += len(data)
            if total > MAX_TOTAL:
                raise ValueError(f"{name}: arquivos acima de 40 MB")
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / rel).write_bytes(data)
            files.append({"path": rel, "type": f["type"].split(":")[-1], "bytes": len(data),
                          "sha256": hashlib.sha256(data).hexdigest(), "source": url})
            say(f"    + {rel}  ({len(data) / 1024:.0f} KB)")
        comp = next(f["path"] for f in files if f["type"] == "composition")
        vendored = _vendor(tmp, comp, say)
        meta = _scan_meta(item, tmp, comp)
        meta.update({"files": files, "vendored": vendored, "source": f"{REGISTRY}/blocks/{name}", "license": LICENSE,
                     "installed": time.strftime("%Y-%m-%d"), "hyperframes": hf.version(),
                     "bytes": total + sum((tmp / v).stat().st_size for v in vendored.values())})
        (tmp / "block.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(tmp, dst)   # not rename: %LOCALAPPDATA%/video-edit refuses renames here (WinError 17, see cache_dir)
    shutil.rmtree(tmp, ignore_errors=True)
    say(f"  ✓ {name} ({meta['bytes'] / 1024:.0f} KB, {meta['dimensions']['width']}x{meta['dimensions']['height']}, "
        f"{meta['duration']:g}s{', transparente' if meta['transparent'] else ''})")
    return meta


def remove(name: str) -> bool:
    d = blocks_dir() / name
    if NAME_RE.match(name or "") and (d / "block.json").exists():
        shutil.rmtree(d)
        return True
    return False


def installed() -> list[dict]:
    d = blocks_dir()
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*/block.json"))] if d.exists() else []


def resolve(block: str | Path) -> Path:
    """Block folder: an installed name, or a folder with block.json (a fork kept with the project)."""
    p = Path(str(block))
    if (p / "block.json").exists():
        return p
    if NAME_RE.match(str(block)) and (blocks_dir() / str(block) / "block.json").exists():
        return blocks_dir() / str(block)
    known = {it["name"] for it in catalog()}
    hint = (f"rode `python scripts/hf_blocks.py add {block}` (download do GitHub da HeyGen — peça autorização ao usuário)"
            if str(block) in known else "não existe no catálogo (python scripts/hf_blocks.py catalog <palavras>)")
    raise FileNotFoundError(f"bloco HyperFrames '{block}' não instalado: {hint}")


def load_meta(block: str | Path) -> dict:
    return json.loads((resolve(block) / "block.json").read_text(encoding="utf-8"))


def available(block) -> bool:
    try:
        resolve(block)
        return True
    except FileNotFoundError:
        return False


def fork(block: str, dest: str | Path) -> Path:
    """Copy an installed block next to the project to edit it freely (plan: "block": "<folder>")."""
    src = resolve(block)
    dst = Path(dest)
    if dst.exists() and any(dst.iterdir()):
        raise FileExistsError(f"{dst} já existe e não está vazio")
    shutil.copytree(src, dst, dirs_exist_ok=True)
    meta = json.loads((dst / "block.json").read_text(encoding="utf-8"))
    meta["forked_from"] = meta["name"]
    (dst / "block.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return dst


# --------------------------------------------------------------------------- adapt (render time, offline)
def _font_stem(family: str, weight: int) -> str:
    if re.search(r"mono|code|courier|consol", family, re.I):
        opts = {400: "JetBrainsMono-Regular", 500: "JetBrainsMono-Medium", 700: "JetBrainsMono-Bold"}
    else:
        opts = {w: s for (f, w), s in hf.FONT_FILES.items() if f == "Inter"}
    opts = {w: s for w, s in opts.items() if (FONTS_DIR / f"{s}.ttf").exists()} or opts
    return opts[min(opts, key=lambda w: abs(w - weight))]


def _face(family: str, weight: int, style: str = "normal") -> str:
    return (f"@font-face{{font-family:'{family}';font-weight:{weight};font-style:{style};"
            f"src:url('fonts/{_font_stem(family, weight)}.ttf') format('truetype');}}")


def _alias_fonts(html: str) -> tuple[str, str]:
    """Remote fonts -> local theme fonts with the SAME family names (layout keeps working, render stays offline)."""
    fams: set[str] = set()

    def gfam(u):
        q = urllib.parse.urlsplit(u.replace("&amp;", "&")).query
        fams.update(f.split(":")[0].strip() for f in urllib.parse.parse_qs(q).get("family", []))

    def link(m):
        for u in re.findall(r"href\s*=\s*[\"']([^\"']+)", m.group(0)):
            gfam(u)
        return ""
    html = re.sub(r"<link\b[^>]*(?:fonts\.googleapis\.com|fonts\.gstatic\.com)[^>]*>", link, html, flags=re.I)

    def imp(m):
        gfam(m.group(1))
        return ""
    html = re.sub(r"@import\s+(?:url\()?\s*[\"']?(https://fonts\.googleapis\.com[^\"')\s;]+)[\"']?\s*\)?\s*;?", imp, html)

    def ff(m):
        body = m.group(1)
        if not re.search(r"url\(\s*[\"']?https?://", body):
            return m.group(0)
        fam = re.search(r"font-family\s*:\s*[\"']?([^;\"']+)", body)
        if not fam:
            return ""
        wt = re.search(r"font-weight\s*:\s*(\d+)(?:\s+(\d+))?", body)
        st = "italic" if re.search(r"font-style\s*:\s*italic", body) else "normal"
        if wt and wt.group(2):
            return "".join(_face(fam.group(1).strip(), w, st) for w in range(300, 1000, 100)
                           if int(wt.group(1)) <= w <= int(wt.group(2)))
        return _face(fam.group(1).strip(), int(wt.group(1)) if wt else 400, st)
    html = re.sub(r"@font-face\s*\{([^}]*)\}", ff, html)

    def loose(m):   # font URLs outside @font-face (e.g. new FontFace(...) in a script)
        u = m.group(2)
        if not _is_font_url(u):
            return m.group(0)
        w = re.search(r"[-_/](\d{3})(?:[-_.]|italic|normal)", u)
        fam = "mono" if re.search(r"mono|code", u, re.I) else "sans"
        return f"url({m.group(1)}fonts/{_font_stem(fam, int(w.group(1)) if w else 400)}.ttf{m.group(1)})"
    html = CSS_URL.sub(loose, html)
    extra ="".join(_face(f, w) for f in sorted(fams) if f.lower() not in ("inter", "jetbrains mono")
                    for w in (300, 400, 500, 600, 700, 800, 900))
    return html, extra


def _is_dark(theme: dict) -> bool:
    c = str(theme.get("colors", {}).get("background", "#000000")).lstrip("#")
    try:
        r, g, b = (int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return True
    return 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.35


ACCENT_ID = re.compile(r"accent|primary|highlight|rim|phosphor|edge|label_?color|brand", re.I)
BG_ID = re.compile(r"background|backdrop|^bg", re.I)
INK_ID = re.compile(r"ink|text|type_?color|foreground", re.I)


def skin_variables(meta: dict, variables: dict, theme: dict, skin: str = "accent") -> dict:
    """Declared color variables the plan did not set -> theme colors (accent always; background/text with skin=full)."""
    out = dict(variables or {})
    if skin == "off":
        return out
    c = theme.get("colors", {})
    for v in meta.get("variables", []):
        vid = v.get("id")
        if v.get("type") != "color" or vid in out:
            continue
        if ACCENT_ID.search(vid):
            out[vid] = c.get("primary", "#5BFF4A")
        elif skin == "full" and BG_ID.search(vid):
            out[vid] = c.get("background", "#050505")
        elif skin == "full" and INK_ID.search(vid):
            out[vid] = c.get("text", "#FFFFFF")
    return out


def _skin_css(html: str, theme: dict, skin: str) -> str:
    if skin == "off":
        return ""
    c = theme.get("colors", {})
    decl = {n: c.get("primary") for n in set(re.findall(r"(--[\w-]*accent[\w-]*)\s*:", html))}
    if skin == "full":
        for n in set(re.findall(r"(--[\w-]*(?:ink|text|fg)[\w-]*)\s*:", html)):
            decl[n] = c.get("muted") if re.search(r"dim|muted|soft|2", n) else c.get("text")
        for n in set(re.findall(r"(--[\w-]*(?:bg|background|backdrop|stage)[\w-]*)\s*:", html)):
            decl[n] = c.get("background")
    body = "".join(f"{n}:{v} !important;" for n, v in sorted(decl.items()) if v)
    return f"*,:root{{{body}}}" if body else ""


def merge_config(html: str, cfg: dict) -> str:
    m = CONFIG_RE.search(html)
    if not m:
        raise ValueError("este bloco não tem objeto CONFIG — use variables / replace")
    a = m.end() - 1
    b = _object_end(html, a)
    blob = json.dumps(cfg, ensure_ascii=False).replace("</", "<\\/")
    return f"{html[:a]}Object.assign({html[a:b]}, {blob}){html[b:]}"


def apply_replace(html: str, pairs) -> str:
    items = list(pairs.items()) if isinstance(pairs, dict) else [tuple(p) for p in (pairs or [])]
    missing = [old for old, _ in items if str(old) not in html]
    if missing:
        raise ValueError("replace: trecho(s) não encontrado(s) no bloco: " + " | ".join(repr(m[:60]) for m in missing))
    for old, new in items:
        html = html.replace(str(old), str(new))
    return html


REMOTE_LEFT = re.compile(r"""(?:<(?:script|img|link|source|video|audio)\b[^>]*?\b(?:src|href)\s*=\s*["']https?://[^"']+|url\(\s*["']?https?://[^"')\s]+|"""
                         r"""\bfrom\s*["']https?://[^"']+|\bimport\s*\(\s*["']https?://[^"']+)""", re.I)


def adapt(html: str, meta: dict, theme: dict, *, config: dict | None = None, replace=None, css: str | None = None,
          skin: str = "accent", duration: float | None = None) -> str:
    """Block HTML -> offline, theme-aware HTML (see module doc). Raises when something would still need the network."""
    if replace:
        html = apply_replace(html, replace)
    if config:
        html = merge_config(html, config)

    def gsap(m):
        g = GSAP_CDN.match(m.group(3))
        return f"{m.group(1)}{m.group(2)}gsap/{g.group(1)}{m.group(2)}" if g else m.group(0)
    html = ATTR_URL.sub(gsap, html)
    html = re.sub(r"<link\b[^>]*rel\s*=\s*[\"'](?:preconnect|dns-prefetch)[\"'][^>]*>", "", html, flags=re.I)
    html, faces = _alias_fonts(html)
    if duration is not None:   # timing=fit: stretch the block's own clock (blocks that read data-duration adapt)
        native = f'{float(meta.get("duration")):g}'
        html = re.sub(rf'data-duration="{re.escape(native)}(?:\.0+)?"', f'data-duration="{duration:.3f}"', html)
    left = [m.group(0)[:120] for m in REMOTE_LEFT.finditer(html) if "w3.org" not in m.group(0)]
    if left:
        raise ValueError(f"bloco {meta.get('name')} ainda depende da internet: {left[:3]} — reinstale com "
                         f"`hf_blocks.py add {meta.get('name')} --force` ou edite um fork")
    inject = (f'<link rel="stylesheet" href="theme.css">\n<style id="vx-adapt">{faces}{_skin_css(html, theme, skin)}'
              f'{css or ""}</style>\n')
    if re.search(r"</head>", html, re.I):
        return re.sub(r"</head>", lambda _: inject + "</head>", html, count=1, flags=re.I)
    return inject + html


# --------------------------------------------------------------------------- render
def _tree_digest(root: Path) -> str:
    h = hashlib.sha1()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            st = p.stat()
            h.update(f"{p.relative_to(root).as_posix()}:{st.st_size}:{st.st_mtime_ns}".encode())
    return h.hexdigest()[:12]


def render_block(block: str | Path, variables: dict | None, fps: float, duration: float, theme: dict, *,
                 quality: str = "looks", alpha: bool | None = None, timing: str = "native", config: dict | None = None,
                 replace=None, css: str | None = None, skin: str = "accent", force: bool = False) -> dict:
    """Render a catalog block at its native size. Returns {file, size, duration, native, alpha, meta}."""
    if not hf.available():
        raise RuntimeError("HyperFrames não está pronto (rode scripts/setup_hyperframes.py): " + json.dumps(hf.status()))
    root = resolve(block)
    meta = json.loads((root / "block.json").read_text(encoding="utf-8"))
    bw, bh = int(meta["dimensions"]["width"]), int(meta["dimensions"]["height"])
    native = float(meta.get("duration") or duration)
    timing = timing or "native"
    rdur = float(duration) if timing == "fit" else native
    alpha = bool(meta.get("transparent")) if alpha is None else bool(alpha)
    comp = meta["composition"]
    cfg = dict(config or {})
    if skin != "off" and "scheme" in meta.get("config_keys", []) and _is_dark(theme):
        cfg.setdefault("scheme", "dark")    # mk-* family: white rows over a dark stage
    if timing == "native" and float(duration) > native + 0.25 and "animationOut" in meta.get("config_keys", []):
        cfg.setdefault("animationOut", False)   # scene longer than the block: hold the built state, the scene cut exits
    html = adapt((root / comp).read_text(encoding="utf-8"), meta, theme, config=cfg or None, replace=replace, css=css,
                 skin=skin, duration=rdur if timing == "fit" else None)
    vars_ = skin_variables(meta, variables or {}, theme, skin)
    css_theme = hf.theme_css(theme)
    key = hf.piece_key(html + _tree_digest(root), vars_, bw, bh, fps, rdur, alpha, css_theme, quality)
    work = hf.cache_dir() / f"blk_{meta['name']}_{key}"
    entry = work / Path(comp).parent
    out = entry / ("piece.mov" if alpha else "piece.mp4")
    res = {"file": out, "size": (bw, bh), "duration": rdur, "native": native, "alpha": alpha, "meta": meta}
    if out.exists() and out.stat().st_size > 0 and not force:
        return res
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(root, work, ignore=shutil.ignore_patterns("block.json", "SKILL.md"))
    (work / comp).unlink(missing_ok=True)
    (entry / "index.html").write_text(html, encoding="utf-8")
    (entry / "theme.css").write_text(css_theme, encoding="utf-8")
    gdist = hf.home() / "node_modules" / "gsap" / "dist"
    (entry / "gsap").mkdir(exist_ok=True)
    for name in set(re.findall(r"gsap/([\w.-]+\.js)", html)) | {"gsap.min.js"}:
        if (gdist / name).exists():
            shutil.copy2(gdist / name, entry / "gsap" / name)
    (entry / "fonts").mkdir(exist_ok=True)
    for stem in hf.FONT_FILES.values():
        f = FONTS_DIR / f"{stem}.ttf"
        if f.exists():
            shutil.copy2(f, entry / "fonts" / f.name)
    vars_local = hf._localize_variables(vars_, entry)
    hf.run_cli(entry, out, alpha=alpha, fps=fps, quality=quality, variables=vars_local, duration=rdur,
               label=f"bloco {meta['name']}")
    return res


def fit_size(native, frame, fit="contain", box=None, scale=1.0) -> tuple[int, int]:
    """Composited size of a block: contain/cover/width/height inside the frame (or a px@1080 box), times scale."""
    bw, bh = native
    W, H = frame
    s = min(W, H) / 1080.0
    aw, ah = (box[0] * s, box[1] * s) if box else (W, H)
    if isinstance(fit, (int, float)):
        k = float(fit) * s
    else:
        k = {"contain": min(aw / bw, ah / bh), "cover": max(aw / bw, ah / bh), "width": aw / bw,
             "height": ah / bh}.get(str(fit), min(aw / bw, ah / bh))
    k *= float(scale or 1.0)
    return max(2, int(round(bw * k / 2)) * 2), max(2, int(round(bh * k / 2)) * 2)


def describe(meta: dict) -> str:
    """One-paragraph summary for listings / EDIT_PLAN notes."""
    vs = ", ".join(f"{v['id']}" + (f"={v.get('default')!r}" if v.get("type") != "image" else "") for v in meta.get("variables", []))
    ck = ", ".join(meta.get("config_keys", []))
    return (f"{meta['name']} — {meta.get('title', '')} · {meta['dimensions']['width']}x{meta['dimensions']['height']} · "
            f"{meta['duration']:g}s{' · transparente' if meta.get('transparent') else ' · opaco'}\n"
            f"    {meta.get('description', '')[:220]}\n"
            + (f"    variables: {vs}\n" if vs else "") + (f"    config: {ck}\n" if ck else "")
            + ("    (sem variáveis: personalize com replace/css ou faça um fork)\n" if not vs and not ck else ""))
