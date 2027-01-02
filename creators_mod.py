import hashlib
import html
import io
import json
import os
import re
import sqlite3
import time
from typing import Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse

router = APIRouter()

DB_PATH = os.environ.get("WAC_CREATORS_DB", "wac_creators.db")
MEDIA_DIR = os.environ.get("WAC_CREATORS_MEDIA_DIR", "").strip() or (os.path.join("static", "creators_media"))
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MIN_DIM = 320
MAX_INPUT_DIM = 6000
NORMALIZED_MAX_DIM = 1600

RESERVED_HANDLES = {
    "admin", "wac", "official", "support", "help", "moderator",
    "finance", "root", "system", "staff", "api", "creators",
}

SYNONYM_GROUPS = [
    ("poem", "poetry", "verse", "story"),
    ("hotel", "resort", "lodge", "hospitality"),
    ("tender", "bid", "rfp", "procurement"),
]

_RATE_BUCKET: dict[str, list[float]] = {}


def _pg_dsn() -> str:
    dsn = os.environ.get("DATABASE_URL", "").strip()
    if dsn.startswith("postgres://"):
        dsn = "postgresql://" + dsn[len("postgres://"):]
    return dsn if dsn.startswith("postgresql://") else ""

class _DualCursor:
    def __init__(self, cur, is_pg: bool, last_id=None):
        self._cur = cur
        self._is_pg = is_pg
        self.lastrowid = last_id

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

class _DualConn:
    def __init__(self):
        dsn = _pg_dsn()
        self.is_pg = bool(dsn)
        if self.is_pg:
            import psycopg2
            from psycopg2.extras import RealDictCursor
            self._con = psycopg2.connect(dsn, cursor_factory=RealDictCursor)
        else:
            self._con = sqlite3.connect(DB_PATH)
            self._con.row_factory = sqlite3.Row

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                self._con.commit()
            else:
                self._con.rollback()
        finally:
            self._con.close()

    def execute(self, sql: str, params=()):
        q = sql.strip()
        if self.is_pg:
            if q.upper().startswith("INSERT OR IGNORE INTO CREATOR_PROFILES"):
                q = re.sub(r"^INSERT\s+OR\s+IGNORE\s+INTO", "INSERT INTO", q, flags=re.I)
                q = q.rstrip(";") + " ON CONFLICT (user_key) DO NOTHING"
            q = q.replace("?", "%s")
            want_id = q.upper().startswith("INSERT INTO CREATOR_POSTS") and "RETURNING" not in q.upper()
            if want_id:
                q = q.rstrip(";") + " RETURNING id"
            cur = self._con.cursor()
            cur.execute(q, params)
            last_id = None
            if want_id:
                row = cur.fetchone()
                last_id = row["id"] if row else None
            return _DualCursor(cur, True, last_id=last_id)
        cur = self._con.execute(q, params)
        return _DualCursor(cur, False, last_id=getattr(cur, "lastrowid", None))

def _conn() -> _DualConn:
    return _DualConn()

def init_creators_db() -> None:
    os.makedirs(MEDIA_DIR, exist_ok=True)
    is_pg = bool(_pg_dsn())
    pk = "BIGSERIAL PRIMARY KEY" if is_pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
    num_t = "DOUBLE PRECISION" if is_pg else "REAL"
    stmts = [
        """
        CREATE TABLE IF NOT EXISTS creator_profiles (
            user_key TEXT PRIMARY KEY,
            handle TEXT UNIQUE NOT NULL,
            display_name TEXT NOT NULL,
            identity_mode TEXT NOT NULL DEFAULT 'username',
            bio TEXT NOT NULL DEFAULT '',
            badge_label TEXT NOT NULL DEFAULT 'Original Contributor',
            created_at BIGINT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS creator_posts (
            id {pk},
            user_key TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            category TEXT NOT NULL,
            tags TEXT NOT NULL DEFAULT '',
            lang TEXT NOT NULL DEFAULT 'en',
            media_path TEXT NOT NULL DEFAULT '',
            media_meta_json TEXT NOT NULL DEFAULT '{{}}',
            source_url TEXT NOT NULL DEFAULT '',
            promo_opt_in INTEGER NOT NULL DEFAULT 0,
            for_sale INTEGER NOT NULL DEFAULT 0,
            price_usd {num_t} NOT NULL DEFAULT 0,
            currency TEXT NOT NULL DEFAULT 'USD',
            delivery_note TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending',
            admin_note TEXT NOT NULL DEFAULT '',
            created_at BIGINT NOT NULL,
            updated_at BIGINT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS creator_reports (
            id {pk},
            post_id BIGINT NOT NULL,
            reporter_key TEXT NOT NULL,
            reason TEXT NOT NULL,
            details TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'open',
            admin_note TEXT NOT NULL DEFAULT '',
            created_at BIGINT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS creator_audit_log (
            id {pk},
            actor_role TEXT NOT NULL,
            action TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_id TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            created_at BIGINT NOT NULL
        )
        """,
    ]
    with _conn() as con:
        for s in stmts:
            con.execute(s)

def _rate_limit(key: str, max_hits: int = 12, window_s: int = 60) -> None:
    now = time.time()
    hits = [t for t in _RATE_BUCKET.get(key, []) if now - t < window_s]
    if len(hits) >= max_hits:
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a minute and try again.")
    hits.append(now)
    _RATE_BUCKET[key] = hits


def _expand_query_terms(q: str) -> list[str]:
    low = (q or "").strip().lower()
    if not low:
        return []
    terms = {low}
    for grp in SYNONYM_GROUPS:
        if any(w in low for w in grp):
            terms.update(grp)
    return list(terms)


def _detect_image_magic(head: bytes) -> Optional[str]:
    if head.startswith(b"\xff\xd8\xff"):
        return "JPG"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "WEBP"
    return None


def _validate_and_save_image(raw: bytes) -> tuple[str, dict]:
    size_mb = round(len(raw) / (1024 * 1024), 2)
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"Uploaded file is {size_mb} MB; maximum allowed for People's Voice images is 10 MB.",
        )
    fmt = _detect_image_magic(raw[:16])
    if not fmt:
        raise HTTPException(
            status_code=400,
            detail="Only genuine JPG, PNG, or WEBP image files are accepted.",
        )
    meta: dict = {"format": fmt, "raw_mb": size_mb}
    digest = hashlib.sha256(raw).hexdigest()[:16]
    try:
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(raw)) as im:
            im = ImageOps.exif_transpose(im)
            w, h = im.size
            if min(w, h) < MIN_DIM or max(w, h) > MAX_INPUT_DIM:
                raise HTTPException(
                    status_code=400,
                    detail=f"Image size is {w}x{h} px; allowed range is {MIN_DIM}px to {MAX_INPUT_DIM}px.",
                )
            if max(w, h) > NORMALIZED_MAX_DIM:
                im.thumbnail((NORMALIZED_MAX_DIM, NORMALIZED_MAX_DIM))
            clean = im.convert("RGB")
            out_name = f"pv_{digest}.webp"
            out_path = os.path.join(MEDIA_DIR, out_name)
            clean.save(out_path, format="WEBP", quality=84, method=4)
            meta["width"], meta["height"] = clean.size
            meta["exif_stripped"] = True
            return f"/static/creators_media/{out_name}", meta
    except HTTPException:
        raise
    except Exception:
        ext = fmt.lower()
        out_name = f"pv_{digest}.{ext}"
        out_path = os.path.join(MEDIA_DIR, out_name)
        with open(out_path, "wb") as f:
            f.write(raw)
        meta["exif_stripped"] = False
        return f"/static/creators_media/{out_name}", meta


def _check_admin_or_mod(x_admin_pin: str, x_staff_role: str) -> str:
    expected = os.environ.get("ADMIN_PIN", "").strip()
    if expected and x_admin_pin.strip() == expected:
        return "admin"
    mod_pin = os.environ.get("WAC_MODERATOR_PIN", "").strip()
    if mod_pin and x_admin_pin.strip() == mod_pin and x_staff_role.strip().lower() == "moderator":
        return "moderator"
    raise HTTPException(status_code=403, detail="Admin or moderator PIN required.")


def _shell_page(title: str, inner_html: str, og_desc: str = "", og_image: str = "", active_tab: str = "feed") -> str:
    esc_t = html.escape(title or "People's Voice")
    esc_d = html.escape(og_desc or "People's Voice is WAC's open stage for every person. Degree or no degree, city or village, famous or unknown, your knowledge, skill, creativity and experience have value here. Publish in your own language, build your identity, let the world discover your talent.")
    og_img_tag = '<meta property="og:image" content="' + html.escape(og_image) + '">' if og_image else ""
    tpl = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__ — Worldwide Ad Center</title>
<meta property="og:title" content="__TITLE__">
<meta property="og:description" content="__DESC__">__OG_IMG__
<style>
html,body{margin:0;background:#000000;color:#ffffff;font-family:system-ui,-apple-system,sans-serif;text-align:center;}
.pv-wrap{max-width:760px;margin:0 auto;padding:12px 14px 4px 14px;box-sizing:border-box;}
.pv-card{background:#000000;border:0.5px solid rgba(250,204,21,0.22);border-radius:14px;padding:16px 14px;margin:12px 0;text-align:center;box-sizing:border-box;}.pv-brand-title{display:inline-block;background:linear-gradient(90deg,#facc15,#4ade80,#38bdf8,#c084fc,#fb7185);-webkit-background-clip:text;background-clip:text;color:transparent;-webkit-text-fill-color:transparent;font-weight:800;font-size:13px;letter-spacing:0.06em;white-space:nowrap;}
.pv-nav5{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:6px;margin:12px 0 10px 0;}
.pv-nav-pill{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;min-height:52px;padding:6px 2px;border-radius:10px;border:0.5px solid rgba(226,232,240,0.22);background:#000000;color:#ffffff;text-decoration:none;font-size:11px;line-height:1.15;box-sizing:border-box;}
.pv-sec-lbl{font-size:12px;color:#cbd5e1;text-align:left;margin:6px 0 8px 2px;}
.pv-ctrl-row{display:grid;grid-template-columns:minmax(0,1fr) 48px;gap:8px;align-items:center;}
.pv-lang-btn{display:flex;align-items:center;justify-content:center;gap:6px;min-height:48px;width:100%;border-radius:10px;border:0.5px solid rgba(226,232,240,0.22);background:#000000;color:#ffffff;text-decoration:none;font-size:14px;box-sizing:border-box;}
.pv-tabs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin:12px 0 2px;}
.pv-tab{display:flex;width:100%;align-items:center;justify-content:center;min-height:48px;padding:0 10px;border-radius:10px;border:0.5px solid rgba(226,232,240,0.22);background:#000000;color:#ffffff;text-decoration:none;font-size:14px;white-space:nowrap;box-sizing:border-box;}
.pv-tab.active{border-color:#22c55e;box-shadow:inset 0 0 0 0.5px #22c55e;}
.pv-inp{font-family:inherit;outline:none;resize:none;display:block;width:100%;box-sizing:border-box;min-height:52px;margin:10px 0;padding:12px 14px;border-radius:10px;border:0.5px solid rgba(226,232,240,0.22);background:#000000;color:#ffffff;font-size:15px;text-align:center;text-align-last:center;}
.pv-btn{display:flex;width:100%;align-items:center;justify-content:center;min-height:50px;padding:0 18px;border-radius:10px;border:0.5px solid rgba(250,204,21,0.30);background:#000000;color:#ffffff;font-size:14px;cursor:pointer;text-decoration:none;box-sizing:border-box;}
.pv-muted{color:#cbd5e1;font-size:13px;line-height:1.5;}
footer a,footer a:link,footer a:visited,footer a:hover{color:#2dd4bf !important;text-decoration:none !important;text-decoration-line:none !important;border-bottom:0 !important;font-size:13px;white-space:nowrap;}
a[href="/creators"]{border:0.5px solid rgba(250,204,21,0.45) !important;white-space:nowrap !important;}a[href="/creators"] .wac-pv-ico{display:inline-block;font-size:1em;line-height:1;vertical-align:middle;margin-right:3px;}</style>
<style>footer a,footer a:link,footer a:visited,footer a:hover,footer a:active{display:inline-block !important;text-decoration:none !important;text-decoration-line:none !important;text-decoration-thickness:0 !important;border-bottom:0 !important;box-shadow:none !important;background-image:none !important;color:#2dd4bf !important;}#pvLangBtn span:last-child{top:50% !important;transform:translateY(-50%) !important;margin:0 !important;padding:0 !important;line-height:1 !important;}</style></head>
<body>
<div class="pv-wrap">
  <div class="pv-card" style="padding:14px 12px;">
    <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
      <a href="/" style="display:inline-flex;align-items:center;gap:8px;text-decoration:none;">
        <svg id="pvWacLogo" width="44" height="24" viewBox="0 0 64 32" aria-label="WAC">
          <circle cx="16" cy="16" r="12" fill="#0ea5e9" stroke="#38bdf8" stroke-width="1.5"/>
          <text x="32" y="21" fill="#ffffff" font-size="13" font-weight="800">WAC</text>
        </svg>
        <span class="pv-brand-title">WORLDWIDE AD CENTER</span>
      </a>
      <a href="/status" aria-label="Alerts" style="text-decoration:none;font-size:18px;">🔔</a>
    </div>
    <div class="pv-nav5">
      <a class="pv-nav-pill" href="/"><span>🏠</span><span>Home</span></a>
      <a class="pv-nav-pill" href="/directory"><span>🔍</span><span>Directory</span></a>
      <a class="pv-nav-pill" href="/tenders"><span>🏗️</span><span>Tenders</span></a>
      <a class="pv-nav-pill" href="/agencies"><span>🏢</span><span>Agencies</span></a>
      <a class="pv-nav-pill" href="/advertise"><span>📢</span><span>Advertise</span></a>
    </div>
    <div class="pv-sec-lbl">Section: People's Voice</div>
    <div class="pv-ctrl-row">
      <button id="pvLangBtn" type="button" class="pv-lang-btn" style="position:relative;padding:0 28px;cursor:pointer;"><span>🌐</span><span>English</span><span style="position:absolute;right:12px;top:50%;transform:translateY(-50%);font-size:12px;line-height:1;opacity:0.9;" style="position:absolute;right:12px;top:50%;transform:translateY(-50%);display:inline-flex;align-items:center;height:14px;font-size:12px;line-height:1;">⌄</span></button>
      <button id="pvMoreBtn" type="button" class="pv-lang-btn" aria-label="More pages" style="cursor:pointer;">⋮</button>
    </div>
  </div>
  <div class="pv-card">
    <h1 style="display:inline-flex;align-items:center;justify-content:center;gap:8px;margin:0 0 6px;">
      <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
        <rect x="9" y="3" width="6" height="11" rx="3" fill="#38bdf8"/>
        <path d="M5 11a7 7 0 0 0 14 0M12 18v3M8 21h8" stroke="#bef264" stroke-width="2" fill="none" stroke-linecap="round"/>
      </svg>
      <span>People's Voice</span>
    </h1>
    <p class="pv-muted" style="margin:0;">People's Voice is WAC's open stage for every person. Degree or no degree, city or village, famous or unknown, your knowledge, skill, creativity and experience have value here. Publish in your own language, build your identity, let the world discover your talent.</p>
    <div class="pv-tabs">
      <a class="pv-tab" data-pv-tab="feed" href="/creators?tab=feed">Feed</a>
      <a class="pv-tab" data-pv-tab="publish" href="/creators?tab=publish">Publish</a>
      <a class="pv-tab" data-pv-tab="profile" href="/creators?tab=profile">My Profile</a>
      <a class="pv-tab" data-pv-tab="market" href="/creators?tab=market">Market (Preview)</a>
    </div>
  </div>
  __BODY__
  <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:12px 0;">
    <a class="pv-tab" style="min-height:50px;" href="javascript:history.back()">◀ Back</a>
    <a class="pv-tab" style="min-height:50px;" href="/">🏠 Main Hub</a>
  </div>
  <footer class="pv-card" style="padding:14px 10px;">
    <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px 4px;align-items:center;justify-items:center;">
      <span role="link" tabindex="0" onclick="location.href=\'/disclaimer\'" style="color:#2dd4bf;font-size:13px;white-space:nowrap;cursor:pointer;text-decoration:none;">Read Disclaimer</span>
      <span role="link" tabindex="0" onclick="location.href=\'/promise\'" style="color:#2dd4bf;font-size:13px;white-space:nowrap;cursor:pointer;text-decoration:none;">Our Promise</span>
      <span role="link" tabindex="0" onclick="location.href=\'/about\'" style="color:#2dd4bf;font-size:13px;white-space:nowrap;cursor:pointer;text-decoration:none;">About WAC</span>
      <span role="link" tabindex="0" onclick="location.href=\'/ads-policy\'" style="color:#2dd4bf;font-size:13px;white-space:nowrap;cursor:pointer;text-decoration:none;">Ads Policy</span>
      <span role="link" tabindex="0" onclick="location.href=\'/privacy\'" style="color:#2dd4bf;font-size:13px;white-space:nowrap;cursor:pointer;text-decoration:none;">Privacy</span>
      <span role="link" tabindex="0" onclick="location.href=\'/terms\'" style="color:#2dd4bf;font-size:13px;white-space:nowrap;cursor:pointer;text-decoration:none;">Terms</span>
    </div>
    <p style="color:#22c55e;margin:24px 0 8px;">● System: Operational</p>
    <p style="color:#bef264;text-shadow:0 0 8px rgba(190,242,100,0.55);margin:0;">&copy; 2027 Worldwide Ad Center (WAC).<br>All rights reserved.</p>
  </footer>
</div>
<script>
(function () {
  var t = new URLSearchParams(location.search).get("tab") || "__ACTIVE_TAB__";
  document.querySelectorAll("[data-pv-tab]").forEach(function (a) {
    if (a.getAttribute("data-pv-tab") === t) {
      a.classList.add("active");
    }
  });
  fetch("/").then(function (r) { return r.text(); }).then(function (h) {
    var doc = new DOMParser().parseFromString(h, "text/html");
    var realSvg = doc.querySelector('a[href="/"] svg');
    var curSvg = document.getElementById("pvWacLogo");
    if (realSvg && curSvg && curSvg.parentNode) {
      curSvg.parentNode.replaceChild(realSvg.cloneNode(true), curSvg);
    }
  }).catch(function () {});

  document.querySelectorAll("footer a").forEach(function (a) {
    a.style.setProperty("text-decoration", "none", "important");
    a.style.setProperty("text-decoration-line", "none", "important");
    a.style.setProperty("border-bottom", "0", "important");
    a.style.setProperty("background-image", "none", "important");
  });
  function openPvSheet(items) {
    var old = document.getElementById("pvSheet");
    if (old) { old.remove(); }
    var box = document.createElement("div");
    box.id = "pvSheet";
    box.style.cssText = "position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);width:calc(100vw - 44px);max-width:310px;max-height:56vh;overflow-y:auto;z-index:99999;background:#020617;border:0.5px solid rgba(250,204,21,0.3);border-radius:14px;padding:0 12px 12px;box-sizing:border-box;";
    var top = document.createElement("div");
    top.style.cssText = "position:sticky;top:-10px;z-index:2;display:flex;justify-content:flex-end;background:#020617;padding:8px 0 6px;margin:0 0 6px;";
    var x = document.createElement("span");
    x.textContent = "×";
    x.setAttribute("role", "button");
    x.style.cssText = "color:#ffffff;font-size:24px;line-height:1;padding:2px 4px;cursor:pointer;";
    x.onclick = function () { box.remove(); };
    top.appendChild(x);
    box.appendChild(top);
    items.forEach(function (it) {
      var a = document.createElement("a");
      a.href = it[1];
      a.textContent = it[0];
      a.style.cssText = "display:block;width:100%;padding:9px 10px;margin:0 0 6px;border-radius:10px;border:0.5px solid rgba(226,232,240,0.22);background:#000000;color:#ffffff;text-decoration:none;text-align:center;font-size:14px;box-sizing:border-box;";
      box.appendChild(a);
    });
    document.body.appendChild(box);
  }
  var lb = document.getElementById("pvLangBtn");
  if (lb) {
    lb.onclick = function () {
      openPvSheet([
        ["English", "/creators?tab=feed&lang=en"],
        ["हिन्दी (Hindi)", "/creators?tab=feed&lang=hi"],
        ["বাংলা (Bengali)", "/creators?tab=feed&lang=bn"],
        ["中文 (Chinese)", "/creators?tab=feed&lang=zh"],
        ["日本語 (Japanese)", "/creators?tab=feed&lang=ja"],
        ["한국어 (Korean)", "/creators?tab=feed&lang=ko"],
        ["Español", "/creators?tab=feed&lang=es"],
        ["العربية (Arabic)", "/creators?tab=feed&lang=ar"],
        ["Nederlands", "/creators?tab=feed&lang=nl"],
        ["Français", "/creators?tab=feed&lang=fr"],
        ["Русский", "/creators?tab=feed&lang=ru"],
        ["Deutsch", "/creators?tab=feed&lang=de"],
        ["Português", "/creators?tab=feed&lang=pt"]
      ]);
    };
  }
  var mb = document.getElementById("pvMoreBtn");
  if (mb) {
    mb.onclick = function () {
      openPvSheet([
        ["Brands, Grants & Outreach", "/outreach"],
        ["Hiring & Brand Ambassadors", "/careers"]
      ]);
    };
  }

  var flb = document.getElementById("pvFormLangBtn");
  var flv = document.getElementById("pvLangVal");
  if (flb && flv) {
    flb.onclick = function () {
      var opts = [
        ["English", "en"], ["हिन्दी (Hindi)", "hi"], ["বাংলা (Bengali)", "bn"],
        ["中文 (Chinese)", "zh"], ["日本語 (Japanese)", "ja"], ["한국어 (Korean)", "ko"],
        ["Español", "es"], ["العربية (Arabic)", "ar"], ["Nederlands", "nl"],
        ["Français", "fr"], ["Русский", "ru"], ["Deutsch", "de"], ["Português", "pt"]
      ];
      openPvSheet(opts.map(function (o) { return [o[0], "#" + o[1]]; }));
      document.querySelectorAll("#pvSheet a").forEach(function (a, i) {
        a.onclick = function (ev) {
          ev.preventDefault();
          flv.value = opts[i][1];
          flb.textContent = opts[i][0];
          var sh = document.getElementById("pvSheet");
          if (sh) { sh.remove(); }
        };
      });
    };
  }
})();
</script>
</body>
</html>"""
    return (
        tpl.replace("__TITLE__", esc_t)
        .replace("__DESC__", esc_d)
        .replace("__OG_IMG__", og_img_tag)
        .replace("__BODY__", inner_html)
        .replace("__ACTIVE_TAB__", html.escape(active_tab or "feed"))
    )

@router.get("/creators", response_class=HTMLResponse)
def creators_hub(
    tab: str = Query("feed"),
    q: str = Query(""),
    lang: str = Query(""),
    category: str = Query(""),
    talent_type: str = Query(""),
    page: int = Query(1, ge=1),
):
    init_creators_db()
    ensure_talent_columns()
    ensure_talent_columns()
    tab = tab if tab in ("feed", "publish", "profile", "market") else "feed"
    if tab == "publish":
        body = (
            "<div class='pv-card'><h2>Publish Original Work</h2>"
            "<p class='pv-muted'>Free publishing. Creators keep ownership and grant WAC only a limited licence to host and display approved posts. Images: JPG, PNG, or WEBP up to 10 MB (auto-resized to 1600 px, EXIF/GPS removed). All posts wait for Admin review before appearing publicly.</p>"
            "<form id='pvForm' enctype='multipart/form-data'>"
            "<input class='pv-inp' name='handle' placeholder='Public @handle (e.g. poet_maya)' required>"
            "<input class='pv-inp' name='display_name' placeholder='Public display name' required>"
            "<select class='pv-inp' name='identity_mode'>"
            "<option value='username'>Show Username</option>"
            "<option value='pseudonym'>Show Pseudonym</option>"
            "<option value='real'>Show Real Name</option></select>"
            "<input class='pv-inp' name='title' placeholder='Title' required>"
            "<textarea class='pv-inp' name='body' rows='4' placeholder='Share your talent with the world: write your thesis, research, skill, technique, experience, analysis, investigation, tip, story, poem, song, invention, contribution, tour experience, or useful public information...' required></textarea>"
            "<input class='pv-inp' name='category' placeholder='Category (matches WAC 35 sectors)' value='16. Media, News & Publishing'>"
            "<input class='pv-inp' name='tags' placeholder='Tags (comma separated)'>"
            "<select class='pv-inp' name='lang'>"
            "<option value='en'>English</option>"
            "<option value='hi'>हिन्दी (Hindi)</option><option value='bn'>বাংলা (Bengali)</option>"
            "<option value='zh'>中文 (Chinese)</option><option value='ja'>日本語 (Japanese)</option>"
            "<option value='ko'>한국어 (Korean)</option><option value='es'>Español</option>"
            "<option value='ar'>العربية (Arabic)</option><option value='nl'>Nederlands</option>"
            "<option value='fr'>Français</option><option value='ru'>Русский</option>"
            "<option value='de'>Deutsch</option><option value='pt'>Português</option></select>"
            "<input class='pv-inp' type='file' name='image' accept='image/jpeg,image/png,image/webp'>"
            "<input class='pv-inp' name='source_url' placeholder='Optional official https:// source'>"
            "<label style='display:block;margin:10px 0;font-size:14px;'>"
            "<input type='checkbox' name='promo_opt_in' value='1'> Optional: allow WAC to consider this post for promotional display (can be withdrawn anytime)</label>"
            "<button class='pv-btn' type='submit'>Submit for Admin Review</button></form>"
            "<p id='pvMsg' class='pv-muted'></p>"
            "<script>"
            "var f=document.getElementById('pvForm');"
            "['title','body','tags'].forEach(function(k){var el=f.elements[k];var sv=localStorage.getItem('pv_draft_'+k);if(sv&&el){el.value=sv;}if(el){el.addEventListener('input',function(){localStorage.setItem('pv_draft_'+k,el.value);});}});"
            "f.onsubmit=function(e){e.preventDefault();var fd=new FormData(f);"
            "fetch('/api/v1/creators/posts',{method:'POST',body:fd}).then(function(r){return r.json().then(function(d){return {ok:r.ok,d:d};});}).then(function(res){"
            "var m=document.getElementById('pvMsg');if(!res.ok){m.textContent=res.d.detail||'Could not submit post.';return;}"
            "['title','body','tags'].forEach(function(k){localStorage.removeItem('pv_draft_'+k);});"
            "m.textContent='Submitted for Admin review. Reference ID: PV-'+res.d.id;f.reset();});};"
            "</script></div>"
        )
    elif tab == "market":
        body = (
            "<div class='pv-card'><h2>Creator Market (Draft Preview Only)</h2>"
            "<p class='pv-muted'>Listing preparation is free. Live checkout, payment collection, and seller payouts remain locked until payment-provider verification, tax/refund rules, and applicable legal review are completed. WAC does not guarantee views, reach, or sales.</p>"
            "<ul style='text-align:left;font-size:13px;color:#cbd5e1;line-height:1.55;padding-left:18px;margin:12px 0;'>"
            "<li><strong>Approval &amp; seller check:</strong> Only Admin-verified creators with approved listings can sell here.</li>"
            "<li><strong>Price &amp; payment:</strong> Shown in USD master pricing ($XX.XX USD, matching €XX.XX EUR reference) with fees listed upfront; payments use approved third-party channels only.</li>"
            "<li><strong>7-day confirmation window:</strong> After delivery proof is uploaded, you have 7 days (168 hours, UTC) to confirm receipt or open a dispute before finance review.</li>"
            "<li><strong>Disputes &amp; refunds:</strong> If an item is not delivered, differs from the approved listing, or infringes copyright, open a dispute within 7 days and upload evidence within 72 hours (UTC). Delivered digital files matching the preview are non-refundable unless corrupted or misdescribed.</li>"
            "<li><strong>Privacy:</strong> Private emails and phone numbers stay hidden; order progress uses your ORD- ID on /status.</li>"
            "</ul>"
            "<button type='button' class='pv-btn' disabled aria-disabled='true' style='opacity:0.55;cursor:not-allowed;margin-bottom:10px;'>Checkout Locked (Pending Legal Review)</button>"
            "<a class='pv-tab' href='/directory?tab=sectors'>Explore 35 Sectors</a></div>"
        )
    elif tab == "profile":
        body = (
            "<div class='pv-card'><h2>My Creator Profile &amp; Controls</h2>"
            "<p class='pv-muted'>Private account emails and phone numbers are never shown publicly. Use your handle URL (<code>/creators/@your_handle</code>) to share your portfolio or withdraw promotional opt-in anytime.</p>"
            "<a class='pv-tab' href='/contact'>Route Inquiries via Contact Admin</a></div>"
        )
    else:
        offset = (page - 1) * 20
        terms = _expand_query_terms(q)
        where, params = ["p.status = 'approved'"], []
        for col, val in (("p.lang", lang), ("p.category", category), ("p.talent_type", talent_type)):
            if val.strip():
                where.append(f"{col} = ?")
                params.append(val.strip())
        if q.strip():
            ql = "%" + q.strip().lower() + "%"
            where.append("(LOWER(p.title) LIKE ? OR LOWER(p.body) LIKE ? OR LOWER(p.tags) LIKE ? OR LOWER(p.talent_type) LIKE ? OR LOWER(p.location) LIKE ?)")
            params.extend([ql, ql, ql, ql, ql])
        sql = "SELECT p.*, c.handle, c.display_name, c.badge_label FROM creator_posts p LEFT JOIN creator_profiles c ON c.user_key = p.user_key WHERE " + " AND ".join(where) + " ORDER BY p.created_at DESC LIMIT 20 OFFSET ?"
        params.append(offset)
        with _conn() as con:
            rows = con.execute(sql, tuple(params)).fetchall()
        cards = []
        for row in rows:
            hay = f"{row['title']} {row['body']} {row['tags']} {row['category']} {row['talent_type'] or ''} {row['location'] or ''}".lower()
            if terms and not any(t in hay for t in terms):
                continue
            if lang and row["lang"] != lang:
                continue
            if category and category.lower() not in row["category"].lower():
                continue
            img_tag = (
                f"<img src='{html.escape(row['media_path'])}' loading='lazy' decoding='async' "
                f"style='max-width:100%;border-radius:10px;margin:10px 0;' alt='{html.escape(row['title'])}'>"
                if row["media_path"]
                else ""
            )
            badge = "Official Source Linked" if row["source_url"].startswith("https://") else "Community Post (Admin Reviewed)"
            h = html.escape(row["handle"] or "creator")
            cards.append(
                f"<div class='pv-card'><p class='pv-muted'>{html.escape(badge)} • {html.escape(row['lang'].upper())}</p>"
                f"<h3><a style='color:#ffffff;text-decoration:none;' href='/creators/p/{row['id']}'>{html.escape(row['title'])}</a></h3>"
                f"{img_tag}<p>{html.escape(row['body'])}</p>"
                f"<p class='pv-muted'>By <a style='color:#2dd4bf;text-decoration:none;' href='/creators/@{h}'>@{h}</a> ({html.escape(row['display_name'] or h)})</p></div>"
            )
        search_box = (
            "<form class='pv-card' method='get' action='/creators'>"
            "<input type='hidden' name='tab' value='feed'>"
            f"<input class='pv-inp' name='q' autocomplete='off' value='{html.escape(q)}' placeholder='Search talent, skills, topics, location'>"
            "<button class='pv-btn' type='submit'>Search</button></form>"
        )
        feed_html = "".join(cards) or "<div class='pv-card'><p class='pv-muted'>No approved posts yet. Be the first creator to submit under Publish.</p></div>"
        body = search_box + feed_html
    return _pv_inject_talent_ui_html(_shell_page("People's Voice", body, active_tab=tab))


@router.get("/creators/@{handle}", response_class=HTMLResponse)
def creator_profile_page(handle: str):
    init_creators_db()
    ensure_talent_columns()
    clean_h = handle.strip().lower().lstrip("@")
    with _conn() as con:
        prof = con.execute("SELECT * FROM creator_profiles WHERE handle = ?", (clean_h,)).fetchone()
        if not prof:
            return HTMLResponse(_shell_page("Creator Not Found", "<div class='pv-card'><p>Profile not found.</p></div>"), status_code=404)
        posts = con.execute(
            "SELECT * FROM creator_posts WHERE user_key = ? AND status = 'approved' ORDER BY created_at DESC",
            (prof["user_key"],),
        ).fetchall()
    items = "".join(
        f"<div class='pv-card'><h3><a style='color:#ffffff;text-decoration:none;' href='/creators/p/{p['id']}'>{html.escape(p['title'])}</a></h3>"
        f"<p>{html.escape(p['body'])}</p></div>"
        for p in posts
    ) or "<div class='pv-card'><p class='pv-muted'>No published creations yet.</p></div>"
    card = (
        f"<div class='pv-card'><h2>{html.escape(prof['display_name'])} (@{html.escape(prof['handle'])})</h2>"
        f"<p class='pv-muted'>{html.escape(prof['badge_label'])}</p>"
        f"<p>{html.escape(prof['bio'])}</p>"
        f"<a class='pv-tab' href='/contact?type=general'>Contact via WAC (Private Email Hidden)</a></div>"
    )
    return _shell_page(f"@{prof['handle']}", card + items, og_desc=prof["bio"] or prof["display_name"])


@router.get("/creators/p/{post_id}", response_class=HTMLResponse)
def creator_single_post(post_id: int):
    init_creators_db()
    ensure_talent_columns()
    with _conn() as con:
        row = con.execute(
            "SELECT p.*, c.handle, c.display_name FROM creator_posts p "
            "LEFT JOIN creator_profiles c ON c.user_key = p.user_key "
            "WHERE p.id = ? AND p.status = 'approved'",
            (post_id,),
        ).fetchone()
    if not row:
        return HTMLResponse(_shell_page("Post Not Found", "<div class='pv-card'><p>Post not found or awaiting review.</p></div>"), status_code=404)
    img_tag = (
        f"<img src='{html.escape(row['media_path'])}' loading='lazy' decoding='async' style='max-width:100%;border-radius:10px;margin:12px 0;' alt='{html.escape(row['title'])}'>"
        if row["media_path"]
        else ""
    )
    h = html.escape(row["handle"] or "creator")
    card = (
        f"<div class='pv-card'><p class='pv-muted'>Community Post (Admin Reviewed) • {html.escape(row['lang'].upper())}</p>"
        f"<h2>{html.escape(row['title'])}</h2>{img_tag}<p>{html.escape(row['body'])}</p>"
        f"<p class='pv-muted'>Creator: <a style='color:#2dd4bf;text-decoration:none;' href='/creators/@{h}'>@{h}</a></p>"
        f"<a class='pv-tab' href='/contact?type=complaint'>Report Post</a></div>"
    )
    return _shell_page(row["title"], card, og_desc=row["body"][:160], og_image=row["media_path"])


@router.post("/api/v1/creators/posts")
async def api_create_creator_post(
    request: Request,
    handle: str = Form(...),
    display_name: str = Form(...),
    identity_mode: str = Form("username"),
    title: str = Form(...),
    body: str = Form(...),
    category: str = Form("16. Media, News & Publishing"),
    talent_type: str = Form("Other Talent"),
    location: str = Form(""),
    tags: str = Form(""),
    lang: str = Form("en"),
    source_url: str = Form(""),
    promo_opt_in: int = Form(0),
    image: Optional[UploadFile] = File(None),
):
    init_creators_db()
    ensure_talent_columns()
    client_ip = request.client.host if request.client else "unknown"
    _rate_limit(f"post:{client_ip}", max_hits=10, window_s=60)

    clean_h = re.sub(r"[^a-z0-9_]", "", handle.strip().lower().lstrip("@"))
    if len(clean_h) < 3 or clean_h in RESERVED_HANDLES:
        raise HTTPException(status_code=400, detail="Choose a unique handle (3+ letters/numbers) not reserved by WAC.")

    media_path = ""
    media_meta = {}
    if image is not None and image.filename:
        raw = await image.read(MAX_IMAGE_BYTES + 1)
        media_path, media_meta = _validate_and_save_image(raw)

    safe_src = source_url.strip() if source_url.strip().startswith("https://") else ""
    now = int(time.time())
    user_key = hashlib.sha256(clean_h.encode("utf-8")).hexdigest()[:24]
    mode = identity_mode if identity_mode in ("real", "pseudonym", "username") else "username"

    with _conn() as con:
        con.execute(
            "INSERT OR IGNORE INTO creator_profiles (user_key, handle, display_name, identity_mode, bio, created_at) VALUES (?, ?, ?, ?, '', ?)",
            (user_key, clean_h, display_name.strip()[:80], mode, now),
        )
        cur = con.execute(
            "INSERT INTO creator_posts (user_key, title, body, category, talent_type, location, tags, lang, media_path, media_meta_json, source_url, promo_opt_in, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_key,
                title.strip()[:140],
                body.strip()[:4000],
                category.strip()[:80],
                (talent_type.strip() if talent_type.strip() in TALENT_TYPES else "Other Talent"),
                location.strip()[:120],
                tags.strip()[:200],
                lang.strip()[:8] or "en",
                media_path,
                json.dumps(media_meta),
                safe_src,
                1 if int(promo_opt_in or 0) == 1 else 0,
                "pending" if talent_type.strip() in PENDING_ONLY_TALENT_TYPES else "approved",
                now,
                now,
            ),
        )
        post_id = cur.lastrowid
    _saved_type = talent_type.strip() if talent_type.strip() in TALENT_TYPES else "Other Talent"
    _saved_status = "pending" if _saved_type in PENDING_ONLY_TALENT_TYPES else "approved"
    return JSONResponse({"id": post_id, "status": _saved_status, "talent_type": _saved_type, "media": media_meta}, status_code=201)


def _verify_staff_role(pin: str, staff_role: str = "", scope: str = "moderation") -> str:
    import hmac as _hmac
    given = (pin or "").strip()
    role = (staff_role or "").strip().lower()
    if not given:
        raise HTTPException(status_code=403, detail="Invalid or missing staff PIN")

    admin_pin = os.environ.get("ADMIN_PIN", "").strip()
    mod_pin = os.environ.get("WAC_MODERATOR_PIN", "").strip()
    fin_pin = os.environ.get("WAC_FINANCE_PIN", "").strip()

    if admin_pin and _hmac.compare_digest(given, admin_pin) and role in ("", "admin"):
        return "admin"
    if scope in ("queue", "moderation") and role == "moderator":
        if mod_pin and _hmac.compare_digest(given, mod_pin):
            return "moderator"
    if scope in ("queue", "finance") and role == "finance":
        if fin_pin and _hmac.compare_digest(given, fin_pin):
            return "finance"
    raise HTTPException(status_code=403, detail="Invalid or unauthorized staff role PIN")

@router.get("/api/v1/admin/creators/queue")
def api_admin_creators_queue(
    x_admin_pin: str = Header(""),
    x_staff_role: str = Header("admin"),
):
    init_creators_db()
    ensure_talent_columns()
    _check_admin_or_mod(x_admin_pin, x_staff_role)
    with _conn() as con:
        pending = [dict(r) for r in con.execute("SELECT * FROM creator_posts WHERE status = 'pending' ORDER BY created_at ASC").fetchall()]
        reports = [dict(r) for r in con.execute("SELECT * FROM creator_reports WHERE status = 'open' ORDER BY created_at ASC").fetchall()]
    return {"pending_posts": pending, "open_reports": reports}


@router.post("/api/v1/admin/creators/{post_id}/decision")
def api_admin_creators_decision(
    post_id: int,
    status: str = Form(...),
    admin_note: str = Form(""),
    x_admin_pin: str = Header(""),
    x_staff_role: str = Header("admin"),
):
    init_creators_db()
    ensure_talent_columns()
    role = _verify_staff_role(x_admin_pin, x_staff_role, scope="moderation")
    if status not in ("approved", "rejected", "correction_posted", "unpublished"):
        raise HTTPException(status_code=400, detail="Invalid moderation status.")
    now = int(time.time())
    with _conn() as con:
        con.execute(
            "UPDATE creator_posts SET status = ?, admin_note = ?, updated_at = ? WHERE id = ?",
            (status, admin_note.strip()[:500], now, post_id),
        )
        con.execute(
            "INSERT INTO creator_audit_log (actor_role, action, target_type, target_id, note, created_at) VALUES (?, ?, 'post', ?, ?, ?)",
            (role, status, str(post_id), admin_note.strip()[:500], now),
        )
    return {"id": post_id, "status": status, "reviewed_by": role}


# WAC_PV_TALENT_STAGE_V2
TALENT_TYPES = [
    "Thesis & Research", "Skills", "Contributions", "Techniques",
    "Analysis", "Investigations", "Tips & Tricks", "Tour & Travel",
    "Poem & Literature", "Story & Novel", "Song & Music", "Art & Design",
    "Photography & Video", "Invention & Innovation", "Science & Technology",
    "Education & Teaching", "Health & Fitness", "Agriculture & Farming",
    "Business Idea", "Cooking & Recipe", "Handicraft", "Culture & Heritage",
    "History", "Environment", "Social Service", "Public Warning",
    "News & Report", "Opinion & Voice", "Comedy & Entertainment", "Sports",
    "Other Talent",
]

TALENT_HELPER_PROMPTS = {
    "Skills": "What can you do? Explain step by step.",
    "Techniques": "What can you do? Explain step by step.",
    "Analysis": "What did you observe? What is your evidence and conclusion?",
    "Investigations": "What did you observe? What is your evidence and conclusion?",
    "Tips & Tricks": "What problem does your tip solve? Who will benefit?",
    "Tour & Travel": "Where did you go? Route, cost, best time, hidden place, warning?",
    "Contributions": "What good work did you do for society?",
    "Thesis & Research": "Topic, question, findings, future suggestion?",
}

PENDING_ONLY_TALENT_TYPES = {"Public Warning", "Investigations"}

def ensure_talent_columns() -> None:
    with _conn() as con:
        for col_sql in (
            "ALTER TABLE creator_posts ADD COLUMN talent_type TEXT NOT NULL DEFAULT 'Other Talent'",
            "ALTER TABLE creator_posts ADD COLUMN location TEXT NOT NULL DEFAULT ''",
        ):
            try:
                con.execute(col_sql)
            except Exception:
                pass


# WAC_PV_TALENT_FORM_WIRE_V1
def _pv_inject_talent_ui_html(html_out: str) -> str:
    if 'id="pv-talent-stage-ui"' in html_out:
        return html_out
    first8 = TALENT_TYPES[:8]
    rest23 = TALENT_TYPES[8:]
    import json as _json
    first8_js = _json.dumps(first8)
    rest23_js = _json.dumps(rest23)
    prompts_js = _json.dumps(TALENT_HELPER_PROMPTS)
    ui_snippet = (
        '<div id="pv-talent-stage-ui" style="display:none;"></div>'
        '<script>'
        '(function(){'
        'var FIRST8=' + first8_js + ';'
        'var REST23=' + rest23_js + ';'
        'var PROMPTS=' + prompts_js + ';'
        'var DRAFT_KEY="wac_pv_talent_draft_v1";'
        'var DEFAULT_PH="Share your talent with the world: write your thesis, research, skill, technique, experience, analysis, investigation, tip, story, poem, song, invention, contribution, tour experience, or useful public information...";'
        'function mount(){'
        'var form=document.querySelector(\'#pvForm, form[action*="/api/v1/creators/posts"]\');'
        'if(!form||form.dataset.pvTalentWired==="1"){return;}'
        'form.dataset.pvTalentWired="1";'
        'var h2=document.querySelector("h1,h2");'
        'if(h2&&!document.getElementById("pv-stage-tagline")){'
        'var tag=document.createElement("p");'
        'tag.id="pv-stage-tagline";'
        'tag.style.cssText="font-size:13px;color:#cbd5e1;line-height:1.55;margin:6px 0 12px;";'
        'tag.textContent="People\u2019s Voice is WAC\u2019s open stage for every person. Degree or no degree, city or village, famous or unknown, your knowledge, skill, creativity and experience have value here. Publish in your own language, build your identity, let the world discover your talent.";'
        'h2.parentNode.insertBefore(tag,h2.nextSibling);'
        '}'
        'var titleInp=form.querySelector(\'input[name="title"]\');'
        'if(titleInp){titleInp.placeholder="Title of your talent / work";}'
        'var bodyTa=form.querySelector(\'textarea[name="body"]\');'
        'if(bodyTa){bodyTa.placeholder=DEFAULT_PH;}'
        'var hiddenType=form.querySelector(\'input[name="talent_type"]\');'
        'if(!hiddenType){'
        'hiddenType=document.createElement("input");'
        'hiddenType.type="hidden";hiddenType.name="talent_type";hiddenType.value="Other Talent";'
        'form.appendChild(hiddenType);'
        '}'
        'if(bodyTa){'
        'var wrap=document.createElement("div");'
        'wrap.style.cssText="margin:8px 0 10px;display:flex;flex-wrap:wrap;gap:6px;";'
        'function makePill(label,extra){'
        'var b=document.createElement("button");'
        'b.type="button";b.textContent=label;'
        'if(extra){b.dataset.pvExtra="1";b.style.display="none";}'
        'b.style.cssText=(extra?"display:none;":"")+"padding:6px 10px;border-radius:999px;background:#000000;color:#ffffff;border:0.5px solid rgba(250,204,21,0.30);font-family:inherit;font-size:12px;line-height:1.2;cursor:pointer;";'
        'b.onclick=function(){'
        'hiddenType.value=label;'
        'wrap.querySelectorAll("button[data-pv-type]").forEach(function(x){x.style.border="0.5px solid rgba(250,204,21,0.30)";});'
        'b.style.border="0.5px solid #22c55e";'
        'bodyTa.placeholder=PROMPTS[label]||DEFAULT_PH;'
        'saveDraft();'
        '};'
        'b.dataset.pvType="1";'
        'return b;'
        '}'
        'FIRST8.forEach(function(t){wrap.appendChild(makePill(t,false));});'
        'var moreBtn=document.createElement("button");'
        'moreBtn.type="button";moreBtn.textContent="+ More Talent";'
        'moreBtn.style.cssText="padding:6px 10px;border-radius:999px;background:#000000;color:#facc15;border:0.5px solid rgba(250,204,21,0.45);font-family:inherit;font-size:12px;line-height:1.2;cursor:pointer;";'
        'var expanded=false;'
        'moreBtn.onclick=function(){'
        'expanded=!expanded;'
        'wrap.querySelectorAll("button[data-pv-extra]").forEach(function(x){x.style.display=expanded?"inline-block":"none";});'
        'moreBtn.textContent=expanded?"- Less Talent":"+ More Talent";'
        '};'
        'wrap.appendChild(moreBtn);'
        'REST23.forEach(function(t){wrap.appendChild(makePill(t,true));});'
        'bodyTa.parentNode.insertBefore(wrap,bodyTa);'
        '}'
        'var fileInp=form.querySelector(\'input[type="file"]\');'
        'if(fileInp){fileInp.setAttribute("accept","image/jpeg,image/png,image/webp");}'
        'if(!form.querySelector(\'input[name="location"]\')){'
        'var loc=document.createElement("input");'
        'loc.type="text";loc.name="location";loc.autocomplete="off";loc.placeholder="Location (optional)";'
        'loc.style.cssText="width:100%;box-sizing:border-box;padding:10px;margin:6px 0;border-radius:9px;background:#000000;color:#ffffff;border:0.5px solid rgba(250,204,21,0.30);font-family:inherit;outline:none;font-size:13px;";'
        'form.insertBefore(loc,form.querySelector(\'button[type="submit"]\'));'
        '}'
        'function saveDraft(){'
        'try{'
        'localStorage.setItem(DRAFT_KEY,JSON.stringify({'
        'title:titleInp?titleInp.value:"",'
        'body:bodyTa?bodyTa.value:"",'
        'talent_type:hiddenType.value'
        '}));'
        '}catch(e){}'
        '}'
        'try{'
        'var saved=JSON.parse(localStorage.getItem(DRAFT_KEY)||"null");'
        'if(saved){'
        'if(titleInp&&!titleInp.value&&saved.title){titleInp.value=saved.title;}'
        'if(bodyTa&&!bodyTa.value&&saved.body){bodyTa.value=saved.body;}'
        'if(saved.talent_type){hiddenType.value=saved.talent_type;}'
        '}'
        '}catch(e){}'
        '[titleInp,bodyTa].forEach(function(el){if(el){el.addEventListener("input",saveDraft);}});'
        'form.addEventListener("submit",function(){try{localStorage.removeItem(DRAFT_KEY);}catch(e){}});'
        '}'
        'if(document.readyState==="loading"){document.addEventListener("DOMContentLoaded",mount);}else{mount();}'
        '})();'
        '</script>'
    )
    return html_out.replace("</body>", ui_snippet + "</body>", 1) if "</body>" in html_out else html_out + ui_snippet


# WAC_PV_FEED_TALENT_FILTER_V1
_orig_pv_inject = _pv_inject_talent_ui_html
def _pv_inject_talent_ui_html(html_out: str) -> str:
    out = _orig_pv_inject(html_out)
    if 'id="pv-feed-talent-filter-js"' in out:
        return out
    import json as _json
    types_js = _json.dumps(TALENT_TYPES)
    snippet = (
        '<script id="pv-feed-talent-filter-js">'
        '(function(){'
        'var TYPES=' + types_js + ';'
        'function mountFeedFilter(){'
        'var params=new URLSearchParams(location.search);'
        'var tab=params.get("tab")||"feed";'
        'if(tab!=="feed"){return;}'
        'var filterForm=document.querySelector(\'form[action="/creators"], form[method="get"]\');'
        'if(!filterForm||filterForm.querySelector(\'select[name="talent_type"]\')){return;}'
        'var sel=document.createElement("select");'
        'sel.name="talent_type";'
        'sel.id="pv-filter-talent";'
        'sel.style.cssText="width:100%;box-sizing:border-box;padding:10px;margin:6px 0;border-radius:9px;background:#000000;color:#ffffff;border:0.5px solid rgba(250,204,21,0.30);font-family:inherit;outline:none;font-size:13px;";'
        'var allOpt=document.createElement("option");'
        'allOpt.value="";allOpt.textContent="All Talent Types (31)";'
        'sel.appendChild(allOpt);'
        'var cur=params.get("talent_type")||"";'
        'TYPES.forEach(function(t){'
        'var o=document.createElement("option");'
        'o.value=t;o.textContent=t;'
        'if(cur===t){o.selected=true;}'
        'sel.appendChild(o);'
        '});'
        'var catEl=filterForm.querySelector(\'select[name="category"], input[name="category"]\');'
        'if(catEl&&catEl.parentNode){catEl.parentNode.insertBefore(sel,catEl);}'
        'else{filterForm.insertBefore(sel,filterForm.firstChild);}'
        '}'
        'if(document.readyState==="loading"){document.addEventListener("DOMContentLoaded",mountFeedFilter);}else{mountFeedFilter();}'
        '})();'
        '</script>'
    )
    return out.replace("</body>", snippet + "</body>", 1) if "</body>" in out else out + snippet


# WAC_SAFE_TECH_BUNDLE_V1
import time as _pv_time
_PV_PIN_FAILS = {}

_orig_verify_role = _verify_staff_role
def _verify_staff_role(pin: str, staff_role: str = "", scope: str = "moderation") -> str:
    now = _pv_time.time()
    bucket = (staff_role or "admin").strip().lower() or "admin"
    recent = [t for t in _PV_PIN_FAILS.get(bucket, []) if now - t < 60.0]
    if len(recent) >= 20:
        _PV_PIN_FAILS[bucket] = recent
        raise HTTPException(status_code=429, detail="Too many invalid staff PIN attempts; wait 60 seconds")
    try:
        return _orig_verify_role(pin, staff_role=staff_role, scope=scope)
    except HTTPException:
        recent.append(now)
        _PV_PIN_FAILS[bucket] = recent
        raise

_orig_ensure_talent = ensure_talent_columns
def ensure_talent_columns() -> None:
    _orig_ensure_talent()
    with _conn() as con:
        try:
            con.execute(
                "CREATE INDEX IF NOT EXISTS idx_creator_posts_lookup "
                "ON creator_posts (status, talent_type, category, lang)"
            )
        except Exception:
            pass

_orig_inject_bundle = _pv_inject_talent_ui_html
def _pv_inject_talent_ui_html(html_out: str) -> str:
    out = _orig_inject_bundle(html_out)
    if 'id="pv-safe-a11y-lazy"' in out:
        return out
    patch = (
        '<script id="pv-safe-a11y-lazy">'
        '(function(){'
        'function enhance(){'
        'document.querySelectorAll("img").forEach(function(im){'
        'if(!im.getAttribute("loading")){im.setAttribute("loading","lazy");}'
        '});'
        'var fSel=document.getElementById("pv-filter-talent");'
        'if(fSel&&!fSel.getAttribute("aria-label")){fSel.setAttribute("aria-label","Filter by Talent Type");}'
        'document.querySelectorAll("button[data-pv-type]").forEach(function(b){'
        'if(!b.getAttribute("aria-label")){b.setAttribute("aria-label","Select Talent Type: "+b.textContent);}'
        '});'
        '}'
        'if(document.readyState==="loading"){document.addEventListener("DOMContentLoaded",enhance);}else{enhance();}'
        '})();'
        '</script>'
    )
    return out.replace("</body>", patch + "</body>", 1) if "</body>" in out else out + patch


# WAC_CREATORS_STACKED_PV_PILL
_orig_pv_stack = _pv_inject_talent_ui_html
def _pv_inject_talent_ui_html(html_out: str) -> str:
    out = _orig_pv_stack(html_out)
    if 'id="wac-pv-stacked-pill-js"' in out:
        return out
    js = (
        '<script id="wac-pv-stacked-pill-js">'
        '(function(){'
        'function fixPill(){'
        'document.querySelectorAll("a").forEach(function(a){'
        'var tx=(a.textContent||"").trim();'
        'var hr=a.getAttribute("href")||"";'
        'if((hr==="/"&&tx.indexOf("Home")!==-1&&tx.length<=12)||(hr==="/creators"&&tx.indexOf("People")!==-1&&!a.closest("#pvSheet"))){'
        'a.setAttribute("href","/creators");'
        'a.innerHTML="<span style=\\"display:block;font-size:13px;line-height:1.1;margin-bottom:2px;\\">&#127908;</span><span style=\\"display:block;font-size:9px;line-height:1.05;letter-spacing:-0.02em;white-space:nowrap;\\">People\u2019s Voice</span>";'
        'a.style.cssText="display:flex !important;flex-direction:column !important;align-items:center !important;justify-content:center !important;overflow:hidden !important;padding:6px 2px !important;border:0.5px solid rgba(250,204,21,0.45) !important;box-sizing:border-box !important;";'
        '}'
        '});'
        '}'
        'if(document.readyState==="loading"){document.addEventListener("DOMContentLoaded",fixPill);}else{fixPill();}'
        '})();'
        '</script>'
    )
    return out.replace("</body>", js + "</body>", 1) if "</body>" in out else out + js


# WAC_CREATORS_DRAWER_PARITY_V1
_orig_pv_drawer = _pv_inject_talent_ui_html
def _pv_inject_talent_ui_html(html_out: str) -> str:
    out = _orig_pv_drawer(html_out)
    if 'id="wac-pv-drawer-parity-js"' in out:
        return out
    js = (
        '<script id="wac-pv-drawer-parity-js">'
        '(function(){'
        'var LANG_ICONS={'
        '"English":"\\uD83C\\uDF10",'
        '"Hindi":"\\uD83C\\uDDEE\\uD83C\\uDDF3",'
        '"Bengali":"\\uD83C\\uDDE7\\uD83C\\uDDE9",'
        '"Chinese":"\\uD83C\\uDDE8\\uD83C\\uDDF3",'
        '"Japanese":"\\uD83C\\uDDEF\\uD83C\\uDDF5",'
        '"Korean":"\\uD83C\\uDDF0\\uD83C\\uDDF7",'
        '"Espa\\u00f1ol":"\\uD83C\\uDDEA\\uD83C\\uDDF8",'
        '"Arabic":"\\uD83C\\uDDF8\\uD83C\\uDDE6",'
        '"Nederlands":"\\uD83C\\uDDF3\\uD83C\\uDDF1"'
        '};'
        'function inPopupDrawer(el){'
        'var p=el.parentElement;'
        'if(!p){return null;}'
        'var pt=(p.textContent||"");'
        'var isMore=(pt.indexOf("Brands, Grants & Outreach")!==-1&&pt.indexOf("Hiring & Brand Ambassadors")!==-1);'
        'var isLang=(pt.indexOf("Hindi")!==-1&&pt.indexOf("Nederlands")!==-1);'
        'return (isMore||isLang)?p:null;'
        '}'
        'function styleSurrounding(){'
        'document.querySelectorAll(".pv-card").forEach(function(c){'
        'c.style.setProperty("border","0.5px solid rgba(250,204,21,0.30)","important");'
        'c.style.setProperty("border-radius","12px","important");'
        'c.style.setProperty("box-sizing","border-box","important");'
        '});'
        'document.querySelectorAll(".pv-tab,.pv-btn,.pv-inp").forEach(function(b){'
        'if(inPopupDrawer(b)){return;}'
        'var br=(b.style.border||"");'
        'if(br.indexOf("250,204,21")===-1&&br.indexOf("#22c55e")===-1){'
        'b.style.setProperty("border-width","0.5px","important");'
        'b.style.setProperty("border-style","solid","important");'
        'b.style.setProperty("border-color","rgba(250,204,21,0.30)","important");'
        '}'
        'b.style.setProperty("box-sizing","border-box","important");'
        '});'
        '}'
        'function styleRow(el,box,isActive){'
        'el.style.setProperty("display","flex","important");'
        'el.style.setProperty("align-items","center","important");'
        'el.style.setProperty("justify-content","flex-start","important");'
        'el.style.setProperty("text-align","left","important");'
        'el.style.setProperty("width","100%","important");'
        'el.style.setProperty("box-sizing","border-box","important");'
        'el.style.setProperty("padding","12px 14px","important");'
        'el.style.setProperty("margin","0 0 10px 0","important");'
        'el.style.setProperty("border-radius","10px","important");'
        'el.style.setProperty("font-size","14px","important");'
        'el.style.setProperty("line-height","1.25","important");'
        'if(isActive){'
        'el.style.setProperty("background","#15803d","important");'
        'el.style.setProperty("color","#ffffff","important");'
        'el.style.setProperty("border","1px solid rgba(34,197,94,0.55)","important");'
        '}else{'
        'el.style.setProperty("background","#111827","important");'
        'el.style.setProperty("color","#f8fafc","important");'
        'el.style.setProperty("border","1px solid rgba(148,163,184,0.28)","important");'
        '}'
        'box.style.setProperty("background","#0b1120","important");'
        'box.style.setProperty("border","1px solid rgba(148,163,184,0.25)","important");'
        'box.style.setProperty("border-radius","14px","important");'
        'box.style.setProperty("padding","14px","important");'
        'box.style.setProperty("box-sizing","border-box","important");'
        '}'
        'function syncDrawers(){'
        'styleSurrounding();document.querySelectorAll("p,div,span").forEach(function(el){var t=(el.textContent||"").trim();if(el.children.length<=1&&t.indexOf("System: Operational")!==-1&&t.length<=30){el.style.setProperty("color","#22c55e","important");el.style.setProperty("font-size","12px","important");el.style.setProperty("font-weight","500","important");el.style.setProperty("margin","14px 0 6px 0","important");}});'
        'document.querySelectorAll("a,button").forEach(function(el){'
        'var box=inPopupDrawer(el);'
        'if(!box){return;}'
        'var tx=(el.textContent||"").trim();'
        'if(tx.indexOf("Brands, Grants & Outreach")!==-1){'
        'el.textContent="\\uD83C\\uDF10  Brands, Grants & Outreach";'
        'styleRow(el,box,false);'
        '}else if(tx.indexOf("Hiring & Brand Ambassadors")!==-1){'
        'el.textContent="\\uD83E\\uDD1D  Hiring & Brand Ambassadors";'
        'styleRow(el,box,false);'
        '}else if(el.children.length===0){'
        'Object.keys(LANG_ICONS).forEach(function(k){'
        'if(tx.indexOf(k)!==-1&&tx.length<=28){'
        'if(tx.indexOf(LANG_ICONS[k])===-1){el.textContent=LANG_ICONS[k]+"  "+tx;}'
        'styleRow(el,box,k==="English");'
        '}'
        '});'
        '}'
        '});'
        '}'
        'if(document.readyState==="loading"){document.addEventListener("DOMContentLoaded",syncDrawers);}else{syncDrawers();}'
        'document.addEventListener("click",function(){setTimeout(syncDrawers,20);});'
        '})();'
        '</script>'
    )
    return out.replace("</body>", js + "</body>", 1) if "</body>" in out else out + js
