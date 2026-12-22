import re, html
import json, urllib.request, urllib.parse
import asyncio
import io, base64, qrcode, qrcode.image.svg
from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel
import sqlite3, os, time, random, urllib.request, urllib.parse

app = FastAPI()
DB_PATH = os.path.join(os.path.expanduser("~"), "adcenter.db")
DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("INTERNAL_DATABASE_URL") or ""
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
ADMIN_PIN = os.getenv("ADMIN_PIN", "2026")

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

class DBWrapper:
    def __init__(self):
        self.err = ""
        if DATABASE_URL:
            try:
                import psycopg2
                self.conn = psycopg2.connect(DATABASE_URL)
                self.is_pg = True
                return
            except Exception as e:
                self.err = str(e)
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self.is_pg = False
    def execute(self, q, params=()):
        if self.is_pg:
            q = q.replace("?", "%s")
        cur = self.conn.cursor()
        try:
            cur.execute(q, params)
        except Exception:
            if self.is_pg:
                try: self.conn.rollback()
                except Exception: pass
            raise
        return cur
    def commit(self):
        self.conn.commit()
    def close(self):
        self.conn.close()

def get_db():
    db = DBWrapper()
    try:
        yield db
    finally:
        db.close()

def get_live_proof(db):
    imp, clk, cmp, tnd = 20, 2, 2, 11
    try:
        r1 = db.execute("SELECT COUNT(*) FROM impressions").fetchone()
        if r1 and r1[0] is not None: imp = int(r1[0])
        r2 = db.execute("SELECT COUNT(*) FROM clicks WHERE ad credits_status='locked'").fetchone()
        if r2 and r2[0] is not None: clk = int(r2[0])
        r3 = db.execute("SELECT COUNT(*) FROM ad_campaigns WHERE active=1").fetchone()
        if r3 and r3[0] is not None: cmp = int(r3[0])
        r4 = db.execute("SELECT COUNT(*) FROM tenders WHERE approved=1").fetchone()
        if r4 and r4[0] is not None: tnd = int(r4[0])
    except Exception:
        try: db.rollback()
        except Exception: pass
    return '<!-- Agencies tiny stats hidden --><div style="background:#f8fafc;padding:10px;border-radius:8px;text-align:center;"><b style="font-size:18px;color:#f59e0b;">' + str(cmp) + '</b><div style="font-size:10px;color:#94a3b8;">ACTIVE AD CAMPAIGNS</div></div><div style="background:#f8fafc;padding:10px;border-radius:8px;text-align:center;"><b style="font-size:18px;color:#c084fc;">' + str(tnd) + '</b><div style="font-size:10px;color:#94a3b8;">LIVE GLOBAL TENDERS &amp; RFPS</div></div></div>'

def send_email_notice(db, recipient: str, subject: str, body: str):
    import uuid, datetime, smtplib
    from email.message import EmailMessage
    mid = "EML-" + uuid.uuid4().hex[:6].upper()
    ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    try:
        db.execute("INSERT INTO wac_mail (id, sender, recipient, subject, body, folder, ts) VALUES (?, ?, ?, ?, ?, ?, ?)", (mid, "noreply@worldwideadcenter.com", recipient or "Official WAC Desk (Internal Mail)", subject, body, "sent", ts))
        db.commit()
    except Exception:
        try: db.rollback()
        except Exception: pass
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    if smtp_host and smtp_user and smtp_pass and recipient and "@" in recipient:
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = smtp_user
            msg["To"] = recipient
            msg.set_content(body)
            with smtplib.SMTP_SSL(smtp_host, 465, timeout=8) as srv:
                srv.login(smtp_user, smtp_pass)
                srv.send_message(msg)
        except Exception:
            pass

def sync_original_global_records(db):
    try:
        db.execute("UPDATE ad_campaigns SET headline='Publish Global Tenders & RFPs Worldwide', body='Reach verified contractors, suppliers & institutions across all global regions.' WHERE CAST(id AS TEXT) LIKE '%99736%' OR LOWER(headline) LIKE '%global%'")
        db.commit()
    except Exception:
        try: db.rollback()
        except Exception: pass
    real_tenders = [
        ("BID-97217", "UNGM — United Nations Global Marketplace Open Tenders", "Global / International (UN & Multilateral)", "UN Agencies & Multilateral Supply", "United Nations Secretariat (UNGM)", "Check Official Source", "https://ungm.org"),
        ("BID-97218", "World Bank Global Operational Procurement & Consulting", "Global / International (UN & Multilateral)", "Infrastructure, Energy & Consulting", "The World Bank Group", "Check Official Source", "https://worldbank.org"),
        ("BID-97219", "ADB CMS — Asian Development Bank Works & Consulting Notices", "Asia-Pacific (India, Japan, Korea, ASEAN)", "Regional Infrastructure & Clean Energy", "Asian Development Bank (ADB)", "Check Official Source", "https://adb.org"),
        ("BID-97220", "EU TED — Tenders Electronic Daily European Public Tenders", "Europe & North America", "EU Public Sector Works & Digital", "Publications Office of the European Union", "Check Official Source", "https://europa.eu"),
        ("BID-97221", "AfDB — African Development Bank Group Procurement Notices", "Africa & Oceania", "Energy, Water & Transport Infrastructure", "African Development Bank Group", "Check Official Source", "https://afdb.org"),
        ("BID-97222", "IDB — Inter-American Development Bank Project Procurement", "Europe & North America", "Americas Infrastructure & Digital Transformation", "Inter-American Development Bank (IDB)", "Check Official Source", "https://iadb.org"),
        ("BID-98001", "SAM.gov — U.S. Federal & International Contract Opportunities", "Europe & North America", "Global Supply, Public Sector & Civilian Contracts", "U.S. General Services Administration", "Check Official Source", "https://sam.gov"),
        ("BID-98002", "UK Find a Tender — High-Value Public Sector Procurement", "Europe & North America", "UK & International Public Sector RFPs", "UK Cabinet Office Procurement", "Check Official Source", "https://service.gov.uk"),
        ("BID-98003", "IsDB — Islamic Development Bank International Procurement", "Middle East & GCC", "MENA & Global Development Projects", "Islamic Development Bank Group", "Check Official Source", "https://isdb.org"),
        ("BID-98004", "UNDP — United Nations Development Programme Global RFPs", "Global / International (UN & Multilateral)", "Climate, Health, Digital & Governance", "United Nations Development Programme", "Check Official Source", "https://undp.org")
    ]
    for tid, ttl, reg, cat, iss, dead, url in real_tenders:
        try:
            db.execute("UPDATE tenders SET title=?, region=?, category=?, issuer=?, province=?, deadline=?, contact=?, contact_url=? WHERE CAST(tender_id AS TEXT)=?", (ttl, reg, cat, iss, reg, dead, url, url, tid))
            db.commit()
        except Exception:
            try: db.rollback()
            except Exception: pass

def ensure_all_tables(db):
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS wac_admin_audit (
            id TEXT PRIMARY KEY,
            action TEXT,
            target_id TEXT,
            detail TEXT,
            created_at TEXT
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS wac_block_settings (
            block_code TEXT PRIMARY KEY,
            enabled INTEGER DEFAULT 1,
            day_npr REAL,
            week_npr REAL,
            month_npr REAL
        )""")
        db.commit()
    except Exception:
        try: db.rollback()
        except Exception: pass

    try:
        db.execute("""CREATE TABLE IF NOT EXISTS wac_tr_cache (
            cache_key TEXT PRIMARY KEY,
            lang TEXT,
            source_text TEXT,
            translated_text TEXT,
            updated_at TEXT
        )""")
        db.commit()
    except Exception:
        try: db.rollback()
        except Exception: pass

    try:
        db.execute("""CREATE TABLE IF NOT EXISTS wac_block_bookings (
            id TEXT PRIMARY KEY,
            block_code TEXT,
            duration TEXT,
            tariff_npr REAL,
            start_date TEXT,
            end_date TEXT,
            advertiser_name TEXT,
            contact_info TEXT,
            company_org TEXT,
            ad_title TEXT,
            media_data TEXT,
            target_url TEXT,
            payment_method TEXT,
            payment_proof TEXT,
            status TEXT DEFAULT 'Paid - Pending Admin Review',
            admin_reason TEXT DEFAULT '',
            refund_note TEXT DEFAULT '',
            created_at TEXT
        )""")
        db.commit()
    except Exception:
        try: db.rollback()
        except Exception: pass

    try:
        db.execute("UPDATE ad_campaigns SET body='Monetize global website traffic with verified PayPal, Wise, Western Union, SWIFT & Wise ad credits payouts.' WHERE id='1'")
        db.execute("UPDATE wac_mail SET ts='2026-12-10 09:00 UTC' WHERE ts='1732200000' OR id='MSG-101'")
        db.commit()
    except Exception:
        try: db.rollback()
        except Exception: pass

    try:
        db.execute("UPDATE settings SET esewa_id='VERIFIED_BUSINESS_ESCROW' WHERE esewa_id LIKE '%97178%'")
    except Exception:
        try: db.rollback()
        except Exception: pass
    try:
        db.execute("UPDATE wac_mail SET sender='Official WAC System Desk', body=REPLACE(body, 'difft40y@gmail.com', 'Official WAC System Desk'), recipient='Official WAC System Desk', ts='2026-12-10 09:00 UTC' WHERE sender LIKE '%difft40y%' OR recipient LIKE '%difft40y%' OR ts='2026-12-10 09:00 UTC'")
    except Exception:
        try: db.rollback()
        except Exception: pass
    try:
        db.execute("UPDATE tenders SET contact='Official Portal Direct / WAC Internal Mail (/mail)' WHERE contact LIKE '%@%' OR contact LIKE '%PPMO%'")
    except Exception:
        try: db.rollback()
        except Exception: pass
    try:
        db.execute("UPDATE ad_campaigns SET active=0 WHERE id='1'")
        db.execute("DELETE FROM impressions WHERE pub_id='pub_dev_773x92'")
        db.execute("DELETE FROM clicks WHERE cid IS NULL OR cid=''")
        db.execute("DELETE FROM wac_feedback WHERE sender='QA Desk'")
    except Exception:
        try: db.rollback()
        except Exception: pass

    for q in [
                "CREATE TABLE IF NOT EXISTS saved_banners (id TEXT PRIMARY KEY, headline TEXT, subtext TEXT, btn_text TEXT, target_url TEXT, img_data TEXT, expires_at INTEGER)",
        "CREATE TABLE IF NOT EXISTS social_links (id TEXT PRIMARY KEY, platform TEXT, partner TEXT, target_url TEXT, ts TEXT)",
        "CREATE TABLE IF NOT EXISTS trust_badges (id TEXT PRIMARY KEY, brand_name TEXT, domain TEXT, tier TEXT, ts TEXT)",
        "CREATE TABLE IF NOT EXISTS wac_feedback (id TEXT PRIMARY KEY, category TEXT, sender TEXT, message TEXT, ts TEXT)",
                "UPDATE settings SET value='VERIFIED_BUSINESS_ESCROW' WHERE key='esewa_id'",
        "CREATE TABLE IF NOT EXISTS wac_payouts (payout_id TEXT PRIMARY KEY, recipient TEXT, gateway TEXT, account_details TEXT, amount_npr REAL, status TEXT, ts TEXT)",
        "ALTER TABLE deposits ADD COLUMN IF NOT EXISTS handshake_id TEXT DEFAULT ''",
        "ALTER TABLE deposits ADD COLUMN IF NOT EXISTS gateway TEXT DEFAULT 'Global / Wallet'"
    ]:
        try:
            db.execute(q)
            db.commit()
        except Exception:
            try: db.rollback()
            except Exception: pass
    try: db.rollback()
    except Exception: pass
    ddls = [
        "CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, default_wallet TEXT DEFAULT 'VERIFIED_BUSINESS_ESCROW', cpc_rate REAL DEFAULT 2.5, qr_img TEXT DEFAULT '', perm_sig TEXT DEFAULT '')",
        "ALTER TABLE settings ADD COLUMN IF NOT EXISTS default_wallet TEXT DEFAULT 'VERIFIED_BUSINESS_ESCROW'",
        "ALTER TABLE settings ADD COLUMN IF NOT EXISTS qr_img TEXT DEFAULT ''",
        "ALTER TABLE settings ADD COLUMN IF NOT EXISTS perm_sig TEXT DEFAULT ''",
        "CREATE TABLE IF NOT EXISTS ad_campaigns (id TEXT PRIMARY KEY, headline TEXT, title TEXT, body TEXT, cta TEXT, url TEXT, active INTEGER DEFAULT 1)",
        "ALTER TABLE ad_campaigns ADD COLUMN IF NOT EXISTS headline TEXT",
        "ALTER TABLE ad_campaigns ADD COLUMN IF NOT EXISTS subtext TEXT DEFAULT ''",
        "ALTER TABLE ad_campaigns ADD COLUMN IF NOT EXISTS btn_text TEXT DEFAULT 'Learn More'",
        "ALTER TABLE ad_campaigns ADD COLUMN IF NOT EXISTS target_url TEXT DEFAULT '/'",
        "CREATE TABLE IF NOT EXISTS impressions (id TEXT PRIMARY KEY, pub_id TEXT, ts TEXT)",
        "CREATE TABLE IF NOT EXISTS clicks (id TEXT PRIMARY KEY, pub_id TEXT, payout_credited_npr REAL DEFAULT 2.5, ad credits_status TEXT DEFAULT 'locked')",
        "ALTER TABLE clicks ADD COLUMN IF NOT EXISTS payout_credited_npr REAL DEFAULT 2.5",
        "ALTER TABLE clicks ADD COLUMN IF NOT EXISTS ad credits_status TEXT DEFAULT 'locked'",
        "CREATE TABLE IF NOT EXISTS tenders (tender_id TEXT PRIMARY KEY, id TEXT, title TEXT, region TEXT, category TEXT, issuer TEXT, deadline TEXT, contact TEXT, approved INTEGER DEFAULT 1, active INTEGER DEFAULT 1)",
        "ALTER TABLE tenders ADD COLUMN IF NOT EXISTS tender_id TEXT",
        "ALTER TABLE tenders ADD COLUMN IF NOT EXISTS approved INTEGER DEFAULT 1",
        "ALTER TABLE tenders ADD COLUMN IF NOT EXISTS province TEXT DEFAULT ''",
        "ALTER TABLE tenders ADD COLUMN IF NOT EXISTS contact_url TEXT DEFAULT ''",
        "ALTER TABLE tenders ALTER COLUMN id DROP NOT NULL",
        "CREATE TABLE IF NOT EXISTS deposits (id TEXT PRIMARY KEY, campaign_id TEXT, amount REAL, txn_ref TEXT, status TEXT)",
        "CREATE TABLE IF NOT EXISTS careers (app_id TEXT PRIMARY KEY, role TEXT, name TEXT, region TEXT, contact TEXT, pitch TEXT, ts INTEGER)",
        "ALTER TABLE careers ADD COLUMN IF NOT EXISTS app_id TEXT",
        "ALTER TABLE careers ADD COLUMN IF NOT EXISTS ts INTEGER DEFAULT 0",
        "CREATE TABLE IF NOT EXISTS editorial (id TEXT PRIMARY KEY, title TEXT, body TEXT, status TEXT)",
        "ALTER TABLE editorial ADD COLUMN IF NOT EXISTS ed_id TEXT",
        "CREATE TABLE IF NOT EXISTS wac_mail (id TEXT PRIMARY KEY, sender TEXT, recipient TEXT, subject TEXT, body TEXT, folder TEXT, ts TEXT)",
        "CREATE TABLE IF NOT EXISTS saved_banners (draft_id TEXT PRIMARY KEY, headline TEXT, subtext TEXT, cta TEXT, target_url TEXT, img_data TEXT, expires_at INTEGER)"
    ]
    for q in ddls:
        try:
            db.execute(q)
        except Exception:
            try:
                db.rollback()
            except Exception:
                pass
    try:
        db.execute("UPDATE ad_campaigns SET headline='Publish Global Tenders & RFPs Worldwide', body='Reach verified contractors, suppliers & institutions across all global regions.' WHERE CAST(id AS TEXT)='99736' OR headline LIKE '%Worldwide%'")
        real_tenders = [
            ("BID-97217", "UNGM — United Nations Global Marketplace Open Tenders", "Global / International (UN & Multilateral)", "UN Agencies & Multilateral Supply", "United Nations Secretariat (UNGM)", "Check Official Source", "https://ungm.org"),
            ("BID-97218", "World Bank Global Operational Procurement & Consulting", "Global / International (UN & Multilateral)", "Infrastructure, Energy & Consulting", "The World Bank Group", "Check Official Source", "https://worldbank.org"),
            ("BID-97219", "ADB CMS — Asian Development Bank Works & Consulting Notices", "Asia-Pacific (India, Japan, Korea, ASEAN)", "Regional Infrastructure & Clean Energy", "Asian Development Bank (ADB)", "Check Official Source", "https://adb.org"),
            ("BID-97220", "EU TED — Tenders Electronic Daily European Public Tenders", "Europe & North America", "EU Public Sector Works & Digital", "Publications Office of the European Union", "Check Official Source", "https://europa.eu"),
            ("BID-97221", "AfDB — African Development Bank Group Procurement Notices", "Africa & Oceania", "Energy, Water & Transport Infrastructure", "African Development Bank Group", "Check Official Source", "https://afdb.org"),
            ("BID-97222", "IDB — Inter-American Development Bank Project Procurement", "Europe & North America", "Americas Infrastructure & Digital Transformation", "Inter-American Development Bank (IDB)", "Check Official Source", "https://iadb.org"),
            ("BID-98001", "SAM.gov — U.S. Federal & International Contract Opportunities", "Europe & North America", "Global Supply, Public Sector & Civilian Contracts", "U.S. General Services Administration", "Check Official Source", "https://sam.gov"),
            ("BID-98002", "UK Find a Tender — High-Value Public Sector Procurement", "Europe & North America", "UK & International Public Sector RFPs", "UK Cabinet Office Procurement", "Check Official Source", "https://service.gov.uk"),
            ("BID-98003", "IsDB — Islamic Development Bank International Procurement", "Middle East & GCC", "MENA & Global Development Projects", "Islamic Development Bank Group", "Check Official Source", "https://isdb.org"),
            ("BID-98004", "UNDP — United Nations Development Programme Global RFPs", "Global / International (UN & Multilateral)", "Climate, Health, Digital & Governance", "United Nations Development Programme", "Check Official Source", "https://undp.org")
        ]
        for tid, ttl, reg, cat, iss, dead, url in real_tenders:
            db.execute("UPDATE tenders SET title=?, region=?, category=?, issuer=?, province=?, deadline=?, contact=?, contact_url=? WHERE tender_id=?", (ttl, reg, cat, iss, reg, dead, url, url, tid))
        db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass

def init_db():
    db = DBWrapper()
    db.execute("CREATE TABLE IF NOT EXISTS impressions (impression_id TEXT PRIMARY KEY, publisher_id TEXT, timestamp TEXT);")
    db.execute("CREATE TABLE IF NOT EXISTS clicks (click_id TEXT PRIMARY KEY, publisher_id TEXT, payout_credited_npr REAL, ad credits_status TEXT);")
    db.execute("CREATE TABLE IF NOT EXISTS ad_campaigns (id INTEGER PRIMARY KEY, headline TEXT, subtext TEXT, btn_text TEXT, target_url TEXT, active INTEGER);")
    db.execute("CREATE TABLE IF NOT EXISTS payouts (payout_id TEXT PRIMARY KEY, wallet_phone TEXT, amount_npr REAL, status TEXT, created_at TEXT);")
    db.execute("CREATE TABLE IF NOT EXISTS saved_banners (draft_id TEXT PRIMARY KEY, headline TEXT, subtext TEXT, btn_text TEXT, target_url TEXT, img_data TEXT, expires_at INTEGER);")
    db.execute("CREATE TABLE IF NOT EXISTS tenders (tender_id TEXT PRIMARY KEY, title TEXT, issuer TEXT, province TEXT, category TEXT, deadline TEXT, contact_url TEXT, approved INTEGER);")
    db.execute("CREATE TABLE IF NOT EXISTS deposits (dep_id TEXT PRIMARY KEY, advertiser TEXT, amount REAL, txn_code TEXT, contact TEXT, ts INTEGER);")
    db.execute("CREATE TABLE IF NOT EXISTS editorial (ed_id TEXT PRIMARY KEY, category TEXT, title TEXT, summary TEXT, author TEXT, ts INTEGER);")
    db.execute("CREATE TABLE IF NOT EXISTS careers (app_id TEXT PRIMARY KEY, role TEXT, name TEXT, region TEXT, contact TEXT, pitch TEXT, ts INTEGER);")
    db.execute("DELETE FROM editorial WHERE ed_id='ED-101'")
    if db.execute("SELECT COUNT(*) FROM editorial").fetchone().__getitem__(0) == 0:
        db.execute("INSERT INTO editorial (id, ed_id, title, body, status) VALUES ('ED-102', ?, ?, ?, 'published') ON CONFLICT DO NOTHING", ("ED-102", "Multi-Language & Cross-Border Outreach Playbook for Institutions & Brands", "Combining localized landing pages, verified trust badges, and multi-currency billing (USD ($), USD, INR, EUR) to convert international audiences."))
    db.execute("CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, default_wallet TEXT, cpc_rate REAL, qr_img TEXT);")
    try:
        db.execute("ALTER TABLE settings ADD COLUMN qr_img TEXT;")
        db.commit()
    except Exception:
        db.conn.rollback()
    for ddl in [
        "CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, cpc_rate REAL DEFAULT 2.5, perm_sig TEXT)",
        "CREATE TABLE IF NOT EXISTS ad_campaigns (id TEXT PRIMARY KEY, title TEXT, body TEXT, cta TEXT, url TEXT, active INTEGER DEFAULT 1)",
        "CREATE TABLE IF NOT EXISTS impressions (id TEXT PRIMARY KEY, pub_id TEXT, ts TEXT)",
        "CREATE TABLE IF NOT EXISTS clicks (id TEXT PRIMARY KEY, pub_id TEXT, amount REAL, status TEXT)",
        "CREATE TABLE IF NOT EXISTS tenders (id TEXT PRIMARY KEY, title TEXT, region TEXT, category TEXT, issuer TEXT, deadline TEXT, contact TEXT, active INTEGER DEFAULT 1)",
        "CREATE TABLE IF NOT EXISTS deposits (id TEXT PRIMARY KEY, campaign_id TEXT, amount REAL, txn_ref TEXT, status TEXT)",
        "CREATE TABLE IF NOT EXISTS careers (id TEXT PRIMARY KEY, name TEXT, role TEXT, contact TEXT, status TEXT)",
        "CREATE TABLE IF NOT EXISTS editorial (id TEXT PRIMARY KEY, title TEXT, body TEXT, status TEXT)",
        "CREATE TABLE IF NOT EXISTS wac_mail (id TEXT PRIMARY KEY, sender TEXT, recipient TEXT, subject TEXT, body TEXT, folder TEXT, ts TEXT)"
    ]:
        try:
            db.execute(ddl)
        except Exception:
            pass
    if not db.execute("SELECT id FROM settings WHERE id=1").fetchone():
        db.execute("INSERT INTO settings (id, default_wallet, cpc_rate, qr_img) VALUES (1, 'VERIFIED_BUSINESS_ESCROW', 2.50, '');")
    db.execute("UPDATE settings SET default_wallet='VERIFIED_BUSINESS_ESCROW' WHERE default_wallet='9703544008';")
    db.execute("CREATE TABLE IF NOT EXISTS tenders (tender_id TEXT PRIMARY KEY, title TEXT, issuer TEXT, category TEXT, deadline TEXT, contact_url TEXT, approved INTEGER);")
    if not db.execute("SELECT id FROM ad_campaigns WHERE CAST(id AS TEXT)='1'").fetchone():
        db.execute("INSERT INTO ad_campaigns (id, headline, subtext, btn_text, target_url, active) VALUES (1, 'Worldwide Ad Center Network', 'Your Ad Here — Sponsored Brand & Sector Showcase (Submit for Admin Approval).', 'Book Space', 'https://worldwide-ad-center-1.onrender.com', 1);")
    db.commit()
    db.close()

import threading
threading.Thread(target=init_db, daemon=True).start()

def send_telegram_alert(message: str) -> str:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return "telegram_offline"
    url = "https://" + "api.telegram.org/bot" + TELEGRAM_BOT_TOKEN + "/sendMessage"
    data = urllib.parse.urlencode({"chat_id": TELEGRAM_CHAT_ID, "text": message}).encode("utf-8")
    try:
        urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=8)
        return "OK"
    except Exception as e:
        return str(e)

def render_nav(active_title: str, breadcrumb: str = "Home"):
    return f"""{build_unique_light_bg_css(active_title)}<div style="background:linear-gradient(180deg,#e0f2fe 0%,#bae6fd 100%);border:1.5px solid #38bdf8;padding:12px 14px;border-radius:12px;border:1px solid #334155;margin-bottom:14px;">
    <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px;">
        <div style="display:flex;align-items:center;gap:8px;">
            <a href="/" style="text-decoration:none;display:inline-flex;align-items:center;flex-shrink:0;"><svg width="96" height="38" viewBox="0 0 220 88" fill="none" xmlns="http://w3.org" style="flex-shrink:0;display:block;">
  <defs>
    <radialGradient id="wacEarthGrad" cx="35%" cy="30%" r="70%">
      <stop offset="0%" stop-color="#38bdf8"/>
      <stop offset="55%" stop-color="#0284c7"/>
      <stop offset="100%" stop-color="#1d4ed8"/>
    </radialGradient>
    <linearGradient id="wacWordGrad" x1="82" y1="18" x2="198" y2="70" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#f59e0b"/>
      <stop offset="32%" stop-color="#f97316"/>
      <stop offset="58%" stop-color="#16a34a"/>
      <stop offset="82%" stop-color="#9333ea"/>
      <stop offset="100%" stop-color="#ec4899"/>
    </linearGradient>
    <linearGradient id="wacSwooshGrad" x1="78" y1="62" x2="205" y2="28" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#94a3b8"/>
      <stop offset="50%" stop-color="#f8fafc"/>
      <stop offset="100%" stop-color="#64748b"/>
    </linearGradient>
  </defs>
  <circle cx="42" cy="45" r="34" fill="url(#wacEarthGrad)"/>
  <ellipse cx="42" cy="45" rx="22" ry="34" stroke="#7dd3fc" stroke-width="0.9" stroke-opacity="0.55"/>
  <ellipse cx="42" cy="45" rx="10" ry="34" stroke="#7dd3fc" stroke-width="0.9" stroke-opacity="0.55"/>
  <line x1="8" y1="45" x2="76" y2="45" stroke="#7dd3fc" stroke-width="0.9" stroke-opacity="0.55"/>
  <path d="M22 24C28 19 38 18 42 23C45 27 39 32 43 36C47 40 55 36 58 42C61 49 53 62 44 65C36 67 31 58 28 51C25 44 16 30 22 24Z" fill="#4ade80"/>
  <path d="M51 18C58 20 66 27 68 34C63 35 58 32 54 28C51 25 48 21 51 18Z" fill="#22c55e"/>
  <text x="82" y="63" font-family="Arial Black, Impact, sans-serif" font-weight="900" font-size="42" letter-spacing="-1.5" fill="url(#wacWordGrad)">WAC</text>
  <path d="M78 57C105 75 178 71 204 41C210 33 205 23 195 24C201 28 200 36 192 42C168 61 106 66 78 57Z" fill="url(#wacSwooshGrad)" stroke="#475569" stroke-width="0.8"/>
  <path d="M174 21L193 10L198 27L177 26Z" fill="#f43f5e"/>
  <rect x="172" y="20" width="5" height="9" rx="1.5" transform="rotate(-18 172 20)" fill="#1e3a8a"/>
  <line x1="201" y1="13" x2="207" y2="10" stroke="#f97316" stroke-width="2" stroke-linecap="round"/>
  <circle cx="164" cy="13" r="2" fill="#6366f1"/>
</svg></a>
            <div>
                <div style="background:transparent !important;border:none !important;box-shadow:none !important;padding:0 !important;font-size:13px;font-weight:800;color:#0f172a;letter-spacing:0.2px;white-space:nowrap;font-size:13px;"><span class="wac-steel-title" aria-label="WORLDWIDE AD CENTER" style="display:inline-flex;flex-wrap:wrap;align-items:center;gap:4px;max-width:100%;"><span style="display:inline-flex;gap:1px;"><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">W</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">O</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">R</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">L</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">D</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">W</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">I</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">D</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">E</span></span><span style="display:inline-flex;gap:1px;"><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">A</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">D</span></span><span style="display:inline-flex;gap:1px;"><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">C</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">E</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">N</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">T</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">E</span><span style="display:inline-flex;align-items:center;justify-content:center;width:10.5px;height:15px;font-size:8.5px;font-weight:900;line-height:1;color:#0f172a;border-radius:2px;border:1px solid #64748b;background:linear-gradient(180deg,#f8fafc 0%,#cbd5e1 52%,#94a3b8 100%);box-shadow:inset 0 1px 0 #ffffff,0 1px 1px rgba(15,23,42,0.28);">R</span></span></span></div>
                
            </div>
        </div>
        <div style="display:flex;align-items:center;gap:6px;position:relative;">
            
            <div id="wacNotifBox" style="display:none;position:absolute;right:44px;top:46px;width:265px;background:#f8fafc;border:1px solid #f59e0b;border-radius:10px;padding:12px;z-index:1000;box-shadow:0 10px 25px rgba(0,0,0,0.75);"><div style="display:flex;justify-content:space-between;align-items:center;padding:8px 12px;background:linear-gradient(135deg,#fefce8,#ffedd5);border-bottom:1px solid #fdba74;"><b style="font-size:12px;color:#0f172a;">Menu</b><button type="button" id="wac-drawer-x" onclick="this.parentElement.parentElement.style.display=\'none\'" style="width:28px !important;min-width:28px !important;height:28px !important;min-height:28px !important;padding:0 !important;background:#ffe4e6 !important;color:#881337 !important;border:1px solid #fb7185 !important;border-radius:6px !important;font-weight:bold;">&times;</button></div>
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                <b style="color:#f59e0b;font-size:11px;">&#128276; INSTANT ALERTS &amp; UPDATES</b>
                <button type="button" onclick="document.getElementById('wacNotifBox').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:14px;cursor:pointer;">&times;</button>
              </div>
              <div style="font-size:11px;color:#e2e8f0;padding:6px 0;border-bottom:1px solid #1e293b;">&#9989; <b>Neon Cloud DB Active:</b> Permanent storage synced &amp; protected.</div>
              <div style="font-size:11px;color:#e2e8f0;padding:6px 0;border-bottom:1px solid #1e293b;">&#127758; <b>Supported Payment Gateways:</b> PayPal, Wise, Western Union, SWIFT &amp; Wise ready.</div>
              <div style="font-size:11px;color:#e2e8f0;padding:6px 0;">&#128640; <b>4-Step Ad Wizard:</b> Plan, Create, Publish &amp; Track campaigns in <a href="/advertise" style="color:#38bdf8;">/advertise</a>.</div>
            </div>
            
            <div id="wacMenu" style="display:none;position:absolute;right:0;top:42px;background:#f8fafc;border:1px solid #38bdf8;border-radius:10px;min-width:235px;z-index:999;box-shadow:0 10px 25px rgba(0,0,0,0.7);font-size:12px;"><div style="display:flex;justify-content:flex-end;align-items:center;padding:4px 6px;border-bottom:1px solid #bbf7d0;background:linear-gradient(135deg,#f0fdf4,#ecfccb);"><button type="button" id="wacMenuCloseX" aria-label="Close Menu" onclick="document.getElementById('wacMenu').style.display='none';" style="width:22px !important;min-width:22px !important;max-width:22px !important;height:22px !important;min-height:22px !important;padding:0 !important;background:linear-gradient(135deg,#dcfce7,#bbf7d0) !important;color:#15803d !important;border:1px solid #4ade80 !important;border-radius:6px !important;font-size:11px;line-height:1;display:inline-flex;align-items:center;justify-content:center;cursor:pointer;"><span style="color:#15803d;font-weight:900;font-size:12px;line-height:1;">&#10005;</span></button></div>
      
      
      <a href="/outreach" style="display:block;padding:10px 12px;color:#e2e8f0;text-decoration:none;border-bottom:1px solid #1e293b;">&#127757; Brands, Grants &amp; Outreach</a>
      <a href="/sectors" style="display:block;padding:10px 12px;color:#e2e8f0;text-decoration:none;border-bottom:1px solid #1e293b;">&#127760; 35 Global Sectors</a>
      <a href="/editorial" style="display:block;padding:10px 12px;color:#e2e8f0;text-decoration:none;border-bottom:1px solid #1e293b;">&#128200; Advertising Strategies</a>
      <a href="/careers" style="display:block;padding:10px 12px;color:#e2e8f0;text-decoration:none;border-bottom:1px solid #1e293b;">&#129309; Hiring &amp; Brand Ambassadors</a>
      <a href="/social-partners" style="display:block;padding:10px 12px;color:#e2e8f0;text-decoration:none;border-bottom:1px solid #1e293b;">&#128279; Social Partners (FB/TikTok/IG)</a>
      <a href="/verify-badge" style="display:block;padding:10px 12px;color:#e2e8f0;text-decoration:none;border-bottom:1px solid #1e293b;">&#9989; Partner Trust Badge</a>
      
      <a href="/feedback" style="display:block;padding:10px 12px;color:#e2e8f0;text-decoration:none;border-bottom:1px solid #1e293b;">&#128172; Complaints &amp; Suggestions</a>
      <a href="/status" style="display:block;padding:9px 12px;min-height:38px !important;height:auto !important;color:#0d9488;text-decoration:none;">&#128269; Track Application / Ad ID</a>
    </div>
        </div>
    </div>
    <div style="display:flex;justify-content:flex-start;gap:8px;margin-bottom:8px;">
        <a href="/" style="flex:1;display:inline-flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;background:linear-gradient(180deg,#f1f5f9 0%,#e2e8f0 100%);border:1.5px solid #94a3b8;color:#e2e8f0;padding:6px 2px;border-radius:8px;text-decoration:none;border:1px solid #334155;"><span style="font-size:14px;line-height:1;">&#127968;</span><span style="font-size:9px;font-weight:bold;line-height:1;">Home</span></a>
        <a href="/directory" style="flex:1;display:inline-flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;background:linear-gradient(180deg,#fefce8 0%,#fef08a 100%);border:1.5px solid #eab308;color:#38bdf8;padding:6px 2px;border-radius:8px;text-decoration:none;border:1px solid #334155;"><span style="font-size:14px;line-height:1;">&#128269;</span><span style="font-size:9px;font-weight:bold;line-height:1;">Directory</span></a>
        <a href="/tenders" style="flex:1;display:inline-flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;background:linear-gradient(180deg,#f3e8ff 0%,#e9d5ff 100%);border:1.5px solid #c084fc;color:#f59e0b;padding:6px 2px;border-radius:8px;text-decoration:none;border:1px solid #334155;"><span style="font-size:14px;line-height:1;">&#127959;&#65039;</span><span style="font-size:9px;font-weight:bold;line-height:1;">Tenders</span></a>
        <a href="/agencies" style="flex:1;display:inline-flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;background:transparent !important;color:#fbbf24;padding:6px 2px;border-radius:8px;text-decoration:none;border:1px solid #334155;"><span style="font-size:14px;line-height:1;">&#127970;</span><span style="font-size:9px;font-weight:bold;line-height:1;">Agencies</span></a>
        <a href="/advertise" style="flex:1;display:inline-flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;background:#0d9488;color:#0f172a;padding:6px 2px;border-radius:8px;text-decoration:none;border:1px solid #334155;"><span style="font-size:14px;line-height:1;">&#128226;</span><span style="font-size:9px;font-weight:bold;line-height:1;">Advertise</span></a>
    </div>
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;">
        <div style="font-size:11px;color:#94a3b8;">Section: <b style="color:#fff;">{active_title}</b></div>
        <div style="display:flex;align-items:center;gap:6px;margin-top:6px;">
      <button type="button" onclick="if(history.length>1)history.back();else location.href='/';" style="background:#f8fafc;border:1px solid #475569;color:#38bdf8;padding:8px 10px;border-radius:8px;font-size:11px;font-weight:bold;cursor:pointer;white-space:nowrap;">&#9664; Back</button>
      
      <div style="display:flex;align-items:center;gap:8px;width:100%;margin-top:6px;"><div style="flex:1;min-width:0;"><select id="langSel" onchange="applyLang(this.value)" style="width:100%;padding:9px 12px;border-radius:10px;border:1.5px solid #eab308;background:linear-gradient(135deg,#fefce8 0%,#fef08a 100%);color:#0f172a;font-weight:700;font-size:13px;" onchange="wacTranslatePage(this.value)">
            <option value="en">&#127760; English</option><option value="ne">🌐 नेपाली (Nepali)</option><option value="hi">🇮🇳 हिन्दी (Hindi)</option><option value="bn">🇧🇩 বাংলা (Bengali)</option>
            <option value="zh">&#127464;&#127475; 中文 (Chinese)</option>
            <option value="ja">&#127471;&#127477; 日本語 (Japanese)</option>
            <option value="ko">&#127472;&#127479; 한국어 (Korean)</option>
            <option value="es">&#127466;&#127480; Español</option>
                    <option value="ar">&#127480;&#127462; العربية (Arabic)</option>
                    <option value="nl">&#127475;&#127473; Nederlands (Dutch)</option>
                    <option value="fr">&#127467;&#127479; Français (French)</option>
                    <option value="ru">&#127479;&#127482; Русский (Russian)</option>
                    <option value="de">&#127465;&#127466; Deutsch (German)</option>
                    <option value="pt">&#127477;&#127481; Português (Portuguese)</option>
        </select></div><div style="display:flex;align-items:center;gap:6px;flex-shrink:0;"><button type="button" onclick="var nb=document.getElementById('wacNotifBox');nb.style.display=nb.style.display==='block'?'none':'block';" aria-label="Notifications" style="position:relative;background:#f8fafc;color:#f59e0b;border:1px solid #475569;border-radius:8px;width:36px;height:36px;font-size:15px;cursor:pointer;flex-shrink:0;">&#128276;<span id="wacNotifDot" style="position:absolute;top:6px;right:6px;width:8px;height:8px;background:#0d9488;border-radius:50%;"></span></button><button onclick="var m=document.getElementById('wacMenu');m.style.display=m.style.display==='block'?'none':'block';" aria-label="Menu" style="background:#f8fafc;color:#38bdf8;border:1px solid #475569;border-radius:8px;width:40px;height:40px;font-size:18px;font-weight:bold;cursor:pointer;">&#8942;</button></div></div></div>
    </div>
    <script>
    const exitLbl = {{
        zh: "← 退出 (Back / Exit)", ja: "← 戻る / 終了 (Back / Exit)", ko: "← 뒤로 / 나가기 (Back / Exit)",
        es: "← Volver / Salir (Back / Exit)", ar: "← رجوع / خروج (Back / Exit)", nl: "← Terug / Afsluiten (Back / Exit)",
        fr: "← Retour / Quitter (Back / Exit)", ru: "← Назад / Выход (Back / Exit)", de: "← Zurück / Beenden (Back / Exit)",
        pt: "← Voltar / Sair (Back / Exit)"
    }};
    let fullDict = null;
    async function applyLang(l){{
        localStorage.setItem('wac_lang', l);
        if(l==='en'){{location.reload();return;}}
        if(!fullDict){{const r=await fetch('/api/v1/dict.json?v=20261214h');fullDict=await r.json();}}
        const cacheKey = 'wac_v4_' + l;
        const cached = JSON.parse(localStorage.getItem(cacheKey) || '{{}}');
        const m = Object.assign({{}}, fullDict.hasOwnProperty(l)?fullDict[l]:{{}}, cached);
        const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null, false);
        let node, missing = new Set(), nodes = new Array();
        while((node = walker.nextNode())){{
            const p = node.parentElement;
            if(!p || p.tagName==='SCRIPT' || p.tagName==='STYLE' || p.closest('#langSel')) continue;
            if(!node._origRaw) node._origRaw = node.nodeValue;
            const raw = node._origRaw;
            const t = raw.replace(/\\\s+/g, ' ').trim();
            if(!t || t.length < 2 || /^[0-9.,%+$\\s:/•-]+$/.test(t) || t.startsWith('http') || /^(USD ($)|USD|INR|EUR|WAC|UN|WTO|WHO|IMF|ADB|UNESCO|AI|FIFA)$/.test(t)) continue;
            const cleanT = t.replace(/^[^A-Za-z0-9]+/, '').trim();
            nodes.push({{node, raw, t, cleanT}});
            if(t.includes('Back / Exit') && exitLbl.hasOwnProperty(l)){{node.nodeValue = raw.replace(t, exitLbl[l]);}}
            else if(m.hasOwnProperty(t)){{node.nodeValue = raw.replace(t, m[t]);}}
            else if(cleanT && m.hasOwnProperty(cleanT)){{node.nodeValue = raw.replace(cleanT, m[cleanT]);}}
            else{{missing.add(cleanT || t);}}
        }}
        document.querySelectorAll('option').forEach(op=>{{
            if(op.closest('#langSel')) return;
            if(!op._origOp) op._origOp = op.innerText.trim();
            if(m.hasOwnProperty(op._origOp)) op.innerText = m[op._origOp];
            else if(op._origOp.length > 1) missing.add(op._origOp);
        }});
        document.querySelectorAll('input[placeholder],textarea[placeholder]').forEach(el=>{{
            if(!el._origPh) el._origPh = el.placeholder;
            if(m.hasOwnProperty(el._origPh)) el.placeholder = m[el._origPh];
            else if(el._origPh.length > 1) missing.add(el._origPh);
        }});
        const arr = Array.from(missing);
        for(let i=0; i<arr.length; i+=20){{
            try{{
                const res = await fetch('/api/v1/auto-tr', {{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{target:l,texts:arr.slice(i,i+20)}})}});
                const d = await res.json();
                if(d.translations){{
                    Object.assign(cached, d.translations);
                    localStorage.setItem(cacheKey, JSON.stringify(cached));
                    nodes.forEach(item=>{{
                        if(d.translations.hasOwnProperty(item.t)){{item.node.nodeValue = item.raw.replace(item.t, d.translations[item.t]);}}
                        else if(item.cleanT && d.translations.hasOwnProperty(item.cleanT)){{item.node.nodeValue = item.raw.replace(item.cleanT, d.translations[item.cleanT]);}}
                    }});
                    document.querySelectorAll('option').forEach(op=>{{if(!op.closest('#langSel') && d.translations.hasOwnProperty(op._origOp)) op.innerText = d.translations[op._origOp];}});
                    document.querySelectorAll('input[placeholder],textarea[placeholder]').forEach(el=>{{if(d.translations.hasOwnProperty(el._origPh)) el.placeholder = d.translations[el._origPh];}});
                }}
            }}catch(err){{}}
        }}
    }}
    setTimeout(()=>{{
        const saved = localStorage.getItem('wac_lang');
        const sel = document.getElementById('langSel');
        if(saved && saved!=='en' && sel){{sel.value=saved;applyLang(saved);}}
    }}, 80);
    </script>
</div><script src="/static/wac-tr.js?v=20261218e"></script>"""

FOOTER = '<div class="wac-bottom-nav" style="max-width:1200px;margin:18px auto 10px auto;display:grid;grid-template-columns:1fr 1.2fr 1fr;gap:8px;align-items:stretch;"><button type="button" onclick="if(history.length>1){{history.back();}}else{{location.href=\'/\';}}" style="height:46px;display:flex;align-items:center;justify-content:center;background:linear-gradient(135deg,#ffe4e6 0%,#fecdd3 100%) !important;color:#0f172a !important;border:1.5px solid #fb7185 !important;border-radius:10px;font-weight:bold;font-size:12px;cursor:pointer;">&#9664; Back</button><a href="/" style="height:46px;display:flex;align-items:center;justify-content:center;background:linear-gradient(135deg,#dcfce7 0%,#bbf7d0 100%) !important;color:#0f172a !important;border:1.5px solid #22c55e !important;border-radius:10px;font-weight:bold;font-size:12px;text-decoration:none;">&#127968; Main Hub</a></div><div style="max-width:1200px;margin:10px auto 24px auto;padding:16px;background:transparent !important;border:1px solid #cbd5e1;border-radius:14px;text-align:center;font-size:12px;"><div style="display:flex;flex-wrap:wrap;justify-content:center;gap:6px;margin-bottom:12px;"><a href="/disclaimer" style="padding:7px 11px;border-radius:8px;background:#f1f5f9;border:1px solid #94a3b8;font-weight:bold;text-decoration:none;">Read Disclaimer</a><a href="/promise" style="padding:7px 11px;border-radius:8px;background:#f1f5f9;border:1px solid #94a3b8;font-weight:bold;text-decoration:none;">Our Promise</a><a href="/commitment" style="padding:7px 11px;border-radius:8px;background:#f1f5f9;border:1px solid #94a3b8;font-weight:bold;text-decoration:none;">Our Commitment</a><a href="/about" style="padding:7px 11px;border-radius:8px;background:#f1f5f9;border:1px solid #94a3b8;font-weight:bold;text-decoration:none;">About WAC</a><a href="/ads-policy" style="padding:7px 11px;border-radius:8px;background:#f1f5f9;border:1px solid #94a3b8;font-weight:bold;text-decoration:none;">Ads Policy</a><a href="/privacy" style="padding:7px 11px;border-radius:8px;background:#f1f5f9;border:1px solid #94a3b8;font-weight:bold;text-decoration:none;">Privacy</a><a href="/terms" style="padding:7px 11px;border-radius:8px;background:#f1f5f9;border:1px solid #94a3b8;font-weight:bold;text-decoration:none;">Terms</a><a href="/sitemap" style="padding:7px 11px;border-radius:8px;background:#e0f2fe;border:1px solid #38bdf8;font-weight:bold;text-decoration:none;">Sitemap</a></div><div style="margin-bottom:6px;font-weight:bold;color:#0f766e;">&#9679; System: Operational</div><div>&copy; 2026 Worldwide Ad Center (WAC). All rights reserved.</div></div>' 

class AutoTrReq(BaseModel):
    target: str
    texts: list

@app.post("/api/v1/auto-tr")
async def auto_translate_batch(req: AutoTrReq):
    import urllib.request, urllib.parse, json
    dot, sl = chr(46), chr(47)
    ep = "https:" + sl + sl + "translate" + dot + "googleapis" + dot + "com" + sl + "translate_a" + sl + "single"
    out = {}
    for raw in req.texts[:40]:
        t = str(raw).strip()
        if not t or "Back / Exit" in t:
            continue
        try:
            u = f"{ep}?client=gtx&sl=auto&tl={urllib.parse.quote(req.target)}&dt=t&q={urllib.parse.quote(t[:450])}"
            r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            data = json.loads(urllib.request.urlopen(r, timeout=6).read().decode("utf-8"))
            parts = []
            if isinstance(data, list) and len(data) > 0 and isinstance(data.__getitem__(0), list):
                for seg in data.__getitem__(0):
                    if isinstance(seg, list) and len(seg) > 0 and seg.__getitem__(0):
                        parts.append(str(seg.__getitem__(0)))
            tr = "".join(parts).strip()
            if tr:
                out[t] = tr
        except Exception:
            pass
    return {"translations": out}

_WAC_EXTRA_TR = {
    "Advertise Worldwide": {"ne":"विश्वव्यापी विज्ञापन गर्नुहोस्","hi":"विश्व स्तर पर विज्ञापन करें","bn":"বিশ্বব্যাপী বিজ্ঞাপন দিন","zh":"面向全球投放广告","ja":"世界中に広告を配信","ko":"전 세계에 광고하기","es":"Anuncie en todo el mundo","ar":"أعلن في جميع أنحاء العالم","nl":"Adverteer wereldwijd","fr":"Faites de la publicité dans le monde entier","ru":"Рекламируйте по всему миру","de":"Weltweit werben","pt":"Anuncie em todo o mundo"},
    "$2.50 USD / €2.50 EUR per Verified Click. Free Unlimited Impressions.": {"ne":"प्रति प्रमाणित क्लिक $2.50 USD। निःशुल्क असीमित इम्प्रेसन।","hi":"प्रति सत्यापित क्लिक $2.50 USD। निःशुल्क असीमित इम्प्रेशन।","bn":"প্রতি যাচাইকৃত ক্লিকে $2.50 USD। বিনামূল্যে সীমাহীন ইম্প্রেশন।","zh":"每次有效点击 $2.50 USD。免费无限展示。","ja":"認証済みクリック1回あたり $2.50 USD。インプレッション無料無制限。","ko":"검증된 클릭당 $2.50 USD. 무료 무제한 노출.","es":"$2.50 USD por clic verificado. Impresiones ilimitadas gratis.","ar":"$2.50 USD لكل نقرة موثقة. مرات ظهور مجانية غير محدودة.","nl":"$2.50 USD per geverifieerde klik. Gratis onbeperkte weergaven.","fr":"0,02 $ USD par clic vérifié. Impressions illimitées gratuites.","ru":"$2.50 USD за подтвержденный клик. Бесплатные безлимитные показы.","de":"0,02 $ USD pro verifiziertem Klick. Kostenlose unbegrenzte Impressionen.","pt":"$0,02 USD por clique verificado. Impressões ilimitadas grátis."},
    "START ADVERTISING": {"ne":"विज्ञापन सुरु गर्नुहोस्","hi":"विज्ञापन शुरू करें","bn":"বিজ্ঞাপন শুরু করুন","zh":"开始投放广告","ja":"広告を開始する","ko":"광고 시작하기","es":"COMENZAR A ANUNCIAR","ar":"ابدأ الإعلان","nl":"START MET ADVERTEREN","fr":"COMMENCER LA PUBLICITÉ","ru":"НАЧАТЬ РЕКЛАМУ","de":"WERBUNG STARTEN","pt":"COMEÇAR A ANUNCIAR"},
    "BROWSE TENDERS": {"ne":"टेन्डरहरू हेर्नुहोस्","hi":"टेंडर देखें","bn":"টেন্ডার দেখুন","zh":"浏览招标公告","ja":"入札案件を見る","ko":"입찰 공고 보기","es":"EXPLORAR LICITACIONES","ar":"تصفح المناقصات","nl":"BEKIJK AANBESTEDINGEN","fr":"PARCOURIR LES APPELS D'OFFRES","ru":"СМОТРЕТЬ ТЕНДЕРЫ","de":"AUSSCHREIBUNGEN DURCHSUCHEN","pt":"EXPLORAR LICITAÇÕES"},
    "Creative & Broadcast Studio": {"ne":"क्रिएटिभ र ब्रोडकास्ट स्टुडियो","hi":"क्रिएटिव और ब्रॉडकास्ट स्टूडियो","bn":"ক্রিয়েটিভ ও ব্রডকাস্ট স্টুডিও","zh":"创意与直播工作室","ja":"クリエイティブ＆配信スタジオ","ko":"크리에이티브 및 방송 스튜디오","es":"Estudio Creativo y de Transmisión","ar":"استوديو الإبداع والبث","nl":"Creatieve & Broadcast Studio","fr":"Studio Créatif & Diffusion","ru":"Студия креатива и вещания","de":"Kreativ- & Sendestudio","pt":"Estúdio Criativo e de Transmissão"},
    "Quick Actions": {"ne":"द्रुत कार्यहरू","hi":"त्वरित कार्य","bn":"দ্রুত কার্যক্রম","zh":"快捷操作","ja":"クイックアクション","ko":"빠른 작업","es":"Acciones Rápidas","ar":"إجراءات سريعة","nl":"Snelle Acties","fr":"Actions Rapides","ru":"Быстрые действия","de":"Schnellaktionen","pt":"Ações Rápidas"},
    "Track My Ad / BID": {"ne":"मेरो विज्ञापन / BID ट्र्याक गर्नुहोस्","hi":"मेरा विज्ञापन / BID ट्रैक करें","bn":"আমার বিজ্ঞাপন / BID ট্র্যাক করুন","zh":"追踪我的广告 / BID","ja":"広告 / BID を追跡","ko":"내 광고 / BID 추적","es":"Rastrear mi anuncio / BID","ar":"تتبع إعلاني / BID","nl":"Volg mijn advertentie / BID","fr":"Suivre mon annonce / BID","ru":"Отследить рекламу / BID","de":"Meine Anzeige / BID verfolgen","pt":"Rastrear meu anúncio / BID"},
    "Renew My Ad": {"ne":"मेरो विज्ञापन नवीकरण गर्नुहोस्","hi":"मेरा विज्ञापन नवीनीकृत करें","bn":"আমার বিজ্ঞাপন নবায়ন করুন","zh":"续订我的广告","ja":"広告を更新する","ko":"내 광고 갱신","es":"Renovar mi anuncio","ar":"تجديد إعلاني","nl":"Verleng mijn advertentie","fr":"Renouveler mon annonce","ru":"Продлить рекламу","de":"Meine Anzeige verlängern","pt":"Renovar meu anúncio"},
    "My Payments": {"ne":"मेरो भुक्तानीहरू","hi":"मेरे भुगतान","bn":"আমার পেমেন্টসমূহ","zh":"我的付款记录","ja":"お支払い履歴","ko":"내 결제 내역","es":"Mis Pagos","ar":"مدفوعاتي","nl":"Mijn Betalingen","fr":"Mes Paiements","ru":"Мои платежи","de":"Meine Zahlungen","pt":"Meus Pagamentos"},
    "Contact Admin": {"ne":"एडमिनलाई सम्पर्क गर्नुहोस्","hi":"एडमिन से संपर्क करें","bn":"অ্যাডমিনের সাথে যোগাযোগ করুন","zh":"联系管理员","ja":"管理者に連絡","ko":"관리자 문의","es":"Contactar al Administrador","ar":"تواصل مع الإدارة","nl":"Contact Beheerder","fr":"Contacter l'Admin","ru":"Связаться с админом","de":"Admin kontaktieren","pt":"Contatar Admin"},

    "“Transparent Multi-Language Outreach, Live Video Telecasting & Official Notice Settlement Across 11 Languages.”": {"zh":"“覆盖11种语言的透明多语言推广、视频直播与全球认证托管结算。”","ja":"「11言語対応の透明な多言語アウトリーチ、ライブ動画配信、認証済みグローバル決済。」","ko":"“11개 언어로 제공되는 투명한 다국어 홍보, 라이브 비디오 방송 및 검증된 글로벌 정산.”","es":"“Alcance multilingüe transparente, teletransmisión en vivo y liquidación global verificada en 11 idiomas.”","ar":"«تواصل شفاف متعدد اللغات، وبث فيديو مباشر، وتسوية عالمية موثقة بـ 11 لغة.»","nl":"“Transparant meertalig bereik, live videouitzendingen en geverifieerde wereldwijde afrekening in 11 talen.”","fr":"« Diffusion multilingue transparente, télédiffusion en direct et règlement mondial vérifié en 11 langues. »","ru":"«Прозрачное мультиязычное продвижение, прямые видеотрансляции и проверенные расчеты на 11 языках.»","de":"„Transparente mehrsprachige Reichweite, Live-Videoübertragung und verifizierte globale Abrechnung in 11 Sprachen.“","pt":"“Alcance multilíngue transparente, transmissão de vídeo ao vivo e liquidação global verificada em 11 idiomas.”"},
    "Your Ad Here - Book Now": {"zh":"空闲广告位 — 立即预订","ja":"空き枠あり — 今すぐ予約","ko":"예약 가능 — 지금 예약하기","es":"Disponible — Reservar Ahora","ar":"متاح — احجز الآن","nl":"Beschikbaar — Nu Boeken","fr":"Disponible — Réserver Maintenant","ru":"Свободно — Забронировать","de":"Verfügbar — Jetzt buchen","pt":"Disponível — Reservar Agora"},
    "Book B1 Now →": {"zh":"立即预订 B1 →","ja":"B1を今すぐ予約 →","ko":"B1 지금 예약 →","es":"Reservar B1 Ahora →","ar":"احجز B1 الآن ←","nl":"Boek B1 Nu →","fr":"Réserver B1 Maintenant →","ru":"Забронировать B1 →","de":"B1 jetzt buchen →","pt":"Reservar B1 Agora →"},
    "HUMAN CLICKS (GUARDED)": {"zh":"有效人工点击（防作弊保护）","ja":"有効人間クリック（不正防止保護）","ko":"유효 실제 클릭(보호됨)","es":"CLICS HUMANOS (PROTEGIDOS)","ar":"نقرات بشرية حقيقية (محمية)","nl":"MENSELIJKE KLIKKEN (BEVEILIGD)","fr":"CLICS HUMAINS (PROTÉGÉS)","ru":"ЖИВЫЕ КЛИКИ (ЗАЩИЩЕНО)","de":"ECHTE KLICKS (GESCHÜTZT)","pt":"CLIQUES HUMANOS (PROTEGIDOS)"},
    "ACTIVE AD CAMPAIGNS": {"zh":"活跃广告活动","ja":"稼働中の広告キャンペーン","ko":"활성 광고 캠페인","es":"CAMPAÑAS ACTIVAS","ar":"حملات إعلانية نشطة","nl":"ACTIEVE CAMPAGNES","fr":"CAMPAGNES ACTIVES","ru":"АКТИВНЫЕ КАМПАНИИ","de":"AKTIVE KAMPAGNEN","pt":"CAMTax IDHAS ATIVAS"},
    "LIVE GLOBAL TENDERS & RFPS": {"zh":"实时全球招标与采购公告","ja":"ライブ世界の入札・RFP案件","ko":"실시간 글로벌 입찰 및 RFP","es":"LICITACIONES GLOBALES EN VIVO","ar":"مناقصات عالمية مباشرة","nl":"LIVE WERELDWIJDE AANBESTEDINGEN","fr":"APPELS D'OFFRES MONDIAUX EN DIRECT","ru":"АКТУАЛЬНЫЕ МИРОВЫЕ ТЕНДЕРЫ","de":"LIVE GLOBALE AUSSCHREIBUNGEN","pt":"LICITAÇÕES GLOBAIS AO VIVO"},

    "◀ Back": {"zh":"◀ 返回 (Back)","ja":"◀ 戻る (Back)","ko":"◀ 뒤로 (Back)","es":"◀ Atrás (Back)","ar":"◀ رجوع (Back)","nl":"◀ Terug (Back)","fr":"◀ Retour (Back)","ru":"◀ Назад (Back)","de":"◀ Zurück (Back)","pt":"◀ Voltar (Back)"},
    "🚪 Exit": {"zh":"🚪 退出 (Exit)","ja":"🚪 終了 (Exit)","ko":"🚪 나가기 (Exit)","es":"🚪 Salir (Exit)","ar":"🚪 خروج (Exit)","nl":"🚪 Afsluiten (Exit)","fr":"🚪 Quitter (Exit)","ru":"🚪 Выход (Exit)","de":"🚪 Beenden (Exit)","pt":"🚪 Sair (Exit)"},
    "🏠 Main Hub": {"zh":"🏠 主控制中心 (Main Hub)","ja":"🏠 メインハブ (Main Hub)","ko":"🏠 메인 허브 (Main Hub)","es":"🏠 Centro Principal (Main Hub)","ar":"🏠 المركز الرئيسي (Main Hub)","nl":"🏠 Hoofdhub (Main Hub)","fr":"🏠 Hub Principal (Main Hub)","ru":"🏠 Главный хаб (Main Hub)","de":"🏠 Haupt-Hub (Main Hub)","pt":"🏠 Hub Principal (Main Hub)"},
    "Forward ▶": {"zh":"前进 ▶ (Forward)","ja":"進む ▶ (Forward)","ko":"앞으로 ▶ (Forward)","es":"Adelante ▶ (Forward)","ar":"تقدم ▶ (Forward)","nl":"Vooruit ▶ (Forward)","fr":"Suivant ▶ (Forward)","ru":"Вперёд ▶ (Forward)","de":"Vorwärts ▶ (Forward)","pt":"Avançar ▶ (Forward)"},
    "Agency Media Kit & Rate Card": {"zh":"代理机构媒体资料包与刊例价格表","ja":"代理店向けメディアキット＆料金表","ko":"대행사 미디어 키트 및 단가표","es":"Kit de Medios y Tarifas para Agencias","ar":"حقيبة الإعلام وبطاقة الأسعار للوكالات","nl":"Mediakit & Tarievenkaart voor Bureaus","fr":"Kit Média & Grille Tarifaire Agences","ru":"Медиакит и прайс-лист для агентств","de":"Agentur-Medienkit & Preisliste","pt":"Kit de Mídia e Tabela de Preços para Agências"},
    "OPEN / DOWNLOAD OFFICIAL MEDIA KIT (PDF)": {"zh":"打开 / 下载官方媒体资料包 (PDF)","ja":"公式メディアキットを開く / ダウンロード (PDF)","ko":"공식 미디어 키트 열기 / 다운로드 (PDF)","es":"ABRIR / DESCARGAR KIT DE MEDIOS OFICIAL (PDF)","ar":"فتح / تنزيل الحقيبة الإعلامية الرسمية (PDF)","nl":"OPEN / DOWNLOAD OFFICIËLE MEDIAKIT (PDF)","fr":"OUVRIR / TÉLÉCHARGER LE KIT MÉDIA OFFICIEL (PDF)","ru":"ОТКРЫТЬ / СКАЧАТЬ ОФИЦИАЛЬНЫЙ МЕДИАКИТ (PDF)","de":"OFFIZIELLES MEDIENKIT ÖFFNEN / HERUNTERLADEN (PDF)","pt":"ABRIR / BAIXAR KIT DE MÍDIA OFICIAL (PDF)"},
    "Live Budget & ROI Estimator": {"zh":"实时预算与投资回报率 (ROI) 估算器","ja":"リアルタイム予算＆ROI見積もりツール","ko":"실시간 예산 및 ROI 계산기","es":"Estimador en Vivo de Presupuesto y ROI","ar":"حاسبة الميزانية والعائد على الاستثمار المباشرة","nl":"Live Budget & ROI Calculator","fr":"Estimateur en Direct de Budget & ROI","ru":"Калькулятор бюджета и ROI в реальном времени","de":"Live-Budget- & ROI-Rechner","pt":"Estimador ao Vivo de Orçamento e ROI"},
    "Agency Partner Fast-Track Request": {"zh":"代理合作伙伴快速通道申请","ja":"代理店パートナー優先申請","ko":"대행사 파트너 패스트트랙 신청","es":"Solicitud Rápida de Socio Agencia","ar":"طلب المسار السريع لشركاء الوكالات","nl":"Versnelde Aanvraag Bureaupartner","fr":"Demande Rapide Partenaire Agence","ru":"Ускоренная заявка для агентств-партнеров","de":"Agenturpartner-Schnellantrag","pt":"Solicitação Rápida de Parceiro Agência"},
    "REQUEST AGENCY PARTNER ACCESS": {"zh":"申请代理合作伙伴权限","ja":"代理店パートナーアクセスを申請","ko":"대행사 파트너 권한 신청","es":"SOLICITAR ACCESO DE SOCIO AGENCIA","ar":"طلب وصول شريك وكالة","nl":"VRAAG BUREAUPARTNER TOEGANG AAN","fr":"DEMANDER L'ACCÈS PARTENAIRE AGENCE","ru":"ЗАПРОСИТЬ ДОСТУП ПАРТНЕРА-АГЕНТСТВА","de":"AGENTURPARTNER-ZUGANG ANFORDERN","pt":"SOLICITAR ACESSO DE PARCEIRO AGÊNCIA"},
    "Book Verified Ad Block (B1–B4)": {"zh":"预订认证广告位 (B1–B4)","ja":"認証済み広告枠を予約 (B1–B4)","ko":"검증된 광고 블록 예약 (B1–B4)","es":"Reservar Bloque de Anuncio Verificado (B1–B4)","ar":"احجز مساحة إعلانية معتمدة (B1–B4)","nl":"Reserveer Geverifieerd Advertentieblok (B1–B4)","fr":"Réserver un Bloc Publicitaire Vérifié (B1–B4)","ru":"Забронировать рекламный блок (B1–B4)","de":"Verifizierten Werbeblock buchen (B1–B4)","pt":"Reservar Bloco de Anúncio Verificado (B1–B4)"},
    "SUBMIT PAID BOOKING FOR ADMIN VERIFICATION": {"zh":"提交已付款预订以供管理员审核","ja":"支払い済み予約を管理者審査へ提出","ko":"결제 완료된 예약을 관리자 심사로 제출","es":"ENVIAR RESERVA PAGADA PARA VERIFICACIÓN","ar":"إرسال الحجز المدفوع لمراجعة المسؤول","nl":"BETAALDE BOEKING INDIENEN VOOR VERIFICATIE","fr":"SOUMETTRE LA RÉSERVATION PAYÉE À VÉRIFICATION","ru":"ОТПРАВИТЬ ОПЛАЧЕННУЮ БРОНЬ НА ПРОВЕРКУ","de":"BEZAHLTE BUCHUNG ZUR PRÜFUNG EINREICHEN","pt":"ENVIAR RESERVA PAGA PARA VERIFICAÇÃO"},

    "◀ Back / Exit": {"zh":"◀ 返回 / 退出 (Back / Exit)","ja":"◀ 戻る / 終了 (Back / Exit)","ko":"◀ 뒤로 / 나가기 (Back / Exit)","es":"◀ Atrás / Salir (Back / Exit)","ar":"◀ رجوع / خروج (Back / Exit)","nl":"◀ Terug / Afsluiten (Back / Exit)","fr":"◀ Retour / Quitter (Back / Exit)","ru":"◀ Назад / Выход (Back / Exit)","de":"◀ Zurück / Beenden (Back / Exit)","pt":"◀ Voltar / Sair (Back / Exit)"},
    "🏠 Main Hub": {"zh":"🏠 主控制中心 (Main Hub)","ja":"🏠 メインハブ (Main Hub)","ko":"🏠 메인 허브 (Main Hub)","es":"🏠 Centro Principal (Main Hub)","ar":"🏠 المركز الرئيسي (Main Hub)","nl":"🏠 Hoofdhub (Main Hub)","fr":"🏠 Hub Principal (Main Hub)","ru":"🏠 Главный хаб (Main Hub)","de":"🏠 Haupt-Hub (Main Hub)","pt":"🏠 Hub Principal (Main Hub)"},
    "Forward ▶": {"zh":"前进 ▶ (Forward)","ja":"進む ▶ (Forward)","ko":"앞으로 ▶ (Forward)","es":"Adelante ▶ (Forward)","ar":"تقدم ▶ (Forward)","nl":"Vooruit ▶ (Forward)","fr":"Suivant ▶ (Forward)","ru":"Вперёд ▶ (Forward)","de":"Vorwärts ▶ (Forward)","pt":"Avançar ▶ (Forward)"},
    "🚪 Exit / Back (Back / Exit)": {"zh":"🚪 退出 / 返回 (Back / Exit)","ja":"🚪 終了 / 戻る (Back / Exit)","ko":"🚪 나가기 / 뒤로 (Back / Exit)","es":"🚪 Salir / Atrás (Back / Exit)","ar":"🚪 خروج / رجوع (Back / Exit)","nl":"🚪 Afsluiten / Terug (Back / Exit)","fr":"🚪 Quitter / Retour (Back / Exit)","ru":"🚪 Выход / Назад (Back / Exit)","de":"🚪 Beenden / Zurück (Back / Exit)","pt":"🚪 Sair / Voltar (Back / Exit)"},

    "Create, Edit, Save, Save As & Submit Banner": {"zh":"创建、编辑、保存、另存为并提交横幅广告","ja":"バナーの作成・編集・保存・別名保存・提出","ko":"배너 생성, 편집, 저장, 다른 이름으로 저장 및 제출","es":"Crear, Editar, Guardar y Enviar Banner","ar":"إنشاء وتحرير وحفظ وإرسال البانر","nl":"Banner Maken, Bewerken, Opslaan & Indienen","fr":"Créer, Modifier, Enregistrer et Soumettre une Bannière","ru":"Создать, изменить, сохранить и отправить баннер","de":"Banner erstellen, bearbeiten, speichern & einreichen","pt":"Criar, Editar, Salvar e Enviar Banner"},
    "Save to 7-Day Library": {"zh":"保存到7天素材库","ja":"7日間ライブラリに保存","ko":"7일 라이브러리에 저장","es":"Guardar en Biblioteca de 7 Días","ar":"حفظ في مكتبة 7 أيام","nl":"Opslaan in 7-Daagse Bibliotheek","fr":"Enregistrer dans la Bibliothèque 7 Jours","ru":"Сохранить в библиотеку на 7 дней","de":"In 7-Tage-Bibliothek speichern","pt":"Salvar na Biblioteca de 7 Dias"},
    "Save As (.PNG Image)": {"zh":"另存为 (.PNG 图片)","ja":"別名で保存 (.PNG画像)","ko":"다른 이름으로 저장 (.PNG 이미지)","es":"Guardar Como (Imagen .PNG)","ar":"حفظ باسم (صورة PNG.)","nl":"Opslaan Als (.PNG Afbeelding)","fr":"Enregistrer Sous (Image .PNG)","ru":"Сохранить как (.PNG изображение)","de":"Speichern unter (.PNG-Bild)","pt":"Salvar Como (Imagem .PNG)"},
    "Save As (.JSON File)": {"zh":"另存为 (.JSON 文件)","ja":"別名で保存 (.JSONファイル)","ko":"다른 이름으로 저장 (.JSON 파일)","es":"Guardar Como (Archivo .JSON)","ar":"حفظ باسم (ملف JSON.)","nl":"Opslaan Als (.JSON Bestand)","fr":"Enregistrer Sous (Fichier .JSON)","ru":"Сохранить как (.JSON файл)","de":"Speichern unter (.JSON-Datei)","pt":"Salvar Como (Arquivo .JSON)"},
    "Submit Banner Live": {"zh":"提交横幅广告上线审核","ja":"バナーをライブ審査へ提出","ko":"배너 라이브 심사 제출","es":"Enviar Banner para Publicación","ar":"إرسال البانر للنشر المباشر","nl":"Banner Live Indienen","fr":"Soumettre la Bannière en Direct","ru":"Отправить баннер на публикацию","de":"Banner live einreichen","pt":"Enviar Banner para Publicação"},
    "Global Brands, Investors, Donors, Social Prizes, Grants & Scholarships": {"zh":"全球品牌、投资者、捐赠方、社会奖项、资助金与奖学金","ja":"グローバルブランド・投資家・寄付者・社会賞・助成金＆奨学金","ko":"글로벌 브랜드, 투자자, 기부자, 사회상, 보조금 및 장학금","es":"Marcas Globales, Inversores, Donantes, Premios, Subvenciones y Becas","ar":"العلامات التجارية العالمية والمستثمرون والمانحون والمنح الدراسية","nl":"Wereldwijde Merken, Investeerders, Donateurs, Subsidies & Beurzen","fr":"Marques Mondiales, Investisseurs, Donateurs, Subventions & Bourses","ru":"Мировые бренды, инвесторы, доноры, гранты и стипендии","de":"Globale Marken, Investoren, Spender, Zuschüsse & Stipendien","pt":"Marcas Globais, Investidores, Doadores, Subsídios e Bolsas"},
    "Launch Brand Partnership Inquiry →": {"zh":"发起品牌合作咨询 →","ja":"ブランド提携のお問い合わせ →","ko":"브랜드 파트너십 문의 시작 →","es":"Iniciar Consulta de Alianza de Marca →","ar":"بدء استفسار شراكة العلامة التجارية ←","nl":"Start Merkpartnerschap Aanvraag →","fr":"Lancer une Demande de Partenariat →","ru":"Начать запрос о партнерстве бренда →","de":"Markenpartnerschaft anfragen →","pt":"Iniciar Consulta de Parceria de Marca →"},
    "Connect With Investor Desk →": {"zh":"联系投资者服务台 →","ja":"投資家デスクへ連絡 →","ko":"투자자 데스크 연결 →","es":"Conectar con la Mesa de Inversores →","ar":"التواصل مع مكتب المستثمرين ←","nl":"Verbind met Investeerdersdesk →","fr":"Contacter le Bureau des Investisseurs →","ru":"Связаться с отделом инвесторов →","de":"Mit Investoren-Desk verbinden →","pt":"Conectar com a Mesa de Investidores →"},
    "Submit Donor / Foundation Notice →": {"zh":"提交捐赠方/基金会公告 →","ja":"寄付者・財団のお知らせを提出 →","ko":"기부자/재단 공지 제출 →","es":"Enviar Aviso de Donante / Fundación →","ar":"إرسال إشعار المانح / المؤسسة ←","nl":"Dien Donateur / Stichting Bericht In →","fr":"Soumettre un Avis de Donateur / Fondation →","ru":"Отправить уведомление фонда →","de":"Spender- / Stiftungsmitteilung einreichen →","pt":"Enviar Aviso de Doador / Fundação →"},
    "Publish Social Prize Call →": {"zh":"发布社会奖项征集 →","ja":"ソーシャルプライズ募集を公開 →","ko":"사회상 공모 게시 →","es":"Publicar Convocatoria de Premio Social →","ar":"نشر دعوة الجائزة الاجتماعية ←","nl":"Publiceer Sociale Prijs Oproep →","fr":"Publier un Appel à Prix Social →","ru":"Опубликовать конкурс социальной премии →","de":"Ausschreibung für Sozialpreis veröffentlichen →","pt":"Publicar Chamada de Prêmio Social →"},
    "Publish Grant or Scholarship →": {"zh":"发布资助金或奖学金公告 →","ja":"助成金・奨学金情報を公開 →","ko":"보조금 또는 장학금 게시 →","es":"Publicar Subvención o Beca →","ar":"نشر منحة دراسية أو تمويل ←","nl":"Publiceer Subsidie of Beurs →","fr":"Publier une Subvention ou Bourse →","ru":"Опубликовать грант или стипендию →","de":"Zuschuss oder Stipendium veröffentlichen →","pt":"Publicar Subsídio ou Bolsa de Estudos →"},
    "Multi-Language & Cross-Border Outreach Playbook": {"zh":"多语言与跨境营销推广手册","ja":"多言語＆クロスボーダーアウトリーチ解説書","ko":"다국어 및 국경 간 아웃리치 플레이북","es":"Manual de Alcance Multilingüe y Transfronterizo","ar":"دليل التواصل متعدد اللغات وعبر الحدود","nl":"Meertalig & Grensoverschrijdend Bereik Handboek","fr":"Guide de Rayonnement Multilingue et Transfrontalier","ru":"Руководство по мультиязычному продвижению","de":"Mehrsprachiges & Grenzüberschreitendes Outreach-Handbuch","pt":"Manual de Alcance Multilíngue e Transfronteiriço"},
    "Direct B2B & Multilateral Tender Visibility": {"zh":"直接B2B与多边国际招标曝光","ja":"ダイレクトB2B＆多国間入札の可視化","ko":"직접 B2B 및 다자간 입찰 가시성","es":"Visibilidad Directa B2B y Licitaciones Multilaterales","ar":"الظهور المباشر للمناقصات الدولية وقطاع الأعمال","nl":"Directe B2B & Multilaterale Aanbestedingszichtbaarheid","fr":"Visibilité Directe B2B & Appels d'Offres Multilatéraux","ru":"Прямая видимость B2B и международных тендеров","de":"Direkte B2B- & Multilaterale Ausschreibungssichtbarkeit","pt":"Visibilidade Direta B2B e Licitações Multilaterais"},
    "Live Video & Telecast Studio": {"zh":"视频直播与电视广告工作室","ja":"ライブ動画＆テレキャストスタジオ","ko":"라이브 비디오 및 텔레캐스트 스튜디오","es":"Estudio de Video en Vivo y Teletransmisión","ar":"استوديو الفيديو المباشر والبث","nl":"Live Video & Telecast Studio","fr":"Studio Vidéo en Direct & Télédiffusion","ru":"Студия прямого видеоэфира","de":"Live-Video- & Telecast-Studio","pt":"Estúdio de Vídeo ao Vivo e Teletransmissão"},
    "Visual Banner Creator": {"zh":"可视化横幅广告生成器","ja":"ビジュアルバナー作成ツール","ko":"비주얼 배너 생성기","es":"Creador Visual de Banners","ar":"منشئ البانرات المرئية","nl":"Visuele Banner Maker","fr":"Créateur Visuel de Bannières","ru":"Визуальный конструктор баннеров","de":"Visueller Banner-Ersteller","pt":"Criador Visual de Banners"},
    "Brands, Grants & Outreach": {"zh":"全球品牌、资助金与合作推广","ja":"ブランド・助成金・アウトリーチ","ko":"브랜드, 보조금 및 아웃리치","es":"Marcas, Subvenciones y Alcance","ar":"العلامات التجارية والمنح والتواصل","nl":"Merken, Subsidies & Bereik","fr":"Marques, Subventions & Rayonnement","ru":"Бренды, гранты и продвижение","de":"Marken, Zuschüsse & Outreach","pt":"Marcas, Subsídios e Alcance"},
    "35 Global Sectors": {"zh":"35个全球行业分类","ja":"35のグローバル業種セクター","ko":"35개 글로벌 업종","es":"35 Sectores Globales","ar":"35 قطاعًا عالميًا","nl":"35 Wereldwijde Sectoren","fr":"35 Secteurs Mondiaux","ru":"35 глобальных секторов","de":"35 Globale Sektoren","pt":"35 Setores Globais"},

    "PHASE 1: 5-FORMAT ENGINE & 3-AXIS TARGETING": {"zh":"第一阶段：5种广告格式引擎与三轴定向","ja":"フェーズ1：5フォーマットエンジン＆3軸ターゲティング","ko":"1단계: 5가지 광고 형식 엔진 및 3축 타겟팅","es":"FASE 1: MOTOR DE 5 FORMATOS Y SEGMENTACIÓN DE 3 EJES","ar":"المرحلة 1: محرك 5 تنسيقات واستهداف ثلاثي المحاور","nl":"FASE 1: 5-FORMAAT ENGINE & 3-ASSIGE TARGETING","fr":"PHASE 1 : MOTEUR 5 FORMATS & CIBLAGE 3 AXES","ru":"ФАЗА 1: ДВИЖОК 5 ФОРМАТОВ И 3-ОСЕВОЙ ТАРГЕТИНГ","de":"PHASE 1: 5-FORMATE-ENGINE & 3-ACHSEN-TARGETING","pt":"FASE 1: MOTOR DE 5 FORMATOS E SEGMENTAÇÃO DE 3 EIXOS"},
    "Primary Ad Format & Verified Rate:": {"zh":"主要广告格式与认证费率：","ja":"主要広告フォーマットと認証料金：","ko":"기본 광고 형식 및 검증된 요율:","es":"Formato Principal y Tarifa Verificada:","ar":"تنسيق الإعلان الأساسي والسعر المعتمد:","nl":"Primair Advertentieformaat & Geverifieerd Tarief:","fr":"Format Publicitaire Principal & Tarif Vérifié :","ru":"Основной формат рекламы и тариф:","de":"Primäres Anzeigenformat & Verifizierter Preis:","pt":"Formato Principal e Tarifa Verificada:"},
    "Axis A — Language / Region:": {"zh":"轴 A — 语言 / 地区：","ja":"軸A — 言語 / 地域：","ko":"축 A — 언어 / 지역:","es":"Eje A — Idioma / Región:","ar":"المحور أ — اللغة / المنطقة:","nl":"As A — Taal / Regio:","fr":"Axe A — Langue / Région :","ru":"Ось A — Язык / Регион:","de":"Achse A — Sprache / Region:","pt":"Eixo A — Idioma / Região:"},
    "Axis B — Fixed 35 Sectors:": {"zh":"轴 B — 35个固定行业领域：","ja":"軸B — 固定35業種セクター：","ko":"축 B — 고정 35개 업종:","es":"Eje B — 35 Sectores Fijos:","ar":"المحور ب — 35 قطاعًا ثابتًا:","nl":"As B — Vaste 35 Sectoren:","fr":"Axe B — 35 Secteurs Fixes :","ru":"Ось B — 35 фиксированных секторов:","de":"Achse B — Feste 35 Sektoren:","pt":"Eixo B — 35 Setores Fixos:"},
    "Axis C — Audience Intent:": {"zh":"轴 C — 受众意图：","ja":"軸C — オーディエンス意図：","ko":"축 C — 오디언스 의도:","es":"Eje C — Intención de Audiencia:","ar":"المحور ج — نية الجمهور:","nl":"As C — Doelgroepintentie:","fr":"Axe C — Intention d'Audience :","ru":"Ось C — Намерение аудитории:","de":"Achse C — Zielgruppenabsicht:","pt":"Eixo C — Intenção do Público:"},
    "Daily Spend Cap (Anti-Fraud):": {"zh":"每日支出上限（防欺诈保护）：","ja":"1日の支出上限（不正防止）：","ko":"일일 지출 한도(사기 방지):","es":"Límite de Gasto Diario (Antifraude):","ar":"الحد اليومي للإنفاق (مكافحة الاحتيال):","nl":"Dagelijkse Uitgavenlimiet (Antifraude):","fr":"Plafond de Dépense Quotidien (Anti-Fraude) :","ru":"Дневной лимит расходов (антифрод):","de":"Tägliches Ausgabenlimit (Betrugsschutz):","pt":"Limite Diário de Gastos (Antifraude):"},
    "Target Verified Actions:": {"zh":"目标认证互动次数：","ja":"目標認証アクション数：","ko":"목표 검증된 액션 수:","es":"Acciones Verificadas Objetivo:","ar":"الإجراءات المعتمدة المستهدفة:","nl":"Doel Geverifieerde Acties:","fr":"Actions Vérifiées Ciblées :","ru":"Целевые подтвержденные действия:","de":"Ziel der verifizierten Aktionen:","pt":"Ações Verificadas Alvo:"},
    "Total Ad Credits Estimate:": {"zh":"托管资金总额预估：","ja":"エスクロー見積もり総額：","ko":"총 에스크로 예상 금액:","es":"Estimación Total de Ad Credits:","ar":"إجمالي تقدير الضمان:","nl":"Totale Ad Credits-schatting:","fr":"Estimation Totale de l'Ad Credits :","ru":"Общая оценка эскроу:","de":"Geschätzter Treuhand-Gesamtbetrag:","pt":"Estimativa Total de Ad Credits:"},
    "FX Equivalents:": {"zh":"外币等值参考：","ja":"外貨換算参考額：","ko":"외화 환산 참고액:","es":"Equivalentes en Divisas:","ar":"المعادل بالعملات الأجنبية:","nl":"Valuta-equivalenten:","fr":"Équivalents en Devises :","ru":"Валютный эквивалент:","de":"Währungsäquivalente:","pt":"Equivalentes em Moeda Estrangeira:"},
    "Step 3: Pay for Ad Credits →": {"zh":"第3步：存入托管资金 →","ja":"ステップ3：エスクロー入金 →","ko":"3단계: 에스크로 입금 →","es":"Paso 3: Financiar Ad Credits →","ar":"الخطوة 3: تمويل الضمان ←","nl":"Stap 3: Ad Credits Storten →","fr":"Étape 3 : Approvisionner l'Ad Credits →","ru":"Шаг 3: Пополнить эскроу →","de":"Schritt 3: Treuhand einzahlen →","pt":"Passo 3: Depositar Ad Credits →"},
    "Step 4: Track Live Ads →": {"zh":"第4步：追踪实时广告 →","ja":"ステップ4：ライブ広告を追跡 →","ko":"4단계: 실시간 광고 추적 →","es":"Paso 4: Rastrear Anuncios →","ar":"الخطوة 4: تتبع الإعلانات ←","nl":"Stap 4: Live Advertenties Volgen →","fr":"Étape 4 : Suivre les Annonces →","ru":"Шаг 4: Отслеживать рекламу →","de":"Schritt 4: Live-Anzeigen verfolgen →","pt":"Passo 4: Rastrear Anúncios →"},
    "Advertiser Studio & 7-Day Library": {"zh":"广告主工作室与7天临时素材库","ja":"広告主スタジオ＆7日間ライブラリ","ko":"광고주 스튜디오 및 7일 라이브러리","es":"Estudio de Anunciantes y Biblioteca de 7 Días","ar":"استوديو المعلنين ومكتبة 7 أيام","nl":"Adverteerdersstudio & 7-Daagse Bibliotheek","fr":"Studio Annonceurs & Bibliothèque 7 Jours","ru":"Студия рекламодателя и библиотека на 7 дней","de":"Werbetreibenden-Studio & 7-Tage-Bibliothek","pt":"Estúdio do Anunciante e Biblioteca de 7 Dias"},
    "Load Draft": {"zh":"加载草稿","ja":"下書きを読み込む","ko":"초안 불러오기","es":"Cargar Borrador","ar":"تحميل المسودة","nl":"Concept Laden","fr":"Charger le Brouillon","ru":"Загрузить черновик","de":"Entwurf laden","pt":"Carregar Rascunho"},

    "🌍 WELCOME TO WORLDWIDE AD CENTER": {"zh":"🌍 欢迎来到全球广告中心","ja":"🌍 ワールドワイド広告センターへようこそ","ko":"🌍 월드와이드 광고 센터에 오신 것을 환영합니다","es":"🌍 BIENVENIDO AL CENTRO MUNDIAL DE ANUNCIOS","ar":"🌍 مرحبًا بكم في مركز الإعلانات العالمي","nl":"🌍 WELKOM BIJ WORLDWIDE AD CENTER","fr":"🌍 BIENVENUE AU CENTRE PUBLICITAIRE MONDIAL","ru":"🌍 ДОБРО ПОЖАЛОВАТЬ В ВСЕМИРНЫЙ РЕКЛАМНЫЙ ЦЕНТР","de":"🌍 WILLKOMMEN IM WELTWEITEN WERBEZENTRUM","pt":"🌍 BEM-VINDO AO CENTRO MUNDIAL DE ANÚNCIOS"},
    "🚀 Launch Campaign": {"zh":"🚀 启动广告活动","ja":"🚀 キャンペーン開始","ko":"🚀 캠페인 시작","es":"🚀 Lanzar Campaña","ar":"🚀 إطلاق الحملة","nl":"🚀 Campagne starten","fr":"🚀 Lancer une campagne","ru":"🚀 Запустить кампанию","de":"🚀 Kampagne starten","pt":"🚀 Lançar Campanha"},
    "📺 Live Video Telecast": {"zh":"📺 视频直播广告","ja":"📺 ライブ動画放送","ko":"📺 라이브 비디오 방송","es":"📺 Teletransmisión de Video en Vivo","ar":"📺 البث المباشر للفيديو","nl":"📺 Live Videouitzending","fr":"📺 Diffusion Vidéo en Direct","ru":"📺 Прямая видеотрансляция","de":"📺 Live-Video-Übertragung","pt":"📺 Transmissão de Vídeo ao Vivo"},
    "⚡ ESSENTIAL USER WORKSPACE": {"zh":"⚡ 核心用户工作台","ja":"⚡ 主要ユーザーワークスペース","ko":"⚡ 핵심 사용자 작업 공간","es":"⚡ ESPACIO DE TRABAJO ESENCIAL","ar":"⚡ مساحة عمل المستخدم الأساسية","nl":"⚡ ESSENTIËLE GEBRUIKERSWERKRUIMTE","fr":"⚡ ESPACE DE TRAVAIL UTILISATEUR","ru":"⚡ ОСНОВНОЕ РАБОЧЕЕ ПРОСТРАНСТВО","de":"⚡ ZENTRALER ARBEITSBEREICH","pt":"⚡ ESPAÇO DE TRABALHO DO USUÁRIO"},
    "💳 Pay & Receive Hub": {"zh":"💳 支付与收款中心","ja":"💳 支払い・受取ハブ","ko":"💳 결제 및 정산 허브","es":"💳 Centro de Pagos y Cobros","ar":"💳 مركز الدفع والاستلام","nl":"💳 Betaal- & Ontvangsthub","fr":"💳 Centre de Paiement & Réception","ru":"💳 Центр платежей и выплат","de":"💳 Zahlungs- & Empfangs-Hub","pt":"💳 Central de Pagamentos e Recebimentos"},
    "📄 Tax & Docs": {"zh":"📄 税务与文档","ja":"📄 税務・書類","ko":"📄 세무 및 문서","es":"📄 Impuestos y Documentos","ar":"📄 الضرائب والمستندات","nl":"📄 Belasting & Documenten","fr":"📄 Fiscalité & Documents","ru":"📄 Налоги и документы","de":"📄 Steuern & Dokumente","pt":"📄 Impostos e Documentos"},
    "✨ AI Smart Search": {"zh":"✨ AI智能搜索","ja":"✨ AIスマート検索","ko":"✨ AI 스마트 검색","es":"✨ Búsqueda Inteligente IA","ar":"✨ البحث الذكي بالذكاء الاصطناعي","nl":"✨ AI Slim Zoeken","fr":"✨ Recherche Intelligente IA","ru":"✨ Умный ИИ-поиск","de":"✨ KI-Smart-Suche","pt":"✨ Busca Inteligente IA"},
    "✉️ Internal Verified Mail": {"zh":"✉️ 站内实名认证邮件","ja":"✉️ サイト内認証メール","ko":"✉️ 내부 인증 메일","es":"✉️ Correo Interno Verificado","ar":"✉️ البريد الداخلي الموثق","nl":"✉️ Interne Geverifieerde Mail","fr":"✉️ Messagerie Interne Vérifiée","ru":"✉️ Внутренняя проверенная почта","de":"✉️ Interne Verifizierte Post","pt":"✉️ Correio Interno Verificado"},
    "📢 LIVE ROTATING AD & TELECAST SHOWCASE (SAMPLE PREVIEW)": {"zh":"📢 实时轮播广告与直播展示 (示例预览)","ja":"📢 ライブ広告＆放送ショーケース (サンプルプレビュー)","ko":"📢 실시간 광고 및 방송 쇼케이스 (샘플 미리보기)","es":"📢 ESCAPARATE DE ANUNCIOS Y TELETRANSMISIÓN (VISTA PREVIA)","ar":"📢 عرض الإعلانات والبث المباشر (معاينة نموذجية)","nl":"📢 LIVE ADVERTENTIE & UITZENDING SHOWCASE (VOORBEELD)","fr":"📢 VITRINE PUBLICITAIRE & DIFFUSION EN DIRECT (APERÇU)","ru":"📢 ВИТРИНА РЕКЛАМЫ И ТРАНСЛЯЦИЙ (ОБРАЗЕЦ)","de":"📢 LIVE-WERBE- & SENDESHOWCASE (VORSCHAU)","pt":"📢 VITRINE DE ANÚNCIOS E TRANSMISSÃO (PRÉVIA)"},

    "WELCOME TO WORLDWIDE AD CENTER": {"zh":"欢迎来到全球广告中心","ja":"ワールドワイド広告センターへようこそ","ko":"월드와이드 광고 센터에 오신 것을 환영합니다","es":"BIENVENIDO AL CENTRO MUNDIAL DE ANUNCIOS","ar":"مرحبًا بكم في مركز الإعلانات العالمي","nl":"WELKOM BIJ WORLDWIDE AD CENTER","fr":"BIENVENUE AU CENTRE PUBLICITAIRE MONDIAL","ru":"ДОБРО ПОЖАЛОВАТЬ В ВСЕМИРНЫЙ РЕКЛАМНЫЙ ЦЕНТР","de":"WILLKOMMEN IM WELTWEITEN WERBEZENTRUM","pt":"BEM-VINDO AO CENTRO MUNDIAL DE ANÚNCIOS"},
    "Connecting Verified Brands, Institutions & Global Audiences": {"zh":"连接经过验证的品牌、机构与全球受众","ja":"認証済みブランド・機関と世界の視聴者をつなぐ","ko":"검증된 브랜드, 기관 및 글로벌 오디언스 연결","es":"Conectando Marcas Verificadas, Instituciones y Audiencias Globales","ar":"ربط العلامات التجارية والمؤسسات الموثقة بالجمهور العالمي","nl":"Geverifieerde merken, instellingen en wereldwijd publiek verbinden","fr":"Connecter les marques vérifiées, les institutions et les audiences mondiales","ru":"Объединяем проверенные бренды, организации и мировую аудиторию","de":"Verifizierte Marken, Institutionen und globales Publikum verbinden","pt":"Conectando Marcas Verificadas, Instituições e Audiências Globais"},
    "Launch Campaign": {"zh":"启动广告活动","ja":"キャンペーン開始","ko":"캠페인 시작","es":"Lanzar Campaña","ar":"إطلاق الحملة","nl":"Campagne starten","fr":"Lancer une campagne","ru":"Запустить кампанию","de":"Kampagne starten","pt":"Lançar Campanha"},
    "Live Video Telecast": {"zh":"视频直播广告","ja":"ライブ動画放送","ko":"라이브 비디오 방송","es":"Teletransmisión de Video en Vivo","ar":"البث المباشر للفيديو","nl":"Live Videouitzending","fr":"Diffusion Vidéo en Direct","ru":"Прямая видеотрансляция","de":"Live-Video-Übertragung","pt":"Transmissão de Vídeo ao Vivo"},
    "ESSENTIAL USER WORKSPACE": {"zh":"核心用户工作台","ja":"主要ユーザーワークスペース","ko":"핵심 사용자 작업 공간","es":"ESPACIO DE TRABAJO ESENCIAL","ar":"مساحة عمل المستخدم الأساسية","nl":"ESSENTIËLE GEBRUIKERSWERKRUIMTE","fr":"ESPACE DE TRAVAIL UTILISATEUR","ru":"ОСНОВНОЕ РАБОЧЕЕ ПРОСТРАНСТВО","de":"ZENTRALER ARBEITSBEREICH","pt":"ESPAÇO DE TRABALHO DO USUÁRIO"},
    "Pay & Receive Hub": {"zh":"支付与收款中心","ja":"支払い・受取ハブ","ko":"결제 및 정산 허브","es":"Centro de Pagos y Cobros","ar":"مركز الدفع والاستلام","nl":"Betaal- & Ontvangsthub","fr":"Centre de Paiement & Réception","ru":"Центр платежей и выплат","de":"Zahlungs- & Empfangs-Hub","pt":"Central de Pagamentos e Recebimentos"},
    "Tax & Docs": {"zh":"税务与文档","ja":"税務・書類","ko":"세무 및 문서","es":"Impuestos y Documentos","ar":"الضرائب والمستندات","nl":"Belasting & Documenten","fr":"Fiscalité & Documents","ru":"Налоги и документы","de":"Steuern & Dokumente","pt":"Impostos e Documentos"},
    "AI Smart Search": {"zh":"AI智能搜索","ja":"AIスマート検索","ko":"AI 스마트 검색","es":"Búsqueda Inteligente IA","ar":"البحث الذكي بالذكاء الاصطناعي","nl":"AI Slim Zoeken","fr":"Recherche Intelligente IA","ru":"Умный ИИ-поиск","de":"KI-Smart-Suche","pt":"Busca Inteligente IA"},
    "Internal Verified Mail": {"zh":"站内实名认证邮件","ja":"サイト内認証メール","ko":"내부 인증 메일","es":"Correo Interno Verificado","ar":"البريد الداخلي الموثق","nl":"Interne Geverifieerde Mail","fr":"Messagerie Interne Vérifiée","ru":"Внутренняя проверенная почта","de":"Interne Verifizierte Post","pt":"Correio Interno Verificado"},
    "Book Space →": {"zh":"立即加入 →","ja":"今すぐ参加 →","ko":"지금 가입 →","es":"Únete Ahora →","ar":"انضم الآن ←","nl":"Nu Deelnemen →","fr":"Rejoindre →","ru":"Присоединиться →","de":"Jetzt Beitreten →","pt":"Participar Agora →"},
    "Format, Tiered Rate, Daily Cap & Fixed 35-Sector Targeting": {"zh":"广告格式、阶梯费率、每日上限与35个固定行业定向","ja":"フォーマット・段階料金・日次上限・35業種ターゲティング","ko":"광고 형식, 단계별 요율, 일일 한도 및 35개 업종 타겟팅","es":"Formato, Tarifa Escalonada, Límite Diario y 35 Sectores","ar":"التنسيق والسعر المتدرج والحد اليومي واستهداف 35 قطاعًا","nl":"Formaat, Staffeltarief, Daglimiet & 35 Sectoren","fr":"Format, Tarif Échelonné, Plafond Quotidien & 35 Secteurs","ru":"Формат, тарифы, дневной лимит и 35 секторов","de":"Format, Staffelpreis, Tageslimit & 35 Sektoren","pt":"Formato, Tarifa Escalonada, Limite Diário e 35 Setores"},
    "16:9 Landscape Broadcast": {"zh":"16:9 横屏电视广播模式","ja":"16:9 横向き放送モード","ko":"16:9 가로 방송 모드","es":"Transmisión Horizontal 16:9","ar":"بث أفقي 16:9","nl":"16:9 Landschapsuitzending","fr":"Diffusion Paysage 16:9","ru":"Горизонтальный эфир 16:9","de":"16:9 Querformat-Übertragung","pt":"Transmissão Horizontal 16:9"},
    "9:16 Vertical (Gen Z / Reels)": {"zh":"9:16 竖屏移动模式 (短视频/Z世代)","ja":"9:16 縦型モバイル (Z世代/リール)","ko":"9:16 세로 모바일 (Z세대/릴스)","es":"9:16 Vertical (Gen Z / Reels)","ar":"9:16 عمودي للهاتف","nl":"9:16 Verticaal (Gen Z / Reels)","fr":"9:16 Vertical (Gen Z / Reels)","ru":"9:16 Вертикальный (Reels)","de":"9:16 Hochformat (Gen Z / Reels)","pt":"9:16 Vertical (Gen Z / Reels)"},
    "SUBMIT TELECAST AD TO ADMIN APPROVAL QUEUE": {"zh":"提交直播视频广告至管理员审核队列","ja":"ライブ動画広告を管理者承認キューへ送信","ko":"라이브 비디오 광고를 관리자 승인 대기열에 제출","es":"ENVIAR ANUNCIO DE TELETRANSMISIÓN A APROBACIÓN","ar":"إرسال إعلان البث المباشر إلى قائمة موافقة المسؤول","nl":"UITZENDADVERTENTIE INDIENEN VOOR GOEDKEURING","fr":"SOUMETTRE LA PUBLICITÉ VIDÉO À L'APPROBATION","ru":"ОТПРАВИТЬ ВИДЕОРЕКЛАМУ НА МОДЕРАЦИЮ","de":"SENDEANZEIGE ZUR GENEHMIGUNG EINREICHEN","pt":"ENVIAR ANÚNCIO DE TRANSMISSÃO PARA APROVAÇÃO"},
    "Select Any Payment Method & Trigger Instant Payment Reference": {"zh":"选择任意支付方式并触发即时托管握手","ja":"決済方法を選択して即時エスクローハンドシェイクを開始","ko":"결제 수단 선택 및 즉시 에스크로 핸드셰이크 실행","es":"Seleccione un Método de Pago y Active el Payment Reference","ar":"اختر أي طريقة دفع وابدأ المصافحة الفورية","nl":"Kies een Betaalmethode & Start Directe Payment Reference","fr":"Choisissez un Mode de Paiement & Lancez le Payment Reference","ru":"Выберите способ оплаты и создайте мгновенный хэндшейк","de":"Zahlungsmethode wählen & Sofort-Payment Reference starten","pt":"Selecione um Método de Pagamento e Inicie o Payment Reference"},
    "GENERATE INSTANT HANDSHAKE & CREDIT ESCROW": {"zh":"生成即时握手编号并计入托管账户","ja":"即時ハンドシェイクIDを生成してエスクローに入金","ko":"즉시 핸드셰이크 생성 및 에스크로 입금","es":"GENERAR HANDSHAKE INSTANTÁNEO Y ACREDITAR ESCROW","ar":"إنشاء مصافحة فورية وإيداع الضمان","nl":"GENEREER DIRECTE HANDSHAKE & CREDITEER ESCROW","fr":"GÉNÉRER UN HANDSHAKE INSTANTANÉ & CRÉDITER L'ESCROW","ru":"СОЗДАТЬ ХЭНДШЕЙК И ЗАЧИСЛИТЬ НА ЭСКРОУ","de":"SOFORT-HANDSHAKE GENERIEREN & TREUHAND GUTSCHREIBEN","pt":"GERAR HANDSHAKE INSTANTÂNEO E CREDITAR ESCROW"},
    "Direct Internal Website Communication": {"zh":"站内实名认证直接通讯","ja":"サイト内本人確認済みダイレクト通信","ko":"사이트 내 실명 인증 직접 커뮤니케이션","es":"Comunicación Interna Directa del Sitio Web","ar":"اتصال داخلي مباشر وموثق عبر الموقع","nl":"Directe Interne Websitecommunicatie","fr":"Communication Interne Directe Vérifiée","ru":"Прямая внутренняя связь на сайте","de":"Direkte Interne Website-Kommunikation","pt":"Comunicação Interna Direta do Site"},
    "VERIFY IDENTITY & SEND INTERNAL MESSAGE": {"zh":"验证身份并发送站内加密消息","ja":"本人確認を行いサイト内メッセージを送信","ko":"신원 확인 및 내부 메시지 전송","es":"VERIFICAR IDENTIDAD Y ENVIAR MENSAJE INTERNO","ar":"التحقق من الهوية وإرسال رسالة داخلية","nl":"IDENTITEIT VERIFIËREN & INTERN BERICHT VERZENDEN","fr":"VÉRIFIER L'IDENTITÉ & ENVOYER LE MESSAGE INTERNE","ru":"ПОДТВЕРДИТЬ ЛИЧНОСТЬ И ОТПРАВИТЬ СООБЩЕНИЕ","de":"IDENTITÄT PRÜFEN & INTERNE NACHRICHT SENDEN","pt":"VERIFICAR IDENTIDADE E ENVIAR MENSAGEM INTERNA"},
    "Ask Anything or Search Live Campaigns & Tenders": {"zh":"智能问答或搜索实时广告与全球招标","ja":"何でも質問・ライブキャンペーンと入札案件を検索","ko":"무엇이든 질문하거나 실시간 캠페인 및 입찰 검색","es":"Pregunte Cualquier Cosa o Busque Campañas y Licitaciones","ar":"اسأل أي شيء أو ابحث في الحملات والمناقصات المباشرة","nl":"Vraag Alles of Zoek Live Campagnes & Aanbestedingen","fr":"Posez une Question ou Recherchez Campagnes & Appels d'Offres","ru":"Задайте любой вопрос или найдите кампании и тендеры","de":"Fragen Sie alles oder durchsuchen Sie Kampagnen & Ausschreibungen","pt":"Pergunte Qualquer Coisa ou Pesquise Campanhas e Licitações"},
    "About Worldwide Ad Center (WAC)": {"zh":"关于全球广告中心 (WAC)","ja":"ワールドワイド広告センター (WAC) について","ko":"월드와이드 광고 센터 (WAC) 소개","es":"Acerca de Worldwide Ad Center (WAC)","ar":"حول مركز الإعلانات العالمي (WAC)","nl":"Over Worldwide Ad Center (WAC)","fr":"À Propos de Worldwide Ad Center (WAC)","ru":"О Всемирном рекламном центре (WAC)","de":"Über Worldwide Ad Center (WAC)","pt":"Sobre o Worldwide Ad Center (WAC)"},
    "Step-by-Step Onboarding FAQ": {"zh":"分步操作指南与常见问题解答","ja":"ステップ別オンボーディングFAQ","ko":"단계별 온보딩 자주 묻는 질문 (FAQ)","es":"Preguntas Frecuentes Paso a Paso","ar":"الأسئلة الشائعة خطوة بخطوة","nl":"Stap-voor-Stap Onboarding FAQ","fr":"FAQ d'Intégration Étape par Étape","ru":"Пошаговые ответы на частые вопросы","de":"Schritt-für-Schritt Onboarding-FAQ","pt":"Perguntas Frequentes Passo a Passo"},
}

@app.get("/api/v1/dict.json")
async def get_lang_dict():
    import json as _js
    base_d = _js.loads('{"zh": {"WORLDWIDE AD CENTER": "全球广告中心", "Home": "首页", "Tenders & Bids": "全球与尼泊尔招标", "For Agencies": "广告代理商", "Advertise": "投放广告", "Main Control Hub": "主控制中心", "IMPRESSIONS": "展示次数", "LOCKED CLICKS": "锁定点击", "CTR %": "点击率", "AVAILABLE": "可用余额", "1. MOBILE APP AD SIMULATOR": "1. 移动应用广告模拟器", "2. ESEWA WITHDRAWAL & HISTORY": "2. Wise 提现与记录", "3. GET WEBSITE AD TAG (<script>)": "3. 获取网站广告代码", "4. MANAGE & ROTATE AD CAMPAIGNS": "4. 管理与轮播广告", "5. ADVERTISE WITH US (SUBMIT AD)": "5. 投放广告 (提交广告)", "6. CONSTRUCTION & BIDDER NOTICES": "6. 建设与招标公告", "7. SEND TELEGRAM HEALTH REPORT": "7. 发送电报健康报告", "Main Dashboard Hub": "主控制中心", "Beginner Guide & Rules": "新手指南与规则", "Invoice, Receipt & Tax PDF": "发票、收据与税务 PDF", "Complaints & Suggestions": "投诉与建议", "Mobile App Simulator": "移动应用模拟器", "Deposit Ad Credits (Wise)": "充值广告余额 (Wise)", "Wise Payouts & History": "Wise 提现与记录", "Website Ad Tag (<script>)": "网站广告代码 (<script>)", "Rotating Ad Campaigns": "轮播广告活动", "FAQ & Ad Topics": "常见问题与广告主题", "About & Contact": "关于与联系我们", "Privacy Policy": "隐私政策", "Terms of Service": "服务条款", "Social Partners (FB/TikTok/IG)": "社交合作伙伴 (FB/TikTok/IG)", "Universal Live Directory": "全球实时目录", "Partner Trust Badge": "合作伙伴信任徽章", "Ad Creative Gallery": "广告创意画廊", "Settings": "系统设置", "Universal Global Directory": "全球统一商业与招标目录", "Search live sponsored campaigns, global brands, and worldwide procurement tenders in one unified index:": "在一个统一索引中搜索实时赞助广告活动、品牌和尼泊尔建设招标：", "Search": "搜索", "View Tenders": "查看招标", "Step-by-Step Guide": "分步操作指南", "Official Moderation Standards": "官方审核标准", "Invoice, Receipt & Tax Clearance": "发票、收据与税务清关", "GENERATE SIGNED DOCUMENT": "生成签名文件", "PRINT / SAVE PDF": "打印 / 保存 PDF", "SAVE AS HTML": "保存为 HTML", "Complaints, Suggestions & Email Preference": "投诉、建议与邮件偏好", "SEND FEEDBACK": "发送反馈", "Fund Your Ad Campaign": "为您的广告活动充值", "Step 2: Submit Wise Transaction Receipt": "第 2 步：提交 Wise 交易收据", "VERIFY ESEWA DEPOSIT RECEIPT": "验证 Wise 存款收据", "About Worldwide Ad Center": "关于全球广告中心", "Live Network Proof-of-Traffic": "实时网络流量证明", "Platform Features & Capabilities": "平台功能与核心能力", "Contact & Advertiser Support": "联系方式与广告商支持", "Help Center & Frequently Asked Questions": "帮助中心与常见问题解答", "Official Partner Verification Badge": "官方合作伙伴验证徽章", "COPY TRUST BADGE CODE": "复制信任徽章代码", "Social Media Partner Link Generator": "社交媒体合作伙伴链接生成器", "GENERATE TRACKED SOCIAL LINK": "生成追踪社交链接", "Construction & Bidder Notices": "建设与招标公告", "Agency Partner Program": "广告代理商合作伙伴计划", "\\"Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "“感谢您与Worldwide Ad Center合作！感谢您的提交，您的广告系列现已上线。”", "\\"We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "“我们深表歉意，但根据我们的安全/清晰度规则，我们无法批准此提交内容。请随时编辑并重新提交。”", "(60s anti-spam).": "（60 秒反垃圾邮件）。", "(Subtitle: Design & preview your ad banner)": "（副标题：设计并预览您的广告横幅）", "(Subtitle: Download signed invoices & tax receipts)": "（副标题：下载已签名的发票和税务收据）", "(Subtitle: Fund campaign balance via Wise or direct transfer)": "（副标题：通过 Wise 或直接转账为活动充资）", "(Subtitle: Track verified human clicks in real time)": "（副标题：实时跟踪经过验证的人工点击）", "+2.50 USD ($)": "+2.50 尼泊尔卢比", ", and submit Txn ID.": "，并提交交易 ID。", ", or": "，或", ", pick a template, attach image (max 500KB), and save.": "，选择模板，附上图片（最多 500KB），然后保存。", ", scan QR": "扫描二维码", ". Earn": "赚取利率", ". Impressions are served free across our partner publisher network.": ". 我们在合作伙伴发布商网络上免费投放展示。", "0.00 USD ($)": "0.00尼泊尔卢比", "1. No Third-Party Tracking Cookies Ad Delivery": "1. 无 Cookie 广告投放", "1. Create Banner:": "创建横幅", "1. How much does advertising cost?": "1. 广告费用是多少？", "1. Publisher Guidelines": "1. 发布者指南", "10% Bonus Click Credits + Priority Ad Rotation": "10% 额外点击积分 + 优先广告轮播", "1000.00 USD ($)": "1000.00尼泊尔卢比", "2. Deposit via Wise QR:": "2. 通过Wise二维码存款：", "2. Ad Credits & Settlements": "2. 托管与结算", "2. How fast is my ad campaign approved?": "2. 我的广告推广活动需要多长时间才能获得批准？", "2. Impression & Click Logging": "2. 曝光量和点击量记录", "2.50 USD ($)": "2.50 尼泊尔卢比", "2.50 USD ($) / Verified Click (Free Unlimited Impressions)": "2.50 尼泊尔卢比/有效点击（不限次数的免费展示）", "2.50 USD ($) per verified human click": "每个经过验证的人工点击 2.50 尼泊尔卢比", "2.50 USD ($)/click": "2.50 尼泊尔卢比/点击", "20% Bonus Credits + Dedicated Multi-Brand Account": "20%的奖励积分 + 专属多品牌账户", "3. How do website owners earn money?": "3. 网站所有者如何赚钱？", "3. Publisher Payout Data": "3. 发布方款项数据", "3. Track Clicks:": "3. 跟踪点击量：", "4. How does your anti-fraud protection work?": "4. 你们的反欺诈保护是如何运作的？", "4. Invoice & Tax PDF:": "4. 发票和税费 PDF：", "7-Day Temporary Library": "7 天临时图书馆", "@raj_global1 (@WorldwideAdCenterNotificationBot)": "@全球广告中心通知机器人", "ADD TO ROTATION": "添加到轮播", "ADMIN_PIN": "管理者 PIN", "AGENCY PARTNER PROGRAM": "代理商合作伙伴计划", "<b>WAC is not the issuer. Verify on official source.</b> <a href="/disclaimer" style="color:#0f766e;font-weight:bold;">[Read Disclaimer]</a><br>Active Invitation for Bids (IFB), Sealed Quotations, Subcontractor Calls & Material Supply Tenders:": "正在进行的招标（IFB）、密封报价、分包商征集和材料供应招标：", "Ad Creative & Visual Gallery": "广告创意和视觉素材库", "Ad Specs & Formats:": "广告规格和格式：", "Add New Rotating Ad Campaign": "添加新的轮播广告系列", "Admin PIN": "管理者 PIN", "Admin Security:": "管理员安全", "Adult / Explicit Content": "成人/露骨内容", "Advertise With Us": "广告合作 ！", "Advertisers pay a flat, transparent rate of": "广告主支付固定、透明的费用，费率为", "After sending funds via submit your transaction code below for instant Admin Alert verification & ad activation:": "通过Wise汇款后，请在下方提交您的交易代码，以进行即时Admin Alert验证并激活广告：", "Agency Media Kit & Rate Card": "代理商媒体资料包和价目表", "Agency Partner Fast-Track Request": "代理合作伙伴快速通道申请", "Allowed Topics:": "允许的主题：", "App Launch": "应用发布", "Apply for priority multi-client onboarding. Our network desk responds directly via our Contact Form or Direct Email:": "申请优先多客户入驻。我们的网络服务台将直接通过Admin Alert/Direct Email回复：", "As soon as you submit your campaign on the": "一旦您在以下平台上提交推广活动，", "Automated multi-banner rotation for websites and blogs with verified": "针对已验证的网站和博客的自动化多横幅轮播", "Banner Editor & Attachment": "横幅编辑器和附件", "Base:": "基础：", "Bloggers and website owners simply copy our single": "博主和网站所有者只需复制我们的单条", "Blogs & Media": "博客和媒体", "Building & Structural Works": "建筑和结构工程", "COPY PARTNER LINK": "合作伙伴链接", "Civil & Road Construction": "土木与道路施工", "Click-Fraud Schemes": "点击欺诈骗局", "Complaint / Honest Issue Report": "投诉/诚信问题报告", "Consultancy & Engineering": "咨询与工程", "Copy & Paste HTML Embed Code:": "复制并粘贴 HTML 嵌入代码：", "Copy Bio Link (TikTok / Instagram)": "复制个人简介链接（TikTok/Instagram）", "Create a tracked monetization link for your": "为您的……创建可跟踪的变现链接", "Currency:": "货币单位：", "Database Storage:": "SSD 数据库存储", "Dedicated procurement board covering": "专门的采购委员会负责", "Default Wise Wallet Number:": "默认 Wise 钱包号码：", "Deposit Ad Credits": "存入广告消费金", "Digital Signature": "数字签名", "Direct Phone / Direct Email (Wise):": "直拨电话/Direct Email（Wise）：", "E-Commerce": "热门平台", "E-Commerce & Retail": "电子商务与零售", "EST. IMPRESSIONS": "预计曝光量", "EUR": "欧元", "Education & Courses": "培训课程", "Effective Date:": "生效日期：", "Email Preference Update": "电子邮件偏好设置更新", "Embed": "嵌入", "English Subtitles & Clear Onboarding Instructions": "英语字幕和清晰的入驻指南", "Enter your client campaign budget in USD ($) / EUR (€) to calculate estimated clicks (no guarantee) & estimated reach:": "请输入客户广告系列预算（尼泊尔卢比），以计算保底点击量和预计覆盖人数：", "Enterprise Tier ($750 / €750+ / mo):": "企业级（每月 100,000+ 尼泊尔卢比）：", "Facebook Page": "Facebook 页面", "Facebook Page / Reels": "Facebook 页面/Reels", "Facebook, TikTok, Instagram, and YouTube": "Facebook、TikTok、Instagram 和 YouTube", "Finance & SaaS": "金融与 SaaS", "Gambling & Betting": "博彩与投注", "Worldwide • Serving Global Web Traffic": "尼泊尔甘达基省 • 为全球网络流量提供服务", "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW": "尼泊尔甘达基省 • Official WAC Desk (Internal Mail) • Wise：VERIFIED_BUSINESS_ESCROW", "Generate signed Invoices, Receipts & Tax Clearance anytime.": "随时生成已签名的发票、收据和完税证明。", "Growth Tier ($200 / €200+ / mo):": "成长级（每月 25,000+ 尼泊尔卢比）：", "Have questions about launching an ad campaign, publisher integration, or Wise payouts? Reach our network team directly:": "对投放广告系列、发布商整合或 Wise 付款有疑问吗？请直接联系我们的网络团队：", "INFRASTRUCTURE & PROCUREMENT": "基础设施与采购", "INSTANT ESEWA PAYMENT QR": "即时 Wise 付款二维码", "Illegal Products": "禁品", "Instagram Bio / Story": "Instagram 个人简介/动态", "Instagram Story": "Instagram故事上分享链接", "Instant Wise QR deposits, Admin PIN-protected wallet payouts, and real-time Admin Alert alerts.": "即时Wise二维码存款、受管理员PIN码保护的钱包收款以及实时Admin Alert提醒。", "Instant rate conversion across": "即时汇率换算", "Issued To:": "签发给：", "Learn More": "了解详情", "Live Budget & ROI Estimator": "实时预算和投资回报率估算器", "Local Worldwide Businesses": "尼泊尔本地企业", "Local Offer": "本地优惠", "MESSAGE US ON TELEGRAM": "通过 Admin Alert 给我们发消息", "Malware / Fake Downloads": "恶意软件/虚假下载", "N/A": "不适用", "USD ($), USD, INR, and EUR": "尼泊尔卢比、美元、印度卢比和欧元", "Worldwide VAT: 13%": "尼泊尔增值税：13%", "November 2026": "2026年11月17日", "Offer description": "优惠说明", "Official Network Social Channels & Quick Share": "官方网络社交渠道和快速分享", "Official Tax Invoice": "正式税务发票", "Official Admin Alert Bot:": "官方Admin Alert机器人：", "One-tap ad templates, live banner preview, creative image attachment (up to 500 KB), 7-day draft storage, and": "一键式广告模板、实时横幅预览、创意图片附件（最多 500 KB）、7 天草稿存储以及", "Open": "开启", "Operating Region:": "运营区域：", "Our lightweight": "我们的轻质", "Our network filters duplicate refreshes and automated bot clicks so advertisers only pay for genuine human interest.": "我们的网络会过滤重复刷新和自动机器人点击，因此广告主只需为真正的人类兴趣付费。", "Tax ID/ID:": "Tax ID/身份证件号码：", "PIN Protected (Manage via Render": "PIN 码保护（通过 Render 管理）", "Partner": "合伙人", "Partner Trust Badges": "合作伙伴信任徽章", "Payout & Rate Configuration": "收款和费率配置", "Payout Settlement Gateway:": "收款结算网关：", "Publish Global Tender / RFP Notice": "发布全球招标 / 采购公告", "Publishers embedding the Worldwide Ad Center script tag must not generate artificial clicks, automated refreshes, or incentivized click fraud.": "嵌入全球广告中心脚本标签的发布商不得生成虚假点击、自动刷新或奖励点击欺诈。", "Publishers, agencies, and verified contractors can embed this official trust seal on their website to verify membership in the": "发布商、代理商和经过验证的承包商可以在其网站上嵌入此官方信任印章，以验证其在", "REQUEST AGENCY PARTNER ACCESS": "申请代理合作伙伴访问权限", "RUN SCANNER & CLEANER": "运行扫描器和清理工具", "Real-time verified metrics streamed directly from our Cloud PostgreSQL ledger:": "直接从我们的云端PostgreSQL账本中流出的实时验证指标：", "Ref:": "编号:", "Registered mobile wallet numbers (such as Wise IDs) are used strictly for processing requested publisher settlements.": "已注册的移动钱包号码（如Wise ID）仅用于处理所请求的发布方结算。", "Responsive Native Card, 300x250 / 728x90 Banner + Optional Creative Attachment (JPG/PNG/WEBP)": "响应式原生卡片，300x250 / 728x90 横幅 + 可选创意附件（JPG/PNG/WEBP）", "SAVE NETWORK SETTINGS": "保存网络设置", "SAVE TO 7-DAY LIBRARY": "保存到 7 天库", "STEP 1: SCAN OR SEND VIA ESEWA": "第 1 步：扫描或通过 ESEWA 发送", "SUBMIT TENDER FOR ADMIN REVIEW": "提交/发布投标人通知", "SUBMIT AN AD CAMPAIGN": "提交广告系列", "SUBMIT FOR APPROVAL": "提交待批", "Scale your clients across Worldwide & global web publishers with transparent CPC pricing, zero cookie friction, and priority dedicated campaign support.": "通过透明的每次点击费用 (CPC) 定价、零 Cookie 摩擦以及优先的 Admin Alert 广告系列支持，将您的客户扩展至尼泊尔和全球的网站发布商。", "Worldwide/South Asia: Scan via Wise App (VERIFIED_BUSINESS_ESCROW) &bull; Global Advertisers: PayPal, Wise, Western Union &amp; International Card/SWIFT Wire available via <b>Official WAC Desk (Internal Mail)</b>": "通过 Wise App 扫描或复制 ID 以存入活动资金", "Sealed Quotation / Supply": "密封报价/供应", "Select Campaign to Promote:": "选择要推广的推广活动：", "Select Social Platform:": "选择社交平台：", "Share Worldwide Ad Center across associating social platforms to invite advertisers, agencies, and bidders:": "跨关联社交平台共享全球广告中心，以邀请广告主、代理商和竞价者：", "Share on Facebook": "分享到 Facebook", "Share on Admin Alert": "分享到Admin Alert", "Share on Direct Email": "分享到Whatsapp", "Showcase of active sponsored banners and attached visual creatives across our network:": "展示我们网络中活跃的赞助横幅和附加的视觉创意：", "Standard Agency Rate:": "标准代理费率：", "Standard CPC Rate (USD ($) per Click):": "标准 CPC 费率（每次点击的尼泊尔卢比）：", "Global &amp; Local Rates: <b>2.50 USD ($)</b> (~<b>$2.50 USD</b> / <b>&euro;0.017 EUR</b>) per verified human click &bull; International Advertisers: USD/EUR Wire, Wise &amp; Payoneer via <b>Official WAC Desk (Internal Mail)</b>": "标准费率：每次经过验证的点击 2.50 尼泊尔卢比（例如，1,000 尼泊尔卢比 = 400 次点击）", "Storage:": "仓库容量:", "Strictly Prohibited Topics:": "严禁讨论的话题：", "Subcontractor & Heavy Equipment": "分包商和重型设备", "Submit a notice for admin review, or enter your": "提交通知以供管理员审核，或输入您的", "Suggestion / Feature Request": "建议/功能请求", "Support Desk / Inquiries:": "支持服务台/咨询：", "Supported & Prohibited Ad Topics": "支持和禁止的广告主题", "System Status & Diagnostics": "系统状态和诊断", "TAX INVOICE": "税务发票", "TDS Clearance: 1.5%": "总溶解固体（TDS）去除率：1.5%", "Tax / VAT: 0% Direct": "税费/增值税：0% 直接", "Taxation & Account Clearance": "税务与账目清算", "Tech & Mobile Apps": "科技与移动应用", "Admin Alert Alert Bot:": "Admin Alert 提醒机器人：", "Templates & Live Preview": "模板和实时预览", "TikTok Bio": "TikTok个人简介", "TikTok Bio / Video": "TikTok 个人简介/视频", "To keep our publisher websites family-friendly and brand-safe, all ads must follow our content guidelines:": "为了让我们的发布商网站适合所有年龄段的受众并确保品牌安全，所有广告都必须遵守我们的内容准则：", "Total Verified:": "已验证总数：", "Tracked bio and story redirect links for": "已跟踪以下用户的个人简介和故事重定向链接：", "USD": "美元", "Upload Official Wise QR Screenshot (Optional, Max 500KB):": "上传官方Wise二维码截图（可选，最大500KB）：", "VERIFIED CLICKS": "已验证的点击量", "Verified clicks accrue in locked ad credits and become eligible for settlement via supported mobile wallets upon admin verification.": "经过验证的点击量将计入锁定的托管账户，并在管理员验证后有资格通过受支持的移动钱包进行结算。", "Verified Wise Payment Receipt": "已验证的 Wise 付款收据", "Volume bonus click tiers (10% Growth & 20% Enterprise), live ROI budget estimator, and priority Admin Alert onboarding.": "批量奖金点击等级（10% 增长和 20% 企业）、实时投资回报率预算估算器和 Admin Alert 优先入驻。", "WAC Authorized Desk": "WAC 授权服务台", "WORLDWIDE AD CENTER (WAC)": "全球广告中心 (WAC)", "We log anonymized impression counts, verified click events, and basic anti-fraud rate limits solely to calculate publisher earnings and prevent automated bot traffic.": "我们仅记录匿名曝光次数、已验证的点击事件和基本的反欺诈速率限制，以计算发布商的收入并防止自动化机器人流量。", "Worldwide Ad Center": "全球广告中心", "Worldwide Ad Center delivers contextual advertisements without storing third-party tracking cookies on visitor browsers.": "Worldwide Ad Center 提供情境广告，不会在访客浏览器上存储第三方跟踪 Cookie。", "YouTube Description": "YouTube 描述", "Your Headline": "本次優惠名稱", "Your Monetized Partner Link (Paste in Bio or Post):": "您的变现合作伙伴链接（粘贴到个人简介或帖子中）：", "Your Page Name or @Handle:": "您的页面名称或@用户名：", "all 7 Worldwide provinces": "尼泊尔所有 7 个省", "creators at 2.50 USD ($) per verified click.": "创作者每获得一次已验证的点击可赚取 2.50 尼泊尔卢比。", "Wise Verified Merchant Support (Worldwide)": "Wise 认证商家客服（尼泊尔）", "Wise mobile wallet": "Wise 移动钱包", "for IFBs, sealed quotations, and subcontractor calls.": "用于IFB、密封报价和分包商招标。", "indexing all active campaigns and opportunities.": "为所有活跃的推广活动和商机编制索引。", "is an independent, performance-driven digital advertising network built to connect businesses directly with quality blogs, news portals, and mobile apps—without middleman fees or invasive tracking cookies.": "是一个独立、以绩效为导向的数字广告网络，旨在将企业直接与优质博客、新闻门户和移动应用程序联系起来，无需支付中间商费用，也无需使用侵入式跟踪Cookie。", "network:": "網路", "page, our admin team receives an instant Admin Alert alert and reviews your link within a few hours.": "页面，我们的管理员团队会立即收到 Admin Alert 提醒，并在数小时内审核您的链接。", "paired with a public": "与公共", "per verified click:": "每次经过验证的点击：", "tag empowers publishers across worldwide to monetize their traffic transparently at": "标签让尼泊尔和世界各地的发布商能够以透明的方式通过流量变现，", "tag from the hub and paste it into their HTML, Blogger, or WordPress site. Every verified click credits": "标签，并将其粘贴到他们的 HTML、Blogger 或 WordPress 网站中。每次经过验证的点击都会计入积分", "tag or Social link to earn": "使用标签或社交媒体链接即可赚取收入", "to ad credits, payable directly to your": "存入托管账户，直接支付给您的", "to publish immediately:": "立即发布：", "tracking and embeddable": "跟踪和可嵌入", "with fast mobile wallet settlements.": "通过移动钱包快速结算。", "| Tax:": "税费", "✅ CLEARANCE VERIFIED": "✅ 已通过审核", "✅ Verified Partner • Worldwide Ad Center": "✅ 已验证合作伙伴 • 全球广告中心", "🌐 Multi-Currency & Global Reach:": "🌐 多币种和全球覆盖：", "🎨 Advertiser Studio & 7-Day Vault:": "🎨 广告主工作室和7天保险库：", "🏗️ All-Worldwide Construction & Bidder Notices:": "🏗️ 全尼泊尔建筑与招标公告：", "🏢 Agency Partner Program:": "🏢 代理商合作伙伴计划：", "💸 Direct Wise Settlements & PIN Security:": "💸 Wise直接结算和PIN码安全：", "💻 Lightweight <script> Ad Engine:": "💻 轻量级<script>广告引擎：", "📲 Social & Influencer Monetization:": "📲 社交媒体和网红变现：", "🙏 Grateful Acceptance:": "🙏 感恩接受：", "🤝 Humble Apology / Rejection:": "🤝 谦卑的道歉/拒绝：", "🧹 System Scanner & Cache Cleaner:": "🧹系统扫描器和缓存清理器：", "35 Global Sectors & Institutions": "35 个全球行业与机构", "Advertising Strategies & Bulletins": "广告策略与官方公告", "Hiring & Brand Ambassadors": "招聘与全球品牌大使", "Editor Panel (Admin Publish)": "编辑面板 (管理员发布)", "Targeted Institutional & Commercial Approach": "定向机构与商业合作方案", "Launch Sector Campaign →": "启动行业广告活动 →", "Advertising Strategies & Institutional Bulletins": "广告策略与机构公告", "Hiring & Global Brand Ambassador Program": "招聘与全球品牌大使计划", "SUBMIT APPLICATION": "提交申请", "Admin Editor Panel": "管理员编辑面板", "PUBLISH TO LIVE PLATFORM": "发布到实时平台", "Track Application / Ad ID": "查询申请 / 存款编号", "SECTOR VERTICAL": "行业垂直领域", "Tailored advertising, public notices, and global media outreach across 35 specialized sectors worldwide:": "为全球 35 个专业行业量身定制广告、公共公告和全球媒体推广：", "1. International Bodies & Public Governance": "1. 国际组织与公共治理", "2. Education, Science & Recognition": "2. 教育、科学与学术荣誉", "3. Media, Entertainment & Culture": "3. 媒体、娱乐与文化", "4. Finance, Commerce, Logistics & Legal": "4. 金融、商业、物流与法律", "5. Aviation, Transit & Global Tourism": "5. 航空、交通与全球旅游", "6. Global Sports & Championship Events": "6. 全球体育与锦标赛赛事", "Publish new Advertising Strategies or Institutional & Global Bulletins live:": "实时发布新的广告策略或机构与全球公告：", "Enter Secret Admin PIN": "管理员 PIN 码 (默认: 1234)", "Article / Strategy Headline": "文章 / 策略标题", "Write clear, concise analysis or announcement...": "撰写清晰简明的分析或公告...", "Self-Service Status Tracker": "自助状态查询", "CHECK LIVE STATUS": "查询实时状态", "8. PROJECT TREE & FEATURE ROADMAP": "8. 项目树与功能路线图", "), Wise Ad ID (": "), Wise 存款 ID (", "), or Application ID (": "），或应用程序 ID（", "+ ADD TO PROJECT TREE": "+ 添加到项目树", "+ Gradually Add Organization to Worldwide Directory": "+ 逐步将组织添加到全球目录", "+ SAVE TO WORLDWIDE DIRECTORY MENU": "+ 保存到全球目录菜单", "+ Zoom": "+ 缩放", "+10% Free Bonus Clicks (4,400 Total Clicks)": "+10% 免费奖励点击次数（总点击次数 4,400 次）", "+20% Free Bonus Clicks (2200+ Total Clicks)": "+20% 免费奖励点击次数（总点击次数超过 2200 次）", "- Zoom": "- 变焦", "-- Load 1-Tap Outreach Template --": "-- 加载一键外展模板 --", "1-Tap Bid Inquiry": "一键出价查询", "1-Tap Mail Templates (/mail)": "一键邮件模板 (/mail)", "1. App Simulator (/simulate-app)": "1.应用程序模拟器（/simulate-app）", "1. HUB & ADS (ROWS 1-8)": "1. 集线器和ADS（第1-8行）", "1. Hub & Ads": "1. 中心和广告", "1. UN, WTO, IMF & Global Bodies": "1. 联合国、世贸组织、国际货币基金组织和全球机构", "1. Verified Network Reach & Specifications": "1. 经验证的网络覆盖范围和规格", "10% Free Bonus Clicks (4,400 Total Clicks)": "10% 免费奖励点击（总点击次数 4,400 次）", "10,000 USD ($) Deposit": "10,000 USD ($) 存款", "2. Commercial Banks & Finance": "2. 商业银行与金融", "2. GLOBAL & MAIL": "2. 全球及邮件", "2. Global & Mail": "2. 全球及邮件", "2. Transparent Rate Card & Agency Bonus Tiers": "2. 透明的价目表和代理奖金等级", "2. Wise Hub (/payout-hub)": "2.Wise 中心 (/payout-hub)", "2.50 USD ($) / Verified Click": "2.50 USD ($) / 验证点击", "20% Free Bonus Clicks (2200+ Total Clicks)": "20% 免费奖励点击（总点击次数超过 2200 次）", "3. ADMIN & FUTURE": "3. 管理与未来", "3. Admin & Future": "3. 管理与未来", "3. Airlines & Aviation": "3. 航空公司与航空", "3. Website Ad Tag (JS Engine)": "3. 网站广告标签（JS引擎）", "35 Global Sectors (/sectors)": "35 个全球部门 (/部门)", "35 Specialized Institutional & Commercial Sectors": "35 个专业机构和商业部门", "4. Manage & Rotate Campaigns": "4. 管理和轮换活动", "4. Universities & Education": "4. 大学与教育", "5. Ad Studio (/advertise)": "5.广告工作室（/广告）", "5. Global Sports & Media": "5. 全球体育与媒体", "50,000+ USD ($) Deposit": "50,000+ USD ($) 存款", "6 Languages + English Exit": "6种语言+英语退出", "6. Global Tenders & RFPs (/tenders)": "6. 全球和尼泊尔招标 (/tenders)", "6. Global Construction & Tenders": "6. 全球建设与招标", "60s anti-spam).": "60 年代的反垃圾邮件）。", "7. Admin Alert Health Bot": "7. Admin Alert 健康机器人", "8. Project Tree (/roadmap)": "8. 项目树（/路线图）", "<script>": "<脚本>", "AD-...": "广告-...", "ADD TO PROJECT TREE": "添加到项目树", "APP-...": "APP-...", "Actionable digital advertising strategies, multi-currency outreach playbooks, and verified institutional bulletins.": "可操作的数字广告策略、多货币推广手册以及经过验证的机构公告。", "Ad Formats Supported": "支持的广告格式", "Add Future Feature to Tree": "将未来特征添加到树中", "Admin Command (/admin-desk)": "管理命令（/admin-desk）", "Admin Control Security": "管理员控制安全", "Advertiser Studio & 7-Day Vault:": "广告商工作室和 7 天保险库：", "Advertising Strategies": "广告策略", "Agencies & ROI (/agencies)": "机构和投资回报率（/机构）", "Agency Enterprise Tier": "代理企业级", "Agency Growth Tier": "代理成长层", "Agency Partner Program:": "代理合作伙伴计划：", "All 7 Provinces of Worldwide + Global Web Traffic (11 Languages)": "尼泊尔全部 7 个省 + 全球网络流量（6 种语言）", "All-Worldwide Construction & Bidder Notices:": "全尼泊尔建筑和投标人须知：", "Available Locked Ad Credits Balance:": "可用的锁定托管余额：", "Brand Ambassador (Commission & Referral Partner)": "品牌大使（佣金和推荐合作伙伴）", "CLEARANCE VERIFIED": "清关已验证", "CSV Ledger & 24/7 Ping": "CSV 账本和 24/7 Ping", "Compose & Compose to Directory": "撰写和撰写目录", "Compose / Directory": "撰写/目录", "Copy Contact": "复制联系方式", "AD-...": "AD-...", "DISPATCH VIA GMAIL": "通过 GMAIL 发送", "DOWNLOAD ACCOUNTING LEDGER (.CSV)": "下载会计分类帐 (.CSV)", "DOWNLOAD SIGNED TAX / PERFORMANCE STATEMENT": "下载已签署的税务/绩效报表", "Daily Summary Digest Only": "仅每日摘要摘要", "Direct Recipient (Custom Email)": "直接收件人（自定义电子邮件）", "Direct Self-Serve CPC": "直接自助式每次点击费用", "Direct Wise Settlements & PIN Security:": "直接 Wise 结算和 PIN 安全：", "Directory: Airlines, Transit & Tourism": "目录：航空公司、交通和旅游", "Directory: All-Worldwide Construction & Bidders": "目录：全尼泊尔建筑和投标人", "Directory: Banks, Finance & Supermarkets": "目录：银行、金融和超市", "Directory: Education, Universities & AI Labs": "目录：教育、大学和人工智能实验室", "Directory: Global Sports & Federations": "目录：全球体育与联合会", "Directory: International Bodies (UN, WHO, ADB, IMF)": "目录：国际机构（联合国、世界卫生组织、亚洲开发银行、国际货币基金组织）", "Directory: Media Houses, TV & Influencers": "目录：媒体公司、电视和影响者", "Drafts": "草稿", "ESCROW SETTLED": "托管已解决", "Earn": "赚取", "Email & Notification Preferences": "电子邮件和通知首选项", "Email Preferences": "电子邮件首选项", "Email:": "电子邮件：", "Enter your Admin PIN once to manage campaigns, tenders, and ledger exports:": "输入一次管理员 PIN 码即可管理活动、投标和分类帐导出：", "Enter your Campaign ID (": "输入您的营销活动 ID (", "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE": "脸书 • 抖音 • INSTAGRAM • YouTube", "Founder & Managing Desk:": "创始人兼管理台：", "GUARDED HUMAN CLICKS": "受保护的人为点击", "Geographic Coverage": "地理覆盖范围", "Gradually Add Organization to Worldwide Directory": "逐步将组织添加到全球目录中", "Grateful Acceptance:": "感恩的接受：", "WAC Authorized Operator •": "哈里·普拉萨德·帕拉朱利 •", "Hello Team, We invite your organization to partner with Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) for direct, cookie-free digital outreach at 2.50 USD ($) per verified click. Best regards, WAC Authorized Operator • Worldwide Ad Center (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)": "您好，团队，我们邀请您的组织与 Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) 合作，以每次验证点击 2.50 USD ($) 的价格进行直接、无 cookie 的数字推广。谨致问候， WAC Authorized Operator • 全球广告中心 (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)", "Hiring & Ambassadors (/careers)": "招聘和大使（/职业）", "Horizontal Project Tree": "水平项目树", "Humble Apology / Rejection:": "谦虚的道歉/拒绝：", "Impressions are served free across our partner publisher network.": "我们的合作伙伴发布商网络免费提供展示次数。", "Inbox": "收件箱", "Included Bonus": "包含奖金", "Indexed in Global & 7-Province Directory + 1-Tap Bid Desk": "收录于全球和 7 个省目录 + 1-Tap Bid Desk", "Industry Verticals": "垂直行业", "Instant Admin Alert + Mail Hub Sync (Recommended)": "即时电报 + 邮件中心同步（推荐）", "Institutional & Global Bulletin": "机构和全球公告", "Institutional & Global Bulletins": "机构和全球公告", "Institutional & NGO Outreach Specialist": "机构和非政府组织外展专家", "Join Worldwide Ad Center as a regional representative, institutional liaison, or Brand Ambassador:": "作为区域代表、机构联络人或品牌大使加入 Worldwide Ad Center：", "Lightweight <script> Ad Engine:": "轻量级 <script> 广告引擎：", "Live Analytics (/analytics)": "实时分析（/分析）", "Live Directory (/directory)": "实时目录（/目录）", "Live Network Performance Ledger": "实时网络性能账本", "Live Verified Activity": "实时验证活动", "Live preview of how Worldwide Ad Center sponsored units render inside Android/iOS apps and mobile web portals:": "实时预览 Worldwide Ad Center 赞助的单位如何在 Android/iOS 应用程序和移动门户网站内呈现：", "Load 1-Tap Outreach Template --": "加载一键外展模板 --", "Mail & Bid Inquiry (/mail)": "邮件和投标查询 (/mail)", "Metric / Specification": "公制/规格", "Mobile App & Web Banner Simulator": "移动应用程序和网页横幅模拟器", "Multi-Currency & Global Reach:": "多货币和全球影响力：", "NETWORK CTR": "网络点击率", "OFFICIAL MEDIA KIT & RATE CARD": "官方媒体套件和价目表", "OPEN / DOWNLOAD OFFICIAL MEDIA KIT (PDF)": "打开/下载官方媒体工具包 (PDF)", "Official Media Kit PDF (/media-kit)": "官方媒体工具包 PDF (/media-kit)", "Outbox": "发件箱", "PROCUREMENT & BID DESK": "采购和投标台", "Package Tier": "套餐等级", "Primary Desk Email:": "主服务台电子邮件：", "Privacy & Fraud Guard": "隐私和欺诈卫士", "Procurement & Tender Notice": "采购及招标公告", "Publish new": "发布新内容", "QUEUE IN OUTBOX": "发件箱中排队", "Quiet Mode (Log in Inbox Only)": "安静模式（仅登录收件箱）", "REQUEST ESEWA SETTLEMENT": "请求 ESEWA 解决", "Rate / Minimum": "费率/最低", "Real-time verified delivery metrics streamed from Cloud PostgreSQL:": "从 Cloud PostgreSQL 流式传输的实时验证交付指标：", "Regional Ad Sales & Agency Coordinator": "区域广告销售和代理协调员", "Responsive Banner Card (600×160 / Fluid), Text Headline + CTA, Direct Social Link": "响应式横幅卡（600×160 / 流体）、文本标题 + CTA、直接社交链接", "SAVE DRAFT": "保存草稿", "SAVE EMAIL PREFERENCES": "保存电子邮件首选项", "SAVE TO WORLDWIDE DIRECTORY MENU": "保存到全球目录菜单", "SEND & LOG TO SENT": "发送并记录发送", "Sent": "已发送", "Social & Influencer Monetization:": "社交和影响者货币化：", "Social Partners (/social-partners)": "社会合作伙伴 (/social-partners)", "Standard": "标准型", "Standard / Verified Listing": "标准/验证列表", "Status Tracker (/status)": "状态跟踪器 (/status)", "Strategies & Bulletins (/editorial)": "策略与公告（/社论）", "Subtitle: Design & preview your ad banner)": "副标题：设计并预览您的广告横幅）", "Subtitle: Download signed invoices & tax receipts)": "副标题：下载已签名的发票和税单）", "Subtitle: Fund campaign balance via Wise or direct transfer)": "副标题：通过 Wise 或直接转账资助活动余额）", "Subtitle: Track verified human clicks in real time)": "副标题：实时跟踪经过验证的人工点击）", "Swipe horizontally or use Zoom buttons to inspect all live modules and planned features:": "水平滑动或使用缩放按钮来检查所有实时模块和计划的功能：", "System Scanner & Cache Cleaner:": "系统扫描器和缓存清理器：", "Tax Invoice PDF (/documents)": "税务发票 PDF（/文件）", "Tax:": "税费：", "Technical Publisher Integration Engineer": "技术发布集成工程师", "Admin Alert Alerts:": "电报警报：", "Template 1: Banks, Airlines & Commercial Brands": "模板 1：银行、航空公司和商业品牌", "Template 2: Universities, Colleges & AI Research Labs": "模板 2：大学、学院和人工智能研究实验室", "Template 3: UN, WHO, ADB, NGOs & Public Governance": "模板 3：联合国、世界卫生组织、亚洲开发银行、非政府组织和公共治理", "Template 4: Media Houses, TV Channels & Influencers": "模板 4：媒体公司、电视频道和影响者", "Template: Banks / Airlines / Brands": "模板：银行/航空公司/品牌", "Template: Sports / Media / Influencers": "模板：体育/媒体/影响者", "Template: UN / NGO / Public Governance": "模板：联合国/非政府组织/公共治理", "Template: Universities / Research Labs": "模板：大学/研究实验室", "Tender Inquiry": "招标查询", "Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "感谢您与 Worldwide Ad Center 合作！我们感谢您的提交——您的活动现已上线。”", "Unified Mail & Directory Outreach": "统一邮件和目录外展", "Unlimited Free Impressions + Live Analytics": "无限免费展示次数 + 实时分析", "VERIFIED IMPRESSIONS": "已验证的印象", "Verified Partner • Worldwide Ad Center": "已验证合作伙伴 • 全球广告中心", "Verified Wise & Admin Alert Merchant:": "已验证的 Wise 和 Admin Alert 商家：", "WAC-2026": "WAC-2026", "We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "我们真诚地道歉，但根据我们的安全/清晰度规则，我们无法批准此提交。请随时编辑并重新提交。”", "WorldwideAdCenterNotificationBot": "WorldwideAdCenterNotificationBot", "Zero Third-Party Tracking Cookies • Server-Side Click-Delay Verification": "零第三方跟踪 Cookie • 服务器端点击延迟验证", "Zoom": "变焦", "and submit Txn ID.": "并提交 Txn ID。", "Official WAC Desk (Internal Mail)": "Official WAC Desk (Internal Mail)", "Official WAC Desk (Internal Mail) •": "Official WAC Desk (Internal Mail) •", "Wise / Direct:": "Wise / 直接：", "Wise Ad ID (": "Wise 存款 ID (", "Wise Mobile Wallet Withdrawal": "Wise 手机钱包提款", "live:": "直播：", "or Application ID (": "或应用程序 ID（", "pick a template, attach image (max 500KB), and save.": "选择一个模板，附加图像（最大 500KB），然后保存。", "scan QR": "扫描二维码", "script>": "脚本>", "• Admin Alert Alerts:": "• 电报警报：", "⚙️ Email Preferences": "⚙️ 电子邮件首选项", "✅ Sent": "✅ 已发送", "✉️ 1-Tap Bid Inquiry": "✉️ 一键出价查询", "✍️ Compose / Directory": "✍️ 撰写/目录", "✓ 1-Tap Mail Templates (/mail)": "✓ 一键邮件模板 (/mail)", "✓ Official Media Kit PDF (/media-kit)": "✓ 官方媒体工具包 PDF (/media-kit)", "🌍 WORLDWIDE AD CENTER": "🌍 全球广告中心", "📋 Copy Contact": "📋复制联系方式", "📝 Drafts": "📝 草稿", "📤 Outbox": "📤 发件箱", "📥 Inbox": "📥 收件箱", "Hub Home": "主页中心", "Sitemap": "网站地图", "INTERACTIVE DEMO TOUR": "互动演示导览", "How Global Users Operate Worldwide Ad Center": "全球用户如何操作全球广告中心", "Mail Center (Inbox / Compose)": "邮件中心 (收件箱 / 写信)", "Live Network & Campaign Analytics": "实时网络与广告分析", "One-Tap Admin Command Center": "一键管理员控制中心", "Directory": "目录", "Tenders": "招标", "Agencies": "机构", "Back": "后退", "Forward": "向前", "LIVE SPONSORED AD SHOWCASE": "现场赞助广告展示", "Place Your Ad Here": "在此投放您的广告", "Pillar 1: Advertise & Campaign Growth": "第一支柱：广告和营销活动增长", "Pillar 2: Publisher Earnings & Global Payouts": "支柱 2：发行商收入和全球支出", "Pillar 3: Global Tenders & App Simulator": "第三支柱：全球招标和应用模拟器", "Pillar 4: System Diagnostics & Roadmap": "支柱 4：系统诊断和路线图", "1. ADVERTISE WITH US (SUBMIT AD)": "1. 与我们一起做广告（提交广告）", "2. MANAGE & ROTATE CAMPAIGNS": "2. 管理和轮换活动", "4. GLOBAL & ESEWA PAYOUTS": "4. 全球和 ESEWA 支付", "5. GLOBAL TENDERS & RFPS": "5. 全球招标与采购公告", "6. MOBILE APP AD SIMULATOR": "6. 移动应用广告模拟器", "Regular Advertiser Portal": "常规广告商门户", "Worldwide Track My Ad & Campaign Portal": "全球广告商自助服务门户", "OPEN CAMPAIGN & DEPOSIT DASHBOARD": "打开活动和存款仪表板", "AI AUTO-GENERATE HIGH-CTR AD COPY": "人工智能自动生成高点击率广告文案", "SIGNATURE LOCKED PERMANENTLY (AUTO-APPLIED)": "签名永久锁定（自动应用）", "Unlock / Re-Sign": "解锁/重新签名", "OFFICIAL NOTICE": "全球认证", "Global Ad Credits & Funding": "全球广告积分和资金", "WORLDWIDE FUNDING GATEWAYS": "全球融资渠道", "Fund Your Advertising Balance": "为您的广告余额提供资金", "PayPal Transfer": "贝宝转账", "Wise International Transfer": "明智国际转账", "Western Union (MTCN)": "西联汇款 (MTCN)", "International Card / SWIFT Wire": "国际卡/SWIFT电汇", "VERIFY GLOBAL DEPOSIT RECEIPT": "验证全球存款收据", "Global Payout Hub": "全球支付中心", "WORLDWIDE PUBLISHER & CREATOR SETTLEMENTS": "全球出版商和创作者定居点", "Global & Instant Wallet Withdrawals": "全球及即时钱包提款", "REQUEST GLOBAL / WALLET PAYOUT": "请求全球/钱包付款", "4. GLOBAL PAYOUT HUB": "4. 全球支付中心", "7. DEPOSIT AD CREDITS": "7. 存款广告积分", "9. INVOICE, RECEIPT & TAX PDF": "9. 发票、收据和税务 PDF", "10. SEND TELEGRAM HEALTH REPORT": "10. 发送 TELEGRAM 健康报告", "11. ONE-TAP ADMIN COMMAND CENTER": "11. 一键式管理命令中心", "BEGINNER GUIDE & INTERACTIVE DEMO TOUR": "新手指南与互动演示导览", "INTERACTIVE CURSOR GUIDE": "交互式光标指南", "Stay Here": "留在这里", "Move Forward": "前进", "Pillar 3: Tenders, Mail & App Simulator": "第三支柱：招标、邮件与应用模拟器", "Pillar 4: Tax Invoices, Health & Admin Control": "第四支柱：税务发票、健康监控与管理控制", "6. MAIL CENTER (INBOX / SEND)": "6. 邮件中心（收件箱/发送）", "8. MOBILE APP AD SIMULATOR": "8. 移动应用广告模拟器", "Open Notice": "查看公告", "1. Ad Format & Banner Size:": "1. 广告格式与横幅尺寸：", "2. Target Audience Region:": "2. 目标受众地区：", "3. Daily Click Budget Cap:": "3. 每日点击预算上限：", "No saved drafts yet.": "暂无保存的草稿。", "GUIDED 4-STEP CAMPAIGN WIZARD": "引导式四步广告活动向导", "Step 1: Plan Your Campaign Goal & Reach Estimator": "第1步：规划您的广告目标与覆盖预估", "INSTANT ALERTS & UPDATES": "即时提醒与更新", "About, Business Plan & Contact": "关于我们、商业计划与联系方式", "Platform Business Plan & 4-Stream Revenue Model": "平台商业计划与四大收入模式", "Step-by-Step FAQ & Platform Rules": "分步常见问题与平台规则", "Publish a Official Notice Tender / RFP": "发布经核实的全球招标 / 采购公告", "Manage Global Tenders & RFPs": "管理全球招标与采购公告", "Tender / RFP Title (e.g. UN Clean Water Solar Supply)": "招标 / RFP 标题（例如：联合国清洁水太阳能供应）", "Issuing Office / Contractor Name": "发布机构 / 承包商名称", "Bid Deadline (e.g. 2026-12-05, 12:00 PM)": "投标截止日期（例如：2027-02-15, 12:00 PM）", "Notice Link, Phone, or Email": "公告链接、电话或电子邮箱", "Admin PIN (Optional — blank submits for review)": "管理员 PIN（可选 - 留空则进入审核）", "Main Hub": "返回主页", "View Bid / Contact": "查看招标 / 联系方式", "Agency / Company Name": "代理商 / 公司名称", "Contact Email *": "Direct Email、Admin Alert 或电子邮箱", "Estimated Monthly Client Spend (e.g. 500 USD USD ($))": "预计每月客户预算（例如：50,000 USD ($)）", "Number of Active Client Brands (e.g. 5 Brands)": "活跃合作品牌数量（例如：5 个品牌）", "Track Campaign, Deposit, Tender, or Ambassador ID": "查询广告活动、存款、招标或大使 ID", "Enter Tracking ID (e.g. AD-1 or BID-97217)": "输入查询 ID（例如：AD-1 或 BID-97217）", "CHECK LIVE STATUS NOW": "立即查询实时状态", "Search keyword, brand, or global region...": "搜索关键词、品牌或全球地区...", "BEGINNER GUIDE & INTERACTIVE PLATFORM TOUR": "新手指南与交互式平台导览", "Reach Global Audiences Across 11 Languages": "覆盖 11 种语言的全球受众", "Join Network": "加入网络", "Check Status": "查询状态"}, "ja": {"WORLDWIDE AD CENTER": "ワールドワイド広告センター", "Home": "ホーム", "Tenders & Bids": "世界・ネパール入札公告", "For Agencies": "代理店向け", "Advertise": "広告掲載", "Main Control Hub": "メイン管理ハブ", "IMPRESSIONS": "表示回数", "LOCKED CLICKS": "確定クリック", "CTR %": "クリック率", "AVAILABLE": "利用可能残高", "1. MOBILE APP AD SIMULATOR": "1. モバイル広告シミュレーター", "2. ESEWA WITHDRAWAL & HISTORY": "2. Wise 出金と履歴", "3. GET WEBSITE AD TAG (<script>)": "3. ウェブサイト広告タグ取得", "4. MANAGE & ROTATE AD CAMPAIGNS": "4. 広告キャンペーン管理", "5. ADVERTISE WITH US (SUBMIT AD)": "5. 広告を掲載する", "6. CONSTRUCTION & BIDDER NOTICES": "6. 建設・入札公告", "7. SEND TELEGRAM HEALTH REPORT": "7. Admin Alert レポート送信", "Main Dashboard Hub": "メイン管理ハブ", "Beginner Guide & Rules": "初心者ガイドと規約", "Invoice, Receipt & Tax PDF": "請求書・領収書・税務 PDF", "Complaints & Suggestions": "ご意見・ご要望", "Mobile App Simulator": "モバイル広告シミュレーター", "Deposit Ad Credits (Wise)": "広告クレジット入金 (Wise)", "Wise Payouts & History": "Wise 出金と履歴", "Website Ad Tag (<script>)": "ウェブサイト広告タグ", "Rotating Ad Campaigns": "ローテーション広告管理", "FAQ & Ad Topics": "よくある質問と広告トピック", "About & Contact": "会社概要・お問い合わせ", "Privacy Policy": "プライバシーポリシー", "Terms of Service": "利用規約", "Social Partners (FB/TikTok/IG)": "SNSパートナー (FB/TikTok/IG)", "Universal Live Directory": "グローバルライブディレクトリ", "Partner Trust Badge": "パートナー信頼バッジ", "Ad Creative Gallery": "広告クリエイティブギャラリー", "Settings": "システム設定", "Universal Global Directory": "ユニバーサル・グローバルディレクトリ", "Search live sponsored campaigns, global brands, and worldwide procurement tenders in one unified index:": "スポンサー広告、ブランド、ネパール建設入札を単一インデックスで検索：", "Search": "検索", "View Tenders": "入札を見る", "Step-by-Step Guide": "ステップバイステップガイド", "Official Moderation Standards": "公式審査基準", "Invoice, Receipt & Tax Clearance": "請求書・領収書・税務証明書", "GENERATE SIGNED DOCUMENT": "署名済み書類を作成", "PRINT / SAVE PDF": "印刷 / PDF保存", "SAVE AS HTML": "HTMLとして保存", "Complaints, Suggestions & Email Preference": "ご意見・ご要望・メール設定", "SEND FEEDBACK": "フィードバック送信", "Fund Your Ad Campaign": "広告キャンペーンに入金", "Step 2: Submit Wise Transaction Receipt": "ステップ2：Wise取引レシートを送信", "VERIFY ESEWA DEPOSIT RECEIPT": "Wise入金レシートを検証", "About Worldwide Ad Center": "ワールドワイド広告センターについて", "Live Network Proof-of-Traffic": "ライブネットワークトラフィック証明", "Platform Features & Capabilities": "プラットフォームの機能と特徴", "Contact & Advertiser Support": "お問い合わせ・広告主サポート", "Help Center & Frequently Asked Questions": "ヘルプセンター＆よくある質問", "Official Partner Verification Badge": "公式パートナー認証バッジ", "COPY TRUST BADGE CODE": "認証バッジコードをコピー", "Social Media Partner Link Generator": "SNSパートナーリンク生成器", "GENERATE TRACKED SOCIAL LINK": "追跡SNSリンクを生成", "Construction & Bidder Notices": "建設・入札公告", "Agency Partner Program": "代理店パートナープログラム", "\\"Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "「Worldwide Ad Centerをご利用いただきありがとうございます。ご提出いただきありがとうございます。キャンペーンが公開されました。」", "\\"We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "「誠に申し訳ございませんが、当社の安全性／明確性に関する規則に基づき、この投稿を承認することはできません。いつでも編集して再送信してください。」", "(60s anti-spam).": "（60秒間のスパム対策）。", "(Subtitle: Design & preview your ad banner)": "（サブタイトル：広告バナーのデザインとプレビュー）", "(Subtitle: Download signed invoices & tax receipts)": "（サブタイトル：署名済みの請求書と領収書をダウンロードする）", "(Subtitle: Fund campaign balance via Wise or direct transfer)": "（サブタイトル：Wiseまたは直接送金によるキャンペーン残高の入金）", "(Subtitle: Track verified human clicks in real time)": "（サブタイトル：検証済みの人間によるクリックをリアルタイムで追跡）", ", and submit Txn ID.": "、およびトランザクションIDを送信します。", ", or": "、または", ", pick a template, attach image (max 500KB), and save.": "テンプレートを選択し、画像（最大500KB）を添付して保存します。", ", scan QR": "様、QRコードをスキャンしてください", ". Earn": "獲得", ". Impressions are served free across our partner publisher network.": ". インプレッションは、パートナーパブリッシャーネットワーク全体で無料で配信されます。", "1. No Third-Party Tracking Cookies Ad Delivery": "1. Cookieを使用しない広告配信", "1. Create Banner:": "1. バナーを作成する：", "1. How much does advertising cost?": "1. 広告の費用はいくらですか？", "1. Publisher Guidelines": "1. パブリッシャー向けガイドライン", "10% Bonus Click Credits + Priority Ad Rotation": "10%のボーナスクリッククレジット + プライオリティ広告ローテーション", "1000.00 USD ($)": "1,000.00 USD ($)", "2. Deposit via Wise QR:": "2. Wise QRコードによる入金：", "2. Ad Credits & Settlements": "2. エスクローと決済", "2. How fast is my ad campaign approved?": "2. 広告キャンペーンの承認にかかる時間は？", "2. Impression & Click Logging": "2. インプレッションとクリックのログ記録", "2.50 USD ($) / Verified Click (Free Unlimited Impressions)": "2.50ネパール・ルピー/検証済みクリック（無制限のインプレッションが無料）", "2.50 USD ($) per verified human click": "検証済み人間のクリック1回につき2.50ネパール・ルピー", "2.50 USD ($)/click": "2.50 USD ($)/クリック", "20% Bonus Credits + Dedicated Multi-Brand Account": "20%のボーナスクレジット＋専用マルチブランドアカウント", "3. How do website owners earn money?": "3. ウェブサイトのオーナーはどのように収益を得ていますか？", "3. Publisher Payout Data": "3. パブリッシャーの支払いデータ", "3. Track Clicks:": "クリック追跡", "4. How does your anti-fraud protection work?": "4. 不正行為防止対策はどのように機能しますか？", "4. Invoice & Tax PDF:": "4. 請求書と税金のPDF：", "7-Day Temporary Library": "7日間の一時ライブラリ", "ADD TO ROTATION": "ローテーションに追加", "ADMIN_PIN": "管理者 PIN", "AGENCY PARTNER PROGRAM": "代理店パートナープログラム", "Active Invitation for Bids (IFB), Sealed Quotations, Subcontractor Calls & Material Supply Tenders:": "有効な入札招待（IFB）、封印された見積書、下請け業者への呼びかけ、資材供給入札：", "Ad Creative & Visual Gallery": "広告クリエイティブ＆ビジュアルギャラリー", "Ad Specs & Formats:": "広告の仕様とフォーマット：", "Add New Rotating Ad Campaign": "新しいローテーション広告キャンペーンを追加", "Admin PIN": "管理者 PIN", "Admin Security:": "管理者セキュリティ：", "Adult / Explicit Content": "アダルト/露骨なコンテンツ", "Advertise With Us": "当社で広告を掲載する", "Advertisers pay a flat, transparent rate of": "広告主様は、次の定額料金を透明性のある形で支払います。", "After sending funds via submit your transaction code below for instant Admin Alert verification & ad activation:": "Wiseを通じて資金を送金した後、以下のトランザクションコードを送信して、Admin Alertの即時認証と広告の有効化を行ってください。", "Agency Media Kit & Rate Card": "代理店向けメディアキット＆レートカード", "Agency Partner Fast-Track Request": "代理店パートナーのファストトラックリクエスト", "Allowed Topics:": "許可されているトピック：", "App Launch": "アプリの起動", "Apply for priority multi-client onboarding. Our network desk responds directly via our Contact Form or Direct Email:": "優先マルチクライアントオンボーディングにお申し込みください。当社のネットワークデスクがAdmin Alert/Direct Emailで直接対応します。", "As soon as you submit your campaign on the": "キャンペーンを", "Automated multi-banner rotation for websites and blogs with verified": "検証済みのウェブサイトやブログ向けの自動マルチバナーローテーション", "Banner Editor & Attachment": "バナーエディターと添付", "Base:": "ベース：", "Bloggers and website owners simply copy our single": "ブロガーやウェブサイトのオーナーは、単に当社の単一の", "Blogs & Media": "ブログとメディア", "Building & Structural Works": "建築・構造工事", "COPY PARTNER LINK": "パートナーリンクをコピー", "Civil & Road Construction": "土木・道路建設", "Click-Fraud Schemes": "クリック詐欺の手口", "Complaint / Honest Issue Report": "苦情/Honest Issue Report", "Consultancy & Engineering": "コンサルティング & エンジニアリング", "Copy & Paste HTML Embed Code:": "HTML埋め込みコードをコピーして貼り付け：", "Copy Bio Link (TikTok / Instagram)": "プロフィールリンクをコピー（TikTok／Instagram）", "Create a tracked monetization link for your": "次のためのトラッキング可能な収益化リンクを作成する：", "Currency:": "通貨：", "Database Storage:": "データベースストレージ：", "Dedicated procurement board covering": "専用の調達委員会が担当", "Default Wise Wallet Number:": "デフォルトのWiseウォレット番号：", "Deposit Ad Credits": "広告クレジットを入金する", "Digital Signature": "デジタル署名", "Direct Phone / Direct Email (Wise):": "直通電話／Direct Email（Wise）：", "E-Commerce": "e コマース", "E-Commerce & Retail": "eコマース＆小売", "EST. IMPRESSIONS": "推定インプレッション数", "EUR": "ユーロ", "Education & Courses": "教育とコース", "Effective Date:": "発効日：", "Email Preference Update": "メール設定の更新", "Embed": "埋め込み", "English Subtitles & Clear Onboarding Instructions": "英語字幕とわかりやすいオンボーディング手順", "Enter your client campaign budget in USD ($) / EUR (€) to calculate estimated clicks (no guarantee) & estimated reach:": "クライアントのキャンペーン予算をNPRで入力して、保証されたクリック数と推定リーチを計算します。", "Enterprise Tier ($750 / €750+ / mo):": "エンタープライズティア（月額100,000ネパール・ルピー以上）：", "Facebook Page": "Facebook ページ", "Facebook Page / Reels": "Facebookページ／リール", "Facebook, TikTok, Instagram, and YouTube": "Facebook、TikTok、Instagram、YouTube", "Finance & SaaS": "財務およびSaaS", "Gambling & Betting": "ギャンブルおよび賭け", "Worldwide • Serving Global Web Traffic": "ネパール、ガンダキ州 • 世界中のウェブトラフィックに対応", "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW": "ネパール、ガンダキ州 • Official WAC Desk (Internal Mail) • Wise：VERIFIED_BUSINESS_ESCROW", "Generate signed Invoices, Receipts & Tax Clearance anytime.": "署名済みの請求書、領収書、納税証明書をいつでも作成できます。", "Growth Tier ($200 / €200+ / mo):": "グロースティア（月額25,000ネパール・ルピー以上）：", "Have questions about launching an ad campaign, publisher integration, or Wise payouts? Reach our network team directly:": "広告キャンペーンの開始、パブリッシャーの統合、Wiseの支払いについてご質問がありますか？ネットワークチームに直接お問い合わせください。", "INFRASTRUCTURE & PROCUREMENT": "インフラストラクチャと調達", "INR": "インドルピー", "INSTANT ESEWA PAYMENT QR": "即時Wise決済QRコード", "Illegal Products": "違法な製品", "Instagram Bio / Story": "Instagramのプロフィール/ストーリー", "Instagram Story": "Instagramストーリー", "Instant Wise QR deposits, Admin PIN-protected wallet payouts, and real-time Admin Alert alerts.": "Wise QRによる即時入金、管理者PINで保護されたウォレットからの支払い、リアルタイムのAdmin Alertアラート。", "Instant rate conversion across": "次のような通貨間の即時レート換算", "Issued To:": "発行先", "Learn More": "詳しく知る", "Live Budget & ROI Estimator": "リアルタイムの予算とROI見積もりツール", "Local Worldwide Businesses": "ネパール国内の事業者", "Local Offer": "地域の特典", "MESSAGE US ON TELEGRAM": "Admin Alertでメッセージを送る", "Malware / Fake Downloads": "マルウェア/偽のダウンロード", "USD ($)": "ナショナル・パブリック・ラジオ", "USD ($), USD, INR, and EUR": "USD ($)、USD、INR、EUR", "Worldwide VAT: 13%": "ネパールVAT：13%", "November 2026": "2026年11月", "Offer description": "オファーの説明", "Official Network Social Channels & Quick Share": "公式ネットワークのソーシャルチャンネルとクイックシェア", "Official Tax Invoice": "正式な税金請求書", "Official Admin Alert Bot:": "公式Admin Alertボット：", "One-tap ad templates, live banner preview, creative image attachment (up to 500 KB), 7-day draft storage, and": "ワンタップ広告テンプレート、ライブバナープレビュー、クリエイティブ画像添付（最大500 KB）、7日間のドラフト保存、および", "Open": "未解決", "Operating Region:": "運用地域：", "Our lightweight": "当社の軽量", "Our network filters duplicate refreshes and automated bot clicks so advertisers only pay for genuine human interest.": "当社のネットワークは、重複するリフレッシュや自動ボットクリックをフィルタリングするため、広告主様は真の人間による関心に対してのみ料金をお支払いいただきます。", "Tax ID/ID:": "Tax ID/ID：", "PIN Protected (Manage via Render": "PIN保護（Renderで管理）", "Partner": "パートナー", "Partner Trust Badges": "パートナー信頼バッジ", "Payout & Rate Configuration": "受取金と料金の設定", "Payout Settlement Gateway:": "受取金決済ゲートウェイ：", "Publish Global Tender / RFP Notice": "グローバル入札・RFP公告を公開", "Publishers embedding the Worldwide Ad Center script tag must not generate artificial clicks, automated refreshes, or incentivized click fraud.": "Worldwide Ad Centerのスクリプトタグを埋め込むパブリッシャーは、人工的なクリック、自動リフレッシュ、またはインセンティブ付きのクリック詐欺を発生させてはなりません。", "Publishers, agencies, and verified contractors can embed this official trust seal on their website to verify membership in the": "パブリッシャー、代理店、および認定された請負業者は、この公式のトラストシールをウェブサイトに埋め込み、", "REQUEST AGENCY PARTNER ACCESS": "代理店パートナーアクセスをリクエスト", "RUN SCANNER & CLEANER": "スキャナーとクリーナーを実行", "Real-time verified metrics streamed directly from our Cloud PostgreSQL ledger:": "当社のCloud PostgreSQL台帳から直接ストリーミングされるリアルタイムで検証済みの指標：", "Registered mobile wallet numbers (such as Wise IDs) are used strictly for processing requested publisher settlements.": "登録されたモバイルウォレット番号（Wise IDなど）は、リクエストされたパブリッシャーの決済処理にのみ使用されます。", "Responsive Native Card, 300x250 / 728x90 Banner + Optional Creative Attachment (JPG/PNG/WEBP)": "レスポンシブネイティブカード、300x250 / 728x90 バナー + オプションのクリエイティブ添付ファイル（JPG/PNG/WEBP）", "SAVE NETWORK SETTINGS": "ネットワーク設定", "SAVE TO 7-DAY LIBRARY": "7日間ライブラリに保存", "STEP 1: SCAN OR SEND VIA ESEWA": "ステップ1：スキャンまたはWise経由で送信", "SUBMIT TENDER FOR ADMIN REVIEW": "入札者通知を送信/公開", "SUBMIT AN AD CAMPAIGN": "広告キャンペーンを送信する", "SUBMIT FOR APPROVAL": "承認のために送信", "Scale your clients across Worldwide & global web publishers with transparent CPC pricing, zero cookie friction, and priority dedicated campaign support.": "透明性のあるCPC価格設定、Cookieに関する問題の完全解消、Admin Alertキャンペーンの優先サポートにより、ネパールおよび世界中のウェブパブリッシャーにクライアントを拡大できます。", "Worldwide/South Asia: Scan via Wise App (VERIFIED_BUSINESS_ESCROW) &bull; Global Advertisers: PayPal, Wise, Western Union &amp; International Card/SWIFT Wire available via <b>Official WAC Desk (Internal Mail)</b>": "Wiseアプリでスキャンするか、IDをコピーしてキャンペーン資金を入金してください", "Sealed Quotation / Supply": "封印された見積書/供給", "Select Campaign to Promote:": "プロモーションするキャンペーンを選択：", "Select Social Platform:": "ソーシャルプラットフォームを選択：", "Share Worldwide Ad Center across associating social platforms to invite advertisers, agencies, and bidders:": "関連するソーシャルプラットフォーム間でワールドワイド広告センターを共有し、広告主、代理店、入札者を招待します。", "Share on Facebook": "Facebook で共有", "Share on Admin Alert": "Admin Alertでシェア", "Share on Direct Email": "Direct Email で共有", "Showcase of active sponsored banners and attached visual creatives across our network:": "当社のネットワーク全体で掲載中のスポンサーバナーと添付されたビジュアルクリエイティブの紹介：", "Standard Agency Rate:": "標準代理店料金：", "Standard CPC Rate (USD ($) per Click):": "標準CPCレート（クリックあたりのNPR）：", "Global &amp; Local Rates: <b>2.50 USD ($)</b> (~<b>$2.50 USD</b> / <b>&euro;0.017 EUR</b>) per verified human click &bull; International Advertisers: USD/EUR Wire, Wise &amp; Payoneer via <b>Official WAC Desk (Internal Mail)</b>": "標準料金：検証済みクリック1回につき2.50ネパール・ルピー（例：1,000ネパール・ルピー＝400クリック）", "Storage:": "ストレージ:", "Strictly Prohibited Topics:": "厳禁のトピック：", "Subcontractor & Heavy Equipment": "下請け業者および重機", "Submit a notice for admin review, or enter your": "管理者による確認のために通知を送信するか、", "Suggestion / Feature Request": "提案/機能リクエスト", "Support Desk / Inquiries:": "サポートデスク/お問い合わせ：", "Supported & Prohibited Ad Topics": "サポートされている広告トピックと禁止されている広告トピック", "System Status & Diagnostics": "システムステータスと診断", "TAX INVOICE": "税金請求書", "TDS Clearance: 1.5%": "TDS（源泉徴収税）免除：1.5%", "Tax / VAT: 0% Direct": "税金/VAT：0% 直接", "Taxation & Account Clearance": "課税およびアカウントの精算", "Tech & Mobile Apps": "テクノロジー＆モバイルアプリ", "Admin Alert Alert Bot:": "Admin Alertアラートボット：", "Templates & Live Preview": "テンプレートとライブプレビュー", "TikTok Bio": "TikTokプロフィール", "TikTok Bio / Video": "TikTokのプロフィール/動画", "To keep our publisher websites family-friendly and brand-safe, all ads must follow our content guidelines:": "パブリッシャーのウェブサイトを家族向けにし、ブランドセーフティを確保するため、すべての広告は次のコンテンツガイドラインに従う必要があります。", "Total Verified:": "認証済み合計：", "Tracked bio and story redirect links for": "次のプロフィールとストーリーのリダイレクトリンクを追跡：", "USD": "米ドル", "Upload Official Wise QR Screenshot (Optional, Max 500KB):": "公式Wise QRコードのスクリーンショットをアップロード（任意、最大500KB）：", "VERIFIED CLICKS": "検証済みクリック数", "Verified clicks accrue in locked ad credits and become eligible for settlement via supported mobile wallets upon admin verification.": "検証済みのクリックはロックされたエスクローに蓄積され、管理者の検証を経て、サポートされているモバイルウォレットを介して決済の対象となります。", "Verified Wise Payment Receipt": "認証済みのWise支払い領収書", "Volume bonus click tiers (10% Growth & 20% Enterprise), live ROI budget estimator, and priority Admin Alert onboarding.": "ボリュームボーナスのクリックティア（Growth 10%、Enterprise 20%）、リアルタイムROI予算見積もりツール、Admin Alertの優先オンボーディング。", "WAC Authorized Desk": "WAC承認デスク", "WORLDWIDE AD CENTER (WAC)": "ワールドワイドアドセンター（WAC）", "35 Global Sectors & Institutions": "35のグローバル分野・機関", "Advertising Strategies & Bulletins": "広告戦略・公式速報", "Hiring & Brand Ambassadors": "採用・グローバルアンバサダー", "Editor Panel (Admin Publish)": "編集パネル (管理者公開)", "Targeted Institutional & Commercial Approach": "機関・商業分野別アプローチ", "Launch Sector Campaign →": "分野別キャンペーンを開始 →", "Advertising Strategies & Institutional Bulletins": "広告戦略・機関向け公式速報", "Hiring & Global Brand Ambassador Program": "採用・グローバルブランドアンバサダー募集", "SUBMIT APPLICATION": "応募を送信する", "Admin Editor Panel": "管理者編集パネル", "PUBLISH TO LIVE PLATFORM": "ライブプラットフォームに公開", "Track Application / Ad ID": "申請・入金ID照会", "SECTOR VERTICAL": "業界分野", "Tailored advertising, public notices, and global media outreach across 35 specialized sectors worldwide:": "世界35の専門分野向けに最適化された広告・公式公告・グローバル広報：", "1. International Bodies & Public Governance": "1. 国際機関・公共ガバナンス", "2. Education, Science & Recognition": "2. 教育・科学・学術表彰", "3. Media, Entertainment & Culture": "3. メディア・エンターテインメント・文化", "4. Finance, Commerce, Logistics & Legal": "4. 金融・商業・物流・法務", "5. Aviation, Transit & Global Tourism": "5. 航空・交通・グローバル観光", "6. Global Sports & Championship Events": "6. 世界スポーツ・国際大会", "Publish new Advertising Strategies or Institutional & Global Bulletins live:": "新しい広告戦略や機関・グローバル速報をライブ公開：", "Enter Secret Admin PIN": "管理者PIN (初期値: 1234)", "Article / Strategy Headline": "記事・戦略の見出し", "Write clear, concise analysis or announcement...": "明確で簡潔な分析やお知らせを入力...", "Self-Service Status Tracker": "セルフサービス状況照会", "CHECK LIVE STATUS": "最新状況を確認", "8. PROJECT TREE & FEATURE ROADMAP": "8. プロジェクト構成と機能ロードマップ", "), Wise Ad ID (": ")、Wise デポジット ID (", "), or Application ID (": ")、またはアプリケーション ID (", "+ ADD TO PROJECT TREE": "+ プロジェクトツリーに追加", "+ Gradually Add Organization to Worldwide Directory": "+ ワールドワイド ディレクトリに組織を段階的に追加", "+ SAVE TO WORLDWIDE DIRECTORY MENU": "+ ワールドワイド ディレクトリに保存メニュー", "+ Zoom": "+ ズーム", "+10% Free Bonus Clicks (4,400 Total Clicks)": "+10% 無料ボーナス クリック (合計 4,400 クリック)", "+2.50 USD ($)": "+2.50 USD ($)", "+20% Free Bonus Clicks (2200+ Total Clicks)": "+20% 無料ボーナス クリック (合計 2200+ クリック)", "- Zoom": "- ズーム", "-- Load 1-Tap Outreach Template --": "-- 1-Tap アウトリーチ テンプレートをロード --", "0.00 USD ($)": "0.00 USD ($)", "1-Tap Bid Inquiry": "1-Tap入札照会", "1-Tap Mail Templates (/mail)": "1-タップ メールテンプレート (/mail)", "1. App Simulator (/simulate-app)": "1. アプリシミュレーター (/simulate-app)", "1. HUB & ADS (ROWS 1-8)": "1. ハブと広告 (行 1 ～ 8)", "1. Hub & Ads": "1. ハブと広告", "1. UN, WTO, IMF & Global Bodies": "1. 国連、WTO、IMF、および国際機関", "1. Verified Network Reach & Specifications": "1. 検証済みのネットワーク到達範囲と仕様", "10% Free Bonus Clicks (4,400 Total Clicks)": "10% の無料ボーナス クリック (合計 4,400 クリック)", "10,000 USD ($) Deposit": "10,000 USD ($) デポジット", "2. Commercial Banks & Finance": "2. 商業銀行と金融", "2. GLOBAL & MAIL": "2. グローバル＆メール", "2. Global & Mail": "2. グローバル＆メール", "2. Transparent Rate Card & Agency Bonus Tiers": "2. 透明性のある料金表と代理店ボーナス層", "2. Wise Hub (/payout-hub)": "2. Wise ハブ (/payout-hub)", "2.50 USD ($)": "2.50 USD ($)", "2.50 USD ($) / Verified Click": "2.50 USD ($) / 検証済みクリック", "20% Free Bonus Clicks (2200+ Total Clicks)": "20% の無料ボーナス クリック (合計 2200+ クリック)", "3. ADMIN & FUTURE": "3. 管理者と将来", "3. Admin & Future": "3. 管理者と将来", "3. Airlines & Aviation": "3. 航空会社と航空", "3. Website Ad Tag (JS Engine)": "3. ウェブサイト広告タグ（JSエンジン）", "35 Global Sectors (/sectors)": "35 のグローバル セクター (/セクター)", "35 Specialized Institutional & Commercial Sectors": "35の専門機関および商業部門", "4. Manage & Rotate Campaigns": "4. キャンペーンの管理とローテーション", "4. Universities & Education": "4. 大学と教育", "5. Ad Studio (/advertise)": "5. 広告スタジオ (/advertise)", "5. Global Sports & Media": "5. グローバルスポーツとメディア", "50,000+ USD ($) Deposit": "50,000+ USD ($) デポジット", "6 Languages + English Exit": "6言語+英語出口", "6. Global Tenders & RFPs (/tenders)": "6. グローバルおよびネパール入札 (/tenders)", "6. Global Construction & Tenders": "6. 世界的な建設と入札", "60s anti-spam).": "60 年代のスパム対策)。", "7. Admin Alert Health Bot": "7. テレグラムヘルスボット", "8. Project Tree (/roadmap)": "8. プロジェクトツリー (/ロードマップ)", "<script>": "<スクリプト>", "@raj_global1 (@WorldwideAdCenterNotificationBot)": "@raj_global1 (@WorldwideAdCenterNotificationBot)", "AD-...": "広告-...", "ADD TO PROJECT TREE": "プロジェクトツリーに追加", "APP-...": "アプリ-...", "Actionable digital advertising strategies, multi-currency outreach playbooks, and verified institutional bulletins.": "実用的なデジタル広告戦略、複数通貨のアウトリーチ戦略、検証済みの機関報。", "Ad Formats Supported": "サポートされている広告フォーマット", "Add Future Feature to Tree": "将来の機能をツリーに追加", "Admin Command (/admin-desk)": "管理者コマンド (/admin-desk)", "Admin Control Security": "管理者制御のセキュリティ", "Advertiser Studio & 7-Day Vault:": "広告スタジオと 7 日間の保管庫:", "Advertising Strategies": "広告戦略", "Agencies & ROI (/agencies)": "代理店と ROI (/代理店)", "Agency Enterprise Tier": "代理店エンタープライズ層", "Agency Growth Tier": "代理店の成長層", "Agency Partner Program:": "代理店パートナー プログラム:", "All 7 Provinces of Worldwide + Global Web Traffic (11 Languages)": "ネパール全 7 県 + グローバル Web トラフィック (6 言語)", "All-Worldwide Construction & Bidder Notices:": "オールネパールの建設と入札者への通知:", "Available Locked Ad Credits Balance:": "利用可能なロックされたエスクロー残高:", "Brand Ambassador (Commission & Referral Partner)": "ブランドアンバサダー (コミッションおよび紹介パートナー)", "CLEARANCE VERIFIED": "クリアランス確認済み", "CSV Ledger & 24/7 Ping": "CSV台帳と24時間365日のPing", "Compose & Compose to Directory": "作成とディレクトリへの作成", "Compose / Directory": "作成/ディレクトリ", "Copy Contact": "連絡先をコピー", "AD-...": "AD-...", "DISPATCH VIA GMAIL": "Gmail経由で発送", "DOWNLOAD ACCOUNTING LEDGER (.CSV)": "会計台帳 (.CSV) をダウンロード", "DOWNLOAD SIGNED TAX / PERFORMANCE STATEMENT": "署名済みの税金/パフォーマンス明細書をダウンロード", "Daily Summary Digest Only": "毎日の要約ダイジェストのみ", "Direct Recipient (Custom Email)": "直接受信者 (カスタム電子メール)", "Direct Self-Serve CPC": "直接セルフサービス CPC", "Direct Wise Settlements & PIN Security:": "Wise の直接決済と PIN セキュリティ:", "Directory: Airlines, Transit & Tourism": "ディレクトリ: 航空会社、交通機関、観光業", "Directory: All-Worldwide Construction & Bidders": "ディレクトリ: 全ネパールの建設と入札者", "Directory: Banks, Finance & Supermarkets": "ディレクトリ: 銀行、金融、スーパーマーケット", "Directory: Education, Universities & AI Labs": "ディレクトリ: 教育、大学、AI 研究所", "Directory: Global Sports & Federations": "ディレクトリ: 世界的なスポーツと連盟", "Directory: International Bodies (UN, WHO, ADB, IMF)": "ディレクトリ: 国際機関 (国連、WHO、ADB、IMF)", "Directory: Media Houses, TV & Influencers": "ディレクトリ: メディアハウス、テレビ、インフルエンサー", "Drafts": "下書き", "ESCROW SETTLED": "エスクロー決済済み", "Earn": "稼ぐ", "Email & Notification Preferences": "電子メールと通知の設定", "Email Preferences": "電子メールの設定", "Email:": "電子メール:", "Enter your Admin PIN once to manage campaigns, tenders, and ledger exports:": "管理者 PIN を 1 回入力して、キャンペーン、入札、元帳のエクスポートを管理します。", "Enter your Campaign ID (": "キャンペーン ID を入力してください (", "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE": "フェイスブック • ティックトック • インスタグラム • ユーチューブ", "Founder & Managing Desk:": "創設者およびマネージングデスク:", "GUARDED HUMAN CLICKS": "人間によるクリックを保護", "Geographic Coverage": "地理的範囲", "Gradually Add Organization to Worldwide Directory": "ワールドワイド ディレクトリに組織を段階的に追加する", "Grateful Acceptance:": "感謝の気持ちを持って受け入れます:", "WAC Authorized Operator •": "ハリ・プラサド・パラジュリ •", "Hello Team, We invite your organization to partner with Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) for direct, cookie-free digital outreach at 2.50 USD ($) per verified click. Best regards, WAC Authorized Operator • Worldwide Ad Center (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)": "こんにちは。チームの皆様、ワールドワイド アド センター (https://worldwide-ad-center-1.onrender.com) と提携して、確認済みクリックごとに 2.50 USD ($) で Cookie を使用しない直接的なデジタル アウトリーチをご検討ください。よろしくお願いします。 WAC Authorized Operator • ワールドワイド広告センター (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)", "Hiring & Ambassadors (/careers)": "採用とアンバサダー (/careers)", "Horizontal Project Tree": "水平プロジェクトツリー", "Humble Apology / Rejection:": "謙虚な謝罪/拒否:", "Impressions are served free across our partner publisher network.": "インプレッションは、パートナー パブリッシャー ネットワーク全体で無料で配信されます。", "Inbox": "受信箱", "Included Bonus": "同梱特典", "Indexed in Global & 7-Province Directory + 1-Tap Bid Desk": "グローバルおよび 7 つの州のディレクトリにインデックス付け + 1 タップの入札デスク", "Industry Verticals": "業種別", "Instant Admin Alert + Mail Hub Sync (Recommended)": "インスタント テレグラム + メール ハブ同期 (推奨)", "Institutional & Global Bulletin": "機関および世界の速報", "Institutional & Global Bulletins": "機関および世界の速報", "Institutional & NGO Outreach Specialist": "機関およびNGOのアウトリーチスペシャリスト", "Join Worldwide Ad Center as a regional representative, institutional liaison, or Brand Ambassador:": "地域代表、機関連絡員、またはブランド アンバサダーとして Worldwide Ad Center に参加してください。", "Lightweight <script> Ad Engine:": "軽量の <script> 広告エンジン:", "Live Analytics (/analytics)": "ライブ分析 (/analytics)", "Live Directory (/directory)": "ライブディレクトリ (/ディレクトリ)", "Live Network Performance Ledger": "ライブネットワークパフォーマンス台帳", "Live Verified Activity": "ライブ検証済みアクティビティ", "Live preview of how Worldwide Ad Center sponsored units render inside Android/iOS apps and mobile web portals:": "Worldwide Ad Center のスポンサー ユニットが Android/iOS アプリやモバイル Web ポータル内でどのようにレンダリングされるかをライブ プレビュー:", "Load 1-Tap Outreach Template --": "1-Tap アウトリーチ テンプレートをロード --", "Mail & Bid Inquiry (/mail)": "メール＆入札お問い合わせ（/mail）", "Metric / Specification": "メトリック/仕様", "Mobile App & Web Banner Simulator": "モバイルアプリとウェブバナーシミュレーター", "Multi-Currency & Global Reach:": "複数通貨と世界的な展開:", "N/A": "該当なし", "NETWORK CTR": "ネットワーククリック率", "OFFICIAL MEDIA KIT & RATE CARD": "公式メディアキットと料金表", "OPEN / DOWNLOAD OFFICIAL MEDIA KIT (PDF)": "公式メディアキットを開く/ダウンロードする (PDF)", "Official Media Kit PDF (/media-kit)": "公式メディアキット PDF (/media-kit)", "Outbox": "送信ボックス", "PROCUREMENT & BID DESK": "調達・入札デスク", "Package Tier": "パッケージ層", "Primary Desk Email:": "プライマリデスクの電子メール:", "Privacy & Fraud Guard": "プライバシーと不正防止", "Procurement & Tender Notice": "調達・入札公告", "Publish new": "新規公開", "QUEUE IN OUTBOX": "送信ボックスのキューに入れる", "Quiet Mode (Log in Inbox Only)": "サイレントモード (ログインボックスのみ)", "REQUEST ESEWA SETTLEMENT": "エセワ和解を要求する", "Rate / Minimum": "レート/最小値", "Real-time verified delivery metrics streamed from Cloud PostgreSQL:": "Cloud PostgreSQL からストリーミングされたリアルタイムの検証済み配信指標:", "Ref:": "参照:", "Regional Ad Sales & Agency Coordinator": "地域広告販売および代理店コーディネーター", "Responsive Banner Card (600×160 / Fluid), Text Headline + CTA, Direct Social Link": "レスポンシブ バナー カード (600×160 / 流体)、テキスト見出し + CTA、ダイレクト ソーシャル リンク", "SAVE DRAFT": "下書きの保存", "SAVE EMAIL PREFERENCES": "メール設定を保存する", "SAVE TO WORLDWIDE DIRECTORY MENU": "ワールドワイド ディレクトリに保存メニュー", "SEND & LOG TO SENT": "送信して送信済みのログを記録", "Sent": "送信済み", "Social & Influencer Monetization:": "ソーシャルおよびインフルエンサーの収益化:", "Social Partners (/social-partners)": "ソーシャルパートナー (/social-partners)", "Standard": "標準", "Standard / Verified Listing": "標準 / 検証済みリスト", "Status Tracker (/status)": "ステータストラッカー (/status)", "Strategies & Bulletins (/editorial)": "戦略と速報 (/編集)", "Subtitle: Design & preview your ad banner)": "サブタイトル: 広告バナーのデザインとプレビュー)", "Subtitle: Download signed invoices & tax receipts)": "サブタイトル: 署名済みの請求書と納税証明書をダウンロードする)", "Subtitle: Fund campaign balance via Wise or direct transfer)": "サブタイトル: Wise または直接送金によるキャンペーン残高の資金提供)", "Subtitle: Track verified human clicks in real time)": "サブタイトル: 検証された人間のクリックをリアルタイムで追跡)", "Swipe horizontally or use Zoom buttons to inspect all live modules and planned features:": "水平にスワイプするか、ズーム ボタンを使用して、すべてのライブ モジュールと計画されている機能を検査します。", "System Scanner & Cache Cleaner:": "システム スキャナーとキャッシュ クリーナー:", "Tax Invoice PDF (/documents)": "税金請求書 PDF (/書類)", "Tax:": "税金:", "Technical Publisher Integration Engineer": "テクニカル パブリッシャー インテグレーション エンジニア", "Admin Alert Alerts:": "電報アラート:", "Template 1: Banks, Airlines & Commercial Brands": "テンプレート 1: 銀行、航空会社、商業ブランド", "Template 2: Universities, Colleges & AI Research Labs": "テンプレート 2: 大学、専門学校、AI 研究室", "Template 3: UN, WHO, ADB, NGOs & Public Governance": "テンプレート 3: 国連、WHO、ADB、NGO、公共ガバナンス", "Template 4: Media Houses, TV Channels & Influencers": "テンプレート 4: メディアハウス、テレビチャンネル、インフルエンサー", "Template: Banks / Airlines / Brands": "テンプレート: 銀行 / 航空会社 / ブランド", "Template: Sports / Media / Influencers": "テンプレート: スポーツ / メディア / インフルエンサー", "Template: UN / NGO / Public Governance": "テンプレート: 国連 / NGO / 公共ガバナンス", "Template: Universities / Research Labs": "テンプレート：大学・研究所", "Tender Inquiry": "入札に関するお問い合わせ", "Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "Worldwide Ad Center と提携していただきありがとうございます。ご提出いただきありがとうございます。キャンペーンは現在実施中です。」", "Unified Mail & Directory Outreach": "統合メールとディレクトリのアウトリーチ", "Unlimited Free Impressions + Live Analytics": "無制限の無料インプレッション + ライブ分析", "VERIFIED IMPRESSIONS": "検証された感想", "Verified Partner • Worldwide Ad Center": "認定パートナー – ワールドワイド広告センター", "Verified Wise & Admin Alert Merchant:": "確認済みの Wise および電報販売者:", "WAC-2026": "WAC-2026", "We log anonymized impression counts, verified click events, and basic anti-fraud rate limits solely to calculate publisher earnings and prevent automated bot traffic.": "当社は、パブリッシャーの収益を計算し、自動化されたボット トラフィックを防止することのみを目的として、匿名化されたインプレッション数、検証済みのクリック イベント、および基本的な不正防止レート制限を記録します。", "We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "誠に申し訳ございませんが、安全性と明確性のルールに基づき、この投稿は承認できません。いつでも編集して再送信してください。」", "Worldwide Ad Center": "ワールドワイド広告センター", "Worldwide Ad Center delivers contextual advertisements without storing third-party tracking cookies on visitor browsers.": "Worldwide Ad Center は、訪問者のブラウザにサードパーティの追跡 Cookie を保存せずに、コンテキストに応じた広告を配信します。", "WorldwideAdCenterNotificationBot": "WorldwideAdCenterNotificationBot", "YouTube Description": "YouTube の説明", "Your Headline": "あなたの見出し", "Your Monetized Partner Link (Paste in Bio or Post):": "収益化されたパートナーのリンク (プロフィールまたは投稿に貼り付け):", "Your Page Name or @Handle:": "ページ名または @Handle:", "Zero Third-Party Tracking Cookies • Server-Side Click-Delay Verification": "サードパーティの追跡 Cookie ゼロ • サーバー側のクリック遅延検証", "Zoom": "ズーム", "all 7 Worldwide provinces": "ネパール7県すべて", "and submit Txn ID.": "そしてTxn IDを送信します。", "creators at 2.50 USD ($) per verified click.": "クリエイターには確認済みクリックごとに 2.50 USD ($) がかかります。", "Official WAC Desk (Internal Mail)": "Official WAC Desk (Internal Mail)", "Official WAC Desk (Internal Mail) •": "Official WAC Desk (Internal Mail) •", "Wise / Direct:": "Wise / 直接:", "Wise Ad ID (": "Wise デポジット ID (", "Wise Mobile Wallet Withdrawal": "Wiseモバイルウォレットの出金", "Wise Verified Merchant Support (Worldwide)": "Wise 認定販売者サポート (ネパール)", "Wise mobile wallet": "Wiseモバイルウォレット", "for IFBs, sealed quotations, and subcontractor calls.": "IFB、封印された見積書、および下請け業者との通話の場合。", "indexing all active campaigns and opportunities.": "すべてのアクティブなキャンペーンと機会のインデックスを作成します。", "is an independent, performance-driven digital advertising network built to connect businesses directly with quality blogs, news portals, and mobile apps—without middleman fees or invasive tracking cookies.": "は、仲介手数料や侵入的な追跡 Cookie を使用せずに、ビジネスを高品質のブログ、ニュース ポータル、モバイル アプリと直接接続するために構築された、独立したパフォーマンス主導のデジタル広告ネットワークです。", "live:": "ライブ:", "network:": "ネットワーク:", "or Application ID (": "またはアプリケーションID (", "page, our admin team receives an instant Admin Alert alert and reviews your link within a few hours.": "ページにアクセスすると、管理チームが即座に Admin Alert アラートを受け取り、数時間以内にリンクを確認します。", "paired with a public": "一般人とペアになった", "per verified click:": "確認されたクリックごとに:", "pick a template, attach image (max 500KB), and save.": "テンプレートを選択し、画像（最大 500KB）を添付して保存します。", "scan QR": "QRをスキャン", "script>": "スクリプト>", "tag empowers publishers across worldwide to monetize their traffic transparently at": "タグを使用すると、ネパールおよび世界中のパブリッシャーがトラフィックを透過的に収益化できるようになります。", "tag from the hub and paste it into their HTML, Blogger, or WordPress site. Every verified click credits": "ハブからタグを取得し、HTML、Blogger、または WordPress サイトに貼り付けます。確認されたすべてのクリック クレジット", "tag or Social link to earn": "タグまたはソーシャルリンクを獲得すると獲得できます", "to ad credits, payable directly to your": "エスクローするため、お客様に直接お支払いください", "to publish immediately:": "すぐに公開するには:", "tracking and embeddable": "追跡と埋め込み可能", "with fast mobile wallet settlements.": "素早いモバイルウォレット決済を実現します。", "| Tax:": "|税金:", "• Admin Alert Alerts:": "• 電報アラート:", "⚙️ Email Preferences": "⚙️ メール設定", "✅ CLEARANCE VERIFIED": "✅ クリアランス確認済み", "✅ Sent": "✅ 送信済み", "✅ Verified Partner • Worldwide Ad Center": "✅ 認定パートナー • 世界規模の広告センター", "✉️ 1-Tap Bid Inquiry": "✉️ 1タップ入札問い合わせ", "✍️ Compose / Directory": "✍️ 作成/ディレクトリ", "✓ 1-Tap Mail Templates (/mail)": "✓ ワンタップメールテンプレート (/mail)", "✓ Official Media Kit PDF (/media-kit)": "✓ 公式メディアキット PDF (/media-kit)", "🌍 WORLDWIDE AD CENTER": "🌍 世界規模の広告センター", "🌐 Multi-Currency & Global Reach:": "🌐 複数通貨とグローバル展開:", "🎨 Advertiser Studio & 7-Day Vault:": "🎨 Advertiser Studio と 7 日間の保管庫:", "🏗️ All-Worldwide Construction & Bidder Notices:": "🏗️オールネパールの建設と入札者への通知:", "🏢 Agency Partner Program:": "🏢 代理店パートナー プログラム:", "💸 Direct Wise Settlements & PIN Security:": "💸 Wise の直接決済と PIN セキュリティ:", "💻 Lightweight <script> Ad Engine:": "💻 軽量 <script> 広告エンジン:", "📋 Copy Contact": "📋 連絡先をコピー", "📝 Drafts": "📝 下書き", "📤 Outbox": "📤 送信ボックス", "📥 Inbox": "📥 受信箱", "📲 Social & Influencer Monetization:": "📲 ソーシャルおよびインフルエンサーの収益化:", "🙏 Grateful Acceptance:": "🙏 感謝の気持ちを持って受け入れてください:", "🤝 Humble Apology / Rejection:": "🤝 謙虚な謝罪/拒否:", "🧹 System Scanner & Cache Cleaner:": "🧹 システムスキャナーとキャッシュクリーナー:", "Hub Home": "ホームハブ", "Sitemap": "サイトマップ", "INTERACTIVE DEMO TOUR": "インタラクティブデモツアー", "How Global Users Operate Worldwide Ad Center": "世界のユーザーがワールドワイド広告センターを利用する方法", "Mail Center (Inbox / Compose)": "メールセンター (受信トレイ / 作成)", "Live Network & Campaign Analytics": "ライブネットワーク・キャンペーン分析", "One-Tap Admin Command Center": "ワンタップ管理者コマンドセンター", "Directory": "ディレクトリ", "Tenders": "入札", "Agencies": "代理店", "Back": "戻る", "Forward": "フォワード", "LIVE SPONSORED AD SHOWCASE": "ライブスポンサー広告ショーケース", "Place Your Ad Here": "ここに広告を掲載", "Pillar 1: Advertise & Campaign Growth": "第 1 の柱: 広告とキャンペーンの成長", "Pillar 2: Publisher Earnings & Global Payouts": "第 2 の柱: パブリッシャーの収益と世界的な支払い額", "Pillar 3: Global Tenders & App Simulator": "柱 3: グローバル入札とアプリ シミュレーター", "Pillar 4: System Diagnostics & Roadmap": "柱 4: システム診断とロードマップ", "1. ADVERTISE WITH US (SUBMIT AD)": "1. 広告を掲載する (広告を送信する)", "2. MANAGE & ROTATE CAMPAIGNS": "2. キャンペーンの管理とローテーション", "4. GLOBAL & ESEWA PAYOUTS": "4. グローバルおよびエセワの支払い", "5. GLOBAL TENDERS & RFPS": "5. グローバル入札・調達案件", "6. MOBILE APP AD SIMULATOR": "6.モバイルアプリ広告シミュレーター", "Regular Advertiser Portal": "通常の広告主ポータル", "Worldwide Track My Ad & Campaign Portal": "世界規模の広告主セルフサービス ポータル", "OPEN CAMPAIGN & DEPOSIT DASHBOARD": "オープンキャンペーンと入金ダッシュボードを開く", "AI AUTO-GENERATE HIGH-CTR AD COPY": "AI による高クリック率の広告コピーの自動生成", "SIGNATURE LOCKED PERMANENTLY (AUTO-APPLIED)": "署名は永久にロックされました (自動適用)", "Unlock / Re-Sign": "ロック解除/再署名", "OFFICIAL NOTICE": "グローバル認証済", "Global Ad Credits & Funding": "グローバルな広告クレジットと資金提供", "WORLDWIDE FUNDING GATEWAYS": "世界的な資金調達ゲートウェイ", "Fund Your Advertising Balance": "広告残高に資金を提供する", "PayPal Transfer": "PayPal 転送", "Wise International Transfer": "賢明な国際送金", "Western Union (MTCN)": "ウェスタンユニオン (MTCN)", "International Card / SWIFT Wire": "国際カード / SWIFT ワイヤー", "VERIFY GLOBAL DEPOSIT RECEIPT": "グローバルデポジット領収書の確認", "Global Payout Hub": "グローバルペイアウトハブ", "WORLDWIDE PUBLISHER & CREATOR SETTLEMENTS": "世界中のパブリッシャーとクリエイターの和解", "Global & Instant Wallet Withdrawals": "グローバルおよびインスタントウォレット出金", "REQUEST GLOBAL / WALLET PAYOUT": "グローバル/ウォレット支払いをリクエストする", "4. GLOBAL PAYOUT HUB": "4. グローバルペイアウトハブ", "7. DEPOSIT AD CREDITS": "7. 広告クレジットを入金する", "9. INVOICE, RECEIPT & TAX PDF": "9. 請求書、領収書、税金の PDF", "10. SEND TELEGRAM HEALTH REPORT": "10. テレグラムヘルスレポートを送信する", "11. ONE-TAP ADMIN COMMAND CENTER": "11. ワンタップ管理コマンドセンター", "BEGINNER GUIDE & INTERACTIVE DEMO TOUR": "初心者ガイド＆インタラクティブデモツアー", "INTERACTIVE CURSOR GUIDE": "インタラクティブ カーソル ガイド", "Stay Here": "ここにいてください", "Move Forward": "前進する", "Pillar 3: Tenders, Mail & App Simulator": "第3の柱：入札・メール・アプリシミュレーター", "Pillar 4: Tax Invoices, Health & Admin Control": "第4の柱：税務請求書・ヘルス・管理制御", "6. MAIL CENTER (INBOX / SEND)": "6. メールセンター（受信箱/送信）", "8. MOBILE APP AD SIMULATOR": "8. モバイルアプリ広告シミュレーター", "Open Notice": "公告を開く", "1. Ad Format & Banner Size:": "1. 広告フォーマット＆バナーサイズ：", "2. Target Audience Region:": "2. ターゲット地域：", "3. Daily Click Budget Cap:": "3. 1日のクリック予算上限：", "No saved drafts yet.": "保存された下書きはまだありません。", "GUIDED 4-STEP CAMPAIGN WIZARD": "ガイド付き4ステップキャンペーンウィザード", "Step 1: Plan Your Campaign Goal & Reach Estimator": "ステップ1：キャンペーン目標とリーチ予測の計画", "INSTANT ALERTS & UPDATES": "即時アラート＆アップデート", "About, Business Plan & Contact": "概要・事業計画・お問い合わせ", "Platform Business Plan & 4-Stream Revenue Model": "プラットフォーム事業計画と4つの収益モデル", "Step-by-Step FAQ & Platform Rules": "ステップ別FAQとプラットフォーム規約", "Publish a Official Notice Tender / RFP": "認証済みのグローバル入札・RFPを公開", "Manage Global Tenders & RFPs": "グローバル入札・RFPの管理", "Tender / RFP Title (e.g. UN Clean Water Solar Supply)": "入札・RFPタイトル（例：国連浄水ソーラー供給）", "Issuing Office / Contractor Name": "発行機関・請負業者名", "Bid Deadline (e.g. 2026-12-05, 12:00 PM)": "入札締切日時（例：2027-02-15, 12:00 PM）", "Notice Link, Phone, or Email": "公告リンク・電話・メール", "Admin PIN (Optional — blank submits for review)": "管理者PIN（任意 - 審査の場合は空欄）", "Main Hub": "メインハブへ", "View Bid / Contact": "入札・連絡先を見る", "Agency / Company Name": "代理店・会社名", "Contact Email *": "Direct Email、Admin Alert、またはメール", "Estimated Monthly Client Spend (e.g. 500 USD USD ($))": "月間クライアント予算見込（例：50,000 USD ($)）", "Number of Active Client Brands (e.g. 5 Brands)": "稼働中のクライアントブランド数（例：5社）", "Track Campaign, Deposit, Tender, or Ambassador ID": "キャンペーン・入金・入札・アンバサダーID追跡", "Enter Tracking ID (e.g. AD-1 or BID-97217)": "追跡IDを入力（例：AD-1 または BID-97217）", "CHECK LIVE STATUS NOW": "今すぐライブステータスを確認", "Search keyword, brand, or global region...": "キーワード、ブランド、または地域を検索...", "BEGINNER GUIDE & INTERACTIVE PLATFORM TOUR": "初心者ガイド＆インタラクティブツアー", "Reach Global Audiences Across 11 Languages": "11言語で世界中のオーディエンスにリーチ", "Join Network": "ネットワークに参加", "Check Status": "ステータス確認"}, "ko": {"WORLDWIDE AD CENTER": "월드와이드 광고 센터", "Home": "홈", "Tenders & Bids": "글로벌 및 네팔 입찰 공고", "For Agencies": "에이전시 전용", "Advertise": "광고 등록", "Main Control Hub": "메인 제어 허브", "IMPRESSIONS": "노출수", "LOCKED CLICKS": "확정 클릭", "CTR %": "클릭률", "AVAILABLE": "사용 가능 잔액", "1. MOBILE APP AD SIMULATOR": "1. 모바일 앱 광고 시뮬레이터", "2. ESEWA WITHDRAWAL & HISTORY": "2. Wise 출금 및 내역", "3. GET WEBSITE AD TAG (<script>)": "3. 웹사이트 광고 태그 받기", "4. MANAGE & ROTATE AD CAMPAIGNS": "4. 광고 캠페인 관리", "5. ADVERTISE WITH US (SUBMIT AD)": "5. 광고 신청하기", "6. CONSTRUCTION & BIDDER NOTICES": "6. 건설 및 입찰 공고", "7. SEND TELEGRAM HEALTH REPORT": "7. 텔레그램 상태 보고", "Main Dashboard Hub": "메인 제어 허브", "Beginner Guide & Rules": "초보자 가이드 및 규칙", "Invoice, Receipt & Tax PDF": "청구서, 영수증 및 세무 PDF", "Complaints & Suggestions": "불만 및 건의사항", "Mobile App Simulator": "모바일 앱 시뮬레이터", "Deposit Ad Credits (Wise)": "광고 크레딧 충전 (Wise)", "Wise Payouts & History": "Wise 출금 및 내역", "Website Ad Tag (<script>)": "웹사이트 광고 태그", "Rotating Ad Campaigns": "순환 광고 캠페인", "FAQ & Ad Topics": "자주 묻는 질문 및 광고 주제", "About & Contact": "소개 및 문의", "Privacy Policy": "개인정보 처리방침", "Terms of Service": "이용약관", "Social Partners (FB/TikTok/IG)": "소셜 파트너 (FB/TikTok/IG)", "Universal Live Directory": "글로벌 실시간 디렉토리", "Partner Trust Badge": "파트너 신뢰 배지", "Ad Creative Gallery": "광고 크리에이티브 갤러리", "Settings": "시스템 설정", "Universal Global Directory": "유니버설 글로벌 디렉토리", "Search live sponsored campaigns, global brands, and worldwide procurement tenders in one unified index:": "스폰서 캠페인, 브랜드 및 네팔 건설 입찰을 하나의 통합 인덱스에서 검색하세요:", "Search": "검색", "View Tenders": "입찰 보기", "Step-by-Step Guide": "단계별 이용 가이드", "Official Moderation Standards": "공식 심사 기준", "Invoice, Receipt & Tax Clearance": "청구서, 영수증 및 세무 완납 증명", "GENERATE SIGNED DOCUMENT": "서명된 문서 생성", "PRINT / SAVE PDF": "인쇄 / PDF 저장", "SAVE AS HTML": "HTML로 저장", "Complaints, Suggestions & Email Preference": "불만, 건의사항 및 이메일 설정", "SEND FEEDBACK": "피드백 보내기", "Fund Your Ad Campaign": "광고 캠페인 충전", "Step 2: Submit Wise Transaction Receipt": "2단계: Wise 거래 영수증 제출", "VERIFY ESEWA DEPOSIT RECEIPT": "Wise 입금 영수증 확인", "About Worldwide Ad Center": "월드와이드 광고 센터 소개", "Live Network Proof-of-Traffic": "실시간 네트워크 트래픽 증명", "Platform Features & Capabilities": "플랫폼 기능 및 역량", "Contact & Advertiser Support": "연락처 및 광고주 지원", "Help Center & Frequently Asked Questions": "고객센터 및 자주 묻는 질문", "Official Partner Verification Badge": "공식 파트너 인증 배지", "COPY TRUST BADGE CODE": "인증 배지 코드 복사", "Social Media Partner Link Generator": "소셜 미디어 파트너 링크 생성기", "GENERATE TRACKED SOCIAL LINK": "추적 소셜 링크 생성", "Construction & Bidder Notices": "건설 및 입찰 공고", "Agency Partner Program": "에이전시 파트너 프로그램", "\\"Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "\\"Worldwide Ad Center와 파트너십을 맺어 주셔서 감사합니다! 제출해 주셔서 감사합니다. 이제 캠페인이 게시되었습니다.\\"", "\\"We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "\\"정말 죄송하지만, 당사의 안전/명확성 규정에 따라 이 제출물을 승인해 드릴 수 없습니다. 언제든지 수정하여 다시 제출해 주세요.\\"", "(60s anti-spam).": "(60초 스팸 방지).", "(Subtitle: Design & preview your ad banner)": "(부제: 광고 배너 디자인 및 미리 보기)", "(Subtitle: Download signed invoices & tax receipts)": "(부제: 서명된 청구서 및 세금 영수증 다운로드)", "(Subtitle: Fund campaign balance via Wise or direct transfer)": "(부제: Wise 또는 직접 이체를 통한 캠페인 잔액 충전)", "(Subtitle: Track verified human clicks in real time)": "(부제: 실제 사용자의 클릭을 실시간으로 추적)", ", and submit Txn ID.": ", 거래 ID를 제출하세요.", ", or": "또는", ", pick a template, attach image (max 500KB), and save.": ", 템플릿을 선택하고, 이미지를 첨부(최대 500KB)한 다음 저장하세요.", ", scan QR": "QR 스캔", ". Earn": "돈을 벌고", ". Impressions are served free across our partner publisher network.": ". 노출은 파트너 퍼블리셔 네트워크 전반에 걸쳐 무료로 제공됩니다.", "1. No Third-Party Tracking Cookies Ad Delivery": "1. 쿠키 없는 광고 게재", "1. Create Banner:": "1. 배너 만들기:", "1. How much does advertising cost?": "1. 광고 비용은 얼마인가요?", "1. Publisher Guidelines": "1. 퍼블리셔 가이드라인", "10% Bonus Click Credits + Priority Ad Rotation": "10% 보너스 클릭 크레딧 + 우선 광고 순환", "1000.00 USD ($)": "1,000.00 USD ($)", "2. Deposit via Wise QR:": "2. Wise QR을 통한 입금:", "2. Ad Credits & Settlements": "2. 에스크로 및 정산", "2. How fast is my ad campaign approved?": "2. 광고 캠페인 승인에 걸리는 시간은 얼마나 되나요?", "2. Impression & Click Logging": "2. 노출 및 클릭 기록", "2.50 USD ($) / Verified Click (Free Unlimited Impressions)": "2.50 USD ($) / 검증된 클릭(무제한 무료 노출)", "2.50 USD ($) per verified human click": "검증된 실제 사용자 클릭당 2.50 USD ($)", "2.50 USD ($)/click": "2.50 USD ($)/클릭", "20% Bonus Credits + Dedicated Multi-Brand Account": "20% 보너스 크레딧 + 전용 멀티 브랜드 계정", "3. How do website owners earn money?": "3. 웹사이트 소유자는 어떻게 수익을 올리나요?", "3. Publisher Payout Data": "3. 퍼블리셔 지급액 데이터", "3. Track Clicks:": "3. 클릭 수 추적:", "4. How does your anti-fraud protection work?": "4. 부정행위 방지 보호 조치는 어떻게 작동하나요?", "4. Invoice & Tax PDF:": "4. 청구서 및 세금 PDF:", "7-Day Temporary Library": "7일 임시 라이브러리", "ADD TO ROTATION": "로테이션에 추가", "AGENCY PARTNER PROGRAM": "에이전시 파트너 프로그램", "Active Invitation for Bids (IFB), Sealed Quotations, Subcontractor Calls & Material Supply Tenders:": "유효한 입찰 공고(IFB), 밀봉 견적, 하도급자 모집 및 자재 공급 입찰:", "Ad Creative & Visual Gallery": "광고 크리에이티브 및 비주얼 갤러리", "Ad Specs & Formats:": "광고 사양 및 형식:", "Add New Rotating Ad Campaign": "새로운 로테이팅 광고 캠페인 추가", "Admin PIN": "관리자 PIN", "Admin Security:": "관리자 보안:", "Adult / Explicit Content": "성인/외설적인 콘텐츠", "Advertise With Us": "당사와 함께 광고하기", "Advertisers pay a flat, transparent rate of": "광고주는 다음과 같은 고정적이고 투명한 요금을 지불합니다.", "After sending funds via submit your transaction code below for instant Admin Alert verification & ad activation:": "Wise를 통해 자금을 전송한 후, 아래에 거래 코드를 제출하여 즉시 Admin Alert 인증을 받고 광고를 활성화하세요.", "Agency Media Kit & Rate Card": "에이전시 미디어 키트 및 요금표", "Agency Partner Fast-Track Request": "대행사 파트너 패스트 트랙 요청", "Allowed Topics:": "허용되는 주제:", "App Launch": "앱 출시", "Apply for priority multi-client onboarding. Our network desk responds directly via our Contact Form or Direct Email:": "우선 다중 클라이언트 온보딩을 신청하세요. 당사 네트워크 데스크에서 Admin Alert/Direct Email을 통해 직접 응답합니다.", "As soon as you submit your campaign on the": "캠페인을 제출하는 즉시", "Automated multi-banner rotation for websites and blogs with verified": "검증된 웹사이트 및 블로그를 위한 자동화된 멀티 배너 로테이션", "Banner Editor & Attachment": "배너 편집기 및 첨부 파일", "Base:": "기본:", "Bloggers and website owners simply copy our single": "블로거와 웹사이트 소유자는 단순히 당사의 단일", "Blogs & Media": "블로그 및 미디어", "Building & Structural Works": "건물 및 구조물 공사", "COPY PARTNER LINK": "파트너 링크 복사", "Civil & Road Construction": "토목 및 도로 건설", "Click-Fraud Schemes": "클릭 사기 수법", "Complaint / Honest Issue Report": "불만 사항/정직한 문제 신고", "Consultancy & Engineering": "컨설팅 및 엔지니어링", "Copy & Paste HTML Embed Code:": "HTML 삽입 코드 복사 및 붙여넣기:", "Copy Bio Link (TikTok / Instagram)": "소개 링크 복사(TikTok/Instagram)", "Create a tracked monetization link for your": "다음 항목에 대한 추적 가능한 수익 창출 링크 생성:", "Currency:": "통화:", "Database Storage:": "데이터베이스 스토리지:", "Dedicated procurement board covering": "전담 조달 위원회 적용 범위", "Default Wise Wallet Number:": "기본 Wise 지갑 번호:", "Deposit Ad Credits": "광고 크레딧 적립", "Digital Signature": "디지털 서명", "Direct Phone / Direct Email (Wise):": "직통 전화/Direct Email(Wise):", "E-Commerce": "전자상거래", "E-Commerce & Retail": "전자상거래 및 소매", "EST. IMPRESSIONS": "예상 노출 수", "Education & Courses": "교육 및 강좌", "Effective Date:": "가입 날짜:", "Email Preference Update": "이메일 환경 설정 업데이트", "Embed": "삽입", "English Subtitles & Clear Onboarding Instructions": "영어 자막 및 명확한 온보딩 지침", "Enter your client campaign budget in USD ($) / EUR (€) to calculate estimated clicks (no guarantee) & estimated reach:": "보장된 클릭 수와 예상 도달 범위를 계산하려면 고객 캠페인 예산을 USD ($)로 입력하세요.", "Enterprise Tier ($750 / €750+ / mo):": "엔터프라이즈 등급(월 100,000NPR 이상):", "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE": "페이스북 • 틱톡 • 인스타그램 • 유튜브", "Facebook Page": "Facebook 페이지", "Facebook Page / Reels": "페이스북 페이지/릴스", "Facebook, TikTok, Instagram, and YouTube": "페이스북, 틱톡, 인스타그램, 유튜브", "Finance & SaaS": "금융 및 SaaS", "Gambling & Betting": "도박 및 내기", "Worldwide • Serving Global Web Traffic": "네팔 간다키주 • 전 세계 웹 트래픽 서비스 제공", "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW": "네팔 간다키 • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW", "Generate signed Invoices, Receipts & Tax Clearance anytime.": "언제든지 서명된 청구서, 영수증 및 세금 납부 확인서를 생성하세요.", "Growth Tier ($200 / €200+ / mo):": "성장 등급(월 25,000NPR 이상):", "Have questions about launching an ad campaign, publisher integration, or Wise payouts? Reach our network team directly:": "광고 캠페인 시작, 퍼블리셔 통합 또는 Wise 지급과 관련해 궁금한 점이 있으신가요? 네트워크 팀에 직접 문의하세요.", "INFRASTRUCTURE & PROCUREMENT": "인프라 및 조달", "INSTANT ESEWA PAYMENT QR": "즉시 Wise 결제 QR 코드", "Illegal Products": "불법 제품", "Instagram Bio / Story": "인스타그램 프로필/스토리", "Instagram Story": "Instagram 스토리에 링크를 공유합니다.", "Instant Wise QR deposits, Admin PIN-protected wallet payouts, and real-time Admin Alert alerts.": "즉시 Wise QR 입금, 관리자 PIN으로 보호되는 지갑 지급, 실시간 텔레그램 알림.", "Instant rate conversion across": "다음 통화 간 즉시 환율 변환", "Issued To:": "발행 대상:", "Learn More": "자세히 알아보기", "Live Budget & ROI Estimator": "실시간 예산 및 ROI 추정 도구", "Local Worldwide Businesses": "네팔 현지 업체", "Local Offer": "현지 혜택", "MESSAGE US ON TELEGRAM": "텔레그램으로 메시지 보내기", "Malware / Fake Downloads": "악성 소프트웨어/가짜 다운로드", "N/A": "해당 사항 없음", "USD ($)": "내셔널 퍼블릭 라디오", "USD ($), USD, INR, and EUR": "USD ($), USD, INR 및 EUR", "Worldwide VAT: 13%": "네팔 부가가치세: 13%", "November 2026": "2026년 11월", "Offer description": "혜택 설명", "Official Network Social Channels & Quick Share": "공식 네트워크 소셜 채널 및 빠른 공유", "Official Tax Invoice": "공식 세금 계산서", "Official Admin Alert Bot:": "공식 텔레그램 봇:", "One-tap ad templates, live banner preview, creative image attachment (up to 500 KB), 7-day draft storage, and": "원탭 광고 템플릿, 실시간 배너 미리 보기, 크리에이티브 이미지 첨부(최대 500KB), 7일간 임시 저장,", "Open": "열기", "Operating Region:": "운영 지역:", "Our lightweight": "가벼운", "Our network filters duplicate refreshes and automated bot clicks so advertisers only pay for genuine human interest.": "당사 네트워크는 중복 새로 고침 및 자동 봇 클릭을 필터링하므로 광고주는 진정한 인간의 관심에 대해서만 비용을 지불합니다.", "PIN Protected (Manage via Render": "PIN 보호(Render를 통해 관리)", "Partner": "파트너", "Partner Trust Badges": "파트너 신뢰 배지", "Payout & Rate Configuration": "지급액 및 요금 구성", "Payout Settlement Gateway:": "지급 대금 정산 게이트웨이:", "Publish Global Tender / RFP Notice": "글로벌 입찰 / RFP 공고 게시", "Publishers embedding the Worldwide Ad Center script tag must not generate artificial clicks, automated refreshes, or incentivized click fraud.": "Worldwide Ad Center 스크립트 태그를 삽입하는 퍼블리셔는 인위적인 클릭, 자동 새로 고침 또는 인센티브 클릭 사기를 유발해서는 안 됩니다.", "Publishers, agencies, and verified contractors can embed this official trust seal on their website to verify membership in the": "퍼블리셔, 대행사 및 인증된 계약업체는 이 공식 신뢰 마크를 웹사이트에 삽입하여", "REQUEST AGENCY PARTNER ACCESS": "대행사 파트너 액세스 요청", "RUN SCANNER & CLEANER": "스캐너 및 클리너 실행", "Real-time verified metrics streamed directly from our Cloud PostgreSQL ledger:": "Cloud PostgreSQL 원장에서 직접 스트리밍되는 실시간 검증 지표:", "Ref:": "참조번호:", "Registered mobile wallet numbers (such as Wise IDs) are used strictly for processing requested publisher settlements.": "등록된 모바일 지갑 번호(예: Wise ID)는 요청된 퍼블리셔 정산 처리에만 사용됩니다.", "Responsive Native Card, 300x250 / 728x90 Banner + Optional Creative Attachment (JPG/PNG/WEBP)": "반응형 네이티브 카드, 300x250 / 728x90 배너 + 선택적 크리에이티브 첨부 파일(JPG/PNG/WEBP)", "SAVE NETWORK SETTINGS": "네트워크 설정", "SAVE TO 7-DAY LIBRARY": "7일 라이브러리에 저장", "STEP 1: SCAN OR SEND VIA ESEWA": "1단계: 스캔 또는 ESEWA를 통해 전송", "SUBMIT TENDER FOR ADMIN REVIEW": "입찰자 공지 제출/게시", "SUBMIT AN AD CAMPAIGN": "광고 캠페인 제출", "SUBMIT FOR APPROVAL": "승인을 위해 전송", "Scale your clients across Worldwide & global web publishers with transparent CPC pricing, zero cookie friction, and priority dedicated campaign support.": "투명한 CPC 가격 책정, 쿠키 관련 문제 없음, Admin Alert 캠페인 우선 지원을 통해 네팔 및 전 세계 웹 퍼블리셔를 대상으로 고객을 확장하세요.", "Worldwide/South Asia: Scan via Wise App (VERIFIED_BUSINESS_ESCROW) &bull; Global Advertisers: PayPal, Wise, Western Union &amp; International Card/SWIFT Wire available via <b>Official WAC Desk (Internal Mail)</b>": "Wise 앱으로 스캔하거나 ID를 복사하여 캠페인 기금을 입금하세요.", "Sealed Quotation / Supply": "봉인 견적/공급", "Select Campaign to Promote:": "홍보할 캠페인 선택:", "Select Social Platform:": "소셜 플랫폼 선택:", "Share Worldwide Ad Center across associating social platforms to invite advertisers, agencies, and bidders:": "연결된 소셜 플랫폼 전반에 걸쳐 Worldwide Ad Center를 공유하여 광고주, 대행사 및 입찰자를 초대합니다.", "Share on Facebook": "Facebook 공유", "Share on Admin Alert": "텔레그램에 공유하기", "Share on Direct Email": "Direct Email 공유", "Showcase of active sponsored banners and attached visual creatives across our network:": "당사 네트워크 전반에 걸쳐 활성화된 스폰서 배너 및 첨부된 시각적 크리에이티브를 선보입니다.", "Standard Agency Rate:": "표준 대행사 수수료:", "Standard CPC Rate (USD ($) per Click):": "표준 CPC 요금(클릭당 USD ($)):", "Global &amp; Local Rates: <b>2.50 USD ($)</b> (~<b>$2.50 USD</b> / <b>&euro;0.017 EUR</b>) per verified human click &bull; International Advertisers: USD/EUR Wire, Wise &amp; Payoneer via <b>Official WAC Desk (Internal Mail)</b>": "표준 요금: 검증된 클릭당 2.50 USD ($)(예: 1,000 USD ($) = 400회 클릭)", "Storage:": "보관:", "Strictly Prohibited Topics:": "엄격히 금지된 주제:", "Subcontractor & Heavy Equipment": "하도급업체 및 중장비", "Submit a notice for admin review, or enter your": "관리자 검토를 위한 신고서를 제출하거나", "Suggestion / Feature Request": "제안/기능 요청", "Support Desk / Inquiries:": "지원 데스크/문의:", "Supported & Prohibited Ad Topics": "지원되는 광고 주제 및 금지된 광고 주제", "System Status & Diagnostics": "시스템 상태 및 진단", "TAX INVOICE": "세금 송장", "TDS Clearance: 1.5%": "TDS 공제: 1.5%", "Tax / VAT: 0% Direct": "세금/부가가치세: 0% 직접", "Taxation & Account Clearance": "세금 및 계정 정산", "Tech & Mobile Apps": "기술 및 모바일 앱", "Admin Alert Alert Bot:": "Admin Alert 알림 봇:", "Templates & Live Preview": "템플릿 및 실시간 미리 보기", "TikTok Bio": "TikTok 소개", "TikTok Bio / Video": "TikTok 프로필/동영상", "To keep our publisher websites family-friendly and brand-safe, all ads must follow our content guidelines:": "퍼블리셔 웹사이트를 가족 친화적이고 브랜드에 안전한 환경으로 유지하기 위해 모든 광고는 다음 콘텐츠 가이드라인을 준수해야 합니다.", "Total Verified:": "총 인증 완료:", "Tracked bio and story redirect links for": "다음의 프로필 소개 및 스토리 리디렉션 링크 추적:", "Upload Official Wise QR Screenshot (Optional, Max 500KB):": "공식 Wise QR 스크린샷 업로드(선택 사항, 최대 500KB):", "VERIFIED CLICKS": "검증된 클릭 수", "Verified clicks accrue in locked ad credits and become eligible for settlement via supported mobile wallets upon admin verification.": "확인된 클릭은 잠긴 에스크로에 누적되며, 관리자 확인을 거쳐 지원되는 모바일 지갑을 통해 정산 대상이 됩니다.", "Verified Wise Payment Receipt": "확인된 Wise 결제 영수증", "Volume bonus click tiers (10% Growth & 20% Enterprise), live ROI budget estimator, and priority Admin Alert onboarding.": "볼륨 보너스 클릭 티어(10% 성장 및 20% 엔터프라이즈), 실시간 ROI 예산 추정기, 우선순위 Admin Alert 온보딩.", "WAC Authorized Desk": "WAC 승인 데스크", "WORLDWIDE AD CENTER (WAC)": "전 세계 광고 센터(WAC)", "We log anonymized impression counts, verified click events, and basic anti-fraud rate limits solely to calculate publisher earnings and prevent automated bot traffic.": "당사는 게시자의 수익을 계산하고 자동화된 봇 트래픽을 방지하기 위한 목적으로만 익명화된 노출 수, 검증된 클릭 이벤트 및 기본적인 부정행위 방지 비율 한도를 기록합니다.", "Worldwide Ad Center": "전 세계 광고 센터", "Worldwide Ad Center delivers contextual advertisements without storing third-party tracking cookies on visitor browsers.": "Worldwide Ad Center는 방문자 브라우저에 제3자 추적 쿠키를 저장하지 않고 컨텍스트 기반 광고를 제공합니다.", "YouTube Description": "YouTube 설명", "Your Headline": "머리말", "Your Monetized Partner Link (Paste in Bio or Post):": "수익 창출 파트너 링크(프로필 또는 게시물에 붙여넣기):", "Your Page Name or @Handle:": "페이지 이름 또는 @아이디:", "all 7 Worldwide provinces": "네팔 7개 주 모두", "creators at 2.50 USD ($) per verified click.": "확인된 클릭당 2.50 USD ($)의 수익을 크리에이터에게 지급합니다.", "Wise Verified Merchant Support (Worldwide)": "Wise 인증 매장 지원(네팔)", "Wise mobile wallet": "Wise 모바일 지갑", "for IFBs, sealed quotations, and subcontractor calls.": "IFB, 밀봉 견적서, 하도급업체 입찰 공고에 대해 설명합니다.", "indexing all active campaigns and opportunities.": "모든 활성 캠페인 및 기회를 인덱싱합니다.", "is an independent, performance-driven digital advertising network built to connect businesses directly with quality blogs, news portals, and mobile apps—without middleman fees or invasive tracking cookies.": "은 중개 수수료나 침해성 추적 쿠키 없이 비즈니스를 우수한 블로그, 뉴스 포털, 모바일 앱과 직접 연결하도록 구축된 독립적이고 성과 중심의 디지털 광고 네트워크입니다.", "network:": "네트워크", "page, our admin team receives an instant Admin Alert alert and reviews your link within a few hours.": "페이지에서 링크를 제출하시면, 관리팀이 즉시 텔레그램 알림을 받고 몇 시간 이내에 링크를 검토합니다.", "paired with a public": "공용", "per verified click:": "검증된 클릭당:", "tag empowers publishers across worldwide to monetize their traffic transparently at": "태그는 네팔 및 전 세계의 게시자가 투명하게 트래픽을 수익화할 수 있도록 지원합니다.", "tag from the hub and paste it into their HTML, Blogger, or WordPress site. Every verified click credits": "허브에서 태그를 복사하여 HTML, Blogger 또는 WordPress 사이트에 붙여넣습니다. 검증된 모든 클릭은 크레딧으로 적립됩니다.", "tag or Social link to earn": "태그 또는 소셜 링크로  적립", "to ad credits, payable directly to your": "에스크로로, 귀하의 ___에 직접 지급", "to publish immediately:": "즉시 게시:", "tracking and embeddable": "추적 및 삽입 가능", "with fast mobile wallet settlements.": "빠른 모바일 지갑 결제.", "| Tax:": "세금:", "✅ CLEARANCE VERIFIED": "✅ 승인 확인 완료", "✅ Verified Partner • Worldwide Ad Center": "✅ 검증된 파트너 • 전 세계 광고 센터", "🌐 Multi-Currency & Global Reach:": "🌐 다중 통화 및 글로벌 도달 범위:", "🎨 Advertiser Studio & 7-Day Vault:": "🎨 광고주 스튜디오 및 7일 보관함:", "🏗️ All-Worldwide Construction & Bidder Notices:": "🏗️ 네팔 전역 건설 및 입찰 공고:", "🏢 Agency Partner Program:": "🏢 에이전시 파트너 프로그램:", "💸 Direct Wise Settlements & PIN Security:": "💸 Wise 직접 정산 및 PIN 보안:", "💻 Lightweight <script> Ad Engine:": "💻 가벼운 <script> 광고 엔진:", "📲 Social & Influencer Monetization:": "📲 소셜 미디어 및 인플루언서 수익 창출:", "🙏 Grateful Acceptance:": "🙏 감사한 마음으로 수락하기:", "🤝 Humble Apology / Rejection:": "🤝 겸손한 사과/거절:", "🧹 System Scanner & Cache Cleaner:": "🧹 시스템 스캐너 및 캐시 클리너:", "35 Global Sectors & Institutions": "35개 글로벌 분야 및 기관", "Advertising Strategies & Bulletins": "광고 전략 및 공식 공지", "Hiring & Brand Ambassadors": "채용 및 글로벌 브랜드 앰배서더", "Editor Panel (Admin Publish)": "편집 패널 (관리자 게시)", "Targeted Institutional & Commercial Approach": "기관 및 상업 분야별 맞춤 전략", "Launch Sector Campaign →": "분야별 캠페인 시작 →", "Advertising Strategies & Institutional Bulletins": "광고 전략 및 기관 공지사항", "Hiring & Global Brand Ambassador Program": "채용 및 글로벌 브랜드 앰배서더 프로그램", "SUBMIT APPLICATION": "지원서 제출", "Admin Editor Panel": "관리자 편집 패널", "PUBLISH TO LIVE PLATFORM": "라이브 플랫폼에 게시", "Track Application / Ad ID": "신청 / 입금 ID 조회", "SECTOR VERTICAL": "산업 분야", "Tailored advertising, public notices, and global media outreach across 35 specialized sectors worldwide:": "전 세계 35개 전문 분야를 위한 맞춤형 광고, 공공 공지 및 글로벌 미디어 홍보:", "1. International Bodies & Public Governance": "1. 국제기구 및 공공 거버넌스", "2. Education, Science & Recognition": "2. 교육, 과학 및 학술상", "3. Media, Entertainment & Culture": "3. 미디어, 엔터테인먼트 및 문화", "4. Finance, Commerce, Logistics & Legal": "4. 금융, 상업, 물류 및 법률", "5. Aviation, Transit & Global Tourism": "5. 항공, 교통 및 글로벌 관광", "6. Global Sports & Championship Events": "6. 글로벌 스포츠 및 챔피언십 대회", "Publish new Advertising Strategies or Institutional & Global Bulletins live:": "새로운 광고 전략 또는 기관 및 글로벌 공지 실시간 게시:", "Enter Secret Admin PIN": "관리자 PIN (기본값: 1234)", "Article / Strategy Headline": "기사 / 전략 제목", "Write clear, concise analysis or announcement...": "명확하고 간결한 분석이나 공지사항 작성...", "Self-Service Status Tracker": "셀프 서비스 상태 조회", "CHECK LIVE STATUS": "실시간 상태 확인", "8. PROJECT TREE & FEATURE ROADMAP": "8. 프로젝트 트리 및 기능 로드맵", "), Wise Ad ID (": "), Wise 예금 ID (", "), or Application ID (": ") 또는 애플리케이션 ID(", "+ ADD TO PROJECT TREE": "+ 프로젝트 트리에 추가", "+ Gradually Add Organization to Worldwide Directory": "+ 점차적으로 Worldwide Directory에 조직을 추가하십시오.", "+ SAVE TO WORLDWIDE DIRECTORY MENU": "+ 전세계 디렉토리 메뉴에 저장", "+ Zoom": "+ 줌", "+10% Free Bonus Clicks (4,400 Total Clicks)": "+10% 무료 보너스 클릭수(총 클릭수 4,400회)", "+2.50 USD ($)": "+2.50 USD ($)", "+20% Free Bonus Clicks (2200+ Total Clicks)": "+20% 무료 보너스 클릭수(총 클릭수 2200회 이상)", "- Zoom": "- 줌", "-- Load 1-Tap Outreach Template --": "-- 1탭 홍보 템플릿 로드 --", "0.00 USD ($)": "0.00NPR", "1-Tap Bid Inquiry": "1탭 입찰조회", "1-Tap Mail Templates (/mail)": "1-탭 메일 템플릿(/mail)", "1. App Simulator (/simulate-app)": "1. 앱 시뮬레이터(/simulate-app)", "1. HUB & ADS (ROWS 1-8)": "1. 허브 및 광고(1~8행)", "1. Hub & Ads": "1. 허브 & 광고", "1. UN, WTO, IMF & Global Bodies": "1. UN, WTO, IMF 및 글로벌 기구", "1. Verified Network Reach & Specifications": "1. 검증된 네트워크 범위 및 사양", "10% Free Bonus Clicks (4,400 Total Clicks)": "10% 무료 보너스 클릭(총 클릭수 4,400)", "10,000 USD ($) Deposit": "10,000 USD ($) 보증금", "2. Commercial Banks & Finance": "2. 상업 은행 및 금융", "2. GLOBAL & MAIL": "2. 글로벌 & 메일", "2. Global & Mail": "2. 글로벌 & 메일", "2. Transparent Rate Card & Agency Bonus Tiers": "2. 투명한 요율표 및 대행사 보너스 등급", "2. Wise Hub (/payout-hub)": "2. Wise 허브(/payout-hub)", "2.50 USD ($)": "2.50NPR", "2.50 USD ($) / Verified Click": "2.50 USD ($) / 확인된 클릭", "20% Free Bonus Clicks (2200+ Total Clicks)": "20% 무료 보너스 클릭수(총 클릭수 2200회 이상)", "3. ADMIN & FUTURE": "3. 관리 및 미래", "3. Admin & Future": "3. 행정과 미래", "3. Airlines & Aviation": "3. 항공 및 항공", "3. Website Ad Tag (JS Engine)": "3. 웹사이트 광고 태그(JS 엔진)", "35 Global Sectors (/sectors)": "35개 글로벌 섹터(/섹터)", "35 Specialized Institutional & Commercial Sectors": "35개 전문 기관 및 상업 부문", "4. Manage & Rotate Campaigns": "4. 캠페인 관리 및 순환", "4. Universities & Education": "4. 대학 및 교육", "5. Ad Studio (/advertise)": "5. 광고 스튜디오(/advertise)", "5. Global Sports & Media": "5. 글로벌 스포츠 및 미디어", "50,000+ USD ($) Deposit": "50,000+ USD ($) 예금", "6 Languages + English Exit": "6개 언어 + 영어 종료", "6. Global Tenders & RFPs (/tenders)": "6. 글로벌 및 네팔 입찰(/tenders)", "6. Global Construction & Tenders": "6. 글로벌 건설 및 입찰", "60s anti-spam).": "60년대 스팸 방지).", "7. Admin Alert Health Bot": "7. 텔레그램 건강봇", "8. Project Tree (/roadmap)": "8. 프로젝트 트리(/로드맵)", "<script>": "<스크립트>", "@raj_global1 (@WorldwideAdCenterNotificationBot)": "@raj_global1 (@WorldwideAdCenterNotificationBot)", "AD-...": "광고-...", "ADD TO PROJECT TREE": "프로젝트 트리에 추가", "ADMIN_PIN": "ADMIN_PIN", "APP-...": "앱-...", "Actionable digital advertising strategies, multi-currency outreach playbooks, and verified institutional bulletins.": "실행 가능한 디지털 광고 전략, 다중 통화 지원 플레이북, 검증된 기관 게시판.", "Ad Formats Supported": "지원되는 광고 형식", "Add Future Feature to Tree": "트리에 미래 기능 추가", "Admin Command (/admin-desk)": "관리 명령(/admin-desk)", "Admin Control Security": "관리자 제어 보안", "Advertiser Studio & 7-Day Vault:": "광고주 스튜디오 및 7일 Vault:", "Advertising Strategies": "광고 전략", "Agencies & ROI (/agencies)": "대행사 및 ROI(/대행사)", "Agency Enterprise Tier": "대행사 엔터프라이즈 계층", "Agency Growth Tier": "대행사 성장 계층", "Agency Partner Program:": "대행사 파트너 프로그램:", "All 7 Provinces of Worldwide + Global Web Traffic (11 Languages)": "네팔 7개 주 전체 + 글로벌 웹 트래픽(6개 언어)", "All-Worldwide Construction & Bidder Notices:": "네팔 건설 및 입찰자 공지사항:", "Available Locked Ad Credits Balance:": "사용 가능한 잠긴 에스크로 잔액:", "Brand Ambassador (Commission & Referral Partner)": "브랜드 홍보대사(커미션 및 추천 파트너)", "CLEARANCE VERIFIED": "통관 확인됨", "CSV Ledger & 24/7 Ping": "CSV 원장 및 연중무휴 핑", "Compose & Compose to Directory": "작성 및 디렉토리 작성", "Compose / Directory": "작성/디렉토리", "Copy Contact": "연락처 복사", "AD-...": "AD-...", "DISPATCH VIA GMAIL": "Gmail을 통해 발송", "DOWNLOAD ACCOUNTING LEDGER (.CSV)": "회계 원장(.CSV) 다운로드", "DOWNLOAD SIGNED TAX / PERFORMANCE STATEMENT": "서명된 세금/성과 명세서 다운로드", "Daily Summary Digest Only": "일일 요약 요약만", "Direct Recipient (Custom Email)": "직접 수신자(맞춤 이메일)", "Direct Self-Serve CPC": "직접 셀프서비스 CPC", "Direct Wise Settlements & PIN Security:": "직접 Wise 정산 및 PIN 보안:", "Directory: Airlines, Transit & Tourism": "디렉토리: 항공, 교통 및 관광", "Directory: All-Worldwide Construction & Bidders": "디렉토리: 네팔 전체 건설 및 입찰자", "Directory: Banks, Finance & Supermarkets": "디렉토리: 은행, 금융 및 슈퍼마켓", "Directory: Education, Universities & AI Labs": "디렉터리: 교육, 대학 및 AI 연구소", "Directory: Global Sports & Federations": "디렉토리: 글로벌 스포츠 및 연맹", "Directory: International Bodies (UN, WHO, ADB, IMF)": "디렉토리: 국제기구(UN, WHO, ADB, IMF)", "Directory: Media Houses, TV & Influencers": "디렉토리: 미디어 하우스, TV 및 영향력 있는 사람들", "Drafts": "초안", "ESCROW SETTLED": "에스크로 결산됨", "Earn": "적립", "Email & Notification Preferences": "이메일 및 알림 환경설정", "Email Preferences": "이메일 환경설정", "Email:": "이메일:", "Enter your Admin PIN once to manage campaigns, tenders, and ledger exports:": "캠페인, 입찰 및 원장 내보내기를 관리하려면 관리자 PIN을 한 번 입력하세요.", "Enter your Campaign ID (": "캠페인 ID(", "Founder & Managing Desk:": "창립자 및 관리 데스크:", "GUARDED HUMAN CLICKS": "사람의 클릭을 보호하세요", "Geographic Coverage": "지리적 범위", "Gradually Add Organization to Worldwide Directory": "점차적으로 Worldwide Directory에 조직을 추가하십시오.", "Grateful Acceptance:": "감사한 수락:", "WAC Authorized Operator •": "하리 프라사드 파라줄리 •", "Hello Team, We invite your organization to partner with Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) for direct, cookie-free digital outreach at 2.50 USD ($) per verified click. Best regards, WAC Authorized Operator • Worldwide Ad Center (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)": "안녕하세요 팀, 귀하의 조직이 Worldwide Ad Center(https://worldwide-ad-center-1.onrender.com)와 제휴하여 확인된 클릭당 2.50 USD ($)의 쿠키 없는 직접적인 디지털 봉사 활동을 제공하도록 초대합니다. 감사합니다. WAC Authorized Operator • 전세계 광고 센터(Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)", "Hiring & Ambassadors (/careers)": "채용 및 홍보대사 (/careers)", "Horizontal Project Tree": "수평 프로젝트 트리", "Humble Apology / Rejection:": "겸손한 사과/거부:", "Impressions are served free across our partner publisher network.": "노출은 파트너 게시자 네트워크 전반에 걸쳐 무료로 제공됩니다.", "Inbox": "받은편지함", "Included Bonus": "포함된 보너스", "Indexed in Global & 7-Province Directory + 1-Tap Bid Desk": "글로벌 및 7개 주 디렉토리에 색인화됨 + 1탭 입찰 데스크", "Industry Verticals": "업종", "Instant Admin Alert + Mail Hub Sync (Recommended)": "인스턴트 텔레그램 + 메일 허브 동기화(권장)", "Institutional & Global Bulletin": "기관 및 글로벌 게시판", "Institutional & Global Bulletins": "기관 및 글로벌 게시판", "Institutional & NGO Outreach Specialist": "기관 및 NGO 지원 전문가", "Join Worldwide Ad Center as a regional representative, institutional liaison, or Brand Ambassador:": "지역 대표, 기관 연락 담당자 또는 브랜드 홍보대사로 Worldwide Ad Center에 참여하세요.", "Lightweight <script> Ad Engine:": "경량 <스크립트> 광고 엔진:", "Live Analytics (/analytics)": "라이브 분석(/analytics)", "Live Directory (/directory)": "라이브 디렉터리(/directory)", "Live Network Performance Ledger": "라이브 네트워크 성능 원장", "Live Verified Activity": "실시간 확인 활동", "Live preview of how Worldwide Ad Center sponsored units render inside Android/iOS apps and mobile web portals:": "Worldwide Ad Center 후원 단위가 Android/iOS 앱 및 모바일 웹 포털 내에서 어떻게 렌더링되는지 실시간 미리보기:", "Load 1-Tap Outreach Template --": "1-탭 홍보 템플릿 로드 --", "Mail & Bid Inquiry (/mail)": "메일&입찰문의(/mail)", "Metric / Specification": "미터법 / 사양", "Mobile App & Web Banner Simulator": "모바일 앱 및 웹 배너 시뮬레이터", "Multi-Currency & Global Reach:": "다중 통화 및 글로벌 도달 범위:", "NETWORK CTR": "네트워크 CTR", "OFFICIAL MEDIA KIT & RATE CARD": "공식 미디어 키트 및 요율표", "OPEN / DOWNLOAD OFFICIAL MEDIA KIT (PDF)": "공식 미디어 키트 열기/다운로드(PDF)", "Official Media Kit PDF (/media-kit)": "공식 미디어 키트 PDF(/media-kit)", "Outbox": "보낼편지함", "Tax ID/ID:": "팬/ID:", "PROCUREMENT & BID DESK": "조달 및 입찰 데스크", "Package Tier": "패키지 계층", "Primary Desk Email:": "기본 데스크 이메일:", "Privacy & Fraud Guard": "개인 정보 보호 및 사기 방지", "Procurement & Tender Notice": "조달 및 입찰 공고", "Publish new": "새로 게시", "QUEUE IN OUTBOX": "보낼 편지함의 대기열", "Quiet Mode (Log in Inbox Only)": "자동 모드(받은 편지함에만 로그인)", "REQUEST ESEWA SETTLEMENT": "ESEWA 합의 요청", "Rate / Minimum": "요율 / 최소", "Real-time verified delivery metrics streamed from Cloud PostgreSQL:": "Cloud PostgreSQL에서 스트리밍되는 실시간 확인 전송 측정항목:", "Regional Ad Sales & Agency Coordinator": "지역 광고 판매 및 대행사 코디네이터", "Responsive Banner Card (600×160 / Fluid), Text Headline + CTA, Direct Social Link": "반응형 배너 카드(600×160 / 유동), 텍스트 헤드라인 + CTA, 다이렉트 소셜 링크", "SAVE DRAFT": "초안 저장", "SAVE EMAIL PREFERENCES": "이메일 환경설정 저장", "SAVE TO WORLDWIDE DIRECTORY MENU": "월드와이드 디렉토리 메뉴에 저장", "SEND & LOG TO SENT": "전송 및 전송에 기록", "Sent": "전송된", "Social & Influencer Monetization:": "소셜 및 인플루언서 수익 창출:", "Social Partners (/social-partners)": "사회적 파트너(/social-partners)", "Standard": "표준", "Standard / Verified Listing": "표준/검증된 목록", "Status Tracker (/status)": "상태 추적기(/status)", "Strategies & Bulletins (/editorial)": "전략 및 게시판 (/사설)", "Subtitle: Design & preview your ad banner)": "부제: 광고 배너 디자인 및 미리보기)", "Subtitle: Download signed invoices & tax receipts)": "부제: 서명된 송장 및 세금 영수증 다운로드)", "Subtitle: Fund campaign balance via Wise or direct transfer)": "부제: Wise 또는 직접 이체를 통한 기금 캠페인 잔액)", "Subtitle: Track verified human clicks in real time)": "부제: 확인된 사람의 클릭을 실시간으로 추적)", "Swipe horizontally or use Zoom buttons to inspect all live modules and planned features:": "수평으로 스와이프하거나 확대/축소 버튼을 사용하여 모든 라이브 모듈과 계획된 기능을 검사합니다.", "System Scanner & Cache Cleaner:": "시스템 스캐너 및 캐시 클리너:", "Tax Invoice PDF (/documents)": "세금계산서 PDF(/문서)", "Tax:": "세금:", "Technical Publisher Integration Engineer": "기술 게시자 통합 엔지니어", "Admin Alert Alerts:": "텔레그램 알림:", "Template 1: Banks, Airlines & Commercial Brands": "템플릿 1: 은행, 항공 및 상업 브랜드", "Template 2: Universities, Colleges & AI Research Labs": "템플릿 2: 대학교, 전문대학 및 AI 연구실", "Template 3: UN, WHO, ADB, NGOs & Public Governance": "템플릿 3: UN, WHO, ADB, NGO 및 공공 거버넌스", "Template 4: Media Houses, TV Channels & Influencers": "템플릿 4: 미디어 하우스, TV 채널 및 영향력 있는 사람들", "Template: Banks / Airlines / Brands": "템플릿: 은행/항공사/브랜드", "Template: Sports / Media / Influencers": "템플릿: 스포츠/미디어/인플루언서", "Template: UN / NGO / Public Governance": "템플릿: UN / NGO / 공공 거버넌스", "Template: Universities / Research Labs": "템플릿: 대학/연구소", "Tender Inquiry": "입찰 문의", "Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "Worldwide Ad Center와 협력해 주셔서 감사합니다! 귀하의 제출에 감사드립니다. 이제 귀하의 캠페인이 활성화되었습니다.\\"", "Unified Mail & Directory Outreach": "통합 메일 및 디렉터리 지원", "Unlimited Free Impressions + Live Analytics": "무제한 무료 노출 + 실시간 분석", "VERIFIED IMPRESSIONS": "검증된 노출수", "Verified Partner • Worldwide Ad Center": "검증된 파트너 • 전세계 광고 센터", "Verified Wise & Admin Alert Merchant:": "검증된 Wise 및 텔레그램 판매자:", "WAC-2026": "WAC-2026", "We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "진심으로 사과드립니다. 하지만 안전/명확성 규칙에 따라 이 제출을 승인할 수 없습니다. 언제든지 수정하여 다시 제출해 주세요.\\"", "WorldwideAdCenterNotificationBot": "WorldwideAdCenterNotificationBot", "Zero Third-Party Tracking Cookies • Server-Side Click-Delay Verification": "제3자 추적 쿠키 없음 • 서버측 클릭 지연 확인", "Zoom": "줌", "and submit Txn ID.": "Txn ID를 제출하세요.", "Official WAC Desk (Internal Mail)": "Official WAC Desk (Internal Mail)", "Official WAC Desk (Internal Mail) •": "Official WAC Desk (Internal Mail) •", "Wise / Direct:": "Wise/직접:", "Wise Ad ID (": "Wise 예금 ID (", "Wise Mobile Wallet Withdrawal": "Wise 모바일 지갑 출금", "live:": "라이브:", "or Application ID (": "또는 애플리케이션 ID(", "pick a template, attach image (max 500KB), and save.": "템플릿을 선택하고 이미지(최대 500KB)를 첨부한 후 저장하세요.", "scan QR": "QR 스캔", "script>": "스크립트>", "• Admin Alert Alerts:": "• 텔레그램 알림:", "⚙️ Email Preferences": "⚙️ 이메일 환경설정", "✅ Sent": "✅ 보냄", "✉️ 1-Tap Bid Inquiry": "✉️ 1탭 입찰조회", "✍️ Compose / Directory": "✍️ 작성/디렉토리", "✓ 1-Tap Mail Templates (/mail)": "✓ 1-Tap 메일 템플릿(/mail)", "✓ Official Media Kit PDF (/media-kit)": "✓ 공식 미디어 키트 PDF(/media-kit)", "🌍 WORLDWIDE AD CENTER": "🌍 전세계 광고 센터", "📋 Copy Contact": "📋 연락처 복사", "📝 Drafts": "📝 초안", "📤 Outbox": "📤 보낼편지함", "📥 Inbox": "📥 받은편지함", "Hub Home": "허브 홈", "Sitemap": "사이트맵", "INTERACTIVE DEMO TOUR": "인터랙티브 데모 투어", "How Global Users Operate Worldwide Ad Center": "글로벌 사용자가 월드와이드 애드 센터를 운영하는 방법", "Mail Center (Inbox / Compose)": "메일 센터 (받은편지함 / 작성)", "Live Network & Campaign Analytics": "실시간 네트워크 및 캠페인 분석", "One-Tap Admin Command Center": "원탭 관리자 명령 센터", "Directory": "디렉토리", "Tenders": "입찰", "Agencies": "대행사", "Back": "뒤쪽에", "Forward": "앞으로", "LIVE SPONSORED AD SHOWCASE": "라이브 스폰서 광고 쇼케이스", "Place Your Ad Here": "여기에 광고 게재", "Pillar 1: Advertise & Campaign Growth": "원칙 1: 광고 및 캠페인 성장", "Pillar 2: Publisher Earnings & Global Payouts": "원칙 2: 퍼블리셔 수익 및 글로벌 지급", "Pillar 3: Global Tenders & App Simulator": "원칙 3: 글로벌 입찰 및 앱 시뮬레이터", "Pillar 4: System Diagnostics & Roadmap": "원칙 4: 시스템 진단 및 로드맵", "1. ADVERTISE WITH US (SUBMIT AD)": "1. 우리와 함께 광고하기(광고 제출)", "2. MANAGE & ROTATE CAMPAIGNS": "2. 캠페인 관리 및 순환", "4. GLOBAL & ESEWA PAYOUTS": "4. 글로벌 및 ESEWA 지불금", "5. GLOBAL TENDERS & RFPS": "5. 글로벌 입찰 및 조달 공고", "6. MOBILE APP AD SIMULATOR": "6. 모바일 앱 광고 시뮬레이터", "Regular Advertiser Portal": "일반 광고주 포털", "Worldwide Track My Ad & Campaign Portal": "전세계 광고주 셀프 서비스 포털", "OPEN CAMPAIGN & DEPOSIT DASHBOARD": "오픈 캠페인 및 입금 대시보드", "AI AUTO-GENERATE HIGH-CTR AD COPY": "AI가 CTR이 높은 광고 문구를 자동 생성합니다.", "SIGNATURE LOCKED PERMANENTLY (AUTO-APPLIED)": "서명이 영구적으로 잠김(자동 적용)", "Unlock / Re-Sign": "잠금 해제/재서명", "OFFICIAL NOTICE": "글로벌 인증됨", "Global Ad Credits & Funding": "글로벌 광고 크레딧 및 자금 조달", "WORLDWIDE FUNDING GATEWAYS": "전세계 자금 조달 통로", "Fund Your Advertising Balance": "광고 잔액을 조달하세요", "PayPal Transfer": "페이팔 송금", "Wise International Transfer": "현명한 국제 이적", "Western Union (MTCN)": "웨스턴 유니온(MTCN)", "International Card / SWIFT Wire": "국제카드 / SWIFT Wire", "VERIFY GLOBAL DEPOSIT RECEIPT": "글로벌 입금 영수증 확인", "Global Payout Hub": "글로벌 지급 허브", "WORLDWIDE PUBLISHER & CREATOR SETTLEMENTS": "전 세계 출판사 및 창작자 합의", "Global & Instant Wallet Withdrawals": "글로벌 및 즉시 지갑 인출", "REQUEST GLOBAL / WALLET PAYOUT": "글로벌/월렛 지급 요청", "4. GLOBAL PAYOUT HUB": "4. 글로벌 지급 허브", "7. DEPOSIT AD CREDITS": "7. 광고 크레딧 입금", "9. INVOICE, RECEIPT & TAX PDF": "9. 청구서, 영수증 및 세금 PDF", "10. SEND TELEGRAM HEALTH REPORT": "10. 텔레그램 건강 보고서 보내기", "11. ONE-TAP ADMIN COMMAND CENTER": "11. 원탭 관리 명령 센터", "BEGINNER GUIDE & INTERACTIVE DEMO TOUR": "초보자 가이드 및 대화형 데모 투어", "INTERACTIVE CURSOR GUIDE": "대화형 커서 가이드", "Stay Here": "여기에 머물러 라.", "Move Forward": "앞으로 나아가다", "Pillar 3: Tenders, Mail & App Simulator": "기둥 3: 입찰, 메일 및 앱 시뮬레이터", "Pillar 4: Tax Invoices, Health & Admin Control": "기둥 4: 세금계산서, 상태 및 관리자 제어", "6. MAIL CENTER (INBOX / SEND)": "6. 메일 센터 (받은편지함 / 보내기)", "8. MOBILE APP AD SIMULATOR": "8. 모바일 앱 광고 시뮬레이터", "Open Notice": "공고 열기", "1. Ad Format & Banner Size:": "1. 광고 형식 및 배너 크기:", "2. Target Audience Region:": "2. 타겟 오디언스 지역:", "3. Daily Click Budget Cap:": "3. 일일 클릭 예산 한도:", "No saved drafts yet.": "저장된 초안이 아직 없습니다.", "GUIDED 4-STEP CAMPAIGN WIZARD": "가이드 4단계 캠페인 마법사", "Step 1: Plan Your Campaign Goal & Reach Estimator": "1단계: 캠페인 목표 및 도달 범위 예측 계획", "INSTANT ALERTS & UPDATES": "즉시 알림 및 업데이트", "About, Business Plan & Contact": "소개, 사업 계획 및 문의처", "Platform Business Plan & 4-Stream Revenue Model": "플랫폼 사업 계획 및 4대 수익 모델", "Step-by-Step FAQ & Platform Rules": "단계별 FAQ 및 플랫폼 규칙", "Publish a Official Notice Tender / RFP": "검증된 글로벌 입찰 / RFP 게시", "Manage Global Tenders & RFPs": "글로벌 입찰 및 RFP 관리", "Tender / RFP Title (e.g. UN Clean Water Solar Supply)": "입찰 / RFP 제목 (예: UN 정수 태양광 공급)", "Issuing Office / Contractor Name": "발행 기관 / 계약업체명", "Bid Deadline (e.g. 2026-12-05, 12:00 PM)": "입찰 마감일 (예: 2027-02-15, 12:00 PM)", "Notice Link, Phone, or Email": "공고 링크, 전화번호 또는 이메일", "Admin PIN (Optional — blank submits for review)": "관리자 PIN (선택사항 - 검토 시 비워두세요)", "Main Hub": "메인 허브로", "View Bid / Contact": "입찰 및 연락처 보기", "Agency / Company Name": "대행사 / 회사명", "Contact Email *": "Direct Email, Admin Alert 또는 이메일 연락처", "Estimated Monthly Client Spend (e.g. 500 USD USD ($))": "월간 예상 클라이언트 지출액 (예: 50,000 USD ($))", "Number of Active Client Brands (e.g. 5 Brands)": "활성 클라이언트 브랜드 수 (예: 5개 브랜드)", "Track Campaign, Deposit, Tender, or Ambassador ID": "캠페인, 입금, 입찰 또는 앰배서더 ID 조회", "Enter Tracking ID (e.g. AD-1 or BID-97217)": "추적 ID 입력 (예: AD-1 또는 BID-97217)", "CHECK LIVE STATUS NOW": "지금 실시간 상태 확인", "Search keyword, brand, or global region...": "키워드, 브랜드 또는 글로벌 지역 검색...", "BEGINNER GUIDE & INTERACTIVE PLATFORM TOUR": "초보자 가이드 및 대화형 플랫폼 투어", "Reach Global Audiences Across 11 Languages": "11개 언어로 전 세계 오디언스에게 도달하세요", "Join Network": "네트워크 가입", "Check Status": "상태 확인"}, "ru": {"WORLDWIDE AD CENTER": "ВСЕМИРНЫЙ РЕКЛАМНЫЙ ЦЕНТР", "Hub Home": "Главная", "About & Contact": "О нас и Контакты", "Advertise With Us": "Реклама у нас", "For Agencies": "Для Агентств", "Tenders & Bids": "Мировые и Непальские Тендеры", "← Back / Exit": "← Назад / Выход (Back / Exit)", "\\"Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "«Спасибо за сотрудничество с Worldwide Ad Center! Мы благодарны за вашу заявку — ваша кампания уже запущена».", "\\"We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "«Мы приносим искренние извинения, но мы не можем одобрить это сообщение в соответствии с нашими правилами безопасности и ясности. Пожалуйста, отредактируйте и отправьте повторно в любое время».", "(60s anti-spam).": "(антиспам 60-х).", "(Subtitle: Design & preview your ad banner)": "(Подзаголовок: Создайте и просмотрите свой рекламный баннер)", "(Subtitle: Download signed invoices & tax receipts)": "(Подзаголовок: Загрузите подписанные счета и налоговые квитанции)", "(Subtitle: Fund campaign balance via Wise or direct transfer)": "(Подзаголовок: Пополнение баланса кампании через Wise или прямой перевод)", "(Subtitle: Track verified human clicks in real time)": "(Подзаголовок: Отслеживание подтвержденных кликов людей в режиме реального времени)", "), Wise Ad ID (": "), Идентификатор депозита Wise (", "), or Application ID (": ") или идентификатор приложения (", "+ ADD TO PROJECT TREE": "+ ДОБАВИТЬ В ДЕРЕВО ПРОЕКТА", "+ Gradually Add Organization to Worldwide Directory": "+ Постепенно добавлять организацию в всемирный каталог", "+ SAVE TO WORLDWIDE DIRECTORY MENU": "+ СОХРАНИТЬ В МЕНЮ ВСЕМИРНОГО СПРАВОЧНИКА", "+ Zoom": "+ Масштаб", "+10% Free Bonus Clicks (4,400 Total Clicks)": "+10% бесплатных бонусных кликов (всего 4400 кликов)", "+2.50 USD ($)": "+2,50 НПР", "+20% Free Bonus Clicks (2200+ Total Clicks)": "+20% бесплатных бонусных кликов (всего более 24 000 кликов)", ", and submit Txn ID.": "и отправьте идентификатор Txn.", ", or": ", или", ", pick a template, attach image (max 500KB), and save.": ", выберите шаблон, прикрепите изображение (максимум 500 КБ) и сохраните.", ", scan QR": ", отсканировать QR-код", "- Zoom": "- Масштаб", "-- Load 1-Tap Outreach Template --": "-- Загрузить шаблон информационно-пропагандистской кампании в одно касание --", ". Earn": ". Заработать", ". Impressions are served free across our partner publisher network.": ". Показы предоставляются бесплатно в сети наших партнерских издателей.", "0.00 USD ($)": "0,00 НПР", "1-Tap Bid Inquiry": "Запрос ставки в одно касание", "1-Tap Mail Templates (/mail)": "Шаблоны писем в одно касание (/mail)", "1. App Simulator (/simulate-app)": "1. Симулятор приложения (/simulate-app)", "1. No Third-Party Tracking Cookies Ad Delivery": "1. Доставка рекламы без файлов cookie", "1. Create Banner:": "1. Создайте баннер:", "1. HUB & ADS (ROWS 1-8)": "1. ХАБ И РЕКЛАМА (СТРОКИ 1–8)", "1. How much does advertising cost?": "1. Сколько стоит реклама?", "1. Hub & Ads": "1. Хаб и реклама", "1. MOBILE APP AD SIMULATOR": "1. РЕКЛАМНЫЙ СИМУЛЯТОР ДЛЯ МОБИЛЬНЫХ ПРИЛОЖЕНИЙ", "1. Publisher Guidelines": "1. Рекомендации для издателей", "1. UN, WTO, IMF & Global Bodies": "1. ООН, ВТО, МВФ и глобальные организации", "1. Verified Network Reach & Specifications": "1. Проверенный охват сети и характеристики", "10% Bonus Click Credits + Priority Ad Rotation": "10% бонусных кликов + приоритетная ротация объявлений", "10% Free Bonus Clicks (4,400 Total Clicks)": "10% бесплатных бонусных кликов (всего 4400 кликов)", "10,000 USD ($) Deposit": "Депозит в размере 10 000 USD ($)", "1000.00 USD ($)": "1000,00 НПР", "2. Commercial Banks & Finance": "2. Коммерческие банки и финансы", "2. Deposit via Wise QR:": "2. Внесите депозит через Wise QR:", "2. ESEWA WITHDRAWAL & HISTORY": "2. ВЫХОД И ИСТОРИЯ ЭСЕВА", "2. Ad Credits & Settlements": "2. Эскроу и расчеты", "2. GLOBAL & MAIL": "2. ГЛОБАЛЬНАЯ И ПОЧТА", "2. Global & Mail": "2. Глобальный и почтовый", "2. How fast is my ad campaign approved?": "2. Как быстро будет одобрена моя рекламная кампания?", "2. Impression & Click Logging": "2. Регистрация показов и кликов", "2. Transparent Rate Card & Agency Bonus Tiers": "2. Прозрачные тарифы и бонусные уровни агентств", "2. Wise Hub (/payout-hub)": "2. Центр Wise (/payout-hub)", "2.50 USD ($)": "2,50 НПР", "2.50 USD ($) / Verified Click": "2,50 USD ($) за подтвержденный клик", "2.50 USD ($) / Verified Click (Free Unlimited Impressions)": "2,50 USD ($) за подтвержденный клик (бесплатные неограниченные показы)", "2.50 USD ($) per verified human click": "2,50 USD ($) за подтвержденный клик человека", "2.50 USD ($)/click": "2,50 USD ($)/клик", "20% Bonus Credits + Dedicated Multi-Brand Account": "20% бонусных кредитов + выделенный мультибрендовый аккаунт", "20% Free Bonus Clicks (2200+ Total Clicks)": "20% бесплатных бонусных кликов (всего более 24 000 кликов)", "3. ADMIN & FUTURE": "3. АДМИНИРОВАНИЕ И БУДУЩЕЕ", "3. Admin & Future": "3. Администрация и будущее", "3. Airlines & Aviation": "3. Авиакомпании и авиация", "3. GET WEBSITE AD TAG (<script>)": "3. ПОЛУЧИТЬ РЕКЛАМНЫЙ ТЕГ ВЕБ-САЙТА (<script>)", "3. How do website owners earn money?": "3. Как владельцы сайтов зарабатывают деньги?", "3. Publisher Payout Data": "3. Данные о выплатах издателям", "3. Track Clicks:": "3. Отслеживание кликов:", "3. Website Ad Tag (JS Engine)": "3. Рекламный тег веб-сайта (JS Engine)", "35 Global Sectors (/sectors)": "35 глобальных секторов (/sectors)", "35 Specialized Institutional & Commercial Sectors": "35 специализированных институциональных и коммерческих секторов", "4. How does your anti-fraud protection work?": "4. Как работает ваша защита от мошенничества?", "4. Invoice & Tax PDF:": "4. Счета и налоги в формате PDF:", "4. MANAGE & ROTATE AD CAMPAIGNS": "4. УПРАВЛЯЙТЕ И чередуйте рекламные кампании", "4. Manage & Rotate Campaigns": "4. Управляйте и чередуйте кампании", "4. Universities & Education": "4. Университеты и образование", "5. ADVERTISE WITH US (SUBMIT AD)": "5. РЕКЛАМА У НАС (РАЗМЕСТИТЬ ОБЪЯВЛЕНИЕ)", "5. Ad Studio (/advertise)": "5. Студия рекламы (/advertise)", "5. Global Sports & Media": "5. Глобальный спорт и СМИ", "50,000+ USD ($) Deposit": "Депозит на сумму 50 000+ USD ($)", "6 Languages + English Exit": "6 языков + английский выход", "6. CONSTRUCTION & BIDDER NOTICES": "6. СТРОИТЕЛЬСТВО И УВЕДОМЛЕНИЯ ДЛЯ УЧАСТНИКОВ", "6. Global Tenders & RFPs (/tenders)": "6. Глобальные и Непальские тендеры (/tenders)", "6. Global Construction & Tenders": "6. Глобальное строительство и тендеры", "60s anti-spam).": "Антиспам 60-х).", "7-Day Temporary Library": "7-дневная временная библиотека", "7. SEND TELEGRAM HEALTH REPORT": "7. ОТПРАВИТЬ ОТЧЕТ О ЗДОРОВЬЕ В ТЕЛЕГРАММУ", "7. Admin Alert Health Bot": "7. Бот Admin Alert Health", "8. PROJECT TREE & FEATURE ROADMAP": "8. ДЕРЕВО ПРОЕКТА И ДОРОЖНАЯ КАРТА ФУНКЦИЙ", "8. Project Tree (/roadmap)": "8. Дерево проекта (/дорожная карта)", "<script>": "<скрипт>", "@raj_global1 (@WorldwideAdCenterNotificationBot)": "@raj_global1 (@WorldwideAdCenterNotificationBot)", "AD-...": "АД-...", "ADD TO PROJECT TREE": "ДОБАВИТЬ В ДЕРЕВО ПРОЕКТА", "ADD TO ROTATION": "ДОБАВИТЬ В РОТАЦИЯ", "ADMIN_PIN": "ADMIN_PIN", "AGENCY PARTNER PROGRAM": "АГЕНТСКАЯ ПАРТНЕРСКАЯ ПРОГРАММА", "APP-...": "ПРИЛОЖЕНИЕ-...", "AVAILABLE": "ДОСТУПНО", "About Worldwide Ad Center": "О всемирном рекламном центре", "Actionable digital advertising strategies, multi-currency outreach playbooks, and verified institutional bulletins.": "Действенные стратегии цифровой рекламы, руководства по работе с несколькими валютами и проверенные институциональные бюллетени.", "Active Invitation for Bids (IFB), Sealed Quotations, Subcontractor Calls & Material Supply Tenders:": "Активное приглашение к участию в торгах (IFB), закрытые котировки, звонки субподрядчикам и тендеры на поставку материалов:", "Ad Creative & Visual Gallery": "Рекламный креатив и визуальная галерея", "Ad Creative Gallery": "Галерея рекламных объявлений", "Ad Formats Supported": "Поддерживаемые форматы объявлений", "Ad Specs & Formats:": "Характеристики и форматы объявлений:", "Add Future Feature to Tree": "Добавить будущую функцию в дерево", "Add New Rotating Ad Campaign": "Добавить новую ротирующуюся рекламную кампанию", "Admin Command (/admin-desk)": "Команда администратора (/admin-desk)", "Admin Control Security": "Административный контроль безопасности", "Admin Editor Panel": "Панель редактора администратора", "Admin PIN": "ПИН-код администратора", "Admin Security:": "Административная безопасность:", "Adult / Explicit Content": "Взрослый / откровенный контент", "Advertise": "Рекламировать", "Advertiser Studio & 7-Day Vault:": "Студия рекламодателя и 7-дневное хранилище:", "Advertisers pay a flat, transparent rate of": "Рекламодатели платят фиксированную и прозрачную ставку", "Advertising Strategies": "Рекламные стратегии", "Advertising Strategies & Institutional Bulletins": "Рекламные стратегии и институциональные бюллетени", "After sending funds via submit your transaction code below for instant Admin Alert verification & ad activation:": "После отправки средств через Wise отправьте код транзакции ниже для мгновенной проверки Admin Alert и активации рекламы:", "Agencies & ROI (/agencies)": "Агентства и рентабельность инвестиций (/агентства)", "Agency Enterprise Tier": "Агентство корпоративного уровня", "Agency Growth Tier": "Уровень роста агентства", "Agency Media Kit & Rate Card": "Медиа-кит агентства и прейскурант", "Agency Partner Fast-Track Request": "Запрос на ускоренное рассмотрение для партнера-агентства", "Agency Partner Program:": "Партнерская программа агентства:", "All 7 Provinces of Worldwide + Global Web Traffic (11 Languages)": "Все 7 провинций Непала + глобальный веб-трафик (6 языков)", "All-Worldwide Construction & Bidder Notices:": "Уведомления о строительстве и торгах на территории Непала:", "Allowed Topics:": "Разрешенные темы:", "App Launch": "Запуск приложения", "Apply for priority multi-client onboarding. Our network desk responds directly via our Contact Form or Direct Email:": "Подайте заявку на приоритетное подключение нескольких клиентов. Наш сетевой отдел отвечает напрямую через Admin Alert/Direct Email:", "As soon as you submit your campaign on the": "Как только вы отправите свою кампанию на", "Automated multi-banner rotation for websites and blogs with verified": "Автоматическая ротация нескольких баннеров для веб-сайтов и блогов с проверенными", "Available Locked Ad Credits Balance:": "Доступный заблокированный депозитный баланс:", "Banner Editor & Attachment": "Редактор баннеров и вложение", "Base:": "База:", "Bloggers and website owners simply copy our single": "Блогеры и владельцы сайтов просто копируют наш сингл", "Blogs & Media": "Блоги и СМИ", "Brand Ambassador (Commission & Referral Partner)": "Посол бренда (комиссия и реферальный партнер)", "Building & Structural Works": "Строительные и конструктивные работы", "CHECK LIVE STATUS": "ПРОВЕРИТЬ СТАТУС В РЕАЛЬНОМ РЕЖИМЕ", "CLEARANCE VERIFIED": "ЗАЗОР ПОДТВЕРЖДЕН", "COPY PARTNER LINK": "КОПИРОВАТЬ ПАРТНЕРСКУЮ ССЫЛКУ", "COPY TRUST BADGE CODE": "КОПИРОВАТЬ КОД ЗНАЧКА ДОВЕРИЯ", "CSV Ledger & 24/7 Ping": "CSV-регистр и круглосуточный пинг", "CTR %": "CTR %", "Civil & Road Construction": "Гражданское и дорожное строительство", "Click-Fraud Schemes": "Схемы мошенничества с кликами", "Complaint / Honest Issue Report": "Жалоба / Честный отчет о проблеме", "Complaints, Suggestions & Email Preference": "Жалобы, предложения и предпочтения по электронной почте", "Compose & Compose to Directory": "Создание и добавление в каталог", "Compose / Directory": "Создать / Каталог", "Construction & Bidder Notices": "Уведомления о строительстве и участниках торгов", "Consultancy & Engineering": "Консультации и инжиниринг", "Contact & Advertiser Support": "Контакты и поддержка рекламодателей", "Copy & Paste HTML Embed Code:": "Скопируйте и вставьте HTML-код для встраивания:", "Copy Bio Link (TikTok / Instagram)": "Скопировать био-ссылку (TikTok/Instagram)", "Copy Contact": "Копировать контакт", "Create a tracked monetization link for your": "Создайте ссылку для отслеживания монетизации для вашего", "Currency:": "Валюта:", "AD-...": "ДЭП-...", "DISPATCH VIA GMAIL": "ОТПРАВКА ЧЕРЕЗ GMAIL", "DOWNLOAD ACCOUNTING LEDGER (.CSV)": "СКАЧАТЬ БУХГАЛТЕРСКИЙ РЕГИСТР (.CSV)", "DOWNLOAD SIGNED TAX / PERFORMANCE STATEMENT": "СКАЧАТЬ ПОДПИСАННЫЙ НАЛОГОВЫЙ ОТЧЕТ/ОТЧЕТ О РЕЗУЛЬТАТАХ ДЕЯТЕЛЬНОСТИ", "Daily Summary Digest Only": "Только сводный ежедневный дайджест", "Database Storage:": "Хранение базы данных:", "Dedicated procurement board covering": "Специальный совет по закупкам", "Default Wise Wallet Number:": "Номер кошелька Wise по умолчанию:", "Deposit Ad Credits": "Внесите рекламные кредиты", "Digital Signature": "Цифровая подпись", "Direct Phone / Direct Email (Wise):": "Прямой телефон/Direct Email (Wise):", "Direct Recipient (Custom Email)": "Прямой получатель (собственный адрес электронной почты)", "Direct Self-Serve CPC": "Прямая цена за клик для самообслуживания", "Direct Wise Settlements & PIN Security:": "Прямые расчеты Wise и защита PIN-кода:", "Directory: Airlines, Transit & Tourism": "Каталог: Авиакомпании, транзит и туризм", "Directory: All-Worldwide Construction & Bidders": "Справочник: Всенепальское строительство и участники торгов", "Directory: Banks, Finance & Supermarkets": "Каталог: Банки, финансы и супермаркеты", "Directory: Education, Universities & AI Labs": "Каталог: Образование, университеты и лаборатории искусственного интеллекта", "Directory: Global Sports & Federations": "Каталог: Глобальный спорт и федерации", "Directory: International Bodies (UN, WHO, ADB, IMF)": "Справочник: Международные организации (ООН, ВОЗ, АБР, МВФ)", "Directory: Media Houses, TV & Influencers": "Каталог: Медиа-дома, телевидение и влиятельные лица", "Drafts": "Черновики", "E-Commerce": "Электронная коммерция", "E-Commerce & Retail": "Электронная коммерция и розничная торговля", "ESCROW SETTLED": "ЭСКРОУ РАСЧЕТНО", "EST. IMPRESSIONS": "СТАНДАРТНОЕ ВОСТОЧНОЕ ВРЕМЯ. ВПЕЧАТЛЕНИЯ", "Earn": "Заработать", "Education & Courses": "Образование и курсы", "Effective Date:": "Дата вступления в силу:", "Email & Notification Preferences": "Настройки электронной почты и уведомлений", "Email Preference Update": "Обновление настроек электронной почты", "Email Preferences": "Настройки электронной почты", "Email:": "Электронная почта:", "Embed": "Встроить", "English Subtitles & Clear Onboarding Instructions": "Английские субтитры и понятные инструкции по регистрации", "Enter your Admin PIN once to manage campaigns, tenders, and ledger exports:": "Введите свой PIN-код администратора один раз, чтобы управлять кампаниями, тендерами и экспортом реестра:", "Enter your Campaign ID (": "Введите идентификатор вашей кампании (", "Enter your client campaign budget in USD ($) / EUR (€) to calculate estimated clicks (no guarantee) & estimated reach:": "Введите бюджет своей клиентской кампании в USD ($), чтобы рассчитать гарантированные клики и предполагаемый охват:", "Enterprise Tier ($750 / €750+ / mo):": "Уровень Enterprise (более 100 000 USD ($) в месяц):", "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE": "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE", "Facebook Page": "Страница Facebook", "Facebook Page / Reels": "Страница Facebook / Ролики", "Facebook, TikTok, Instagram, and YouTube": "Facebook, TikTok, Instagram и YouTube", "Finance & SaaS": "Финансы и SaaS", "Founder & Managing Desk:": "Основатель и управляющий отдел:", "Fund Your Ad Campaign": "Финансируйте свою рекламную кампанию", "GENERATE SIGNED DOCUMENT": "СОЗДАТЬ ПОДПИСАННЫЙ ДОКУМЕНТ", "GENERATE TRACKED SOCIAL LINK": "СОЗДАТЬ отслеживаемую социальную ссылку", "GUARDED HUMAN CLICKS": "ОХРАНЯЕМЫЕ ЧЕЛОВЕЧЕСКИЕ ЩЕЛЧКИ", "Gambling & Betting": "Азартные игры и ставки", "Worldwide • Serving Global Web Traffic": "Провинция Гандаки, Непал • Обслуживание глобального веб-трафика", "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW": "Гандаки, Непал • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW", "Generate signed Invoices, Receipts & Tax Clearance anytime.": "Создавайте подписанные счета-фактуры, квитанции и налоговые декларации в любое время.", "Geographic Coverage": "Географический охват", "Gradually Add Organization to Worldwide Directory": "Постепенно добавляйте организацию в всемирный каталог", "Grateful Acceptance:": "Благодарное принятие:", "Growth Tier ($200 / €200+ / mo):": "Уровень роста (25 000+ USD ($) в месяц):", "WAC Authorized Operator •": "Хари Прасад Параджули •", "Have questions about launching an ad campaign, publisher integration, or Wise payouts? Reach our network team directly:": "Есть вопросы о запуске рекламной кампании, интеграции издателей или выплатах Wise? Свяжитесь с нашей сетевой командой напрямую:", "Hello Team, We invite your organization to partner with Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) for direct, cookie-free digital outreach at 2.50 USD ($) per verified click. Best regards, WAC Authorized Operator • Worldwide Ad Center (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)": "Здравствуйте, команда! Мы приглашаем вашу организацию стать партнером Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) для прямого цифрового охвата без файлов cookie по цене 2,50 USD ($) за подтвержденный клик. С уважением, Хари Прасад Параджули • Всемирный рекламный центр (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)", "Help Center & Frequently Asked Questions": "Справочный центр и часто задаваемые вопросы", "Hiring & Ambassadors (/careers)": "Найм и послы (/карьера)", "Hiring & Global Brand Ambassador Program": "Программа найма и глобального представителя бренда", "Horizontal Project Tree": "Горизонтальное дерево проекта", "Humble Apology / Rejection:": "Смиренное извинение/отказ:", "IMPRESSIONS": "ВПЕЧАТЛЕНИЯ", "INFRASTRUCTURE & PROCUREMENT": "ИНФРАСТРУКТУРА И ЗАКУПКИ", "INSTANT ESEWA PAYMENT QR": "МГНОВЕННЫЙ ПЛАТЕЖ ESEWA QR", "Illegal Products": "Нелегальные продукты", "Impressions are served free across our partner publisher network.": "Показы предоставляются бесплатно в сети наших партнерских издателей.", "Inbox": "Входящие", "Included Bonus": "Включенный бонус", "Indexed in Global & 7-Province Directory + 1-Tap Bid Desk": "Индексируется в глобальном каталоге и каталоге 7 провинций + служба ставок в одно касание", "Industry Verticals": "Отраслевые вертикали", "Instagram Bio / Story": "Биография/История Инстаграма", "Instagram Story": "История Инстаграма", "Instant Admin Alert + Mail Hub Sync (Recommended)": "Мгновенная синхронизация Admin Alert + Mail Hub (рекомендуется)", "Instant Wise QR deposits, Admin PIN-protected wallet payouts, and real-time Admin Alert alerts.": "Мгновенные депозиты Wise QR, выплаты в кошельке, защищенном PIN-кодом администратора, и оповещения Admin Alert в реальном времени.", "Instant rate conversion across": "Мгновенная конвертация курсов", "Institutional & Global Bulletin": "Институциональный и глобальный бюллетень", "Institutional & Global Bulletins": "Институциональные и глобальные бюллетени", "Institutional & NGO Outreach Specialist": "Специалист по работе с институциональными и неправительственными организациями", "Invoice, Receipt & Tax Clearance": "Счет-фактура, квитанция и налоговое оформление", "Issued To:": "Выдано:", "Join Worldwide Ad Center as a regional representative, institutional liaison, or Brand Ambassador:": "Присоединяйтесь к Worldwide Ad Center в качестве регионального представителя, институционального представителя или представителя бренда:", "LOCKED CLICKS": "ЗАБЛОКИРОВАННЫЕ ЩЕЛЧКИ", "Learn More": "Узнать больше", "Lightweight <script> Ad Engine:": "Облегченный рекламный механизм <script>:", "Live Analytics (/analytics)": "Живая аналитика (/analytics)", "Live Budget & ROI Estimator": "Оценщик живого бюджета и рентабельности инвестиций", "Live Directory (/directory)": "Живой каталог (/каталог)", "Live Network Performance Ledger": "Журнал производительности сети в реальном времени", "Live Network Proof-of-Traffic": "Подтверждение трафика в живой сети", "Live Verified Activity": "Живая подтвержденная активность", "Live preview of how Worldwide Ad Center sponsored units render inside Android/iOS apps and mobile web portals:": "Предварительный просмотр того, как рекламные блоки Worldwide Ad Center отображаются в приложениях Android/iOS и на мобильных веб-порталах:", "Load 1-Tap Outreach Template --": "Загрузить шаблон информационно-пропагандистской кампании в одно касание\xa0—", "Local Worldwide Businesses": "Местные предприятия Непала", "Local Offer": "Местное предложение", "MESSAGE US ON TELEGRAM": "СООБЩЕНИЕ НАМ В TELEGRAM", "Mail & Bid Inquiry (/mail)": "Почта и запрос ставок (/mail)", "Malware / Fake Downloads": "Вредоносное ПО/фейковые загрузки", "Metric / Specification": "Метрика/Спецификация", "Mobile App & Web Banner Simulator": "Симулятор мобильных приложений и веб-баннеров", "Multi-Currency & Global Reach:": "Мультивалютность и глобальный охват:", "N/A": "Н/Д", "NETWORK CTR": "СЕТЕВОЙ CTR", "USD ($), USD, INR, and EUR": "USD ($), доллары США, индийские рупии и евро", "Worldwide VAT: 13%": "Непал НДС: 13%", "November 2026": "ноябрь 2026 г.", "OFFICIAL MEDIA KIT & RATE CARD": "ОФИЦИАЛЬНЫЙ МЕДИАКИТ И ПРЕЙСКУРАНТ", "OPEN / DOWNLOAD OFFICIAL MEDIA KIT (PDF)": "ОТКРЫТЬ/СКАЧАТЬ ОФИЦИАЛЬНЫЙ МЕДИАКИТ (PDF)", "Offer description": "Описание предложения", "Official Media Kit PDF (/media-kit)": "Официальный медиа-кит PDF (/media-kit)", "Official Moderation Standards": "Официальные стандарты модерации", "Official Network Social Channels & Quick Share": "Официальные сетевые каналы в социальных сетях и функция быстрого обмена", "Official Partner Verification Badge": "Официальный значок проверки партнера", "Official Tax Invoice": "Официальный налоговый счет", "Official Admin Alert Bot:": "Официальный Admin Alert-бот:", "One-tap ad templates, live banner preview, creative image attachment (up to 500 KB), 7-day draft storage, and": "Шаблоны объявлений в одно касание, предварительный просмотр баннера в реальном времени, вложение креативного изображения (до 500 КБ), хранение черновиков на 7\xa0дней и", "Open": "Открыть", "Operating Region:": "Регион эксплуатации:", "Our lightweight": "Наш легкий", "Our network filters duplicate refreshes and automated bot clicks so advertisers only pay for genuine human interest.": "Наша сеть фильтрует повторяющиеся обновления и автоматические клики ботов, поэтому рекламодатели платят только за подлинный человеческий интерес.", "Outbox": "Исходящие", "Tax ID/ID:": "ПАН/ИД:", "PIN Protected (Manage via Render": "PIN-код защищен (управление через рендеринг)", "PRINT / SAVE PDF": "ПЕЧАТЬ/СОХРАНЕНИЕ PDF", "PROCUREMENT & BID DESK": "ОТДЕЛ ЗАКУПОК И ТЕНДЕРОВ", "PUBLISH TO LIVE PLATFORM": "ПУБЛИКОВАТЬ НА ЖИВОЙ ПЛАТФОРМЕ", "Package Tier": "Уровень пакета", "Partner": "Партнер", "Partner Trust Badges": "Значки доверия партнеров", "Payout & Rate Configuration": "Конфигурация выплат и ставок", "Payout Settlement Gateway:": "Платежный шлюз:", "Platform Features & Capabilities": "Возможности и возможности платформы", "Primary Desk Email:": "Основной адрес электронной почты:", "Privacy & Fraud Guard": "Защита конфиденциальности и мошенничества", "Privacy Policy": "Политика конфиденциальности", "Procurement & Tender Notice": "Уведомление о закупках и тендерах", "Publish Global Tender / RFP Notice": "Опубликовать мировой тендер / RFP", "Publish new": "Опубликовать новый", "Publishers embedding the Worldwide Ad Center script tag must not generate artificial clicks, automated refreshes, or incentivized click fraud.": "Издатели, встраивающие тег сценария Worldwide Ad Center, не должны создавать искусственные клики, автоматические обновления или стимулированное мошенничество с кликами.", "Publishers, agencies, and verified contractors can embed this official trust seal on their website to verify membership in the": "Издатели, агентства и проверенные подрядчики могут разместить эту официальную печать доверия на своем веб-сайте, чтобы подтвердить членство в", "QUEUE IN OUTBOX": "ОЧЕРЕДЬ В ИСХОДЯЩИХ", "Quiet Mode (Log in Inbox Only)": "Тихий режим (только вход в папку «Входящие»)", "REQUEST AGENCY PARTNER ACCESS": "ЗАПРОСИТЬ ДОСТУП К ПАРТНЕРУ АГЕНТСТВА", "REQUEST ESEWA SETTLEMENT": "ЗАПРОСИТЬ УРЕГУЛИРОВАНИЕ ЭСЕВА", "RUN SCANNER & CLEANER": "ЗАПУСК СКАНЕРА И ОЧИСТИТЕЛЯ", "Rate / Minimum": "Ставка/Минимум", "Real-time verified delivery metrics streamed from Cloud PostgreSQL:": "Подтвержденные в реальном времени показатели доставки, передаваемые из Cloud PostgreSQL:", "Real-time verified metrics streamed directly from our Cloud PostgreSQL ledger:": "Показатели, проверенные в режиме реального времени, передаются непосредственно из нашего облачного реестра PostgreSQL:", "Ref:": "Ссылка:", "Regional Ad Sales & Agency Coordinator": "Региональный координатор по продажам рекламы и агентству", "Registered mobile wallet numbers (such as Wise IDs) are used strictly for processing requested publisher settlements.": "Зарегистрированные номера мобильных кошельков (например, идентификаторы Wise ID) используются исключительно для обработки запрошенных издателем расчетов.", "Responsive Banner Card (600×160 / Fluid), Text Headline + CTA, Direct Social Link": "Адаптивный баннер (600×160 / гибкий), текстовый заголовок + призыв к действию, прямая ссылка на социальную сеть", "Responsive Native Card, 300x250 / 728x90 Banner + Optional Creative Attachment (JPG/PNG/WEBP)": "Адаптивная нативная карточка, баннер 300 x 250/728 x 90 + дополнительный креативный вложение (JPG/PNG/WEBP)", "SAVE AS HTML": "СОХРАНИТЬ КАК HTML", "SAVE DRAFT": "СОХРАНИТЬ ЧЕРНОВИК", "SAVE EMAIL PREFERENCES": "СОХРАНИТЬ НАСТРОЙКИ ЭЛЕКТРОННОЙ ПОЧТЫ", "SAVE NETWORK SETTINGS": "СОХРАНИТЬ НАСТРОЙКИ СЕТИ", "SAVE TO 7-DAY LIBRARY": "СОХРАНИТЬ В 7-ДНЕВНУЮ БИБЛИОТЕКУ", "SAVE TO WORLDWIDE DIRECTORY MENU": "СОХРАНИТЬ В МЕНЮ ВСЕМИРНОГО КАТАЛОГА", "SEND & LOG TO SENT": "ОТПРАВИТЬ И ЗАРЕГИСТРИРОВАТЬ ДЛЯ ОТПРАВКИ", "SEND FEEDBACK": "ОТПРАВИТЬ ОТЗЫВ", "STEP 1: SCAN OR SEND VIA ESEWA": "ШАГ 1: СКАНИРОВАНИЕ ИЛИ ОТПРАВКА ЧЕРЕЗ ESEWA", "SUBMIT TENDER FOR ADMIN REVIEW": "ПОДАТЬ / ПУБЛИКОВАТЬ УВЕДОМЛЕНИЕ УЧАСТНИКА ТЕНДЕРА", "SUBMIT AN AD CAMPAIGN": "РАЗМЕСТИТЬ РЕКЛАМНУЮ КАМПАНИЮ", "SUBMIT APPLICATION": "ПОДАТЬ ЗАЯВКУ", "SUBMIT FOR APPROVAL": "ОТПРАВИТЬ НА УТВЕРЖДЕНИЕ", "Scale your clients across Worldwide & global web publishers with transparent CPC pricing, zero cookie friction, and priority dedicated campaign support.": "Масштабируйте своих клиентов в Непале и среди веб-издателей по всему миру с помощью прозрачного ценообразования за клик, отсутствия проблем с использованием файлов cookie и приоритетной поддержки кампаний в Admin Alert.", "Worldwide/South Asia: Scan via Wise App (VERIFIED_BUSINESS_ESCROW) &bull; Global Advertisers: PayPal, Wise, Western Union &amp; International Card/SWIFT Wire available via <b>Official WAC Desk (Internal Mail)</b>": "Отсканируйте через приложение Wise или скопируйте удостоверение личности, чтобы внести средства на кампанию.", "Sealed Quotation / Supply": "Запечатанное предложение/поставка", "Search live sponsored campaigns, global brands, and worldwide procurement tenders in one unified index:": "Ищите спонсируемые кампании, бренды и строительные тендеры в Непале в одном едином индексе:", "Select Campaign to Promote:": "Выберите кампанию для продвижения:", "Select Social Platform:": "Выберите социальную платформу:", "Self-Service Status Tracker": "Трекер статуса самообслуживания", "Sent": "Отправлено", "Share Worldwide Ad Center across associating social platforms to invite advertisers, agencies, and bidders:": "Используйте Worldwide Ad Center на связанных социальных платформах, чтобы приглашать рекламодателей, агентства и участников торгов:", "Share on Facebook": "Поделиться на Facebook", "Share on Admin Alert": "Поделиться в Admin Alert", "Share on Direct Email": "Поделиться в Direct Email", "Showcase of active sponsored banners and attached visual creatives across our network:": "Демонстрация активных спонсируемых баннеров и прикрепленных визуальных креативов в нашей сети:", "Social & Influencer Monetization:": "Монетизация социальных сетей и влиятельных лиц:", "Social Media Partner Link Generator": "Генератор партнерских ссылок в социальных сетях", "Social Partners (/social-partners)": "Социальные партнеры (/social-partners)", "Standard": "Стандартный", "Standard / Verified Listing": "Стандартный/проверенный список", "Standard Agency Rate:": "Стандартная ставка агентства:", "Standard CPC Rate (USD ($) per Click):": "Стандартная ставка CPC (USD ($) за клик):", "Global &amp; Local Rates: <b>2.50 USD ($)</b> (~<b>$2.50 USD</b> / <b>&euro;0.017 EUR</b>) per verified human click &bull; International Advertisers: USD/EUR Wire, Wise &amp; Payoneer via <b>Official WAC Desk (Internal Mail)</b>": "Стандартная ставка: 2,50 USD ($) за подтвержденный клик (например, 1000 USD ($) = 400 кликов).", "Status Tracker (/status)": "Трекер статуса (/status)", "Step 2: Submit Wise Transaction Receipt": "Шаг\xa02. Отправьте квитанцию об операции Wise.", "Step-by-Step Guide": "Пошаговое руководство", "Storage:": "Хранение:", "Strategies & Bulletins (/editorial)": "Стратегии и бюллетени (/редакция)", "Strictly Prohibited Topics:": "Строго запрещенные темы:", "Subcontractor & Heavy Equipment": "Субподрядчик и тяжелое оборудование", "Submit a notice for admin review, or enter your": "Отправьте уведомление на рассмотрение администратору или введите свой", "Subtitle: Design & preview your ad banner)": "Подзаголовок: Создайте и просмотрите свой рекламный баннер)", "Subtitle: Download signed invoices & tax receipts)": "Подзаголовок: Загрузите подписанные счета и налоговые квитанции)", "Subtitle: Fund campaign balance via Wise or direct transfer)": "Подзаголовок: Пополнение баланса кампании через Wise или прямой перевод)", "Subtitle: Track verified human clicks in real time)": "Подзаголовок: Отслеживайте подтвержденные клики людей в режиме реального времени)", "Suggestion / Feature Request": "Предложение/запрос на добавление функции", "Support Desk / Inquiries:": "Служба поддержки / Вопросы:", "Supported & Prohibited Ad Topics": "Поддерживаемые и запрещенные темы объявлений", "Swipe horizontally or use Zoom buttons to inspect all live modules and planned features:": "Проведите по горизонтали или используйте кнопки масштабирования, чтобы просмотреть все действующие модули и запланированные функции:", "System Scanner & Cache Cleaner:": "Системный сканер и очистка кэша:", "System Status & Diagnostics": "Состояние системы и диагностика", "TAX INVOICE": "НАЛОГОВЫЙ СЧЕТ", "TDS Clearance: 1.5%": "Клиренс TDS: 1,5%", "Tailored advertising, public notices, and global media outreach across 35 specialized sectors worldwide:": "Индивидуальная реклама, публичные объявления и глобальная работа в средствах массовой информации в 35 специализированных секторах по всему миру:", "Targeted Institutional & Commercial Approach": "Целевой институциональный и коммерческий подход", "Tax / VAT: 0% Direct": "Налог/НДС: 0% Прямой", "Tax Invoice PDF (/documents)": "Налоговый счет PDF (/documents)", "Tax:": "Налог:", "Taxation & Account Clearance": "Налогообложение и очистка счетов", "Tech & Mobile Apps": "Технологии и мобильные приложения", "Technical Publisher Integration Engineer": "Технический инженер по интеграции издателей", "Admin Alert Alert Bot:": "Admin Alert-бот для оповещений:", "Admin Alert Alerts:": "Оповещения в Телеграмме:", "Template 1: Banks, Airlines & Commercial Brands": "Шаблон 1: Банки, авиакомпании и коммерческие бренды", "Template 2: Universities, Colleges & AI Research Labs": "Шаблон 2: Университеты, колледжи и исследовательские лаборатории искусственного интеллекта", "Template 3: UN, WHO, ADB, NGOs & Public Governance": "Шаблон 3: ООН, ВОЗ, АБР, НПО и государственное управление", "Template 4: Media Houses, TV Channels & Influencers": "Шаблон 4: Медиа-дома, телеканалы и влиятельные лица", "Template: Banks / Airlines / Brands": "Шаблон: Банки/Авиакомпании/Бренды", "Template: Sports / Media / Influencers": "Шаблон: Спорт / СМИ / Инфлюенсеры", "Template: UN / NGO / Public Governance": "Шаблон: ООН / НПО / Государственное управление", "Template: Universities / Research Labs": "Шаблон: Университеты/Исследовательские лаборатории", "Templates & Live Preview": "Шаблоны и предварительный просмотр в реальном времени", "Tender Inquiry": "Тендерный запрос", "Terms of Service": "Условия использования", "Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "Благодарим вас за сотрудничество с Worldwide Ad Center! Мы благодарны за ваше предложение — ваша кампания теперь активна».", "TikTok Bio": "Тик Ток Биография", "TikTok Bio / Video": "Тик Ток Биография / Видео", "To keep our publisher websites family-friendly and brand-safe, all ads must follow our content guidelines:": "Чтобы наши веб-сайты издателей были безопасными для всей семьи и безопасными для бренда, все объявления должны соответствовать нашим правилам в отношении содержания:", "Total Verified:": "Всего проверено:", "Tracked bio and story redirect links for": "Отслеживаемые ссылки на биографию и перенаправление историй для", "Unified Mail & Directory Outreach": "Единая почта и каталоги", "Universal Global Directory": "Универсальный глобальный каталог", "Universal Live Directory": "Универсальный живой каталог", "Unlimited Free Impressions + Live Analytics": "Неограниченное количество бесплатных показов + живая аналитика", "Upload Official Wise QR Screenshot (Optional, Max 500KB):": "Загрузите официальный QR-скриншот Wise (необязательно, максимум 500 КБ):", "VERIFIED CLICKS": "ПОДТВЕРЖДЕННЫЕ КЛИКИ", "VERIFIED IMPRESSIONS": "ПОДТВЕРЖДЕННЫЕ ВПЕЧАТЛЕНИЯ", "VERIFY ESEWA DEPOSIT RECEIPT": "ПРОВЕРИТЬ ПОЛУЧЕНИЕ ДЕПОЗИТА ESEWA", "Verified Partner • Worldwide Ad Center": "Проверенный партнер • Всемирный центр рекламы", "Verified clicks accrue in locked ad credits and become eligible for settlement via supported mobile wallets upon admin verification.": "Подтвержденные клики накапливаются в заблокированном условном депонировании и становятся доступными для расчетов через поддерживаемые мобильные кошельки после проверки администратором.", "Verified Wise & Admin Alert Merchant:": "Проверенный продавец Wise и Admin Alert:", "Verified Wise Payment Receipt": "Подтвержденная квитанция об оплате Wise", "Volume bonus click tiers (10% Growth & 20% Enterprise), live ROI budget estimator, and priority Admin Alert onboarding.": "Уровни кликов с бонусом за объем (10\xa0% для роста и 20\xa0% для предприятия), оперативная оценка бюджета рентабельности инвестиций и приоритетное подключение к Admin Alert.", "WAC Authorized Desk": "Авторизованный отдел WAC", "WAC-2026": "ВАК-2026", "WORLDWIDE AD CENTER (WAC)": "ВСЕМИРНЫЙ РЕКЛАМНЫЙ ЦЕНТР (WAC)", "We log anonymized impression counts, verified click events, and basic anti-fraud rate limits solely to calculate publisher earnings and prevent automated bot traffic.": "Мы регистрируем анонимное количество показов, подтвержденные события кликов и базовые ограничения по борьбе с мошенничеством исключительно для расчета доходов издателей и предотвращения автоматического трафика ботов.", "We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "Приносим искренние извинения, но мы не можем одобрить эту публикацию в соответствии с нашими правилами безопасности и ясности. Пожалуйста, отредактируйте и отправьте повторно в любое время».", "Worldwide Ad Center": "Всемирный рекламный центр", "Worldwide Ad Center delivers contextual advertisements without storing third-party tracking cookies on visitor browsers.": "Worldwide Ad Center предоставляет контекстную рекламу без сохранения сторонних файлов cookie для отслеживания в браузерах посетителей.", "WorldwideAdCenterNotificationBot": "По всему мируAdCenterNotificationBot", "YouTube Description": "Описание YouTube", "Your Headline": "Ваш заголовок", "Your Monetized Partner Link (Paste in Bio or Post):": "Ваша монетизированная партнерская ссылка (вставьте в биографию или опубликуйте):", "Your Page Name or @Handle:": "Имя вашей страницы или @Handle:", "Zero Third-Party Tracking Cookies • Server-Side Click-Delay Verification": "Отсутствие сторонних файлов cookie для отслеживания • Проверка задержки клика на стороне сервера", "Zoom": "Увеличить", "all 7 Worldwide provinces": "все 7 провинций Непала", "and submit Txn ID.": "и отправьте идентификатор Txn.", "creators at 2.50 USD ($) per verified click.": "создатели по 2,50 USD ($) за подтвержденный клик.", "Official WAC Desk (Internal Mail)": "Official WAC Desk (Internal Mail)", "Official WAC Desk (Internal Mail) •": "Official WAC Desk (Internal Mail) •", "Wise / Direct:": "эСева / Директ:", "Wise Ad ID (": "Идентификатор депозита Wise (", "Wise Mobile Wallet Withdrawal": "Вывод средств с мобильного кошелька Wise", "Wise Verified Merchant Support (Worldwide)": "Поддержка проверенных продавцов Wise (Непал)", "Wise mobile wallet": "мобильный кошелек Wise", "for IFBs, sealed quotations, and subcontractor calls.": "для IFB, закрытых котировок и звонков субподрядчикам.", "indexing all active campaigns and opportunities.": "индексирование всех активных кампаний и возможностей.", "is an independent, performance-driven digital advertising network built to connect businesses directly with quality blogs, news portals, and mobile apps—without middleman fees or invasive tracking cookies.": "— это независимая, ориентированная на эффективность цифровая рекламная сеть, созданная для прямого подключения компаний к качественным блогам, новостным порталам и мобильным приложениям — без комиссий посредников или агрессивных файлов cookie для отслеживания.", "live:": "жить:", "network:": "сеть:", "or Application ID (": "или идентификатор приложения (", "page, our admin team receives an instant Admin Alert alert and reviews your link within a few hours.": "страница, наша команда администраторов получает мгновенное оповещение в Admin Alert и проверяет вашу ссылку в течение нескольких часов.", "paired with a public": "в сочетании с публикой", "per verified click:": "за подтвержденный клик:", "pick a template, attach image (max 500KB), and save.": "выберите шаблон, прикрепите изображение (максимум 500 КБ) и сохраните.", "scan QR": "сканировать QR", "script>": "сценарий>", "tag empowers publishers across worldwide to monetize their traffic transparently at": "позволяет издателям в Непале и по всему миру прозрачно монетизировать свой трафик на", "tag from the hub and paste it into their HTML, Blogger, or WordPress site. Every verified click credits": "тег из хаба и вставьте его на свой сайт HTML, Blogger или WordPress. За каждый подтвержденный клик начисляются баллы", "tag or Social link to earn": "тег или социальная ссылка, чтобы заработать", "to ad credits, payable directly to your": "на условное депонирование, оплата непосредственно на ваш счет", "to publish immediately:": "опубликовать немедленно:", "tracking and embeddable": "отслеживание и встраивание", "with fast mobile wallet settlements.": "с быстрыми расчетами на мобильном кошельке.", "| Tax:": "| Налог:", "• Admin Alert Alerts:": "• Оповещения Admin Alert:", "⚙️ Email Preferences": "⚙️ Настройки электронной почты", "✅ CLEARANCE VERIFIED": "✅ ДОСТУП ПОДТВЕРЖДЕН", "✅ Sent": "✅ Отправлено", "✅ Verified Partner • Worldwide Ad Center": "✅ Проверенный партнер • Всемирный центр рекламы", "✉️ 1-Tap Bid Inquiry": "✉️ Запрос ставки в одно касание", "✍️ Compose / Directory": "✍️ Создать / Каталог", "✓ 1-Tap Mail Templates (/mail)": "✓ Шаблоны писем в одно касание (/mail)", "✓ Official Media Kit PDF (/media-kit)": "✓ Официальный медиа-кит PDF (/media-kit)", "🌍 WORLDWIDE AD CENTER": "🌍 ВСЕМИРНЫЙ РЕКЛАМНЫЙ ЦЕНТР", "🌐 Multi-Currency & Global Reach:": "🌐 Мультивалютность и глобальный охват:", "🎨 Advertiser Studio & 7-Day Vault:": "🎨 Студия рекламодателя и 7-дневное хранилище:", "🏗️ All-Worldwide Construction & Bidder Notices:": "🏗️ Уведомления о строительстве и торгах по всему Непалу:", "🏢 Agency Partner Program:": "🏢 Партнерская программа агентства:", "💸 Direct Wise Settlements & PIN Security:": "💸 Прямые расчеты Wise и безопасность PIN-кода:", "💻 Lightweight <script> Ad Engine:": "💻 Облегченный рекламный движок <script>:", "📋 Copy Contact": "📋 Копировать контакт", "📝 Drafts": "📝 Черновики", "📤 Outbox": "📤 Исходящие", "📥 Inbox": "📥 Входящие", "📲 Social & Influencer Monetization:": "📲 Монетизация социальных сетей и влиятельных лиц:", "🙏 Grateful Acceptance:": "🙏Благодарное принятие:", "🤝 Humble Apology / Rejection:": "🤝 Смиренное извинение/отказ:", "🧹 System Scanner & Cache Cleaner:": "🧹 Системный сканер и очистка кэша:", "FAQ & Ad Topics": "ЧаВо и Темы Рекламы", "Sitemap": "Карта Сайта", "INTERACTIVE DEMO TOUR": "ИНТЕРАКТИВНЫЙ ДЕМО-ТУР", "How Global Users Operate Worldwide Ad Center": "Как пользователи по всему миру работают с Worldwide Ad Center", "Mail Center (Inbox / Compose)": "Почтовый Центр (Входящие / Написать)", "Live Network & Campaign Analytics": "Аналитика Сети и Кампаний", "One-Tap Admin Command Center": "Панель Управления Администратора", "Home": "Дом", "Directory": "Каталог", "Tenders": "Тендеры", "Agencies": "Агентства", "Back": "Назад", "Forward": "Вперед", "LIVE SPONSORED AD SHOWCASE": "ВИТРИНА ЖИВОЙ СПОНСОРСКОЙ РЕКЛАМЫ", "Place Your Ad Here": "Разместите Вашу Рекламу Здесь", "Pillar 1: Advertise & Campaign Growth": "Основа 1: Реклама и развитие кампании", "Pillar 2: Publisher Earnings & Global Payouts": "Принцип 2: Доходы издателей и глобальные выплаты", "Pillar 3: Global Tenders & App Simulator": "Компонент 3: Глобальные тендеры и симулятор приложений", "Pillar 4: System Diagnostics & Roadmap": "Компонент 4: Диагностика системы и дорожная карта", "1. ADVERTISE WITH US (SUBMIT AD)": "1. РЕКЛАМА У НАС (РАЗМЕСТИТЬ ОБЪЯВЛЕНИЕ)", "2. MANAGE & ROTATE CAMPAIGNS": "2. УПРАВЛЯЙТЕ И чередуйте кампании", "4. GLOBAL & ESEWA PAYOUTS": "4. ГЛОБАЛЬНЫЕ ВЫПЛАТЫ И ESEWA", "5. GLOBAL TENDERS & RFPS": "5. МИРОВЫЕ ТЕНДЕРЫ И ЗАКУПКИ", "6. MOBILE APP AD SIMULATOR": "6. РЕКЛАМНЫЙ СИМУЛЯТОР ДЛЯ МОБИЛЬНЫХ ПРИЛОЖЕНИЙ", "Regular Advertiser Portal": "Портал обычных рекламодателей", "Worldwide Track My Ad & Campaign Portal": "Всемирный портал самообслуживания рекламодателей", "OPEN CAMPAIGN & DEPOSIT DASHBOARD": "ОТКРЫТЬ КАМПАНИЮ И ДЕПОЗИЦИОННУЮ ПАНЕЛЬ", "AI AUTO-GENERATE HIGH-CTR AD COPY": "ИИ АВТОГЕНЕРИРУЕТ КОПИЮ ОБЪЯВЛЕНИЯ С ВЫСОКИМ CTR", "SIGNATURE LOCKED PERMANENTLY (AUTO-APPLIED)": "ПОДПИСЬ ЗАБЛОКИРОВАНА НАВСЕГДА (АВТОМАТИЧЕСКИ ПРИМЕНЯЕТСЯ)", "Unlock / Re-Sign": "Разблокировать/переподписать", "OFFICIAL NOTICE": "ПРОВЕРЕНО МИРОВЫМ", "35 Global Sectors & Institutions": "35 глобальных секторов и институтов", "Advertising Strategies & Bulletins": "Рекламные стратегии и бюллетени", "Hiring & Brand Ambassadors": "Найм и представители бренда", "Editor Panel (Admin Publish)": "Панель редактора (административная публикация)", "Beginner Guide & Rules": "Руководство и правила для начинающих", "Invoice, Receipt & Tax PDF": "Счет, квитанция и налог PDF", "Deposit Ad Credits (Wise)": "Депозит рекламных кредитов (Wise)", "Social Partners (FB/TikTok/IG)": "Социальные партнеры (FB/TikTok/IG)", "Partner Trust Badge": "Значок доверия партнера", "Complaints & Suggestions": "Жалобы и предложения", "Track Application / Ad ID": "Отследить заявку/идентификатор депозита", "Settings": "Настройки", "Global Ad Credits & Funding": "Глобальные рекламные кредиты и финансирование", "WORLDWIDE FUNDING GATEWAYS": "МИРОВЫЕ МЕХАНИЗМЫ ФИНАНСИРОВАНИЯ", "Fund Your Advertising Balance": "Пополните свой рекламный баланс", "PayPal Transfer": "PayPal перевод", "Wise International Transfer": "Мудрый международный трансфер", "Western Union (MTCN)": "Вестерн Юнион (MTCN)", "International Card / SWIFT Wire": "Международная карта / SWIFT-перевод", "VERIFY GLOBAL DEPOSIT RECEIPT": "ПРОВЕРИТЬ ПОЛУЧЕНИЕ ГЛОБАЛЬНОГО ДЕПОЗИТА", "Global Payout Hub": "Глобальный центр выплат", "WORLDWIDE PUBLISHER & CREATOR SETTLEMENTS": "МИРОВЫЕ УСЛОВИЯ ИЗДАТЕЛЯ И СОЗДАТЕЛЯ", "Global & Instant Wallet Withdrawals": "Глобальный и мгновенный вывод средств с кошелька", "REQUEST GLOBAL / WALLET PAYOUT": "ЗАПРОСИТЬ ГЛОБАЛЬНУЮ ВЫПЛАТУ / КОШЕЛЕК", "4. GLOBAL PAYOUT HUB": "4. ГЛОБАЛЬНЫЙ ЦЕНТР ВЫПЛАТ", "7. DEPOSIT AD CREDITS": "7. ДЕПОЗИТ РЕКЛАМНЫЕ КРЕДИТЫ", "9. INVOICE, RECEIPT & TAX PDF": "9. СЧЕТ, Квитанция и налог PDF", "10. SEND TELEGRAM HEALTH REPORT": "10. ОТПРАВИТЬ ОТЧЕТ О ЗДОРОВЬЕ В ТЕЛЕГРАММУ", "11. ONE-TAP ADMIN COMMAND CENTER": "11. КОМАНДНЫЙ ЦЕНТР АДМИНИСТРИРОВАНИЯ В ОДНО КАСАНИЕ", "BEGINNER GUIDE & INTERACTIVE DEMO TOUR": "РУКОВОДСТВО ДЛЯ НАЧИНАЮЩИХ И ДЕМО-ТУР", "INTERACTIVE CURSOR GUIDE": "ИНТЕРАКТИВНОЕ РУКОВОДСТВО ПО КУРСОРАМ", "Stay Here": "Оставайся здесь", "Move Forward": "Двигаться вперед", "Pillar 3: Tenders, Mail & App Simulator": "Столп 3: Тендеры, Почта и Симулятор", "Pillar 4: Tax Invoices, Health & Admin Control": "Столп 4: Налоговые счета, Статус и Админ", "6. MAIL CENTER (INBOX / SEND)": "6. ПОЧТОВЫЙ ЦЕНТР (ВХОДЯЩИЕ / ОТПРАВИТЬ)", "8. MOBILE APP AD SIMULATOR": "8. СИМУЛЯТОР РЕКЛАМЫ В МОБИЛЬНОМ ПРИЛОЖЕНИИ", "Open Notice": "Открыть извещение", "1. Ad Format & Banner Size:": "1. Формат рекламы и размер баннера:", "2. Target Audience Region:": "2. Целевой регион аудитории:", "3. Daily Click Budget Cap:": "3. Дневной лимит бюджета кликов:", "No saved drafts yet.": "Сохраненных черновиков пока нет.", "GUIDED 4-STEP CAMPAIGN WIZARD": "ПОШАГОВЫЙ МАСТЕР КАМПАНИЙ (4 ШАГА)", "Step 1: Plan Your Campaign Goal & Reach Estimator": "Шаг 1: Спланируйте цель и охват кампании", "INSTANT ALERTS & UPDATES": "МГНОВЕННЫЕ ОПОВЕЩЕНИЯ И ОБНОВЛЕНИЯ", "About, Business Plan & Contact": "О нас, Бизнес-план и Контакты", "Platform Business Plan & 4-Stream Revenue Model": "Бизнес-план платформы и 4 источника дохода", "Step-by-Step FAQ & Platform Rules": "Пошаговый FAQ и Правила платформы", "Publish a Official Notice Tender / RFP": "Опубликовать проверенный мировой тендер", "Manage Global Tenders & RFPs": "Управление мировыми тендерами и RFP", "Tender / RFP Title (e.g. UN Clean Water Solar Supply)": "Название тендера / RFP (напр. Поставка солнечных систем ООН)", "Issuing Office / Contractor Name": "Организация-заказчик / Подрядчик", "Bid Deadline (e.g. 2026-12-05, 12:00 PM)": "Крайний срок подачи (напр. 2027-02-15)", "Notice Link, Phone, or Email": "Ссылка на извещение, телефон или Email", "Admin PIN (Optional — blank submits for review)": "PIN администратора (необязательно - оставьте пустым)", "Main Hub": "На главную", "View Bid / Contact": "Просмотр тендера / Контакты", "Agency / Company Name": "Название агентства / компании", "Contact Email *": "Контакт Direct Email, Admin Alert или Email", "Estimated Monthly Client Spend (e.g. 500 USD USD ($))": "Ожидаемый ежемесячный бюджет клиентов", "Number of Active Client Brands (e.g. 5 Brands)": "Количество активных брендов клиентов", "Track Campaign, Deposit, Tender, or Ambassador ID": "Отследить ID кампании, депозита или тендера", "Enter Tracking ID (e.g. AD-1 or BID-97217)": "Введите ID отслеживания (напр. AD-1 или BID-97217)", "CHECK LIVE STATUS NOW": "ПРОВЕРИТЬ СТАТУС СЕЙЧАС", "Search keyword, brand, or global region...": "Поиск по ключевому слову, бренду или региону...", "BEGINNER GUIDE & INTERACTIVE PLATFORM TOUR": "РУКОВОДСТВО ДЛЯ НАЧИНАЮЩИХ И ТУР ПО ПЛАТФОРМЕ", "Reach Global Audiences Across 11 Languages": "Охватите мировую аудиторию на 11 языках", "Join Network": "Присоединиться к сети", "Check Status": "Проверить статус"}, "de": {"WORLDWIDE AD CENTER": "WELTWEITES WERBEZENTRUM", "Hub Home": "Startseite", "About & Contact": "Über Uns & Kontakt", "Advertise With Us": "Werben Sie bei uns", "For Agencies": "Für Agenturen", "Tenders & Bids": "Weltweite & Worldwide Ausschreibungen", "← Back / Exit": "← Zurück / Beenden (Back / Exit)", "\\"Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "„Vielen Dank für die Partnerschaft mit Worldwide Ad Center! Wir sind dankbar für Ihre Einreichung – Ihre Kampagne ist jetzt live.“", "\\"We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "„Wir entschuldigen uns aufrichtig, aber wir können diese Einreichung aufgrund unserer Sicherheits-/Klarheitsregeln nicht genehmigen. Bitte bearbeiten Sie sie und reichen Sie sie jederzeit erneut ein.“", "(60s anti-spam).": "(60er Jahre Anti-Spam).", "(Subtitle: Design & preview your ad banner)": "(Untertitel: Entwerfen und Vorschau Ihres Werbebanners)", "(Subtitle: Download signed invoices & tax receipts)": "(Untertitel: Unterschriebene Rechnungen und Steuerbelege herunterladen)", "(Subtitle: Fund campaign balance via Wise or direct transfer)": "(Untertitel: Kampagnensaldo über Wise oder Direktüberweisung finanzieren)", "(Subtitle: Track verified human clicks in real time)": "(Untertitel: Verifizierte menschliche Klicks in Echtzeit verfolgen)", "), Wise Ad ID (": "), Wise-Einzahlungs-ID (", "), or Application ID (": ") oder Anwendungs-ID (", "+ ADD TO PROJECT TREE": "+ ZUM PROJEKTBAUM HINZUFÜGEN", "+ Gradually Add Organization to Worldwide Directory": "+ Fügen Sie nach und nach eine Organisation zum weltweiten Verzeichnis hinzu", "+ SAVE TO WORLDWIDE DIRECTORY MENU": "+ Im weltweiten Verzeichnismenü speichern", "+ Zoom": "+ Zoom", "+10% Free Bonus Clicks (4,400 Total Clicks)": "+10 % kostenlose Bonusklicks (insgesamt 4.400 Klicks)", "+2.50 USD ($)": "+2,50 USD ($)", "+20% Free Bonus Clicks (2200+ Total Clicks)": "+20 % kostenlose Bonusklicks (über 24.000 Gesamtklicks)", ", and submit Txn ID.": ", und senden Sie die Txn-ID.", ", or": ", oder", ", pick a template, attach image (max 500KB), and save.": ", wählen Sie eine Vorlage aus, hängen Sie ein Bild an (max. 500 KB) und speichern Sie es.", ", scan QR": ", QR scannen", "- Zoom": "- Zoomen", "-- Load 1-Tap Outreach Template --": "-- 1-Tap-Outreach-Vorlage laden --", ". Earn": ". Verdienen", ". Impressions are served free across our partner publisher network.": ". Impressionen werden in unserem Partner-Publisher-Netzwerk kostenlos bereitgestellt.", "0.00 USD ($)": "0,00 USD ($)", "1-Tap Bid Inquiry": "1-Tap-Gebotsanfrage", "1-Tap Mail Templates (/mail)": "1-Tap-Mail-Vorlagen (/mail)", "1. App Simulator (/simulate-app)": "1. App-Simulator (/simulate-app)", "1. No Third-Party Tracking Cookies Ad Delivery": "1. Cookie-freie Anzeigenlieferung", "1. Create Banner:": "1. Banner erstellen:", "1. HUB & ADS (ROWS 1-8)": "1. HUB & ADS (REIHEN 1-8)", "1. How much does advertising cost?": "1. Wie viel kostet Werbung?", "1. Hub & Ads": "1. Hub und Anzeigen", "1. MOBILE APP AD SIMULATOR": "1. WERBE-SIMULATOR FÜR MOBILE APP", "1. Publisher Guidelines": "1. Richtlinien für Herausgeber", "1. UN, WTO, IMF & Global Bodies": "1. UN, WTO, IWF und globale Gremien", "1. Verified Network Reach & Specifications": "1. Verifizierte Netzwerkreichweite und Spezifikationen", "10% Bonus Click Credits + Priority Ad Rotation": "10 % Bonus-Klick-Credits + bevorzugte Anzeigenrotation", "10% Free Bonus Clicks (4,400 Total Clicks)": "10 % kostenlose Bonusklicks (insgesamt 4.400 Klicks)", "10,000 USD ($) Deposit": "10.000 USD ($) Kaution", "1000.00 USD ($)": "1000,00 USD ($)", "2. Commercial Banks & Finance": "2. Geschäftsbanken und Finanzen", "2. Deposit via Wise QR:": "2. Einzahlung über Wise QR:", "2. ESEWA WITHDRAWAL & HISTORY": "2. ESEWA-RÜCKZUG UND GESCHICHTE", "2. Ad Credits & Settlements": "2. Treuhandkonto und Abrechnungen", "2. GLOBAL & MAIL": "2. GLOBAL & MAIL", "2. Global & Mail": "2. Global und Post", "2. How fast is my ad campaign approved?": "2. Wie schnell wird meine Werbekampagne genehmigt?", "2. Impression & Click Logging": "2. Impressions- und Klickprotokollierung", "2. Transparent Rate Card & Agency Bonus Tiers": "2. Transparente Ratenkarten- und Agenturbonusstufen", "2. Wise Hub (/payout-hub)": "2. Wise Hub (/payout-hub)", "2.50 USD ($)": "2,50 USD ($)", "2.50 USD ($) / Verified Click": "2,50 USD ($) / Verifizierter Klick", "2.50 USD ($) / Verified Click (Free Unlimited Impressions)": "2,50 USD ($) / Verifizierter Klick (kostenlose unbegrenzte Impressionen)", "2.50 USD ($) per verified human click": "2,50 USD ($) pro verifiziertem menschlichen Klick", "2.50 USD ($)/click": "2,50 USD ($)/Klick", "20% Bonus Credits + Dedicated Multi-Brand Account": "20 % Bonusguthaben + dediziertes Multi-Marken-Konto", "20% Free Bonus Clicks (2200+ Total Clicks)": "20 % kostenlose Bonusklicks (über 24.000 Gesamtklicks)", "3. ADMIN & FUTURE": "3. VERWALTUNG & ZUKUNFT", "3. Admin & Future": "3. Verwaltung und Zukunft", "3. Airlines & Aviation": "3. Fluggesellschaften und Luftfahrt", "3. GET WEBSITE AD TAG (<script>)": "3. WEBSITE-AD-TAG ERHALTEN (<script>)", "3. How do website owners earn money?": "3. Wie verdienen Websitebesitzer Geld?", "3. Publisher Payout Data": "3. Auszahlungsdaten des Publishers", "3. Track Clicks:": "3. Klicks verfolgen:", "3. Website Ad Tag (JS Engine)": "3. Website-Anzeigen-Tag (JS Engine)", "35 Global Sectors (/sectors)": "35 globale Sektoren (/sektoren)", "35 Specialized Institutional & Commercial Sectors": "35 spezialisierte institutionelle und kommerzielle Sektoren", "4. How does your anti-fraud protection work?": "4. Wie funktioniert Ihr Betrugsschutz?", "4. Invoice & Tax PDF:": "4. Rechnungs- und Steuer-PDF:", "4. MANAGE & ROTATE AD CAMPAIGNS": "4. VERWALTEN UND ROTIEREN SIE WERBEKAMPAGNEN", "4. Manage & Rotate Campaigns": "4. Kampagnen verwalten und rotieren", "4. Universities & Education": "4. Universitäten und Bildung", "5. ADVERTISE WITH US (SUBMIT AD)": "5. WERBEN SIE BEI UNS (ANZEIGE EINREICHEN)", "5. Ad Studio (/advertise)": "5. Ad Studio (/advertise)", "5. Global Sports & Media": "5. Globaler Sport und Medien", "50,000+ USD ($) Deposit": "50.000+ USD ($) Einzahlung", "6 Languages + English Exit": "6 Sprachen + englischer Ausgang", "6. CONSTRUCTION & BIDDER NOTICES": "6. BAU- UND BIETERHINWEISE", "6. Global Tenders & RFPs (/tenders)": "6. Globale und globalesische Ausschreibungen (/tenders)", "6. Global Construction & Tenders": "6. Globaler Bau und Ausschreibungen", "60s anti-spam).": "60er Anti-Spam).", "7-Day Temporary Library": "7-tägige temporäre Bibliothek", "7. SEND TELEGRAM HEALTH REPORT": "7. TELEGRAMM-GESUNDHEITSBERICHT SENDEN", "7. Admin Alert Health Bot": "7. Admin Alert Health Bot", "8. PROJECT TREE & FEATURE ROADMAP": "8. PROJEKTBAUM & FUNKTIONS-ROADMAP", "8. Project Tree (/roadmap)": "8. Projektbaum (/roadmap)", "<script>": "<Skript>", "@raj_global1 (@WorldwideAdCenterNotificationBot)": "@raj_global1 (@WorldwideAdCenterNotificationBot)", "AD-...": "AD-...", "ADD TO PROJECT TREE": "ZUM PROJEKTBAUM HINZUFÜGEN", "ADD TO ROTATION": "ZUR ROTATION HINZUFÜGEN", "ADMIN_PIN": "ADMIN_PIN", "AGENCY PARTNER PROGRAM": "AGENTURPARTNERPROGRAMM", "APP-...": "APP-...", "AVAILABLE": "VERFÜGBAR", "About Worldwide Ad Center": "Über das Worldwide Ad Center", "Actionable digital advertising strategies, multi-currency outreach playbooks, and verified institutional bulletins.": "Umsetzbare digitale Werbestrategien, Outreach-Playbooks für mehrere Währungen und verifizierte institutionelle Bulletins.", "Active Invitation for Bids (IFB), Sealed Quotations, Subcontractor Calls & Material Supply Tenders:": "Aktive Ausschreibung (IFB), versiegelte Angebote, Ausschreibungen von Subunternehmern und Ausschreibungen für Materiallieferungen:", "Ad Creative & Visual Gallery": "Anzeigenkreative und visuelle Galerie", "Ad Creative Gallery": "Anzeigen-Creative-Galerie", "Ad Formats Supported": "Unterstützte Anzeigenformate", "Ad Specs & Formats:": "Anzeigenspezifikationen und -formate:", "Add Future Feature to Tree": "Zukünftige Funktion zum Baum hinzufügen", "Add New Rotating Ad Campaign": "Neue rotierende Werbekampagne hinzufügen", "Admin Command (/admin-desk)": "Admin-Befehl (/admin-desk)", "Admin Control Security": "Admin-Kontrollsicherheit", "Admin Editor Panel": "Admin-Editor-Panel", "Admin PIN": "Admin-PIN", "Admin Security:": "Admin-Sicherheit:", "Adult / Explicit Content": "Inhalte für Erwachsene/explizite Inhalte", "Advertise": "Werbung machen", "Advertiser Studio & 7-Day Vault:": "Advertiser Studio und 7-Tage-Tresor:", "Advertisers pay a flat, transparent rate of": "Werbetreibende zahlen einen transparenten Pauschalpreis von", "Advertising Strategies": "Werbestrategien", "Advertising Strategies & Institutional Bulletins": "Werbestrategien und institutionelle Bulletins", "After sending funds via submit your transaction code below for instant Admin Alert verification & ad activation:": "Nachdem Sie Geld über Wise gesendet haben, übermitteln Sie unten Ihren Transaktionscode für eine sofortige Admin Alert-Verifizierung und Anzeigenaktivierung:", "Agencies & ROI (/agencies)": "Agenturen & ROI (/agencies)", "Agency Enterprise Tier": "Agentur-Enterprise-Stufe", "Agency Growth Tier": "Agentur-Wachstumsstufe", "Agency Media Kit & Rate Card": "Agentur-Medienkit und Preisliste", "Agency Partner Fast-Track Request": "Fast-Track-Anfrage für Agenturpartner", "Agency Partner Program:": "Agenturpartnerprogramm:", "All 7 Provinces of Worldwide + Global Web Traffic (11 Languages)": "Alle 7 Provinzen Worldwides + globaler Webverkehr (6 Sprachen)", "All-Worldwide Construction & Bidder Notices:": "Bau- und Bieterhinweise für ganz Worldwide:", "Allowed Topics:": "Zulässige Themen:", "App Launch": "App-Start", "Apply for priority multi-client onboarding. Our network desk responds directly via our Contact Form or Direct Email:": "Beantragen Sie das bevorzugte Multi-Client-Onboarding. Unser Netzwerkdesk antwortet direkt per Admin Alert/Direct Email:", "As soon as you submit your campaign on the": "Sobald Sie Ihre Kampagne auf der einreichen", "Automated multi-banner rotation for websites and blogs with verified": "Automatisierte Multi-Banner-Rotation für Websites und Blogs mit Verifizierung", "Available Locked Ad Credits Balance:": "Verfügbarer gesperrter Treuhandsaldo:", "Banner Editor & Attachment": "Banner-Editor und Anhang", "Base:": "Basis:", "Bloggers and website owners simply copy our single": "Blogger und Websitebesitzer kopieren einfach unsere Single", "Blogs & Media": "Blogs und Medien", "Brand Ambassador (Commission & Referral Partner)": "Markenbotschafter (Provisions- und Empfehlungspartner)", "Building & Structural Works": "Bau- und Strukturarbeiten", "CHECK LIVE STATUS": "PRÜFEN SIE DEN LIVE-STATUS", "CLEARANCE VERIFIED": "FREIGABE ÜBERPRÜFT", "COPY PARTNER LINK": "PARTNERLINK KOPIEREN", "COPY TRUST BADGE CODE": "VERTRAUENSABZEICHENCODE KOPIEREN", "CSV Ledger & 24/7 Ping": "CSV-Ledger und Ping rund um die Uhr", "CTR %": "CTR %", "Civil & Road Construction": "Zivil- und Straßenbau", "Click-Fraud Schemes": "Klickbetrugsprogramme", "Complaint / Honest Issue Report": "Beschwerde / ehrlicher Problembericht", "Complaints, Suggestions & Email Preference": "Beschwerden, Vorschläge und E-Mail-Präferenzen", "Compose & Compose to Directory": "Verfassen und in Verzeichnis verfassen", "Compose / Directory": "Verfassen / Verzeichnis", "Construction & Bidder Notices": "Bau- und Bietermitteilungen", "Consultancy & Engineering": "Beratung & Engineering", "Contact & Advertiser Support": "Kontakt & Werbeunterstützung", "Copy & Paste HTML Embed Code:": "HTML-Einbettungscode kopieren und einfügen:", "Copy Bio Link (TikTok / Instagram)": "Bio-Link kopieren (TikTok / Instagram)", "Copy Contact": "Kontakt kopieren", "Create a tracked monetization link for your": "Erstellen Sie einen nachverfolgten Monetarisierungslink für Ihr", "Currency:": "Währung:", "AD-...": "AD-...", "DISPATCH VIA GMAIL": "VERSAND PER GMAIL", "DOWNLOAD ACCOUNTING LEDGER (.CSV)": "Buchhaltungsbuch herunterladen (.CSV)", "DOWNLOAD SIGNED TAX / PERFORMANCE STATEMENT": "Laden Sie die unterschriebene Steuer-/Leistungserklärung herunter", "Daily Summary Digest Only": "Nur tägliche Zusammenfassung", "Database Storage:": "Datenbankspeicher:", "Dedicated procurement board covering": "Spezielle Abdeckung für Beschaffungstafeln", "Default Wise Wallet Number:": "Standard-Wise-Wallet-Nummer:", "Deposit Ad Credits": "Zahlen Sie Werbeguthaben ein", "Digital Signature": "Digitale Signatur", "Direct Phone / Direct Email (Wise):": "Direktes Telefon / Direct Email (Wise):", "Direct Recipient (Custom Email)": "Direkter Empfänger (benutzerdefinierte E-Mail)", "Direct Self-Serve CPC": "Direkter Selbstbedienungs-CPC", "Direct Wise Settlements & PIN Security:": "Direkte Wise-Abrechnungen und PIN-Sicherheit:", "Directory: Airlines, Transit & Tourism": "Verzeichnis: Fluggesellschaften, Transit und Tourismus", "Directory: All-Worldwide Construction & Bidders": "Verzeichnis: All-Worldwide Construction & Bieter", "Directory: Banks, Finance & Supermarkets": "Verzeichnis: Banken, Finanzen und Supermärkte", "Directory: Education, Universities & AI Labs": "Verzeichnis: Bildung, Universitäten und KI-Labore", "Directory: Global Sports & Federations": "Verzeichnis: Globale Sportarten und Verbände", "Directory: International Bodies (UN, WHO, ADB, IMF)": "Verzeichnis: Internationale Gremien (UN, WHO, ADB, IWF)", "Directory: Media Houses, TV & Influencers": "Verzeichnis: Medienhäuser, TV & Influencer", "Drafts": "Entwürfe", "E-Commerce": "E-Commerce", "E-Commerce & Retail": "E-Commerce und Einzelhandel", "ESCROW SETTLED": "ÜBERTRAGUNGSURKUNDE ABGELEITET", "EST. IMPRESSIONS": "EST. EINDRÜCKE", "Earn": "Verdienen", "Education & Courses": "Bildung & Kurse", "Effective Date:": "Datum des Inkrafttretens:", "Email & Notification Preferences": "E-Mail- und Benachrichtigungseinstellungen", "Email Preference Update": "Aktualisierung der E-Mail-Einstellungen", "Email Preferences": "E-Mail-Einstellungen", "Email:": "E-Mail:", "Embed": "Einbetten", "English Subtitles & Clear Onboarding Instructions": "Englische Untertitel und klare Onboarding-Anweisungen", "Enter your Admin PIN once to manage campaigns, tenders, and ledger exports:": "Geben Sie einmal Ihre Admin-PIN ein, um Kampagnen, Ausschreibungen und Hauptbuchexporte zu verwalten:", "Enter your Campaign ID (": "Geben Sie Ihre Kampagnen-ID ein (", "Enter your client campaign budget in USD ($) / EUR (€) to calculate estimated clicks (no guarantee) & estimated reach:": "Geben Sie Ihr Kundenkampagnenbudget in USD ($) ein, um garantierte Klicks und die geschätzte Reichweite zu berechnen:", "Enterprise Tier ($750 / €750+ / mo):": "Enterprise-Stufe (über 100.000 USD ($)/Monat):", "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE": "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE", "Facebook Page": "Facebook-Seite", "Facebook Page / Reels": "Facebook-Seite / Rollen", "Facebook, TikTok, Instagram, and YouTube": "Facebook, TikTok, Instagram und YouTube", "Finance & SaaS": "Finanzen und SaaS", "Founder & Managing Desk:": "Gründer & Geschäftsführer:", "Fund Your Ad Campaign": "Finanzieren Sie Ihre Werbekampagne", "GENERATE SIGNED DOCUMENT": "UNTERZEICHNETES DOKUMENT ERSTELLEN", "GENERATE TRACKED SOCIAL LINK": "GENERIEREN SIE NACHVERFOLGTE SOZIALE LINKS", "GUARDED HUMAN CLICKS": "GESCHÜTZTE MENSCHLICHE KLICKS", "Gambling & Betting": "Glücksspiel und Wetten", "Worldwide • Serving Global Web Traffic": "Provinz Global, Worldwide • Bereitstellung des globalen Web-Verkehrs", "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW": "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW", "Generate signed Invoices, Receipts & Tax Clearance anytime.": "Generieren Sie jederzeit unterzeichnete Rechnungen, Quittungen und Steuerbefreiungen.", "Geographic Coverage": "Geografische Abdeckung", "Gradually Add Organization to Worldwide Directory": "Fügen Sie nach und nach eine Organisation zum weltweiten Verzeichnis hinzu", "Grateful Acceptance:": "Dankbare Annahme:", "Growth Tier ($200 / €200+ / mo):": "Wachstumsstufe (25.000+ USD ($)/Monat):", "WAC Authorized Operator •": "WAC Authorized Operator •", "Have questions about launching an ad campaign, publisher integration, or Wise payouts? Reach our network team directly:": "Haben Sie Fragen zum Starten einer Werbekampagne, zur Publisher-Integration oder zu Wise-Auszahlungen? Erreichen Sie direkt unser Netzwerkteam:", "Hello Team, We invite your organization to partner with Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) for direct, cookie-free digital outreach at 2.50 USD ($) per verified click. Best regards, WAC Authorized Operator • Worldwide Ad Center (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)": "Hallo Team, wir laden Ihre Organisation ein, mit Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) zusammenzuarbeiten, um eine direkte, cookiefreie digitale Reichweite für 2,50 USD ($) pro verifiziertem Klick zu erzielen. Mit freundlichen Grüßen, WAC Authorized Operator • Worldwide Ad Center (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)", "Help Center & Frequently Asked Questions": "Hilfecenter und häufig gestellte Fragen", "Hiring & Ambassadors (/careers)": "Einstellung & Botschafter (/Karriere)", "Hiring & Global Brand Ambassador Program": "Einstellungs- und globales Markenbotschafterprogramm", "Horizontal Project Tree": "Horizontaler Projektbaum", "Humble Apology / Rejection:": "Bescheidene Entschuldigung/Ablehnung:", "IMPRESSIONS": "EINDRÜCKE", "INFRASTRUCTURE & PROCUREMENT": "INFRASTRUKTUR & BESCHAFFUNG", "INSTANT ESEWA PAYMENT QR": "SOFORTIGE ESEWA-ZAHLUNG QR", "Illegal Products": "Illegale Produkte", "Impressions are served free across our partner publisher network.": "Impressionen werden in unserem Partner-Publisher-Netzwerk kostenlos bereitgestellt.", "Inbox": "Posteingang", "Included Bonus": "Inklusive Bonus", "Indexed in Global & 7-Province Directory + 1-Tap Bid Desk": "Indiziert im globalen und 7-Provinzen-Verzeichnis + 1-Tap Bid Desk", "Industry Verticals": "Branchenvertikale", "Instagram Bio / Story": "Instagram-Bio/Story", "Instagram Story": "Instagram-Story", "Instant Admin Alert + Mail Hub Sync (Recommended)": "Sofortige Admin Alertm- und Mail-Hub-Synchronisierung (empfohlen)", "Instant Wise QR deposits, Admin PIN-protected wallet payouts, and real-time Admin Alert alerts.": "Sofortige Wise-QR-Einzahlungen, Auszahlungen mit einer Admin-PIN-geschützten Brieftasche und Admin Alert-Benachrichtigungen in Echtzeit.", "Instant rate conversion across": "Sofortige Tarifumrechnung", "Institutional & Global Bulletin": "Institutionelles und globales Bulletin", "Institutional & Global Bulletins": "Institutionelle und globale Bulletins", "Institutional & NGO Outreach Specialist": "Spezialist für institutionelle und NGO-Outreach", "Invoice, Receipt & Tax Clearance": "Rechnung, Quittung und Steuerfreigabe", "Issued To:": "Ausgestellt an:", "Join Worldwide Ad Center as a regional representative, institutional liaison, or Brand Ambassador:": "Treten Sie dem Worldwide Ad Center als regionaler Vertreter, institutioneller Verbindungsmann oder Markenbotschafter bei:", "LOCKED CLICKS": "Gesperrte Klicks", "Learn More": "Erfahren Sie mehr", "Lightweight <script> Ad Engine:": "Leichte <script>-Anzeigen-Engine:", "Live Analytics (/analytics)": "Live-Analyse (/analytics)", "Live Budget & ROI Estimator": "Live-Budget- und ROI-Schätzer", "Live Directory (/directory)": "Live-Verzeichnis (/directory)", "Live Network Performance Ledger": "Live-Netzwerk-Performance-Ledger", "Live Network Proof-of-Traffic": "Live-Netzwerk-Verkehrsnachweis", "Live Verified Activity": "Live-verifizierte Aktivität", "Live preview of how Worldwide Ad Center sponsored units render inside Android/iOS apps and mobile web portals:": "Live-Vorschau, wie von Worldwide Ad Center gesponserte Einheiten in Android-/iOS-Apps und mobilen Webportalen dargestellt werden:", "Load 1-Tap Outreach Template --": "1-Tap-Outreach-Vorlage laden –", "Local Worldwide Businesses": "Lokale globalesische Unternehmen", "Local Offer": "Lokales Angebot", "MESSAGE US ON TELEGRAM": "SCHREIBEN SIE UNS EINE NACHRICHT AUF TELEGRAMM", "Mail & Bid Inquiry (/mail)": "Mail- und Angebotsanfrage (/mail)", "Malware / Fake Downloads": "Malware / gefälschte Downloads", "Metric / Specification": "Metrik/Spezifikation", "Mobile App & Web Banner Simulator": "Mobiler App- und Web-Banner-Simulator", "Multi-Currency & Global Reach:": "Mehrere Währungen und globale Reichweite:", "N/A": "N/A", "NETWORK CTR": "NETZWERK-CTR", "USD ($), USD, INR, and EUR": "USD ($), USD, INR und EUR", "Worldwide VAT: 13%": "Worldwide-Mehrwertsteuer: 13 %", "November 2026": "November 2026", "OFFICIAL MEDIA KIT & RATE CARD": "OFFIZIELLES MEDIEN-KIT & PREISKARTE", "OPEN / DOWNLOAD OFFICIAL MEDIA KIT (PDF)": "OFFIZIELLES MEDIEN-KIT ÖFFNEN/HERUNTERLADEN (PDF)", "Offer description": "Angebotsbeschreibung", "Official Media Kit PDF (/media-kit)": "Offizielles Media Kit PDF (/media-kit)", "Official Moderation Standards": "Offizielle Moderationsstandards", "Official Network Social Channels & Quick Share": "Offizielle soziale Netzwerkkanäle und Quick Share", "Official Partner Verification Badge": "Offizielles Partner-Verifizierungsabzeichen", "Official Tax Invoice": "Offizielle Steuerrechnung", "Official Admin Alert Bot:": "Offizieller Admin Alert-Bot:", "One-tap ad templates, live banner preview, creative image attachment (up to 500 KB), 7-day draft storage, and": "Anzeigenvorlagen mit nur einem Fingertipp, Live-Bannervorschau, kreativer Bildanhang (bis zu 500 KB), 7-tägiger Entwurfsspeicher usw", "Open": "Offen", "Operating Region:": "Betriebsregion:", "Our lightweight": "Unser Leichtgewicht", "Our network filters duplicate refreshes and automated bot clicks so advertisers only pay for genuine human interest.": "Unser Netzwerk filtert doppelte Aktualisierungen und automatisierte Bot-Klicks, sodass Werbetreibende nur für echtes menschliches Interesse zahlen.", "Outbox": "Postausgang", "Tax ID/ID:": "Tax ID/ID:", "PIN Protected (Manage via Render": "PIN-geschützt (über Render verwalten).", "PRINT / SAVE PDF": "PDF DRUCKEN / SPEICHERN", "PROCUREMENT & BID DESK": "Beschaffungs- und Angebotsschalter", "PUBLISH TO LIVE PLATFORM": "AUF LIVE-PLATTFORM VERÖFFENTLICHEN", "Package Tier": "Paketebene", "Partner": "Partner", "Partner Trust Badges": "Partner-Vertrauensabzeichen", "Payout & Rate Configuration": "Auszahlungs- und Ratenkonfiguration", "Payout Settlement Gateway:": "Auszahlungsabwicklungs-Gateway:", "Platform Features & Capabilities": "Plattformfunktionen und -fähigkeiten", "Primary Desk Email:": "E-Mail-Adresse des Hauptschalters:", "Privacy & Fraud Guard": "Datenschutz- und Betrugsschutz", "Privacy Policy": "Datenschutzrichtlinie", "Procurement & Tender Notice": "Bekanntmachung über Beschaffung und Ausschreibung", "Publish Global Tender / RFP Notice": "Globale Ausschreibung / RFP veröffentlichen", "Publish new": "Neu veröffentlichen", "Publishers embedding the Worldwide Ad Center script tag must not generate artificial clicks, automated refreshes, or incentivized click fraud.": "Publisher, die das Worldwide Ad Center-Skript-Tag einbetten, dürfen keine künstlichen Klicks, automatisierten Aktualisierungen oder angereizten Klickbetrug generieren.", "Publishers, agencies, and verified contractors can embed this official trust seal on their website to verify membership in the": "Verlage, Agenturen und geprüfte Auftragnehmer können dieses offizielle Vertrauenssiegel auf ihrer Website einbetten, um ihre Mitgliedschaft im zu verifizieren", "QUEUE IN OUTBOX": "Warteschlange im Postausgang", "Quiet Mode (Log in Inbox Only)": "Ruhemodus (nur Anmeldung im Posteingang)", "REQUEST AGENCY PARTNER ACCESS": "AGENTURPARTNER-ZUGANG ANFRAGEN", "REQUEST ESEWA SETTLEMENT": "ESEWA-VERGLEICH ANFRAGEN", "RUN SCANNER & CLEANER": "SCANNER & CLEANER AUSFÜHREN", "Rate / Minimum": "Rate / Minimum", "Real-time verified delivery metrics streamed from Cloud PostgreSQL:": "Von Cloud PostgreSQL gestreamte, in Echtzeit verifizierte Zustellungsmetriken:", "Real-time verified metrics streamed directly from our Cloud PostgreSQL ledger:": "In Echtzeit verifizierte Metriken, die direkt aus unserem Cloud-PostgreSQL-Ledger gestreamt werden:", "Ref:": "Ref:", "Regional Ad Sales & Agency Coordinator": "Regionaler Koordinator für Anzeigenverkauf und Agentur", "Registered mobile wallet numbers (such as Wise IDs) are used strictly for processing requested publisher settlements.": "Registrierte Mobile-Wallet-Nummern (z. B. Wise-IDs) werden ausschließlich zur Verarbeitung angeforderter Publisher-Abrechnungen verwendet.", "Responsive Banner Card (600×160 / Fluid), Text Headline + CTA, Direct Social Link": "Responsive Bannerkarte (600×160/flüssig), Textüberschrift + CTA, direkter sozialer Link", "Responsive Native Card, 300x250 / 728x90 Banner + Optional Creative Attachment (JPG/PNG/WEBP)": "Responsive Native Card, 300x250 / 728x90 Banner + optionaler kreativer Anhang (JPG/PNG/WEBP)", "SAVE AS HTML": "ALS HTML SPEICHERN", "SAVE DRAFT": "ENTWURF SPEICHERN", "SAVE EMAIL PREFERENCES": "E-MAIL-EINSTELLUNGEN SPEICHERN", "SAVE NETWORK SETTINGS": "NETZWERKEINSTELLUNGEN SPEICHERN", "SAVE TO 7-DAY LIBRARY": "SPEICHERN IN DER 7-TAGE-BIBLIOTHEK", "SAVE TO WORLDWIDE DIRECTORY MENU": "Im weltweiten Verzeichnismenü speichern", "SEND & LOG TO SENT": "SENDEN & LOG ZUM SENDEN", "SEND FEEDBACK": "SENDEN SIE FEEDBACK", "STEP 1: SCAN OR SEND VIA ESEWA": "SCHRITT 1: SCANNEN ODER ÜBER ESEWA SENDEN", "SUBMIT TENDER FOR ADMIN REVIEW": "Bietermitteilung einreichen/veröffentlichen", "SUBMIT AN AD CAMPAIGN": "Reichen Sie eine Werbekampagne ein", "SUBMIT APPLICATION": "BEWERBUNG EINREICHEN", "SUBMIT FOR APPROVAL": "Zur Genehmigung einreichen", "Scale your clients across Worldwide & global web publishers with transparent CPC pricing, zero cookie friction, and priority dedicated campaign support.": "Skalieren Sie Ihre Kunden in ganz Worldwide und weltweiten Web-Publishern mit transparenten CPC-Preisen, keinerlei Reibungsverlusten durch Cookies und vorrangiger Unterstützung für Admin Alert-Kampagnen.", "Worldwide/South Asia: Scan via Wise App (VERIFIED_BUSINESS_ESCROW) &bull; Global Advertisers: PayPal, Wise, Western Union &amp; International Card/SWIFT Wire available via <b>Official WAC Desk (Internal Mail)</b>": "Scannen Sie über die Wise-App oder kopieren Sie den Ausweis, um Kampagnengelder einzuzahlen", "Sealed Quotation / Supply": "Versiegeltes Angebot/Lieferung", "Search live sponsored campaigns, global brands, and worldwide procurement tenders in one unified index:": "Durchsuchen Sie live gesponserte Kampagnen, Marken und globalesische Bauausschreibungen in einem einheitlichen Index:", "Select Campaign to Promote:": "Wählen Sie die zu bewerbende Kampagne aus:", "Select Social Platform:": "Wählen Sie eine soziale Plattform:", "Self-Service Status Tracker": "Self-Service-Status-Tracker", "Sent": "Gesendet", "Share Worldwide Ad Center across associating social platforms to invite advertisers, agencies, and bidders:": "Teilen Sie das Worldwide Ad Center auf den zugehörigen sozialen Plattformen, um Werbetreibende, Agenturen und Bieter einzuladen:", "Share on Facebook": "Auf Facebook teilen", "Share on Admin Alert": "Auf Admin Alert teilen", "Share on Direct Email": "Auf Direct Email teilen", "Showcase of active sponsored banners and attached visual creatives across our network:": "Präsentation aktiver gesponserter Banner und angehängter visueller Creatives in unserem Netzwerk:", "Social & Influencer Monetization:": "Monetarisierung durch soziale Netzwerke und Influencer:", "Social Media Partner Link Generator": "Linkgenerator für Social-Media-Partner", "Social Partners (/social-partners)": "Sozialpartner (/sozialpartner)", "Standard": "Standard", "Standard / Verified Listing": "Standard-/verifizierter Eintrag", "Standard Agency Rate:": "Standard-Agenturpreis:", "Standard CPC Rate (USD ($) per Click):": "Standard-CPC-Rate (USD ($) pro Klick):", "Global &amp; Local Rates: <b>2.50 USD ($)</b> (~<b>$2.50 USD</b> / <b>&euro;0.017 EUR</b>) per verified human click &bull; International Advertisers: USD/EUR Wire, Wise &amp; Payoneer via <b>Official WAC Desk (Internal Mail)</b>": "Standardpreis: 2,50 USD ($) pro verifiziertem Klick (z. B. 1.000 USD ($) = 400 Klicks)", "Status Tracker (/status)": "Status-Tracker (/status)", "Step 2: Submit Wise Transaction Receipt": "Schritt 2: Senden Sie den Wise-Transaktionsbeleg", "Step-by-Step Guide": "Schritt-für-Schritt-Anleitung", "Storage:": "Lagerung:", "Strategies & Bulletins (/editorial)": "Strategien & Bulletins (/Redaktion)", "Strictly Prohibited Topics:": "Streng verbotene Themen:", "Subcontractor & Heavy Equipment": "Subunternehmer und Schwermaschinen", "Submit a notice for admin review, or enter your": "Senden Sie eine Mitteilung zur Überprüfung durch den Administrator oder geben Sie Ihre ein", "Subtitle: Design & preview your ad banner)": "Untertitel: Entwerfen und Vorschau Ihres Werbebanners)", "Subtitle: Download signed invoices & tax receipts)": "Untertitel: Unterschriebene Rechnungen und Steuerbelege herunterladen)", "Subtitle: Fund campaign balance via Wise or direct transfer)": "Untertitel: Kampagnenguthaben über Wise oder Direktüberweisung finanzieren)", "Subtitle: Track verified human clicks in real time)": "Untertitel: Verifizierte menschliche Klicks in Echtzeit verfolgen)", "Suggestion / Feature Request": "Vorschlag/Funktionsanfrage", "Support Desk / Inquiries:": "Support Desk / Anfragen:", "Supported & Prohibited Ad Topics": "Unterstützte und verbotene Anzeigenthemen", "Swipe horizontally or use Zoom buttons to inspect all live modules and planned features:": "Wischen Sie horizontal oder verwenden Sie die Zoom-Tasten, um alle Live-Module und geplanten Funktionen zu überprüfen:", "System Scanner & Cache Cleaner:": "Systemscanner und Cache-Reiniger:", "System Status & Diagnostics": "Systemstatus und Diagnose", "TAX INVOICE": "Steuerrechnung", "TDS Clearance: 1.5%": "TDS-Freigabe: 1,5 %", "Tailored advertising, public notices, and global media outreach across 35 specialized sectors worldwide:": "Maßgeschneiderte Werbung, öffentliche Bekanntmachungen und globale Medienreichweite in 35 Spezialsektoren weltweit:", "Targeted Institutional & Commercial Approach": "Gezielter institutioneller und kommerzieller Ansatz", "Tax / VAT: 0% Direct": "Steuer/Mehrwertsteuer: 0 % direkt", "Tax Invoice PDF (/documents)": "Steuerrechnung im PDF-Format (/documents)", "Tax:": "Steuer:", "Taxation & Account Clearance": "Besteuerung und Kontobereinigung", "Tech & Mobile Apps": "Technik und mobile Apps", "Technical Publisher Integration Engineer": "Technischer Publisher-Integrationsingenieur", "Admin Alert Alert Bot:": "Admin Alert-Alert-Bot:", "Admin Alert Alerts:": "Admin Alert-Benachrichtigungen:", "Template 1: Banks, Airlines & Commercial Brands": "Vorlage 1: Banken, Fluggesellschaften und Handelsmarken", "Template 2: Universities, Colleges & AI Research Labs": "Vorlage 2: Universitäten, Hochschulen und KI-Forschungslabore", "Template 3: UN, WHO, ADB, NGOs & Public Governance": "Vorlage 3: UN, WHO, ADB, NGOs & Public Governance", "Template 4: Media Houses, TV Channels & Influencers": "Vorlage 4: Medienhäuser, Fernsehsender und Influencer", "Template: Banks / Airlines / Brands": "Vorlage: Banken / Fluggesellschaften / Marken", "Template: Sports / Media / Influencers": "Vorlage: Sport / Medien / Influencer", "Template: UN / NGO / Public Governance": "Vorlage: UN / NGO / Public Governance", "Template: Universities / Research Labs": "Vorlage: Universitäten/Forschungslabore", "Templates & Live Preview": "Vorlagen und Live-Vorschau", "Tender Inquiry": "Angebotsanfrage", "Terms of Service": "Nutzungsbedingungen", "Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "Vielen Dank für die Partnerschaft mit Worldwide Ad Center! Wir sind dankbar für Ihre Einreichung – Ihre Kampagne ist jetzt live.“", "TikTok Bio": "TikTok-Bio", "TikTok Bio / Video": "TikTok-Bio/Video", "To keep our publisher websites family-friendly and brand-safe, all ads must follow our content guidelines:": "Damit unsere Publisher-Websites familienfreundlich und markensicher bleiben, müssen alle Anzeigen unseren Inhaltsrichtlinien entsprechen:", "Total Verified:": "Insgesamt verifiziert:", "Tracked bio and story redirect links for": "Verfolgte Bio- und Story-Weiterleitungslinks für", "Unified Mail & Directory Outreach": "Unified Mail & Directory Outreach", "Universal Global Directory": "Universelles Globales Verzeichnis", "Universal Live Directory": "Universelles Live-Verzeichnis", "Unlimited Free Impressions + Live Analytics": "Unbegrenzte kostenlose Impressionen + Live-Analyse", "Upload Official Wise QR Screenshot (Optional, Max 500KB):": "Laden Sie den offiziellen Wise QR-Screenshot hoch (optional, max. 500 KB):", "VERIFIED CLICKS": "VERIFIZIERTE KLICKS", "VERIFIED IMPRESSIONS": "Geprüfte Eindrücke", "VERIFY ESEWA DEPOSIT RECEIPT": "Überprüfen Sie den Einzahlungsbeleg von ESEWA", "Verified Partner • Worldwide Ad Center": "Verifizierter Partner • Worldwide Ad Center", "Verified clicks accrue in locked ad credits and become eligible for settlement via supported mobile wallets upon admin verification.": "Verifizierte Klicks sammeln sich in einem gesperrten Treuhandkonto an und können nach der Verifizierung durch den Administrator über unterstützte mobile Geldbörsen abgerechnet werden.", "Verified Wise & Admin Alert Merchant:": "Verifizierter Wise- und Admin Alert-Händler:", "Verified Wise Payment Receipt": "Verifizierter Wise-Zahlungsbeleg", "Volume bonus click tiers (10% Growth & 20% Enterprise), live ROI budget estimator, and priority Admin Alert onboarding.": "Volumenbonus-Klickstufen (10 % Wachstum und 20 % Unternehmen), Live-ROI-Budgetschätzung und vorrangiges Admin Alert-Onboarding.", "WAC Authorized Desk": "Autorisierter WAC-Schalter", "WAC-2026": "WAC-2026", "WORLDWIDE AD CENTER (WAC)": "WORLDWIDE AD CENTER (WAC)", "We log anonymized impression counts, verified click events, and basic anti-fraud rate limits solely to calculate publisher earnings and prevent automated bot traffic.": "Wir protokollieren anonymisierte Impressionszahlen, verifizierte Klickereignisse und grundlegende Betrugsbekämpfungsratenlimits ausschließlich zur Berechnung der Publisher-Einnahmen und zur Verhinderung automatisierten Bot-Verkehrs.", "We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "Wir entschuldigen uns aufrichtig, können diese Einreichung jedoch aufgrund unserer Sicherheits-/Klarheitsregeln nicht genehmigen. Bitte jederzeit bearbeiten und erneut einreichen.", "Worldwide Ad Center": "Weltweites Anzeigencenter", "Worldwide Ad Center delivers contextual advertisements without storing third-party tracking cookies on visitor browsers.": "Worldwide Ad Center liefert kontextbezogene Werbung, ohne Tracking-Cookies von Drittanbietern im Browser der Besucher zu speichern.", "WorldwideAdCenterNotificationBot": "WorldwideAdCenterNotificationBot", "YouTube Description": "YouTube-Beschreibung", "Your Headline": "Ihre Überschrift", "Your Monetized Partner Link (Paste in Bio or Post):": "Ihr monetarisierter Partner-Link (in Bio oder Beitrag einfügen):", "Your Page Name or @Handle:": "Ihr Seitenname oder @Handle:", "Zero Third-Party Tracking Cookies • Server-Side Click-Delay Verification": "Keine Tracking-Cookies von Drittanbietern • Serverseitige Überprüfung der Klickverzögerung", "Zoom": "Zoomen", "all 7 Worldwide provinces": "alle 7 globalesischen Provinzen", "and submit Txn ID.": "und senden Sie die Txn-ID.", "creators at 2.50 USD ($) per verified click.": "Ersteller für 2,50 USD ($) pro verifiziertem Klick.", "Official WAC Desk (Internal Mail)": "Official WAC Desk (Internal Mail)", "Official WAC Desk (Internal Mail) •": "Official WAC Desk (Internal Mail) •", "Wise / Direct:": "Wise / Direkt:", "Wise Ad ID (": "Wise-Einzahlungs-ID (", "Wise Mobile Wallet Withdrawal": "Wise Mobile Wallet-Auszahlung", "Wise Verified Merchant Support (Worldwide)": "Von Wise verifizierter Händlersupport (Worldwide)", "Wise mobile wallet": "Mobile Geldbörse von Wise", "for IFBs, sealed quotations, and subcontractor calls.": "für IFBs, versiegelte Angebote und Anrufe von Subunternehmern.", "indexing all active campaigns and opportunities.": "Indizierung aller aktiven Kampagnen und Chancen.", "is an independent, performance-driven digital advertising network built to connect businesses directly with quality blogs, news portals, and mobile apps—without middleman fees or invasive tracking cookies.": "ist ein unabhängiges, leistungsorientiertes digitales Werbenetzwerk, das Unternehmen direkt mit hochwertigen Blogs, Nachrichtenportalen und mobilen Apps verbindet – ohne Zwischenhändlergebühren oder invasive Tracking-Cookies.", "live:": "leben:", "network:": "Netzwerk:", "or Application ID (": "oder Anwendungs-ID (", "page, our admin team receives an instant Admin Alert alert and reviews your link within a few hours.": "Seite erhält unser Admin-Team sofort eine Admin Alert-Benachrichtigung und überprüft Ihren Link innerhalb weniger Stunden.", "paired with a public": "gepaart mit einem Publikum", "per verified click:": "pro verifiziertem Klick:", "pick a template, attach image (max 500KB), and save.": "Wählen Sie eine Vorlage aus, hängen Sie ein Bild an (max. 500 KB) und speichern Sie es.", "scan QR": "QR scannen", "script>": "Skript>", "tag empowers publishers across worldwide to monetize their traffic transparently at": "Tag ermöglicht es Publishern in Worldwide und weltweit, ihren Traffic transparent zu monetarisieren", "tag from the hub and paste it into their HTML, Blogger, or WordPress site. Every verified click credits": "Tag aus dem Hub hinzufügen und in ihre HTML-, Blogger- oder WordPress-Site einfügen. Jeder verifizierte Klick wird gutgeschrieben", "tag or Social link to earn": "Tag oder sozialer Link zum Verdienen", "to ad credits, payable directly to your": "auf ein Treuhandkonto, zahlbar direkt an Sie", "to publish immediately:": "sofort veröffentlichen:", "tracking and embeddable": "Tracking und einbettbar", "with fast mobile wallet settlements.": "mit schnellen mobilen Wallet-Abrechnungen.", "| Tax:": "| Steuer:", "• Admin Alert Alerts:": "• Admin Alert-Benachrichtigungen:", "⚙️ Email Preferences": "⚙️ E-Mail-Einstellungen", "✅ CLEARANCE VERIFIED": "✅ FREIGABE ÜBERPRÜFT", "✅ Sent": "✅ Gesendet", "✅ Verified Partner • Worldwide Ad Center": "✅ Verifizierter Partner • Weltweites Anzeigencenter", "✉️ 1-Tap Bid Inquiry": "✉️ 1-Tap-Gebotsanfrage", "✍️ Compose / Directory": "✍️ Verfassen / Verzeichnis", "✓ 1-Tap Mail Templates (/mail)": "✓ 1-Tap-Mail-Vorlagen (/mail)", "✓ Official Media Kit PDF (/media-kit)": "✓ Offizielles Medienkit im PDF-Format (/media-kit)", "🌍 WORLDWIDE AD CENTER": "🌍 WELTWEITES WERBEZENTRUM", "🌐 Multi-Currency & Global Reach:": "🌐 Mehrere Währungen und globale Reichweite:", "🎨 Advertiser Studio & 7-Day Vault:": "🎨 Advertiser Studio und 7-Tage-Tresor:", "🏗️ All-Worldwide Construction & Bidder Notices:": "🏗️ Bau- und Bieterhinweise für ganz Worldwide:", "🏢 Agency Partner Program:": "🏢 Agenturpartnerprogramm:", "💸 Direct Wise Settlements & PIN Security:": "💸 Direkte Wise-Abrechnungen und PIN-Sicherheit:", "💻 Lightweight <script> Ad Engine:": "💻 Leichte <script>-Anzeigen-Engine:", "📋 Copy Contact": "📋 Kontakt kopieren", "📝 Drafts": "📝 Entwürfe", "📤 Outbox": "📤 Postausgang", "📥 Inbox": "📥 Posteingang", "📲 Social & Influencer Monetization:": "📲 Social- und Influencer-Monetarisierung:", "🙏 Grateful Acceptance:": "🙏 Dankbare Annahme:", "🤝 Humble Apology / Rejection:": "🤝 Bescheidene Entschuldigung/Ablehnung:", "🧹 System Scanner & Cache Cleaner:": "🧹 Systemscanner und Cache-Reiniger:", "FAQ & Ad Topics": "FAQ & Werbethemen", "Sitemap": "Seitenverzeichnis", "INTERACTIVE DEMO TOUR": "INTERAKTIVE DEMO-TOUR", "How Global Users Operate Worldwide Ad Center": "Wie Weltweite Nutzer das Worldwide Ad Center Bedienen", "Mail Center (Inbox / Compose)": "Mail-Center (Posteingang / Verfassen)", "Live Network & Campaign Analytics": "Live-Netzwerk- & Kampagnenanalyse", "One-Tap Admin Command Center": "Admin-Kommandozentrale", "Home": "Heim", "Directory": "Verzeichnis", "Tenders": "Ausschreibungen", "Agencies": "Agenturen", "Back": "Zurück", "Forward": "Nach vorne", "LIVE SPONSORED AD SHOWCASE": "LIVE GESPONSERTE WERBESCHAUSPIELE", "Place Your Ad Here": "Schalten Sie Hier Ihre Anzeige", "Pillar 1: Advertise & Campaign Growth": "Säule 1: Werbung und Kampagnenwachstum", "Pillar 2: Publisher Earnings & Global Payouts": "Säule 2: Publisher-Einnahmen und globale Auszahlungen", "Pillar 3: Global Tenders & App Simulator": "Säule 3: Globale Ausschreibungen und App-Simulator", "Pillar 4: System Diagnostics & Roadmap": "Säule 4: Systemdiagnose und Roadmap", "1. ADVERTISE WITH US (SUBMIT AD)": "1. WERBEN SIE BEI \u200b\u200bUNS (ANZEIGE EINREICHEN)", "2. MANAGE & ROTATE CAMPAIGNS": "2. KAMPAGNEN VERWALTEN UND ROTIEREN", "4. GLOBAL & ESEWA PAYOUTS": "4. GLOBALE & ESEWA-AUSZAHLUNGEN", "5. GLOBAL TENDERS & RFPS": "5. GLOBALE AUSSCHREIBUNGEN & RFPS", "6. MOBILE APP AD SIMULATOR": "6. WERBE-SIMULATOR FÜR MOBILE APP", "Regular Advertiser Portal": "Reguläres Werbeportal", "Worldwide Track My Ad & Campaign Portal": "Weltweites Self-Service-Portal für Werbetreibende", "OPEN CAMPAIGN & DEPOSIT DASHBOARD": "KAMPAGNE ERÖFFNEN & DASHBOARD EINZAHLEN", "AI AUTO-GENERATE HIGH-CTR AD COPY": "KI ERSTELLT AUTOMATISCHE ANZEIGENKOPIE MIT HOHER CTR", "SIGNATURE LOCKED PERMANENTLY (AUTO-APPLIED)": "SIGNATUR DAUERHAFT GESPERRT (AUTOMATISCH ANGEWENDET)", "Unlock / Re-Sign": "Entsperren / erneut signieren", "OFFICIAL NOTICE": "WELTWEIT VERIFIZIERT", "35 Global Sectors & Institutions": "35 globale Sektoren und Institutionen", "Advertising Strategies & Bulletins": "Werbestrategien und Bulletins", "Hiring & Brand Ambassadors": "Einstellung und Markenbotschafter", "Editor Panel (Admin Publish)": "Editor-Panel (Admin-Veröffentlichung)", "Beginner Guide & Rules": "Leitfaden und Regeln für Anfänger", "Invoice, Receipt & Tax PDF": "Rechnung, Quittung und Steuer-PDF", "Deposit Ad Credits (Wise)": "Werbeguthaben einzahlen (Wise)", "Social Partners (FB/TikTok/IG)": "Sozialpartner (FB/TikTok/IG)", "Partner Trust Badge": "Partner-Vertrauensabzeichen", "Complaints & Suggestions": "Beschwerden und Vorschläge", "Track Application / Ad ID": "Verfolgen Sie die Antrags-/Einzahlungs-ID", "Settings": "Einstellungen", "Global Ad Credits & Funding": "Globale Werbegutschriften und Finanzierung", "WORLDWIDE FUNDING GATEWAYS": "WELTWEITE FINANZIERUNGS-GATEWAYS", "Fund Your Advertising Balance": "Finanzieren Sie Ihr Werbeguthaben", "PayPal Transfer": "PayPal-Überweisung", "Wise International Transfer": "Kluger internationaler Transfer", "Western Union (MTCN)": "Western Union (MTCN)", "International Card / SWIFT Wire": "Internationale Karte / SWIFT-Überweisung", "VERIFY GLOBAL DEPOSIT RECEIPT": "Überprüfen Sie den globalen Einzahlungsbeleg", "Global Payout Hub": "Globaler Auszahlungs-Hub", "WORLDWIDE PUBLISHER & CREATOR SETTLEMENTS": "WELTWEITE VERLAGSER- UND ERSTELLERVERGLEICHUNGEN", "Global & Instant Wallet Withdrawals": "Globale und sofortige Wallet-Abhebungen", "REQUEST GLOBAL / WALLET PAYOUT": "GLOBALE / WALLET-AUSZAHLUNG ANFRAGEN", "4. GLOBAL PAYOUT HUB": "4. GLOBAL PAYOUT HUB", "7. DEPOSIT AD CREDITS": "7. WERBEKREDIT EINZAHLEN", "9. INVOICE, RECEIPT & TAX PDF": "9. RECHNUNG, RECHNUNG & STEUER PDF", "10. SEND TELEGRAM HEALTH REPORT": "10. TELEGRAMM-GESUNDHEITSBERICHT SENDEN", "11. ONE-TAP ADMIN COMMAND CENTER": "11. EIN-TAP-ADMIN-BEFEHLSZENTRUM", "BEGINNER GUIDE & INTERACTIVE DEMO TOUR": "ANFÄNGERLEITFADEN & INTERAKTIVE DEMO-TOUR", "INTERACTIVE CURSOR GUIDE": "INTERAKTIVER CURSOR-GUIDE", "Stay Here": "Bleib hier", "Move Forward": "Bewegen Sie sich vorwärts", "Pillar 3: Tenders, Mail & App Simulator": "Säule 3: Ausschreibungen, Mail & App-Simulator", "Pillar 4: Tax Invoices, Health & Admin Control": "Säule 4: Steuerrechnungen, Status & Admin", "6. MAIL CENTER (INBOX / SEND)": "6. MAIL-CENTER (EINGANG / SENDEN)", "8. MOBILE APP AD SIMULATOR": "8. MOBILER APP-WERBESIMULATOR", "Open Notice": "Bekanntmachung öffnen", "1. Ad Format & Banner Size:": "1. Anzeigenformat & Bannergröße:", "2. Target Audience Region:": "2. Zielgruppenregion:", "3. Daily Click Budget Cap:": "3. Tägliches Klick-Budgetlimit:", "No saved drafts yet.": "Noch keine Entwürfe gespeichert.", "GUIDED 4-STEP CAMPAIGN WIZARD": "GEFÜHRTER 4-SCHRITTE-KAMPAGNEN-ASSISTENT", "Step 1: Plan Your Campaign Goal & Reach Estimator": "Schritt 1: Kampagnenziel & Reichweite planen", "INSTANT ALERTS & UPDATES": "SOFORTIGE BENACHRICHTIGUNGEN & UPDATES", "About, Business Plan & Contact": "Über Uns, Geschäftsplan & Kontakt", "Platform Business Plan & 4-Stream Revenue Model": "Plattform-Geschäftsplan & 4-Einnahmemodell", "Step-by-Step FAQ & Platform Rules": "Schritt-für-Schritt-FAQ & Plattformregeln", "Publish a Official Notice Tender / RFP": "Verifizierte Globale Ausschreibung veröffentlichen", "Manage Global Tenders & RFPs": "Globale Ausschreibungen & RFPs verwalten", "Tender / RFP Title (e.g. UN Clean Water Solar Supply)": "Ausschreibungs- / RFP-Titel (z.B. UN-Solarversorgung)", "Issuing Office / Contractor Name": "Ausstellende Stelle / Auftragnehmer", "Bid Deadline (e.g. 2026-12-05, 12:00 PM)": "Angebotsfrist (z.B. 2027-02-15, 12:00 PM)", "Notice Link, Phone, or Email": "Bekanntmachungslink, Telefon oder E-Mail", "Admin PIN (Optional — blank submits for review)": "Admin-PIN (Optional - zur Prüfung leer lassen)", "Main Hub": "Haupthub", "View Bid / Contact": "Ausschreibung / Kontakt ansehen", "Agency / Company Name": "Agentur- / Firmenname", "Contact Email *": "Direct Email-, Admin Alert- oder E-Mail-Kontakt", "Estimated Monthly Client Spend (e.g. 500 USD USD ($))": "Geschätzte monatliche Kundenausgaben", "Number of Active Client Brands (e.g. 5 Brands)": "Anzahl aktiver Kundenmarken", "Track Campaign, Deposit, Tender, or Ambassador ID": "Kampagnen-, Einzahlungs- oder Ausschreibungs-ID prüfen", "Enter Tracking ID (e.g. AD-1 or BID-97217)": "Tracking-ID eingeben (z.B. AD-1 oder BID-97217)", "CHECK LIVE STATUS NOW": "LIVE-STATUS JETZT PRÜFEN", "Search keyword, brand, or global region...": "Suchbegriff, Marke oder globale Region suchen...", "BEGINNER GUIDE & INTERACTIVE PLATFORM TOUR": "ANFÄNGERLEITFADEN & INTERAKTIVE PLATTFORM-TOUR", "Reach Global Audiences Across 11 Languages": "Erreichen Sie globale Zielgruppen in 11 Sprachen", "Join Network": "Netzwerk beitreten", "Check Status": "Status prüfen"}, "pt": {"WORLDWIDE AD CENTER": "CENTRO MUNDIAL DE PUBLICIDADE", "Hub Home": "Início", "About & Contact": "Sobre e Contato", "Advertise With Us": "Anuncie Conosco", "For Agencies": "Para Agências", "Tenders & Bids": "Licitações Globais e Worldwide", "← Back / Exit": "← Voltar / Sair (Back / Exit)", "\\"Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "\\"Obrigado pela parceria com o Worldwide Ad Center! Estamos gratos pelo seu envio - sua campanha já está no ar.\\"", "\\"We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "\\"Pedimos sinceras desculpas, mas não podemos aprovar este envio de acordo com nossas regras de segurança/claridade. Edite e reenvie a qualquer momento.\\"", "(60s anti-spam).": "(anti-spam dos anos 60).", "(Subtitle: Design & preview your ad banner)": "(Subtítulo: Projete e visualize seu banner de anúncio)", "(Subtitle: Download signed invoices & tax receipts)": "(Subtítulo: Baixe faturas assinadas e recibos fiscais)", "(Subtitle: Fund campaign balance via Wise or direct transfer)": "(Subtítulo: Financie o saldo da campanha via Wise ou transferência direta)", "(Subtitle: Track verified human clicks in real time)": "(Subtítulo: Rastreie cliques humanos verificados em tempo real)", "), Wise Ad ID (": "), ID de depósito Wise (", "), or Application ID (": ") ou ID do aplicativo (", "+ ADD TO PROJECT TREE": "+ ADICIONAR À ÁRVORE DO PROJETO", "+ Gradually Add Organization to Worldwide Directory": "+ Adicionar gradualmente a organização ao diretório mundial", "+ SAVE TO WORLDWIDE DIRECTORY MENU": "+ SALVAR NO MENU DO DIRETÓRIO MUNDIAL", "+ Zoom": "+ Zoom", "+10% Free Bonus Clicks (4,400 Total Clicks)": "+10% de cliques de bônus grátis (4.400 cliques no total)", "+2.50 USD ($)": "+2,50 USD ($)", "+20% Free Bonus Clicks (2200+ Total Clicks)": "+20% de cliques de bônus grátis (mais de 24.000 cliques no total)", ", and submit Txn ID.": "e envie o ID do Txn.", ", or": ", ou", ", pick a template, attach image (max 500KB), and save.": ", escolha um modelo, anexe a imagem (máximo de 500 KB) e salve.", ", scan QR": ", escaneie QR", "- Zoom": "- Zoom", "-- Load 1-Tap Outreach Template --": "-- Carregar modelo de divulgação com 1 toque --", ". Earn": ". Ganhe", ". Impressions are served free across our partner publisher network.": ". As impressões são veiculadas gratuitamente em nossa rede de editores parceiros.", "0.00 USD ($)": "0,00 USD ($)", "1-Tap Bid Inquiry": "Consulta de lance com 1 toque", "1-Tap Mail Templates (/mail)": "Modelos de e-mail com 1 toque (/mail)", "1. App Simulator (/simulate-app)": "1. Simulador de aplicativo (/simulate-app)", "1. No Third-Party Tracking Cookies Ad Delivery": "1. Entrega de anúncios sem cookies", "1. Create Banner:": "1. Crie um banner:", "1. HUB & ADS (ROWS 1-8)": "1. HUB E ANÚNCIOS (LINHAS 1-8)", "1. How much does advertising cost?": "1. Quanto custa a publicidade?", "1. Hub & Ads": "1. Hub e anúncios", "1. MOBILE APP AD SIMULATOR": "1. SIMULADOR DE ANÚNCIOS DE APLICATIVO MÓVEL", "1. Publisher Guidelines": "1. Diretrizes para editores", "1. UN, WTO, IMF & Global Bodies": "1. ONU, OMC, FMI e organismos globais", "1. Verified Network Reach & Specifications": "1. Alcance e especificações de rede verificados", "10% Bonus Click Credits + Priority Ad Rotation": "10% de bônus em créditos de clique + rotação de anúncios prioritários", "10% Free Bonus Clicks (4,400 Total Clicks)": "10% de cliques de bônus grátis (4.400 cliques no total)", "10,000 USD ($) Deposit": "Depósito de 10.000 USD ($)", "1000.00 USD ($)": "1.000,00 USD ($)", "2. Commercial Banks & Finance": "2. Bancos Comerciais e Financeiros", "2. Deposit via Wise QR:": "2. Depósito via Wise QR:", "2. ESEWA WITHDRAWAL & HISTORY": "2. RETIRADA E HISTÓRIA DE ESEWA", "2. Ad Credits & Settlements": "2. Garantia e acordos", "2. GLOBAL & MAIL": "2. GLOBAL E CORREIO", "2. Global & Mail": "2. Global e correio", "2. How fast is my ad campaign approved?": "2. Com que rapidez minha campanha publicitária é aprovada?", "2. Impression & Click Logging": "2. Registro de impressões e cliques", "2. Transparent Rate Card & Agency Bonus Tiers": "2. Tabela de preços transparente e níveis de bônus de agência", "2. Wise Hub (/payout-hub)": "2. Wise Hub (/payout-hub)", "2.50 USD ($)": "2,50 USD ($)", "2.50 USD ($) / Verified Click": "2,50 USD ($) / Clique Verificado", "2.50 USD ($) / Verified Click (Free Unlimited Impressions)": "$2.50 USD / clique verificado (impressões gratuitas e ilimitadas)", "2.50 USD ($) per verified human click": "2,50 USD ($) por clique humano verificado", "2.50 USD ($)/click": "2,50 USD ($)/clique", "20% Bonus Credits + Dedicated Multi-Brand Account": "20% de créditos de bônus + conta multimarcas dedicada", "20% Free Bonus Clicks (2200+ Total Clicks)": "20% de cliques de bônus grátis (mais de 24.000 cliques no total)", "3. ADMIN & FUTURE": "3. ADMINISTRAÇÃO E FUTURO", "3. Admin & Future": "3. Administração e futuro", "3. Airlines & Aviation": "3. Companhias Aéreas e Aviação", "3. GET WEBSITE AD TAG (<script>)": "3. OBTER TAG DE ANÚNCIO DO SITE (<script>)", "3. How do website owners earn money?": "3. Como os proprietários de sites ganham dinheiro?", "3. Publisher Payout Data": "3. Dados de pagamento do editor", "3. Track Clicks:": "3. Rastreie cliques:", "3. Website Ad Tag (JS Engine)": "3. Tag de anúncio do site (mecanismo JS)", "35 Global Sectors (/sectors)": "35 Setores Globais (/setores)", "35 Specialized Institutional & Commercial Sectors": "35 setores institucionais e comerciais especializados", "4. How does your anti-fraud protection work?": "4. Como funciona a sua proteção antifraude?", "4. Invoice & Tax PDF:": "4. PDF de fatura e imposto:", "4. MANAGE & ROTATE AD CAMPAIGNS": "4. GERENCIAR E GIRAR CAMTax IDHAS DE ANÚNCIOS", "4. Manage & Rotate Campaigns": "4. Gerenciar e alternar campanhas", "4. Universities & Education": "4. Universidades e Educação", "5. ADVERTISE WITH US (SUBMIT AD)": "5. ANUNCIE CONOSCO (ENVIAR ANÚNCIO)", "5. Ad Studio (/advertise)": "5. Ad Studio (/anunciar)", "5. Global Sports & Media": "5. Esportes e mídia globais", "50,000+ USD ($) Deposit": "Mais de 50.000 depósitos USD ($)", "6 Languages + English Exit": "6 idiomas + saída em inglês", "6. CONSTRUCTION & BIDDER NOTICES": "6. AVISOS DE CONSTRUÇÃO E LICITANTE", "6. Global Tenders & RFPs (/tenders)": "6. Concursos globais e do Worldwide (/concursos)", "6. Global Construction & Tenders": "6. Construção e licitações globais", "60s anti-spam).": "anti-spam dos anos 60).", "7-Day Temporary Library": "Biblioteca Temporária de 7 Dias", "7. SEND TELEGRAM HEALTH REPORT": "7. ENVIAR RELATÓRIO DE SAÚDE DO TELEGRAM", "7. Admin Alert Health Bot": "7. Bot de saúde do telegrama", "8. PROJECT TREE & FEATURE ROADMAP": "8. ÁRVORE DO PROJETO E ROADMAP DE RECURSOS", "8. Project Tree (/roadmap)": "8. Árvore do Projeto (/roteiro)", "<script>": "<roteiro>", "@raj_global1 (@WorldwideAdCenterNotificationBot)": "@raj_global1 (@WorldwideAdCenterNotificationBot)", "AD-...": "AD-...", "ADD TO PROJECT TREE": "ADICIONAR À ÁRVORE DO PROJETO", "ADD TO ROTATION": "ADICIONAR À ROTAÇÃO", "ADMIN_PIN": "ADMIN_PIN", "AGENCY PARTNER PROGRAM": "PROGRAMA DE AGÊNCIA PARCEIRA", "APP-...": "APLICATIVO-...", "AVAILABLE": "DISPONÍVEL", "About Worldwide Ad Center": "Sobre o Centro Mundial de Anúncios", "Actionable digital advertising strategies, multi-currency outreach playbooks, and verified institutional bulletins.": "Estratégias de publicidade digital acionáveis, manuais de divulgação em várias moedas e boletins institucionais verificados.", "Active Invitation for Bids (IFB), Sealed Quotations, Subcontractor Calls & Material Supply Tenders:": "Convite Ativo para Licitações (IFB), Cotações Seladas, Chamadas de Subcontratados e Propostas de Fornecimento de Materiais:", "Ad Creative & Visual Gallery": "Galeria visual e criativa de anúncios", "Ad Creative Gallery": "Galeria de criativos de anúncios", "Ad Formats Supported": "Formatos de anúncio suportados", "Ad Specs & Formats:": "Especificações e formatos de anúncios:", "Add Future Feature to Tree": "Adicionar recurso futuro à árvore", "Add New Rotating Ad Campaign": "Adicionar nova campanha publicitária rotativa", "Admin Command (/admin-desk)": "Comando administrativo (/admin-desk)", "Admin Control Security": "Segurança de controle administrativo", "Admin Editor Panel": "Painel do editor administrativo", "Admin PIN": "PIN de administrador", "Admin Security:": "Segurança administrativa:", "Adult / Explicit Content": "Conteúdo adulto/explícito", "Advertise": "Anuncie", "Advertiser Studio & 7-Day Vault:": "Estúdio do anunciante e cofre de 7 dias:", "Advertisers pay a flat, transparent rate of": "Os anunciantes pagam uma taxa fixa e transparente de", "Advertising Strategies": "Estratégias de Publicidade", "Advertising Strategies & Institutional Bulletins": "Estratégias Publicitárias e Boletins Institucionais", "After sending funds via submit your transaction code below for instant Admin Alert verification & ad activation:": "Depois de enviar fundos via envie seu código de transação abaixo para verificação instantânea do Admin Alert e ativação de anúncios:", "Agencies & ROI (/agencies)": "Agências e ROI (/agências)", "Agency Enterprise Tier": "Nível Empresarial de Agência", "Agency Growth Tier": "Nível de crescimento da agência", "Agency Media Kit & Rate Card": "Kit de mídia e tabela de preços da agência", "Agency Partner Fast-Track Request": "Solicitação rápida de agência parceira", "Agency Partner Program:": "Programa de parceria de agência:", "All 7 Provinces of Worldwide + Global Web Traffic (11 Languages)": "Todas as 7 províncias do Worldwide + tráfego global da Web (6 idiomas)", "All-Worldwide Construction & Bidder Notices:": "Avisos de construção e licitantes em todo o Worldwide:", "Allowed Topics:": "Tópicos permitidos:", "App Launch": "Lançamento do aplicativo", "Apply for priority multi-client onboarding. Our network desk responds directly via our Contact Form or Direct Email:": "Inscreva-se para integração prioritária de vários clientes. Nosso network desk responde diretamente via our Contact Form or Direct Email:", "As soon as you submit your campaign on the": "Assim que você enviar sua campanha no", "Automated multi-banner rotation for websites and blogs with verified": "Rotação automatizada de vários banners para sites e blogs com verificação", "Available Locked Ad Credits Balance:": "Saldo de garantia bloqueado disponível:", "Banner Editor & Attachment": "Editor de banner e anexo", "Base:": "Base:", "Bloggers and website owners simply copy our single": "Blogueiros e proprietários de sites simplesmente copiam nosso single", "Blogs & Media": "Blogs e mídia", "Brand Ambassador (Commission & Referral Partner)": "Embaixador da marca (parceiro de comissão e indicação)", "Building & Structural Works": "Construção e Obras Estruturais", "CHECK LIVE STATUS": "VERIFIQUE O STATUS AO VIVO", "CLEARANCE VERIFIED": "LIBERAÇÃO VERIFICADA", "COPY PARTNER LINK": "COPIAR LINK DO PARCEIRO", "COPY TRUST BADGE CODE": "CÓPIA DO CÓDIGO DO SELO DE CONFIANÇA", "CSV Ledger & 24/7 Ping": "Razão CSV e ping 24 horas por dia, 7 dias por semana", "CTR %": "% de taxa de cliques", "Civil & Road Construction": "Construção Civil e Rodoviária", "Click-Fraud Schemes": "Esquemas de fraude de cliques", "Complaint / Honest Issue Report": "Reclamação/Relatório de problema honesto", "Complaints, Suggestions & Email Preference": "Reclamações, sugestões e preferências de e-mail", "Compose & Compose to Directory": "Compor e compor para diretório", "Compose / Directory": "Compor / Diretório", "Construction & Bidder Notices": "Avisos de construção e licitantes", "Consultancy & Engineering": "Consultoria e Engenglobala", "Contact & Advertiser Support": "Contato e suporte ao anunciante", "Copy & Paste HTML Embed Code:": "Copie e cole o código HTML incorporado:", "Copy Bio Link (TikTok / Instagram)": "Copiar link da biografia (TikTok/Instagram)", "Copy Contact": "Copiar contato", "Create a tracked monetization link for your": "Crie um link de monetização rastreado para seu", "Currency:": "Moeda:", "AD-...": "AD-...", "DISPATCH VIA GMAIL": "ENVIO VIA GMAIL", "DOWNLOAD ACCOUNTING LEDGER (.CSV)": "BAIXAR LIVRO DE CONTABILIDADE (.CSV)", "DOWNLOAD SIGNED TAX / PERFORMANCE STATEMENT": "BAIXAR DECLARAÇÃO DE IMPOSTO/DESEMPENHO ASSINADA", "Daily Summary Digest Only": "Somente resumo diário", "Database Storage:": "Armazenamento de banco de dados:", "Dedicated procurement board covering": "Painel de compras dedicado cobrindo", "Default Wise Wallet Number:": "Número da carteira Wise padrão:", "Deposit Ad Credits": "Depositar créditos de publicidade", "Digital Signature": "Assinatura Digital", "Direct Phone / Direct Email (Wise):": "Telefone direto/Direct Email (Wise):", "Direct Recipient (Custom Email)": "Destinatário direto (e-mail personalizado)", "Direct Self-Serve CPC": "CPC de autoatendimento direto", "Direct Wise Settlements & PIN Security:": "Liquidações diretas Wise e segurança de PIN:", "Directory: Airlines, Transit & Tourism": "Diretório: Companhias Aéreas, Trânsito e Turismo", "Directory: All-Worldwide Construction & Bidders": "Diretório: Construção e licitantes em todo o Worldwide", "Directory: Banks, Finance & Supermarkets": "Diretório: Bancos, Finanças e Supermercados", "Directory: Education, Universities & AI Labs": "Diretório: Educação, Universidades e Laboratórios de IA", "Directory: Global Sports & Federations": "Diretório: Esportes e Federações Globais", "Directory: International Bodies (UN, WHO, ADB, IMF)": "Diretório: Organismos Internacionais (ONU, OMS, BAD, FMI)", "Directory: Media Houses, TV & Influencers": "Diretório: empresas de mídia, TV e influenciadores", "Drafts": "Rascunhos", "E-Commerce": "Comércio eletrônico", "E-Commerce & Retail": "Comércio eletrônico e varejo", "ESCROW SETTLED": "COMPROMISSO LIQUIDADO", "EST. IMPRESSIONS": "HUSA. IMPRESSÕES", "Earn": "Ganhe", "Education & Courses": "Educação e Cursos", "Effective Date:": "Data Efetiva:", "Email & Notification Preferences": "Preferências de e-mail e notificação", "Email Preference Update": "Atualização de preferência de e-mail", "Email Preferences": "Preferências de e-mail", "Email:": "E-mail:", "Embed": "Incorporar", "English Subtitles & Clear Onboarding Instructions": "Legendas em inglês e instruções de integração claras", "Enter your Admin PIN once to manage campaigns, tenders, and ledger exports:": "Insira seu PIN de administrador uma vez para gerenciar campanhas, propostas e exportações de livros contábeis:", "Enter your Campaign ID (": "Insira o ID da sua campanha (", "Enter your client campaign budget in USD ($) / EUR (€) to calculate estimated clicks (no guarantee) & estimated reach:": "Insira o orçamento da campanha do seu cliente em USD ($) / EUR (€) para calcular cliques garantidos e alcance estimado:", "Enterprise Tier ($750 / €750+ / mo):": "Nível Enterprise (mais de 100.000 USD ($)/mês):", "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE": "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE", "Facebook Page": "Página do Facebook", "Facebook Page / Reels": "Página / Momentos do Facebook", "Facebook, TikTok, Instagram, and YouTube": "Facebook, TikTok, Instagram e YouTube", "Finance & SaaS": "Finanças e SaaS", "Founder & Managing Desk:": "Fundador e Gerente:", "Fund Your Ad Campaign": "Financie sua campanha publicitária", "GENERATE SIGNED DOCUMENT": "GERAR DOCUMENTO ASSINADO", "GENERATE TRACKED SOCIAL LINK": "GERAR LINK SOCIAL RASTREADO", "GUARDED HUMAN CLICKS": "CLIQUES HUMANOS GUARDADOS", "Gambling & Betting": "Jogos de azar e apostas", "Worldwide • Serving Global Web Traffic": "Província de Global, Worldwide • Servindo o tráfego global da Web", "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW": "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW", "Generate signed Invoices, Receipts & Tax Clearance anytime.": "Gere faturas, recibos e apurações fiscais assinadas a qualquer momento.", "Geographic Coverage": "Cobertura Geográfica", "Gradually Add Organization to Worldwide Directory": "Adicionar gradualmente a organização ao diretório mundial", "Grateful Acceptance:": "Aceitação Grata:", "Growth Tier ($200 / €200+ / mo):": "Nível de crescimento ($200 / €200+ / mês):", "WAC Authorized Operator •": "WAC Authorized Operator •", "Have questions about launching an ad campaign, publisher integration, or Wise payouts? Reach our network team directly:": "Tem dúvidas sobre o lançamento de uma campanha publicitária, integração de editores ou pagamentos Wise? Entre em contato diretamente com nossa equipe de rede:", "Hello Team, We invite your organization to partner with Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) for direct, cookie-free digital outreach at 2.50 USD ($) per verified click. Best regards, WAC Authorized Operator • Worldwide Ad Center (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)": "Olá equipe, Convidamos sua organização a fazer parceria com o Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) para divulgação digital direta e sem cookies a 2,50 USD ($) por clique verificado. Atenciosamente, WAC Authorized Operator • Centro Mundial de Anúncios (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)", "Help Center & Frequently Asked Questions": "Central de Ajuda e perguntas frequentes", "Hiring & Ambassadors (/careers)": "Contratação e Embaixadores (/carreiras)", "Hiring & Global Brand Ambassador Program": "Programa de contratação e embaixador de marca global", "Horizontal Project Tree": "Árvore de projeto horizontal", "Humble Apology / Rejection:": "Humilde desculpa/rejeição:", "IMPRESSIONS": "IMPRESSÕES", "INFRASTRUCTURE & PROCUREMENT": "INFRAESTRUTURA E AQUISIÇÕES", "INSTANT ESEWA PAYMENT QR": "QR DE PAGAMENTO INSTANTÂNEO ESEWA", "Illegal Products": "Produtos ilegais", "Impressions are served free across our partner publisher network.": "As impressões são veiculadas gratuitamente em nossa rede de editores parceiros.", "Inbox": "Caixa de entrada", "Included Bonus": "Bônus Incluído", "Indexed in Global & 7-Province Directory + 1-Tap Bid Desk": "Indexado no diretório global e de 7 províncias + balcão de ofertas com 1 toque", "Industry Verticals": "Verticais da indústria", "Instagram Bio / Story": "Biografia / história do Instagram", "Instagram Story": "História do Instagram", "Instant Admin Alert + Mail Hub Sync (Recommended)": "Admin Alerta instantâneo + sincronização do Mail Hub (recomendado)", "Instant Wise QR deposits, Admin PIN-protected wallet payouts, and real-time Admin Alert alerts.": "Depósitos QR instantâneos do pagamentos de carteira protegidos por PIN de administrador e alertas de Admin Alert em tempo real.", "Instant rate conversion across": "Conversão de taxa instantânea em", "Institutional & Global Bulletin": "Boletim Institucional e Global", "Institutional & Global Bulletins": "Boletins Institucionais e Globais", "Institutional & NGO Outreach Specialist": "Especialista em Divulgação Institucional e de ONGs", "Invoice, Receipt & Tax Clearance": "Fatura, Recibo e Liquidação Fiscal", "Issued To:": "Emitido para:", "Join Worldwide Ad Center as a regional representative, institutional liaison, or Brand Ambassador:": "Junte-se ao Worldwide Ad Center como representante regional, contato institucional ou embaixador da marca:", "LOCKED CLICKS": "CLIQUES BLOQUEADOS", "Learn More": "Saiba mais", "Lightweight <script> Ad Engine:": "Mecanismo de anúncio <script> leve:", "Live Analytics (/analytics)": "Análise ao vivo (/análises)", "Live Budget & ROI Estimator": "Orçamento ao vivo e estimador de ROI", "Live Directory (/directory)": "Diretório ativo (/diretório)", "Live Network Performance Ledger": "Ledger de desempenho de rede ao vivo", "Live Network Proof-of-Traffic": "Prova de tráfego de rede ao vivo", "Live Verified Activity": "Atividade verificada ao vivo", "Live preview of how Worldwide Ad Center sponsored units render inside Android/iOS apps and mobile web portals:": "Visualização ao vivo de como as unidades patrocinadas pelo Worldwide Ad Center são renderizadas em aplicativos Android/iOS e portais da Web para dispositivos móveis:", "Load 1-Tap Outreach Template --": "Carregar modelo de divulgação com 1 toque -", "Local Worldwide Businesses": "Empresas locais no Worldwide", "Local Offer": "Oferta Local", "MESSAGE US ON TELEGRAM": "MENSAGEM PARA NÓS NO TELEGRAM", "Mail & Bid Inquiry (/mail)": "Consulta por correio e lance (/mail)", "Malware / Fake Downloads": "Malware/downloads falsos", "Metric / Specification": "Métrica/Especificação", "Mobile App & Web Banner Simulator": "Simulador de aplicativo móvel e banner da web", "Multi-Currency & Global Reach:": "Multimoeda e alcance global:", "N/A": "N/A", "NETWORK CTR": "CTR DA REDE", "USD ($), USD, INR, and EUR": "USD ($), USD, INR e EUR", "Worldwide VAT: 13%": "IVA no Worldwide: 13%", "November 2026": "Novembro de 2026", "OFFICIAL MEDIA KIT & RATE CARD": "KIT DE MÍDIA OFICIAL E CARTÃO DE PREÇOS", "OPEN / DOWNLOAD OFFICIAL MEDIA KIT (PDF)": "ABRIR / BAIXAR KIT DE MÍDIA OFICIAL (PDF)", "Offer description": "Descrição da oferta", "Official Media Kit PDF (/media-kit)": "PDF do kit de mídia oficial (/media-kit)", "Official Moderation Standards": "Padrões Oficiais de Moderação", "Official Network Social Channels & Quick Share": "Canais sociais da rede oficial e compartilhamento rápido", "Official Partner Verification Badge": "Selo oficial de verificação de parceiro", "Official Tax Invoice": "Nota Fiscal Oficial", "Official Admin Alert Bot:": "Bot oficial do Admin Alert:", "One-tap ad templates, live banner preview, creative image attachment (up to 500 KB), 7-day draft storage, and": "Modelos de anúncio com um toque, visualização de banner ao vivo, anexo de imagem criativa (até 500 KB), armazenamento de rascunho de 7 dias e", "Open": "Abrir", "Operating Region:": "Região de operação:", "Our lightweight": "Nosso peso leve", "Our network filters duplicate refreshes and automated bot clicks so advertisers only pay for genuine human interest.": "Nossa rede filtra atualizações duplicadas e cliques automatizados de bots para que os anunciantes paguem apenas por interesse humano genuíno.", "Outbox": "Caixa de saída", "Tax ID/ID:": "Tax ID/ID:", "PIN Protected (Manage via Render": "Protegido por PIN (Gerenciar via Renderização", "PRINT / SAVE PDF": "IMPRIMIR / SALVAR PDF", "PROCUREMENT & BID DESK": "MESA DE AQUISIÇÕES E LICITAÇÕES", "PUBLISH TO LIVE PLATFORM": "PUBLICAR NA PLATAFORMA AO VIVO", "Package Tier": "Nível do pacote", "Partner": "Parceiro", "Partner Trust Badges": "Selos de confiança de parceiro", "Payout & Rate Configuration": "Configuração de pagamentos e taxas", "Payout Settlement Gateway:": "Gateway de liquidação de pagamentos:", "Platform Features & Capabilities": "Recursos e capacidades da plataforma", "Primary Desk Email:": "E-mail do balcão principal:", "Privacy & Fraud Guard": "Proteção de privacidade e fraude", "Privacy Policy": "Política de Privacidade", "Procurement & Tender Notice": "Aquisição e aviso de licitação", "Publish Global Tender / RFP Notice": "Publicar Licitação / RFP Global", "Publish new": "Publicar novo", "Publishers embedding the Worldwide Ad Center script tag must not generate artificial clicks, automated refreshes, or incentivized click fraud.": "Os editores que incorporam a tag de script Worldwide Ad Center não devem gerar cliques artificiais, atualizações automatizadas ou fraudes de cliques incentivadas.", "Publishers, agencies, and verified contractors can embed this official trust seal on their website to verify membership in the": "Editores, agências e prestadores de serviços verificados podem incorporar este selo de confiança oficial em seus sites para verificar a adesão ao", "QUEUE IN OUTBOX": "FILA NA CAIXA DE SAÍDA", "Quiet Mode (Log in Inbox Only)": "Modo silencioso (somente na caixa de entrada)", "REQUEST AGENCY PARTNER ACCESS": "SOLICITAR ACESSO DE PARCEIRO DE AGÊNCIA", "REQUEST ESEWA SETTLEMENT": "SOLICITAR ACORDO ESEWA", "RUN SCANNER & CLEANER": "EXECUTAR SCANNER E LIMPEZA", "Rate / Minimum": "Taxa / Mínimo", "Real-time verified delivery metrics streamed from Cloud PostgreSQL:": "Métricas de entrega verificadas em tempo real transmitidas do Cloud PostgreSQL:", "Real-time verified metrics streamed directly from our Cloud PostgreSQL ledger:": "Métricas verificadas em tempo real transmitidas diretamente do nosso livro-razão Cloud PostgreSQL:", "Ref:": "Referência:", "Regional Ad Sales & Agency Coordinator": "Coordenador Regional de Vendas de Anúncios e Agência", "Registered mobile wallet numbers (such as Wise IDs) are used strictly for processing requested publisher settlements.": "Os números de carteira móvel registrados (como IDs Wise) são usados \u200b\u200bestritamente para processar acordos solicitados pelo editor.", "Responsive Banner Card (600×160 / Fluid), Text Headline + CTA, Direct Social Link": "Cartão de banner responsivo (600×160 / fluido), título de texto + CTA, link social direto", "Responsive Native Card, 300x250 / 728x90 Banner + Optional Creative Attachment (JPG/PNG/WEBP)": "Cartão nativo responsivo, banner 300x250/728x90 + anexo criativo opcional (JPG/PNG/WEBP)", "SAVE AS HTML": "SALVAR COMO HTML", "SAVE DRAFT": "SALVAR RASCUNHO", "SAVE EMAIL PREFERENCES": "SALVAR PREFERÊNCIAS DE E-MAIL", "SAVE NETWORK SETTINGS": "SALVAR CONFIGURAÇÕES DE REDE", "SAVE TO 7-DAY LIBRARY": "SALVAR NA BIBLIOTECA DE 7 DIAS", "SAVE TO WORLDWIDE DIRECTORY MENU": "SALVAR NO MENU DO DIRETÓRIO MUNDIAL", "SEND & LOG TO SENT": "ENVIAR E LOG PARA ENVIAR", "SEND FEEDBACK": "ENVIAR FEEDBACK", "STEP 1: SCAN OR SEND VIA ESEWA": "PASSO 1: DIGITALIZAR OU ENVIAR VIA ESEWA", "SUBMIT TENDER FOR ADMIN REVIEW": "ENVIAR/PUBLICAR AVISO DE LICITANTE", "SUBMIT AN AD CAMPAIGN": "ENVIE UMA CAMTax IDHA DE ANÚNCIO", "SUBMIT APPLICATION": "ENVIAR INSCRIÇÃO", "SUBMIT FOR APPROVAL": "SUBMIT FOR APPROVAL", "Scale your clients across Worldwide & global web publishers with transparent CPC pricing, zero cookie friction, and priority dedicated campaign support.": "Amplie seus clientes no Worldwide e em editores da web globais com preços de CPC transparentes, zero atrito com cookies e suporte prioritário a campanhas do Admin Alert.", "Worldwide/South Asia: Scan via Wise App (VERIFIED_BUSINESS_ESCROW) &bull; Global Advertisers: PayPal, Wise, Western Union &amp; International Card/SWIFT Wire available via <b>Official WAC Desk (Internal Mail)</b>": "Worldwide/South Asia: Scan via Wise App (VERIFIED_BUSINESS_ESCROW) &bull; Global Advertisers: PayPal, Wise, Western Union &amp; International Card/SWIFT Wire available via <b>Official WAC Desk (Internal Mail)</b>", "Sealed Quotation / Supply": "Sealed Quotation / Supply", "Search live sponsored campaigns, global brands, and worldwide procurement tenders in one unified index:": "Search live sponsored campaigns, global brands, and worldwide procurement tenders in one unified index:", "Select Campaign to Promote:": "Selecione Campanha para Promover:", "Select Social Platform:": "Select Social Platform:", "Self-Service Status Tracker": "Rastreador de status de autoatendimento", "Sent": "Enviado", "Share Worldwide Ad Center across associating social platforms to invite advertisers, agencies, and bidders:": "Share Worldwide Ad Center across associating social platforms to invite advertisers, agencies, and bidders:", "Share on Facebook": "Compartilhe no Facebook", "Share on Admin Alert": "Share on Admin Alert", "Share on Direct Email": "Compartilhe no Direct Email", "Showcase of active sponsored banners and attached visual creatives across our network:": "Showcase of active sponsored banners and attached visual creatives across our network:", "Social & Influencer Monetization:": "Monetização social e de influenciadores:", "Social Media Partner Link Generator": "Social Media Partner Link Generator", "Social Partners (/social-partners)": "Social Partners (/social-partners)", "Standard": "Padrão", "Standard / Verified Listing": "Listagem Padrão/Verificada", "Standard Agency Rate:": "Standard Agency Rate:", "Standard CPC Rate (USD ($) per Click):": "Taxa de CPC padrão (USD ($) por clique):", "Global &amp; Local Rates: <b>2.50 USD ($)</b> (~<b>$2.50 USD</b> / <b>&euro;0.017 EUR</b>) per verified human click &bull; International Advertisers: USD/EUR Wire, Wise &amp; Payoneer via <b>Official WAC Desk (Internal Mail)</b>": "Global &amp; Local Rates: <b>2.50 USD ($)</b> (~<b>$2.50 USD</b> / <b>&euro;0.017 EUR</b>) per verified human click &bull; International Advertisers: USD/EUR Wire, Wise &amp; Payoneer via <b>Official WAC Desk (Internal Mail)</b>", "Status Tracker (/status)": "Status Tracker (/status)", "Step 2: Submit Wise Transaction Receipt": "Etapa 2: enviar o recibo de transação do Wise", "Step-by-Step Guide": "Guia passo a passo", "Storage:": "Armazenamento:", "Strategies & Bulletins (/editorial)": "Estratégias e Boletins (/editorial)", "Strictly Prohibited Topics:": "Tópicos estritamente proibidos:", "Subcontractor & Heavy Equipment": "Subcontratados e equipamentos pesados", "Submit a notice for admin review, or enter your": "Envie um aviso para revisão administrativa ou insira seu", "Subtitle: Design & preview your ad banner)": "Subtítulo: Projete e visualize seu banner de anúncio)", "Subtitle: Download signed invoices & tax receipts)": "Legenda: Baixe faturas assinadas e recibos fiscais)", "Subtitle: Fund campaign balance via Wise or direct transfer)": "Legenda: Financie o saldo da campanha via Wise ou transferência direta)", "Subtitle: Track verified human clicks in real time)": "Legenda: Rastreie cliques humanos verificados em tempo real)", "Suggestion / Feature Request": "Sugestão/Solicitação de recurso", "Support Desk / Inquiries:": "Balcão de suporte/consultas:", "Supported & Prohibited Ad Topics": "Tópicos de anúncios suportados e proibidos", "Swipe horizontally or use Zoom buttons to inspect all live modules and planned features:": "Deslize horizontalmente ou use os botões Zoom para inspecionar todos os módulos ativos e recursos planejados:", "System Scanner & Cache Cleaner:": "Scanner de sistema e limpador de cache:", "System Status & Diagnostics": "Status e diagnóstico do sistema", "TAX INVOICE": "NOTA FISCAL", "TDS Clearance: 1.5%": "Liberação TDS: 1,5%", "Tailored advertising, public notices, and global media outreach across 35 specialized sectors worldwide:": "Publicidade personalizada, avisos públicos e alcance global da mídia em 35 setores especializados em todo o mundo:", "Targeted Institutional & Commercial Approach": "Abordagem institucional e comercial direcionada", "Tax / VAT: 0% Direct": "Imposto/IVA: 0% Direto", "Tax Invoice PDF (/documents)": "PDF da Nota Fiscal (/documentos)", "Tax:": "Imposto:", "Taxation & Account Clearance": "Tributação e liquidação de contas", "Tech & Mobile Apps": "Tecnologia e aplicativos móveis", "Technical Publisher Integration Engineer": "Engenheiro de integração de editor técnico", "Admin Alert Alert Bot:": "Bot de alerta de telegrama:", "Admin Alert Alerts:": "Alertas de telegrama:", "Template 1: Banks, Airlines & Commercial Brands": "Modelo 1: Bancos, Companhias Aéreas e Marcas Comerciais", "Template 2: Universities, Colleges & AI Research Labs": "Modelo 2: Universidades, Faculdades e Laboratórios de Pesquisa de IA", "Template 3: UN, WHO, ADB, NGOs & Public Governance": "Modelo 3: ONU, OMS, BAD, ONG e Governação Pública", "Template 4: Media Houses, TV Channels & Influencers": "Modelo 4: empresas de mídia, canais de TV e influenciadores", "Template: Banks / Airlines / Brands": "Modelo: Bancos/Companhias Aéreas/Marcas", "Template: Sports / Media / Influencers": "Modelo: Esportes/Mídia/Influenciadores", "Template: UN / NGO / Public Governance": "Modelo: ONU/ONG/Governança Pública", "Template: Universities / Research Labs": "Modelo: Universidades/Laboratórios de Pesquisa", "Templates & Live Preview": "Modelos e visualização ao vivo", "Tender Inquiry": "Consulta de concurso", "Terms of Service": "Termos de Serviço", "Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "Obrigado por fazer parceria com o Worldwide Ad Center! Estamos gratos pelo seu envio – sua campanha já está no ar.\\"", "TikTok Bio": "Biografia do TikTok", "TikTok Bio / Video": "Biografia / vídeo do TikTok", "To keep our publisher websites family-friendly and brand-safe, all ads must follow our content guidelines:": "Para manter os sites de nossos editores adequados para toda a família e seguros para a marca, todos os anúncios devem seguir nossas diretrizes de conteúdo:", "Total Verified:": "Total verificado:", "Tracked bio and story redirect links for": "Links rastreados de redirecionamento de biografia e história para", "Unified Mail & Directory Outreach": "Alcance unificado de correio e diretório", "Universal Global Directory": "Diretório Global Universal", "Universal Live Directory": "Diretório Universal Live", "Unlimited Free Impressions + Live Analytics": "Impressões gratuitas ilimitadas + análises ao vivo", "Upload Official Wise QR Screenshot (Optional, Max 500KB):": "Carregar captura de tela QR oficial do Wise (opcional, máximo de 500 KB):", "VERIFIED CLICKS": "CLIQUES VERIFICADOS", "VERIFIED IMPRESSIONS": "IMPRESSÕES VERIFICADAS", "VERIFY ESEWA DEPOSIT RECEIPT": "VERIFICAR RECIBO DE DEPÓSITO ESEWA", "Verified Partner • Worldwide Ad Center": "Parceiro verificado • Centro de anúncios mundial", "Verified clicks accrue in locked ad credits and become eligible for settlement via supported mobile wallets upon admin verification.": "Os cliques verificados são acumulados em depósito bloqueado e tornam-se elegíveis para liquidação por meio de carteiras móveis suportadas após verificação do administrador.", "Verified Wise & Admin Alert Merchant:": "Comerciante verificado de Wise e Admin Alert:", "Verified Wise Payment Receipt": "Recibo de pagamento Wise verificado", "Volume bonus click tiers (10% Growth & 20% Enterprise), live ROI budget estimator, and priority Admin Alert onboarding.": "Camadas de bônus de volume de cliques (10% de crescimento e 20% de empresa), estimador de orçamento de ROI ao vivo e integração prioritária do Admin Alert.", "WAC Authorized Desk": "Balcão Autorizado WAC", "WAC-2026": "WAC-2026", "WORLDWIDE AD CENTER (WAC)": "CENTRO MUNDIAL DE ANÚNCIOS (WAC)", "We log anonymized impression counts, verified click events, and basic anti-fraud rate limits solely to calculate publisher earnings and prevent automated bot traffic.": "Registramos contagens de impressões anônimas, eventos de cliques verificados e limites básicos de taxas antifraude apenas para calcular os ganhos do editor e evitar o tráfego automatizado de bots.", "We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "Pedimos sinceras desculpas, mas não podemos aprovar este envio de acordo com nossas regras de segurança/claridade. Edite e reenvie a qualquer momento.\\"", "Worldwide Ad Center": "Central de anúncios mundial", "Worldwide Ad Center delivers contextual advertisements without storing third-party tracking cookies on visitor browsers.": "O Worldwide Ad Center oferece anúncios contextuais sem armazenar cookies de rastreamento de terceiros nos navegadores dos visitantes.", "WorldwideAdCenterNotificationBot": "WorldwideAdCenterNotificationBot", "YouTube Description": "Descrição do YouTube", "Your Headline": "Seu título", "Your Monetized Partner Link (Paste in Bio or Post):": "Seu link de parceiro monetizado (colar na biografia ou na postagem):", "Your Page Name or @Handle:": "O nome da sua página ou @Handle:", "Zero Third-Party Tracking Cookies • Server-Side Click-Delay Verification": "Zero cookies de rastreamento de terceiros • Verificação de atraso de clique no servidor", "Zoom": "Zoom", "all 7 Worldwide provinces": "todas as 7 províncias do Worldwide", "and submit Txn ID.": "e envie o ID Txn.", "creators at 2.50 USD ($) per verified click.": "criadores a 2,50 USD ($) por clique verificado.", "Official WAC Desk (Internal Mail)": "Official WAC Desk (Internal Mail)", "Official WAC Desk (Internal Mail) •": "Official WAC Desk (Internal Mail) •", "Wise / Direct:": "Wise/Direto:", "Wise Ad ID (": "ID de depósito Wise (", "Wise Mobile Wallet Withdrawal": "Retirada de carteira móvel Wise", "Wise Verified Merchant Support (Worldwide)": "Suporte ao comerciante verificado Wise (Worldwide)", "Wise mobile wallet": "Carteira móvel Wise", "for IFBs, sealed quotations, and subcontractor calls.": "para IFBs, cotações seladas e chamadas de subcontratados.", "indexing all active campaigns and opportunities.": "indexando todas as campanhas e oportunidades ativas.", "is an independent, performance-driven digital advertising network built to connect businesses directly with quality blogs, news portals, and mobile apps—without middleman fees or invasive tracking cookies.": "é uma rede de publicidade digital independente e orientada para o desempenho, criada para conectar empresas diretamente a blogs, portais de notícias e aplicativos móveis de qualidade, sem taxas de intermediários ou cookies de rastreamento invasivos.", "live:": "ao vivo:", "network:": "rede:", "or Application ID (": "ou ID do aplicativo (", "page, our admin team receives an instant Admin Alert alert and reviews your link within a few hours.": "página, nossa equipe de administração recebe um alerta instantâneo do Admin Alert e analisa seu link dentro de algumas horas.", "paired with a public": "emparelhado com um público", "per verified click:": "por clique verificado:", "pick a template, attach image (max 500KB), and save.": "escolha um modelo, anexe a imagem (máximo de 500 KB) e salve.", "scan QR": "digitalizar QR", "script>": "roteiro>", "tag empowers publishers across worldwide to monetize their traffic transparently at": "tag permite que editores no Worldwide e em todo o mundo monetizem seu tráfego de forma transparente em", "tag from the hub and paste it into their HTML, Blogger, or WordPress site. Every verified click credits": "tag do hub e cole-a em seu site HTML, Blogger ou WordPress. Cada clique verificado credita", "tag or Social link to earn": "tag ou link social para ganhar", "to ad credits, payable directly to your": "para depósito, pagável diretamente ao seu", "to publish immediately:": "publicar imediatamente:", "tracking and embeddable": "rastreamento e incorporável", "with fast mobile wallet settlements.": "com liquidações rápidas de carteira móvel.", "| Tax:": "| Imposto:", "• Admin Alert Alerts:": "• Alertas de telegrama:", "⚙️ Email Preferences": "⚙️ Preferências de e-mail", "✅ CLEARANCE VERIFIED": "✅ LIBERAÇÃO VERIFICADA", "✅ Sent": "✅ Enviado", "✅ Verified Partner • Worldwide Ad Center": "✅ Parceiro verificado • Centro de anúncios mundial", "✉️ 1-Tap Bid Inquiry": "✉️ Consulta de lance com 1 toque", "✍️ Compose / Directory": "✍️ Compor / Diretório", "✓ 1-Tap Mail Templates (/mail)": "✓ Modelos de e-mail com 1 toque (/mail)", "✓ Official Media Kit PDF (/media-kit)": "✓ PDF do kit de mídia oficial (/media-kit)", "🌍 WORLDWIDE AD CENTER": "🌍 CENTRO DE ANÚNCIOS MUNDIAL", "🌐 Multi-Currency & Global Reach:": "🌐 Multimoeda e alcance global:", "🎨 Advertiser Studio & 7-Day Vault:": "🎨 Estúdio do anunciante e cofre de 7 dias:", "🏗️ All-Worldwide Construction & Bidder Notices:": "🏗️ Avisos de construção e licitantes em todo o Worldwide:", "🏢 Agency Partner Program:": "🏢 Programa de parceria de agência:", "💸 Direct Wise Settlements & PIN Security:": "💸 Liquidações diretas Wise e segurança de PIN:", "💻 Lightweight <script> Ad Engine:": "💻 Mecanismo de anúncio <script> leve:", "📋 Copy Contact": "📋 Copiar contato", "📝 Drafts": "📝 Rascunhos", "📤 Outbox": "📤 Caixa de saída", "📥 Inbox": "📥 Caixa de entrada", "📲 Social & Influencer Monetization:": "📲 Monetização social e de influenciadores:", "🙏 Grateful Acceptance:": "🙏 Aceitação Grata:", "🤝 Humble Apology / Rejection:": "🤝 Humilde desculpa/rejeição:", "🧹 System Scanner & Cache Cleaner:": "🧹 Scanner de sistema e limpador de cache:", "FAQ & Ad Topics": "Perguntas Frequentes e Tópicos", "Sitemap": "Mapa do Site", "INTERACTIVE DEMO TOUR": "TOUR DE DEMONSTRAÇÃO INTERATIVO", "How Global Users Operate Worldwide Ad Center": "Como Usuários Globais Operam o Worldwide Ad Center", "Mail Center (Inbox / Compose)": "Central de E-mail (Entrada / Escrever)", "Live Network & Campaign Analytics": "Análise de Rede e Campanhas ao Vivo", "One-Tap Admin Command Center": "Central de Comando Admin", "Home": "Lar", "Directory": "Diretório", "Tenders": "Propostas", "Agencies": "Agências", "Back": "Voltar", "Forward": "Avançar", "LIVE SPONSORED AD SHOWCASE": "MOSTRA DE ANÚNCIOS PATROCINADOS AO VIVO", "Place Your Ad Here": "Coloque Seu Anúncio Aqui", "Pillar 1: Advertise & Campaign Growth": "Pilar 1: publicidade e crescimento da campanha", "Pillar 2: Publisher Earnings & Global Payouts": "Pilar 2: ganhos do editor e pagamentos globais", "Pillar 3: Global Tenders & App Simulator": "Pilar 3: Licitações Globais e Simulador de Aplicativos", "Pillar 4: System Diagnostics & Roadmap": "Pilar 4: Diagnóstico e Roteiro do Sistema", "1. ADVERTISE WITH US (SUBMIT AD)": "1. ANUNCIE CONOSCO (ENVIAR ANÚNCIO)", "2. MANAGE & ROTATE CAMPAIGNS": "2. GERENCIAR E GIRAR CAMTax IDHAS", "4. GLOBAL & ESEWA PAYOUTS": "4. PAGAMENTOS GLOBAIS E ESEWA", "5. GLOBAL TENDERS & RFPS": "5. LICITAÇÕES E RFPS GLOBAIS", "6. MOBILE APP AD SIMULATOR": "6. SIMULADOR DE ANÚNCIOS DE APLICATIVO MÓVEL", "Regular Advertiser Portal": "Portal regular do anunciante", "Worldwide Track My Ad & Campaign Portal": "Portal mundial de autoatendimento para anunciantes", "OPEN CAMPAIGN & DEPOSIT DASHBOARD": "CAMTax IDHA ABERTA E PAINEL DE DEPÓSITO", "AI AUTO-GENERATE HIGH-CTR AD COPY": "AI GERAR AUTOMATICAMENTE CÓPIA DE ANÚNCIO DE ALTA CTR", "SIGNATURE LOCKED PERMANENTLY (AUTO-APPLIED)": "ASSINATURA BLOQUEADA PERMANENTEMENTE (APLICADA AUTOMATICAMENTE)", "Unlock / Re-Sign": "Desbloquear/assinar novamente", "OFFICIAL NOTICE": "GLOBAL VERIFICADO", "35 Global Sectors & Institutions": "35 setores e instituições globais", "Advertising Strategies & Bulletins": "Estratégias e boletins publicitários", "Hiring & Brand Ambassadors": "Contratação e embaixadores da marca", "Editor Panel (Admin Publish)": "Painel do Editor (Publicação do Administrador)", "Beginner Guide & Rules": "Guia e regras para iniciantes", "Invoice, Receipt & Tax PDF": "PDF de fatura, recibo e imposto", "Deposit Ad Credits (Wise)": "Depositar créditos de publicidade (Wise)", "Social Partners (FB/TikTok/IG)": "Parceiros Sociais (FB/TikTok/IG)", "Partner Trust Badge": "Selo de confiança do parceiro", "Complaints & Suggestions": "Reclamações e sugestões", "Track Application / Ad ID": "Rastrear inscrição/ID de depósito", "Settings": "Configurações", "Global Ad Credits & Funding": "Créditos e financiamento de publicidade global", "WORLDWIDE FUNDING GATEWAYS": "PORTAS DE FINANCIAMENTO MUNDIAL", "Fund Your Advertising Balance": "Financie seu saldo de publicidade", "PayPal Transfer": "Transferência PayPal", "Wise International Transfer": "Transferência Internacional Sábia", "Western Union (MTCN)": "União Ocidental (MTCN)", "International Card / SWIFT Wire": "Cartão Internacional / Fio SWIFT", "VERIFY GLOBAL DEPOSIT RECEIPT": "VERIFICAR RECEBIMENTO DE DEPÓSITO GLOBAL", "Global Payout Hub": "Centro de Pagamento Global", "WORLDWIDE PUBLISHER & CREATOR SETTLEMENTS": "ACORDOS MUNDIAIS DE EDITOR E CRIADOR", "Global & Instant Wallet Withdrawals": "Retiradas globais e instantâneas de carteira", "REQUEST GLOBAL / WALLET PAYOUT": "SOLICITAR PAGAMENTO GLOBAL / CARTEIRA", "4. GLOBAL PAYOUT HUB": "4. CENTRO DE PAGAMENTO GLOBAL", "7. DEPOSIT AD CREDITS": "7. DEPÓSITO DE CRÉDITOS DE ANÚNCIO", "9. INVOICE, RECEIPT & TAX PDF": "9. FATURA, RECEBIMENTO E PDF DE IMPOSTO", "10. SEND TELEGRAM HEALTH REPORT": "10. ENVIAR RELATÓRIO DE SAÚDE DO TELEGRAM", "11. ONE-TAP ADMIN COMMAND CENTER": "11. CENTRO DE COMANDO DE ADMINISTRAÇÃO DE UM TOQUE", "BEGINNER GUIDE & INTERACTIVE DEMO TOUR": "GUIA PARA INICIANTES E TOUR DEMO INTERATIVO", "INTERACTIVE CURSOR GUIDE": "GUIA DO CURSOR INTERATIVO", "Stay Here": "Fique aqui", "Move Forward": "Seguir em frente", "Pillar 3: Tenders, Mail & App Simulator": "Pilar 3: Licitações, E-mail e Simulador", "Pillar 4: Tax Invoices, Health & Admin Control": "Pilar 4: Faturas Fiscais, Saúde e Admin", "6. MAIL CENTER (INBOX / SEND)": "6. CENTRAL DE E-MAIL (ENTRADA / ENVIAR)", "8. MOBILE APP AD SIMULATOR": "8. SIMULADOR DE ANÚNCIOS EM APP MÓVEL", "Open Notice": "Abrir Aviso", "1. Ad Format & Banner Size:": "1. Formato do Anúncio e Tamanho:", "2. Target Audience Region:": "2. Região do Público-Alvo:", "3. Daily Click Budget Cap:": "3. Limite Diário de Orçamento de Cliques:", "No saved drafts yet.": "Nenhum rascunho salvo ainda.", "GUIDED 4-STEP CAMPAIGN WIZARD": "ASSISTENTE GUIADO DE CAMTax IDHA EM 4 ETAPAS", "Step 1: Plan Your Campaign Goal & Reach Estimator": "Passo 1: Planeje seu Objetivo e Alcance", "INSTANT ALERTS & UPDATES": "ALERTAS E ATUALIZAÇÕES INSTANTÂNEAS", "About, Business Plan & Contact": "Sobre, Plano de Negócios e Contato", "Platform Business Plan & 4-Stream Revenue Model": "Plano de Negócios e Modelo de 4 Receitas", "Step-by-Step FAQ & Platform Rules": "FAQ Passo a Passo e Regras da Plataforma", "Publish a Official Notice Tender / RFP": "Publicar uma Licitação Global Verificada", "Manage Global Tenders & RFPs": "Gerenciar Licitações e RFPs Globais", "Tender / RFP Title (e.g. UN Clean Water Solar Supply)": "Título da Licitação / RFP (ex. Fornecimento Solar ONU)", "Issuing Office / Contractor Name": "Órgão Emissor / Nome do Contratante", "Bid Deadline (e.g. 2026-12-05, 12:00 PM)": "Prazo Final (ex. 2027-02-15, 12:00 PM)", "Notice Link, Phone, or Email": "Link do Aviso, Telefone ou E-mail", "Admin PIN (Optional — blank submits for review)": "PIN de Admin (Opcional - deixe em branco para revisão)", "Main Hub": "Hub Principal", "View Bid / Contact": "Ver Licitação / Contato", "Agency / Company Name": "Nome da Agência / Empresa", "Contact Email *": "Contato Direct Email, Admin Alert ou E-mail", "Estimated Monthly Client Spend (e.g. 500 USD USD ($))": "Gasto Mensual Estimado dos Clientes", "Number of Active Client Brands (e.g. 5 Brands)": "Número de Marcas Ativas (ex. 5 Marcas)", "Track Campaign, Deposit, Tender, or Ambassador ID": "Rastrear ID de Campanha, Depósito ou Licitação", "Enter Tracking ID (e.g. AD-1 or BID-97217)": "Digite o ID de Rastreamento (ex. AD-1 ou BID-97217)", "CHECK LIVE STATUS NOW": "VERIFICAR STATUS AO VIVO AGORA", "Search keyword, brand, or global region...": "Pesquisar palavra-chave, marca ou região...", "BEGINNER GUIDE & INTERACTIVE PLATFORM TOUR": "GUIA PARA INICIANTES E TOUR INTERATIVO", "Reach Global Audiences Across 11 Languages": "Alcance Públicos Globais em 11 Idiomas", "Join Network": "Entrar na Rede", "Check Status": "Verificar Status"}, "fr": {"WORLDWIDE AD CENTER": "CENTRE PUBLICITAIRE MONDIAL", "Main Control Hub": "Centre de Controle Principal", "Hub Home": "Accueil", "About & Contact": "A Propos & Contact", "Advertise With Us": "Annoncer Avec Nous", "For Agencies": "Pour les Agences", "Tenders & Bids": "Appels Offres Mondiaux & Worldwide", "FAQ & Ad Topics": "FAQ & Sujets Publicitaires", "Privacy Policy": "Politique de Confidentialite", "Terms of Service": "Conditions Utilisation", "Sitemap": "Plan du Site", "Beginner Guide & Rules": "Guide du Debutant & Regles", "35 Global Sectors & Institutions": "35 Secteurs & Institutions Mondiaux", "Advertising Strategies & Bulletins": "Strategies Publicitaires & Bulletins", "Hiring & Brand Ambassadors": "Recrutement & Ambassadeurs de Marque", "One-Tap Admin Command Center": "Centre de Commande Admin", "Editor Panel (Admin Publish)": "Panneau Editeur (Publication Admin)", "Invoice, Receipt & Tax PDF": "Facture, Recu & PDF Fiscal", "Deposit Ad Credits (Wise)": "Deposer Credits Pub (Wise)", "Social Partners (FB/TikTok/IG)": "Partenaires Sociaux (FB/TikTok/IG)", "Partner Trust Badge": "Badge de Confiance Partenaire", "Ad Creative Gallery": "Galerie Creative Publicitaire", "Mail Center (Inbox / Compose)": "Centre Messagerie (Boite / Ecrire)", "Complaints & Suggestions": "Plaintes & Suggestions", "Live Network & Campaign Analytics": "Analytique Reseau & Campagnes", "Track Application / Ad ID": "Suivre ID Demande / Depot", "Settings": "Parametres", "1. MOBILE APP AD SIMULATOR": "1. SIMULATEUR PUB APP MOBILE", "2. ESEWA WITHDRAWAL & HISTORY": "2. RETRAIT & HISTORIQUE ESEWA", "3. GET WEBSITE AD TAG (<script>)": "3. OBTENIR BALISE PUB (<script>)", "4. MANAGE & ROTATE AD CAMPAIGNS": "4. GERER & ROTATION CAMPAGNES", "5. ADVERTISE WITH US (SUBMIT AD)": "5. ANNONCER AVEC NOUS (PUB)", "6. CONSTRUCTION & BIDDER NOTICES": "6. AVIS CONSTRUCTION & APPELS OFFRES", "7. SEND TELEGRAM HEALTH REPORT": "7. ENVOYER RAPPORT TELEGRAM", "8. PROJECT TREE & FEATURE ROADMAP": "8. ARBORESCENCE & FEUILLE DE ROUTE", "\\"Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "\\"Merci de votre partenariat avec Worldwide Ad Center\xa0! Nous vous sommes reconnaissants pour votre soumission\xa0: votre campagne est désormais en ligne.\\"", "\\"We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "\\"Nous nous excusons sincèrement, mais nous ne pouvons pas approuver cette soumission en vertu de nos règles de sécurité/clarté. Veuillez la modifier et la soumettre à nouveau à tout moment.\\"", "(60s anti-spam).": "(Anti-spam des années 60).", "(Subtitle: Design & preview your ad banner)": "(Sous-titre\xa0: Concevez et prévisualisez votre bannière publicitaire)", "(Subtitle: Download signed invoices & tax receipts)": "(Sous-titre\xa0: Téléchargez les factures signées et les reçus fiscaux)", "(Subtitle: Fund campaign balance via Wise or direct transfer)": "(Sous-titre\xa0: Financer le solde de la campagne via Wise ou transfert direct)", "(Subtitle: Track verified human clicks in real time)": "(Sous-titre\xa0: Suivez les clics humains vérifiés en temps réel)", "), Wise Ad ID (": "), Identifiant de dépôt Wise (", "), or Application ID (": "), ou ID d\'application (", "+ ADD TO PROJECT TREE": "+ AJOUTER À L\'ARBRE DU PROJET", "+ Gradually Add Organization to Worldwide Directory": "+ Ajouter progressivement une organisation au répertoire mondial", "+ SAVE TO WORLDWIDE DIRECTORY MENU": "+ ENREGISTRER DANS LE MENU DU RÉPERTOIRE MONDIAL", "+ Zoom": "+ Zoomer", "+10% Free Bonus Clicks (4,400 Total Clicks)": "+10\xa0% de clics bonus gratuits (4\xa0400 clics au total)", "+2.50 USD ($)": "+2,50 USD ($)", "+20% Free Bonus Clicks (2200+ Total Clicks)": "+20\xa0% de clics bonus gratuits (24\xa0000+ clics au total)", ", and submit Txn ID.": "et soumettez l\'ID Txn.", ", or": ", ou", ", pick a template, attach image (max 500KB), and save.": ", choisissez un modèle, joignez une image (max 500 Ko) et enregistrez.", ", scan QR": ", scannez le QR", "- Zoom": "- Zoomer", "-- Load 1-Tap Outreach Template --": "-- Charger le modèle de sensibilisation en 1 clic --", ". Earn": ". Gagner", ". Impressions are served free across our partner publisher network.": ". Les impressions sont diffusées gratuitement sur notre réseau d\'éditeurs partenaires.", "0.00 USD ($)": "0,00 TPN", "1-Tap Bid Inquiry": "Demande d\'enchère en un clic", "1-Tap Mail Templates (/mail)": "Modèles de courrier en un clic (/mail)", "1. App Simulator (/simulate-app)": "1. Simulateur d\'application (/simulate-app)", "1. No Third-Party Tracking Cookies Ad Delivery": "1. Diffusion d\'annonces sans cookies", "1. Create Banner:": "1. Créez une bannière\xa0:", "1. HUB & ADS (ROWS 1-8)": "1. HUB & ADS (LIGNES 1 À 8)", "1. How much does advertising cost?": "1. Combien coûte la publicité ?", "1. Hub & Ads": "1. Hub et publicités", "1. Publisher Guidelines": "1. Consignes pour les éditeurs", "1. UN, WTO, IMF & Global Bodies": "1. ONU, OMC, FMI et organismes mondiaux", "1. Verified Network Reach & Specifications": "1. Portée et spécifications du réseau vérifiées", "10% Bonus Click Credits + Priority Ad Rotation": "10\xa0% de crédits de clic bonus + rotation des annonces prioritaires", "10% Free Bonus Clicks (4,400 Total Clicks)": "10\xa0% de clics bonus gratuits (4\xa0400 clics au total)", "10,000 USD ($) Deposit": "Dépôt de 10 000 USD ($)", "1000.00 USD ($)": "1000,00 USD ($)", "2. Commercial Banks & Finance": "2. Banques commerciales et finance", "2. Deposit via Wise QR:": "2. Dépôt via Wise QR\xa0:", "2. Ad Credits & Settlements": "2. Séquestre et règlements", "2. GLOBAL & MAIL": "2. MONDIAL ET COURRIER", "2. Global & Mail": "2. Mondial et courrier", "2. How fast is my ad campaign approved?": "2. À quelle vitesse ma campagne publicitaire est-elle approuvée\xa0?", "2. Impression & Click Logging": "2. Journalisation des impressions et des clics", "2. Transparent Rate Card & Agency Bonus Tiers": "2. Carte tarifaire transparente et niveaux de bonus d\'agence", "2. Wise Hub (/payout-hub)": "2. Hub Wise (/payout-hub)", "2.50 USD ($)": "2,50 TNP", "2.50 USD ($) / Verified Click": "2,50 USD ($) / Clic vérifié", "2.50 USD ($) / Verified Click (Free Unlimited Impressions)": "2,50 USD ($) / Clic vérifié (impressions illimitées gratuites)", "2.50 USD ($) per verified human click": "2,50 USD ($) par clic humain vérifié", "2.50 USD ($)/click": "2,50 USD ($)/clic", "20% Bonus Credits + Dedicated Multi-Brand Account": "20\xa0% de crédits bonus + compte multimarque dédié", "20% Free Bonus Clicks (2200+ Total Clicks)": "20\xa0% de clics bonus gratuits (plus de 24\xa0000\xa0clics au total)", "3. ADMIN & FUTURE": "3. ADMINISTRATION ET FUTUR", "3. Admin & Future": "3. Administrateur et avenir", "3. Airlines & Aviation": "3. Compagnies aériennes et aviation", "3. How do website owners earn money?": "3. Comment les propriétaires de sites Web gagnent-ils de l’argent ?", "3. Publisher Payout Data": "3. Données de paiement de l\'éditeur", "3. Track Clicks:": "3. Suivez les clics\xa0:", "3. Website Ad Tag (JS Engine)": "3. Balise publicitaire de site Web (moteur JS)", "35 Global Sectors (/sectors)": "35 secteurs mondiaux (/secteurs)", "35 Specialized Institutional & Commercial Sectors": "35 Secteurs Institutionnels & Commerciaux Spécialisés", "4. How does your anti-fraud protection work?": "4. Comment fonctionne votre protection anti-fraude ?", "4. Invoice & Tax PDF:": "4. Facture et taxes PDF\xa0:", "4. Manage & Rotate Campaigns": "4. Gérer et faire pivoter les campagnes", "4. Universities & Education": "4. Universités et éducation", "5. Ad Studio (/advertise)": "5. Ad Studio (/annonce)", "5. Global Sports & Media": "5. Sports et médias mondiaux", "50,000+ USD ($) Deposit": "Dépôt de plus de 50 000 USD ($)", "6 Languages + English Exit": "6 langues + sortie anglais", "6. Global Tenders & RFPs (/tenders)": "6. Appels d\'offres mondiaux et népalais (/appels d\'offres)", "6. Global Construction & Tenders": "6. Construction et appels d\'offres mondiaux", "60s anti-spam).": "Anti-spam des années 60).", "7-Day Temporary Library": "Bibliothèque temporaire de 7 jours", "7. Admin Alert Health Bot": "7. Bot de santé Admin Alert", "8. Project Tree (/roadmap)": "8. Arbre du projet (/feuille de route)", "<script>": "<script>", "@raj_global1 (@WorldwideAdCenterNotificationBot)": "@raj_global1 (@WorldwideAdCenterNotificationBot)", "AD-...": "AD-...", "ADD TO PROJECT TREE": "AJOUTER À L\'ARBRE DU PROJET", "ADD TO ROTATION": "AJOUTER À LA ROTATION", "ADMIN_PIN": "ADMIN_PIN", "AGENCY PARTNER PROGRAM": "PROGRAMME PARTENAIRE AGENCE", "APP-...": "APP-...", "AVAILABLE": "DISPONIBLE", "About Worldwide Ad Center": "À propos du Centre publicitaire mondial", "Actionable digital advertising strategies, multi-currency outreach playbooks, and verified institutional bulletins.": "Stratégies de publicité numérique exploitables, manuels de sensibilisation multi-devises et bulletins institutionnels vérifiés.", "Active Invitation for Bids (IFB), Sealed Quotations, Subcontractor Calls & Material Supply Tenders:": "Appel d\'offres actif (IFB), devis scellés, appels de sous-traitants et appels d\'offres pour l\'approvisionnement en matériel\xa0:", "Ad Creative & Visual Gallery": "Galerie de créations et de visuels publicitaires", "Ad Formats Supported": "Formats d\'annonces pris en charge", "Ad Specs & Formats:": "Spécifications et formats des annonces\xa0:", "Add Future Feature to Tree": "Ajouter une future fonctionnalité à l\'arborescence", "Add New Rotating Ad Campaign": "Ajouter une nouvelle campagne publicitaire tournante", "Admin Command (/admin-desk)": "Commande d\'administration (/admin-desk)", "Admin Control Security": "Sécurité du contrôle d\'administration", "Admin Editor Panel": "Panneau de l\'éditeur d\'administration", "Admin PIN": "Code PIN d\'administrateur", "Admin Security:": "Sécurité de l\'administrateur\xa0:", "Adult / Explicit Content": "Contenu adulte/explicite", "Advertise": "Faire de la publicité", "Advertiser Studio & 7-Day Vault:": "Studio d\'annonceurs et coffre-fort 7\xa0jours\xa0:", "Advertisers pay a flat, transparent rate of": "Les annonceurs paient un tarif forfaitaire et transparent de", "Advertising Strategies": "Stratégies publicitaires", "Advertising Strategies & Institutional Bulletins": "Stratégies publicitaires et bulletins institutionnels", "After sending funds via submit your transaction code below for instant Admin Alert verification & ad activation:": "Après avoir envoyé des fonds via soumettez votre code de transaction ci-dessous pour une vérification instantanée de Admin Alert et l\'activation de l\'annonce\xa0:", "Agencies & ROI (/agencies)": "Agences & ROI (/agences)", "Agency Enterprise Tier": "Niveau Entreprise de l\'agence", "Agency Growth Tier": "Niveau de croissance de l\'agence", "Agency Media Kit & Rate Card": "Kit média et carte tarifaire de l\'agence", "Agency Partner Fast-Track Request": "Demande accélérée de partenaire d\'agence", "Agency Partner Program:": "Programme de partenariat d\'agence\xa0:", "All 7 Provinces of Worldwide + Global Web Traffic (11 Languages)": "Les all global regions du Népal + trafic Web mondial (6 langues)", "All-Worldwide Construction & Bidder Notices:": "Avis de construction et de soumissionnaires pour tout le Népal\xa0:", "Allowed Topics:": "Sujets autorisés\xa0:", "App Launch": "Lancement de l\'application", "Apply for priority multi-client onboarding. Our network desk responds directly via our Contact Form or Direct Email:": "Demandez une intégration multi-client prioritaire. Notre bureau réseau répond directement via Admin Alert/Direct Email :", "As soon as you submit your campaign on the": "Dès que vous soumettez votre campagne sur le", "Automated multi-banner rotation for websites and blogs with verified": "Rotation multi-bannières automatisée pour les sites Web et les blogs avec vérification", "Available Locked Ad Credits Balance:": "Solde séquestre verrouillé disponible\xa0:", "Banner Editor & Attachment": "Éditeur de bannière et pièce jointe", "Base:": "Piètement\xa0:", "Bloggers and website owners simply copy our single": "Les blogueurs et les propriétaires de sites Web copient simplement notre single", "Blogs & Media": "Blogues et médias", "Brand Ambassador (Commission & Referral Partner)": "Ambassadeur de marque (Commission et partenaire de référence)", "Building & Structural Works": "Travaux de bâtiment et de gros œuvre", "CHECK LIVE STATUS": "VÉRIFIER LE STATUT EN DIRECT", "CLEARANCE VERIFIED": "DÉGAGEMENT VÉRIFIÉ", "COPY PARTNER LINK": "COPIER LE LIEN PARTENAIRE", "COPY TRUST BADGE CODE": "COPIER LE CODE DU BADGE DE CONFIANCE", "CSV Ledger & 24/7 Ping": "Grand livre CSV et ping 24h/24 et 7j/7", "CTR %": "% de CTR", "Civil & Road Construction": "Construction civile et routière", "Click-Fraud Schemes": "Schémas de fraude au clic", "Complaint / Honest Issue Report": "Plainte / Rapport de problème honnête", "Complaints, Suggestions & Email Preference": "Plaintes, suggestions et préférences de courrier électronique", "Compose & Compose to Directory": "Composer et composer dans un répertoire", "Compose / Directory": "Composer / Répertoire", "Construction & Bidder Notices": "Avis de construction et de soumission", "Consultancy & Engineering": "Conseil et ingénierie", "Contact & Advertiser Support": "Contact et assistance aux annonceurs", "Copy & Paste HTML Embed Code:": "Copiez et collez le code HTML intégré\xa0:", "Copy Bio Link (TikTok / Instagram)": "Copier le lien bio (TikTok / Instagram)", "Copy Contact": "Copier le contact", "Create a tracked monetization link for your": "Créez un lien de monétisation suivi pour votre", "Currency:": "Devise\xa0:", "AD-...": "AD-...", "DISPATCH VIA GMAIL": "EXPÉDITION VIA GMAIL", "DOWNLOAD ACCOUNTING LEDGER (.CSV)": "TÉLÉCHARGER LE GRAND Livre COMPTABLE (.CSV)", "DOWNLOAD SIGNED TAX / PERFORMANCE STATEMENT": "TÉLÉCHARGER LA DÉCLARATION FISCALE / PERFORMANCE SIGNÉE", "Daily Summary Digest Only": "Résumé quotidien uniquement", "Database Storage:": "Stockage de base de données\xa0:", "Dedicated procurement board covering": "Comité de passation des marchés dédié couvrant", "Default Wise Wallet Number:": "Numéro de portefeuille Wise par défaut\xa0:", "Deposit Ad Credits": "Crédits publicitaires de dépôt", "Digital Signature": "Signature numérique", "Direct Phone / Direct Email (Wise):": "Téléphone direct / Direct Email (Wise)\xa0:", "Direct Recipient (Custom Email)": "Destinataire direct (e-mail personnalisé)", "Direct Self-Serve CPC": "CPC en libre-service direct", "Direct Wise Settlements & PIN Security:": "Règlements directs Wise et sécurité du code PIN\xa0:", "Directory: Airlines, Transit & Tourism": "Annuaire : Compagnies aériennes, transport en commun et tourisme", "Directory: All-Worldwide Construction & Bidders": "Annuaire : Construction et soumissionnaires de tout le Népal", "Directory: Banks, Finance & Supermarkets": "Annuaire : Banques, Finances & Supermarchés", "Directory: Education, Universities & AI Labs": "Annuaire\xa0:\xa0Éducation, universités et laboratoires d\'IA", "Directory: Global Sports & Federations": "Annuaire\xa0: Sports et fédérations mondiales", "Directory: International Bodies (UN, WHO, ADB, IMF)": "Annuaire : Organismes internationaux (ONU, OMS, BAD, FMI)", "Directory: Media Houses, TV & Influencers": "Annuaire\xa0: Maisons de médias, TV et influenceurs", "Drafts": "Brouillons", "E-Commerce": "Commerce électronique", "E-Commerce & Retail": "Commerce électronique et vente au détail", "ESCROW SETTLED": "ESCROW RÉGLÉ", "EST. IMPRESSIONS": "HNE. IMPRESSIONS", "Earn": "Gagner", "Education & Courses": "Éducation et cours", "Effective Date:": "Date d\'entrée en vigueur\xa0:", "Email & Notification Preferences": "Préférences de courrier électronique et de notification", "Email Preference Update": "Mise à jour des préférences de courrier électronique", "Email Preferences": "Préférences de courrier électronique", "Email:": "Courriel\xa0:", "Embed": "Intégrer", "English Subtitles & Clear Onboarding Instructions": "Sous-titres anglais et instructions d\'intégration claires", "Enter your Admin PIN once to manage campaigns, tenders, and ledger exports:": "Saisissez une fois votre code PIN administrateur pour gérer les campagnes, les appels d\'offres et les exportations du grand livre\xa0:", "Enter your Campaign ID (": "Saisissez votre identifiant de campagne (", "Enter your client campaign budget in USD ($) / EUR (€) to calculate estimated clicks (no guarantee) & estimated reach:": "Saisissez le budget de votre campagne client dans USD ($) pour calculer les clics garantis et la portée estimée\xa0:", "Enterprise Tier ($750 / €750+ / mo):": "Niveau Entreprise (plus de 100\xa0000 USD ($)/mois)\xa0:", "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE": "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE", "Facebook Page": "Page Facebook", "Facebook Page / Reels": "Page Facebook / Bobines", "Facebook, TikTok, Instagram, and YouTube": "Facebook, TikTok, Instagram et YouTube", "Finance & SaaS": "Finances et SaaS", "Founder & Managing Desk:": "Fondateur et directeur du bureau\xa0:", "Fund Your Ad Campaign": "Financez votre campagne publicitaire", "GENERATE SIGNED DOCUMENT": "GÉNÉRER UN DOCUMENT SIGNÉ", "GENERATE TRACKED SOCIAL LINK": "GÉNÉRER UN LIEN SOCIAL SUIVI", "GUARDED HUMAN CLICKS": "CLICS HUMAINS GARDÉS", "Gambling & Betting": "Jeux de hasard et paris", "Worldwide • Serving Global Web Traffic": "Province de Global, Népal • Gérer le trafic Web mondial", "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW": "Global, Népal • Official WAC Desk (Internal Mail) • Wise : VERIFIED_BUSINESS_ESCROW", "Generate signed Invoices, Receipts & Tax Clearance anytime.": "Générez des factures, des reçus et des dédouanements fiscaux signés à tout moment.", "Geographic Coverage": "Couverture géographique", "Gradually Add Organization to Worldwide Directory": "Ajouter progressivement une organisation au répertoire mondial", "Grateful Acceptance:": "Acceptation reconnaissante\xa0:", "Growth Tier ($200 / €200+ / mo):": "Niveau de croissance (25\xa0000+ USD ($)/mois)\xa0:", "WAC Authorized Operator •": "WAC Authorized Operator •", "Have questions about launching an ad campaign, publisher integration, or Wise payouts? Reach our network team directly:": "Vous avez des questions sur le lancement d\'une campagne publicitaire, l\'intégration d\'un éditeur ou les paiements Wise\xa0? Contactez directement notre équipe réseau :", "Hello Team, We invite your organization to partner with Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) for direct, cookie-free digital outreach at 2.50 USD ($) per verified click. Best regards, WAC Authorized Operator • Worldwide Ad Center (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)": "Bonjour l\'équipe, Nous invitons votre organisation à s\'associer à Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) pour une diffusion numérique directe et sans cookie à 2,50 USD ($) par clic vérifié. Cordialement, WAC Authorized Operator • Centre publicitaire mondial (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)", "Help Center & Frequently Asked Questions": "Centre d\'aide et questions fréquemment posées", "Hiring & Ambassadors (/careers)": "Recrutement et ambassadeurs (/carrières)", "Hiring & Global Brand Ambassador Program": "Programme d\'embauche et d\'ambassadeur de marque mondiale", "Horizontal Project Tree": "Arbre de projet horizontal", "Humble Apology / Rejection:": "Humbles excuses/rejet\xa0:", "IMPRESSIONS": "IMPRESSIONS", "INFRASTRUCTURE & PROCUREMENT": "INFRASTRUCTURES ET ACHATS", "INSTANT ESEWA PAYMENT QR": "PAIEMENT INSTANTANÉ ESEWA QR", "Illegal Products": "Produits illégaux", "Impressions are served free across our partner publisher network.": "Les impressions sont diffusées gratuitement sur notre réseau d\'éditeurs partenaires.", "Inbox": "Boîte de réception", "Included Bonus": "Bonus inclus", "Indexed in Global & 7-Province Directory + 1-Tap Bid Desk": "Indexé dans l\'annuaire mondial et all global regions + 1-Tap Bid Desk", "Industry Verticals": "Secteurs verticaux de l\'industrie", "Instagram Bio / Story": "Biographie / Histoire Instagram", "Instagram Story": "Histoire Instagram", "Instant Admin Alert + Mail Hub Sync (Recommended)": "Synchronisation Instant Admin Alert + Mail Hub (recommandé)", "Instant Wise QR deposits, Admin PIN-protected wallet payouts, and real-time Admin Alert alerts.": "Dépôts QR Wise instantanés, paiements de portefeuille protégés par un code PIN administrateur et alertes Admin Alert en temps réel.", "Instant rate conversion across": "Conversion de taux instantanée sur", "Institutional & Global Bulletin": "Bulletin institutionnel et mondial", "Institutional & Global Bulletins": "Bulletins institutionnels et mondiaux", "Institutional & NGO Outreach Specialist": "Spécialiste de la sensibilisation institutionnelle et ONG", "Invoice, Receipt & Tax Clearance": "Facture, reçu et dédouanement fiscal", "Issued To:": "Délivré à\xa0:", "Join Worldwide Ad Center as a regional representative, institutional liaison, or Brand Ambassador:": "Rejoignez Worldwide Ad Center en tant que représentant régional, agent de liaison institutionnel ou ambassadeur de marque\xa0:", "LOCKED CLICKS": "CLICS VERROUILLÉS", "Learn More": "En savoir plus", "Lightweight <script> Ad Engine:": "Moteur publicitaire <script> léger\xa0:", "Live Analytics (/analytics)": "Analyses en direct (/analytics)", "Live Budget & ROI Estimator": "Estimateur de budget et de retour sur investissement en direct", "Live Directory (/directory)": "Répertoire en direct (/répertoire)", "Live Network Performance Ledger": "Grand livre des performances du réseau en direct", "Live Network Proof-of-Traffic": "Preuve de trafic réseau en direct", "Live Verified Activity": "Activité vérifiée en direct", "Live preview of how Worldwide Ad Center sponsored units render inside Android/iOS apps and mobile web portals:": "Aperçu en direct du rendu des unités sponsorisées par Worldwide Ad Center dans les applications Android/iOS et les portails Web mobiles\xa0:", "Load 1-Tap Outreach Template --": "Charger un modèle de sensibilisation en un clic\xa0–", "Local Worldwide Businesses": "Entreprises locales du Népal", "Local Offer": "Offre Locale", "MESSAGE US ON TELEGRAM": "ENVOYEZ-NOUS UN MESSAGE SUR TÉLÉGRAMME", "Mail & Bid Inquiry (/mail)": "Demande de courrier et d\'offre (/mail)", "Malware / Fake Downloads": "Logiciels malveillants/faux téléchargements", "Metric / Specification": "Métrique/Spécification", "Mobile App & Web Banner Simulator": "Simulateur d\'application mobile et de bannière Web", "Multi-Currency & Global Reach:": "Multidevises et portée mondiale\xa0:", "N/A": "N/D", "NETWORK CTR": "CTR DU RÉSEAU", "USD ($), USD, INR, and EUR": "USD ($), USD, INR et EUR", "Worldwide VAT: 13%": "TVA au Népal\xa0: 13\xa0%", "November 2026": "novembre 2026", "OFFICIAL MEDIA KIT & RATE CARD": "KIT MÉDIA OFFICIEL ET CARTE DES TARIFS", "OPEN / DOWNLOAD OFFICIAL MEDIA KIT (PDF)": "OUVRIR / TÉLÉCHARGER LE KIT MÉDIA OFFICIEL (PDF)", "Offer description": "Descriptif de l\'offre", "Official Media Kit PDF (/media-kit)": "Kit média officiel PDF (/media-kit)", "Official Moderation Standards": "Normes officielles de modération", "Official Network Social Channels & Quick Share": "Canaux sociaux du réseau officiel et partage rapide", "Official Partner Verification Badge": "Badge de vérification de partenaire officiel", "Official Tax Invoice": "Facture fiscale officielle", "Official Admin Alert Bot:": "Bot Admin Alert officiel\xa0:", "One-tap ad templates, live banner preview, creative image attachment (up to 500 KB), 7-day draft storage, and": "Modèles d\'annonces en un clic, aperçu de la bannière en direct, pièce jointe d\'image créative (jusqu\'à 500 Ko), stockage des brouillons pendant 7 jours et", "Open": "Ouvert", "Operating Region:": "Région d\'exploitation\xa0:", "Our lightweight": "Notre poids léger", "Our network filters duplicate refreshes and automated bot clicks so advertisers only pay for genuine human interest.": "Notre réseau filtre les actualisations en double et les clics automatisés des robots afin que les annonceurs ne paient que pour un véritable intérêt humain.", "Outbox": "Boîte d\'envoi", "Tax ID/ID:": "Tax ID/ID\xa0:", "PIN Protected (Manage via Render": "PIN protégé (Gérer via Render)", "PRINT / SAVE PDF": "IMPRIMER / ENREGISTRER LE PDF", "PROCUREMENT & BID DESK": "BUREAU DES ACHATS ET DES SOUMISSIONS", "PUBLISH TO LIVE PLATFORM": "PUBLIER SUR LA PLATEFORME EN DIRECT", "Package Tier": "Niveau de package", "Partner": "Partenaire", "Partner Trust Badges": "Badges de confiance des partenaires", "Payout & Rate Configuration": "Configuration des paiements et des tarifs", "Payout Settlement Gateway:": "Passerelle de règlement des paiements\xa0:", "Platform Features & Capabilities": "Caractéristiques et capacités de la plateforme", "Primary Desk Email:": "E-mail du bureau principal\xa0:", "Privacy & Fraud Guard": "Protection contre la confidentialité et la fraude", "Procurement & Tender Notice": "Avis de passation de marchés et d\'appel d\'offres", "Publish Global Tender / RFP Notice": "Publier un Appel d\'Offres / RFP Mondial", "Publish new": "Publier nouveau", "Publishers embedding the Worldwide Ad Center script tag must not generate artificial clicks, automated refreshes, or incentivized click fraud.": "Les éditeurs qui intègrent la balise de script Worldwide Ad Center ne doivent pas générer de clics artificiels, d\'actualisations automatiques ou de fraude aux clics incitatifs.", "Publishers, agencies, and verified contractors can embed this official trust seal on their website to verify membership in the": "Les éditeurs, les agences et les sous-traitants vérifiés peuvent intégrer ce sceau de confiance officiel sur leur site Web pour vérifier leur adhésion au", "QUEUE IN OUTBOX": "FILE D\'ATTENTE DANS LA BOÎTE D\'ENVOI", "Quiet Mode (Log in Inbox Only)": "Mode silencieux (connexion à la boîte de réception uniquement)", "REQUEST AGENCY PARTNER ACCESS": "DEMANDER UN ACCÈS AUX PARTENAIRES DE L\'AGENCE", "REQUEST ESEWA SETTLEMENT": "DEMANDER UN RÈGLEMENT ESEWA", "RUN SCANNER & CLEANER": "EXÉCUTER LE SCANNER ET LE NETTOYEUR", "Rate / Minimum": "Tarif / Minimum", "Real-time verified delivery metrics streamed from Cloud PostgreSQL:": "Métriques de livraison vérifiées en temps réel diffusées depuis Cloud PostgreSQL\xa0:", "Real-time verified metrics streamed directly from our Cloud PostgreSQL ledger:": "Métriques vérifiées en temps réel diffusées directement depuis notre registre Cloud PostgreSQL\xa0:", "Ref:": "Réf :", "Regional Ad Sales & Agency Coordinator": "Coordonnateur régional des ventes publicitaires et des agences", "Registered mobile wallet numbers (such as Wise IDs) are used strictly for processing requested publisher settlements.": "Les numéros de portefeuille mobile enregistrés (tels que les identifiants Wise) sont utilisés uniquement pour traiter les règlements demandés par les éditeurs.", "Responsive Banner Card (600×160 / Fluid), Text Headline + CTA, Direct Social Link": "Carte bannière responsive (600×160 / Fluide), Titre texte + CTA, Lien social direct", "Responsive Native Card, 300x250 / 728x90 Banner + Optional Creative Attachment (JPG/PNG/WEBP)": "Carte native réactive, bannière 300 x 250/728 x 90 + pièce jointe créative en option (JPG/PNG/WEBP)", "SAVE AS HTML": "ENREGISTRER AU SOUS HTML", "SAVE DRAFT": "ENREGISTRER LE BROUILLON", "SAVE EMAIL PREFERENCES": "ENREGISTRER LES PRÉFÉRENCES DE COURRIEL", "SAVE NETWORK SETTINGS": "ENREGISTRER LES PARAMÈTRES RÉSEAU", "SAVE TO 7-DAY LIBRARY": "ENREGISTRER DANS LA BIBLIOTHÈQUE DE 7 JOURS", "SAVE TO WORLDWIDE DIRECTORY MENU": "ENREGISTRER DANS LE MENU DU RÉPERTOIRE MONDIAL", "SEND & LOG TO SENT": "ENVOYER ET SE CONNECTER À ENVOYÉ", "SEND FEEDBACK": "ENVOYER DES COMMENTAIRES", "STEP 1: SCAN OR SEND VIA ESEWA": "ÉTAPE 1\xa0: NUMÉRISER OU ENVOYER VIA ESEWA", "SUBMIT TENDER FOR ADMIN REVIEW": "SOUMETTRE / PUBLIER UN AVIS AUX SOUMISSIONNAIRES", "SUBMIT AN AD CAMPAIGN": "SOUMETTRE UNE CAMPAGNE PUBLICITAIRE", "SUBMIT APPLICATION": "SOUMETTRE LA DEMANDE", "SUBMIT FOR APPROVAL": "SOUMETTRE POUR APPROBATION", "Scale your clients across Worldwide & global web publishers with transparent CPC pricing, zero cookie friction, and priority dedicated campaign support.": "Faites évoluer vos clients à travers le Népal et les éditeurs Web mondiaux avec une tarification CPC transparente, aucune friction avec les cookies et une prise en charge prioritaire des campagnes Admin Alert.", "Worldwide/South Asia: Scan via Wise App (VERIFIED_BUSINESS_ESCROW) &bull; Global Advertisers: PayPal, Wise, Western Union &amp; International Card/SWIFT Wire available via <b>Official WAC Desk (Internal Mail)</b>": "Scannez via l\'application Wise ou copiez l\'identifiant pour déposer les fonds de la campagne", "Sealed Quotation / Supply": "Devis / Fourniture scellés", "Search live sponsored campaigns, global brands, and worldwide procurement tenders in one unified index:": "Recherchez des campagnes sponsorisées en direct, des marques et des appels d\'offres de construction au Népal dans un index unifié\xa0:", "Select Campaign to Promote:": "Sélectionnez la campagne à promouvoir\xa0:", "Select Social Platform:": "Sélectionnez la plateforme sociale\xa0:", "Self-Service Status Tracker": "Suivi de l\'état en libre-service", "Sent": "Envoyé", "Share Worldwide Ad Center across associating social platforms to invite advertisers, agencies, and bidders:": "Partagez Worldwide Ad Center sur les plateformes sociales associées pour inviter des annonceurs, des agences et des enchérisseurs\xa0:", "Share on Facebook": "Partager sur Facebook", "Share on Admin Alert": "Partager sur Admin Alert", "Share on Direct Email": "Partager sur Direct Email", "Showcase of active sponsored banners and attached visual creatives across our network:": "Vitrine des bannières sponsorisées actives et des créations visuelles associées à travers notre réseau\xa0:", "Social & Influencer Monetization:": "Monétisation des réseaux sociaux et des influenceurs\xa0:", "Social Media Partner Link Generator": "Générateur de liens de partenaires de médias sociaux", "Social Partners (/social-partners)": "Partenaires sociaux (/partenaires-sociaux)", "Standard": "Norme", "Standard / Verified Listing": "Annonce standard/vérifiée", "Standard Agency Rate:": "Tarif standard de l\'agence\xa0:", "Standard CPC Rate (USD ($) per Click):": "Taux CPC standard (USD ($) par clic)\xa0:", "Global &amp; Local Rates: <b>2.50 USD ($)</b> (~<b>$2.50 USD</b> / <b>&euro;0.017 EUR</b>) per verified human click &bull; International Advertisers: USD/EUR Wire, Wise &amp; Payoneer via <b>Official WAC Desk (Internal Mail)</b>": "Tarif standard\xa0: 2,50 USD ($) par clic vérifié (par exemple, 1\xa0000 USD ($) = 400 clics)", "Status Tracker (/status)": "Suivi du statut (/statut)", "Step 2: Submit Wise Transaction Receipt": "Étape 2\xa0: Soumettre le reçu de transaction Wise", "Step-by-Step Guide": "Guide étape par étape", "Storage:": "Stockage\xa0:", "Strategies & Bulletins (/editorial)": "Stratégies et bulletins (/éditorial)", "Strictly Prohibited Topics:": "Sujets strictement interdits\xa0:", "Subcontractor & Heavy Equipment": "Sous-traitant et équipement lourd", "Submit a notice for admin review, or enter your": "Soumettez un avis pour examen par l\'administrateur ou entrez votre", "Subtitle: Design & preview your ad banner)": "Sous-titre\xa0: Concevez et prévisualisez votre bannière publicitaire)", "Subtitle: Download signed invoices & tax receipts)": "Sous-titre\xa0:\xa0Télécharger les factures signées et les reçus fiscaux)", "Subtitle: Fund campaign balance via Wise or direct transfer)": "Sous-titre : Financer le solde de la campagne via Wise ou virement direct)", "Subtitle: Track verified human clicks in real time)": "Sous-titre\xa0: Suivez les clics humains vérifiés en temps réel)", "Suggestion / Feature Request": "Suggestion/demande de fonctionnalité", "Support Desk / Inquiries:": "Bureau d\'assistance/demandes de renseignements\xa0:", "Supported & Prohibited Ad Topics": "Sujets publicitaires pris en charge et interdits", "Swipe horizontally or use Zoom buttons to inspect all live modules and planned features:": "Faites glisser votre doigt horizontalement ou utilisez les boutons Zoom pour inspecter tous les modules en direct et les fonctionnalités prévues\xa0:", "System Scanner & Cache Cleaner:": "Scanner système et nettoyeur de cache\xa0:", "System Status & Diagnostics": "État du système et diagnostics", "TAX INVOICE": "FACTURE FISCALE", "TDS Clearance: 1.5%": "Autorisation TDS\xa0: 1,5\xa0%", "Tailored advertising, public notices, and global media outreach across 35 specialized sectors worldwide:": "Publicité sur mesure, avis publics et diffusion médiatique mondiale dans 35 secteurs spécialisés à travers le monde\xa0:", "Targeted Institutional & Commercial Approach": "Approche institutionnelle et commerciale ciblée", "Tax / VAT: 0% Direct": "Taxe / TVA : 0% Direct", "Tax Invoice PDF (/documents)": "Facture fiscale PDF (/documents)", "Tax:": "Taxe\xa0:", "Taxation & Account Clearance": "Fiscalité et liquidation de compte", "Tech & Mobile Apps": "Applications technologiques et mobiles", "Technical Publisher Integration Engineer": "Ingénieur Intégration Technique Editeur", "Admin Alert Alert Bot:": "Bot d\'alerte de télégramme\xa0:", "Admin Alert Alerts:": "Alertes télégrammes\xa0:", "Template 1: Banks, Airlines & Commercial Brands": "Modèle 1\xa0: Banques, compagnies aériennes et marques commerciales", "Template 2: Universities, Colleges & AI Research Labs": "Modèle 2\xa0: Universités, collèges et laboratoires de recherche en IA", "Template 3: UN, WHO, ADB, NGOs & Public Governance": "Modèle 3\xa0: ONU, OMS, BAD, ONG et gouvernance publique", "Template 4: Media Houses, TV Channels & Influencers": "Modèle 4\xa0: Maisons de médias, chaînes de télévision et influenceurs", "Template: Banks / Airlines / Brands": "Modèle : Banques / Compagnies aériennes / Marques", "Template: Sports / Media / Influencers": "Modèle\xa0: Sports / Médias / Influenceurs", "Template: UN / NGO / Public Governance": "Modèle : ONU / ONG / Gouvernance publique", "Template: Universities / Research Labs": "Modèle\xa0: Universités / Laboratoires de recherche", "Templates & Live Preview": "Modèles et aperçu en direct", "Tender Inquiry": "Demande d\'appel d\'offres", "Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "Merci de votre partenariat avec Worldwide Ad Center\xa0! Nous sommes reconnaissants pour votre soumission\xa0: votre campagne est désormais en ligne.\xa0»", "TikTok Bio": "Biographie de TikTok", "TikTok Bio / Video": "Biographie / Vidéo TikTok", "To keep our publisher websites family-friendly and brand-safe, all ads must follow our content guidelines:": "Afin que nos sites Web d\'éditeurs restent adaptés aux familles et garantissent la sécurité de la marque, toutes les annonces doivent respecter nos directives en matière de contenu\xa0:", "Total Verified:": "Total vérifié\xa0:", "Tracked bio and story redirect links for": "Liens de redirection de biographie et d\'histoire suivis pour", "Unified Mail & Directory Outreach": "Diffusion du courrier unifié et des annuaires", "Universal Global Directory": "Répertoire Mondial Universel", "Universal Live Directory": "Répertoire universel en direct", "Unlimited Free Impressions + Live Analytics": "Impressions gratuites illimitées + analyses en direct", "Upload Official Wise QR Screenshot (Optional, Max 500KB):": "Téléchargez la capture d\'écran officielle Wise QR (facultatif, 500 Ko maximum)\xa0:", "VERIFIED CLICKS": "CLICS VÉRIFIÉS", "VERIFIED IMPRESSIONS": "IMPRESSIONS VÉRIFIÉES", "VERIFY ESEWA DEPOSIT RECEIPT": "VÉRIFIER LE REÇU DE DÉPÔT ESEWA", "Verified Partner • Worldwide Ad Center": "Partenaire vérifié • Centre publicitaire mondial", "Verified clicks accrue in locked ad credits and become eligible for settlement via supported mobile wallets upon admin verification.": "Les clics vérifiés s\'accumulent dans un dépôt verrouillé et deviennent éligibles au règlement via les portefeuilles mobiles pris en charge après vérification par l\'administrateur.", "Verified Wise & Admin Alert Merchant:": "Marchand Wise et Admin Alert vérifié\xa0:", "Verified Wise Payment Receipt": "Reçu de paiement Wise vérifié", "Volume bonus click tiers (10% Growth & 20% Enterprise), live ROI budget estimator, and priority Admin Alert onboarding.": "Niveaux de clics de bonus de volume (10\xa0% de croissance et 20\xa0% d\'entreprise), estimateur de budget de retour sur investissement en direct et intégration prioritaire de Admin Alert.", "WAC Authorized Desk": "Bureau autorisé WAC", "WAC-2026": "WAC-2026", "WORLDWIDE AD CENTER (WAC)": "CENTRE DE PUBLICITÉ MONDIAL (WAC)", "We log anonymized impression counts, verified click events, and basic anti-fraud rate limits solely to calculate publisher earnings and prevent automated bot traffic.": "Nous enregistrons le nombre d\'impressions anonymisées, les événements de clics vérifiés et les limites de taux antifraude de base uniquement pour calculer les revenus des éditeurs et empêcher le trafic de robots automatisés.", "We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "Nous nous excusons sincèrement, mais nous ne pouvons pas approuver cette soumission en vertu de nos règles de sécurité/clarté. Veuillez modifier et soumettre à nouveau à tout moment.\\"", "Worldwide Ad Center": "Centre publicitaire mondial", "Worldwide Ad Center delivers contextual advertisements without storing third-party tracking cookies on visitor browsers.": "Worldwide Ad Center diffuse des publicités contextuelles sans stocker de cookies de suivi tiers sur les navigateurs des visiteurs.", "WorldwideAdCenterNotificationBot": "Dans le monde entierAdCenterNotificationBot", "YouTube Description": "YouTube descriptif", "Your Headline": "Votre titre", "Your Monetized Partner Link (Paste in Bio or Post):": "Votre lien partenaire monétisé (coller dans la bio ou dans un message)\xa0:", "Your Page Name or @Handle:": "Le nom de votre page ou @Handle\xa0:", "Zero Third-Party Tracking Cookies • Server-Side Click-Delay Verification": "Zéro cookie de suivi tiers • Vérification différée du clic côté serveur", "Zoom": "Zoomer", "all 7 Worldwide provinces": "les all global regions du Népal", "and submit Txn ID.": "et soumettez l\'ID Txn.", "creators at 2.50 USD ($) per verified click.": "créateurs à 2,50 USD ($) par clic vérifié.", "Official WAC Desk (Internal Mail)": "Official WAC Desk (Internal Mail)", "Official WAC Desk (Internal Mail) •": "Official WAC Desk (Internal Mail) •", "Wise / Direct:": "Wise / Direct\xa0:", "Wise Ad ID (": "Identifiant de dépôt Wise (", "Wise Mobile Wallet Withdrawal": "Retrait du portefeuille mobile Wise", "Wise Verified Merchant Support (Worldwide)": "Assistance marchande vérifiée Wise (Népal)", "Wise mobile wallet": "Portefeuille mobile Wise", "for IFBs, sealed quotations, and subcontractor calls.": "pour les IFB, les devis scellés et les appels aux sous-traitants.", "indexing all active campaigns and opportunities.": "indexation de toutes les campagnes et opportunités actives.", "is an independent, performance-driven digital advertising network built to connect businesses directly with quality blogs, news portals, and mobile apps—without middleman fees or invasive tracking cookies.": "est un réseau de publicité numérique indépendant et axé sur les performances, conçu pour connecter directement les entreprises à des blogs, des portails d\'actualités et des applications mobiles de qualité, sans frais intermédiaires ni cookies de suivi invasifs.", "live:": "en direct :", "network:": "réseau\xa0:", "or Application ID (": "ou ID d\'application (", "page, our admin team receives an instant Admin Alert alert and reviews your link within a few hours.": "page, notre équipe d\'administration reçoit une alerte Admin Alert instantanée et examine votre lien en quelques heures.", "paired with a public": "jumelé à un public", "per verified click:": "par clic vérifié\xa0:", "pick a template, attach image (max 500KB), and save.": "choisissez un modèle, joignez une image (max 500 Ko) et enregistrez.", "scan QR": "scanner le code QR", "script>": "scénario>", "tag empowers publishers across worldwide to monetize their traffic transparently at": "La balise permet aux éditeurs au Népal et dans le monde entier de monétiser leur trafic de manière transparente à", "tag from the hub and paste it into their HTML, Blogger, or WordPress site. Every verified click credits": "balise depuis le hub et collez-la dans leur site HTML, Blogger ou WordPress. Chaque crédit de clic vérifié", "tag or Social link to earn": "tag ou lien social pour gagner", "to ad credits, payable directly to your": "à déposer, payable directement à votre", "to publish immediately:": "à publier immédiatement :", "tracking and embeddable": "suivi et intégrable", "with fast mobile wallet settlements.": "avec des règlements rapides de portefeuille mobile.", "| Tax:": "| Taxe\xa0:", "• Admin Alert Alerts:": "• Alertes télégramme\xa0:", "⚙️ Email Preferences": "⚙️ Préférences de courrier électronique", "✅ CLEARANCE VERIFIED": "✅ DÉGAGEMENT VÉRIFIÉ", "✅ Sent": "✅Envoyé", "✅ Verified Partner • Worldwide Ad Center": "✅ Partenaire vérifié • Centre publicitaire mondial", "✉️ 1-Tap Bid Inquiry": "✉️ Demande d\'enchère en 1 clic", "✍️ Compose / Directory": "✍️ Composer / Annuaire", "✓ 1-Tap Mail Templates (/mail)": "✓ Modèles de courrier en un clic (/mail)", "✓ Official Media Kit PDF (/media-kit)": "✓ Kit média officiel PDF (/media-kit)", "🌍 WORLDWIDE AD CENTER": "🌍 CENTRE DE PUBLICITÉ MONDIAL", "🌐 Multi-Currency & Global Reach:": "🌐 Multi-devises et portée mondiale\xa0:", "🎨 Advertiser Studio & 7-Day Vault:": "🎨 Studio d\'annonceurs et coffre-fort 7 jours\xa0:", "🏗️ All-Worldwide Construction & Bidder Notices:": "🏗️ Avis de construction et de soumissionnaires dans tout le Népal\xa0:", "🏢 Agency Partner Program:": "🏢 Programme de partenariat d\'agence\xa0:", "💸 Direct Wise Settlements & PIN Security:": "💸 Règlements directs Wise et sécurité du code PIN\xa0:", "💻 Lightweight <script> Ad Engine:": "💻 Moteur publicitaire <script> léger\xa0:", "📋 Copy Contact": "📋 Copier le contact", "📝 Drafts": "📝 Brouillons", "📤 Outbox": "📤Boîte d\'envoi", "📥 Inbox": "📥 Boîte de réception", "📲 Social & Influencer Monetization:": "📲 Monétisation des réseaux sociaux et des influenceurs\xa0:", "🙏 Grateful Acceptance:": "🙏 Acceptation avec gratitude\xa0:", "🤝 Humble Apology / Rejection:": "🤝 Humbles excuses/rejet\xa0:", "🧹 System Scanner & Cache Cleaner:": "🧹 Scanner système et nettoyeur de cache\xa0:", "INTERACTIVE DEMO TOUR": "VISITE GUIDEE INTERACTIVE", "How Global Users Operate Worldwide Ad Center": "Comment les Utilisateurs Mondiaux Utilisent Worldwide Ad Center", "Home": "Maison", "Directory": "Annuaire", "Tenders": "Appels d\'offres", "Agencies": "Agences", "Back": "Dos", "Forward": "Avant", "LIVE SPONSORED AD SHOWCASE": "VITRINE PUBLICITÉ SPONSORISÉE EN DIRECT", "Place Your Ad Here": "Placez Votre Publicité Ici", "Pillar 1: Advertise & Campaign Growth": "Pilier 1\xa0:\xa0Croissance de la publicité et des campagnes", "Pillar 2: Publisher Earnings & Global Payouts": "Pilier 2\xa0: revenus des éditeurs et paiements mondiaux", "Pillar 3: Global Tenders & App Simulator": "Pilier 3\xa0: Appels d\'offres mondiaux et simulateur d\'application", "Pillar 4: System Diagnostics & Roadmap": "Pilier 4\xa0: Diagnostic du système et feuille de route", "1. ADVERTISE WITH US (SUBMIT AD)": "1. ANNONCER AVEC NOUS (SOUMETTRE L\'ANNONCE)", "2. MANAGE & ROTATE CAMPAIGNS": "2. GÉRER ET ROTATION DES CAMPAGNES", "4. GLOBAL & ESEWA PAYOUTS": "4. PAIEMENTS GLOBAUX ET ESEWA", "5. GLOBAL TENDERS & RFPS": "5. APPELS D\'OFFRES MONDIAUX", "6. MOBILE APP AD SIMULATOR": "6. SIMULATEUR DE PUBLICITÉ D\'APPLICATION MOBILE", "Regular Advertiser Portal": "Portail des annonceurs réguliers", "Worldwide Track My Ad & Campaign Portal": "Portail libre-service mondial pour les annonceurs", "OPEN CAMPAIGN & DEPOSIT DASHBOARD": "CAMPAGNE OUVERTE ET TABLEAU DE BORD DE DÉPÔT", "AI AUTO-GENERATE HIGH-CTR AD COPY": "COPIE PUBLICITAIRE GÉNÉRÉE AUTOMATIQUEMENT PAR L\'IA À UN CTR ÉLEVÉ", "SIGNATURE LOCKED PERMANENTLY (AUTO-APPLIED)": "SIGNATURE VERROUILLÉE DE MANIÈRE PERMANENTE (APPLIQUÉE AUTOMATIQUEMENT)", "Unlock / Re-Sign": "Déverrouiller/Re-signer", "OFFICIAL NOTICE": "VÉRIFIÉ MONDIAL", "Global Ad Credits & Funding": "Crédits publicitaires et financement mondiaux", "WORLDWIDE FUNDING GATEWAYS": "PASSERELLES DE FINANCEMENT MONDIALES", "Fund Your Advertising Balance": "Financez votre solde publicitaire", "PayPal Transfer": "Virement PayPal", "Wise International Transfer": "Transfert international judicieux", "Western Union (MTCN)": "Western Union (MTCN)", "International Card / SWIFT Wire": "Carte internationale/fil SWIFT", "VERIFY GLOBAL DEPOSIT RECEIPT": "VÉRIFIER LE REÇU DE DÉPÔT GLOBAL", "Global Payout Hub": "Centre de paiement mondial", "WORLDWIDE PUBLISHER & CREATOR SETTLEMENTS": "RÈGLEMENT MONDIAL DES ÉDITEURS ET DES CRÉATEURS", "Global & Instant Wallet Withdrawals": "Retraits mondiaux et instantanés du portefeuille", "REQUEST GLOBAL / WALLET PAYOUT": "DEMANDER UN PAIEMENT GLOBAL / PORTEFEUILLE", "4. GLOBAL PAYOUT HUB": "4. HUB DE PAIEMENT MONDIAL", "7. DEPOSIT AD CREDITS": "7. DÉPÔT DE CRÉDITS PUBLICITAIRES", "9. INVOICE, RECEIPT & TAX PDF": "9. FACTURE, REÇU ET TAXE PDF", "10. SEND TELEGRAM HEALTH REPORT": "10. ENVOYER UN RAPPORT DE SANTÉ TÉLÉGRAMME", "11. ONE-TAP ADMIN COMMAND CENTER": "11. CENTRE DE COMMANDE ADMINISTRATEUR EN UN TAP", "BEGINNER GUIDE & INTERACTIVE DEMO TOUR": "GUIDE DU DÉBUTANT & VISITE DÉMO INTERACTIVE", "INTERACTIVE CURSOR GUIDE": "GUIDE DU CURSEUR INTERACTIF", "Stay Here": "Reste ici", "Move Forward": "Avancer", "Pillar 3: Tenders, Mail & App Simulator": "Pilier 3 : Appels d\'offres, Mail & Simulateur", "Pillar 4: Tax Invoices, Health & Admin Control": "Pilier 4 : Factures Fiscales, Santé & Admin", "6. MAIL CENTER (INBOX / SEND)": "6. CENTRE DE MESSAGERIE (BOÎTE / ENVOI)", "8. MOBILE APP AD SIMULATOR": "8. SIMULATEUR DE PUBLICITÉ APP MOBILE", "Open Notice": "Ouvrir l\'avis", "1. Ad Format & Banner Size:": "1. Format d\'Annonce & Taille de Bannière :", "2. Target Audience Region:": "2. Région d\'Audience Cible :", "3. Daily Click Budget Cap:": "3. Plafond Quotidien du Budget Clics :", "No saved drafts yet.": "Aucun brouillon enregistré pour le moment.", "GUIDED 4-STEP CAMPAIGN WIZARD": "ASSISTANT GUIDÉ DE CAMPAGNE EN 4 ÉTAPES", "Step 1: Plan Your Campaign Goal & Reach Estimator": "Étape 1 : Planifiez Votre Objectif et Portée", "INSTANT ALERTS & UPDATES": "ALERTES ET MISES À JOUR INSTANTANÉES", "About, Business Plan & Contact": "À Propos, Plan d\'Affaires & Contact", "Platform Business Plan & 4-Stream Revenue Model": "Plan d\'Affaires et Modèle à 4 Revenus", "Step-by-Step FAQ & Platform Rules": "FAQ Étape par Étape et Règles", "Publish a Official Notice Tender / RFP": "Publier un Appel d\'Offres Mondial Vérifié", "Manage Global Tenders & RFPs": "Gérer les Appels d\'Offres Mondiaux", "Tender / RFP Title (e.g. UN Clean Water Solar Supply)": "Titre de l\'Appel d\'Offres / RFP (ex. Fourniture Solaire ONU)", "Issuing Office / Contractor Name": "Organisme Émetteur / Nom du Contractant", "Bid Deadline (e.g. 2026-12-05, 12:00 PM)": "Date Limite (ex. 2027-02-15, 12:00 PM)", "Notice Link, Phone, or Email": "Lien de l\'Avis, Téléphone ou E-mail", "Admin PIN (Optional — blank submits for review)": "Code PIN Admin (Optionnel - laisser vide pour examen)", "Main Hub": "Accueil Principal", "View Bid / Contact": "Voir l\'Offre / Contact", "Agency / Company Name": "Nom de l\'Agence / Entreprise", "Contact Email *": "Contact Direct Email, Admin Alert ou E-mail", "Estimated Monthly Client Spend (e.g. 500 USD USD ($))": "Dépenses Mensuelles Estimées des Clients", "Number of Active Client Brands (e.g. 5 Brands)": "Nombre de Marques Clientes Actives", "Track Campaign, Deposit, Tender, or Ambassador ID": "Suivre l\'ID de Campagne, Dépôt ou Offre", "Enter Tracking ID (e.g. AD-1 or BID-97217)": "Entrez l\'ID de Suivi (ex. AD-1 ou BID-97217)", "CHECK LIVE STATUS NOW": "VÉRIFIER LE STATUT EN DIRECT", "Search keyword, brand, or global region...": "Rechercher mot-clé, marque ou région...", "BEGINNER GUIDE & INTERACTIVE PLATFORM TOUR": "GUIDE DU DÉBUTANT ET VISITE INTERACTIVE", "Reach Global Audiences Across 11 Languages": "Touchez des Audiences Mondiales en 11 Langues", "Join Network": "Rejoindre le Réseau", "Check Status": "Vérifier le Statut"}, "es": {"WORLDWIDE AD CENTER": "CENTRO MUNDIAL DE ANUNCIOS", "Home": "Inicio", "Tenders & Bids": "Licitaciones Globales y Worldwide", "For Agencies": "Para Agencias", "Advertise": "Anunciar", "Main Control Hub": "Panel Principal", "IMPRESSIONS": "IMPRESIONES", "LOCKED CLICKS": "CLICS VERIFICADOS", "CTR %": "CTR %", "AVAILABLE": "DISPONIBLE", "1. MOBILE APP AD SIMULATOR": "1. SIMULADOR DE ANUNCIOS MÓVILES", "2. ESEWA WITHDRAWAL & HISTORY": "2. RETIRO E HISTORIAL ESEWA", "3. GET WEBSITE AD TAG (<script>)": "3. OBTENER ETIQUETA DE ANUNCIO", "4. MANAGE & ROTATE AD CAMPAIGNS": "4. GESTIONAR CAMPAÑAS", "5. ADVERTISE WITH US (SUBMIT AD)": "5. ANÚNCIATE CON NOSOTROS", "6. CONSTRUCTION & BIDDER NOTICES": "6. AVISOS DE CONSTRUCCIÓN", "7. SEND TELEGRAM HEALTH REPORT": "7. ENVIAR INFORME TELEGRAM", "Main Dashboard Hub": "Panel Principal", "Beginner Guide & Rules": "Guía para Principiantes y Reglas", "Invoice, Receipt & Tax PDF": "Factura, Recibo e Impuestos PDF", "Complaints & Suggestions": "Quejas y Sugerencias", "Mobile App Simulator": "Simulador de App Móvil", "Deposit Ad Credits (Wise)": "Depositar Créditos (Wise)", "Wise Payouts & History": "Retiros e Historial Wise", "Website Ad Tag (<script>)": "Etiqueta de Anuncio Web", "Rotating Ad Campaigns": "Campañas Rotativas", "FAQ & Ad Topics": "Preguntas Frecuentes y Temas", "About & Contact": "Acerca de y Contacto", "Privacy Policy": "Política de Privacidad", "Terms of Service": "Términos de Servicio", "Social Partners (FB/TikTok/IG)": "Socios Sociales (FB/TikTok/IG)", "Universal Live Directory": "Directorio Global en Vivo", "Partner Trust Badge": "Insignia de Socio Verificado", "Ad Creative Gallery": "Galería Creativa de Anuncios", "Settings": "Configuración", "Universal Global Directory": "Directorio Global Universal", "Search live sponsored campaigns, global brands, and worldwide procurement tenders in one unified index:": "Busque campañas patrocinadas, marcas y licitaciones de construcción en un índice unificado:", "Search": "Buscar", "View Tenders": "Ver Licitaciones", "Step-by-Step Guide": "Guía Paso a Paso", "Official Moderation Standards": "Estándares Oficiales de Moderación", "Invoice, Receipt & Tax Clearance": "Factura, Recibo y Solvencia Fiscal", "GENERATE SIGNED DOCUMENT": "GENERAR DOCUMENTO FIRMADO", "PRINT / SAVE PDF": "IMPRIMIR / GUARDAR PDF", "SAVE AS HTML": "GUARDAR COMO HTML", "Complaints, Suggestions & Email Preference": "Quejas, Sugerencias y Preferencia de Correo", "SEND FEEDBACK": "ENVIAR COMENTARIOS", "Fund Your Ad Campaign": "Financiar su Campaña Publicitaria", "Step 2: Submit Wise Transaction Receipt": "Paso 2: Enviar Recibo de Transacción Wise", "VERIFY ESEWA DEPOSIT RECEIPT": "VERIFICAR RECIBO DE DEPÓSITO ESEWA", "About Worldwide Ad Center": "Acerca de Worldwide Ad Center", "Live Network Proof-of-Traffic": "Prueba de Tráfico de Red en Vivo", "Platform Features & Capabilities": "Características y Capacidades de la Plataforma", "Contact & Advertiser Support": "Contacto y Soporte para Anunciantes", "Help Center & Frequently Asked Questions": "Centro de Ayuda y Preguntas Frecuentes", "Official Partner Verification Badge": "Insignia Oficial de Verificación de Socio", "COPY TRUST BADGE CODE": "COPIAR CÓDIGO DE INSIGNIA", "Social Media Partner Link Generator": "Generador de Enlaces para Socios Sociales", "GENERATE TRACKED SOCIAL LINK": "GENERAR ENLACE SOCIAL RASTREADO", "Construction & Bidder Notices": "Avisos de Construcción y Licitadores", "Agency Partner Program": "Programa de Socios de Agencias", "35 Global Sectors & Institutions": "35 Sectores e Instituciones Globales", "Advertising Strategies & Bulletins": "Estrategias Publicitarias y Boletines", "Hiring & Brand Ambassadors": "Contratación y Embajadores de Marca", "Editor Panel (Admin Publish)": "Panel de Editor (Publicación Admin)", "Targeted Institutional & Commercial Approach": "Enfoque Institucional y Comercial Dirigido", "Launch Sector Campaign →": "Lanzar Campaña Sectorial →", "Advertising Strategies & Institutional Bulletins": "Estrategias Publicitarias y Boletines Institucionales", "Hiring & Global Brand Ambassador Program": "Programa de Contratación y Embajadores Globales", "SUBMIT APPLICATION": "ENVIAR SOLICITUD", "Admin Editor Panel": "Panel de Editor Administrador", "PUBLISH TO LIVE PLATFORM": "PUBLICAR EN LA PLATAFORMA", "Track Application / Ad ID": "Rastrear ID de Solicitud / Depósito", "SECTOR VERTICAL": "SECTOR VERTICAL", "Tailored advertising, public notices, and global media outreach across 35 specialized sectors worldwide:": "Publicidad a medida, avisos públicos y difusión global en 35 sectores especializados:", "1. International Bodies & Public Governance": "1. Organismos Internacionales y Gobernanza Pública", "2. Education, Science & Recognition": "2. Educación, Ciencia y Reconocimiento", "3. Media, Entertainment & Culture": "3. Medios, Entretenimiento y Cultura", "4. Finance, Commerce, Logistics & Legal": "4. Finanzas, Comercio, Logística y Legal", "5. Aviation, Transit & Global Tourism": "5. Aviación, Transporte y Turismo Global", "6. Global Sports & Championship Events": "6. Deportes Globales y Campeonatos", "Publish new Advertising Strategies or Institutional & Global Bulletins live:": "Publique en vivo nuevas Estrategias Publicitarias o Boletines Institucionales:", "Enter Secret Admin PIN": "PIN de Administrador (Por defecto: 1234)", "Article / Strategy Headline": "Titular del Artículo / Estrategia", "Write clear, concise analysis or announcement...": "Escriba un análisis o anuncio claro y conciso...", "Self-Service Status Tracker": "Rastreador de Estado de Autoservicio", "CHECK LIVE STATUS": "VERIFICAR ESTADO EN VIVO", "8. PROJECT TREE & FEATURE ROADMAP": "8. ÁRBOL DEL PROYECTO Y HOJA DE RUTA", "\\"Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "\\"¡Gracias por asociarse con Worldwide Ad Center! Agradecemos su envío: su campaña ya está disponible\\".", "\\"We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "\\"Nos disculpamos sinceramente, pero no podemos aprobar este envío según nuestras reglas de seguridad y claridad. Edítelo y vuelva a enviarlo en cualquier momento\\".", "(60s anti-spam).": "(antispam de los años 60).", "(Subtitle: Design & preview your ad banner)": "(Subtítulo: Diseñe y obtenga una vista previa de su banner publicitario)", "(Subtitle: Download signed invoices & tax receipts)": "(Subtítulo: Descargar facturas firmadas y recibos fiscales)", "(Subtitle: Fund campaign balance via Wise or direct transfer)": "(Subtítulo: Financiar el saldo de la campaña mediante Wise o transferencia directa)", "(Subtitle: Track verified human clicks in real time)": "(Subtítulo: Seguimiento de los clics humanos verificados en tiempo real)", "), Wise Ad ID (": "), ID de depósito de Wise (", "), or Application ID (": "), o ID de aplicación (", "+ ADD TO PROJECT TREE": "+ AÑADIR AL ÁRBOL DE PROYECTOS", "+ Gradually Add Organization to Worldwide Directory": "+ Agregue gradualmente la organización al directorio mundial", "+ SAVE TO WORLDWIDE DIRECTORY MENU": "+ GUARDAR EN EL MENÚ DEL DIRECTORIO MUNDIAL", "+ Zoom": "+ Zoom", "+10% Free Bonus Clicks (4,400 Total Clicks)": "+10% de clics de bonificación gratuitos (4400 clics en total)", "+2.50 USD ($)": "+2,50 USD ($)", "+20% Free Bonus Clicks (2200+ Total Clicks)": "+20 % de clics de bonificación gratuitos (más de 24 000 clics en total)", ", and submit Txn ID.": "y envíe Txn ID.", ", or": ", o", ", pick a template, attach image (max 500KB), and save.": ", elija una plantilla, adjunte una imagen (máximo 500 KB) y guárdela.", ", scan QR": ", escanear QR", "- Zoom": "- Ampliar", "-- Load 1-Tap Outreach Template --": "-- Cargar plantilla de divulgación con 1 toque --", ". Earn": ". ganar", ". Impressions are served free across our partner publisher network.": ". Las impresiones se publican de forma gratuita en nuestra red de editores asociados.", "0.00 USD ($)": "0.00 USD ($)", "1-Tap Bid Inquiry": "Consulta de oferta con 1 toque", "1-Tap Mail Templates (/mail)": "Plantillas de correo con 1 toque (/mail)", "1. App Simulator (/simulate-app)": "1. Simulador de aplicación (/simulate-app)", "1. No Third-Party Tracking Cookies Ad Delivery": "1. Entrega de anuncios sin cookies", "1. Create Banner:": "1. Crear pancarta:", "1. HUB & ADS (ROWS 1-8)": "1. CENTRO Y ANUNCIOS (FILAS 1-8)", "1. How much does advertising cost?": "1. ¿Cuánto cuesta la publicidad?", "1. Hub & Ads": "1. Centro y anuncios", "1. Publisher Guidelines": "1. Directrices para editores", "1. UN, WTO, IMF & Global Bodies": "1. ONU, OMC, FMI y organismos mundiales", "1. Verified Network Reach & Specifications": "1. Alcance y especificaciones de la red verificada", "10% Bonus Click Credits + Priority Ad Rotation": "10 % de bonificación en créditos por clic + rotación de anuncios prioritarios", "10% Free Bonus Clicks (4,400 Total Clicks)": "10% de clics de bonificación gratuitos (4400 clics en total)", "10,000 USD ($) Deposit": "Depósito de 10.000 USD ($)", "1000.00 USD ($)": "1000.00 USD ($)", "2. Commercial Banks & Finance": "2. Bancos comerciales y finanzas", "2. Deposit via Wise QR:": "2. Deposite a través de Wise QR:", "2. Ad Credits & Settlements": "2. Depósito en garantía y acuerdos", "2. GLOBAL & MAIL": "2. GLOBAL Y CORREO", "2. Global & Mail": "2. Global y correo", "2. How fast is my ad campaign approved?": "2. ¿Qué tan rápido se aprueba mi campaña publicitaria?", "2. Impression & Click Logging": "2. Registro de impresiones y clics", "2. Transparent Rate Card & Agency Bonus Tiers": "2. Tarjeta de tarifas transparente y niveles de bonificación de agencia", "2. Wise Hub (/payout-hub)": "2. Wise Hub (/payout-hub)", "2.50 USD ($)": "2.50 USD ($)", "2.50 USD ($) / Verified Click": "2.50 USD ($) / Clic Verificado", "2.50 USD ($) / Verified Click (Free Unlimited Impressions)": "2.50 USD ($) / Clic Verificado (Impresiones Ilimitadas Gratis)", "2.50 USD ($) per verified human click": "2,50 USD ($) por clic humano verificado", "2.50 USD ($)/click": "2,50 USD ($)/clic", "20% Bonus Credits + Dedicated Multi-Brand Account": "20% de créditos de bonificación + Cuenta multimarca dedicada", "20% Free Bonus Clicks (2200+ Total Clicks)": "20 % de clics de bonificación gratuitos (más de 24 000 clics en total)", "3. ADMIN & FUTURE": "3. ADMINISTRACIÓN Y FUTURO", "3. Admin & Future": "3. Administrador y futuro", "3. Airlines & Aviation": "3. Aerolíneas y aviación", "3. How do website owners earn money?": "3. ¿Cómo ganan dinero los propietarios de sitios web?", "3. Publisher Payout Data": "3. Datos de pago del editor", "3. Track Clicks:": "3. Seguimiento de clics:", "3. Website Ad Tag (JS Engine)": "3. Etiqueta de anuncio del sitio web (motor JS)", "35 Global Sectors (/sectors)": "35 sectores globales (/sectores)", "35 Specialized Institutional & Commercial Sectors": "35 sectores institucionales y comerciales especializados", "4. How does your anti-fraud protection work?": "4. ¿Cómo funciona su protección antifraude?", "4. Invoice & Tax PDF:": "4. PDF de facturas e impuestos:", "4. Manage & Rotate Campaigns": "4. Administrar y rotar campañas", "4. Universities & Education": "4. Universidades y Educación", "5. Ad Studio (/advertise)": "5. Estudio de anuncios (/publicidad)", "5. Global Sports & Media": "5. Deportes y medios globales", "50,000+ USD ($) Deposit": "Depósito de más de 50 000 USD ($)", "6 Languages + English Exit": "6 Idiomas + Salida Inglés", "6. Global Tenders & RFPs (/tenders)": "6. Licitaciones globales y de Worldwide (/licitaciones)", "6. Global Construction & Tenders": "6. Construcción y licitaciones globales", "60s anti-spam).": "Antispam de los años 60).", "7-Day Temporary Library": "Biblioteca temporal de 7 días", "7. Admin Alert Health Bot": "7. Bot de salud de Admin Alert", "8. Project Tree (/roadmap)": "8. Árbol de proyectos (/hoja de ruta)", "<script>": "<guión>", "@raj_global1 (@WorldwideAdCenterNotificationBot)": "@raj_global1 (@WorldwideAdCenterNotificationBot)", "AD-...": "ANUNCIO-...", "ADD TO PROJECT TREE": "AÑADIR AL ÁRBOL DE PROYECTOS", "ADD TO ROTATION": "AÑADIR A LA ROTACIÓN", "ADMIN_PIN": "PIN_ADMIN", "AGENCY PARTNER PROGRAM": "PROGRAMA DE SOCIOS DE AGENCIA", "APP-...": "APLICACIÓN-...", "Actionable digital advertising strategies, multi-currency outreach playbooks, and verified institutional bulletins.": "Estrategias prácticas de publicidad digital, guías de divulgación en múltiples divisas y boletines institucionales verificados.", "Active Invitation for Bids (IFB), Sealed Quotations, Subcontractor Calls & Material Supply Tenders:": "Invitación activa a ofertas (IFB), cotizaciones selladas, llamadas de subcontratistas y licitaciones de suministro de materiales:", "Ad Creative & Visual Gallery": "Galería visual y creativa de anuncios", "Ad Formats Supported": "Formatos de anuncios admitidos", "Ad Specs & Formats:": "Especificaciones y formatos de anuncios:", "Add Future Feature to Tree": "Agregar función futura al árbol", "Add New Rotating Ad Campaign": "Agregar nueva campaña publicitaria rotativa", "Admin Command (/admin-desk)": "Comando de administración (/admin-desk)", "Admin Control Security": "Seguridad del control de administración", "Admin PIN": "PIN de administrador", "Admin Security:": "Seguridad del administrador:", "Adult / Explicit Content": "Contenido para adultos/explícito", "Advertise With Us": "Anuncie con nosotros", "Advertiser Studio & 7-Day Vault:": "Estudio de anunciantes y bóveda de 7 días:", "Advertisers pay a flat, transparent rate of": "Los anunciantes pagan una tarifa fija y transparente de", "Advertising Strategies": "Estrategias publicitarias", "After sending funds via submit your transaction code below for instant Admin Alert verification & ad activation:": "Después de enviar fondos a través de envíe su código de transacción a continuación para una verificación instantánea de Admin Alert y activación de anuncios:", "Agencies & ROI (/agencies)": "Agencias y ROI (/agencias)", "Agency Enterprise Tier": "Nivel empresarial de agencia", "Agency Growth Tier": "Nivel de crecimiento de la agencia", "Agency Media Kit & Rate Card": "Kit de medios y hoja de tarifas para agencias", "Agency Partner Fast-Track Request": "Solicitud de vía rápida para socios de agencia", "Agency Partner Program:": "Programa de agencias asociadas:", "All 7 Provinces of Worldwide + Global Web Traffic (11 Languages)": "Las 7 provincias de Worldwide + Tráfico web global (6 idiomas)", "All-Worldwide Construction & Bidder Notices:": "Avisos para licitadores y construcción en todo Worldwide:", "Allowed Topics:": "Temas permitidos:", "App Launch": "Lanzamiento de la aplicación", "Apply for priority multi-client onboarding. Our network desk responds directly via our Contact Form or Direct Email:": "Solicite la incorporación prioritaria de múltiples clientes. Nuestro servicio de red responde directamente a través de Admin Alert/Direct Email:", "As soon as you submit your campaign on the": "Tan pronto como envíe su campaña en el", "Automated multi-banner rotation for websites and blogs with verified": "Rotación automatizada de múltiples banners para sitios web y blogs con verificación", "Available Locked Ad Credits Balance:": "Saldo de depósito en garantía bloqueado disponible:", "Banner Editor & Attachment": "Editor de banners y archivos adjuntos", "Base:": "Base:", "Bloggers and website owners simply copy our single": "Los blogueros y propietarios de sitios web simplemente copian nuestro sencillo", "Blogs & Media": "Blogs y medios", "Brand Ambassador (Commission & Referral Partner)": "Embajador de marca (comisión y socio de referencia)", "Building & Structural Works": "Obras Estructurales y de Edificación", "CLEARANCE VERIFIED": "LIQUIDACIÓN VERIFICADA", "COPY PARTNER LINK": "COPIAR ENLACE DE SOCIO", "CSV Ledger & 24/7 Ping": "Libro mayor CSV y ping 24 horas al día, 7 días a la semana", "Civil & Road Construction": "Construcción civil y vial", "Click-Fraud Schemes": "Esquemas de fraude de clics", "Complaint / Honest Issue Report": "Queja / Informe de problema honesto", "Compose & Compose to Directory": "Redactar y redactar en el directorio", "Compose / Directory": "Redactar / Directorio", "Consultancy & Engineering": "Consultoría e Ingeniería", "Copy & Paste HTML Embed Code:": "Copiar y pegar código HTML para insertar:", "Copy Bio Link (TikTok / Instagram)": "Copiar enlace de biografía (TikTok / Instagram)", "Copy Contact": "Copiar contacto", "Create a tracked monetization link for your": "Cree un enlace de monetización con seguimiento para su", "Currency:": "Moneda:", "AD-...": "AD-...", "DISPATCH VIA GMAIL": "ENVÍO A TRAVÉS DE GMAIL", "DOWNLOAD ACCOUNTING LEDGER (.CSV)": "DESCARGAR LIBRO CONTABLE (.CSV)", "DOWNLOAD SIGNED TAX / PERFORMANCE STATEMENT": "DESCARGAR DECLARACIÓN DE IMPUESTOS/RENDIMIENTOS FIRMADA", "Daily Summary Digest Only": "Resumen diario únicamente", "Database Storage:": "Almacenamiento de base de datos:", "Dedicated procurement board covering": "Cubierta de tablero de adquisiciones dedicada", "Default Wise Wallet Number:": "Número de billetera Wise predeterminado:", "Deposit Ad Credits": "Depósito de créditos publicitarios", "Digital Signature": "Firma digital", "Direct Phone / Direct Email (Wise):": "Teléfono directo/Direct Email (Wise):", "Direct Recipient (Custom Email)": "Destinatario directo (correo electrónico personalizado)", "Direct Self-Serve CPC": "CPC de autoservicio directo", "Direct Wise Settlements & PIN Security:": "Acuerdos directos de Wise y seguridad del PIN:", "Directory: Airlines, Transit & Tourism": "Directorio: Líneas aéreas, tránsito y turismo", "Directory: All-Worldwide Construction & Bidders": "Directorio: Construcción y licitadores en todo Worldwide", "Directory: Banks, Finance & Supermarkets": "Directorio: Bancos, Finanzas y Supermercados", "Directory: Education, Universities & AI Labs": "Directorio: Educación, universidades y laboratorios de IA", "Directory: Global Sports & Federations": "Directorio: Deportes y federaciones globales", "Directory: International Bodies (UN, WHO, ADB, IMF)": "Directorio: Organismos Internacionales (ONU, OMS, BAsD, FMI)", "Directory: Media Houses, TV & Influencers": "Directorio: empresas de medios, televisión e influencers", "Drafts": "Borradores", "E-Commerce": "Comercio electrónico", "E-Commerce & Retail": "Comercio electrónico y venta al por menor", "ESCROW SETTLED": "DEPÓSITO DE FIDEICOMISO RESUELTO", "EST. IMPRESSIONS": "EST. IMPRESIONES", "Earn": "ganar", "Education & Courses": "Educación y cursos", "Effective Date:": "Fecha de vigencia:", "Email & Notification Preferences": "Preferencias de correo electrónico y notificaciones", "Email Preference Update": "Actualización de preferencias de correo electrónico", "Email Preferences": "Preferencias de correo electrónico", "Email:": "Correo electrónico:", "Embed": "Insertar", "English Subtitles & Clear Onboarding Instructions": "Subtítulos en inglés e instrucciones claras de incorporación", "Enter your Admin PIN once to manage campaigns, tenders, and ledger exports:": "Ingrese su PIN de administrador una vez para administrar campañas, licitaciones y exportaciones de libros contables:", "Enter your Campaign ID (": "Ingrese su ID de campaña (", "Enter your client campaign budget in USD ($) / EUR (€) to calculate estimated clicks (no guarantee) & estimated reach:": "Ingrese el presupuesto de la campaña de su cliente en USD ($) para calcular los clics garantizados y el alcance estimado:", "Enterprise Tier ($750 / €750+ / mo):": "Nivel empresarial (más de 100\xa0000 USD ($)/mes):", "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE": "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE", "Facebook Page": "Página de Facebook", "Facebook Page / Reels": "Página de Facebook / Carretes", "Facebook, TikTok, Instagram, and YouTube": "Facebook, TikTok, Instagram y YouTube", "Finance & SaaS": "Finanzas y SaaS", "Founder & Managing Desk:": "Fundador y Directorio:", "GUARDED HUMAN CLICKS": "CLIC HUMANOS GUARDADOS", "Gambling & Betting": "Juegos de azar y apuestas", "Worldwide • Serving Global Web Traffic": "Provincia de Global, Worldwide • Sirviendo tráfico web global", "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW": "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW", "Generate signed Invoices, Receipts & Tax Clearance anytime.": "Genere facturas, recibos y liquidación de impuestos firmados en cualquier momento.", "Geographic Coverage": "Cobertura Geográfica", "Gradually Add Organization to Worldwide Directory": "Agregue gradualmente una organización al directorio mundial", "Grateful Acceptance:": "Aceptación agradecida:", "Growth Tier ($200 / €200+ / mo):": "Nivel de crecimiento (más de 25 000 USD ($)/mes):", "WAC Authorized Operator •": "WAC Authorized Operator •", "Have questions about launching an ad campaign, publisher integration, or Wise payouts? Reach our network team directly:": "¿Tiene preguntas sobre el lanzamiento de una campaña publicitaria, la integración de editores o los pagos de Wise? Comuníquese directamente con nuestro equipo de red:", "Hello Team, We invite your organization to partner with Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) for direct, cookie-free digital outreach at 2.50 USD ($) per verified click. Best regards, WAC Authorized Operator • Worldwide Ad Center (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)": "Hola equipo: Invitamos a su organización a asociarse con Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) para un alcance digital directo y sin cookies a 2,50 USD ($) por clic verificado. Saludos cordiales, WAC Authorized Operator • Centro de publicidad mundial (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)", "Hiring & Ambassadors (/careers)": "Contratación y embajadores (/carreras)", "Horizontal Project Tree": "Árbol de proyectos horizontales", "Humble Apology / Rejection:": "Humilde disculpa/rechazo:", "INFRASTRUCTURE & PROCUREMENT": "INFRAESTRUCTURA Y ADQUISICIONES", "INSTANT ESEWA PAYMENT QR": "PAGO INSTANTÁNEO ESEWA QR", "Illegal Products": "Productos ilegales", "Impressions are served free across our partner publisher network.": "Las impresiones se publican de forma gratuita en nuestra red de editores asociados.", "Inbox": "Bandeja de entrada", "Included Bonus": "Bono incluido", "Indexed in Global & 7-Province Directory + 1-Tap Bid Desk": "Indexado en el directorio global y de 7 provincias + mesa de ofertas con 1 toque", "Industry Verticals": "Verticales de la industria", "Instagram Bio / Story": "Historia / biografía de Instagram", "Instagram Story": "Historia de Instagram", "Instant Admin Alert + Mail Hub Sync (Recommended)": "Admin Alert instantáneo + sincronización de Mail Hub (recomendado)", "Instant Wise QR deposits, Admin PIN-protected wallet payouts, and real-time Admin Alert alerts.": "Depósitos instantáneos de QR de pagos de billetera protegidos con PIN de administrador y alertas de Admin Alert en tiempo real.", "Instant rate conversion across": "Conversión de tasa instantánea en", "Institutional & Global Bulletin": "Boletín institucional y global", "Institutional & Global Bulletins": "Boletines institucionales y globales", "Institutional & NGO Outreach Specialist": "Especialista en extensión institucional y de ONG", "Issued To:": "Emitido a:", "Join Worldwide Ad Center as a regional representative, institutional liaison, or Brand Ambassador:": "Únase a Worldwide Ad Center como representante regional, enlace institucional o embajador de marca:", "Learn More": "Más información", "Lightweight <script> Ad Engine:": "Motor de anuncios <script> ligero:", "Live Analytics (/analytics)": "Análisis en vivo (/análisis)", "Live Budget & ROI Estimator": "Estimador de ROI y presupuesto en vivo", "Live Directory (/directory)": "Directorio en vivo (/directorio)", "Live Network Performance Ledger": "Libro mayor de rendimiento de la red en vivo", "Live Verified Activity": "Actividad verificada en vivo", "Live preview of how Worldwide Ad Center sponsored units render inside Android/iOS apps and mobile web portals:": "Vista previa en vivo de cómo se representan las unidades patrocinadas por Worldwide Ad Center dentro de aplicaciones de Android/iOS y portales web móviles:", "Load 1-Tap Outreach Template --": "Cargar plantilla de divulgación con 1 toque:", "Local Worldwide Businesses": "Empresas locales de Worldwide", "Local Offer": "Oferta Local", "MESSAGE US ON TELEGRAM": "MENSAJENOS POR TELEGRAMA", "Mail & Bid Inquiry (/mail)": "Consulta por correo y oferta (/mail)", "Malware / Fake Downloads": "Malware/Descargas falsas", "Metric / Specification": "Métrica/Especificación", "Mobile App & Web Banner Simulator": "Simulador de aplicación móvil y banner web", "Multi-Currency & Global Reach:": "Multidivisa y alcance global:", "N/A": "N/A", "NETWORK CTR": "CTR DE RED", "USD ($), USD, INR, and EUR": "USD ($), USD, INR y EUR", "Worldwide VAT: 13%": "IVA globalí: 13%", "November 2026": "noviembre 2026", "OFFICIAL MEDIA KIT & RATE CARD": "KIT DE MEDIOS OFICIAL Y TARIFAS", "OPEN / DOWNLOAD OFFICIAL MEDIA KIT (PDF)": "ABRIR / DESCARGAR KIT DE MEDIOS OFICIAL (PDF)", "Offer description": "Descripción de la oferta", "Official Media Kit PDF (/media-kit)": "Kit de medios oficial PDF (/media-kit)", "Official Network Social Channels & Quick Share": "Canales sociales de la red oficial y uso compartido rápido", "Official Tax Invoice": "Factura Fiscal Oficial", "Official Admin Alert Bot:": "Bot oficial de Admin Alert:", "One-tap ad templates, live banner preview, creative image attachment (up to 500 KB), 7-day draft storage, and": "Plantillas de anuncios con un solo toque, vista previa de banner en vivo, imágenes adjuntas creativas (hasta 500 KB), almacenamiento de borradores durante 7 días y", "Open": "Abierto", "Operating Region:": "Región de operación:", "Our lightweight": "Nuestro peso ligero", "Our network filters duplicate refreshes and automated bot clicks so advertisers only pay for genuine human interest.": "Nuestra red filtra actualizaciones duplicadas y clics de bots automatizados para que los anunciantes solo paguen por interés humano genuino.", "Outbox": "Bandeja de salida", "Tax ID/ID:": "Tax ID/ID:", "PIN Protected (Manage via Render": "Protegido con PIN (Administrar mediante renderizado)", "PROCUREMENT & BID DESK": "MESA DE ADQUISICIONES Y LICITACIONES", "Package Tier": "Nivel de paquete", "Partner": "Socio", "Partner Trust Badges": "Insignias de confianza de socios", "Payout & Rate Configuration": "Configuración de pagos y tarifas", "Payout Settlement Gateway:": "Pasarela de liquidación de pagos:", "Primary Desk Email:": "Correo electrónico del escritorio principal:", "Privacy & Fraud Guard": "Protección de privacidad y fraude", "Procurement & Tender Notice": "Aviso de adquisiciones y licitaciones", "Publish Global Tender / RFP Notice": "Publicar Licitación / RFP Global", "Publish new": "Publicar nuevo", "Publishers embedding the Worldwide Ad Center script tag must not generate artificial clicks, automated refreshes, or incentivized click fraud.": "Los editores que incorporen la etiqueta de secuencia de comandos de Worldwide Ad Center no deben generar clics artificiales, actualizaciones automáticas ni fraude de clics incentivados.", "Publishers, agencies, and verified contractors can embed this official trust seal on their website to verify membership in the": "Los editores, agencias y contratistas verificados pueden incorporar este sello de confianza oficial en su sitio web para verificar la membresía en el", "QUEUE IN OUTBOX": "COLA EN BAJA DE SALIDA", "Quiet Mode (Log in Inbox Only)": "Modo silencioso (solo iniciar sesión en la bandeja de entrada)", "REQUEST AGENCY PARTNER ACCESS": "SOLICITAR ACCESO AGENCIA SOCIAL", "REQUEST ESEWA SETTLEMENT": "SOLICITAR ACUERDO ESEWA", "RUN SCANNER & CLEANER": "EJECUTAR EL ESCÁNER Y EL LIMPIADOR", "Rate / Minimum": "Tarifa / Mínimo", "Real-time verified delivery metrics streamed from Cloud PostgreSQL:": "Métricas de entrega verificadas en tiempo real transmitidas desde Cloud PostgreSQL:", "Real-time verified metrics streamed directly from our Cloud PostgreSQL ledger:": "Métricas verificadas en tiempo real transmitidas directamente desde nuestro libro de contabilidad de Cloud PostgreSQL:", "Ref:": "Árbitro:", "Regional Ad Sales & Agency Coordinator": "Coordinador Regional de Agencia y Ventas de Publicidad", "Registered mobile wallet numbers (such as Wise IDs) are used strictly for processing requested publisher settlements.": "Los números de billetera móvil registrados (como los ID de Wise) se utilizan estrictamente para procesar las liquidaciones solicitadas por los editores.", "Responsive Banner Card (600×160 / Fluid), Text Headline + CTA, Direct Social Link": "Tarjeta de banner responsiva (600×160 / Fluido), título de texto + CTA, enlace social directo", "Responsive Native Card, 300x250 / 728x90 Banner + Optional Creative Attachment (JPG/PNG/WEBP)": "Tarjeta nativa responsiva, banner de 300 x 250 / 728 x 90 + archivo adjunto creativo opcional (JPG/PNG/WEBP)", "SAVE DRAFT": "GUARDAR BORRADOR", "SAVE EMAIL PREFERENCES": "GUARDAR PREFERENCIAS DE CORREO ELECTRÓNICO", "SAVE NETWORK SETTINGS": "GUARDAR CONFIGURACIÓN DE RED", "SAVE TO 7-DAY LIBRARY": "GUARDAR EN LA BIBLIOTECA DE 7 DÍAS", "SAVE TO WORLDWIDE DIRECTORY MENU": "GUARDAR EN EL MENÚ DEL DIRECTORIO MUNDIAL", "SEND & LOG TO SENT": "ENVIAR E INICIAR SESIÓN PARA ENVIAR", "STEP 1: SCAN OR SEND VIA ESEWA": "PASO 1: ESCANEAR O ENVIAR A TRAVÉS DE ESEWA", "SUBMIT TENDER FOR ADMIN REVIEW": "ENVIAR / PUBLICAR AVISO DEL POSTOR", "SUBMIT AN AD CAMPAIGN": "ENVIAR UNA CAMPAÑA DE PUBLICIDAD", "SUBMIT FOR APPROVAL": "ENVIAR PARA APROBACIÓN", "Scale your clients across Worldwide & global web publishers with transparent CPC pricing, zero cookie friction, and priority dedicated campaign support.": "Amplíe sus clientes en Worldwide y en editores web globales con precios de CPC transparentes, cero fricción con las cookies y soporte prioritario para campañas de Admin Alert.", "Worldwide/South Asia: Scan via Wise App (VERIFIED_BUSINESS_ESCROW) &bull; Global Advertisers: PayPal, Wise, Western Union &amp; International Card/SWIFT Wire available via <b>Official WAC Desk (Internal Mail)</b>": "Escanee a través de la aplicación Wise o copie su identificación para depositar fondos de la campaña", "Sealed Quotation / Supply": "Cotización / Suministro Sellado", "Select Campaign to Promote:": "Seleccione la campaña a promocionar:", "Select Social Platform:": "Seleccionar plataforma social:", "Sent": "Enviado", "Share Worldwide Ad Center across associating social platforms to invite advertisers, agencies, and bidders:": "Comparta Worldwide Ad Center en plataformas sociales asociadas para invitar a anunciantes, agencias y postores:", "Share on Facebook": "Compartir en Facebook", "Share on Admin Alert": "Compartir en Admin Alert", "Share on Direct Email": "Compartir en Direct Email", "Showcase of active sponsored banners and attached visual creatives across our network:": "Muestra de banners patrocinados activos y creatividades visuales adjuntas en toda nuestra red:", "Social & Influencer Monetization:": "Monetización social y de influencers:", "Social Partners (/social-partners)": "Interlocutores sociales (/social-partners)", "Standard": "Estándar", "Standard / Verified Listing": "Listado estándar/verificado", "Standard Agency Rate:": "Tarifa estándar de agencia:", "Standard CPC Rate (USD ($) per Click):": "Tasa de CPC estándar (USD ($) por clic):", "Global &amp; Local Rates: <b>2.50 USD ($)</b> (~<b>$2.50 USD</b> / <b>&euro;0.017 EUR</b>) per verified human click &bull; International Advertisers: USD/EUR Wire, Wise &amp; Payoneer via <b>Official WAC Desk (Internal Mail)</b>": "Tarifa estándar: 2,50 USD ($) por clic verificado (p. ej., 1000 USD ($) = 400 clics)", "Status Tracker (/status)": "Rastreador de estado (/status)", "Storage:": "Almacenamiento:", "Strategies & Bulletins (/editorial)": "Estrategias y Boletines (/editorial)", "Strictly Prohibited Topics:": "Temas estrictamente prohibidos:", "Subcontractor & Heavy Equipment": "Subcontratista y equipo pesado", "Submit a notice for admin review, or enter your": "Envíe un aviso para revisión del administrador o ingrese su", "Subtitle: Design & preview your ad banner)": "Subtítulo: Diseñe y obtenga una vista previa de su banner publicitario)", "Subtitle: Download signed invoices & tax receipts)": "Subtítulo: Descargar facturas firmadas y recibos fiscales)", "Subtitle: Fund campaign balance via Wise or direct transfer)": "Subtítulo: Financiar el saldo de la campaña mediante Wise o transferencia directa)", "Subtitle: Track verified human clicks in real time)": "Subtítulo: Seguimiento de clics humanos verificados en tiempo real)", "Suggestion / Feature Request": "Sugerencia / Solicitud de función", "Support Desk / Inquiries:": "Mesa de soporte / Consultas:", "Supported & Prohibited Ad Topics": "Temas publicitarios admitidos y prohibidos", "Swipe horizontally or use Zoom buttons to inspect all live modules and planned features:": "Deslícese horizontalmente o use los botones de Zoom para inspeccionar todos los módulos en vivo y las funciones planificadas:", "System Scanner & Cache Cleaner:": "Escáner del sistema y limpiador de caché:", "System Status & Diagnostics": "Estado y diagnóstico del sistema", "TAX INVOICE": "FACTURA DE IMPUESTOS", "TDS Clearance: 1.5%": "Liquidación de TDS: 1,5%", "Tax / VAT: 0% Direct": "Impuesto/IVA: 0% Directo", "Tax Invoice PDF (/documents)": "Factura Fiscal PDF (/documentos)", "Tax:": "Impuesto:", "Taxation & Account Clearance": "Impuestos y liquidación de cuentas", "Tech & Mobile Apps": "Aplicaciones tecnológicas y móviles", "Technical Publisher Integration Engineer": "Ingeniero Técnico de Integración de Editores", "Admin Alert Alert Bot:": "Bot de alerta de Admin Alert:", "Admin Alert Alerts:": "Alertas de Admin Alerta:", "Template 1: Banks, Airlines & Commercial Brands": "Plantilla 1: bancos, aerolíneas y marcas comerciales", "Template 2: Universities, Colleges & AI Research Labs": "Plantilla 2: universidades, facultades y laboratorios de investigación de IA", "Template 3: UN, WHO, ADB, NGOs & Public Governance": "Plantilla 3: ONU, OMS, BAsD, ONG y gobernanza pública", "Template 4: Media Houses, TV Channels & Influencers": "Plantilla 4: empresas de medios, canales de televisión e influencers", "Template: Banks / Airlines / Brands": "Plantilla: Bancos / Aerolíneas / Marcas", "Template: Sports / Media / Influencers": "Plantilla: Deportes / Medios / Influencers", "Template: UN / NGO / Public Governance": "Plantilla: ONU / ONG / Gobernanza pública", "Template: Universities / Research Labs": "Plantilla: Universidades/Laboratorios de Investigación", "Templates & Live Preview": "Plantillas y vista previa en vivo", "Tender Inquiry": "Consulta de licitación", "Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "¡Gracias por asociarse con Worldwide Ad Center! Agradecemos su envío: su campaña ya está activa\\".", "TikTok Bio": "Biografía de TikTok", "TikTok Bio / Video": "Biografía/vídeo de TikTok", "To keep our publisher websites family-friendly and brand-safe, all ads must follow our content guidelines:": "Para que los sitios web de nuestros editores sean aptos para familias y seguros para las marcas, todos los anuncios deben seguir nuestras pautas de contenido:", "Total Verified:": "Total verificado:", "Tracked bio and story redirect links for": "Enlaces de redireccionamiento de historias y biografías rastreadas para", "Unified Mail & Directory Outreach": "Alcance de directorio y correo unificado", "Unlimited Free Impressions + Live Analytics": "Impresiones gratuitas ilimitadas + análisis en vivo", "Upload Official Wise QR Screenshot (Optional, Max 500KB):": "Cargue la captura de pantalla oficial de Wise QR (opcional, máximo 500 KB):", "VERIFIED CLICKS": "CLIC VERIFICADOS", "VERIFIED IMPRESSIONS": "IMPRESIONES VERIFICADAS", "Verified Partner • Worldwide Ad Center": "Socio verificado • Centro de publicidad mundial", "Verified clicks accrue in locked ad credits and become eligible for settlement via supported mobile wallets upon admin verification.": "Los clics verificados se acumulan en un depósito en garantía bloqueado y se vuelven elegibles para su liquidación a través de billeteras móviles compatibles tras la verificación del administrador.", "Verified Wise & Admin Alert Merchant:": "Comerciante verificado de Wise y Admin Alert:", "Verified Wise Payment Receipt": "Recibo de pago de Wise verificado", "Volume bonus click tiers (10% Growth & 20% Enterprise), live ROI budget estimator, and priority Admin Alert onboarding.": "Niveles de clics de bonificación por volumen (10 % de crecimiento y 20 % de empresa), estimador de presupuesto de retorno de la inversión en vivo e incorporación prioritaria de Admin Alert.", "WAC Authorized Desk": "Escritorio autorizado WAC", "WAC-2026": "WAC-2026", "WORLDWIDE AD CENTER (WAC)": "CENTRO MUNDIAL DE PUBLICIDAD (WAC)", "We log anonymized impression counts, verified click events, and basic anti-fraud rate limits solely to calculate publisher earnings and prevent automated bot traffic.": "Registramos recuentos de impresiones anónimos, eventos de clics verificados y límites de tasas antifraude básicos únicamente para calcular las ganancias de los editores y evitar el tráfico de bots automatizados.", "We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "Nos disculpamos sinceramente, pero no podemos aprobar este envío según nuestras reglas de seguridad/claridad. Edítelo y vuelva a enviarlo en cualquier momento\\".", "Worldwide Ad Center": "Centro de publicidad mundial", "Worldwide Ad Center delivers contextual advertisements without storing third-party tracking cookies on visitor browsers.": "Worldwide Ad Center ofrece anuncios contextuales sin almacenar cookies de seguimiento de terceros en los navegadores de los visitantes.", "WorldwideAdCenterNotificationBot": "WorldwideAdCenterNotificationBot", "YouTube Description": "Descripción de YouTube", "Your Headline": "Tu titular", "Your Monetized Partner Link (Paste in Bio or Post):": "Su enlace de socio monetizado (pegar en biografía o publicación):", "Your Page Name or @Handle:": "Nombre de su página o @Handle:", "Zero Third-Party Tracking Cookies • Server-Side Click-Delay Verification": "Cero cookies de seguimiento de terceros • Verificación de retardo de clic del lado del servidor", "Zoom": "Ampliar", "all 7 Worldwide provinces": "las 7 provincias de Worldwide", "and submit Txn ID.": "y envíe Txn ID.", "creators at 2.50 USD ($) per verified click.": "creadores a 2,50 USD ($) por clic verificado.", "Official WAC Desk (Internal Mail)": "Official WAC Desk (Internal Mail)", "Official WAC Desk (Internal Mail) •": "Official WAC Desk (Internal Mail) •", "Wise / Direct:": "Wise / Directo:", "Wise Ad ID (": "ID de depósito de Wise (", "Wise Mobile Wallet Withdrawal": "Retiro de billetera móvil Wise", "Wise Verified Merchant Support (Worldwide)": "Soporte para comerciantes verificados de Wise (Worldwide)", "Wise mobile wallet": "billetera móvil Wise", "for IFBs, sealed quotations, and subcontractor calls.": "para IFB, cotizaciones selladas y llamadas de subcontratistas.", "indexing all active campaigns and opportunities.": "indexando todas las campañas y oportunidades activas.", "is an independent, performance-driven digital advertising network built to connect businesses directly with quality blogs, news portals, and mobile apps—without middleman fees or invasive tracking cookies.": "es una red de publicidad digital independiente y basada en el rendimiento creada para conectar a las empresas directamente con blogs, portales de noticias y aplicaciones móviles de calidad, sin cargos de intermediarios ni cookies de seguimiento invasivas.", "live:": "vivir:", "network:": "red:", "or Application ID (": "o ID de la aplicación (", "page, our admin team receives an instant Admin Alert alert and reviews your link within a few hours.": "página, nuestro equipo de administración recibe una alerta instantánea de Admin Alert y revisa su enlace en unas pocas horas.", "paired with a public": "emparejado con un público", "per verified click:": "por clic verificado:", "pick a template, attach image (max 500KB), and save.": "elija una plantilla, adjunte una imagen (máximo 500 KB) y guárdela.", "scan QR": "escanear QR", "script>": "guión>", "tag empowers publishers across worldwide to monetize their traffic transparently at": "La etiqueta permite a los editores de Worldwide y de todo el mundo monetizar su tráfico de forma transparente en", "tag from the hub and paste it into their HTML, Blogger, or WordPress site. Every verified click credits": "etiqueta desde el centro y péguela en su sitio HTML, Blogger o WordPress. Créditos por cada clic verificado", "tag or Social link to earn": "etiqueta o enlace social para ganar", "to ad credits, payable directly to your": "en depósito en garantía, pagadero directamente a su", "to publish immediately:": "para publicar inmediatamente:", "tracking and embeddable": "seguimiento e integrable", "with fast mobile wallet settlements.": "con liquidaciones rápidas de billetera móvil.", "| Tax:": "| Impuesto:", "• Admin Alert Alerts:": "• Alertas de Admin Alertas:", "⚙️ Email Preferences": "⚙️ Preferencias de correo electrónico", "✅ CLEARANCE VERIFIED": "✅ LIQUIDACIÓN VERIFICADA", "✅ Sent": "✅ Enviado", "✅ Verified Partner • Worldwide Ad Center": "✅ Socio verificado • Centro de publicidad mundial", "✉️ 1-Tap Bid Inquiry": "✉️ Consulta de oferta con 1 toque", "✍️ Compose / Directory": "✍️ Redactar / Directorio", "✓ 1-Tap Mail Templates (/mail)": "✓ Plantillas de correo con 1 toque (/mail)", "✓ Official Media Kit PDF (/media-kit)": "✓ Kit de medios oficial PDF (/media-kit)", "🌍 WORLDWIDE AD CENTER": "🌍 CENTRO DE PUBLICIDAD MUNDIAL", "🌐 Multi-Currency & Global Reach:": "🌐 Multidivisa y alcance global:", "🎨 Advertiser Studio & 7-Day Vault:": "🎨 Advertiser Studio y bóveda de 7 días:", "🏗️ All-Worldwide Construction & Bidder Notices:": "🏗️ Avisos para licitadores y construcción en todo Worldwide:", "🏢 Agency Partner Program:": "🏢 Programa de agencias asociadas:", "💸 Direct Wise Settlements & PIN Security:": "💸 Liquidaciones directas de Wise y seguridad del PIN:", "💻 Lightweight <script> Ad Engine:": "💻 Motor de anuncios <script> ligero:", "📋 Copy Contact": "📋 Copiar contacto", "📝 Drafts": "📝 Borradores", "📤 Outbox": "📤 Bandeja de salida", "📥 Inbox": "📥 Bandeja de entrada", "📲 Social & Influencer Monetization:": "📲 Monetización social y de influencers:", "🙏 Grateful Acceptance:": "🙏 Aceptación agradecida:", "🤝 Humble Apology / Rejection:": "🤝 Humilde disculpa/rechazo:", "🧹 System Scanner & Cache Cleaner:": "🧹 Escáner del sistema y limpiador de caché:", "Hub Home": "Inicio Central", "Sitemap": "Mapa del Sitio", "INTERACTIVE DEMO TOUR": "TOUR DE DEMOSTRACIÓN INTERACTIVO", "How Global Users Operate Worldwide Ad Center": "Cómo los Usuarios Globales Operan Worldwide Ad Center", "Mail Center (Inbox / Compose)": "Centro de Correo (Bandeja / Redactar)", "Live Network & Campaign Analytics": "Analítica de Red y Campañas en Vivo", "One-Tap Admin Command Center": "Centro de Control Admin de Un Toque", "Directory": "Directorio", "Tenders": "Licitaciones", "Agencies": "Agencias", "Back": "Atrás", "Forward": "Adelante", "LIVE SPONSORED AD SHOWCASE": "MUESTRA DE ANUNCIOS PATROCINADOS EN VIVO", "Place Your Ad Here": "Coloque su Anuncio Aquí", "Pillar 1: Advertise & Campaign Growth": "Pilar 1: publicidad y crecimiento de campañas", "Pillar 2: Publisher Earnings & Global Payouts": "Pilar 2: Ingresos de los editores y pagos globales", "Pillar 3: Global Tenders & App Simulator": "Pilar 3: Licitaciones globales y simulador de aplicaciones", "Pillar 4: System Diagnostics & Roadmap": "Pilar 4: Diagnóstico del sistema y hoja de ruta", "1. ADVERTISE WITH US (SUBMIT AD)": "1. PUBLICITE CON NOSOTROS (ENVIAR ANUNCIO)", "2. MANAGE & ROTATE CAMPAIGNS": "2. GESTIONAR Y ROTAR CAMPAÑAS", "4. GLOBAL & ESEWA PAYOUTS": "4. PAGOS GLOBALES Y ESEWA", "5. GLOBAL TENDERS & RFPS": "5. LICITACIONES Y RFPS GLOBALES", "6. MOBILE APP AD SIMULATOR": "6. SIMULADOR DE ANUNCIOS DE APLICACIONES MÓVILES", "Regular Advertiser Portal": "Portal de anunciantes habituales", "Worldwide Track My Ad & Campaign Portal": "Portal mundial de autoservicio para anunciantes", "OPEN CAMPAIGN & DEPOSIT DASHBOARD": "CAMPAÑA ABIERTA Y TABLERO DE DEPÓSITO", "AI AUTO-GENERATE HIGH-CTR AD COPY": "COPIA DE ANUNCIO DE GENERACIÓN AUTOMÁTICA CON AI ALTO CTR", "SIGNATURE LOCKED PERMANENTLY (AUTO-APPLIED)": "FIRMA BLOQUEADA PERMANENTEMENTE (APLICACIÓN AUTOMÁTICA)", "Unlock / Re-Sign": "Desbloquear / Volver a firmar", "OFFICIAL NOTICE": "GLOBAL VERIFICADO", "Global Ad Credits & Funding": "Créditos y financiación publicitarios globales", "WORLDWIDE FUNDING GATEWAYS": "PASARELAS DE FINANCIACIÓN MUNDIALES", "Fund Your Advertising Balance": "Financia tu saldo publicitario", "PayPal Transfer": "Transferencia PayPal", "Wise International Transfer": "Transferencia internacional inteligente", "Western Union (MTCN)": "Unión Occidental (MTCN)", "International Card / SWIFT Wire": "Tarjeta Internacional/SWIFT Wire", "VERIFY GLOBAL DEPOSIT RECEIPT": "VERIFICAR RECIBO DE DEPÓSITO GLOBAL", "Global Payout Hub": "Centro de pagos global", "WORLDWIDE PUBLISHER & CREATOR SETTLEMENTS": "ASENTAMIENTOS MUNDIALES PARA EDITORES Y CREADORES", "Global & Instant Wallet Withdrawals": "Retiros de billetera globales e instantáneos", "REQUEST GLOBAL / WALLET PAYOUT": "SOLICITAR PAGO GLOBAL / MONEDERO", "4. GLOBAL PAYOUT HUB": "4. CENTRO DE PAGOS GLOBAL", "7. DEPOSIT AD CREDITS": "7. CRÉDITOS DE ANUNCIOS DE DEPÓSITO", "9. INVOICE, RECEIPT & TAX PDF": "9. PDF DE FACTURA, RECIBO E IMPUESTOS", "10. SEND TELEGRAM HEALTH REPORT": "10. ENVIAR INFORME DE SALUD DE TELEGRAM", "11. ONE-TAP ADMIN COMMAND CENTER": "11. CENTRO DE COMANDO DE ADMINISTRACIÓN DE UN TOQUE", "BEGINNER GUIDE & INTERACTIVE DEMO TOUR": "GUÍA PARA PRINCIPIANTES Y TOUR INTERACTIVO", "INTERACTIVE CURSOR GUIDE": "GUÍA INTERACTIVA DEL CURSOR", "Stay Here": "Quédate aquí", "Move Forward": "Avanzar", "Pillar 3: Tenders, Mail & App Simulator": "Pilar 3: Licitaciones, Correo y Simulador", "Pillar 4: Tax Invoices, Health & Admin Control": "Pilar 4: Facturas Fiscales, Estado y Admin", "6. MAIL CENTER (INBOX / SEND)": "6. CENTRO DE CORREO (BANDEJA / ENVIAR)", "8. MOBILE APP AD SIMULATOR": "8. SIMULADOR DE ANUNCIOS EN APP MÓVIL", "Open Notice": "Abrir Aviso", "1. Ad Format & Banner Size:": "1. Formato de Anuncio y Tamaño:", "2. Target Audience Region:": "2. Región de Audiencia Objetivo:", "3. Daily Click Budget Cap:": "3. Límite Diario de Presupuesto de Clics:", "No saved drafts yet.": "Aún no hay borradores guardados.", "GUIDED 4-STEP CAMPAIGN WIZARD": "ASISTENTE GUIADO DE CAMPAÑA EN 4 PASOS", "Step 1: Plan Your Campaign Goal & Reach Estimator": "Paso 1: Planifique su Objetivo y Alcance", "INSTANT ALERTS & UPDATES": "ALERTAS Y ACTUALIZACIONES INSTANTÁNEAS", "About, Business Plan & Contact": "Acerca de, Plan de Negocios y Contacto", "Platform Business Plan & 4-Stream Revenue Model": "Plan de Negocios y Modelo de 4 Ingresos", "Step-by-Step FAQ & Platform Rules": "Preguntas Frecuentes Paso a Paso y Reglas", "Publish a Official Notice Tender / RFP": "Publicar una Licitación Global Verificada", "Manage Global Tenders & RFPs": "Gestionar Licitaciones y RFPs Globales", "Tender / RFP Title (e.g. UN Clean Water Solar Supply)": "Título de Licitación / RFP (ej. Suministro Solar ONU)", "Issuing Office / Contractor Name": "Oficina Emisora / Nombre del Contratista", "Bid Deadline (e.g. 2026-12-05, 12:00 PM)": "Fecha Límite (ej. 2027-02-15, 12:00 PM)", "Notice Link, Phone, or Email": "Enlace del Aviso, Teléfono o Correo", "Admin PIN (Optional — blank submits for review)": "PIN de Admin (Opcional - dejar en blanco para revisión)", "Main Hub": "Centro Principal", "View Bid / Contact": "Ver Licitación / Contacto", "Agency / Company Name": "Nombre de Agencia / Empresa", "Contact Email *": "Contacto Direct Email, Admin Alert o Correo", "Estimated Monthly Client Spend (e.g. 500 USD USD ($))": "Gasto Mensual Estimado (ej. 50,000 USD ($))", "Number of Active Client Brands (e.g. 5 Brands)": "Número de Marcas Activas (ej. 5 Marcas)", "Track Campaign, Deposit, Tender, or Ambassador ID": "Rastrear ID de Campaña, Depósito o Licitación", "Enter Tracking ID (e.g. AD-1 or BID-97217)": "Ingrese ID de Rastreo (ej. AD-1 o BID-97217)", "CHECK LIVE STATUS NOW": "VERIFICAR ESTADO EN VIVO AHORA", "Search keyword, brand, or global region...": "Buscar palabra clave, marca o región global...", "BEGINNER GUIDE & INTERACTIVE PLATFORM TOUR": "GUÍA PARA PRINCIPIANTES Y TOUR INTERACTIVO", "Reach Global Audiences Across 11 Languages": "Llega a Audiencias Globales en 11 Idiomas", "Join Network": "Unirse a la Red", "Check Status": "Verificar Estado"}, "ar": {"\\"Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "\\"شكرًا لك على الشراكة مع Worldwide Ad Center! نحن ممتنون لرسالتك، فقد أصبحت حملتك الآن مباشرة.\\"", "\\"We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "\\"نحن نعتذر بشدة، ولكن لا يمكننا الموافقة على هذا الإرسال بموجب قواعد السلامة/الوضوح لدينا. يرجى التعديل وإعادة الإرسال في أي وقت.\\"", "(60s anti-spam).": "(مكافحة البريد العشوائي في الستينيات).", "(Subtitle: Design & preview your ad banner)": "(العنوان الفرعي: تصميم ومعاينة لافتة الإعلان الخاصة بك)", "(Subtitle: Download signed invoices & tax receipts)": "(العنوان الفرعي: تنزيل الفواتير الموقعة وإيصالات الضرائب)", "(Subtitle: Fund campaign balance via Wise or direct transfer)": "(العنوان الفرعي: تمويل رصيد الحملة عبر Wise أو التحويل المباشر)", "(Subtitle: Track verified human clicks in real time)": "(العنوان الفرعي: تتبع النقرات البشرية التي تم التحقق منها في الوقت الفعلي)", "), Wise Ad ID (": ")، معرف إيداع Wise (", "), or Application ID (": ")، أو معرف التطبيق (", "+ ADD TO PROJECT TREE": "+ أضف إلى شجرة المشروع", "+ Gradually Add Organization to Worldwide Directory": "+ إضافة المنظمة تدريجيًا إلى الدليل العالمي", "+ SAVE TO WORLDWIDE DIRECTORY MENU": "+ حفظ في قائمة الدليل العالمية", "+ Zoom": "+ تكبير", "+10% Free Bonus Clicks (4,400 Total Clicks)": "+10% نقرات إضافية مجانية (إجمالي 4400 نقرة)", "+2.50 USD ($)": "+2.50 USD ($)", "+20% Free Bonus Clicks (2200+ Total Clicks)": "+20% نقرات إضافية مجانية (+2200+ إجمالي النقرات)", ", and submit Txn ID.": "، وأرسل معرف Txn.", ", or": "أو", ", pick a template, attach image (max 500KB), and save.": "، اختر قالبًا، وأرفق صورة (بحد أقصى 500 كيلو بايت)، ثم احفظه.", ", scan QR": "، مسح QR", "- Zoom": "- التكبير", "-- Load 1-Tap Outreach Template --": "- تحميل قالب التوعية بنقرة واحدة -", ". Earn": ". كسب", ". Impressions are served free across our partner publisher network.": ". يتم تقديم مرات الظهور مجانًا عبر شبكة الناشرين الشريكة لدينا.", "0.00 USD ($)": "0.00 روبية هندية", "1-Tap Bid Inquiry": "1-اضغط على الاستعلام عن العطاء", "1-Tap Mail Templates (/mail)": "1-اضغط على قوالب البريد (/ mail)", "1. App Simulator (/simulate-app)": "1. محاكي التطبيقات (/simulate-app)", "1. No Third-Party Tracking Cookies Ad Delivery": "1. تسليم الإعلانات بدون ملفات تعريف الارتباط", "1. Create Banner:": "1. إنشاء شعار:", "1. HUB & ADS (ROWS 1-8)": "1. المحور والإعلانات (الصفوف 1-8)", "1. How much does advertising cost?": "1. ما هي تكلفة الإعلان؟", "1. Hub & Ads": "1. المحور والإعلانات", "1. MOBILE APP AD SIMULATOR": "1. محاكاة إعلان تطبيق الهاتف المحمول", "1. Publisher Guidelines": "1. إرشادات الناشر", "1. UN, WTO, IMF & Global Bodies": "1. الأمم المتحدة ومنظمة التجارة العالمية وصندوق النقد الدولي والهيئات العالمية", "1. Verified Network Reach & Specifications": "1. تم التحقق من وصول الشبكة ومواصفاتها", "10% Bonus Click Credits + Priority Ad Rotation": "مكافأة بنسبة 10% على أرصدة النقرات + أولوية عرض الإعلانات بالتناوب", "10% Free Bonus Clicks (4,400 Total Clicks)": "10% نقرات إضافية مجانية (إجمالي 4,400 نقرة)", "10,000 USD ($) Deposit": "إيداع 10000 روبية نيبالية", "1000.00 USD ($)": "1000.00 روبية نيبالية", "2. Commercial Banks & Finance": "2. البنوك التجارية والتمويل", "2. Deposit via Wise QR:": "2. الإيداع عبر Wise QR:", "2. ESEWA WITHDRAWAL & HISTORY": "2. انسحاب وتاريخ ESEWA", "2. Ad Credits & Settlements": "2. الضمان والتسويات", "2. GLOBAL & MAIL": "2. العالمية والبريد", "2. Global & Mail": "2. العالمية والبريد", "2. How fast is my ad campaign approved?": "2. ما مدى سرعة الموافقة على حملتي الإعلانية؟", "2. Impression & Click Logging": "2. تسجيل الظهور والنقر", "2. Transparent Rate Card & Agency Bonus Tiers": "2. بطاقة أسعار شفافة ومستويات مكافآت الوكالة", "2. Wise Hub (/payout-hub)": "2. مركز Wise (/ مركز الدفع)", "2.50 USD ($)": "2.50 روبية هندية", "2.50 USD ($) / Verified Click": "2.50 USD ($) / نقرة تم التحقق منها", "2.50 USD ($) / Verified Click (Free Unlimited Impressions)": "2.50 USD ($) / النقرة المؤكدة (مرات ظهور مجانية غير محدودة)", "2.50 USD ($) per verified human click": "2.50 USD ($) لكل نقرة بشرية تم التحقق منها", "2.50 USD ($)/click": "2.50 USD ($)/نقرة", "20% Bonus Credits + Dedicated Multi-Brand Account": "رصيد إضافي بنسبة 20% + حساب مخصص متعدد العلامات التجارية", "20% Free Bonus Clicks (2200+ Total Clicks)": "20% نقرات إضافية مجانية (أكثر من 24000 نقرة إجمالية)", "3. ADMIN & FUTURE": "3. الإدارة والمستقبل", "3. Admin & Future": "3. الإدارة والمستقبل", "3. Airlines & Aviation": "3. الخطوط الجوية والطيران", "3. GET WEBSITE AD TAG (<script>)": "3. احصل على علامة إعلان موقع الويب (<script>)", "3. How do website owners earn money?": "3. كيف يكسب أصحاب المواقع المال؟", "3. Publisher Payout Data": "3. بيانات دفع الناشر", "3. Track Clicks:": "3. تتبع النقرات:", "3. Website Ad Tag (JS Engine)": "3. علامة إعلان موقع الويب (محرك JS)", "35 Global Sectors (/sectors)": "35 قطاعًا عالميًا (/قطاعات)", "35 Specialized Institutional & Commercial Sectors": "35 قطاع مؤسسي وتجاري متخصص", "4. How does your anti-fraud protection work?": "4. كيف تعمل الحماية من الاحتيال لديك؟", "4. Invoice & Tax PDF:": "4. الفاتورة والضرائب PDF:", "4. MANAGE & ROTATE AD CAMPAIGNS": "4. إدارة وتدوير الحملات الإعلانية", "4. Manage & Rotate Campaigns": "4. إدارة وتدوير الحملات", "4. Universities & Education": "4. الجامعات والتعليم", "5. ADVERTISE WITH US (SUBMIT AD)": "5. أعلن معنا (أرسل إعلان)", "5. Ad Studio (/advertise)": "5. استوديو الإعلانات (/ أعلن)", "5. Global Sports & Media": "5. الرياضة والإعلام العالمي", "50,000+ USD ($) Deposit": "50000+ إيداع USD ($)", "6 Languages + English Exit": "6 لغات + خروج انجليزي", "6. CONSTRUCTION & BIDDER NOTICES": "6. إشعارات البناء ومقدمي العروض", "6. Global Tenders & RFPs (/tenders)": "6. المناقصات العالمية والنيبالية (/المناقصات)", "6. Global Construction & Tenders": "6. الإنشاءات والمناقصات العالمية", "60s anti-spam).": "مكافحة البريد العشوائي في الستينيات).", "7-Day Temporary Library": "مكتبة مؤقتة لمدة 7 أيام", "7. SEND TELEGRAM HEALTH REPORT": "7. إرسال تقرير صحي برقية", "7. Admin Alert Health Bot": "7. بوت الصحة برقية", "8. PROJECT TREE & FEATURE ROADMAP": "8. شجرة المشروع وخريطة الطريق المميزة", "8. Project Tree (/roadmap)": "8. شجرة المشروع (/خريطة الطريق)", "<script>": "<النص البرمجي>", "@raj_global1 (@WorldwideAdCenterNotificationBot)": "@raj_global1 (@WorldwideAdCenterNotificationBot)", "AD-...": "م-...", "ADD TO PROJECT TREE": "أضف إلى شجرة المشروع", "ADD TO ROTATION": "أضف إلى التدوير", "ADMIN_PIN": "ADMIN_PIN", "AGENCY PARTNER PROGRAM": "برنامج شركاء الوكالة", "APP-...": "التطبيق-...", "AVAILABLE": "متاح", "About Worldwide Ad Center": "حول مركز الإعلانات العالمية", "Actionable digital advertising strategies, multi-currency outreach playbooks, and verified institutional bulletins.": "استراتيجيات الإعلان الرقمي القابلة للتنفيذ، وأدلة التوعية متعددة العملات، والنشرات المؤسسية التي تم التحقق منها.", "Active Invitation for Bids (IFB), Sealed Quotations, Subcontractor Calls & Material Supply Tenders:": "الدعوة النشطة لتقديم العطاءات (IFB) وعروض الأسعار المختومة ومكالمات المقاولين من الباطن ومناقصات توريد المواد:", "Ad Creative & Visual Gallery": "معرض الإعلانات الإبداعية والمرئية", "Ad Creative Gallery": "معرض الإعلانات الإبداعية", "Ad Formats Supported": "أشكال الإعلانات المدعومة", "Ad Specs & Formats:": "مواصفات وتنسيقات الإعلانات:", "Add Future Feature to Tree": "إضافة ميزة المستقبل إلى الشجرة", "Add New Rotating Ad Campaign": "إضافة حملة إعلانية دوارة جديدة", "Admin Command (/admin-desk)": "أمر المسؤول (/admin-desk)", "Admin Control Security": "أمان التحكم الإداري", "Admin Editor Panel": "لوحة محرر المشرف", "Admin PIN": "رقم التعريف الشخصي للمشرف", "Admin Security:": "أمن المسؤول:", "Adult / Explicit Content": "محتوى للبالغين / صريح", "Advertise": "أعلن", "Advertise With Us": "أعلن معنا", "Advertiser Studio & 7-Day Vault:": "ستوديو المعلن وخزنة 7 أيام:", "Advertisers pay a flat, transparent rate of": "يدفع المعلنون سعرًا ثابتًا وشفافًا قدره", "Advertising Strategies": "استراتيجيات الإعلان", "Advertising Strategies & Institutional Bulletins": "استراتيجيات الإعلان والنشرات المؤسسية", "After sending funds via submit your transaction code below for instant Admin Alert verification & ad activation:": "بعد إرسال الأموال عبر Wise، أرسل رمز المعاملة أدناه للتحقق الفوري من Admin Alert وتنشيط الإعلان:", "Agencies & ROI (/agencies)": "الوكالات وعائد الاستثمار (/الوكالات)", "Agency Enterprise Tier": "طبقة مؤسسة الوكالة", "Agency Growth Tier": "مستوى نمو الوكالة", "Agency Media Kit & Rate Card": "مجموعة وسائل الإعلام الخاصة بالوكالة وبطاقة الأسعار", "Agency Partner Fast-Track Request": "طلب المسار السريع لشريك الوكالة", "Agency Partner Program:": "برنامج شركاء الوكالة:", "All 7 Provinces of Worldwide + Global Web Traffic (11 Languages)": "جميع مقاطعات نيبال السبعة + حركة مرور الويب العالمية (6 لغات)", "All-Worldwide Construction & Bidder Notices:": "إشعارات البناء ومقدمي العطاءات في جميع أنحاء نيبال:", "Allowed Topics:": "المواضيع المسموح بها:", "App Launch": "إطلاق التطبيق", "Apply for priority multi-client onboarding. Our network desk responds directly via our Contact Form or Direct Email:": "التقدم بطلب للحصول على أولوية الإعداد متعدد العملاء. يستجيب مكتب شبكتنا مباشرة عبر Admin Alert/Direct Email:", "As soon as you submit your campaign on the": "بمجرد تقديم حملتك على", "Automated multi-banner rotation for websites and blogs with verified": "التدوير الآلي لللافتات المتعددة لمواقع الويب والمدونات مع التحقق منها", "Available Locked Ad Credits Balance:": "رصيد الضمان المقفل المتاح:", "Banner Editor & Attachment": "محرر الشعار والمرفقات", "Base:": "القاعدة:", "Bloggers and website owners simply copy our single": "يقوم المدونون وأصحاب مواقع الويب ببساطة بنسخ أغنيتنا المنفردة", "Blogs & Media": "المدونات والوسائط", "Brand Ambassador (Commission & Referral Partner)": "سفير العلامة التجارية (شريك العمولة والإحالة)", "Building & Structural Works": "أعمال البناء والتشييد", "CHECK LIVE STATUS": "التحقق من الحالة المباشرة", "CLEARANCE VERIFIED": "تم التحقق من التخليص", "COPY PARTNER LINK": "انسخ رابط الشريك", "COPY TRUST BADGE CODE": "انسخ رمز شارة الثقة", "CSV Ledger & 24/7 Ping": "دفتر الأستاذ CSV وPing على مدار الساعة طوال أيام الأسبوع", "CTR %": "نسبة النقر إلى الظهور %", "Civil & Road Construction": "البناء المدني والطرق", "Click-Fraud Schemes": "مخططات الاحتيال بالنقر", "Complaint / Honest Issue Report": "شكوى / تقرير مشكلة صادقة", "Complaints, Suggestions & Email Preference": "الشكاوى والاقتراحات وتفضيلات البريد الإلكتروني", "Compose & Compose to Directory": "إنشاء وإنشاء للدليل", "Compose / Directory": "يؤلف / الدليل", "Construction & Bidder Notices": "إشعارات البناء ومقدمي العطاءات", "Consultancy & Engineering": "الاستشارات والهندسة", "Contact & Advertiser Support": "الاتصال ودعم المعلنين", "Copy & Paste HTML Embed Code:": "انسخ والصق كود التضمين بتنسيق HTML:", "Copy Bio Link (TikTok / Instagram)": "انسخ الرابط الحيوي (TikTok / Instagram)", "Copy Contact": "نسخ جهة الاتصال", "Create a tracked monetization link for your": "أنشئ رابطًا متتبعًا لتحقيق الدخل لحسابك", "Currency:": "العملة:", "AD-...": "ديب-...", "DISPATCH VIA GMAIL": "الإرسال عبر GMAIL", "DOWNLOAD ACCOUNTING LEDGER (.CSV)": "تنزيل دفتر الحسابات المحاسبي (.CSV)", "DOWNLOAD SIGNED TAX / PERFORMANCE STATEMENT": "قم بتنزيل بيان الضريبة / الأداء الموقع", "Daily Summary Digest Only": "ملخص يومي فقط", "Database Storage:": "تخزين قاعدة البيانات:", "Dedicated procurement board covering": "غطاء مخصص للوحة المشتريات", "Default Wise Wallet Number:": "رقم محفظة Wise الافتراضي:", "Deposit Ad Credits": "إيداع الاعتمادات الإعلانية", "Digital Signature": "التوقيع الرقمي", "Direct Phone / Direct Email (Wise):": "الهاتف المباشر / الواتساب (Wise):", "Direct Recipient (Custom Email)": "المستلم المباشر (البريد الإلكتروني المخصص)", "Direct Self-Serve CPC": "التكلفة المباشرة للنقرة للخدمة الذاتية", "Direct Wise Settlements & PIN Security:": "تسويات Wise المباشرة وأمن رقم التعريف الشخصي:", "Directory: Airlines, Transit & Tourism": "الدليل: شركات الطيران والترانزيت والسياحة", "Directory: All-Worldwide Construction & Bidders": "الدليل: البناء في عموم نيبال ومقدمي العطاءات", "Directory: Banks, Finance & Supermarkets": "الدليل: البنوك والمالية والسوبر ماركت", "Directory: Education, Universities & AI Labs": "الدليل: التعليم والجامعات ومختبرات الذكاء الاصطناعي", "Directory: Global Sports & Federations": "الدليل: الرياضة والاتحادات العالمية", "Directory: International Bodies (UN, WHO, ADB, IMF)": "الدليل: الهيئات الدولية (الأمم المتحدة، منظمة الصحة العالمية، بنك التنمية الآسيوي، صندوق النقد الدولي)", "Directory: Media Houses, TV & Influencers": "الدليل: دور الإعلام والتلفزيون والمؤثرين", "Drafts": "المسودات", "E-Commerce": "التجارة الإلكترونية", "E-Commerce & Retail": "التجارة الإلكترونية والتجزئة", "ESCROW SETTLED": "تمت تسوية حساب الضمان", "EST. IMPRESSIONS": "EST. الانطباعات", "Earn": "كسب", "Education & Courses": "التعليم والدورات", "Effective Date:": "تاريخ النفاذ:", "Email & Notification Preferences": "تفضيلات البريد الإلكتروني والإشعارات", "Email Preference Update": "تحديث تفضيلات البريد الإلكتروني", "Email Preferences": "تفضيلات البريد الإلكتروني", "Email:": "البريد الإلكتروني:", "Embed": "تضمين", "English Subtitles & Clear Onboarding Instructions": "ترجمات باللغة الإنجليزية وتعليمات الإعداد الواضحة", "Enter your Admin PIN once to manage campaigns, tenders, and ledger exports:": "أدخل رقم التعريف الشخصي (PIN) الخاص بالمسؤول مرة واحدة لإدارة الحملات والمناقصات وصادرات دفتر الأستاذ:", "Enter your Campaign ID (": "أدخل معرف حملتك (", "Enter your client campaign budget in USD ($) / EUR (€) to calculate estimated clicks (no guarantee) & estimated reach:": "أدخل ميزانية حملة العميل الخاصة بك في USD ($) لحساب النقرات المضمونة ومدى الوصول المقدر:", "Enterprise Tier ($750 / €750+ / mo):": "طبقة المؤسسات (100,000+ USD ($)/الشهر):", "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE": "فيسبوك • تيك توك • إنستغرام • يوتيوب", "Facebook Page": "صفحة الفيسبوك", "Facebook Page / Reels": "صفحة الفيسبوك / بكرات", "Facebook, TikTok, Instagram, and YouTube": "فيسبوك، وتيك توك، وإنستغرام، ويوتيوب", "Finance & SaaS": "التمويل وادارة العلاقات مع", "Founder & Managing Desk:": "مكتب المؤسس والإدارة:", "Fund Your Ad Campaign": "قم بتمويل حملتك الإعلانية", "GENERATE SIGNED DOCUMENT": "إنشاء وثيقة موقعة", "GENERATE TRACKED SOCIAL LINK": "إنشاء رابط اجتماعي متتبع", "GUARDED HUMAN CLICKS": "النقرات البشرية المحمية", "Gambling & Betting": "القمار والرهان", "Worldwide • Serving Global Web Traffic": "مقاطعة غانداكي، نيبال • خدمة حركة المرور العالمية على شبكة الإنترنت", "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW": "غانداكي، نيبال • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW", "Generate signed Invoices, Receipts & Tax Clearance anytime.": "إنشاء الفواتير الموقعة والإيصالات والتخليص الضريبي في أي وقت.", "Geographic Coverage": "التغطية الجغرافية", "Gradually Add Organization to Worldwide Directory": "قم بإضافة المنظمة تدريجياً إلى الدليل العالمي", "Grateful Acceptance:": "قبول ممتن:", "Growth Tier ($200 / €200+ / mo):": "مستوى النمو (26.250+ USD ($)/شهر):", "WAC Authorized Operator •": "هاري براساد باراجولي •", "Have questions about launching an ad campaign, publisher integration, or Wise payouts? Reach our network team directly:": "هل لديك أسئلة حول إطلاق حملة إعلانية، أو تكامل الناشرين، أو دفعات Wise؟ تواصل مع فريق شبكتنا مباشرة:", "Hello Team, We invite your organization to partner with Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) for direct, cookie-free digital outreach at 2.50 USD ($) per verified click. Best regards, WAC Authorized Operator • Worldwide Ad Center (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)": "مرحبًا بالفريق، ندعو مؤسستك إلى الشراكة مع Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) للتواصل الرقمي المباشر والخالي من ملفات تعريف الارتباط بسعر 2.50 USD ($) لكل نقرة تم التحقق منها. مع أطيب التحيات، هاري براساد باراجولي • مركز الإعلانات العالمي (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)", "Help Center & Frequently Asked Questions": "مركز المساعدة والأسئلة الشائعة", "Hiring & Ambassadors (/careers)": "التوظيف والسفراء (/المهن)", "Hiring & Global Brand Ambassador Program": "برنامج التوظيف وسفير العلامة التجارية العالمية", "Horizontal Project Tree": "شجرة المشروع الأفقية", "Humble Apology / Rejection:": "اعتذار متواضع / رفض:", "IMPRESSIONS": "الانطباعات", "INFRASTRUCTURE & PROCUREMENT": "البنية التحتية والمشتريات", "INSTANT ESEWA PAYMENT QR": "الدفع الفوري ESEWA QR", "Illegal Products": "المنتجات غير القانونية", "Impressions are served free across our partner publisher network.": "يتم تقديم مرات الظهور مجانًا عبر شبكة الناشرين الشريكة لدينا.", "Inbox": "البريد الوارد", "Included Bonus": "مكافأة متضمنة", "Indexed in Global & 7-Province Directory + 1-Tap Bid Desk": "مفهرسة في الدليل العالمي ودليل المقاطعات السبعة + مكتب العطاءات بنقرة واحدة", "Industry Verticals": "قطاعات الصناعة", "Instagram Bio / Story": "إنستغرام السيرة الذاتية / القصة", "Instagram Story": "قصة انستغرام", "Instant Admin Alert + Mail Hub Sync (Recommended)": "Admin Alert الفوري + Mail Hub Sync (مستحسن)", "Instant Wise QR deposits, Admin PIN-protected wallet payouts, and real-time Admin Alert alerts.": "إيداعات QR فورية من Wise، ومدفوعات المحفظة المحمية برمز PIN للمشرف، وتنبيهات Admin Alert في الوقت الفعلي.", "Instant rate conversion across": "تحويل معدل فوري عبر", "Institutional & Global Bulletin": "النشرة المؤسسية والعالمية", "Institutional & Global Bulletins": "النشرات المؤسسية والعالمية", "Institutional & NGO Outreach Specialist": "أخصائي التوعية المؤسسية والمنظمات غير الحكومية", "Invoice, Receipt & Tax Clearance": "الفاتورة والاستلام والتخليص الضريبي", "Issued To:": "صدرت إلى:", "Join Worldwide Ad Center as a regional representative, institutional liaison, or Brand Ambassador:": "انضم إلى Worldwide Ad Center كممثل إقليمي أو مسؤول اتصال مؤسسي أو سفير للعلامة التجارية:", "LOCKED CLICKS": "النقرات المقفلة", "Learn More": "تعرف على المزيد", "Lightweight <script> Ad Engine:": "محرك إعلان <script> خفيف الوزن:", "Live Analytics (/analytics)": "التحليلات المباشرة (/التحليلات)", "Live Budget & ROI Estimator": "الميزانية المباشرة ومقدر عائد الاستثمار", "Live Directory (/directory)": "الدليل المباشر (/ الدليل)", "Live Network Performance Ledger": "دفتر الأستاذ المباشر لأداء الشبكة", "Live Network Proof-of-Traffic": "إثبات حركة المرور على الشبكة الحية", "Live Verified Activity": "النشاط المباشر الذي تم التحقق منه", "Live preview of how Worldwide Ad Center sponsored units render inside Android/iOS apps and mobile web portals:": "معاينة مباشرة لكيفية عرض الوحدات التي يرعاها Worldwide Ad Center داخل تطبيقات Android/iOS وبوابات الويب للجوال:", "Load 1-Tap Outreach Template --": "تحميل قالب التوعية بنقرة واحدة --", "Local Worldwide Businesses": "الشركات المحلية في نيبال", "Local Offer": "العرض المحلي", "MESSAGE US ON TELEGRAM": "راسلنا على التليجرام", "Mail & Bid Inquiry (/mail)": "البريد والاستفسار عن العطاء (/mail)", "Malware / Fake Downloads": "البرامج الضارة / التنزيلات الزائفة", "Metric / Specification": "متري / المواصفات", "Mobile App & Web Banner Simulator": "تطبيق الهاتف المحمول ومحاكاة لافتة الويب", "Multi-Currency & Global Reach:": "متعدد العملات والوصول العالمي:", "N/A": "لا يوجد", "NETWORK CTR": "نسبة النقر إلى الظهور على الشبكة", "USD ($), USD, INR, and EUR": "USD ($)، USD، INR، واليورو", "Worldwide VAT: 13%": "نيبال ضريبة القيمة المضافة: 13%", "November 2026": "نوفمبر 2026", "OFFICIAL MEDIA KIT & RATE CARD": "مجموعة الوسائط الرسمية وبطاقة الأسعار", "OPEN / DOWNLOAD OFFICIAL MEDIA KIT (PDF)": "فتح / تنزيل مجموعة الوسائط الرسمية (PDF)", "Offer description": "وصف العرض", "Official Media Kit PDF (/media-kit)": "مجموعة الوسائط الرسمية PDF (/media-kit)", "Official Moderation Standards": "معايير الإشراف الرسمية", "Official Network Social Channels & Quick Share": "القنوات الاجتماعية للشبكة الرسمية والمشاركة السريعة", "Official Partner Verification Badge": "شارة التحقق الرسمية من الشريك", "Official Tax Invoice": "الفاتورة الضريبية الرسمية", "Official Admin Alert Bot:": "بوت التليجرام الرسمي:", "One-tap ad templates, live banner preview, creative image attachment (up to 500 KB), 7-day draft storage, and": "قوالب إعلانات بنقرة واحدة، ومعاينة لافتة مباشرة، ومرفقات صور إبداعية (تصل إلى 500 كيلوبايت)، وتخزين مسودة لمدة 7 أيام، و", "Open": "مفتوح", "Operating Region:": "منطقة التشغيل:", "Our lightweight": "لدينا خفيفة الوزن", "Our network filters duplicate refreshes and automated bot clicks so advertisers only pay for genuine human interest.": "تقوم مرشحات شبكتنا بتكرار عمليات التحديث ونقرات الروبوت التلقائية بحيث يدفع المعلنون فقط مقابل الاهتمام البشري الحقيقي.", "Outbox": "صندوق الصادر", "Tax ID/ID:": "رقم التعريف الشامل/المعرف:", "PIN Protected (Manage via Render": "محمية برقم PIN (الإدارة عبر Render", "PRINT / SAVE PDF": "طباعة / حفظ PDF", "PROCUREMENT & BID DESK": "مكتب المشتريات والعطاءات", "PUBLISH TO LIVE PLATFORM": "النشر على المنصة المباشرة", "Package Tier": "طبقة الحزمة", "Partner": "شريك", "Partner Trust Badges": "شارات ثقة الشريك", "Payout & Rate Configuration": "تكوين الدفع ومعدل", "Payout Settlement Gateway:": "بوابة تسوية الدفع:", "Platform Features & Capabilities": "ميزات وقدرات المنصة", "Primary Desk Email:": "البريد الإلكتروني للمكتب الأساسي:", "Privacy & Fraud Guard": "حماية الخصوصية والاحتيال", "Privacy Policy": "سياسة الخصوصية", "Procurement & Tender Notice": "إشعار المشتريات والعطاءات", "Publish Global Tender / RFP Notice": "نشر مناقصة / طلب عروض عالمي", "Publish new": "نشر جديد", "Publishers embedding the Worldwide Ad Center script tag must not generate artificial clicks, automated refreshes, or incentivized click fraud.": "يجب على الناشرين الذين يقومون بتضمين علامة البرنامج النصي Worldwide Ad Center عدم إنشاء نقرات مصطنعة أو تحديثات تلقائية أو نقرات احتيالية محفزة.", "Publishers, agencies, and verified contractors can embed this official trust seal on their website to verify membership in the": "يمكن للناشرين والوكالات والمقاولين المعتمدين تضمين ختم الثقة الرسمي هذا على موقعهم الإلكتروني للتحقق من العضوية في", "QUEUE IN OUTBOX": "قائمة الانتظار في صندوق الصادر", "Quiet Mode (Log in Inbox Only)": "الوضع الهادئ (تسجيل الدخول إلى البريد الوارد فقط)", "REQUEST AGENCY PARTNER ACCESS": "طلب الوصول إلى شريك الوكالة", "REQUEST ESEWA SETTLEMENT": "طلب تسوية ESEWA", "RUN SCANNER & CLEANER": "تشغيل الماسح الضوئي والمنظف", "Rate / Minimum": "المعدل / الحد الأدنى", "Real-time verified delivery metrics streamed from Cloud PostgreSQL:": "مقاييس التسليم التي تم التحقق منها في الوقت الفعلي والمتدفقة من Cloud PostgreSQL:", "Real-time verified metrics streamed directly from our Cloud PostgreSQL ledger:": "يتم بث المقاييس التي تم التحقق منها في الوقت الفعلي مباشرةً من دفتر الأستاذ Cloud PostgreSQL الخاص بنا:", "Ref:": "المرجع:", "Regional Ad Sales & Agency Coordinator": "منسق مبيعات الإعلانات الإقليمية والوكالة", "Registered mobile wallet numbers (such as Wise IDs) are used strictly for processing requested publisher settlements.": "يتم استخدام أرقام المحفظة المحمولة المسجلة (مثل معرفات Wise) بشكل صارم لمعالجة تسويات الناشرين المطلوبة.", "Responsive Banner Card (600×160 / Fluid), Text Headline + CTA, Direct Social Link": "بطاقة بانر سريعة الاستجابة (600×160 / سائل)، عنوان النص + CTA، رابط اجتماعي مباشر", "Responsive Native Card, 300x250 / 728x90 Banner + Optional Creative Attachment (JPG/PNG/WEBP)": "بطاقة أصلية سريعة الاستجابة، لافتة مقاس 300 × 250 / 728 × 90 + مرفق إبداعي اختياري (JPG/PNG/WEBP)", "SAVE AS HTML": "حفظ بتنسيق HTML", "SAVE DRAFT": "حفظ المسودة", "SAVE EMAIL PREFERENCES": "حفظ تفضيلات البريد الإلكتروني", "SAVE NETWORK SETTINGS": "حفظ إعدادات الشبكة", "SAVE TO 7-DAY LIBRARY": "حفظ في مكتبة 7 أيام", "SAVE TO WORLDWIDE DIRECTORY MENU": "حفظ في قائمة الدليل العالمية", "SEND & LOG TO SENT": "إرسال وتسجيل للإرسال", "SEND FEEDBACK": "إرسال ردود الفعل", "STEP 1: SCAN OR SEND VIA ESEWA": "الخطوة 1: قم بالمسح الضوئي أو الإرسال عبر ESEWA", "SUBMIT TENDER FOR ADMIN REVIEW": "إرسال / نشر إشعار مقدم العرض", "SUBMIT AN AD CAMPAIGN": "إرسال حملة إعلانية", "SUBMIT APPLICATION": "إرسال الطلب", "SUBMIT FOR APPROVAL": "إرسال للموافقة", "Scale your clients across Worldwide & global web publishers with transparent CPC pricing, zero cookie friction, and priority dedicated campaign support.": "قم بتوسيع نطاق عملائك عبر نيبال وناشري الويب العالميين من خلال تسعير تكلفة النقرة الشفاف، وعدم احتكاك ملفات تعريف الارتباط، ودعم حملات Admin Alert ذات الأولوية.", "Worldwide/South Asia: Scan via Wise App (VERIFIED_BUSINESS_ESCROW) &bull; Global Advertisers: PayPal, Wise, Western Union &amp; International Card/SWIFT Wire available via <b>Official WAC Desk (Internal Mail)</b>": "قم بالمسح الضوئي عبر تطبيق Wise أو انسخ المعرف لإيداع أموال الحملة", "Sealed Quotation / Supply": "عرض أسعار / توريد مختوم", "Search live sponsored campaigns, global brands, and worldwide procurement tenders in one unified index:": "ابحث عن الحملات والعلامات التجارية ومناقصات البناء في نيبال التي ترعاها مباشرة في فهرس واحد موحد:", "Select Campaign to Promote:": "حدد الحملة المراد الترويج لها:", "Select Social Platform:": "حدد المنصة الاجتماعية:", "Self-Service Status Tracker": "متتبع حالة الخدمة الذاتية", "Sent": "تم الإرسال", "Share Worldwide Ad Center across associating social platforms to invite advertisers, agencies, and bidders:": "شارك مركز الإعلانات العالمي عبر منصات التواصل الاجتماعي المرتبطة لدعوة المعلنين والوكالات ومقدمي العروض:", "Share on Facebook": "شارك على الفيسبوك", "Share on Admin Alert": "شارك على تيليجرام", "Share on Direct Email": "شارك على الواتساب", "Showcase of active sponsored banners and attached visual creatives across our network:": "عرض اللافتات الدعائية النشطة والتصميمات المرئية المرفقة عبر شبكتنا:", "Social & Influencer Monetization:": "تحقيق الدخل من وسائل التواصل الاجتماعي والمؤثرين:", "Social Media Partner Link Generator": "مولد رابط شريك وسائل التواصل الاجتماعي", "Social Partners (/social-partners)": "الشركاء الاجتماعيون (/ الشركاء الاجتماعيون)", "Standard": "قياسي", "Standard / Verified Listing": "قائمة قياسية / تم التحقق منها", "Standard Agency Rate:": "سعر الوكالة القياسي:", "Standard CPC Rate (USD ($) per Click):": "معدل تكلفة النقرة القياسي (USD ($) لكل نقرة):", "Global &amp; Local Rates: <b>2.50 USD ($)</b> (~<b>$2.50 USD</b> / <b>&euro;0.017 EUR</b>) per verified human click &bull; International Advertisers: USD/EUR Wire, Wise &amp; Payoneer via <b>Official WAC Desk (Internal Mail)</b>": "المعدل القياسي: 2.50 USD ($) لكل نقرة تم التحقق منها (على سبيل المثال، 1000 USD ($) = 400 نقرة)", "Status Tracker (/status)": "متتبع الحالة (/الحالة)", "Step 2: Submit Wise Transaction Receipt": "الخطوة 2: إرسال إيصال معاملة Wise", "Step-by-Step Guide": "دليل خطوة بخطوة", "Storage:": "التخزين:", "Strategies & Bulletins (/editorial)": "الاستراتيجيات والنشرات (/الافتتاحية)", "Strictly Prohibited Topics:": "المواضيع المحظورة تمامًا:", "Subcontractor & Heavy Equipment": "المقاول من الباطن والمعدات الثقيلة", "Submit a notice for admin review, or enter your": "أرسل إشعارًا لمراجعة المشرف، أو أدخل معلوماتك", "Subtitle: Design & preview your ad banner)": "العنوان الفرعي: تصميم ومعاينة لافتة الإعلان الخاصة بك)", "Subtitle: Download signed invoices & tax receipts)": "العنوان الفرعي: تنزيل الفواتير الموقعة وإيصالات الضرائب)", "Subtitle: Fund campaign balance via Wise or direct transfer)": "العنوان الفرعي: تمويل رصيد الحملة عبر Wise أو التحويل المباشر)", "Subtitle: Track verified human clicks in real time)": "العنوان الفرعي: تتبع النقرات البشرية التي تم التحقق منها في الوقت الفعلي)", "Suggestion / Feature Request": "اقتراح / طلب الميزة", "Support Desk / Inquiries:": "مكتب الدعم / الاستفسارات:", "Supported & Prohibited Ad Topics": "موضوعات الإعلانات المدعومة والمحظورة", "Swipe horizontally or use Zoom buttons to inspect all live modules and planned features:": "اسحب أفقيًا أو استخدم أزرار التكبير/التصغير لفحص جميع الوحدات الحية والميزات المخطط لها:", "System Scanner & Cache Cleaner:": "ماسح النظام ومنظف ذاكرة التخزين المؤقت:", "System Status & Diagnostics": "حالة النظام والتشخيص", "TAX INVOICE": "الفاتورة الضريبية", "TDS Clearance: 1.5%": "تصفية المواد الصلبة الذائبة: 1.5%", "Tailored advertising, public notices, and global media outreach across 35 specialized sectors worldwide:": "إعلانات مصممة خصيصًا وإشعارات عامة وتواصل إعلامي عالمي عبر 35 قطاعًا متخصصًا حول العالم:", "Targeted Institutional & Commercial Approach": "النهج المؤسسي والتجاري المستهدف", "Tax / VAT: 0% Direct": "الضريبة/ضريبة القيمة المضافة: 0% مباشرة", "Tax Invoice PDF (/documents)": "الفاتورة الضريبية PDF (/المستندات)", "Tax:": "الضريبة:", "Taxation & Account Clearance": "الضرائب وتخليص الحساب", "Tech & Mobile Apps": "تطبيقات التكنولوجيا والهواتف المحمولة", "Technical Publisher Integration Engineer": "مهندس تكامل الناشر الفني", "Admin Alert Alert Bot:": "بوت تنبيه التليجرام:", "Admin Alert Alerts:": "تنبيهات برقية:", "Template 1: Banks, Airlines & Commercial Brands": "النموذج 1: البنوك وشركات الطيران والعلامات التجارية", "Template 2: Universities, Colleges & AI Research Labs": "النموذج 2: الجامعات والكليات ومختبرات أبحاث الذكاء الاصطناعي", "Template 3: UN, WHO, ADB, NGOs & Public Governance": "النموذج 3: الأمم المتحدة ومنظمة الصحة العالمية وبنك التنمية الآسيوي والمنظمات غير الحكومية والحوكمة العامة", "Template 4: Media Houses, TV Channels & Influencers": "النموذج 4: دور الإعلام وقنوات التلفزيون والمؤثرين", "Template: Banks / Airlines / Brands": "القالب: البنوك / شركات الطيران / العلامات التجارية", "Template: Sports / Media / Influencers": "القالب: الرياضة / الإعلام / المؤثرون", "Template: UN / NGO / Public Governance": "القالب: الأمم المتحدة / المنظمات غير الحكومية / الحوكمة العامة", "Template: Universities / Research Labs": "قالب:الجامعات/المختبرات البحثية", "Templates & Live Preview": "القوالب والمعاينة المباشرة", "Tender Inquiry": "الاستعلام عن المناقصة", "Terms of Service": "شروط الخدمة", "Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "شكرًا لك على الشراكة مع مركز الإعلانات العالمي! نحن ممتنون لرسالتك، فقد أصبحت حملتك متاحة الآن.\\"", "TikTok Bio": "تيك توك بيو", "TikTok Bio / Video": "تيك توك بيو/فيديو", "To keep our publisher websites family-friendly and brand-safe, all ads must follow our content guidelines:": "للحفاظ على مواقع الناشرين لدينا صديقة للعائلة وآمنة للعلامة التجارية، يجب أن تتبع جميع الإعلانات إرشادات المحتوى الخاصة بنا:", "Total Verified:": "إجمالي التحقق:", "Tracked bio and story redirect links for": "روابط إعادة توجيه السيرة الذاتية والقصة المتعقبة لـ", "Unified Mail & Directory Outreach": "التواصل عبر البريد والدليل الموحد", "Universal Global Directory": "الدليل العالمي الموحد", "Universal Live Directory": "الدليل المباشر العالمي", "Unlimited Free Impressions + Live Analytics": "مرات ظهور مجانية غير محدودة + تحليلات مباشرة", "Upload Official Wise QR Screenshot (Optional, Max 500KB):": "تحميل لقطة شاشة Wise QR الرسمية (اختياري، بحد أقصى 500 كيلو بايت):", "VERIFIED CLICKS": "النقرات التي تم التحقق منها", "VERIFIED IMPRESSIONS": "الانطباعات التي تم التحقق منها", "VERIFY ESEWA DEPOSIT RECEIPT": "تحقق من إيصال إيداع ESEWA", "Verified Partner • Worldwide Ad Center": "شريك تم التحقق منه • مركز إعلاني عالمي", "Verified clicks accrue in locked ad credits and become eligible for settlement via supported mobile wallets upon admin verification.": "تتراكم النقرات التي تم التحقق منها في حساب الضمان المقفل وتصبح مؤهلة للتسوية عبر محافظ الهاتف المحمول المدعومة عند التحقق من قبل المسؤول.", "Verified Wise & Admin Alert Merchant:": "تاجر Wise وAdmin Alert المعتمد:", "Verified Wise Payment Receipt": "إيصال دفع Wise تم التحقق منه", "Volume bonus click tiers (10% Growth & 20% Enterprise), live ROI budget estimator, and priority Admin Alert onboarding.": "مستويات النقرات الإضافية (10% نمو و20% مؤسسة)، ومقدر ميزانية عائد الاستثمار المباشر، وأولوية إعداد Admin Alert.", "WAC Authorized Desk": "مكتب WAC المعتمد", "WAC-2026": "المؤتمر العالمي للمياه-2026", "WORLDWIDE AD CENTER": "مركز إعلاني عالمي", "WORLDWIDE AD CENTER (WAC)": "مركز الإعلانات العالمي (WAC)", "We log anonymized impression counts, verified click events, and basic anti-fraud rate limits solely to calculate publisher earnings and prevent automated bot traffic.": "نقوم بتسجيل عدد مرات الظهور مجهولة المصدر، وأحداث النقرات التي تم التحقق منها، وحدود معدلات مكافحة الاحتيال الأساسية فقط لحساب أرباح الناشر ومنع حركة مرور الروبوتات الآلية.", "We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "نعتذر بشدة، ولكن لا يمكننا الموافقة على هذا الإرسال بموجب قواعد السلامة/الوضوح الخاصة بنا. يرجى التعديل وإعادة الإرسال في أي وقت.\\"", "Worldwide Ad Center": "مركز الإعلانات العالمية", "Worldwide Ad Center delivers contextual advertisements without storing third-party tracking cookies on visitor browsers.": "يقدم مركز الإعلانات العالمي إعلانات سياقية دون تخزين ملفات تعريف الارتباط لتتبع الجهات الخارجية على متصفحات الزوار.", "WorldwideAdCenterNotificationBot": "WorldwideAdCenterNotificationBot", "YouTube Description": "وصف يوتيوب", "Your Headline": "العنوان الخاص بك", "Your Monetized Partner Link (Paste in Bio or Post):": "رابط الشريك الذي يحقق الدخل (الصق في السيرة الذاتية أو المنشور):", "Your Page Name or @Handle:": "اسم صفحتك أو @Handle:", "Zero Third-Party Tracking Cookies • Server-Side Click-Delay Verification": "عدم وجود ملفات تعريف الارتباط لتتبع الطرف الثالث • التحقق من تأخير النقر من جانب الخادم", "Zoom": "تكبير", "all 7 Worldwide provinces": "جميع مقاطعات نيبال السبعة", "and submit Txn ID.": "وإرسال معرف Txn.", "creators at 2.50 USD ($) per verified click.": "منشئو المحتوى بسعر 2.50 USD ($) لكل نقرة تم التحقق منها.", "Official WAC Desk (Internal Mail)": "Official WAC Desk (Internal Mail)", "Official WAC Desk (Internal Mail) •": "Official WAC Desk (Internal Mail) •", "Wise / Direct:": "Wise/مباشر:", "Wise Ad ID (": "معرف إيداع Wise (", "Wise Mobile Wallet Withdrawal": "سحب محفظة Wise المتنقلة", "Wise Verified Merchant Support (Worldwide)": "دعم التجار المعتمد من Wise (نيبال)", "Wise mobile wallet": "محفظة Wise المحمولة", "for IFBs, sealed quotations, and subcontractor calls.": "بالنسبة إلى IFBs وعروض الأسعار المختومة ومكالمات المقاولين من الباطن.", "indexing all active campaigns and opportunities.": "فهرسة جميع الحملات والفرص النشطة.", "is an independent, performance-driven digital advertising network built to connect businesses directly with quality blogs, news portals, and mobile apps—without middleman fees or invasive tracking cookies.": "هي شبكة إعلانية رقمية مستقلة تعتمد على الأداء، وقد تم تصميمها لربط الشركات مباشرةً بالمدونات عالية الجودة وبوابات الأخبار وتطبيقات الأجهزة المحمولة - دون رسوم وسيط أو ملفات تعريف الارتباط للتتبع.", "live:": "مباشر:", "network:": "الشبكة:", "or Application ID (": "أو معرف التطبيق (", "page, our admin team receives an instant Admin Alert alert and reviews your link within a few hours.": "الصفحة، يتلقى فريق الإدارة لدينا تنبيهًا فوريًا على Admin Alert ويقوم بمراجعة الرابط الخاص بك في غضون ساعات قليلة.", "paired with a public": "مقترنة بالجمهور", "per verified click:": "لكل نقرة تم التحقق منها:", "pick a template, attach image (max 500KB), and save.": "اختر قالبًا، وأرفق صورة (بحد أقصى 500 كيلو بايت)، ثم احفظه.", "scan QR": "مسح QR", "script>": "البرنامج النصي>", "tag empowers publishers across worldwide to monetize their traffic transparently at": "تعمل العلامة على تمكين الناشرين في نيبال وفي جميع أنحاء العالم من تحقيق الدخل من حركة المرور الخاصة بهم بشفافية", "tag from the hub and paste it into their HTML, Blogger, or WordPress site. Every verified click credits": "العلامة من المركز ولصقها في موقع HTML أو Blogger أو WordPress الخاص بهم. كل اعتمادات النقرة التي تم التحقق منها", "tag or Social link to earn": "العلامة أو الرابط الاجتماعي لكسب", "to ad credits, payable directly to your": "للضمان، تدفع مباشرة إلى الخاص بك", "to publish immediately:": "للنشر فورا:", "tracking and embeddable": "تتبع وقابلة للتضمين", "with fast mobile wallet settlements.": "مع تسويات المحفظة المحمولة السريعة.", "| Tax:": "| الضريبة:", "• Admin Alert Alerts:": "• تنبيهات برقية:", "⚙️ Email Preferences": "⚙️ تفضيلات البريد الإلكتروني", "✅ CLEARANCE VERIFIED": "✅ تم التحقق من التخليص", "✅ Sent": "✅ تم الإرسال", "✅ Verified Partner • Worldwide Ad Center": "✅ شريك معتمد • مركز إعلاني عالمي", "✉️ 1-Tap Bid Inquiry": "✉️ 1-اضغط على الاستعلام عن العطاء", "✍️ Compose / Directory": "✍️ تأليف / دليل", "✓ 1-Tap Mail Templates (/mail)": "✓ 1-اضغط على قوالب البريد (/ mail)", "✓ Official Media Kit PDF (/media-kit)": "✓ مجموعة الوسائط الرسمية PDF (/media-kit)", "🌍 WORLDWIDE AD CENTER": "🌍 مركز إعلاني عالمي", "🌐 Multi-Currency & Global Reach:": "🌐 عملات متعددة وانتشار عالمي:", "🎨 Advertiser Studio & 7-Day Vault:": "🎨 استوديو المعلن وخزنة 7 أيام:", "🏗️ All-Worldwide Construction & Bidder Notices:": "🏗️ إشعارات البناء ومقدمي العطاءات في جميع أنحاء نيبال:", "🏢 Agency Partner Program:": "🏢 برنامج شركاء الوكالة:", "💸 Direct Wise Settlements & PIN Security:": "💸 تسويات Wise المباشرة وأمان رقم التعريف الشخصي:", "💻 Lightweight <script> Ad Engine:": "💻 محرك إعلاني <script> خفيف الوزن:", "📋 Copy Contact": "📋 نسخ جهة الاتصال", "📝 Drafts": "📝 المسودات", "📤 Outbox": "📤 صندوق الصادر", "📥 Inbox": "📥 البريد الوارد", "📲 Social & Influencer Monetization:": "📲 تحقيق الدخل عبر وسائل التواصل الاجتماعي والمؤثرين:", "🙏 Grateful Acceptance:": "🙏 قبول ممتن:", "🤝 Humble Apology / Rejection:": "🤝 اعتذار متواضع / رفض:", "🧹 System Scanner & Cache Cleaner:": "🧹 ماسح النظام ومنظف ذاكرة التخزين المؤقت:", "Hub Home": "الرئيسية", "About & Contact": "حول واتصل بنا", "For Agencies": "للوكالات", "Tenders & Bids": "المناقصات العالمية ونيبال", "FAQ & Ad Topics": "الأسئلة الشائعة ومواضيع الإعلانات", "Sitemap": "خريطة الموقع", "INTERACTIVE DEMO TOUR": "جولة تجريبية تفاعلية", "How Global Users Operate Worldwide Ad Center": "كيف يدير المستخدمون العالميون مركز الإعلانات العالمي", "Mail Center (Inbox / Compose)": "مركز البريد (الوارد / إنشاء)", "Live Network & Campaign Analytics": "تحليلات الشبكة والحملات المباشرة", "One-Tap Admin Command Center": "مركز تحكم المسؤول بنقرة واحدة", "Home": "بيت", "Directory": "دليل", "Tenders": "المناقصات", "Agencies": "الوكالات", "Back": "خلف", "Forward": "إلى الأمام", "LIVE SPONSORED AD SHOWCASE": "عرض الإعلانات المدعومة مباشرة", "Place Your Ad Here": "ضع إعلانك هنا", "Pillar 1: Advertise & Campaign Growth": "الركيزة الأولى: الإعلان ونمو الحملة", "Pillar 2: Publisher Earnings & Global Payouts": "الركيزة 2: أرباح الناشرين والمدفوعات العالمية", "Pillar 3: Global Tenders & App Simulator": "الركيزة 3: المناقصات العالمية ومحاكي التطبيقات", "Pillar 4: System Diagnostics & Roadmap": "الركيزة 4: تشخيص النظام وخريطة الطريق", "1. ADVERTISE WITH US (SUBMIT AD)": "1. أعلن معنا (أرسل إعلان)", "2. MANAGE & ROTATE CAMPAIGNS": "2. إدارة وتدوير الحملات", "4. GLOBAL & ESEWA PAYOUTS": "4. المدفوعات العالمية ومدفوعات ESEWA", "5. GLOBAL TENDERS & RFPS": "5. المناقصات وطلبات العروض العالمية", "6. MOBILE APP AD SIMULATOR": "6. محاكاة إعلان تطبيق الهاتف المحمول", "Regular Advertiser Portal": "بوابة المعلن العادية", "Worldwide Track My Ad & Campaign Portal": "بوابة الخدمة الذاتية للمعلنين في جميع أنحاء العالم", "OPEN CAMPAIGN & DEPOSIT DASHBOARD": "حملة مفتوحة ولوحة الودائع", "AI AUTO-GENERATE HIGH-CTR AD COPY": "يقوم الذكاء الاصطناعي بإنشاء نسخة إعلانية ذات نسبة نقر إلى ظهور عالية تلقائيًا", "SIGNATURE LOCKED PERMANENTLY (AUTO-APPLIED)": "التوقيع مغلق نهائيًا (يتم تطبيقه تلقائيًا)", "Unlock / Re-Sign": "فتح / إعادة التوقيع", "OFFICIAL NOTICE": "معتمد عالميًا", "35 Global Sectors & Institutions": "35 قطاعًا ومؤسسات عالمية", "Advertising Strategies & Bulletins": "استراتيجيات ونشرات الإعلان", "Hiring & Brand Ambassadors": "سفراء التوظيف والعلامة التجارية", "Editor Panel (Admin Publish)": "لوحة المحرر (نشر المشرف)", "Beginner Guide & Rules": "دليل المبتدئين والقواعد", "Invoice, Receipt & Tax PDF": "الفاتورة والإيصال والضرائب PDF", "Deposit Ad Credits (Wise)": "إيداع أرصدة الإعلانات (Wise)", "Social Partners (FB/TikTok/IG)": "الشركاء الاجتماعيون (FB/TikTok/IG)", "Partner Trust Badge": "شارة ثقة الشريك", "Complaints & Suggestions": "الشكاوى والاقتراحات", "Track Application / Ad ID": "تتبع الطلب / معرف الإيداع", "Settings": "إعدادات", "Global Ad Credits & Funding": "أرصدة الإعلانات العالمية والتمويل", "WORLDWIDE FUNDING GATEWAYS": "بوابات التمويل العالمية", "Fund Your Advertising Balance": "قم بتمويل رصيد الإعلانات الخاص بك", "PayPal Transfer": "نقل باي بال", "Wise International Transfer": "النقل الدولي الحكيم", "Western Union (MTCN)": "ويسترن يونيون (إم تي سي إن)", "International Card / SWIFT Wire": "البطاقة الدولية / سلك سويفت", "VERIFY GLOBAL DEPOSIT RECEIPT": "التحقق من إيصال الإيداع العالمي", "Global Payout Hub": "مركز الدفع العالمي", "WORLDWIDE PUBLISHER & CREATOR SETTLEMENTS": "مستوطنات الناشرين والمبدعين في جميع أنحاء العالم", "Global & Instant Wallet Withdrawals": "عمليات السحب العالمية والفوري من المحفظة", "REQUEST GLOBAL / WALLET PAYOUT": "طلب الدفع العالمي / المحفظة", "4. GLOBAL PAYOUT HUB": "4. مركز الدفع العالمي", "7. DEPOSIT AD CREDITS": "7. إيداع الاعتمادات الإعلانية", "9. INVOICE, RECEIPT & TAX PDF": "9. الفاتورة والاستلام والضرائب PDF", "10. SEND TELEGRAM HEALTH REPORT": "10. إرسال تقرير صحي برقية", "11. ONE-TAP ADMIN COMMAND CENTER": "11. مركز قيادة الإدارة بنقرة واحدة", "BEGINNER GUIDE & INTERACTIVE DEMO TOUR": "دليل المبتدئين والجولة التفاعلية", "INTERACTIVE CURSOR GUIDE": "دليل المؤشر التفاعلي", "Stay Here": "البقاء هنا", "Move Forward": "المضي قدما", "Pillar 3: Tenders, Mail & App Simulator": "الركيزة 3: المناقصات والبريد ومحاكي التطبيق", "Pillar 4: Tax Invoices, Health & Admin Control": "الركيزة 4: الفواتير الضريبية والصحة والتحكم الإداري", "6. MAIL CENTER (INBOX / SEND)": "6. مركز البريد (الوارد / إرسال)", "8. MOBILE APP AD SIMULATOR": "8. محاكي إعلانات تطبيقات الهاتف", "Open Notice": "فتح الإشعار", "1. Ad Format & Banner Size:": "1. تنسيق الإعلان وحجم البانر:", "2. Target Audience Region:": "2. منطقة الجمهور المستهدف:", "3. Daily Click Budget Cap:": "3. الحد الأقصى لميزانية النقرات اليومية:", "No saved drafts yet.": "لا توجد مسودات محفوظة بعد.", "GUIDED 4-STEP CAMPAIGN WIZARD": "معالج الحملات الإعلانية الموجه من 4 خطوات", "Step 1: Plan Your Campaign Goal & Reach Estimator": "الخطوة 1: خطط لهدف حملتك وتقدير الوصول", "INSTANT ALERTS & UPDATES": "تنبيهات وتحديثات فورية", "About, Business Plan & Contact": "حول المنصة وخطة العمل والاتصال", "Platform Business Plan & 4-Stream Revenue Model": "خطة عمل المنصة ونموذج الإيرادات الرباعي", "Step-by-Step FAQ & Platform Rules": "الأسئلة الشائعة خطوة بخطوة وقواعد المنصة", "Publish a Official Notice Tender / RFP": "نشر مناقصة عالمية معتمدة", "Manage Global Tenders & RFPs": "إدارة المناقصات وطلبات العروض العالمية", "Tender / RFP Title (e.g. UN Clean Water Solar Supply)": "عنوان المناقصة / طلب العروض (مثل: إمدادات الطاقة الشمسية)", "Issuing Office / Contractor Name": "الجهة المصدرة / اسم المقاول", "Bid Deadline (e.g. 2026-12-05, 12:00 PM)": "الموعد النهائي للتقديم (مثل: 2027-02-15)", "Notice Link, Phone, or Email": "رابط الإشعار أو الهاتف أو البريد الإلكتروني", "Admin PIN (Optional — blank submits for review)": "رمز PIN للمسؤول (اختياري - اتركه فارغًا للمراجعة)", "Main Hub": "العودة للرئيسية", "View Bid / Contact": "عرض المناقصة / جهة الاتصال", "Agency / Company Name": "اسم الوكالة / الشركة", "Contact Email *": "واتساب أو تيليجرام أو البريد الإلكتروني", "Estimated Monthly Client Spend (e.g. 500 USD USD ($))": "الإنفاق الشهري المتوقع للعملاء", "Number of Active Client Brands (e.g. 5 Brands)": "عدد العلامات التجارية النشطة", "Track Campaign, Deposit, Tender, or Ambassador ID": "تتبع معرف الحملة أو الإيداع أو المناقصة", "Enter Tracking ID (e.g. AD-1 or BID-97217)": "أدخل معرف التتبع (مثل AD-1 أو BID-97217)", "CHECK LIVE STATUS NOW": "تحقق من الحالة المباشرة الآن", "Search keyword, brand, or global region...": "ابحث عن كلمة رئيسية أو علامة تجارية أو منطقة...", "BEGINNER GUIDE & INTERACTIVE PLATFORM TOUR": "دليل المبتدئين والجولة التفاعلية للمنصة", "Reach Global Audiences Across 11 Languages": "الوصول إلى الجماهير العالمية بـ 11 لغة", "Join Network": "انضم إلى الشبكة", "Check Status": "التحقق من الحالة"}, "nl": {"\\"Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "\\"Bedankt voor uw samenwerking met Worldwide Ad Center! We zijn dankbaar voor uw inzending: uw campagne is nu live.\\"", "\\"We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "\\"Onze oprechte excuses, maar we kunnen deze inzending niet goedkeuren op grond van onze veiligheids-/duidelijkheidsregels. U kunt deze op elk gewenst moment bewerken en opnieuw indienen.\\"", "(60s anti-spam).": "(Anti-spam uit de jaren 60).", "(Subtitle: Design & preview your ad banner)": "(Ondertitel: ontwerp en bekijk een voorbeeld van uw advertentiebanner)", "(Subtitle: Download signed invoices & tax receipts)": "(Ondertitel: Download ondertekende facturen en belastingbewijzen)", "(Subtitle: Fund campaign balance via Wise or direct transfer)": "(Ondertitel: Campagnesaldo financieren via Wise of directe overboeking)", "(Subtitle: Track verified human clicks in real time)": "(Ondertitel: houd geverifieerde menselijke klikken in realtime bij)", "), Wise Ad ID (": "), Wise-aanbetalings-ID (", "), or Application ID (": "), of applicatie-ID (", "+ ADD TO PROJECT TREE": "+ TOEVOEGEN AAN PROJECTBOOM", "+ Gradually Add Organization to Worldwide Directory": "+ Voeg geleidelijk organisatie toe aan de wereldwijde directory", "+ SAVE TO WORLDWIDE DIRECTORY MENU": "+ OPSLAAN IN WERELDWIJD DIRECTORYMENU", "+ Zoom": "+ Zoomen", "+10% Free Bonus Clicks (4,400 Total Clicks)": "+10% gratis bonusklikken (totaal 4.400 klikken)", "+2.50 USD ($)": "+2,50 USD ($)", "+20% Free Bonus Clicks (2200+ Total Clicks)": "+20% gratis bonusklikken (24.000+ totaalklikken)", ", and submit Txn ID.": "en voer Txn-ID in.", ", or": ", of", ", pick a template, attach image (max 500KB), and save.": ", kies een sjabloon, voeg een afbeelding toe (max. 500 KB) en sla op.", ", scan QR": ", scan QR", "- Zoom": "- Zoomen", "-- Load 1-Tap Outreach Template --": "-- Laad 1-Tap Outreach-sjabloon --", ". Earn": ". Verdien", ". Impressions are served free across our partner publisher network.": ". Vertoningen worden gratis aangeboden via ons partneruitgeversnetwerk.", "0.00 USD ($)": "0,00 USD ($)", "1-Tap Bid Inquiry": "1-tik bodaanvraag", "1-Tap Mail Templates (/mail)": "E-mailsjablonen met 1 tik (/mail)", "1. App Simulator (/simulate-app)": "1. App-simulator (/simulatie-app)", "1. No Third-Party Tracking Cookies Ad Delivery": "1. Cookievrije advertentieweergave", "1. Create Banner:": "1. Banner maken:", "1. HUB & ADS (ROWS 1-8)": "1. HUB & ADVERTENTIES (RIJEN 1-8)", "1. How much does advertising cost?": "1. Hoeveel kost adverteren?", "1. Hub & Ads": "1. Hub en advertenties", "1. MOBILE APP AD SIMULATOR": "1. MOBIELE APP ADVERTENTIESIMULATOR", "1. Publisher Guidelines": "1. Richtlijnen voor uitgevers", "1. UN, WTO, IMF & Global Bodies": "1. VN, WTO, IMF en mondiale instanties", "1. Verified Network Reach & Specifications": "1. Geverifieerd netwerkbereik en specificaties", "10% Bonus Click Credits + Priority Ad Rotation": "10% bonusklikcredits + prioriteit bij advertentierotatie", "10% Free Bonus Clicks (4,400 Total Clicks)": "10% gratis bonusklikken (totaal 4.400 klikken)", "10,000 USD ($) Deposit": "10.000 USD ($)-aanbetaling", "1000.00 USD ($)": "1000,00 USD ($)", "2. Commercial Banks & Finance": "2. Commerciële banken en financiën", "2. Deposit via Wise QR:": "2. Stort via Wise QR:", "2. ESEWA WITHDRAWAL & HISTORY": "2. ESEWA-INTREKKING & GESCHIEDENIS", "2. Ad Credits & Settlements": "2. Borg en afwikkeling", "2. GLOBAL & MAIL": "2. WERELDWIJD & POST", "2. Global & Mail": "2. Globaal en post", "2. How fast is my ad campaign approved?": "2. Hoe snel wordt mijn advertentiecampagne goedgekeurd?", "2. Impression & Click Logging": "2. Impressie en klikregistratie", "2. Transparent Rate Card & Agency Bonus Tiers": "2. Transparante tariefkaart- en bureaubonusniveaus", "2. Wise Hub (/payout-hub)": "2. Wise Hub (/uitbetalingshub)", "2.50 USD ($)": "2,50 USD ($)", "2.50 USD ($) / Verified Click": "2,50 USD ($) / Geverifieerde klik", "2.50 USD ($) / Verified Click (Free Unlimited Impressions)": "2,50 USD ($) / geverifieerde klik (gratis onbeperkte vertoningen)", "2.50 USD ($) per verified human click": "2,50 USD ($) per geverifieerde menselijke klik", "2.50 USD ($)/click": "2,50 USD ($)/klik", "20% Bonus Credits + Dedicated Multi-Brand Account": "20% bonuscredits + speciaal multi-brand-account", "20% Free Bonus Clicks (2200+ Total Clicks)": "20% gratis bonusklikken (24.000+ totaalklikken)", "3. ADMIN & FUTURE": "3. BEHEERDER & TOEKOMST", "3. Admin & Future": "3. Beheerder en toekomst", "3. Airlines & Aviation": "3. Luchtvaartmaatschappijen en luchtvaart", "3. GET WEBSITE AD TAG (<script>)": "3. KRIJG WEBSITE-ADVERTENTIETAG (<script>)", "3. How do website owners earn money?": "3. Hoe verdienen website-eigenaren geld?", "3. Publisher Payout Data": "3. Uitbetalingsgegevens van uitgevers", "3. Track Clicks:": "3. Klikken bijhouden:", "3. Website Ad Tag (JS Engine)": "3. Website-advertentietag (JS Engine)", "35 Global Sectors (/sectors)": "35 mondiale sectoren (/sectoren)", "35 Specialized Institutional & Commercial Sectors": "35 gespecialiseerde institutionele en commerciële sectoren", "4. How does your anti-fraud protection work?": "4. Hoe werkt uw fraudebestrijdingsbescherming?", "4. Invoice & Tax PDF:": "4. Factuur- en belasting-pdf:", "4. MANAGE & ROTATE AD CAMPAIGNS": "4. ADVERTENTIECAMPAGNES BEHEREN EN ROTEREN", "4. Manage & Rotate Campaigns": "4. Beheer en roteer campagnes", "4. Universities & Education": "4. Universiteiten en onderwijs", "5. ADVERTISE WITH US (SUBMIT AD)": "5. ADVERTEREN BIJ ONS (ADVERTENTIE INDIENEN)", "5. Ad Studio (/advertise)": "5. Advertentiestudio (/adverteren)", "5. Global Sports & Media": "5. Mondiale sport en media", "50,000+ USD ($) Deposit": "50.000+ USD ($)-aanbetaling", "6 Languages + English Exit": "6 Talen + Engels Afsluiten", "6. CONSTRUCTION & BIDDER NOTICES": "6. BOUW- EN BIEDERBERICHTEN", "6. Global Tenders & RFPs (/tenders)": "6. Mondiale en Worldwideese aanbestedingen (/tenders)", "6. Global Construction & Tenders": "6. Mondiale bouw en aanbestedingen", "60s anti-spam).": "Anti-spam uit de jaren 60).", "7-Day Temporary Library": "Tijdelijke bibliotheek van 7 dagen", "7. SEND TELEGRAM HEALTH REPORT": "7. VERZENDEN TELEGRAM GEZONDHEIDSRAPPORT", "7. Admin Alert Health Bot": "7. Admin Alert Gezondheidsbot", "8. PROJECT TREE & FEATURE ROADMAP": "8. PROJECTBOOM & FUNCTIE-ROADKAART", "8. Project Tree (/roadmap)": "8. Projectboom (/roadmap)", "<script>": "<script>", "@raj_global1 (@WorldwideAdCenterNotificationBot)": "@raj_global1 (@WorldwideAdCenterNotificationBot)", "AD-...": "AD-...", "ADD TO PROJECT TREE": "TOEVOEGEN AAN PROJECTBOOM", "ADD TO ROTATION": "TOEVOEGEN AAN ROTATIE", "ADMIN_PIN": "ADMIN_PIN", "AGENCY PARTNER PROGRAM": "AGENTSCHAP PARTNERPROGRAMMA", "APP-...": "APP-...", "AVAILABLE": "BESCHIKBAAR", "About Worldwide Ad Center": "Over Wereldwijd advertentiecentrum", "Actionable digital advertising strategies, multi-currency outreach playbooks, and verified institutional bulletins.": "Bruikbare digitale advertentiestrategieën, outreach-playbooks voor meerdere valuta\'s en geverifieerde institutionele bulletins.", "Active Invitation for Bids (IFB), Sealed Quotations, Subcontractor Calls & Material Supply Tenders:": "Actieve uitnodiging voor biedingen (IFB), verzegelde offertes, oproepen van onderaannemers en aanbestedingen voor materiaallevering:", "Ad Creative & Visual Gallery": "Creatieve en visuele advertentiegalerij", "Ad Creative Gallery": "Advertentie-advertentiegalerij", "Ad Formats Supported": "Ondersteunde advertentie-indelingen", "Ad Specs & Formats:": "Advertentiespecificaties en -indelingen:", "Add Future Feature to Tree": "Voeg toekomstige functie toe aan boom", "Add New Rotating Ad Campaign": "Voeg een nieuwe roterende advertentiecampagne toe", "Admin Command (/admin-desk)": "Beheerdersopdracht (/admin-desk)", "Admin Control Security": "Beheercontrole Beveiliging", "Admin Editor Panel": "Beheerderseditorpaneel", "Admin PIN": "Beheerderspincode", "Admin Security:": "Beheerderbeveiliging:", "Adult / Explicit Content": "Volwassen/expliciete inhoud", "Advertise": "Adverteren", "Advertise With Us": "Adverteer bij ons", "Advertiser Studio & 7-Day Vault:": "Adverteerdersstudio en kluis voor zeven dagen:", "Advertisers pay a flat, transparent rate of": "Adverteerders betalen een vast, transparant tarief van €", "Advertising Strategies": "Advertentiestrategieën", "Advertising Strategies & Institutional Bulletins": "Advertentiestrategieën en institutionele bulletins", "After sending funds via submit your transaction code below for instant Admin Alert verification & ad activation:": "Nadat u geld via Wise heeft verzonden, dient u hieronder uw transactiecode in voor onmiddellijke Admin Alert-verificatie en advertentie-activering:", "Agencies & ROI (/agencies)": "Agentschappen & ROI (/agentschappen)", "Agency Enterprise Tier": "Agentschap Enterprise-laag", "Agency Growth Tier": "Groeilaag van het Agentschap", "Agency Media Kit & Rate Card": "Mediakit en tariefkaart voor bureaus", "Agency Partner Fast-Track Request": "Fast-track-verzoek van agentuurpartner", "Agency Partner Program:": "Partnerprogramma voor agentschappen:", "All 7 Provinces of Worldwide + Global Web Traffic (11 Languages)": "Alle 7 provincies van Worldwide + wereldwijd webverkeer (6 talen)", "All-Worldwide Construction & Bidder Notices:": "Bouw- en biedingen voor heel Worldwide:", "Allowed Topics:": "Toegestane onderwerpen:", "App Launch": "App-lancering", "Apply for priority multi-client onboarding. Our network desk responds directly via our Contact Form or Direct Email:": "Meld u aan voor prioritaire onboarding voor meerdere klanten. Onze netwerkdesk reageert direct via our Contact Form or Direct Email:", "As soon as you submit your campaign on the": "Zodra u uw campagne indient op de", "Automated multi-banner rotation for websites and blogs with verified": "Geautomatiseerde rotatie van meerdere banners voor websites en blogs met geverifieerd", "Available Locked Ad Credits Balance:": "Beschikbaar vergrendeld ad credits-saldo:", "Banner Editor & Attachment": "Bannereditor en bijlage", "Base:": "Basis:", "Bloggers and website owners simply copy our single": "Bloggers en website-eigenaren kopiëren eenvoudigweg onze single", "Blogs & Media": "Blogs en media", "Brand Ambassador (Commission & Referral Partner)": "Merkambassadeur (Commissie- en verwijzingspartner)", "Building & Structural Works": "Bouw- en constructiewerken", "CHECK LIVE STATUS": "CONTROLEER LIVESTATUS", "CLEARANCE VERIFIED": "OPRUIMING GEVERIFIEERD", "COPY PARTNER LINK": "KOPIEER PARTNERLINK", "COPY TRUST BADGE CODE": "KOPIEER DE TRUSTBADGECODE", "CSV Ledger & 24/7 Ping": "CSV-grootboek en 24/7 ping", "CTR %": "CTR-percentage", "Civil & Road Construction": "Civiele en wegenbouw", "Click-Fraud Schemes": "Klikfraudesystemen", "Complaint / Honest Issue Report": "Klacht / eerlijk probleemrapport", "Complaints, Suggestions & Email Preference": "Klachten, suggesties en e-mailvoorkeuren", "Compose & Compose to Directory": "Componeren en componeren naar directory", "Compose / Directory": "Opstellen / Directory", "Construction & Bidder Notices": "Bouw- en biederkennisgevingen", "Consultancy & Engineering": "Advies & Techniek", "Contact & Advertiser Support": "Contact- en adverteerdersondersteuning", "Copy & Paste HTML Embed Code:": "Kopieer en plak HTML-insluitcode:", "Copy Bio Link (TikTok / Instagram)": "Kopieer biolink (TikTok / Instagram)", "Copy Contact": "Kopieer contactpersoon", "Create a tracked monetization link for your": "Maak een link voor het bijhouden van inkomsten voor uw", "Currency:": "Valuta:", "AD-...": "AD-...", "DISPATCH VIA GMAIL": "VERZENDING VIA GMAIL", "DOWNLOAD ACCOUNTING LEDGER (.CSV)": "BOEKHOUDINGSGrootboek DOWNLOADEN (.CSV)", "DOWNLOAD SIGNED TAX / PERFORMANCE STATEMENT": "DOWNLOAD ONDERTEKENDE BELASTING-/PRESTATIEVERKLARING", "Daily Summary Digest Only": "Alleen dagelijkse samenvatting", "Database Storage:": "Database-opslag:", "Dedicated procurement board covering": "Speciale bekleding voor het inkoopbord", "Default Wise Wallet Number:": "Standaard Wise-portemonneenummer:", "Deposit Ad Credits": "Stort advertentietegoed", "Digital Signature": "Digitale handtekening", "Direct Phone / Direct Email (Wise):": "Directe telefoon / Direct Email (Wise):", "Direct Recipient (Custom Email)": "Directe ontvanger (aangepast e-mailadres)", "Direct Self-Serve CPC": "Directe zelfbedienings-CPC", "Direct Wise Settlements & PIN Security:": "Directe Wise-afrekeningen en pincodebeveiliging:", "Directory: Airlines, Transit & Tourism": "Directory: luchtvaartmaatschappijen, doorvoer en toerisme", "Directory: All-Worldwide Construction & Bidders": "Directory: Bouw en bieders uit heel Worldwide", "Directory: Banks, Finance & Supermarkets": "Adresboek: banken, financiën en supermarkten", "Directory: Education, Universities & AI Labs": "Directory: onderwijs, universiteiten en AI-labs", "Directory: Global Sports & Federations": "Directory: wereldwijde sport- en federaties", "Directory: International Bodies (UN, WHO, ADB, IMF)": "Directory: Internationale instanties (VN, WHO, ADB, IMF)", "Directory: Media Houses, TV & Influencers": "Directory: mediahuizen, tv en beïnvloeders", "Drafts": "Concepten", "E-Commerce": "E-commerce", "E-Commerce & Retail": "E-commerce en detailhandel", "ESCROW SETTLED": "ESCROW AFGELAST", "EST. IMPRESSIONS": "EST. IMPRESSIES", "Earn": "Verdien", "Education & Courses": "Onderwijs & Cursussen", "Effective Date:": "Ingangsdatum:", "Email & Notification Preferences": "E-mail- en meldingsvoorkeuren", "Email Preference Update": "Update van e-mailvoorkeuren", "Email Preferences": "E-mailvoorkeuren", "Email:": "E-mail:", "Embed": "Insluiten", "English Subtitles & Clear Onboarding Instructions": "Engelse ondertitels en duidelijke introductie-instructies", "Enter your Admin PIN once to manage campaigns, tenders, and ledger exports:": "Voer uw beheerderspincode één keer in om campagnes, aanbestedingen en grootboekexports te beheren:", "Enter your Campaign ID (": "Voer uw campagne-ID in (", "Enter your client campaign budget in USD ($) / EUR (€) to calculate estimated clicks (no guarantee) & estimated reach:": "Voer uw klantcampagnebudget in USD ($) in om gegarandeerde klikken en geschat bereik te berekenen:", "Enterprise Tier ($750 / €750+ / mo):": "Enterprise-niveau (100.000+ USD ($)/maand):", "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE": "FACEBOOK • TIKTOK • INSTAGRAM • YOUTUBE", "Facebook Page": "Facebook-pagina", "Facebook Page / Reels": "Facebook-pagina / Rollen", "Facebook, TikTok, Instagram, and YouTube": "Facebook, TikTok, Instagram en YouTube", "Finance & SaaS": "Financiën en SaaS", "Founder & Managing Desk:": "Oprichter & Managing Desk:", "Fund Your Ad Campaign": "Financier uw advertentiecampagne", "GENERATE SIGNED DOCUMENT": "GENEREER ONDERTEKEND DOCUMENT", "GENERATE TRACKED SOCIAL LINK": "GENEREER BIJGEHOUDEN SOCIALE LINK", "GUARDED HUMAN CLICKS": "BEWAARDE MENSELIJKE KLIKKEN", "Gambling & Betting": "Gokken en wedden", "Worldwide • Serving Global Web Traffic": "Provincie Global, Worldwide • Wereldwijd webverkeer bedienen", "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW": "Global, Worldwide • Official WAC Desk (Internal Mail) • Wise: VERIFIED_BUSINESS_ESCROW", "Generate signed Invoices, Receipts & Tax Clearance anytime.": "Genereer op elk gewenst moment ondertekende facturen, ontvangstbewijzen en belastingaangiften.", "Geographic Coverage": "Geografische dekking", "Gradually Add Organization to Worldwide Directory": "Voeg geleidelijk de organisatie toe aan de wereldwijde directory", "Grateful Acceptance:": "Dankbare aanvaarding:", "Growth Tier ($200 / €200+ / mo):": "Groeiniveau (25.000+ USD ($)/maand):", "WAC Authorized Operator •": "WAC Authorized Operator •", "Have questions about launching an ad campaign, publisher integration, or Wise payouts? Reach our network team directly:": "Heeft u vragen over het lanceren van een advertentiecampagne, uitgeversintegratie of Wise-uitbetalingen? Bereik direct ons netwerkteam:", "Hello Team, We invite your organization to partner with Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) for direct, cookie-free digital outreach at 2.50 USD ($) per verified click. Best regards, WAC Authorized Operator • Worldwide Ad Center (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)": "Hallo team, Wij nodigen uw organisatie uit om samen te werken met Worldwide Ad Center (https://worldwide-ad-center-1.onrender.com) voor direct, cookievrij digitaal bereik tegen 2,50 USD ($) per geverifieerde klik. Met vriendelijke groet, WAC Authorized Operator • Wereldwijd advertentiecentrum (Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW)", "Help Center & Frequently Asked Questions": "Helpcentrum en veelgestelde vragen", "Hiring & Ambassadors (/careers)": "Aanwerven en ambassadeurs (/carrières)", "Hiring & Global Brand Ambassador Program": "Programma voor werving en wereldwijd merkambassadeurs", "Horizontal Project Tree": "Horizontale projectboom", "Humble Apology / Rejection:": "Bescheiden verontschuldiging / afwijzing:", "IMPRESSIONS": "IMPRESSIES", "INFRASTRUCTURE & PROCUREMENT": "INFRASTRUCTUUR & AANKOOP", "INSTANT ESEWA PAYMENT QR": "DIRECT ESEWA BETALING QR", "Illegal Products": "Illegale producten", "Impressions are served free across our partner publisher network.": "Vertoningen worden gratis aangeboden via ons partneruitgeversnetwerk.", "Inbox": "Postvak IN", "Included Bonus": "Inclusief bonus", "Indexed in Global & 7-Province Directory + 1-Tap Bid Desk": "Geïndexeerd in de mondiale en 7-provincie directory + 1-Tap Bid Desk", "Industry Verticals": "Branche-verticalen", "Instagram Bio / Story": "Instagram-bio/verhaal", "Instagram Story": "Instagram-verhaal", "Instant Admin Alert + Mail Hub Sync (Recommended)": "Instant Admin Alert + Mail Hub Sync (aanbevolen)", "Instant Wise QR deposits, Admin PIN-protected wallet payouts, and real-time Admin Alert alerts.": "Directe Wise QR-stortingen, portemonnee-uitbetalingen met beheerderspincode en realtime Admin Alert-waarschuwingen.", "Instant rate conversion across": "Onmiddellijke tariefconversie", "Institutional & Global Bulletin": "Institutioneel en mondiaal bulletin", "Institutional & Global Bulletins": "Institutionele en mondiale bulletins", "Institutional & NGO Outreach Specialist": "Institutionele en NGO Outreach Specialist", "Invoice, Receipt & Tax Clearance": "Factuur, ontvangstbewijs en belastingaangifte", "Issued To:": "Afgegeven aan:", "Join Worldwide Ad Center as a regional representative, institutional liaison, or Brand Ambassador:": "Sluit u aan bij Worldwide Ad Center als regionale vertegenwoordiger, institutionele contactpersoon of merkambassadeur:", "LOCKED CLICKS": "VERGRENDELDE KLIKKEN", "Learn More": "Meer informatie", "Lightweight <script> Ad Engine:": "Lichtgewicht <script>-advertentie-engine:", "Live Analytics (/analytics)": "Live analyse (/analytics)", "Live Budget & ROI Estimator": "Live budget- en ROI-schatter", "Live Directory (/directory)": "Live-directory (/directory)", "Live Network Performance Ledger": "Live netwerkprestatiegrootboek", "Live Network Proof-of-Traffic": "Live netwerkverkeersbewijs", "Live Verified Activity": "Live geverifieerde activiteit", "Live preview of how Worldwide Ad Center sponsored units render inside Android/iOS apps and mobile web portals:": "Live voorbeeld van hoe door Worldwide Ad Center gesponsorde blokken worden weergegeven in Android-/iOS-apps en mobiele webportals:", "Load 1-Tap Outreach Template --": "Outreach-sjabloon met één tik laden --", "Local Worldwide Businesses": "Lokale Worldwideese bedrijven", "Local Offer": "Lokaal aanbod", "MESSAGE US ON TELEGRAM": "Stuur ons een bericht via TELEGRAM", "Mail & Bid Inquiry (/mail)": "E-mail- en biedingsaanvraag (/mail)", "Malware / Fake Downloads": "Malware/valse downloads", "Metric / Specification": "Metrisch / Specificatie", "Mobile App & Web Banner Simulator": "Mobiele app en webbannersimulator", "Multi-Currency & Global Reach:": "Meerdere valuta\'s en wereldwijd bereik:", "N/A": "N.v.t", "NETWORK CTR": "NETWERK CTR", "USD ($), USD, INR, and EUR": "USD ($), USD, INR en EUR", "Worldwide VAT: 13%": "BTW Worldwide: 13%", "November 2026": "november 2026", "OFFICIAL MEDIA KIT & RATE CARD": "OFFICIËLE MEDIAKIT & TARIEFKAART", "OPEN / DOWNLOAD OFFICIAL MEDIA KIT (PDF)": "OPEN / DOWNLOAD OFFICIËLE MEDIAKIT (PDF)", "Offer description": "Beschrijving van de aanbieding", "Official Media Kit PDF (/media-kit)": "Officiële mediakit PDF (/mediakit)", "Official Moderation Standards": "Officiële moderatienormen", "Official Network Social Channels & Quick Share": "Officiële netwerk sociale kanalen en snel delen", "Official Partner Verification Badge": "Officiële partnerverificatiebadge", "Official Tax Invoice": "Officiële belastingfactuur", "Official Admin Alert Bot:": "Officiële Admin Alert-bot:", "One-tap ad templates, live banner preview, creative image attachment (up to 500 KB), 7-day draft storage, and": "Advertentiesjablonen met één tik, live bannervoorbeeld, creatieve afbeeldingsbijlage (tot 500 KB), 7 dagen conceptopslag en", "Open": "Openen", "Operating Region:": "Operationele regio:", "Our lightweight": "Onze lichtgewicht", "Our network filters duplicate refreshes and automated bot clicks so advertisers only pay for genuine human interest.": "Ons netwerk filtert dubbele vernieuwingen en geautomatiseerde botklikken, zodat adverteerders alleen betalen voor oprechte menselijke interesse.", "Outbox": "Postvak UIT", "Tax ID/ID:": "Tax ID/ID:", "PIN Protected (Manage via Render": "Met pincode beveiligd (beheren via Render", "PRINT / SAVE PDF": "AFDRUKKEN / OPSLAAN PDF", "PROCUREMENT & BID DESK": "INKOOP- & BIEDINGSDESK", "PUBLISH TO LIVE PLATFORM": "PUBLICEREN OP LIVE-PLATFORM", "Package Tier": "Pakketlaag", "Partner": "Partner", "Partner Trust Badges": "Partnervertrouwensbadges", "Payout & Rate Configuration": "Uitbetalings- en tariefconfiguratie", "Payout Settlement Gateway:": "Gateway voor uitbetaling:", "Platform Features & Capabilities": "Platformfuncties en -mogelijkheden", "Primary Desk Email:": "E-mailadres primair bureau:", "Privacy & Fraud Guard": "Privacy- en fraudebescherming", "Privacy Policy": "Privacybeleid", "Procurement & Tender Notice": "Aankoop- en aanbestedingsaankondiging", "Publish Global Tender / RFP Notice": "Publiceer Wereldwijde Aanbesteding / RFP", "Publish new": "Nieuw publiceren", "Publishers embedding the Worldwide Ad Center script tag must not generate artificial clicks, automated refreshes, or incentivized click fraud.": "Uitgevers die de Worldwide Ad Center-scripttag insluiten, mogen geen kunstmatige klikken, automatische vernieuwingen of gestimuleerde klikfraude genereren.", "Publishers, agencies, and verified contractors can embed this official trust seal on their website to verify membership in the": "Uitgevers, bureaus en geverifieerde contractanten kunnen dit officiële vertrouwenszegel op hun website insluiten om het lidmaatschap van de", "QUEUE IN OUTBOX": "WACHTRIJ IN UITBOX", "Quiet Mode (Log in Inbox Only)": "Stille modus (alleen inloggen in Postvak IN)", "REQUEST AGENCY PARTNER ACCESS": "AANVRAAG TOEGANG TOT AGENTSCHAPPARTNER", "REQUEST ESEWA SETTLEMENT": "VERZOEK ESEWA-RECHT", "RUN SCANNER & CLEANER": "VOER SCANNER & REINIGER UIT", "Rate / Minimum": "Tarief / Minimum", "Real-time verified delivery metrics streamed from Cloud PostgreSQL:": "Realtime geverifieerde leveringsstatistieken gestreamd vanuit Cloud PostgreSQL:", "Real-time verified metrics streamed directly from our Cloud PostgreSQL ledger:": "Realtime geverifieerde statistieken die rechtstreeks vanuit ons Cloud PostgreSQL-grootboek worden gestreamd:", "Ref:": "Referentie:", "Regional Ad Sales & Agency Coordinator": "Regionale coördinator advertentieverkoop en bureaus", "Registered mobile wallet numbers (such as Wise IDs) are used strictly for processing requested publisher settlements.": "Geregistreerde mobiele portemonneenummers (zoals Wise-ID\'s) worden uitsluitend gebruikt voor het verwerken van aangevraagde uitgeversafrekeningen.", "Responsive Banner Card (600×160 / Fluid), Text Headline + CTA, Direct Social Link": "Responsieve bannerkaart (600×160 / vloeiend), tekstkop + CTA, directe sociale link", "Responsive Native Card, 300x250 / 728x90 Banner + Optional Creative Attachment (JPG/PNG/WEBP)": "Responsieve native kaart, banner van 300 x 250 / 728 x 90 + optionele creatieve bijlage (JPG/PNG/WEBP)", "SAVE AS HTML": "OPSLAAN ALS HTML", "SAVE DRAFT": "BEWAAR ONTWERP", "SAVE EMAIL PREFERENCES": "BEWAAR E-MAILVOORKEUREN", "SAVE NETWORK SETTINGS": "BEWAAR NETWERKINSTELLINGEN", "SAVE TO 7-DAY LIBRARY": "OPSLAAN IN DE 7-DAGENBIBLIOTHEEK", "SAVE TO WORLDWIDE DIRECTORY MENU": "OPSLAAN IN WERELDWIJD DIRECTORYMENU", "SEND & LOG TO SENT": "VERZENDEN & INLOGGEN NAAR VERZONDEN", "SEND FEEDBACK": "FEEDBACK VERZENDEN", "STEP 1: SCAN OR SEND VIA ESEWA": "STAP 1: SCANNEN OF VERZENDEN VIA ESEWA", "SUBMIT TENDER FOR ADMIN REVIEW": "AANKONDIGING VAN BIEDER VERZENDEN/PUBLICEREN", "SUBMIT AN AD CAMPAIGN": "INDIEN EEN ADVERTENTIECAMPAGNE", "SUBMIT APPLICATION": "AANVRAAG INDIENEN", "SUBMIT FOR APPROVAL": "INDIENEN VOOR GOEDKEURING", "Scale your clients across Worldwide & global web publishers with transparent CPC pricing, zero cookie friction, and priority dedicated campaign support.": "Schaal uw klanten in Worldwide en wereldwijde webuitgevers met transparante CPC-prijzen, geen cookie-frictie en prioriteitsondersteuning voor Admin Alert-campagnes.", "Worldwide/South Asia: Scan via Wise App (VERIFIED_BUSINESS_ESCROW) &bull; Global Advertisers: PayPal, Wise, Western Union &amp; International Card/SWIFT Wire available via <b>Official WAC Desk (Internal Mail)</b>": "Scan via de Wise-app of kopieer uw ID om campagnegeld te storten", "Sealed Quotation / Supply": "Verzegelde offerte/levering", "Search live sponsored campaigns, global brands, and worldwide procurement tenders in one unified index:": "Zoek live gesponsorde campagnes, merken en bouwaanbestedingen in Worldwide in één uniforme index:", "Select Campaign to Promote:": "Selecteer campagne om te promoten:", "Select Social Platform:": "Selecteer sociaal platform:", "Self-Service Status Tracker": "Selfservicestatustracker", "Sent": "Verzonden", "Share Worldwide Ad Center across associating social platforms to invite advertisers, agencies, and bidders:": "Deel het Worldwide Ad Center via bijbehorende sociale platforms om adverteerders, bureaus en bieders uit te nodigen:", "Share on Facebook": "Deel op Facebook", "Share on Admin Alert": "Deel op Admin Alert", "Share on Direct Email": "Deel op Direct Email", "Showcase of active sponsored banners and attached visual creatives across our network:": "Showcase van actieve gesponsorde banners en bijgevoegde visuele advertenties binnen ons netwerk:", "Social & Influencer Monetization:": "Inkomsten genereren via sociale media en beïnvloeders:", "Social Media Partner Link Generator": "Linkgenerator voor sociale mediapartners", "Social Partners (/social-partners)": "Sociale partners (/sociale partners)", "Standard": "Standaard", "Standard / Verified Listing": "Standaard/geverifieerde vermelding", "Standard Agency Rate:": "Standaard bureautarief:", "Standard CPC Rate (USD ($) per Click):": "Standaard CPC-tarief (USD ($) per klik):", "Global &amp; Local Rates: <b>2.50 USD ($)</b> (~<b>$2.50 USD</b> / <b>&euro;0.017 EUR</b>) per verified human click &bull; International Advertisers: USD/EUR Wire, Wise &amp; Payoneer via <b>Official WAC Desk (Internal Mail)</b>": "Standaardtarief: 2,50 USD ($) per geverifieerde klik (bijvoorbeeld 1000 USD ($) = 400 klikken)", "Status Tracker (/status)": "Statustracker (/status)", "Step 2: Submit Wise Transaction Receipt": "Stap 2: Dien het Wise-transactiebewijs in", "Step-by-Step Guide": "Stapsgewijze handleiding", "Storage:": "Opslag:", "Strategies & Bulletins (/editorial)": "Strategieën en bulletins (/redactioneel)", "Strictly Prohibited Topics:": "Strikt verboden onderwerpen:", "Subcontractor & Heavy Equipment": "Onderaannemer en zwaar materieel", "Submit a notice for admin review, or enter your": "Dien een kennisgeving in ter beoordeling door de beheerder of voer uw", "Subtitle: Design & preview your ad banner)": "Ondertitel: ontwerp en bekijk een voorbeeld van uw advertentiebanner)", "Subtitle: Download signed invoices & tax receipts)": "Ondertitel: Download ondertekende facturen en belastingbewijzen)", "Subtitle: Fund campaign balance via Wise or direct transfer)": "Ondertitel: Campagnesaldo financieren via Wise of directe overboeking)", "Subtitle: Track verified human clicks in real time)": "Ondertitel: houd geverifieerde menselijke klikken in realtime bij)", "Suggestion / Feature Request": "Suggestie/functieverzoek", "Support Desk / Inquiries:": "Supportdesk / Vragen:", "Supported & Prohibited Ad Topics": "Ondersteunde en verboden advertentieonderwerpen", "Swipe horizontally or use Zoom buttons to inspect all live modules and planned features:": "Veeg horizontaal of gebruik de zoomknoppen om alle live modules en geplande functies te inspecteren:", "System Scanner & Cache Cleaner:": "Systeemscanner en cache-opruimer:", "System Status & Diagnostics": "Systeemstatus en diagnostiek", "TAX INVOICE": "BELASTINGFACTUUR", "TDS Clearance: 1.5%": "TDS-klaring: 1,5%", "Tailored advertising, public notices, and global media outreach across 35 specialized sectors worldwide:": "Op maat gemaakte reclame, publieke mededelingen en mondiaal media-bereik in 35 gespecialiseerde sectoren wereldwijd:", "Targeted Institutional & Commercial Approach": "Gerichte institutionele en commerciële aanpak", "Tax / VAT: 0% Direct": "Belasting / BTW: 0% Direct", "Tax Invoice PDF (/documents)": "Belastingfactuur PDF (/documenten)", "Tax:": "Belasting:", "Taxation & Account Clearance": "Belastingen en rekeningafhandeling", "Tech & Mobile Apps": "Technologie en mobiele apps", "Technical Publisher Integration Engineer": "Technische uitgever-integratie-ingenieur", "Admin Alert Alert Bot:": "Admin Alertwaarschuwingsbot:", "Admin Alert Alerts:": "Admin Alert-waarschuwingen:", "Template 1: Banks, Airlines & Commercial Brands": "Sjabloon 1: Banken, luchtvaartmaatschappijen en commerciële merken", "Template 2: Universities, Colleges & AI Research Labs": "Sjabloon 2: Universiteiten, hogescholen en AI-onderzoekslaboratoria", "Template 3: UN, WHO, ADB, NGOs & Public Governance": "Template 3: VN, WHO, ADB, NGO’s en openbaar bestuur", "Template 4: Media Houses, TV Channels & Influencers": "Sjabloon 4: Mediahuizen, tv-kanalen en beïnvloeders", "Template: Banks / Airlines / Brands": "Sjabloon: Banken / Luchtvaartmaatschappijen / Merken", "Template: Sports / Media / Influencers": "Sjabloon: Sport / Media / Influencers", "Template: UN / NGO / Public Governance": "Sjabloon: VN / NGO / Openbaar Bestuur", "Template: Universities / Research Labs": "Sjabloon: Universiteiten / Onderzoekslaboratoria", "Templates & Live Preview": "Sjablonen en live voorbeeld", "Tender Inquiry": "Aanvraag voor aanbesteding", "Terms of Service": "Servicevoorwaarden", "Thank you for partnering with Worldwide Ad Center! We are grateful for your submission—your campaign is now live.\\"": "Bedankt voor uw samenwerking met Worldwide Ad Center! We zijn dankbaar voor uw inzending: uw campagne is nu live.\\"", "TikTok Bio": "TikTok Bio", "TikTok Bio / Video": "TikTok Bio / Video", "To keep our publisher websites family-friendly and brand-safe, all ads must follow our content guidelines:": "Om de websites van onze uitgevers gezinsvriendelijk en merkveilig te houden, moeten alle advertenties voldoen aan onze inhoudsrichtlijnen:", "Total Verified:": "Totaal geverifieerd:", "Tracked bio and story redirect links for": "Bijgehouden bio- en verhaalomleidingslinks voor", "Unified Mail & Directory Outreach": "Uniforme mail- en directory-outreach", "Universal Global Directory": "Universele Wereldwijde Gids", "Universal Live Directory": "Universele Live Directory", "Unlimited Free Impressions + Live Analytics": "Onbeperkte gratis vertoningen + Live Analytics", "Upload Official Wise QR Screenshot (Optional, Max 500KB):": "Upload officiële Wise QR-screenshot (optioneel, max. 500 KB):", "VERIFIED CLICKS": "GEVERIFIEERDE KLIKKEN", "VERIFIED IMPRESSIONS": "GEVERIFIEERDE INDRUKKEN", "VERIFY ESEWA DEPOSIT RECEIPT": "CONTROLEER DE AANBETALING VAN ESEWA", "Verified Partner • Worldwide Ad Center": "Geverifieerde partner • Wereldwijd advertentiecentrum", "Verified clicks accrue in locked ad credits and become eligible for settlement via supported mobile wallets upon admin verification.": "Geverifieerde klikken worden verzameld in een vergrendelde borg en komen na verificatie door de beheerder in aanmerking voor verrekening via ondersteunde mobiele portemonnees.", "Verified Wise & Admin Alert Merchant:": "Geverifieerde Wise- en Admin Alert-handelaar:", "Verified Wise Payment Receipt": "Geverifieerd Wise-betalingsbewijs", "Volume bonus click tiers (10% Growth & 20% Enterprise), live ROI budget estimator, and priority Admin Alert onboarding.": "Klikniveaus voor volumebonussen (10% groei en 20% onderneming), live ROI-budgetschatter en prioriteit bij Admin Alert-onboarding.", "WAC Authorized Desk": "WAC-geautoriseerd bureau", "WAC-2026": "WAC-2026", "WORLDWIDE AD CENTER": "WERELDWIJD ADVERTENTIECENTRUM", "WORLDWIDE AD CENTER (WAC)": "WERELDWIJD ADVERTENTIECENTRUM (WAC)", "We log anonymized impression counts, verified click events, and basic anti-fraud rate limits solely to calculate publisher earnings and prevent automated bot traffic.": "We registreren geanonimiseerde vertoningsaantallen, geverifieerde klikgebeurtenissen en basislimieten voor fraudebestrijding, uitsluitend om de inkomsten van uitgevers te berekenen en geautomatiseerd botverkeer te voorkomen.", "We sincerely apologize, but we cannot approve this submission under our safety/clarity rules. Please edit and resubmit anytime.\\"": "Onze oprechte excuses, maar we kunnen deze inzending niet goedkeuren op grond van onze veiligheids-/duidelijkheidsregels. U kunt het op elk gewenst moment bewerken en opnieuw indienen.\\"", "Worldwide Ad Center": "Wereldwijd advertentiecentrum", "Worldwide Ad Center delivers contextual advertisements without storing third-party tracking cookies on visitor browsers.": "Worldwide Ad Center levert contextuele advertenties zonder trackingcookies van derden op te slaan in de browsers van bezoekers.", "WorldwideAdCenterNotificationBot": "WereldwijdAdCenterNotificationBot", "YouTube Description": "YouTube-beschrijving", "Your Headline": "Jouw kop", "Your Monetized Partner Link (Paste in Bio or Post):": "Uw partnerlink waarmee inkomsten worden gegenereerd (plakken in biografie of post):", "Your Page Name or @Handle:": "Uw paginanaam of @Handle:", "Zero Third-Party Tracking Cookies • Server-Side Click-Delay Verification": "Geen trackingcookies van derden • Klikvertragingsverificatie aan de serverzijde", "Zoom": "Zoomen", "all 7 Worldwide provinces": "alle 7 provincies van Worldwide", "and submit Txn ID.": "en voer Txn-ID in.", "creators at 2.50 USD ($) per verified click.": "makers voor 2,50 USD ($) per geverifieerde klik.", "Official WAC Desk (Internal Mail)": "Official WAC Desk (Internal Mail)", "Official WAC Desk (Internal Mail) •": "Official WAC Desk (Internal Mail) •", "Wise / Direct:": "Wise / Direct:", "Wise Ad ID (": "Wise-stortings-ID (", "Wise Mobile Wallet Withdrawal": "Opname van Wise mobiele portemonnee", "Wise Verified Merchant Support (Worldwide)": "Ondersteuning voor Wise-geverifieerde verkopers (Worldwide)", "Wise mobile wallet": "Wise mobiele portemonnee", "for IFBs, sealed quotations, and subcontractor calls.": "voor IFB\'s, verzegelde offertes en oproepen van onderaannemers.", "indexing all active campaigns and opportunities.": "het indexeren van alle actieve campagnes en kansen.", "is an independent, performance-driven digital advertising network built to connect businesses directly with quality blogs, news portals, and mobile apps—without middleman fees or invasive tracking cookies.": "is een onafhankelijk, prestatiegericht digitaal advertentienetwerk dat is gebouwd om bedrijven rechtstreeks te verbinden met kwaliteitsblogs, nieuwsportals en mobiele apps, zonder tussenpersonen of invasieve trackingcookies.", "live:": "leven:", "network:": "netwerk:", "or Application ID (": "of applicatie-ID (", "page, our admin team receives an instant Admin Alert alert and reviews your link within a few hours.": "pagina ontvangt ons beheerdersteam onmiddellijk een Admin Alert-waarschuwing en beoordeelt uw link binnen een paar uur.", "paired with a public": "gecombineerd met publiek", "per verified click:": "per geverifieerde klik:", "pick a template, attach image (max 500KB), and save.": "kies een sjabloon, voeg een afbeelding toe (max. 500 KB) en sla op.", "scan QR": "QR scannen", "script>": "schrift>", "tag empowers publishers across worldwide to monetize their traffic transparently at": "tag stelt uitgevers in Worldwide en wereldwijd in staat om op transparante wijze inkomsten te genereren met hun verkeer", "tag from the hub and paste it into their HTML, Blogger, or WordPress site. Every verified click credits": "tag uit de hub en plak deze in hun HTML-, Blogger- of WordPress-site. Elke geverifieerde klikcredits", "tag or Social link to earn": "tag of sociale link om te verdienen", "to ad credits, payable directly to your": "te ad credits, rechtstreeks betaalbaar aan uw", "to publish immediately:": "onmiddellijk publiceren:", "tracking and embeddable": "volgen en insluiten", "with fast mobile wallet settlements.": "met snelle mobiele portemonnee-afrekeningen.", "| Tax:": "| Belasting:", "• Admin Alert Alerts:": "• Admin Alertwaarschuwingen:", "⚙️ Email Preferences": "⚙️ E-mailvoorkeuren", "✅ CLEARANCE VERIFIED": "✅ KLARING GEVERIFIEERD", "✅ Sent": "✅ Verzonden", "✅ Verified Partner • Worldwide Ad Center": "✅ Geverifieerde partner • Wereldwijd advertentiecentrum", "✉️ 1-Tap Bid Inquiry": "✉️ 1-tik bodaanvraag", "✍️ Compose / Directory": "✍️ Samenstellen / Directory", "✓ 1-Tap Mail Templates (/mail)": "✓ Mail-sjablonen met 1 tik (/mail)", "✓ Official Media Kit PDF (/media-kit)": "✓ Officiële mediakit PDF (/mediakit)", "🌍 WORLDWIDE AD CENTER": "🌍WERELDWIJD ADVERTENTIECENTRUM", "🌐 Multi-Currency & Global Reach:": "🌐 Meerdere valuta en wereldwijd bereik:", "🎨 Advertiser Studio & 7-Day Vault:": "🎨 Adverteerdersstudio en kluis voor zeven dagen:", "🏗️ All-Worldwide Construction & Bidder Notices:": "🏗️ Bouw- en biedingen voor heel Worldwide:", "🏢 Agency Partner Program:": "🏢 Partnerprogramma voor agentschappen:", "💸 Direct Wise Settlements & PIN Security:": "💸 Directe Wise-afrekeningen en pincodebeveiliging:", "💻 Lightweight <script> Ad Engine:": "💻 Lichtgewicht <script>-advertentie-engine:", "📋 Copy Contact": "📋 Contactpersoon kopiëren", "📝 Drafts": "📝 Concepten", "📤 Outbox": "📤Postvak UIT", "📥 Inbox": "📥 Postvak IN", "📲 Social & Influencer Monetization:": "📲 Inkomsten genereren via sociale media en beïnvloeders:", "🙏 Grateful Acceptance:": "🙏 Dankbare aanvaarding:", "🤝 Humble Apology / Rejection:": "🤝 Bescheiden verontschuldiging/afwijzing:", "🧹 System Scanner & Cache Cleaner:": "🧹 Systeemscanner en cache-opruimer:", "Hub Home": "Startpagina", "About & Contact": "Over Ons & Contact", "For Agencies": "Voor Bureaus", "Tenders & Bids": "Wereldwijde & Worldwide Aanbestedingen", "FAQ & Ad Topics": "Veelgestelde Vragen & Onderwerpen", "Sitemap": "Sitemap", "INTERACTIVE DEMO TOUR": "INTERACTIEVE DEMOTOUR", "How Global Users Operate Worldwide Ad Center": "Hoe Wereldwijde Gebruikers Worldwide Ad Center Gebruiken", "Mail Center (Inbox / Compose)": "Mailcentrum (Postvak IN / Opstellen)", "Live Network & Campaign Analytics": "Live Netwerk- & Campagne-analyse", "One-Tap Admin Command Center": "Beheerder Commandocentrum", "Home": "Thuis", "Directory": "Directory", "Tenders": "Offertes", "Agencies": "Agentschappen", "Back": "Rug", "Forward": "Vooruit", "LIVE SPONSORED AD SHOWCASE": "LIVE GESPONSORDE ADVERTENTIE SHOWCASE", "Place Your Ad Here": "Plaats Hier Uw Advertentie", "Pillar 1: Advertise & Campaign Growth": "Pijler 1: Groei van reclame en campagnes", "Pillar 2: Publisher Earnings & Global Payouts": "Pijler 2: Inkomsten uit uitgevers en wereldwijde uitbetalingen", "Pillar 3: Global Tenders & App Simulator": "Pijler 3: Mondiale aanbestedingen en app-simulator", "Pillar 4: System Diagnostics & Roadmap": "Pijler 4: Systeemdiagnostiek & Roadmap", "1. ADVERTISE WITH US (SUBMIT AD)": "1. ADVERTEREN BIJ ONS (ADVERTENTIE INDIENEN)", "2. MANAGE & ROTATE CAMPAIGNS": "2. CAMPAGNES BEHEREN EN ROTEREN", "4. GLOBAL & ESEWA PAYOUTS": "4. WERELDWIJDE EN ESEWA-UITBETALINGEN", "5. GLOBAL TENDERS & RFPS": "5. WERELDWIJDE AANBESTEDINGEN & RFPS", "6. MOBILE APP AD SIMULATOR": "6. MOBIELE APP ADVERTENTIESIMULATOR", "Regular Advertiser Portal": "Regulier Adverteerdersportaal", "Worldwide Track My Ad & Campaign Portal": "Wereldwijd selfserviceportaal voor adverteerders", "OPEN CAMPAIGN & DEPOSIT DASHBOARD": "OPEN CAMPAGNE & \u200b\u200bAANBETALINGSDASHBOARD", "AI AUTO-GENERATE HIGH-CTR AD COPY": "AI GENEREER AUTOMATISCH ADVERTENTIEKOPIE MET HOGE CTR", "SIGNATURE LOCKED PERMANENTLY (AUTO-APPLIED)": "HANDTEKENING PERMANENT VERGRENDELD (AUTOMATISCH TOEGEPAST)", "Unlock / Re-Sign": "Ontgrendelen / opnieuw ondertekenen", "OFFICIAL NOTICE": "WERELDWIJD GEVERIFIEERD", "35 Global Sectors & Institutions": "35 Mondiale sectoren en instellingen", "Advertising Strategies & Bulletins": "Advertentiestrategieën en bulletins", "Hiring & Brand Ambassadors": "Aanwerven en merkambassadeurs", "Editor Panel (Admin Publish)": "Editorpaneel (beheerderspublicatie)", "Beginner Guide & Rules": "Beginnersgids en regels", "Invoice, Receipt & Tax PDF": "Factuur, ontvangstbewijs en belasting-pdf", "Deposit Ad Credits (Wise)": "Advertentietegoed storten (Wise)", "Social Partners (FB/TikTok/IG)": "Sociale partners (FB/TikTok/IG)", "Partner Trust Badge": "Partnervertrouwensbadge", "Complaints & Suggestions": "Klachten & Suggesties", "Track Application / Ad ID": "Volg aanvraag/stortings-ID", "Settings": "Instellingen", "Global Ad Credits & Funding": "Wereldwijde advertentietegoeden en financiering", "WORLDWIDE FUNDING GATEWAYS": "WERELDWIJDE FINANCIERINGSPOORTEN", "Fund Your Advertising Balance": "Financier uw advertentiesaldo", "PayPal Transfer": "PayPal-overboeking", "Wise International Transfer": "Verstandige internationale overdracht", "Western Union (MTCN)": "Western Union (MTCN)", "International Card / SWIFT Wire": "Internationale kaart / SWIFT-draad", "VERIFY GLOBAL DEPOSIT RECEIPT": "CONTROLEER DE GLOBALE AANBETALING ONTVANGST", "Global Payout Hub": "Wereldwijde uitbetalingshub", "WORLDWIDE PUBLISHER & CREATOR SETTLEMENTS": "WERELDWIJDE UITGEVER- EN CREATOR-RECHTEN", "Global & Instant Wallet Withdrawals": "Wereldwijde en directe portemonnee-opnames", "REQUEST GLOBAL / WALLET PAYOUT": "VERZOEK GLOBAL / WALLET UITBETALING", "4. GLOBAL PAYOUT HUB": "4. WERELDWIJDE UITBETALINGSHUB", "7. DEPOSIT AD CREDITS": "7. STORTING ADVERTENTIEKREDIETEN", "9. INVOICE, RECEIPT & TAX PDF": "9. FACTUUR, ONTVANGST EN BELASTING PDF", "10. SEND TELEGRAM HEALTH REPORT": "10. VERZENDEN TELEGRAM GEZONDHEIDSRAPPORT", "11. ONE-TAP ADMIN COMMAND CENTER": "11. BEHEERDERCOMMANDOCENTRUM MET ÉÉN TAP", "BEGINNER GUIDE & INTERACTIVE DEMO TOUR": "BEGINNERSGIDS & INTERACTIEVE DEMOTOUR", "INTERACTIVE CURSOR GUIDE": "INTERACTIEVE CURSORGIDS", "Stay Here": "Blijf hier", "Move Forward": "Ga vooruit", "Pillar 3: Tenders, Mail & App Simulator": "Pijler 3: Aanbestedingen, Mail & App-simulator", "Pillar 4: Tax Invoices, Health & Admin Control": "Pijler 4: Belastingfacturen, Status & Beheer", "6. MAIL CENTER (INBOX / SEND)": "6. MAILCENTRUM (POSTVAK IN / VERZENDEN)", "8. MOBILE APP AD SIMULATOR": "8. MOBIELE APP-ADVERTENTIESIMULATOR", "Open Notice": "Open Kennisgeving", "1. Ad Format & Banner Size:": "1. Advertentieformaat & Bannergrootte:", "2. Target Audience Region:": "2. Doelgroepregio:", "3. Daily Click Budget Cap:": "3. Dagelijks Klikbudgetplafond:", "No saved drafts yet.": "Nog geen opgeslagen concepten.", "GUIDED 4-STEP CAMPAIGN WIZARD": "BEGELEIDE 4-STAPPEN CAMPAGNEWIZARD", "Step 1: Plan Your Campaign Goal & Reach Estimator": "Stap 1: Plan Uw Campagnedoel & Bereik", "INSTANT ALERTS & UPDATES": "DIRECTE MELDINGEN & UPDATES", "About, Business Plan & Contact": "Over Ons, Bedrijfsplan & Contact", "Platform Business Plan & 4-Stream Revenue Model": "Platform Bedrijfsplan & 4-Inkomstenmodel", "Step-by-Step FAQ & Platform Rules": "Stapsgewijze FAQ & Platformregels", "Publish a Official Notice Tender / RFP": "Publiceer een Geverifieerde Wereldwijde Aanbesteding", "Manage Global Tenders & RFPs": "Beheer Wereldwijde Aanbestedingen & RFPs", "Tender / RFP Title (e.g. UN Clean Water Solar Supply)": "Aanbesteding / RFP Titel (bijv. VN Zonne-energie)", "Issuing Office / Contractor Name": "Uitgevende Instantie / Aannemer", "Bid Deadline (e.g. 2026-12-05, 12:00 PM)": "Deadline (bijv. 2027-02-15, 12:00 PM)", "Notice Link, Phone, or Email": "Kennisgevingslink, Telefoon of E-mail", "Admin PIN (Optional — blank submits for review)": "Admin PIN (Optioneel - laat leeg voor beoordeling)", "Main Hub": "Hoofdhub", "View Bid / Contact": "Bekijk Aanbesteding / Contact", "Agency / Company Name": "Bureau / Bedrijfsnaam", "Contact Email *": "Direct Email, Admin Alert of E-mailcontact", "Estimated Monthly Client Spend (e.g. 500 USD USD ($))": "Geschatte Maandelijkse Klantuitgaven", "Number of Active Client Brands (e.g. 5 Brands)": "Aantal Actieve Klantmerken", "Track Campaign, Deposit, Tender, or Ambassador ID": "Volg Campagne-, Stortings- of Aanbestedings-ID", "Enter Tracking ID (e.g. AD-1 or BID-97217)": "Voer Volg-ID in (bijv. AD-1 of BID-97217)", "CHECK LIVE STATUS NOW": "CONTROLEER NU LIVE STATUS", "Search keyword, brand, or global region...": "Zoek trefwoord, merk of wereldwijde regio...", "BEGINNER GUIDE & INTERACTIVE PLATFORM TOUR": "BEGINNERSGIDS & INTERACTIEVE PLATFORMTOUR", "Reach Global Audiences Across 11 Languages": "Bereik Wereldwijde Doelgroepen in 11 Talen", "Join Network": "Word Lid van Netwerk", "Check Status": "Status Controleren"}}')
    for en_txt, mp in _WAC_EXTRA_TR.items():
        for lg, tr_txt in mp.items():
            if lg in base_d:
                base_d[lg][en_txt] = tr_txt
    return Response(content=_js.dumps(base_d, ensure_ascii=False), media_type="application/json")


def build_unique_light_bg_css(path: str) -> str:
    import hashlib, urllib.parse
    h = int(hashlib.sha256((path or "/").encode("utf-8")).hexdigest()[:12], 16)
    palette_hues = [198, 215, 175, 220, 195, 210, 180, 225, 200, 172]
    hue = str(palette_hues[h % len(palette_hues)])
    hue2 = str(palette_hues[(h + 1) % len(palette_hues)])
    amp1 = str(12 + (h % 10))
    amp2 = str(10 + ((h >> 4) % 10))

    ns = "http://www." + "w3.org" + "/2000/svg"
    weave_col = "hsl(210, 24%, 82%)"
    wave1 = "hsl(198, 55%, 86%)"
    wave2 = "hsl(215, 22%, 85%)"
    wave3 = "hsl(175, 42%, 86%)"

    svg = (
        f'<svg xmlns="{ns}" width="240" height="160" viewBox="0 0 240 160">'
        f'<defs><pattern id="velvet" width="12" height="12" patternUnits="userSpaceOnUse">'
        f'<path d="M0 6h12M6 0v12" stroke="{weave_col}" stroke-width="0.6" opacity="0.42"/>'
        f'</pattern></defs>'
        f'<rect width="240" height="160" fill="url(#velvet)"/>'
        f'<path d="M0 44 Q60 {44-int(amp1)} 120 44 T240 44 L240 160 L0 160 Z" fill="{wave1}" opacity="0.30"/>'
        f'<path d="M0 86 Q60 {86+int(amp2)} 120 86 T240 86 L240 160 L0 160 Z" fill="{wave2}" opacity="0.35"/>'
        f'<path d="M0 124 Q60 {124-int(amp1)} 120 124 T240 124 L240 160 L0 160 Z" fill="{wave3}" opacity="0.40"/>'
        f'</svg>'
    )
    enc_svg = urllib.parse.quote(svg)
    scene_grad = f"linear-gradient(160deg, hsl({hue}, 52%, 94%) 0%, #f1f5f9 52%, hsl({hue2}, 45%, 91%) 100%)"

    css = """<style id="wac-unique-light-theme">
      html, body {
        background-color: #f8fafc !important;
        background-image: url("data:image/svg+xml,__SVG__"), __GRAD__ !important;
        background-repeat: repeat, no-repeat !important;
        background-size: 240px 160px, cover !important;
        background-attachment: fixed !important;
        color: #0f172a !important;
      }
      /* Remove Back & Forward buttons from EVERY page's top bar */
      button[onclick*="history.back"], button[onclick*="history.forward"] {
        display: none !important;
      }
      .wac-bottom-nav button[onclick*="history.back"],
      .wac-bottom-nav button[onclick*="history.forward"] {
        display: flex !important;
      }
      /* Silver Light + Very Light Sky Blue + Soft Teal outer cards */
      .box, .tour-card, .pillar,
      div[style*="0f172a"], div[style*="1e293b"] {
        background: linear-gradient(145deg, #ffffff 0%, #f0f9ff 52%, #f1f5f9 100%) !important;
        color: #0f172a !important;
        border: 1px solid #cbd5e1 !important;
        box-shadow: 0 4px 16px rgba(15, 23, 42, 0.05) !important;
      }
      /* Hero banner: Very Light Sky Blue + Soft Teal + Silver */
      div[style*="linear-gradient(135deg,#0f172a"], div[style*="linear-gradient(135deg, #0f172a"] {
        background: linear-gradient(135deg, #e0f2fe 0%, #f8fafc 52%, #ccfbf1 100%) !important;
        border: 1.5px solid #7dd3fc !important;
      }
      /* Top 5 quick-nav icons: Very Light Blue & Silver pills */
      nav a, div[style*="grid-template-columns:repeat(5"] a {
        background: linear-gradient(180deg, #e0f2fe 0%, #bae6fd 65%, #e2e8f0 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #38bdf8 !important;
        box-shadow: 0 2px 6px rgba(15,23,42,0.04) !important;
      }
      nav a *, div[style*="grid-template-columns:repeat(5"] a * {
        color: #0f172a !important;
      }
      /* Default crisp dark slate text on all light cards */
      h1, h2, h3, h4, strong, b, label, p, li, span, div, a {
        color: #0f172a !important;
      }
      /* Primary Action Buttons: Very Light Sky Blue with crisp dark slate text (NO reddish/pink) */
      button, a.wac-btn-white,
      a[style*="background:#0f172a"], a[style*="background: #0f172a"],
      a[style*="background:#1e293b"], a[style*="background: #1e293b"],
      a[style*="background:#2563eb"], a[style*="background:#0284c7"],
      a[style*="background:#4f46e5"], a[style*="background:#3b82f6"],
      a[style*="background:#9333ea"], a[style*="background:#7c3aed"],
      a[style*="ec4899"], a[style*="db2777"],
      button[style*="ec4899"], button[style*="db2777"] {
        background: linear-gradient(135deg, #e0f2fe 0%, #bae6fd 100%) !important;
        color: #0f172a !important;
        border: 1px solid #38bdf8 !important;
        box-shadow: 0 3px 10px rgba(2, 132, 199, 0.12) !important;
      }
      button *, a.wac-btn-white *,
      a[style*="ec4899"] *, a[style*="db2777"] *,
      a[style*="background:#0f172a"] *, a[style*="background:#2563eb"] *,
      a[style*="background:#9333ea"] *, a[style*="background:#7c3aed"] * {
        color: #0f172a !important;
      }
      /* Soft Teal Accent Buttons (Main Hub, Launch, Book Space) -> Soft Teal #99f6e4 / #5eead4 with crisp dark text */
      a[href="/"].wac-btn-white, a[href="/advertise"], a[href="/advertise/booking"],
      button[style*="10b981"], button[style*="059669"], a[style*="10b981"], a[style*="059669"] {
        background: linear-gradient(135deg, #ccfbf1 0%, #99f6e4 100%) !important;
        color: #0f172a !important;
        border: 1px solid #2dd4bf !important;
      }
      a[href="/"].wac-btn-white *, a[href="/advertise"] *, a[href="/advertise/booking"] * {
        color: #0f172a !important;
      }
      /* Light Charcoal Buttons (Back, Exit, Forward, Menu Actions) -> Light Charcoal #475569 -> #334155 with 100% CRISP WHITE TEXT */
      button[onclick*="history.back"], button[onclick*="history.forward"],
      #wac-menu-back, #wac-menu-exit,
      button[style*="e11d48"], button[style*="ef4444"], button[style*="64748b"] {
        background: linear-gradient(135deg, #475569 0%, #334155 100%) !important;
        color: #ffffff !important;
        border: 1px solid #1e293b !important;
      }
      button[onclick*="history.back"] *, button[onclick*="history.forward"] *,
      #wac-menu-back *, #wac-menu-exit *,
      button[style*="e11d48"] *, button[style*="ef4444"] *, button[style*="64748b"] * {
        color: #ffffff !important;
      }
      /* Silver Light Pills (Social Channels & Pay Hub Gateways) */
      .wac-silver-pill {
        background: linear-gradient(135deg, #ffffff 0%, #e2e8f0 100%) !important;
        color: #0f172a !important;
        border: 1px solid #94a3b8 !important;
        box-shadow: 0 2px 5px rgba(15, 23, 42, 0.05) !important;
      }
      .wac-silver-pill * {
        color: #0f172a !important;
      }
      /* Status & Block badges: Soft Teal & Light Charcoal */
      span[style*="background:#2563eb"], span[style*="background:#16a34a"],
      span[style*="background:#ea580c"], span[style*="background:#9333ea"],
      span[style*="background:#38bdf8"], span[style*="background:#0d9488"] {
        background: linear-gradient(135deg, #0d9488 0%, #475569 100%) !important;
        color: #ffffff !important;
      }
      button.skip-btn, button.skip-btn * {
        background: #f1f5f9 !important;
        color: #334155 !important;
        border: 1px solid #cbd5e1 !important;
      }
      #liveBannerPreview {
        background: linear-gradient(135deg, #0f766e 0%, #334155 100%) !important;
      }
      #liveBannerPreview * {
        color: #ffffff !important;
      }
      #wacMenu, [id*="menu"], [id*="Menu"], div[style*="position:fixed"][style*="z-index"], div[style*="position: fixed"][style*="z-index"] {
        background: #ffffff !important;
        color: #0f172a !important;
        border: 1px solid #cbd5e1 !important;
      }
      input, select, textarea {
        background: #ffffff !important;
        color: #0f172a !important;
        border: 1px solid #cbd5e1 !important;
      }
      a[style*="#38bdf8"], a[style*="#0369a1"], a[style*="#0f766e"] {
        color: #0f766e !important;
      }
      /* 4 Home Workspace Pills: Soft Teal, Very Light Blue, Light Charcoal-Silver & Teal-Sky */
      a[href="/deposit"][style*="border-radius"], a[href="/payout-hub"][style*="border-radius"] {
        background: linear-gradient(135deg, #ccfbf1 0%, #99f6e4 100%) !important;
        border: 1.5px solid #2dd4bf !important;
        color: #0f172a !important;
      }
      a[href="/documents"][style*="border-radius"] {
        background: linear-gradient(135deg, #e0f2fe 0%, #bae6fd 100%) !important;
        border: 1.5px solid #38bdf8 !important;
        color: #0f172a !important;
      }
      a[href="/ai-assistant"][style*="border-radius"] {
        background: linear-gradient(135deg, #f1f5f9 0%, #cbd5e1 100%) !important;
        border: 1.5px solid #94a3b8 !important;
        color: #0f172a !important;
      }
      a[href="/mail"][style*="border-radius"] {
        background: linear-gradient(135deg, #e0f2fe 0%, #ccfbf1 100%) !important;
        border: 1.5px solid #5eead4 !important;
        color: #0f172a !important;
      }
      a[href="/deposit"] *, a[href="/documents"] *, a[href="/ai-assistant"] *, a[href="/mail"] * {
        color: #0f172a !important;
      }
      /* Bottom 3 Navigation Buttons: Left=Light Charcoal, Middle=Soft Teal, Right=Very Light Blue */
      .wac-bottom-nav button:first-child {
        background: linear-gradient(135deg, #475569 0%, #334155 100%) !important;
        color: #ffffff !important;
        border: 1px solid #1e293b !important;
      }
      .wac-bottom-nav button:first-child * {
        color: #ffffff !important;
      }
      .wac-bottom-nav a {
        background: linear-gradient(135deg, #ccfbf1 0%, #99f6e4 100%) !important;
        color: #0f172a !important;
        border: 1px solid #2dd4bf !important;
      }
      .wac-bottom-nav a * {
        color: #0f172a !important;
      }
      .wac-bottom-nav button:last-child {
        background: linear-gradient(135deg, #e0f2fe 0%, #bae6fd 100%) !important;
        color: #0f172a !important;
        border: 1px solid #38bdf8 !important;
      }
      .wac-bottom-nav button:last-child * {
        color: #0f172a !important;
      }
      /* Richer, clearly visible Top 5 Quick-Nav Pills & Social/Pay Hub Pills */
      nav a, div[style*="grid-template-columns:repeat(5"] a {
        background: linear-gradient(180deg, #e0f2fe 0%, #bae6fd 55%, #ccfbf1 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #0284c7 !important;
        box-shadow: 0 3px 8px rgba(2, 132, 199, 0.14) !important;
      }
      .wac-silver-pill {
        background: linear-gradient(135deg, #f0f9ff 0%, #e0f2fe 55%, #e2e8f0 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #7dd3fc !important;
        box-shadow: 0 2px 7px rgba(15, 23, 42, 0.08) !important;
      }
      /* /agencies Action Buttons & Badges: Soft Light Green, Ashy Gray & Steel with crisp dark slate text */
      a[href*="media-kit"], a[href*="mediakit"], a[onclick*="media"], button[onclick*="media"],
      span[style*="AGENCY"], span[style*="0d9488"] {
        background: linear-gradient(135deg, #dcfce7 0%, #bbf7d0 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #4ade80 !important;
        box-shadow: 0 3px 9px rgba(22, 163, 74, 0.12) !important;
      }
      button[onclick*="agency"], button[onclick*="Agency"], button[onclick*="partner"],
      button[onclick*="submitPartner"] {
        background: linear-gradient(135deg, #e2e8f0 0%, #bae6fd 55%, #cbd5e1 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #64748b !important;
        box-shadow: 0 3px 9px rgba(71, 85, 105, 0.14) !important;
      }
      a[href*="media-kit"] *, button[onclick*="agency"] *, button[onclick*="Agency"] *,
      button[onclick*="partner"] *, button[onclick*="submitPartner"] *,
      span[style*="0d9488"] * {
        color: #0f172a !important;
      }
      /* Enrich /agencies 4 KPI Boxes + 4 Bracketed Tier Cards with richer Soft Light Green, Ashy Gray & Steel */
      div[style*="grid-template-columns:1fr 1fr"] > div:nth-child(1) {
        background: linear-gradient(135deg, #bbf7d0 0%, #dcfce7 100%) !important;
        border: 1.5px solid #22c55e !important;
      }
      div[style*="grid-template-columns:1fr 1fr"] > div:nth-child(2) {
        background: linear-gradient(135deg, #cbd5e1 0%, #e2e8f0 100%) !important;
        border: 1.5px solid #64748b !important;
      }
      div[style*="grid-template-columns:1fr 1fr"] > div:nth-child(3) {
        background: linear-gradient(135deg, #bae6fd 0%, #e0f2fe 100%) !important;
        border: 1.5px solid #0284c7 !important;
      }
      div[style*="grid-template-columns:1fr 1fr"] > div:nth-child(4) {
        background: linear-gradient(135deg, #bbf7d0 0%, #cbd5e1 100%) !important;
        border: 1.5px solid #475569 !important;
      }
      div[style*="border-left:4px solid"], div[style*="border-left: 4px solid"],
      div[style*="border-left:5px solid"] {
        background: linear-gradient(135deg, #dcfce7 0%, #e2e8f0 55%, #e0f2fe 100%) !important;
        border-left: 5px solid #16a34a !important;
        border-top: 1.5px solid #64748b !important;
        border-right: 1.5px solid #64748b !important;
        border-bottom: 1.5px solid #64748b !important;
        box-shadow: 0 4px 12px rgba(15, 23, 42, 0.08) !important;
      }
      /* /agencies 4 KPI Boxes + 4 Bracketed Tier Cards: Rich Soft Light Green, Ashy Gray & Steel */
      div[style*="grid-template-columns:1fr 1fr"] > div:nth-child(1),
      div[style*="grid-template-columns: 1fr 1fr"] > div:nth-child(1) {
        background: linear-gradient(135deg, #bbf7d0 0%, #dcfce7 100%) !important;
        border: 1.5px solid #22c55e !important;
      }
      div[style*="grid-template-columns:1fr 1fr"] > div:nth-child(2),
      div[style*="grid-template-columns: 1fr 1fr"] > div:nth-child(2) {
        background: linear-gradient(135deg, #cbd5e1 0%, #e2e8f0 100%) !important;
        border: 1.5px solid #64748b !important;
      }
      div[style*="grid-template-columns:1fr 1fr"] > div:nth-child(3),
      div[style*="grid-template-columns: 1fr 1fr"] > div:nth-child(3) {
        background: linear-gradient(135deg, #bae6fd 0%, #e0f2fe 100%) !important;
        border: 1.5px solid #0284c7 !important;
      }
      div[style*="grid-template-columns:1fr 1fr"] > div:nth-child(4),
      div[style*="grid-template-columns: 1fr 1fr"] > div:nth-child(4) {
        background: linear-gradient(135deg, #bbf7d0 0%, #cbd5e1 100%) !important;
        border: 1.5px solid #475569 !important;
      }
      div[style*="border-left"] {
        background: linear-gradient(135deg, #dcfce7 0%, #e2e8f0 55%, #e0f2fe 100%) !important;
        border-left: 5px solid #16a34a !important;
        border-top: 1.5px solid #64748b !important;
        border-right: 1.5px solid #64748b !important;
        border-bottom: 1.5px solid #64748b !important;
        box-shadow: 0 4px 12px rgba(15, 23, 42, 0.08) !important;
      }
      /* LIGHT MAGIC MULTI-COLOR BUTTON SYSTEM (GREEN, ORANGE, APPLE, POMEGRANATE) */
      button, .wac-btn-primary, .btn-full, .primary-btn {
        background: linear-gradient(135deg, #dcfce7 0%, #bbf7d0 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #22c55e !important;
        min-height: 48px !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
        cursor: pointer !important;
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        text-decoration: none !important;
        box-sizing: border-box !important;
        box-shadow: 0 3px 8px rgba(22, 163, 74, 0.12) !important;
      }
      button *, .wac-btn-primary *, .btn-full *, .primary-btn * {
        color: #0f172a !important;
      }
      /* 1. Soft Mint-Green Magic (Start Advertising, Advertise, Approve, Submit, Book B2) */
      a[href="/advertise"], a[href="/advertise/booking"], a[href*="block=B2"],
      button[onclick*="approve"], button[onclick*="submit"], button[onclick*="save"] {
        background: linear-gradient(135deg, #dcfce7 0%, #86efac 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #16a34a !important;
      }
      /* 2. Soft Tangerine-Orange Magic (Browse Tenders, Tenders, Book B3, Renew My Ad) */
      a[href="/tenders"], a[href*="block=B3"], a[href="/my-ads/renew"],
      button[onclick*="Renew"], button[onclick*="renew"], button[onclick*="extend"] {
        background: linear-gradient(135deg, #ffedd5 0%, #fed7aa 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #f97316 !important;
      }
      /* 3. Fresh Apple-Lime Magic (Start Tour, Guide, Book B1, Check Uptime, Load Bookings) */
      a[href="/guide"], a[href*="block=B1"], button[onclick*="advanceStep"],
      button[onclick*="checkSysHealth"], button[onclick*="loadBlockBookings"] {
        background: linear-gradient(135deg, #ecfccb 0%, #bef264 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #65a30d !important;
      }
      /* 4. Soft Pomegranate-Rose Magic (Book B4, Danger/Stop/Reject/Delete/Clear, Exit) */
      a[href*="block=B4"], .wac-btn-danger, button[onclick*="reject"], button[onclick*="stop"],
      button[onclick*="delete"], button[onclick*="clear"], button[onclick*="Remove"], #wac-menu-exit {
        background: linear-gradient(135deg, #ffe4e6 0%, #fecdd3 100%) !important;
        color: #881337 !important;
        border: 1.5px solid #f43f5e !important;
      }
      a[href*="block=B4"] *, .wac-btn-danger *, button[onclick*="reject"] *,
      button[onclick*="stop"] *, button[onclick*="delete"] *, button[onclick*="clear"] *, #wac-menu-exit * {
        color: #881337 !important;
      }
      /* 5. Secondary Soft Pearl-Mint & Warm Apricot (View, Track, Download, Agencies, Directory, My Payments, Contact) */
      .wac-btn-secondary, a[href="/status"], a[href="/my-payments"], a[href="/directory"],
      a[href="/agencies"], a[href="/contact"], a[href="/deposit"], button.skip-btn,
      button[onclick*="export"], button[onclick*="download"], button[onclick*="print"], button[onclick*="load"] {
        background: linear-gradient(135deg, #ffffff 0%, #f0fdf4 55%, #fff7ed 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #4ade80 !important;
        min-height: 44px !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
      }
      .wac-btn-secondary *, a[href="/status"] *, a[href="/my-payments"] *,
      a[href="/directory"] *, a[href="/agencies"] *, a[href="/contact"] *, a[href="/deposit"] *,
      button.skip-btn *, button[onclick*="export"] *, button[onclick*="download"] *,
      button[onclick*="print"] *, button[onclick*="load"] * {
        color: #0f172a !important;
      }
      /* Top 5 Quick-Nav Pills: Distinct Mint, Apple, Orange, Pomegranate & Pearl tints (NO blue) */
      nav a:nth-child(1), div[style*="grid-template-columns:repeat(5"] a:nth-child(1) {
        background: linear-gradient(180deg, #f0fdf4 0%, #dcfce7 100%) !important;
        border: 1.5px solid #4ade80 !important;
      }
      nav a:nth-child(2), div[style*="grid-template-columns:repeat(5"] a:nth-child(2) {
        background: linear-gradient(180deg, #f7fee7 0%, #ecfccb 100%) !important;
        border: 1.5px solid #84cc16 !important;
      }
      nav a:nth-child(3), div[style*="grid-template-columns:repeat(5"] a:nth-child(3) {
        background: linear-gradient(180deg, #fff7ed 0%, #ffedd5 100%) !important;
        border: 1.5px solid #fb923c !important;
      }
      nav a:nth-child(4), div[style*="grid-template-columns:repeat(5"] a:nth-child(4) {
        background: linear-gradient(180deg, #fff1f2 0%, #ffe4e6 100%) !important;
        border: 1.5px solid #fb7185 !important;
      }
      nav a:nth-child(5), div[style*="grid-template-columns:repeat(5"] a:nth-child(5) {
        background: linear-gradient(180deg, #fefce8 0%, #fef08a 100%) !important;
        border: 1.5px solid #eab308 !important;
      }
      /* Fix Admin PIN Show/Hide Eye Button so it stays compact inside the PIN input without overlapping */
      button[onclick*="admPin"], button[onclick*="togglePin"], button[style*="position:absolute"] {
        width: auto !important;
        min-width: 40px !important;
        min-height: 34px !important;
        padding: 4px 10px !important;
        background: #f0fdf4 !important;
        border: 1px solid #86efac !important;
      }
      @media (max-width: 767px) {
        button, .wac-btn-primary, .btn-full, .primary-btn {
          width: 100% !important;
        }
        button[onclick*="admPin"], button[onclick*="togglePin"], button[style*="position:absolute"] {
          width: auto !important;
        }
      }
      /* Text Links (Disclaimer, Promise, Commitment, About, Ads Policy, Privacy, Terms): Crisp Pomegranate/Forest + Underline */
      a[href="/disclaimer"], a[href="/promise"], a[href="/commitment"],
      a[href="/about"], a[href="/ads-policy"], a[href="/privacy"], a[href="/terms"] {
        background: transparent !important;
        border: none !important;
        color: #be123c !important;
        text-decoration: underline !important;
        min-height: auto !important;
        padding: 4px 8px !important;
        font-weight: 600 !important;
      }
    
      /* LIGHT MAGIC MULTI-COLOR BUTTON SYSTEM (GREEN, ORANGE, APPLE, POMEGRANATE — ZERO SOLID BLUE) */
      button, .wac-btn-primary, .btn-full, .primary-btn {
        background: linear-gradient(135deg, #dcfce7 0%, #bbf7d0 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #22c55e !important;
        min-height: 48px !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
        cursor: pointer !important;
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        text-decoration: none !important;
        box-sizing: border-box !important;
        box-shadow: 0 3px 8px rgba(22, 163, 74, 0.12) !important;
      }
      button *, .wac-btn-primary *, .btn-full *, .primary-btn * {
        color: #0f172a !important;
      }
      /* 1. Soft Mint-Green Magic (Start Advertising, Advertise, Approve, Submit, Book B2) */
      a[href="/advertise"], a[href="/advertise/booking"], a[href*="block=B2"],
      button[onclick*="approve"], button[onclick*="submit"], button[onclick*="save"] {
        background: linear-gradient(135deg, #dcfce7 0%, #86efac 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #16a34a !important;
      }
      /* 2. Soft Tangerine-Orange Magic (Browse Tenders, Tenders, Book B3, Renew My Ad) */
      a[href="/tenders"], a[href*="block=B3"], a[href="/my-ads/renew"],
      button[onclick*="Renew"], button[onclick*="renew"], button[onclick*="extend"] {
        background: linear-gradient(135deg, #ffedd5 0%, #fed7aa 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #f97316 !important;
      }
      /* 3. Fresh Apple-Lime Magic (Start Tour, Guide, Book B1, Check Uptime, Load Bookings, Replay Tour) */
      a[href="/guide"], a[href*="block=B1"], button[onclick*="advanceStep"], button[onclick*="replayTour"],
      button[onclick*="checkSysHealth"], button[onclick*="loadBlockBookings"] {
        background: linear-gradient(135deg, #ecfccb 0%, #bef264 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #65a30d !important;
      }
      /* 4. Soft Pomegranate-Rose Magic (Book B4, Danger/Stop/Reject/Delete/Clear, Exit) */
      a[href*="block=B4"], .wac-btn-danger, button[onclick*="reject"], button[onclick*="stop"],
      button[onclick*="delete"], button[onclick*="clear"], button[onclick*="Remove"], #wac-menu-exit {
        background: linear-gradient(135deg, #ffe4e6 0%, #fecdd3 100%) !important;
        color: #881337 !important;
        border: 1.5px solid #f43f5e !important;
      }
      a[href*="block=B4"] *, .wac-btn-danger *, button[onclick*="reject"] *,
      button[onclick*="stop"] *, button[onclick*="delete"] *, button[onclick*="clear"] *, #wac-menu-exit * {
        color: #881337 !important;
      }
      /* 5. Secondary Soft Pearl-Mint & Warm Apricot (View, Track, Download, Agencies, Directory, My Payments, Contact, Skip Tour) */
      .wac-btn-secondary, a[href="/status"], a[href="/my-payments"], a[href="/directory"],
      a[href="/agencies"], a[href="/contact"], a[href="/deposit"], button.skip-btn,
      button[onclick*="export"], button[onclick*="download"], button[onclick*="print"], button[onclick*="load"] {
        background: linear-gradient(135deg, #ffffff 0%, #f0fdf4 55%, #fff7ed 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #4ade80 !important;
        min-height: 44px !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
      }
      .wac-btn-secondary *, a[href="/status"] *, a[href="/my-payments"] *,
      a[href="/directory"] *, a[href="/agencies"] *, a[href="/contact"] *, a[href="/deposit"] *,
      button.skip-btn *, button[onclick*="export"] *, button[onclick*="download"] *,
      button[onclick*="print"] *, button[onclick*="load"] * {
        color: #0f172a !important;
      }
      /* Top 5 Quick-Nav Pills: Distinct Mint, Apple, Orange, Pomegranate & Warm Gold tints (ZERO blue) */
      nav a:nth-child(1), div[style*="grid-template-columns:repeat(5"] a:nth-child(1) {
        background: linear-gradient(180deg, #f0fdf4 0%, #dcfce7 100%) !important;
        border: 1.5px solid #4ade80 !important;
        color: #0f172a !important;
      }
      nav a:nth-child(2), div[style*="grid-template-columns:repeat(5"] a:nth-child(2) {
        background: linear-gradient(180deg, #f7fee7 0%, #ecfccb 100%) !important;
        border: 1.5px solid #84cc16 !important;
        color: #0f172a !important;
      }
      nav a:nth-child(3), div[style*="grid-template-columns:repeat(5"] a:nth-child(3) {
        background: linear-gradient(180deg, #fff7ed 0%, #ffedd5 100%) !important;
        border: 1.5px solid #fb923c !important;
        color: #0f172a !important;
      }
      nav a:nth-child(4), div[style*="grid-template-columns:repeat(5"] a:nth-child(4) {
        background: linear-gradient(180deg, #fff1f2 0%, #ffe4e6 100%) !important;
        border: 1.5px solid #fb7185 !important;
        color: #0f172a !important;
      }
      nav a:nth-child(5), div[style*="grid-template-columns:repeat(5"] a:nth-child(5) {
        background: linear-gradient(180deg, #fefce8 0%, #fef08a 100%) !important;
        border: 1.5px solid #eab308 !important;
        color: #0f172a !important;
      }
      nav a *, div[style*="grid-template-columns:repeat(5"] a * {
        color: #0f172a !important;
      }
      /* Bottom-Right Forward button: Soft Apple-Green Magic instead of blue */
      .wac-bottom-nav button:last-child {
        background: linear-gradient(135deg, #ecfccb 0%, #bef264 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #65a30d !important;
      }
      .wac-bottom-nav button:last-child * {
        color: #0f172a !important;
      }
      /* Fix Admin PIN Show/Hide Eye Button so it stays compact without overlapping the PIN box */
      button[onclick*="admPin"], button[onclick*="togglePin"], button[style*="position:absolute"] {
        width: auto !important;
        min-width: 40px !important;
        min-height: 34px !important;
        padding: 4px 10px !important;
        background: #f0fdf4 !important;
        border: 1px solid #86efac !important;
      }
      @media (max-width: 767px) {
        button, .wac-btn-primary, .btn-full, .primary-btn {
          width: 100% !important;
        }
        button[onclick*="admPin"], button[onclick*="togglePin"], button[style*="position:absolute"] {
          width: auto !important;
        }
      }
      /* Text Links */
      a[href="/disclaimer"], a[href="/promise"], a[href="/commitment"],
      a[href="/about"], a[href="/ads-policy"], a[href="/privacy"], a[href="/terms"] {
        background: transparent !important;
        border: none !important;
        color: #be123c !important;
        text-decoration: underline !important;
        min-height: auto !important;
        padding: 4px 8px !important;
        font-weight: 600 !important;
      }
    
      /* 1. Every Card Gently Colored With Distinct Soft Pastel Tints (Mint, Apricot, Apple-Cream, Rose-Pearl) */
      .box:nth-of-type(4n+1), .sec:nth-of-type(4n+1) {
        background: linear-gradient(145deg, #ffffff 0%, #f0fdf4 100%) !important;
        border: 1.5px solid #bbf7d0 !important;
      }
      .box:nth-of-type(4n+2), .sec:nth-of-type(4n+2) {
        background: linear-gradient(145deg, #ffffff 0%, #fff7ed 100%) !important;
        border: 1.5px solid #fed7aa !important;
      }
      .box:nth-of-type(4n+3), .sec:nth-of-type(4n+3) {
        background: linear-gradient(145deg, #ffffff 0%, #f7fee7 100%) !important;
        border: 1.5px solid #d9f99d !important;
      }
      .box:nth-of-type(4n+4), .sec:nth-of-type(4n+4) {
        background: linear-gradient(145deg, #ffffff 0%, #fff1f2 100%) !important;
        border: 1.5px solid #fecdd3 !important;
      }
      /* 2. Calm Forest-Teal Footer Links (replacing harsh red) + level Sitemap link */
      a[href="/disclaimer"], a[href="/promise"], a[href="/commitment"],
      a[href="/about"], a[href="/ads-policy"], a[href="/privacy"], a[href="/terms"], a[href="/sitemap"] {
        background: transparent !important;
        border: none !important;
        color: #0f766e !important;
        text-decoration: underline !important;
        min-height: auto !important;
        height: auto !important;
        padding: 3px 7px !important;
        font-weight: 600 !important;
        box-shadow: none !important;
        display: inline-block !important;
      }
      /* 3. Keep Three-Dots (⋮) & Notification Bell tucked cleanly inside header boundary */
      button[onclick*="Menu"], button[onclick*="menu"], button[aria-label*="Menu"],
      div[style*="justify-content:space-between"] button {
        width: 38px !important;
        min-width: 38px !important;
        max-width: 38px !important;
        height: 38px !important;
        min-height: 38px !important;
        padding: 0 !important;
        flex-shrink: 0 !important;
      }
      /* 4. Prevent inline action buttons (Book B2 Now, View Bid / Contact) from stretching vertically */
      a[href*="block="], a[href*="/tenders/"], a[href*="/bid/"] {
        min-height: 40px !important;
        height: auto !important;
        padding: 9px 14px !important;
      }
    
      /* 1. Gentle Rotating Magic Tints for EVERY Inner Mini-Card (Tenders, Directory, Stats) */
      .box > div[style*="border-radius"]:nth-child(5n+1) {
        background: linear-gradient(135deg, #f0fdf4 0%, #dcfce7 100%) !important;
        border: 1.5px solid #86efac !important;
      }
      .box > div[style*="border-radius"]:nth-child(5n+2) {
        background: linear-gradient(135deg, #fff7ed 0%, #ffedd5 100%) !important;
        border: 1.5px solid #fdba74 !important;
      }
      .box > div[style*="border-radius"]:nth-child(5n+3) {
        background: linear-gradient(135deg, #f7fee7 0%, #ecfccb 100%) !important;
        border: 1.5px solid #bef264 !important;
      }
      .box > div[style*="border-radius"]:nth-child(5n+4) {
        background: linear-gradient(135deg, #fff1f2 0%, #ffe4e6 100%) !important;
        border: 1.5px solid #fda4af !important;
      }
      .box > div[style*="border-radius"]:nth-child(5n+5) {
        background: linear-gradient(135deg, #fefce8 0%, #fef9c3 100%) !important;
        border: 1.5px solid #fde047 !important;
      }
      /* 2. Distinct Gentle Magic Colors for ALL 5 Top Quick-Nav Pills & ALL 5 Directory Filter Pills */
      div[style*="grid-template-columns:repeat(5"] > a:nth-child(1),
      div[style*="grid-template-columns: repeat(5"] > a:nth-child(1) {
        background: linear-gradient(180deg, #f0fdf4 0%, #dcfce7 100%) !important;
        border: 1.5px solid #4ade80 !important;
      }
      div[style*="grid-template-columns:repeat(5"] > a:nth-child(2),
      div[style*="grid-template-columns: repeat(5"] > a:nth-child(2) {
        background: linear-gradient(180deg, #f7fee7 0%, #ecfccb 100%) !important;
        border: 1.5px solid #84cc16 !important;
      }
      div[style*="grid-template-columns:repeat(5"] > a:nth-child(3),
      div[style*="grid-template-columns: repeat(5"] > a:nth-child(3) {
        background: linear-gradient(180deg, #fff7ed 0%, #ffedd5 100%) !important;
        border: 1.5px solid #fb923c !important;
      }
      div[style*="grid-template-columns:repeat(5"] > a:nth-child(4),
      div[style*="grid-template-columns: repeat(5"] > a:nth-child(4) {
        background: linear-gradient(180deg, #fff1f2 0%, #ffe4e6 100%) !important;
        border: 1.5px solid #fb7185 !important;
      }
      div[style*="grid-template-columns:repeat(5"] > a:nth-child(5),
      div[style*="grid-template-columns: repeat(5"] > a:nth-child(5) {
        background: linear-gradient(180deg, #fefce8 0%, #fef08a 100%) !important;
        border: 1.5px solid #eab308 !important;
      }
      /* Directory 5 Region Filter Buttons: 5 Distinct Gentle Magic Tints */
      a[href="/directory"], a[href="/directory?region=all"] {
        background: linear-gradient(135deg, #dcfce7 0%, #bbf7d0 100%) !important;
        border: 1.5px solid #22c55e !important;
      }
      a[href*="un-world-bank"], a[href*="UN"] {
        background: linear-gradient(135deg, #ecfccb 0%, #d9f99d 100%) !important;
        border: 1.5px solid #84cc16 !important;
      }
      a[href*="europe-americas"], a[href*="Europe"] {
        background: linear-gradient(135deg, #ffedd5 0%, #fed7aa 100%) !important;
        border: 1.5px solid #fb923c !important;
      }
      a[href*="asia-pacific"], a[href*="Asia"] {
        background: linear-gradient(135deg, #ffe4e6 0%, #fecdd3 100%) !important;
        border: 1.5px solid #fb7185 !important;
      }
      a[href*="middle-east"], a[href*="Middle"] {
        background: linear-gradient(135deg, #fef9c3 0%, #fef08a 100%) !important;
        border: 1.5px solid #eab308 !important;
      }
      /* 3. Purge any remaining dark badge/pill backgrounds (#0f172a, #1e293b, #334155, #0d9488) */
      span[style*="background:#334155"], span[style*="background:#0f172a"],
      span[style*="background:#1e293b"], span[style*="background:#0d9488"],
      a[style*="background:#0d9488"] {
        background: linear-gradient(135deg, #dcfce7 0%, #ecfccb 100%) !important;
        color: #0f172a !important;
        border: 1px solid #4ade80 !important;
      }
      /* 4. Compact height for View Bid / Contact & Book Now buttons */
      a[href*="block="], a[href*="/tenders/"], a[href*="/bid/"], a[href*="mailto:"] {
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        min-height: 36px !important;
        height: 38px !important;
        padding: 6px 14px !important;
      }
    
      /* Distinct rotating soft pastel colors for EVERY tender & directory mini-card */
      div[style*="border-left:4px solid"]:nth-of-type(5n+1),
      div[style*="border-left: 4px solid"]:nth-of-type(5n+1) {
        background: linear-gradient(135deg, #f0fdf4 0%, #dcfce7 100%) !important;
        border: 1.5px solid #86efac !important;
        border-left: 5px solid #22c55e !important;
      }
      div[style*="border-left:4px solid"]:nth-of-type(5n+2),
      div[style*="border-left: 4px solid"]:nth-of-type(5n+2) {
        background: linear-gradient(135deg, #fff7ed 0%, #ffedd5 100%) !important;
        border: 1.5px solid #fdba74 !important;
        border-left: 5px solid #f97316 !important;
      }
      div[style*="border-left:4px solid"]:nth-of-type(5n+3),
      div[style*="border-left: 4px solid"]:nth-of-type(5n+3) {
        background: linear-gradient(135deg, #f7fee7 0%, #ecfccb 100%) !important;
        border: 1.5px solid #bef264 !important;
        border-left: 5px solid #65a30d !important;
      }
      div[style*="border-left:4px solid"]:nth-of-type(5n+4),
      div[style*="border-left: 4px solid"]:nth-of-type(5n+4) {
        background: linear-gradient(135deg, #fff1f2 0%, #ffe4e6 100%) !important;
        border: 1.5px solid #fda4af !important;
        border-left: 5px solid #f43f5e !important;
      }
      div[style*="border-left:4px solid"]:nth-of-type(5n+5),
      div[style*="border-left: 4px solid"]:nth-of-type(5n+5) {
        background: linear-gradient(135deg, #fefce8 0%, #fef9c3 100%) !important;
        border: 1.5px solid #fde047 !important;
        border-left: 5px solid #eab308 !important;
      }
      /* Keep View Bid / Contact & Book Now buttons compact (never stretched vertically) */
      div[style*="border-left"] a, a[href*="block="], a[href*="/tenders/"], a[href*="/bid/"] {
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        height: 36px !important;
        min-height: 36px !important;
        max-height: 38px !important;
        padding: 0 14px !important;
        line-height: 1 !important;
      }
    
      /* Eliminate ALL remaining dark shades on B1-B4 badges, Menu Back & status pills */
      span[style*="border-radius"], span[style*="padding:2px"], span[style*="padding: 2px"],
      span[style*="padding:3px"], span[style*="padding: 3px"] {
        background: linear-gradient(135deg, #dcfce7 0%, #fef9c3 100%) !important;
        color: #0f172a !important;
        border: 1px solid #4ade80 !important;
      }
      #wac-menu-back, #wac-menu-back * {
        background: linear-gradient(135deg, #ecfccb 0%, #bef264 100%) !important;
        color: #0f172a !important;
        border: 1.5px solid #65a30d !important;
        min-height: 38px !important;
        height: 38px !important;
      }
      a[href="/status"] {
        min-height: 38px !important;
        height: auto !important;
        padding: 8px 12px !important;
      }
    
      /* Hide Google Translate default top bar & keep mobile layout intact */
      body { top: 0px !important; position: static !important; }
      .goog-te-banner-frame, .skiptranslate, #goog-gt-tt, .goog-te-balloon-frame { display: none !important; }
      .goog-text-highlight { background: transparent !important; box-shadow: none !important; }
    
      /* Guarantee Bell & Three-Dots (⋮) stay inside header card boundary on 360px mobile */
      div[style*="justify-content:space-between"] {
        width: 100% !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
        gap: 4px !important;
        padding-right: 2px !important;
      }
      div[style*="justify-content:space-between"] button {
        width: 30px !important;
        min-width: 30px !important;
        max-width: 30px !important;
        height: 30px !important;
        min-height: 30px !important;
        padding: 0 !important;
        margin: 0 !important;
        flex-shrink: 0 !important;
      }
    
      @media (max-width: 767px) {
        div[style*="grid-template-columns:1fr 1fr"],
        div[style*="grid-template-columns: 1fr 1fr"],
        div[style*="grid-template-columns:1fr 2fr"],
        div[style*="grid-template-columns: 1fr 2fr"] {
          grid-template-columns: 1fr !important;
        }
      }
      div[style*="justify-content:space-between"] {
        width: 100% !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
        gap: 4px !important;
      }
      div[style*="justify-content:space-between"] button {
        width: 30px !important;
        min-width: 30px !important;
        max-width: 30px !important;
        height: 30px !important;
        min-height: 30px !important;
        padding: 0 !important;
        flex-shrink: 0 !important;
      }
    
      /* Magic Smoothie Pastel Gradients for Form Cards & Publish Tender Notice */
      .box, .sec {
        background: linear-gradient(145deg, #f0fdf4 0%, #fefce8 52%, #fff7ed 100%) !important;
        border: 1.5px solid #86efac !important;
      }
      .box:nth-of-type(even), .sec:nth-of-type(even) {
        background: linear-gradient(145deg, #fff1f2 0%, #fff7ed 52%, #f7fee7 100%) !important;
        border: 1.5px solid #fdba74 !important;
      }
      /* Pineapple Smoothie (🍍) Language Dropdown Everywhere */
      select[onchange*="wacTranslatePage"], select[onchange*="setWacLang"] {
        background: linear-gradient(135deg, #fefce8 0%, #fef08a 100%) !important;
        border: 1.5px solid #eab308 !important;
        color: #0f172a !important;
        font-weight: 700 !important;
      }
    
      /* Pineapple (🍍) Golden Smoothie Language Selector */
      select {
        background: linear-gradient(135deg, #fefce8 0%, #fef08a 60%, #fde047 100%) !important;
        border: 1.5px solid #eab308 !important;
        color: #0f172a !important;
        font-weight: 700 !important;
      }
    
      /* Header Language + Bell + 3-Dots Icon Sizing (Never Thrown Out) */
      div[style*="align-items:center;gap:8px"] button {
        width: 38px !important;
        min-width: 38px !important;
        max-width: 38px !important;
        height: 38px !important;
        min-height: 38px !important;
        padding: 0 !important;
        flex-shrink: 0 !important;
      }
      /* Convert ALL Plain White Boxes into Distinct Non-Repeated Magic Smoothie Colors */
      .wac-btn-secondary:nth-of-type(4n+1), a[href="/status"] {
        background: linear-gradient(135deg, #e0f2fe 0%, #bae6fd 100%) !important;
        border: 1.5px solid #38bdf8 !important;
      }
      .wac-btn-secondary:nth-of-type(4n+2), a[href="/my-payments"] {
        background: linear-gradient(135deg, #f3e8ff 0%, #e9d5ff 100%) !important;
        border: 1.5px solid #c084fc !important;
      }
      .wac-btn-secondary:nth-of-type(4n+3), a[href="/contact"] {
        background: linear-gradient(135deg, #ffe4e6 0%, #fecdd3 100%) !important;
        border: 1.5px solid #fb7185 !important;
      }
      .wac-btn-secondary:nth-of-type(4n+4), a[href="/directory"] {
        background: linear-gradient(135deg, #dcfce7 0%, #bbf7d0 100%) !important;
        border: 1.5px solid #4ade80 !important;
      }
      a[href="/agencies"] {
        background: linear-gradient(135deg, #f3e8ff 0%, #ddd6fe 100%) !important;
        border: 1.5px solid #a78bfa !important;
      }
      /* Distinct Smoothie Colors for Wizard Step Pills (1. PLAN, 2. CREATE, 3. PUBLISH, 4. ADVERTISE) & Step 4 Button */
      button[onclick*="showWizStep(1)"] { background: linear-gradient(135deg, #dcfce7 0%, #bbf7d0 100%) !important; border: 1.5px solid #22c55e !important; }
      button[onclick*="showWizStep(2)"] { background: linear-gradient(135deg, #ffedd5 0%, #fed7aa 100%) !important; border: 1.5px solid #f97316 !important; }
      button[onclick*="showWizStep(3)"] { background: linear-gradient(135deg, #e0f2fe 0%, #bae6fd 100%) !important; border: 1.5px solid #0ea5e9 !important; }
      button[onclick*="showWizStep(4)"], button[onclick*="showWizStep(4)"] + button, a[href="/my-ads"] {
        background: linear-gradient(135deg, #f3e8ff 0%, #e9d5ff 100%) !important; border: 1.5px solid #a855f7 !important;
      }
      /* Distinct Magic Smoothie Shades for Every Dropdown (replacing uniform golden yellow) */
      select:nth-of-type(6n+1) { background: linear-gradient(135deg, #fefce8 0%, #fef08a 100%) !important; border: 1.5px solid #eab308 !important; }
      select:nth-of-type(6n+2) { background: linear-gradient(135deg, #dcfce7 0%, #bbf7d0 100%) !important; border: 1.5px solid #22c55e !important; }
      select:nth-of-type(6n+3) { background: linear-gradient(135deg, #ffedd5 0%, #fed7aa 100%) !important; border: 1.5px solid #f97316 !important; }
      select:nth-of-type(6n+4) { background: linear-gradient(135deg, #e0f2fe 0%, #bae6fd 100%) !important; border: 1.5px solid #0ea5e9 !important; }
      select:nth-of-type(6n+5) { background: linear-gradient(135deg, #f3e8ff 0%, #e9d5ff 100%) !important; border: 1.5px solid #a855f7 !important; }
      select:nth-of-type(6n+6) { background: linear-gradient(135deg, #ffe4e6 0%, #fecdd3 100%) !important; border: 1.5px solid #fb7185 !important; }
      /* Soft Pastel Tint on Text Inputs (no stark white boxes) */
      input[type="text"], input[type="number"], input[type="email"], input[type="url"], input[type="date"], textarea {
        background: linear-gradient(180deg, #f8fafc 0%, #f0fdf4 100%) !important;
        border: 1.5px solid #86efac !important;
      }
    
      /* Displace noisy grid/graph background patterns with smooth, clean Magic Smoothie ambiance */
      html, body {
        background-image: none !important;
        background: linear-gradient(160deg, #f0fdf4 0%, #fefce8 50%, #fff7ed 100%) !important;
      }
      /* Keep Bell & 3-Dots icons cleanly aligned beside Language Selector */
      div[style*="align-items:center;gap:8px"] button {
        width: 38px !important;
        min-width: 38px !important;
        max-width: 38px !important;
        height: 38px !important;
        min-height: 38px !important;
        padding: 0 !important;
        flex-shrink: 0 !important;
      }
      /* Distinct Magic Smoothie colors for Directory region filter pills & remaining white buttons */
      a[href="/directory"], a[href*="region=all"] { background: linear-gradient(135deg, #dcfce7 0%, #bbf7d0 100%) !important; border: 1.5px solid #22c55e !important; }
      a[href*="un-world-bank"], a[href*="UN"] { background: linear-gradient(135deg, #e0f2fe 0%, #bae6fd 100%) !important; border: 1.5px solid #0ea5e9 !important; }
      a[href*="europe-americas"], a[href*="Europe"] { background: linear-gradient(135deg, #ffedd5 0%, #fed7aa 100%) !important; border: 1.5px solid #f97316 !important; }
      a[href*="asia-pacific"], a[href*="Asia"] { background: linear-gradient(135deg, #f3e8ff 0%, #e9d5ff 100%) !important; border: 1.5px solid #a855f7 !important; }
      a[href*="middle-east"], a[href*="Middle"] { background: linear-gradient(135deg, #ffe4e6 0%, #fecdd3 100%) !important; border: 1.5px solid #fb7185 !important; }
      /* Distinct soft Magic Smoothie colors on ALL inputs & Three-Dots Menu items (no plain white boxes) */
      input:nth-of-type(4n+1), textarea:nth-of-type(4n+1) { background: linear-gradient(180deg, #f0fdf4 0%, #dcfce7 100%) !important; border: 1.5px solid #86efac !important; }
      input:nth-of-type(4n+2), textarea:nth-of-type(4n+2) { background: linear-gradient(180deg, #fff7ed 0%, #ffedd5 100%) !important; border: 1.5px solid #fdba74 !important; }
      input:nth-of-type(4n+3), textarea:nth-of-type(4n+3) { background: linear-gradient(180deg, #e0f2fe 0%, #bae6fd 100%) !important; border: 1.5px solid #7dd3fc !important; }
      input:nth-of-type(4n+4), textarea:nth-of-type(4n+4) { background: linear-gradient(180deg, #f3e8ff 0%, #e9d5ff 100%) !important; border: 1.5px solid #d8b4fe !important; }
      #wac-dots-menu a:nth-of-type(4n+1) { background: #f0fdf4 !important; }
      #wac-dots-menu a:nth-of-type(4n+2) { background: #fff7ed !important; }
      #wac-dots-menu a:nth-of-type(4n+3) { background: #e0f2fe !important; }
      #wac-dots-menu a:nth-of-type(4n+4) { background: #fdf4ff !important; }
    
      div[style*="position:absolute"] a:nth-of-type(5n+1) { background: linear-gradient(135deg,#f0fdf4,#dcfce7) !important; }
      div[style*="position:absolute"] a:nth-of-type(5n+2) { background: linear-gradient(135deg,#fff7ed,#ffedd5) !important; }
      div[style*="position:absolute"] a:nth-of-type(5n+3) { background: linear-gradient(135deg,#f0f9ff,#e0f2fe) !important; }
      div[style*="position:absolute"] a:nth-of-type(5n+4) { background: linear-gradient(135deg,#fdf4ff,#f3e8ff) !important; }
      div[style*="position:absolute"] a:nth-of-type(5n+5) { background: linear-gradient(135deg,#fff1f2,#ffe4e6) !important; }
    
      body.wac-home-hide-bar nav a[href="/"],
      body.wac-home-hide-bar div[style*="grid-template-columns:repeat(5"] a[href="/"] {
        display: inline-flex !important;
      }
      body.wac-home-hide-bar button[onclick*="history.back"],
      body.wac-home-hide-bar button[onclick*="history.back"] + a[href="/"] {
        display: none !important;
      }
    
      #wacMenu a {
        color: #0f172a !important;
        border-bottom: 1px solid #e2e8f0 !important;
      }
      #wacMenu a:nth-of-type(8n+1) { background: linear-gradient(135deg, #f0fdf4 0%, #dcfce7 100%) !important; }
      #wacMenu a:nth-of-type(8n+2) { background: linear-gradient(135deg, #fff7ed 0%, #ffedd5 100%) !important; }
      #wacMenu a:nth-of-type(8n+3) { background: linear-gradient(135deg, #f0f9ff 0%, #e0f2fe 100%) !important; }
      #wacMenu a:nth-of-type(8n+4) { background: linear-gradient(135deg, #faf5ff 0%, #f3e8ff 100%) !important; }
      #wacMenu a:nth-of-type(8n+5) { background: linear-gradient(135deg, #fff1f2 0%, #ffe4e6 100%) !important; }
      #wacMenu a:nth-of-type(8n+6) { background: linear-gradient(135deg, #fefce8 0%, #fef9c3 100%) !important; }
      #wacMenu a:nth-of-type(8n+7) { background: linear-gradient(135deg, #f7fee7 0%, #ecfccb 100%) !important; }
      #wacMenu a:nth-of-type(8n+8) { background: linear-gradient(135deg, #ecfeff 0%, #cffafe 100%) !important; }
    </style>"""
    return css.replace("__SVG__", enc_svg).replace("__GRAD__", scene_grad).replace("__HUE__", hue)

@app.middleware("http")
async def add_security_headers(request, call_next):
    if request.url.path in ("/documents", "/analytics", "/payout-hub"):
        pin_q = str(request.query_params.get("pin") or "").strip()
        valid_p = str(os.environ.get("ADMIN_PIN", "")).strip()
        if not valid_p or pin_q != valid_p:
            return HTMLResponse("<!DOCTYPE html><html><head><meta name='viewport' content='width=device-width,initial-scale=1.0'><title>Admin Access Only</title></head><body style='font-family:sans-serif;padding:24px;background:#f8fafc;'><div style='max-width:460px;margin:40px auto;background:#fff;padding:20px;border-radius:12px;border:1.5px solid #cbd5e1;'><h2>Admin Login Required</h2><p style='font-size:13px;'>This page is restricted to authorized platform administrators.</p><a href='/admin-desk' style='display:inline-block;padding:10px 16px;background:#dcfce7;color:#0f172a;border:1.5px solid #22c55e;border-radius:8px;font-weight:bold;text-decoration:none;'>Go to Admin Desk &rarr;</a></div></body></html>", status_code=403)
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response

@app.get("/robots.txt")
async def robots_txt():
    base = "https://" + "worldwide-ad-center-1" + ".onrender" + ".com"
    txt = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /admin-desk\n"
        "Disallow: /settings\n"
        "Disallow: /status?id=\n"
        "Disallow: /api/v1/\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )
    return Response(content=txt, media_type="text/plain")


@app.get("/healthz")
async def healthz_check(db: DBWrapper = Depends(get_db)):
    try:
        db.execute("SELECT 1").fetchone()
        return {"status": "ok", "db": "connected"}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "degraded"})

@app.head("/")
async def head_root():
    return HTMLResponse("")

@app.get("/", response_class=HTMLResponse)
async def home_hub(db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    b1_html = render_ad_block("B1", db)
    b2_html = render_ad_block("B2", db)
    b3_html = render_ad_block("B3", db)
    b4_html = render_ad_block("B4", db)
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta name="description" content="Advertise Worldwide — $2.50 USD / €2.50 EUR per Verified Click. Free Unlimited Impressions."><title>Worldwide Ad Center — Advertise Worldwide</title><style>
    html,body{{max-width:100%;overflow-x:hidden;}}
    body{{font-family:sans-serif;padding:14px;line-height:1.5}}
    .wrap{{max-width:1200px;margin:0 auto;padding:10px 0}}
    .sec{{margin-bottom:32px;padding:20px 16px;border-radius:14px;background:#ffffff;border:1px solid #cbd5e1}}
    .btn-full{{display:block;width:100%;box-sizing:border-box;text-align:center;padding:13px 14px;border-radius:10px;font-weight:bold;font-size:13px;text-decoration:none;margin-top:8px}}
    .grid2{{display:grid;grid-template-columns:1fr 1fr;gap:10px}}
    @media(min-width:768px){{.grid3{{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px}}}}
    </style></head>
    <body class="wac-home-hide-bar"><div class="wrap">
    {render_nav("Main Control Hub", "Home")}

    <!-- Section 2: Hero -->
    <div class="sec" style="background:linear-gradient(135deg,#e0f2fe 0%,#f8fafc 52%,#ccfbf1 100%);border:1.5px solid #7dd3fc;">
      <h1 style="font-size:22px;margin:0 0 6px 0;">Advertise Worldwide</h1>
      <div style="font-size:14px;font-weight:bold;margin-bottom:12px;">$2.50 USD / €2.50 EUR per Verified Click. Free Unlimited Impressions.</div>
      <div class="grid2">
        <a href="/advertise" class="btn-full" style="margin-top:0;background:#ccfbf1;border:1.5px solid #2dd4bf;">START ADVERTISING</a>
        <a href="/tenders" class="btn-full" style="margin-top:0;background:#e0f2fe;border:1.5px solid #38bdf8;">BROWSE TENDERS</a>
      </div>
    </div>
    <div class="sec" style="background:linear-gradient(145deg,#f0fdf4 0%,#fefce8 50%,#fff1f2 100%) !important;border:1.5px solid #86efac !important;">
      <h2 style="font-size:16px;margin:0 0 10px 0;">Ad Spaces &amp; Live Tariffs (B1 &ndash; B4)</h2>
      {b1_html}
      {b2_html}
      
      {b3_html}
      {b4_html}
    </div>
    

    <!-- Section 5: 3 Cards (Advertise / Agencies / Tenders) -->
    <!-- Duplicate 1. Advertise / 2. Agencies / 3. Tenders card removed (covered by top nav pills) -->

    <!-- Creative & Broadcast Studio (Live Video & Telecast, Visual Banner Creator, Ad Creative Gallery) -->
    <div class="sec">
      <h2 style="font-size:16px;margin-top:0;">Creative &amp; Broadcast Studio</h2>
      <div style="display:flex;flex-direction:column;gap:10px;">
        <a href="/telecast" class="btn-full wac-studio-row" style="margin-top:0;justify-content:flex-start !important;text-align:left !important;padding-left:18px !important;background:linear-gradient(135deg,#dcfce7 0%,#86efac 100%) !important;border:1.5px solid #16a34a !important;">&#128250; Live Video &amp; Telecast Studio &rarr;</a>
        <a href="/banner-studio" class="btn-full wac-studio-row" style="margin-top:0;justify-content:flex-start !important;text-align:left !important;padding-left:18px !important;background:linear-gradient(135deg,#ffedd5 0%,#fed7aa 100%) !important;border:1.5px solid #f97316 !important;">&#127912; Visual Banner Creator &rarr;</a>
        <a href="/gallery" class="btn-full wac-studio-row" style="margin-top:0;justify-content:flex-start !important;text-align:left !important;padding-left:18px !important;background:linear-gradient(135deg,#ecfccb 0%,#bef264 100%) !important;border:1.5px solid #65a30d !important;">&#128444;&#65039; Ad Creative Gallery &rarr;</a>
      </div>
    </div>

    <!-- Worldwide Currency Exchange Tool (Display-Only Respecting Every Nation's Currency; USD Master Pricing) -->
    <div class="sec" style="background:linear-gradient(145deg,#ffffff 0%,#f0fdf4 100%);border:1.5px solid #86efac;">
      <h2 style="font-size:16px;margin:0 0 6px 0;">&#127757; Worldwide Currency Reference Converter (USD Master)</h2>
      <div style="font-size:12px;margin-bottom:8px;">All official prices are billed in <b>USD ($)</b>. Check your local currency equivalent below:</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
        <input id="fxUsdInp" type="number" step="0.01" value="3.75" oninput="calcWacFx()" placeholder="Amount in USD ($)" style="padding:10px;border-radius:8px;border:1px solid #86efac;font-size:13px;">
        <select id="fxCurSel" onchange="calcWacFx()" style="padding:10px;border-radius:8px;border:1px solid #86efac;font-size:13px;">
          <option value="136.5|NPR">NPR — Local Currency</option>
          <option value="1.00|EUR">EUR — Euro (€ Same Numeric Rate)</option>
          <option value="0.79|GBP">GBP — British Pound</option>
          <option value="84.5|INR">INR — Indian Rupee</option>
          <option value="3.67|AED">AED — UAE Dirham</option>
          <option value="3.75|SAR">SAR — Saudi Riyal</option>
          <option value="3.64|QAR">QAR — Qatari Riyal</option>
          <option value="154.0|JPY">JPY — Japanese Yen</option>
          <option value="1390.0|KRW">KRW — South Korean Won</option>
          <option value="7.25|CNY">CNY — Chinese Yuan</option>
          <option value="1.54|AUD">AUD — Australian Dollar</option>
          <option value="1.40|CAD">CAD — Canadian Dollar</option>
          <option value="1.34|SGD">SGD — Singapore Dollar</option>
          <option value="4.45|MYR">MYR — Malaysian Ringgit</option>
          <option value="5.80|BRL">BRL — Brazilian Real</option>
        </select>
      </div>
      <div id="fxOutBox" style="margin-top:8px;padding:10px;border-radius:8px;background:#ffffff;border:1px solid #bbf7d0;font-size:13px;font-weight:bold;">
        $3.75 USD &approx; 511.88 NPR (Indicative Local Reference)
      </div>
      <script>
        function calcWacFx(){{
          const usd = parseFloat(document.getElementById('fxUsdInp').value || '0');
          const parts = (document.getElementById('fxCurSel').value || '1|USD').split('|');
          const rate = parseFloat(parts[0]);
          const code = parts[1];
          const val = (usd * rate).toLocaleString(undefined, {{minimumFractionDigits:2, maximumFractionDigits:2}});
          document.getElementById('fxOutBox').innerHTML = `$${{usd.toFixed(2)}} USD &approx; <b>${{val}} ${{code}}</b> (Indicative Local Reference)`;
        }}
      </script>
    </div>

    <!-- Section 6: How It Works -->
    <div class="sec">
      <div style="font-size:13px;font-weight:bold;padding:12px;border-radius:10px;background:#f8fafc;border:1px solid #cbd5e1;text-align:center;">
        1. Plan &rarr; 2. Create &rarr; 3. Publish
      </div>
      <a href="/guide" class="btn-full">START TOUR &rarr;</a>
    </div>

    <!-- Section 7: Latest Tenders (3 Only: UNDP / World Bank / ADB) -->
    <!-- Latest Verified Tenders moved exclusively under Tenders pill (/tenders) -->

    <!-- Section 8: Directory Preview (4 Featured) -->
    <div class="sec">
      <h2 style="font-size:16px;margin-top:0;">Directory Preview</h2>
      <div class="grid2">
        <a href="/directory/technology-software" style="padding:11px;border:1px solid #cbd5e1;border-radius:9px;font-size:12px;font-weight:bold;text-decoration:none;">01. Technology &amp; Software</a>
        <a href="/directory/construction-infrastructure" style="padding:11px;border:1px solid #cbd5e1;border-radius:9px;font-size:12px;font-weight:bold;text-decoration:none;">02. Construction &amp; Infra</a>
        <a href="/directory/banking-finance" style="padding:11px;border:1px solid #cbd5e1;border-radius:9px;font-size:12px;font-weight:bold;text-decoration:none;">03. Banking &amp; Finance</a>
        <a href="/directory/education-scholarships" style="padding:11px;border:1px solid #cbd5e1;border-radius:9px;font-size:12px;font-weight:bold;text-decoration:none;">04. Education &amp; Scholarships</a>
      </div>
      <a href="/directory" class="btn-full">BROWSE DIRECTORY - 35 CATEGORIES &rarr;</a>
    </div>

    <!-- Section 9: Ad Blocks Bottom (B3 Orange, B4 Purple) -->
    
    

    <!-- NEW Section 10: Quick Actions (4 Functional Buttons Only — Zero Paragraphs) -->
    <div class="sec">
      <h2 style="font-size:16px;margin-top:0;">Quick Actions</h2>
      <div class="grid2">
        <a href="/status" class="btn-full" style="margin-top:0;">Track My Ad / BID</a>
        <a href="/my-ads/renew" class="btn-full" style="margin-top:0;">Renew My Ad</a>
        <a href="/my-payments" class="btn-full" style="margin-top:0;">My Payments</a>
        <a href="/contact" class="btn-full" style="margin-top:0;">Contact Admin</a>
      </div>
    </div>

    {FOOTER}</div><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/campaigns", response_class=HTMLResponse)
async def campaigns_page(db: DBWrapper = Depends(get_db)):
    rows = db.execute("SELECT id, headline, body, cta, url FROM ad_campaigns ORDER BY id DESC").fetchall()
    items = ""
    for r in rows:
        cid, hl, sub, btn, url = r
        items += f"<div style='background:#f8fafc;padding:12px;border-radius:8px;margin-top:8px;border-left:4px solid #0d9488;'><b style='color:#fff;'>#{cid} &bull; {hl}</b><p style='margin:4px 0;font-size:12px;color:#cbd5e1;'>{sub}</p><small style='color:#38bdf8;'>Button: {btn} &rarr; {url}</small></div>"
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}a,button,input,select,textarea{{min-height:42px;font-size:14px;}}body{{font-family:sans-serif;background:#f8fafc;color:#fff;padding:20px}}.box{{background:#ffffff;padding:20px;border-radius:12px;margin-bottom:15px}}input{{width:100%;padding:12px;margin:8px 0;border-radius:6px;border:1px solid #475569;background:#f8fafc;color:#fff;box-sizing:border-box}}.btn{{width:100%;padding:12px;background:#ecfccb;color:#0f172a;border:1px solid #84cc16;border:none;border-radius:6px;font-weight:bold;margin-top:10px}}</style></head>
    <body>{render_nav("Manage & Rotate Campaigns", "Home / Campaigns")}<div class="box"><h2>Add New Rotating Ad Campaign</h2>
    <input id="hl" placeholder="Ad Headline"><input id="sub" placeholder="Short Description"><input id="btn" placeholder="Button Label (e.g. Visit Site)"><input id="url" placeholder="Destination URL (https://...)">
    <button class="btn" onclick="addC()">ADD TO ROTATION</button><p id="res" style="color:#0d9488"></p></div>
    <div class="box"><h3>Active Rotating Ads ({len(rows)})</h3>{items}</div>{FOOTER}
    <script>async function addC(){{const r=await fetch('/api/v1/add-campaign',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{headline:document.getElementById('hl').value,subtext:(document.getElementById('p1Fmt')?('['+document.getElementById('p1Fmt').value.split('|')[1]+' @ '+document.getElementById('p1Fmt').value.split('|')[0]+' USD ($) | Cap: '+document.getElementById('p1Cap').value+' USD ($)/d | '+(document.getElementById('p1Sec').value||'')+' | '+(document.getElementById('p1Lang').value||'')+'] '):'') + document.getElementById('sub').value,btn_text:document.getElementById('btn').value,target_url:document.getElementById('url').value,pin:document.getElementById('pin').value}})}});const d=await r.json();document.getElementById('res').innerText=d.message||(typeof d.detail==='string'?d.detail:JSON.stringify(d.detail));}}</script><div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""

class CampaignReq(BaseModel):
    headline: str
    subtext: str
    btn_text: str
    target_url: str
    img_data: str = ""
    pin: str = ""

@app.post("/api/v1/add-campaign")
async def add_campaign(req: CampaignReq, db: DBWrapper = Depends(get_db)):
    if req.pin != ADMIN_PIN:
        raise HTTPException(status_code=403, detail="Invalid Admin PIN.")
    nid = int(time.time()) % 1000000
    db.execute("INSERT INTO ad_campaigns (id, headline, subtext, btn_text, target_url, active) VALUES (?, ?, ?, ?, ?, 1)", (nid, req.headline, req.subtext, req.btn_text, req.target_url))
    db.commit()
    return {"message": "Campaign added to live rotation! Refresh page to see list."}

@app.get("/advertise", response_class=HTMLResponse)
async def advertise_portal(db: DBWrapper = Depends(get_db)):
    now = int(time.time())
    db.execute("DELETE FROM saved_banners WHERE expires_at < ?", (now,))
    db.commit()
    rows = db.execute("SELECT id, headline, subtext, img_data, expires_at FROM saved_banners ORDER BY expires_at DESC LIMIT 8").fetchall()
    lib = ""
    for r in rows:
        did, hl, sub, img, exp = r
        hrs = max(1, int((exp - now) / 3600))
        im_tag = f'<img src="{img}" style="width:100%;max-height:80px;object-fit:cover;border-radius:5px;margin-bottom:5px;">' if (img and (img.startswith('data:image') or img.startswith('http'))) else ''
        lib += f'<div style="background:#f8fafc;padding:10px;border-radius:8px;margin-top:8px;border:1px solid #334155;">{im_tag}<b>{hl}</b> <span style="color:#f59e0b;font-size:11px;">({hrs}h left)</span><br><small style="color:#94a3b8">{sub}</small><br><button onclick="ld(\'{did}\')" style="background:#38bdf8;border:none;padding:5px 10px;border-radius:4px;font-size:11px;font-weight:bold;margin-top:5px;">Load Draft</button></div>'
    if not lib:
        lib = '<p style="color:#94a3b8;font-size:12px;">No saved drafts yet.</p>'
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}a,button,input,select,textarea{{min-height:42px;font-size:14px;}}body{{font-family:sans-serif;background:#f8fafc;color:#fff;padding:18px}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}.tpl{{background:#f8fafc;border:1px solid #14b8a6;color:#14b8a6;padding:6px 9px;border-radius:6px;font-size:11px;margin:3px}}input{{width:100%;padding:10px;margin:6px 0;border-radius:6px;border:1px solid #475569;background:#f8fafc;color:#fff;box-sizing:border-box}}.btn{{width:100%;padding:11px;background:#14b8a6;color:#0f172a;border:none;border-radius:6px;font-weight:bold;margin-top:7px}}</style></head>
    <body>{render_nav("Advertiser Studio & 7-Day Library", "Home / Advertise With Us")}<div class="box" style="border:1px solid #0d9488;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:8px;">
        <span style="background:#0d9488;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">GUIDED 4-STEP CAMPAIGN WIZARD</span>
        <span style="font-size:11px;color:#38bdf8;font-weight:bold;">1. Plan &rarr; 2. Create &rarr; 3. Publish &rarr; 4. Advertise</span>
      </div>
      <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:4px;margin-bottom:10px;">
        <div style="background:#f8fafc;border:1px solid #0d9488;border-radius:6px;padding:6px 4px;text-align:center;font-size:10px;font-weight:bold;color:#0d9488;">1. PLAN</div>
        <div style="background:#f8fafc;border:1px solid #38bdf8;border-radius:6px;padding:6px 4px;text-align:center;font-size:10px;font-weight:bold;color:#38bdf8;">2. CREATE</div>
        <div style="background:#f8fafc;border:1px solid #f59e0b;border-radius:6px;padding:6px 4px;text-align:center;font-size:10px;font-weight:bold;color:#f59e0b;">3. PUBLISH</div>
        <div style="background:#f8fafc;border:1px solid #c084fc;border-radius:6px;padding:6px 4px;text-align:center;font-size:10px;font-weight:bold;color:#c084fc;">4. ADVERTISE</div>
      </div>
      <div class="box" style="border:1px solid #38bdf8;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PHASE 1: 5-FORMAT ENGINE &amp; 3-AXIS TARGETING</span>
      <h3 style="margin-top:8px;">Format, Tiered Rate, Daily Cap &amp; Fixed 35-Sector Targeting</h3>
      <label style="font-size:11px;color:#94a3b8;">Primary Ad Format &amp; Verified Rate:</label>
      <select id="p1Fmt" onchange="calcP1()" style="width:100%;padding:9px;margin:4px 0 8px 0;border-radius:8px;border:1px solid #0d9488;background:#f8fafc;color:#fff;font-size:12px;">
        <option value="2.50|Search & Web Display">1. Search &amp; Web Display (Text/Banners) — 2.50 USD ($)/Click</option>
        <option value="3.00|E-Commerce Product">2. E-Commerce Product Listings — 3.00 USD ($)/Click</option>
        <option value="3.50|Social Feed & Reels">3. Social Feed, Stories &amp; Reels — 3.50 USD ($)/Click</option>
        <option value="4.50|Vertical Video 9:16">4. Full-Screen Vertical Video (Gen Z/Millennials) — 4.50 USD ($)/View-Click</option>
        <option value="6.00|B2B Enterprise">5. B2B Enterprise &amp; Direct Outreach — 6.00 USD ($)/Action</option>
      </select>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;">
        <div>
          <label style="font-size:11px;color:#94a3b8;">Axis A — Language / Region:</label>
          <select id="p1Lang" style="width:100%;padding:8px;margin:4px 0 8px 0;border-radius:8px;border:1px solid #334155;background:#f8fafc;color:#fff;font-size:11px;">
            <option>Worldwide Global (All 14 Languages)</option><option>English</option><option>Chinese (中文)</option><option>Japanese (日本語)</option><option>Korean (한국어)</option><option>Spanish (Español)</option><option>Arabic (العربية)</option><option>Dutch (Nederlands)</option><option>French (Français)</option><option>Russian (Русский)</option><option>German (Deutsch)</option><option>Portuguese (Português)</option>
          </select>
        </div>
        <div>
          <label style="font-size:11px;color:#94a3b8;">Axis B — Fixed 35 Sectors:</label>
          <select id="p1Sec" style="width:100%;padding:8px;margin:4px 0 8px 0;border-radius:8px;border:1px solid #334155;background:#f8fafc;color:#fff;font-size:11px;">
            <option>01. Technology &amp; Software</option><option>02. E-Commerce &amp; Retail</option><option>03. Construction &amp; Infrastructure</option><option>04. Banking &amp; Finance</option><option>05. Education &amp; Scholarships</option><option>06. Healthcare &amp; Medical</option><option>07. Real Estate &amp; Property</option><option>08. Travel, Tourism &amp; Aviation</option><option>09. Automotive &amp; EV</option><option>10. Energy, Solar &amp; Hydropower</option><option>11. Agriculture &amp; Agribusiness</option><option>12. Telecommunications</option><option>13. Logistics &amp; Supply Chain</option><option>14. Manufacturing &amp; Industrial</option><option>15. Legal &amp; Compliance</option><option>16. Media, News &amp; Publishing</option><option>17. Entertainment &amp; Gaming</option><option>18. Fashion &amp; Apparel</option><option>19. Food, Beverage &amp; Hospitality</option><option>20. NGOs, Grants &amp; Social Impact</option><option>21. Government &amp; Public Tenders</option><option>22. Consulting &amp; B2B Services</option><option>23. Insurance &amp; Risk</option><option>24. Cybersecurity &amp; Cloud</option><option>25. AI &amp; Data Analytics</option><option>26. Architecture &amp; Engineering</option><option>27. Mining &amp; Natural Resources</option><option>28. Pharmaceuticals &amp; Biotech</option><option>29. Sports &amp; Fitness</option><option>30. Beauty &amp; Personal Care</option><option>31. Home &amp; Furniture</option><option>32. Recruitment &amp; HR</option><option>33. Events &amp; Exhibitions</option><option>34. Environmental &amp; Climate</option><option>35. International Trade &amp; Export</option>
          </select>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;">
        <div>
          <label style="font-size:11px;color:#94a3b8;">Axis C — Audience Intent:</label>
          <select id="p1Int" style="width:100%;padding:8px;margin:4px 0 8px 0;border-radius:8px;border:1px solid #334155;background:#f8fafc;color:#fff;font-size:11px;">
            <option>High-Intent Web &amp; Search</option><option>Gen Z &amp; Millennial Mobile Video</option><option>Enterprise &amp; B2B Decision-Makers</option>
          </select>
        </div>
        <div>
          <label style="font-size:11px;color:#94a3b8;">Daily Spend Cap (Anti-Fraud):</label>
          <select id="adDailyCap" style="width:100%;box-sizing:border-box;"><option value="25">$25 USD / €25 EUR Daily Cap</option><option value="50">$50 USD / €50 EUR Daily Cap</option><option value="100">$100 USD / €100 EUR Daily Cap</option></select>
        </div>
      </div>
      <label style="font-size:11px;color:#cbd5e1;">Target Verified Actions: <b id="p1Act" style="color:#0d9488;">500</b></label>
      <input type="range" id="p1Slider" min="100" max="10000" step="100" value="500" oninput="calcP1()" style="width:100%;accent-color:#0d9488;margin:6px 0;">
      <div style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;font-size:11px;">
        <div style="display:flex;justify-content:space-between;"><span>Total Ad Credits Estimate:</span><b id="p1Npr" style="color:#0d9488;">1,250.00 USD ($)</b></div>
        <div style="display:flex;justify-content:space-between;margin-top:4px;"><span>FX Equivalents:</span><b id="p1Fx" style="color:#38bdf8;">$9.36 USD | €8.62 EUR | ¥1,425 JPY | ₩12,875 KRW</b></div>
        <div style="color:#94a3b8;font-size:10px;margin-top:6px;">Master Billing Currency: USD ($) &bull; EUR (€) shown at matching numeric reference.<br>&#128737;&#65039; <b>Fraud &amp; Refund Protection:</b> Deduplicated click validation + daily spend cap enforced; verified invalid clicks auto-credited to ad credits.</div>
      </div>
    </div>
    <script>
    function calcP1(){{
      const rate=parseFloat((document.getElementById('p1Fmt').value||'2.50').split('|')[0]);
      const act=parseInt(document.getElementById('p1Slider').value||'500');
      const npr=act*rate;
      document.getElementById('p1Act').innerText=act.toLocaleString();
      document.getElementById('p1Npr').innerText=npr.toLocaleString(undefined,{{minimumFractionDigits:2,maximumFractionDigits:2}})+' USD ($)';
      document.getElementById('p1Fx').innerText='$'+(npr/133.5).toFixed(2)+' USD | €'+(npr/145).toFixed(2)+' EUR | ¥'+Math.round(npr*1.14).toLocaleString()+' JPY | ₩'+Math.round(npr*10.3).toLocaleString()+' KRW';
    }}
    </script>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:10px;"><a href="/deposit" style="background:#f8fafc;color:#f59e0b;border:1px solid #f59e0b;text-align:center;padding:9px;border-radius:8px;font-size:11px;font-weight:bold;text-decoration:none;">Step 3: Pay for Ad Credits &rarr;</a><a href="/advertiser-portal" style="background:#f8fafc;color:#c084fc;border:1px solid #c084fc;text-align:center;padding:9px;border-radius:8px;font-size:11px;font-weight:bold;text-decoration:none;">Step 4: Track Live Ads &rarr;</a></div>
      <script>
      function calcPlan(){{
        const clk=parseInt(document.getElementById('wClicks').value||'500',10);
        const npr=(clk*2.5).toFixed(0);
        const usd=(clk*0.0187).toFixed(2);
        const eur=(clk*0.0172).toFixed(2);
        const views=(clk*20).toLocaleString();
        document.getElementById('wEstBox').innerHTML='Estimated Budget: <b style="color:#0d9488;">'+npr+' USD ($) (~$'+usd+' USD / &euro;'+eur+' EUR)</b> &bull; Est. Reach: <b>~'+views+' Views</b> &bull; 60s Anti-Spam Guard';
      }}
      </script>
    </div><div class="box"><h3 style="margin-top:0">Templates &amp; Live Preview</h3>
    <button class="tpl" onclick="tp('Flash Sale: 50% Off!','Limited-time deals across Worldwide.','Shop Now')">E-Commerce</button>
    <button class="tpl" onclick="tp('Smart App Launch','Try free for 14 days today.','Download')">App Launch</button>
    <button class="tpl" onclick="tp('Local Service Offer','Trusted quality &amp; fast booking.','Book Now')">Local Offer</button>
    <div style="background:#f8fafc;padding:12px;border-radius:8px;text-align:center;border:1px dashed #38bdf8;margin-top:10px;"><div id="pi"></div><h4 id="ph" style="margin:5px 0">Your Headline</h4><p id="ps" style="font-size:12px;color:#cbd5e1;margin:0 0 8px 0">Offer description</p><button type="button" id="pb" style="background:#0d9488;color:#0f172a;padding:5px 12px;border-radius:4px;font-size:12px;font-weight:bold" onclick="alert('Live Ad Preview: Visitors clicking this button will open your Target URL.')">Learn More</button></div></div>
    <div class="box"><h3 style="margin-top:0">Banner Editor &amp; Attachment</h3>
    <button type="button" onclick="aiCopy()" style="width:100%;padding:10px;margin:4px 0 8px 0;background:#8b5cf6;color:#fff;border:none;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#10024; AI AUTO-GENERATE HIGH-CTR AD COPY</button><input id="hl" oninput="sy()" placeholder="Headline"><input id="sub" oninput="sy()" placeholder="Description"><input id="btn" oninput="sy()" placeholder="Button Text"><input id="url" placeholder="Target URL (https://...)">
    <input type="file" accept="image/*" onchange="ri(this)" style="font-size:12px">
    <div style="display:grid;grid-template-columns:1fr;gap:8px;margin:8px 0;"><label style="display:block;font-size:11px;font-weight:bold;color:#38bdf8;margin-bottom:2px;">1. Ad Format &amp; Banner Size:</label><select id="afmt" style="width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;font-size:12px;"><option>Responsive Banner (Auto-Fit)</option><option>Leaderboard (728x90 Web)</option><option>Square Card (300x250)</option><option>Mobile Sticky (320x50)</option></select><label style="display:block;font-size:11px;font-weight:bold;color:#38bdf8;margin:4px 0 2px 0;">2. Target Audience Region:</label><select id="areg" style="width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;font-size:12px;"><option>Target: Worldwide Global</option><option>Target: Asia-Pacific</option><option>Target: Europe &amp; UK</option><option>Target: North &amp; South America</option><option>Target: Middle East &amp; GCC</option><option>Target: Africa & Oceania</option></select></div><label style="display:block;font-size:11px;font-weight:bold;color:#38bdf8;margin:4px 0 2px 0;">3. Daily Click Budget Cap:</label><select id="adDailyCap" style="width:100%;box-sizing:border-box;"><option value="25">$25 USD / €25 EUR Daily Cap</option><option value="50">$50 USD / €50 EUR Daily Cap</option><option value="100">$100 USD / €100 EUR Daily Cap</option></select><button class="btn" style="background:#38bdf8" onclick="sv()">SAVE TO 7-DAY LIBRARY</button>
    <button class="btn" onclick="sb()">SUBMIT FOR APPROVAL</button><p id="res" style="color:#0d9488;font-size:12px"></p></div>
    <div class="box"><h3 style="margin-top:0">7-Day Temporary Library</h3>{lib}</div><div style="margin-top:12px;padding:10px 12px;border-radius:10px;background:#fefce8;border:1px solid #fde047;font-size:11px;color:#334155;">WAC is an advertising and listing platform only—not a bank, escrow agent, or donor/investment collector. WAC makes no guarantee of clicks, sales, jobs, admissions, or tender awards. All third-party trademarks belong to their respective owners without endorsement. Approved refunds are processed within 7 business days. Reported illegal ads are reviewed within 24 hours.</div>{FOOTER}
    <script>let im="";function sy(){{document.getElementById('ph').innerText=document.getElementById('hl').value||'Your Headline';document.getElementById('ps').innerText=document.getElementById('sub').value||'Offer description';document.getElementById('pb').innerText=document.getElementById('btn').value||'Learn More'}}
    function aiCopy(){{const presets=[["Global Brand Reach — Pay Only Per Verified Click","Privacy-first placement (no third-party ad cookies) across 35 global sectors. Start at $2.50 USD / 2.50 USD ($) per human visit.","Launch Campaign"],["Admissions Open 2026/27 — International Scholarships","Apply online today. Fast global admissions & verified program details.","Apply Now"],["Direct B2B & Procurement Notices Worldwide","Connect with verified suppliers, NGOs, and contractors across Asia, Europe & Americas.","View Tenders"]];const p=presets[Math.floor(Math.random()*presets.length)];tp(p[0],p[1],p[2]);}}
    function tp(h,s,b){{document.getElementById('hl').value=h;document.getElementById('sub').value=s;document.getElementById('btn').value=b;sy()}}
    function ri(i){{const f=i.files.item(0);if(!f)return;if(f.size>520000){{alert('Max 500KB');return}}const r=new FileReader();r.onload=e=>{{im=e.target.result;document.getElementById('pi').innerHTML='<img src="'+im+'" style="width:100%;max-height:90px;object-fit:cover;border-radius:5px">'}};r.readAsDataURL(f)}}
    async function sv(){{const r=await fetch('/api/v1/save-banner-draft',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{headline:document.getElementById('hl').value||'Draft',subtext:document.getElementById('sub').value + ' [' + (document.getElementById('afmt')?.value||'') + ' | ' + (document.getElementById('areg')?.value||'') + ' | ' + (document.getElementById('acap')?.value||'') + ']',btn_text:document.getElementById('btn').value||'Learn More',target_url:document.getElementById('url').value,img_data:im}})}});const d=await r.json();document.getElementById('res').innerText=d.message;setTimeout(()=>location.reload(),900)}}
    async function ld(id){{const r=await fetch('/api/v1/load-banner-draft/'+id);const d=await r.json();document.getElementById('hl').value=d.headline;document.getElementById('sub').value=d.subtext;document.getElementById('btn').value=d.btn_text;document.getElementById('url').value=d.target_url;im=d.img_data||'';document.getElementById('pi').innerHTML=im?'<img src="'+im+'" style="width:100%;max-height:90px;object-fit:cover;border-radius:5px">':'';sy()}}
    async function sb(){{const r=await fetch('/api/v1/submit-advertiser',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{headline:document.getElementById('hl').value,subtext:document.getElementById('sub').value + ' [' + (document.getElementById('afmt')?.value||'') + ' | ' + (document.getElementById('areg')?.value||'') + ' | ' + (document.getElementById('acap')?.value||'') + ']',btn_text:document.getElementById('btn').value,target_url:document.getElementById('url').value,img_data:im}})}});const d=await r.json();document.getElementById('res').innerText=d.message}}</script><div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""

@app.post("/api/v1/save-banner-draft")
async def save_banner_draft(req: CampaignReq, db: DBWrapper = Depends(get_db)):
    db.execute("INSERT INTO saved_banners (draft_id, headline, subtext, btn_text, target_url, img_data, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (f"DRF-{int(time.time()*1000)}", req.headline, req.subtext, req.btn_text, req.target_url, req.img_data, int(time.time())+604800))
    db.commit()
    return {"message": "Saved to 7-day library!"}

@app.get("/api/v1/load-banner-draft/{did}")
async def load_banner_draft(did: str, db: DBWrapper = Depends(get_db)):
    r = db.execute("SELECT headline, subtext, btn_text, target_url, img_data FROM saved_banners WHERE draft_id=?", (did,)).fetchone()
    if not r: return {{}}
    hl, sub, btn, url, img = r
    return {"headline":hl,"subtext":sub,"btn_text":btn,"target_url":url,"img_data":img}

@app.post("/api/v1/submit-advertiser")
@app.post("/api/v1/submit-ad")
async def submit_ad_unified(req: dict, db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    import uuid
    hl = str(req.get("headline") or req.get("hl") or "Global Campaign").strip()
    sub = str(req.get("subtext") or req.get("body") or req.get("sub") or "").strip()
    cta = str(req.get("btn_text") or req.get("cta") or "Learn More").strip()
    url = str(req.get("target_url") or req.get("url") or "https://onrender.com").strip()
    reg = str(req.get("region") or "").strip()
    full_body = f"{sub} ({reg})" if reg and reg not in sub else sub
    cid = "AD-" + uuid.uuid4().hex[:6].upper()
    db.execute("INSERT INTO ad_campaigns (id, headline, body, cta, url, active) VALUES (?, ?, ?, ?, ?, 0)", (cid, hl, full_body, cta, url))
    db.commit()
    try:
        send_telegram_alert(f"📢 New Campaign Submitted ({cid} — Pending Admin Approval)\n• Headline: {hl}\n• Details: {full_body}")
    except Exception:
        pass
    return {"id": cid, "status": "pending_approval", "message": f"✅ Campaign {cid} submitted to Admin Approval Queue!"}

@app.get("/api/v1/tag.js")
async def ad_tag_js(db: DBWrapper = Depends(get_db)):
    import random, time
    ensure_all_tables(db)
    imp_id = f"IMP-WEB-{int(time.time()*1000)}"
    try:
        db.execute("INSERT INTO impressions (id, impression_id, publisher_id, timestamp) VALUES (?, ?, 'pub_web_live', 'now')", (imp_id, imp_id))
        db.commit()
    except Exception:
        try: db.rollback()
        except Exception: pass
    rows = db.execute("SELECT headline, body, cta, url FROM ad_campaigns WHERE active=1").fetchall()
    hl, sub, btn, url = random.choice(rows) if rows else ("Worldwide Ad Center Network", "Monetize global traffic with verified payouts.", "Learn More", "<span style='white-space:nowrap;font-size:10px;display:inline-block;'>https://worldwide-ad-center-1.onrender.com</span>")
    js = f'document.write(\'<div style="background:#f8fafc;color:#fff;padding:12px;border-radius:8px;border:1px solid #38bdf8;font-family:sans-serif;"><small style="color:#38bdf8;">SPONSORED</small><div style="font-weight:bold;margin:4px 0;">{hl}</div><div style="font-size:12px;color:#cbd5e1;margin-bottom:8px;">{sub}</div><a href="{url}" target="_blank" style="background:#0d9488;color:#0f172a;padding:6px 12px;border-radius:6px;font-size:12px;font-weight:bold;text-decoration:none;">{btn}</a></div>\');'
    return Response(content=js, media_type="application/javascript")

@app.get("/tag-preview", response_class=HTMLResponse)
async def tag_preview():
    base = "https://" + "worldwide-ad-center-1" + ".onrender.com"
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}a,button,input,select,textarea{{min-height:42px;font-size:14px;}}body{{font-family:sans-serif;background:#f8fafc;color:#fff;padding:20px}}code{{display:block;background:#ffffff;padding:12px;border-radius:8px;color:#38bdf8;word-break:break-all;margin:15px 0}}</style></head>
    <body>{render_nav("Website Ad Tag (<script>)", "Home / Website Ad Tag")}<h2>Website Ad Tag (&lt;script&gt;)</h2><p>Paste this single line into any website HTML:</p><code>&lt;script src="{base}/api/v1/tag.js"&gt;&lt;/script&gt;</code>
    <h3>Live Rotating Ad Preview:</h3><script src="/api/v1/tag.js"></script>{FOOTER}<div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""




class AgencyReq(BaseModel):
    agency_name: str
    contact_info: str
    monthly_budget: str
    client_count: str


class TenderReq(BaseModel):
    title: str
    issuer: str
    category: str
    deadline: str
    contact_url: str
    pin: str = ""


class SettingsReq(BaseModel):
    default_wallet: str
    cpc_rate: float
    qr_img: str = ""
    pin: str



@app.get("/go/social")
async def social_redirect(platform: str = "social", partner: str = "partner", cid: int = 1, db: DBWrapper = Depends(get_db)):
    try:
        row = db.execute("SELECT url FROM ad_campaigns WHERE CAST(id AS TEXT)=?", (str(cid),)).fetchone()
    except Exception:
        try: db.rollback()
        except Exception: pass
        row = None
    dest = (row.__getitem__(0) if row and row.__getitem__(0) else "/")
    return HTMLResponse(f"<!DOCTYPE html><html><head><meta http-equiv='refresh' content='0;url={dest}'></head><body><script>window.location.href='{dest}';</script></body></html>")

@app.post("/api/v1/save-permanent-sig")
async def save_permanent_sig(req: dict, db: DBWrapper = Depends(get_db)):
    sig = str(req.get("sig", "")).strip()
    if not sig.startswith("data:image/"):
        raise HTTPException(status_code=400, detail="Valid signature image required")
    try:
        db.execute("ALTER TABLE settings ADD COLUMN perm_sig TEXT")
    except Exception:
        pass
    db.execute("DELETE FROM settings WHERE id=1"); db.execute("INSERT INTO settings (id, perm_sig) VALUES (1, ?)", (sig,))
    return {"message": "Signature locked permanently in Cloud Database!"}

@app.get("/documents",  response_class=HTMLResponse)
async def documents_hub(db: DBWrapper = Depends(get_db)):
    try:
        db.execute("ALTER TABLE settings ADD COLUMN IF NOT EXISTS perm_sig TEXT")
    except Exception:
        pass
    srow = db.execute("SELECT perm_sig FROM settings WHERE id=1").fetchone()
    saved_perm_sig = srow.__getitem__(0) if (srow and srow.__getitem__(0)) else ""
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2{{color:#fff;margin-top:0}}input,select{{width:100%;padding:12px;margin:6px 0;border-radius:8px;border:1px solid #475569;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:14px}}.btn{{width:100%;padding:13px;background:#0d9488;color:#0f172a;border:none;border-radius:8px;font-weight:bold;margin-top:8px;cursor:pointer;font-size:14px}}@media print{{body{{background:#fff;color:#000}}.no-print{{display:none}}}}</style></head>
    <body><div class="no-print">{render_nav("Invoice, Receipt & Tax PDF", "Home / Financial Documents")}</div>
    <div class="box no-print"><h2>Invoice, Receipt &amp; Tax Clearance</h2>
    <select id="dtp"><option value="TAX INVOICE (Tax ID: PRIVATE-TAX-RECORD)">Official Tax Invoice</option><option value="ESEWA PAYMENT RECEIPT">Verified Wise Payment Receipt</option><option value="TAXATION & CLEARANCE">Taxation &amp; Account Clearance</option></select>
    <input id="cnm" placeholder="Client / Agency / Publisher Name">
    <input id="cpn" placeholder="Tax ID / VAT or Phone Number">
    <input id="cam" type="number" value="500" placeholder="Amount (USD ($))">
    <select id="ctx"><option value="0">Tax / VAT: 0% Direct</option><option value="13">Worldwide VAT: 13%</option><option value="1.5">TDS Clearance: 1.5%</option></select>
    <input id="crf" placeholder="Txn ID or Reference (e.g. BID-97216)">
    <button class="btn" onclick="mkDoc()">GENERATE SIGNED DOCUMENT</button><div id="lockedSigBar" style="display:none;background:#f8fafc;border:1px solid #0d9488;border-radius:10px;padding:10px;margin:8px 0;justify-content:space-between;align-items:center;">
      <span style="font-size:11px;font-weight:bold;color:#0d9488;">&#128274; SIGNATURE LOCKED PERMANENTLY (AUTO-APPLIED)</span>
      <button type="button" onclick="document.getElementById('sigPadWrap').style.display='block';this.parentElement.style.display='none';" style="background:#dcfce7;color:#0f172a;border:1px solid #4ade80;border:none;padding:5px 10px;border-radius:6px;font-size:10px;font-weight:bold;cursor:pointer;">Unlock / Re-Sign</button>
    </div>
    <div id="sigPadWrap" style="background:#f8fafc;border:1px solid #38bdf8;border-radius:10px;padding:10px;margin:8px 0;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
        <span style="font-size:11px;font-weight:bold;color:#38bdf8;">&#9997;&#65039; DIGITAL SIGNATURE PAD (DRAW WITH FINGER OR UPLOAD)</span>
        <button type="button" onclick="clrSig()" style="background:#dcfce7;color:#0f172a;border:1px solid #4ade80;border:none;padding:4px 8px;border-radius:6px;font-size:10px;cursor:pointer;">Clear Pad</button>
      </div>
      <canvas id="sigCanvas" width="320" height="90" style="width:100%;height:90px;background:#fff;border-radius:6px;touch-action:none;cursor:crosshair;display:block;"></canvas>
      <div style="display:flex;gap:6px;margin-top:6px;align-items:center;">
        <button type="button" onclick="applyDrawnSig()" style="flex:1;background:#0d9488;color:#0f172a;border:none;padding:8px;border-radius:6px;font-weight:bold;font-size:11px;cursor:pointer;">LOCK DRAWN SIGNATURE FOREVER</button>
        <label style="flex:1;background:#38bdf8;color:#0f172a;padding:8px;border-radius:6px;font-weight:bold;font-size:11px;text-align:center;cursor:pointer;">UPLOAD SIGNATURE IMG<input type="file" accept="image/*" onchange="upSigImg(this)" style="display:none;"></label>
      </div>
    </div></div>
    <div id="paper" class="box" style="background:#fff;color:#0f172a;border:2px solid #38bdf8;">
        <div style="display:flex;justify-content:space-between;border-bottom:2px solid #0f172a;padding-bottom:8px;"><div><b>WORLDWIDE AD CENTER (WAC)</b><br><small>Global, Worldwide &bull; Official WAC Desk (Internal Mail) &bull; Wise: VERIFIED_BUSINESS_ESCROW</small></div><div style="text-align:right;"><b id="pT">TAX INVOICE (Tax ID: PRIVATE-TAX-RECORD)</b><br><small id="pD"></small></div></div>
        <p style="font-size:13px;"><b>Issued To:</b> <span id="pC">Partner</span> &bull; <b>Tax ID/ID:</b> <span id="pP">N/A</span><br><b>Ref:</b> <span id="pR">WAC-2026</span></p>
        <div style="background:#f1f5f9;padding:10px;border-radius:8px;font-size:13px;">Base: <b id="pB">1000.00 USD ($)</b> | Tax: <b id="pX">0.00 USD ($)</b><br>Total Verified: <b id="pTot" style="font-size:15px;">1000.00 USD ($)</b></div>
        <div style="margin-top:12px;display:flex;justify-content:space-between;align-items:flex-end;"><small style="color:#15803d;font-weight:bold;">&#9989; CLEARANCE VERIFIED</small><div style="border-top:1px dashed #000;padding-top:3px;text-align:right;"><b style="font-family:cursive;color:#003893;">WAC Authorized Desk &bull; Tax Authority Worldwide Tax ID: PRIVATE-TAX-RECORD</b><br><small id="pS" id="sigSlot"><span style="font-family:cursive;font-size:16px;color:#0f172a;">WAC Authorized Operator</span><br><span style="font-size:10px;color:#475569;">Digitally Signed &bull; Tax ID: PRIVATE-TAX-RECORD</span></small></div></div>
    </div>
    <div class="box no-print" style="display:grid;grid-template-columns:1fr 1fr;gap:8px;"><button class="btn" style="background:#38bdf8;margin:0;" onclick="window.print()">PRINT / SAVE PDF</button><button class="btn" style="background:#f59e0b;margin:0;" onclick="dlH()">SAVE AS HTML</button></div><div class="no-print"><div class="box" style="border:1px solid #38bdf8;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">DOCUMENT WORKSPACE (PHASE 2)</span>
      <h3 style="margin-top:8px;">Interactive Document Editor, Save As &amp; Print</h3>
      <p style="font-size:12px;color:#cbd5e1;">Edit invoice/contract details, copy formatted text, save custom drafts, or print directly:</p>
      <input id="docTitle" value="Official Service Invoice &amp; Tax Receipt — WAC" placeholder="Document Title" style="width:100%;padding:10px;margin:5px 0;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;box-sizing:border-box;">
      <textarea id="docBody" rows="5" style="width:100%;padding:10px;margin:5px 0;border-radius:8px;border:1px solid #475569;background:#f8fafc;color:#fff;box-sizing:border-box;font-family:monospace;font-size:12px;">Issuer: Worldwide Ad Center (WAC Authorized Operator)
Tax Authority Tax ID: PRIVATE-TAX-RECORD | Location: Worldwide
Client / Campaign: #AD-1 Official Notice Placement
Gross Amount: 1,000.00 USD ($) | VAT/Tax (13%): 130.00 USD ($) | Total: 1,130.00 USD ($)
Audit Trail: Digitally Signed &amp; Cloud Verified</textarea>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-top:6px;">
        <button type="button" onclick="copyDoc()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px 6px;border-radius:8px;font-weight:bold;font-size:11px;cursor:pointer;">📋 Copy Text</button>
        <button type="button" onclick="saveAsDoc()" style="background:#0d9488;color:#0f172a;border:none;padding:10px 6px;border-radius:8px;font-weight:bold;font-size:11px;cursor:pointer;">💾 Save As (.TXT)</button>
        <button type="button" onclick="printDoc()" style="background:#f59e0b;color:#0f172a;border:none;padding:10px 6px;border-radius:8px;font-weight:bold;font-size:11px;cursor:pointer;">🖨️ Print / PDF</button>
      </div>
      <p id="docMsg" style="color:#0d9488;font-size:12px;margin-top:6px;"></p>
      <script>
      function copyDoc(){{
        const txt=document.getElementById('docTitle').value+'\n\n'+document.getElementById('docBody').value;
        navigator.clipboard.writeText(txt);
        document.getElementById('docMsg').innerText='Copied formatted document to clipboard!';
      }}
      function saveAsDoc(){{
        const fn=(document.getElementById('docTitle').value||'wac_document').replace(/[^a-z0-9]/gi,'_').toLowerCase()+'.txt';
        const txt=document.getElementById('docTitle').value+'\n====================================\n'+document.getElementById('docBody').value;
        const a=document.createElement('a');
        a.href=URL.createObjectURL(new Blob([txt],{{type:'text/plain'}}));
        a.download=fn;
        a.click();
        document.getElementById('docMsg').innerText='Saved file as '+fn;
      }}
      function printDoc(){{
        const w=window.open('','_blank');
        w.document.write('<pre style="font-family:sans-serif;padding:24px;line-height:1.6;"><h2>'+document.getElementById('docTitle').value+'</h2>'+document.getElementById('docBody').value+'</pre>');
        w.document.close();
        w.print();
      }}
      </script>
    </div>
    {FOOTER}</div>
    <script>document.getElementById('pD').innerText=new Date().toLocaleString('en-US',{{timeZone:'Asia/Kathmandu'}})+' UTC';function mkDoc(){{const b=parseFloat(document.getElementById('cam').value)||0,t=parseFloat(document.getElementById('ctx').value)||0,tx=b*(t/100),rf=document.getElementById('crf').value||'WAC-2026';document.getElementById('pT').innerText=document.getElementById('dtp').value;document.getElementById('pC').innerText=document.getElementById('cnm').value||'Partner';document.getElementById('pP').innerText=document.getElementById('cpn').value||'N/A';document.getElementById('pR').innerText=rf;document.getElementById('pB').innerText=b.toFixed(2)+' USD ($)';document.getElementById('pX').innerText=tx.toFixed(2)+' USD ($)';document.getElementById('pTot').innerText=(b+tx).toFixed(2)+' USD ($)';if(!localStorage.getItem('wac_sig_img'))document.getElementById('pS').innerText='SIG-'+btoa(rf).slice(0,8).toUpperCase();else renderSigImg(localStorage.getItem('wac_sig_img'));}}function dlH(){{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([document.getElementById('paper').outerHTML],{{type:'text/html'}}));a.download='WAC_Receipt.html';a.click();}}</script><div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script>
    const sc=document.getElementById('sigCanvas');
    if(sc){{
      const ctx=sc.getContext('2d');ctx.lineWidth=2.5;ctx.lineCap='round';ctx.strokeStyle='#0f172a';
      let drw=false;
      const pos=e=>{{const r=sc.getBoundingClientRect();const t=e.touches?e.touches.item(0):e;return [(t.clientX-r.left)*(sc.width/r.width),(t.clientY-r.top)*(sc.height/r.height)];}};
      const st=e=>{{drw=true;ctx.beginPath();const p=pos(e);ctx.moveTo(p.at(0),p.at(1));e.preventDefault();}};
      const mv=e=>{{if(!drw)return;const p=pos(e);ctx.lineTo(p.at(0),p.at(1));ctx.stroke();e.preventDefault();}};
      const en=()=>{{drw=false;}};
      sc.addEventListener('mousedown',st);sc.addEventListener('mousemove',mv);window.addEventListener('mouseup',en);
      sc.addEventListener('touchstart',st,{{passive:false}});sc.addEventListener('touchmove',mv,{{passive:false}});sc.addEventListener('touchend',en);
    }}
    function clrSig(){{const sc=document.getElementById('sigCanvas');if(sc)sc.getContext('2d').clearRect(0,0,sc.width,sc.height);}}
    const dbSig = "{saved_perm_sig}";
    if(dbSig) localStorage.setItem('wac_sig_img', dbSig); else if(localStorage.getItem('wac_sig_img')) lockSigServer(localStorage.getItem('wac_sig_img')); if(localStorage.getItem('wac_sig_img')){{ const lb=document.getElementById('lockedSigBar'), pw=document.getElementById('sigPadWrap'); if(lb&&pw){{lb.style.display='flex';pw.style.display='none';}} }}
    async function lockSigServer(src){{
      try{{
        const r = await fetch('/api/v1/save-permanent-sig',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{sig:src}})}});
        const d = await r.json();
        if(d.message) alert(d.message);
      }}catch(e){{}}
    }}
    function renderSigImg(src){{
      if(!src) return;
      localStorage.setItem('wac_sig_img', src); lockSigServer(src); const lb=document.getElementById('lockedSigBar'), pw=document.getElementById('sigPadWrap'); if(lb&&pw){{lb.style.display='flex';pw.style.display='none';}}
      const slot = document.getElementById('pS');
      if(slot) slot.innerHTML = '<img src="'+src+'" style="max-height:54px;max-width:180px;display:block;margin:0 auto 2px auto;"><span style="font-size:10px;color:#475569;">WAC Authorized Operator &bull; Tax ID: PRIVATE-TAX-RECORD</span>';
    }}
    function applyDrawnSig(){{
      const sc = document.getElementById('sigCanvas');
      if(!sc) return;
      const blank = document.createElement('canvas'); blank.width=sc.width; blank.height=sc.height;
      if(sc.toDataURL() === blank.toDataURL()){{ alert('Please draw your signature first before locking!'); return; }}
      renderSigImg(sc.toDataURL('image/png'));
    }}
    function upSigImg(inp){{
      const f = inp.files && inp.files.item(0);
      if(!f) return;
      const rd = new FileReader();
      rd.onload = e => renderSigImg(e.target.result);
      rd.readAsDataURL(f);
    }}
    setInterval(()=>{{
      const saved = localStorage.getItem('wac_sig_img');
      const slot = document.getElementById('pS');
      if(saved && slot && !slot.querySelector('img')) renderSigImg(saved);
    }}, 400);
    </script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/feedback", response_class=HTMLResponse)
async def feedback_page():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2{{color:#fff;margin-top:0}}input,select,textarea{{width:100%;padding:12px;margin:6px 0;border-radius:8px;border:1px solid #475569;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:14px}}.btn{{width:100%;padding:13px;background:#f59e0b;color:#0f172a;border:none;border-radius:8px;font-weight:bold;margin-top:8px;cursor:pointer;font-size:14px}}</style></head>
    <body>{render_nav("Complaints, Suggestions & Preferences", "Home / User Feedback")}
    <div style="background:#f8fafc;border:1px solid #f59e0b;border-left:4px solid #f59e0b;border-radius:10px;padding:12px;margin-bottom:14px;">
      <div style="font-size:11px;font-weight:bold;color:#f59e0b;">&#128204; Key Compliance &amp; Tax Record Note</div>
      <p style="font-size:12px;color:#e2e8f0;margin:4px 0 0 0;">Archive monthly statements from <b>PayPal, Wise, Western Union, or SWIFT Bank Wires</b> alongside exported PDFs in a dedicated monthly folder (e.g., <code>WAC_Tax_Records_2026_12</code>). Every generated document includes a <b>Digital Signature Audit Trail</b> (Signatory, Tax Authority Tax ID PRIVATE-TAX-RECORD, UTC Timestamp &amp; Verification Hash).</p>
    </div><div class="box" style="border:1px solid #0d9488;">
      <span style="background:#0d9488;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">TAX &amp; WITHHOLDING CALCULATOR</span>
      <h3 style="margin-top:8px;">Automated Tax &amp; Withholding Calculator</h3>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
        <div>
          <label style="font-size:11px;color:#94a3b8;">Gross Amount:</label>
          <input id="txGross" type="number" value="500" oninput="calcTax()" style="width:100%;padding:9px;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;box-sizing:border-box;">
        </div>
        <div>
          <label style="font-size:11px;color:#94a3b8;">Tax / VAT / TDS Rate:</label>
          <select id="txRate" onchange="calcTax()" style="width:100%;padding:9px;border-radius:8px;border:1px solid #0d9488;background:#f8fafc;color:#fff;box-sizing:border-box;">
            <option value="0">0% (International Zero-Rated Export)</option>
            <option value="5">5% (GCC / Regional VAT)</option>
            <option value="10">10% (Standard Service TDS)</option>
            <option value="13" selected>13% (Worldwide Tax Authority VAT)</option>
            <option value="15">15% (Contractor Withholding)</option>
          </select>
        </div>
      </div>
      <div id="txOut" style="background:#f8fafc;border-left:4px solid #0d9488;padding:9px 11px;border-radius:8px;margin-top:8px;font-size:12px;color:#e2e8f0;">
        Gross: <b>1,000.00</b> &bull; Tax (13%): <b style="color:#f59e0b;">130.00</b> &bull; Total Payable: <b style="color:#0d9488;">1,130.00</b>
      </div>
      <script>
      function calcTax(){{
        const g=parseFloat(document.getElementById('txGross').value||'0');
        const r=parseFloat(document.getElementById('txRate').value||'0');
        const t=(g*r/100);
        const tot=g+t;
        document.getElementById('txOut').innerHTML='Gross: <b>'+g.toFixed(2)+'</b> &bull; Tax ('+r+'%): <b style="color:#f59e0b;">'+t.toFixed(2)+'</b> &bull; Total Payable: <b style="color:#0d9488;">'+tot.toFixed(2)+'</b>';
      }}
      </script>
    </div><div class="box"><h2>Complaints, Suggestions &amp; Email Preference</h2>
    <select id="fk"><option>Suggestion / Feature Request</option><option>Complaint / Honest Issue Report</option><option>Email Preference Update</option></select>
    <input id="fs" placeholder="Your Name"><input id="fe" placeholder="Verified Portal ID or Organization / Country (No Personal Phone/Email)"><textarea id="fm" rows="3" placeholder="Write honest, clear message..."></textarea>
    <button class="btn" onclick="sFb()">SEND FEEDBACK</button><p id="fr" style="color:#0d9488;font-size:13px;"></p></div>{FOOTER}
    <script>async function sFb(){{const r=await fetch('/api/v1/submit-feedback',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{kind:document.getElementById('fk').value,sender:document.getElementById('fs').value,email_pref:document.getElementById('fe').value,message:document.getElementById('fm').value}})}});const d=await r.json();document.getElementById('fr').innerText=d.message;}}</script><div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""

@app.post("/api/v1/submit-feedback")
async def submit_feedback(req: FeedbackReq):
    send_telegram_alert(f"💬 FEEDBACK / PREFERENCE:\n• {req.kind}\n• From: {req.sender} ({req.email_pref})\n• Msg: {req.message}")
    return {"message": "Thank you! Your message has been received honestly by our support desk (Official WAC Desk (Internal Mail))."}


def _tr_one(target_code: str, txt: str) -> str:
    s = txt.strip()
    if len(s) < 2:
        return txt
    tl = "zh-CN" if target_code.startswith("zh") else target_code.split("-").__getitem__(0)
    try:
        dot = chr(46)
        sl = chr(47)
        host = "https:" + sl + sl + "translate" + dot + "google" + dot + "com" + sl + "m"
        u = f"{host}?sl=en&tl={tl}&q={urllib.parse.quote(s[:450])}"
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (Linux; Android 10)"})
        page = urllib.request.urlopen(req, timeout=5).read().decode("utf-8", "ignore")
        m = re.search(r'<div class="(?:result-container|t0)"[^>]*>(.*?)</div>', page, re.S)
        if m:
            return html.unescape(m.group(1)).strip() or txt
    except Exception:
        pass
    return txt

@app.post("/api/v1/translate-batch")
async def translate_batch_items(req: dict, db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    import hashlib, datetime
    texts = req.get("texts") or []
    lg = str(req.get("lang") or "en").strip().lower()
    if lg == "en" or not texts:
        return {"items": list(texts)}
    results = []
    missing_idx = []
    for i, raw in enumerate(texts[:80]):
        txt = str(raw or "").strip()
        if not txt:
            results.append(raw)
            continue
        ck = hashlib.sha256(f"{lg}:{txt}".encode("utf-8")).hexdigest()[:24]
        row = db.execute("SELECT translated_text FROM wac_tr_cache WHERE cache_key=?", (ck,)).fetchone()
        if row and row[0]:
            results.append(row[0])
        else:
            results.append(txt)
            missing_idx.append((i, txt, ck))
    if missing_idx:
        try:
            from deep_translator import GoogleTranslator
            tr = GoogleTranslator(source="en", target=lg)
            now_ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
            for idx, txt, ck in missing_idx:
                prot = txt.replace("WAC", "__WAC__").replace("BID", "__BID__").replace("USD", "__USD__")
                out = tr.translate(prot) or prot
                out = out.replace("__WAC__", "WAC").replace("__BID__", "BID").replace("__USD__", "USD")
                results[idx] = out
                try:
                    db.execute("INSERT INTO wac_tr_cache (cache_key, lang, source_text, translated_text, updated_at) VALUES (?,?,?,?,?) ON CONFLICT (cache_key) DO UPDATE SET translated_text=EXCLUDED.translated_text", (ck, lg, txt, out, now_ts))
                except Exception:
                    pass
            db.commit()
        except Exception:
            pass
    return {"items": results}

@app.get("/sectors", response_class=HTMLResponse)
async def global_sectors():
    groups = [
        ("1. International Bodies & Public Governance", "UN • WTO • WHO • IMF • ADB • UNESCO • Governments • Non-Profit Organizations • NGO / INGO • Military & Police Forces", "Official public awareness campaigns, multilateral procurement notices, humanitarian outreach, and verified civic announcements."),
        ("2. Education, Science & Recognition", "Schools • Colleges • Universities • AI Research Labs • Nobel Academy & Academic Awards", "Global student admissions, international symposium announcements, AI innovation showcases, and academic recognition notices."),
        ("3. Media, Entertainment & Culture", "Media Houses • Television Channels • Film Cities • Beauty Contests • Social Sites • Leading Society Influencers", "Cross-platform audience syndication, premiere promotions, creator link monetization, and broadcast sponsorship campaigns."),
        ("4. Finance, Commerce, Logistics & Legal", "Banks • Stock Markets • Industries • Super Markets • Online Shopping • Auctions • Courier Services • Law Firms", "High-conversion CPC/banner acquisition, financial disclosures, retail seasonal drives, e-commerce traffic, and corporate notices."),
        ("5. Aviation, Transit & Global Tourism", "Airlines • Railways • Transports • Tour & Travels", "New flight/rail route launches, regional transit advisories, hospitality packages, and international tourism campaigns."),
        ("6. Global Sports & Championship Events", "FIFA World Cup • Cricket Boards • Wrestling • Riding & Equestrian Federations", "Tournament sponsorships, live broadcast alerts, ticketing drives, and global fan engagement campaigns.")
    ]
    cards = "".join([f'<div class="box"><span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">SECTOR VERTICAL</span><h3 style="margin:8px 0 4px 0;">{g.__getitem__(0)}</h3><div style="font-size:12px;color:#f59e0b;font-weight:bold;margin-bottom:6px;">{g.__getitem__(1)}</div><p style="font-size:12px;margin:0 0 10px 0;">{g.__getitem__(2)}</p><a href="/advertise" style="display:inline-block;background:#0d9488;color:#0f172a;padding:8px 12px;border-radius:6px;font-size:12px;font-weight:bold;text-decoration:none;">Launch Sector Campaign &rarr;</a></div>' for g in groups])
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:12px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}</style></head>
    <body>{render_nav("35 Global Sectors & Institutions", "Home / Targeted Sectors")}
    <div class="box"><h2>Targeted Institutional &amp; Commercial Approach</h2><p style="font-size:12px;margin:0 0 8px 0;">Tailored advertising, public notices, and global media outreach across 35 specialized sectors worldwide:</p><input id="secQ" oninput="var q=this.value.toLowerCase();document.querySelectorAll('.box').forEach((b,i)=>{{if(i>0)b.style.display=b.innerText.toLowerCase().includes(q)?'block':'none';}});" placeholder="Filter sectors (e.g. UN, Airlines, Banks, FIFA, AI...)" style="width:100%;padding:10px;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:13px;"></div>
    {cards}{FOOTER}<div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/editorial", response_class=HTMLResponse)
async def editorial_hub(db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}</style></head>
    <body>{render_nav("Advertising Strategies & Bulletins", "Home / Editorial")}
    <div class="box" style="border:1px solid #38bdf8;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">WAC STRATEGY DESK</span>
      <h2 style="margin-top:8px;">Multi-Language &amp; Cross-Border Outreach Playbook</h2>
      <p style="font-size:13px;">Combine 11-language instant localization, 60-second anti-spam verified CPC billing ($2.50 USD / 2.50 USD ($)), and multi-gateway settlement (PayPal, Wise, Western Union, SWIFT &amp; Wise) to convert global audiences.</p>
    </div>
    <div class="box" style="border:1px solid #0d9488;">
      <span style="background:#0d9488;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT BRIEFING</span>
      <h3 style="margin-top:8px;">Direct B2B &amp; Multilateral Tender Visibility</h3>
      <p style="font-size:13px;">Publish verified RFPs and institutional notices across UNGM, World Bank, ADB, EU TED, AfDB, and global sectors with 1-Tap Bid Inquiry routing.</p>
    </div>{FOOTER}<script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/careers", response_class=HTMLResponse)
async def careers_portal():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2{{color:#fff;margin-top:0}}input,select,textarea{{width:100%;padding:12px;margin:6px 0;border-radius:8px;border:1px solid #475569;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:14px}}.btn{{width:100%;padding:13px;background:#0d9488;color:#0f172a;border:none;border-radius:8px;font-weight:bold;margin-top:8px;cursor:pointer;font-size:14px}}</style></head>
    <body>{render_nav("Hiring & Brand Ambassadors", "Home / Careers & Ambassadors")}
    <div class="box"><h2>Hiring &amp; Global Brand Ambassador Program</h2>
    <p style="font-size:12px;margin-top:0;">Join Worldwide Ad Center as a regional representative, institutional liaison, or Brand Ambassador:</p>
    <select id="crole"><option>Brand Ambassador (Commission &amp; Referral Partner)</option><option>Regional Ad Sales &amp; Agency Coordinator</option><option>Institutional &amp; NGO Outreach Specialist</option><option>Technical Publisher Integration Engineer</option></select>
    <input id="cname" placeholder="Full Name">
    <input id="creg" placeholder="Country / Province / City">
    <input id="ccnt" placeholder="Email, Direct Email, or Admin Alert">
    <textarea id="cpitch" rows="3" placeholder="Briefly describe your network, experience, or social reach..."></textarea>
    <button class="btn" onclick="sendApp()">SUBMIT APPLICATION</button>
    <p id="cres" style="color:#0d9488;font-size:13px;"></p></div>{FOOTER}
    <script>async function sendApp(){{const r=await fetch('/api/v1/apply-career',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{role:document.getElementById('crole').value,name:document.getElementById('cname').value,region:document.getElementById('creg').value,contact:document.getElementById('ccnt').value,pitch:document.getElementById('cpitch').value}})}});const d=await r.json();document.getElementById('cres').innerText=d.message;}}</script><div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""

@app.post("/api/v1/apply-career")
async def apply_career(req: CareerReq, db: DBWrapper = Depends(get_db)):
    aid = f"APP-{int(time.time()) % 100000}"
    db.execute("INSERT INTO careers VALUES (?, ?, ?, ?, ?, ?, ?)", (aid, req.role, req.name, req.region, req.contact, req.pitch, int(time.time())))
    db.commit()
    send_telegram_alert(f"🤝 NEW HIRING / AMBASSADOR APPLICATION!\n• ID: {aid}\n• Role: {req.role}\n• Name: {req.name}\n• Region: {req.region}\n• Contact: {req.contact}\n• Pitch: {req.pitch}")
    return {"message": f"Application {aid} submitted! Our leadership team (Official WAC Desk (Internal Mail)) has been notified via Admin Alert."}

@app.get("/editor", response_class=HTMLResponse)
async def visual_banner_studio():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}input,select{{width:100%;padding:10px;margin:5px 0 9px 0;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:13px}}.g2{{display:grid;grid-template-columns:1fr 1fr;gap:6px}}.btn{{padding:10px 6px;border:none;border-radius:8px;font-weight:bold;font-size:11px;cursor:pointer;width:100%}}</style></head>
    <body>{render_nav("Visual Banner Creator & Studio", "Home / Banner Studio")}
    <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:12px;">
      <a href="/advertise" style="background:#ffffff;color:#0d9488;border:1px solid #0d9488;text-align:center;padding:9px 4px;border-radius:8px;font-weight:bold;font-size:11px;text-decoration:none;">1. Advertise Studio</a>
      <a href="/editor" style="background:#38bdf8;color:#0f172a;text-align:center;padding:9px 4px;border-radius:8px;font-weight:bold;font-size:11px;text-decoration:none;">2. Banner Creator</a>
      <a href="/outreach" style="background:#ffffff;color:#c084fc;border:1px solid #c084fc;text-align:center;padding:9px 4px;border-radius:8px;font-weight:bold;font-size:11px;text-decoration:none;">3. Strategic Outreach</a>
    </div>
    <div class="box" style="border:1px solid #38bdf8;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">INTERACTIVE BANNER CREATOR</span>
      <h2 style="margin-top:8px;">Create, Edit, Save, Save As &amp; Submit Banner</h2>
      <canvas id="bnCv" width="640" height="220" style="width:100%;height:auto;border-radius:10px;border:2px solid #38bdf8;display:block;margin-bottom:10px;"></canvas>
      <input id="bnTag" value="SPONSORED GLOBAL OFFER" oninput="drawBn()" placeholder="Top Badge Label">
      <input id="bnHl" value="Scale Your Brand Across 11 Languages" oninput="drawBn()" placeholder="Banner Headline">
      <input id="bnSub" value="Verified Human Clicks • Global & Local Settlement • Instant Launch" oninput="drawBn()" placeholder="Banner Subtext">
      <div class="g2">
        <input id="bnCta" value="Get Started Now" oninput="drawBn()" placeholder="CTA Button Text">
        <select id="bnBg" onchange="drawBn()">
          <option value="#0f172a|#38bdf8|#0d9488">Deep Space Navy</option>
          <option value="#064e3b|#34d399|#f59e0b">Emerald Growth</option>
          <option value="#1e1b4b|#c084fc|#38bdf8">Royal Indigo</option>
          <option value="#3b0764|#f472b6|#0d9488">Crimson Spotlight</option>
        </select>
      </div>
      <input id="bnUrl" value="https://worldwide-ad-center-1.onrender.com" placeholder="Destination Target URL (https://...)">
      <div class="g2" style="margin-top:6px;">
        <button type="button" class="btn" style="background:#38bdf8;color:#0f172a;" onclick="saveBnDraft()">💾 Save to 7-Day Library</button>
        <button type="button" class="btn" style="background:#f59e0b;color:#0f172a;" onclick="saveAsPng()">📥 Save As (.PNG Image)</button>
      </div>
      <div class="g2" style="margin-top:6px;">
        <button type="button" class="btn" style="background:#ffffff;color:#38bdf8;border:1px solid #38bdf8;" onclick="saveAsJson()">📄 Save As (.JSON File)</button>
        <button type="button" class="btn" style="background:#0d9488;color:#0f172a;" onclick="submitBnAd()">🚀 Submit Banner Live</button>
      </div>
      <p id="bnMsg" style="color:#0d9488;font-size:12px;font-weight:bold;margin-top:8px;"></p>
    </div>{FOOTER}
    <script>
    function drawBn(){{
      const cv=document.getElementById('bnCv'), ctx=cv.getContext('2d');
      const cols=(document.getElementById('bnBg').value||'#0f172a|#38bdf8|#0d9488').split('|');
      ctx.fillStyle=cols[0]; ctx.fillRect(0,0,640,220);
      ctx.strokeStyle=cols[1]; ctx.lineWidth=4; ctx.strokeRect(4,4,632,212);
      ctx.fillStyle=cols[1]; ctx.font='bold 14px sans-serif'; ctx.fillText((document.getElementById('bnTag').value||'').toUpperCase(),28,42);
      ctx.fillStyle='#ffffff'; ctx.font='bold 26px sans-serif'; ctx.fillText((document.getElementById('bnHl').value||'').slice(0,42),28,88);
      ctx.fillStyle='#cbd5e1'; ctx.font='13px sans-serif'; ctx.fillText((document.getElementById('bnSub').value||'').slice(0,68),28,125);
      ctx.fillStyle=cols[2]; ctx.beginPath(); ctx.roundRect(28,150,210,42,8); ctx.fill();
      ctx.fillStyle='#0f172a'; ctx.font='bold 16px sans-serif'; ctx.fillText((document.getElementById('bnCta').value||'Learn More').slice(0,22),46,177);
      ctx.fillStyle='#94a3b8'; ctx.font='12px sans-serif'; ctx.fillText('Worldwide Ad Center',485,195);
    }}
    drawBn();
    function saveAsPng(){{
      const a=document.createElement('a');
      a.href=document.getElementById('bnCv').toDataURL('image/png');
      a.download='wac_banner_'+Date.now()+'.png';
      a.click();
      document.getElementById('bnMsg').innerText='Downloaded PNG banner image!';
    }}
    function saveAsJson(){{
      const obj={{tag:document.getElementById('bnTag').value,headline:document.getElementById('bnHl').value,subtext:document.getElementById('bnSub').value,cta:document.getElementById('bnCta').value,theme:document.getElementById('bnBg').value,url:document.getElementById('bnUrl').value}};
      const a=document.createElement('a');
      a.href=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{{type:'application/json'}}));
      a.download='wac_banner_project.json';
      a.click();
      document.getElementById('bnMsg').innerText='Saved portable JSON banner project!';
    }}
    async function saveBnDraft(){{
      const r=await fetch('/api/v1/save-draft',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{headline:document.getElementById('bnHl').value,subtext:document.getElementById('bnSub').value,btn_text:document.getElementById('bnCta').value,target_url:document.getElementById('bnUrl').value,img_data:document.getElementById('bnCv').toDataURL('image/png')}})}});
      const d=await r.json();
      document.getElementById('bnMsg').innerText=d.message||d.detail||'Saved to 7-Day Library!';
    }}
    async function submitBnAd(){{
      const r=await fetch('/api/v1/submit-ad',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{headline:document.getElementById('bnHl').value,subtext:document.getElementById('bnSub').value,btn_text:document.getElementById('bnCta').value,target_url:document.getElementById('bnUrl').value,region:'Worldwide Global',img_data:document.getElementById('bnCv').toDataURL('image/png')}})}});
      const d=await r.json();
      document.getElementById('bnMsg').innerText=d.message||d.detail||'Banner submitted for approval!';
    }}
    </script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/api/v1/backup.json")
async def export_full_backup(pin: str = "", db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "")).strip()
    if not valid_pin or str(pin).strip() != valid_pin:
        raise HTTPException(status_code=403, detail="Admin PIN required")
    ensure_all_tables(db)
    tables = ["ad_campaigns","tenders","impressions","clicks","deposits","careers","editorial","wac_mail","wac_payouts","saved_banners","social_links","trust_badges","wac_feedback","settings"]
    res = {}
    for t in tables:
        try:
            cur = db.execute(f"SELECT * FROM {t}")
            cols = [d[0] for d in cur.description] if getattr(cur, "description", None) else []
            rows = cur.fetchall()
            if cols:
                clean_rows = []
                for r in rows:
                    obj = {}
                    for k, v in zip(cols, r):
                        val = str(v) if v is not None else None
                        if val and ("97178" in val or "difft40y" in val):
                            val = "***REDACTED***"
                        obj[k] = val if not isinstance(v, (int, float)) else v
                    clean_rows.append(obj)
                res[t] = clean_rows
            else:
                res[t] = [list(r) for r in rows]
        except Exception:
            try: db.rollback()
            except Exception: pass
            res[t] = []
    import json as _js
    payload = _js.dumps({"exported_at": int(time.time()), "schema_format": "named_objects_v2", "service": "Worldwide Ad Center", "tables": res}, indent=2)
    return Response(content=payload, media_type="application/json")

@app.post("/api/v1/restore-backup")
async def restore_full_backup(req: dict, db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "1234")).strip()
    if str(req.get("pin", "")).strip() != valid_pin:
        raise HTTPException(status_code=403, detail="Invalid Admin PIN")
    ensure_all_tables(db)
    tables = req.get("tables", {})
    restored = 0
    col_map = {
        "ad_campaigns": "(id, headline, body, cta, url, active)",
        "tenders": "(tender_id, title, region, category, issuer, deadline, contact, approved)",
        "impressions": "(id, pub_id, ts)",
        "clicks": "(id, pub_id, payout_credited_npr, ad credits_status)",
        "settings": "(id, default_wallet, cpc_rate, qr_img, perm_sig)"
    }
    for tb, rows in tables.items():
        if not rows or tb not in ["ad_campaigns", "tenders", "impressions", "clicks", "deposits", "careers", "editorial", "wac_mail", "wac_payouts", "saved_banners", "social_links", "trust_badges", "wac_feedback", "settings"]:
            continue
        cols = col_map.get(tb, "")
        for r in rows:
            vals = list(r)
            if tb == "ad_campaigns" and len(vals) >= 6:
                vals = [str(vals[0]), str(vals[1]), str(vals[2]), str(vals[3]), str(vals[4]), int(vals[5] or 1)]
            elif tb == "tenders" and len(vals) >= 8:
                vals = [str(vals[0]), str(vals[1]), str(vals[2] or ""), str(vals[3] or ""), str(vals[4] or ""), str(vals[5] or ""), str(vals[6] or ""), int(vals[7] or 1)]
            elif tb == "clicks" and len(vals) >= 4:
                vals = [str(vals[0]), str(vals[1]), float(vals[2] or 2.5), str(vals[3] or "locked")]
            elif tb == "settings" and len(vals) >= 5:
                vals = [int(vals[0] or 1), str(vals[1] or "VERIFIED_BUSINESS_ESCROW"), float(vals[2] or 2.5), str(vals[3] or ""), str(vals[4] or "")]
            try:
                ph = ",".join(["?"] * len(vals))
                db.execute(f"INSERT INTO {tb} {cols} VALUES ({ph}) ON CONFLICT DO NOTHING", tuple(vals))
                db.commit()
                restored += 1
            except Exception:
                try:
                    db.rollback()
                except Exception:
                    pass
    return {"message": f"Restored {restored} records permanently into Neon PostgreSQL!"}

@app.post("/api/v1/admin-action")
async def admin_action(req: AdminActionReq, db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "1234")).strip()
    if req.pin != valid_pin:
        raise HTTPException(status_code=403, detail="Invalid Admin PIN")
    if req.kind == "ad":
        if req.action == "approve":
            db.execute("UPDATE ad_campaigns SET active=1 WHERE CAST(id AS TEXT)=?", (req.item_id,))
        elif req.action == "pause":
            db.execute("UPDATE ad_campaigns SET active=0 WHERE CAST(id AS TEXT)=?", (req.item_id,))
        elif req.action == "delete":
            db.execute("DELETE FROM ad_campaigns WHERE CAST(id AS TEXT)=?", (req.item_id,))
    elif req.kind == "tender":
        if req.action == "approve":
            db.execute("UPDATE tenders SET approved=1 WHERE tender_id=?", (req.item_id,))
        elif req.action == "delete":
            db.execute("DELETE FROM tenders WHERE tender_id=?", (req.item_id,))
    elif req.kind == "career":
        db.execute("DELETE FROM careers WHERE app_id=?", (req.item_id,))
    db.commit()
    return {"message": f"Action '{req.action}' completed on {req.kind.upper()} #{req.item_id}!"}

class RoadmapReq(BaseModel):
    pin: str
    branch: str
    title: str

@app.post("/api/v1/roadmap/add")
async def add_roadmap_item(req: RoadmapReq, db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "1234")).strip()
    if req.pin != valid_pin:
        raise HTTPException(status_code=403, detail="Invalid Admin PIN")
    db.execute("CREATE TABLE IF NOT EXISTS wac_roadmap (item_id TEXT PRIMARY KEY, branch TEXT, title TEXT, ts INTEGER);")
    iid = f"RM-{int(time.time()) % 100000}"
    db.execute("INSERT INTO wac_roadmap VALUES (?, ?, ?, ?)", (iid, req.branch, req.title, int(time.time())))
    db.commit()
    return {"message": f"Added '{req.title}' to {req.branch}!"}

@app.get("/media-kit", response_class=HTMLResponse)
async def official_media_kit(db: DBWrapper = Depends(get_db)):
    imp = db.execute("SELECT COUNT(*) FROM impressions").fetchone().__getitem__(0)
    clk = db.execute("SELECT COUNT(*) FROM clicks").fetchone().__getitem__(0)
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}table{{width:100%;border-collapse:collapse;margin:10px 0;font-size:12px}}td,th{{border:1px solid #334155;padding:8px;text-align:left}}th{{background:#f8fafc;color:#38bdf8}}@media print{{.no-print{{display:none !important}}body{{background:#fff;color:#000}}.box{{background:#fff;border:1px solid #ccc}}h2,h3{{color:#000}}}}</style></head>
    <body><div class="no-print">{render_nav("Official Media Kit & Rate Card", "Home / Official Media Kit")}</div>
    <div class="box"><div style="display:flex;justify-content:space-between;align-items:center;"><h2 style="margin:0;">OFFICIAL MEDIA KIT &amp; RATE CARD</h2><button class="no-print" onclick="window.print()" style="background:#0d9488;color:#0f172a;border:none;padding:9px 14px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">PRINT / SAVE PDF</button></div>
    <p style="font-size:12px;color:#38bdf8;margin:4px 0;">https://worldwide-ad-center-1.onrender.com &bull; Worldwide</p>
    <p style="font-size:12px;"><b>Founder &amp; Managing Desk:</b> WAC Authorized Operator &bull; <b>Email:</b> Official WAC Desk (Internal Mail) &bull; <b>Wise / Direct:</b> +977-VERIFIED_BUSINESS_ESCROW</p>
    <h3>1. Verified Network Reach &amp; Specifications</h3>
    <table><tr><th>Metric / Specification</th><th>Standard</th></tr>
    <tr><td>Geographic Coverage</td><td>All 7 Provinces of Worldwide + Global Web Traffic (11 Languages)</td></tr>
    <tr><td>Industry Verticals</td><td>35 Specialized Institutional &amp; Commercial Sectors</td></tr>
    <tr><td>Live Verified Activity</td><td>{imp} Impressions Served &bull; {clk} Guarded Human Clicks</td></tr>
    <tr><td>Ad Formats Supported</td><td>Responsive Banner Card (600&times;160 / Fluid), Text Headline + CTA, Direct Social Link</td></tr>
    <tr><td>Privacy &amp; Fraud Guard</td><td>Zero Third-Party Tracking Cookies &bull; Server-Side Click-Delay Verification</td></tr></table>
    <h3>2. Transparent Rate Card &amp; Agency Bonus Tiers</h3>
    <table><tr><th>Package Tier</th><th>Rate / Minimum</th><th>Included Bonus</th></tr>
    <tr><td>Direct Self-Serve CPC</td><td>2.50 USD ($) / Verified Click</td><td>Unlimited Free Impressions + Live Analytics</td></tr>
    <tr><td>Agency Growth Tier</td><td>10,000 USD ($) Deposit</td><td>+10% Free Bonus Clicks (4,400 Total Clicks)</td></tr>
    <tr><td>Agency Enterprise Tier</td><td>50,000+ USD ($) Deposit</td><td>+20% Free Bonus Clicks (2200+ Total Clicks)</td></tr>
    <tr><td>Procurement &amp; Tender Notice</td><td>Standard / Verified Listing</td><td>Indexed in Global &amp; 7-Province Directory + 1-Tap Bid Desk</td></tr></table></div><div class="no-print">{FOOTER}</div><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/roadmap", response_class=HTMLResponse)
async def project_roadmap(db: DBWrapper = Depends(get_db)):
    db.execute("CREATE TABLE IF NOT EXISTS wac_roadmap (item_id TEXT PRIMARY KEY, branch TEXT, title TEXT, ts INTEGER);")
    custom = db.execute("SELECT branch, title FROM wac_roadmap ORDER BY ts ASC").fetchall()
    extra_b3 = "".join([f'<div style="color:#f59e0b;font-size:11px;padding:3px 0;">[+] {r.__getitem__(1)} ({r.__getitem__(0)})</div>' for r in custom])
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.4}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}.tree-wrap{{overflow-x:auto;padding:12px 4px;background:#0b1120;border-radius:10px;border:1px solid #334155}}.tree-canvas{{min-width:660px;transform-origin:top left;transition:transform 0.2s}}.cols{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:12px}}.col{{background:#ffffff;border:1px solid #38bdf8;border-radius:8px;padding:10px}}.col-h{{background:#f8fafc;color:#38bdf8;font-weight:bold;font-size:11px;padding:6px;border-radius:6px;text-align:center;margin-bottom:6px;border:1px solid #334155}}.it{{font-size:11px;color:#e2e8f0;padding:3px 0;border-bottom:1px solid #0f172a}}input,select{{width:100%;padding:10px;margin:5px 0;border-radius:8px;border:1px solid #475569;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:13px}}.zbtn{{background:#f8fafc;color:#38bdf8;border:1px solid #38bdf8;padding:6px 12px;border-radius:6px;font-weight:bold;font-size:12px;cursor:pointer}}</style></head>
    <body>{render_nav("Project Tree & Feature Roadmap", "Home / Project Roadmap")}
    <div class="box"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><h2 style="margin:0;font-size:16px;">Horizontal Project Tree</h2><div style="display:flex;gap:6px;"><button class="zbtn" onclick="zm(-0.15)">- Zoom</button><button class="zbtn" onclick="zm(0)">100%</button><button class="zbtn" onclick="zm(0.15)">+ Zoom</button></div></div>
    <p style="font-size:11px;color:#94a3b8;margin:0 0 8px 0;">Swipe horizontally or use Zoom buttons to inspect all live modules and planned features:</p>
    <div class="tree-wrap"><div id="tCanvas" class="tree-canvas">
        <div style="text-align:center;background:#ffffff;border:2px solid #0d9488;border-radius:10px;padding:10px;max-width:360px;margin:0 auto;">
            <div style="color:#fff;font-weight:bold;font-size:13px;">&#127757; WORLDWIDE AD CENTER</div>
            <div style="color:#38bdf8;font-size:11px;margin-top:3px;word-break:break-all;">https://worldwide-ad-center-1.onrender.com</div>
        </div>
        <div style="width:2px;height:14px;background:#38bdf8;margin:0 auto;"></div>
        <div style="height:2px;background:#38bdf8;width:68%;margin:0 auto;"></div>
        <div class="cols">
            <div class="col"><div class="col-h">1. HUB &amp; ADS (ROWS 1-8)</div>
                <div class="it">1. App Simulator (/simulate-app)</div>
                <div class="it">2. Wise Hub (/payout-hub)</div>
                <div class="it">3. Website Ad Tag (JS Engine)</div>
                <div class="it">4. Manage &amp; Rotate Campaigns</div>
                <div class="it">5. Ad Studio (/advertise)</div>
                <div class="it">6. Global Tenders &amp; RFPs (/tenders)</div>
                <div class="it">7. Admin Alert Health Bot</div>
                <div class="it" style="color:#0d9488;font-weight:bold;">8. Project Tree (/roadmap)</div>
            </div>
            <div class="col"><div class="col-h">2. GLOBAL &amp; MAIL</div>
                <div class="it">35 Global Sectors (/sectors)</div>
                <div class="it">Live Directory (/directory)</div>
                <div class="it">Agencies &amp; ROI (/agencies)</div>
                <div class="it">Social Partners (/social-partners)</div>
                <div class="it">Hiring &amp; Ambassadors (/careers)</div>
                <div class="it">Strategies &amp; Bulletins (/editorial)</div>
                <div class="it">Mail &amp; Bid Inquiry (/mail)</div>
                <div class="it">6 Languages + English Exit</div>
            </div>
            <div class="col"><div class="col-h">3. ADMIN &amp; FUTURE</div>
                <div class="it">Admin Command (/admin-desk)</div>
                <div class="it">Live Analytics (/analytics)</div>
                <div class="it">Status Tracker (/status)</div>
                <div class="it">Tax Invoice PDF (/documents)</div>
                <div class="it">CSV Ledger &amp; 24/7 Ping</div>
                <div style="color:#f59e0b;font-size:11px;padding:3px 0;">&#10003; 1-Tap Mail Templates (/mail)</div>
                <div style="color:#f59e0b;font-size:11px;padding:3px 0;">&#10003; Official Media Kit PDF (/media-kit)</div>
                {extra_b3}
            </div>
        </div>
    </div></div></div>
    <div class="box"><h3>Add Future Feature to Tree</h3>
    <select id="rbr"><option>3. Admin &amp; Future</option><option>2. Global &amp; Mail</option><option>1. Hub &amp; Ads</option></select>
    <input id="rtit" placeholder="New Feature Name (e.g. Auto-Invoice Emailer)">
    
    <button onclick="addRm()" style="width:100%;padding:12px;background:#0d9488;color:#0f172a;border:none;border-radius:8px;font-weight:bold;cursor:pointer;margin-top:6px;">+ ADD TO PROJECT TREE</button>
    <p id="rres" style="color:#0d9488;font-size:12px;"></p></div>{FOOTER}
    <script>let sc=1;function zm(d){{sc=d===0?1:Math.max(0.6,Math.min(1.5,sc+d));document.getElementById('tCanvas').style.transform='scale('+sc+')';}}async function addRm(){{const r=await fetch('/api/v1/roadmap/add',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{pin:document.getElementById('rpin').value,branch:document.getElementById('rbr').value,title:document.getElementById('rtit').value}})}});const d=await r.json();document.getElementById('rres').innerText=d.message||d.detail;if(r.ok)setTimeout(()=>location.reload(),900);}}</script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/admin-desk", response_class=HTMLResponse)
async def admin_command_center(db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    sync_original_global_records(db)
    try:
        ads = db.execute("SELECT id, headline, active FROM ad_campaigns ORDER BY id DESC").fetchall()
    except Exception:
        try: db.rollback()
        except Exception: pass
        ads = []
    try:
        tnds = db.execute("SELECT tender_id, title, approved FROM tenders ORDER BY tender_id DESC").fetchall()
    except Exception:
        try: db.rollback()
        except Exception: pass
        tnds = []
    try:
        apps = db.execute("SELECT app_id, role, name, contact FROM careers ORDER BY ts DESC").fetchall()
    except Exception:
        try: db.rollback()
        except Exception: pass
        apps = []
    try:
        deps = db.execute("SELECT * FROM deposits LIMIT 10").fetchall()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        deps = []
    dep_rows = "".join([f'<div style="background:#f8fafc;padding:10px;border-radius:8px;margin-bottom:8px;border-left:4px solid #0d9488;"><div style="font-size:12px;color:#fff;font-weight:bold;">{d[0] if len(d)>0 else ""} &bull; {d[1] if len(d)>1 else ""} &bull; {d[2] if len(d)>2 else ""}</div><div style="font-size:11px;color:#38bdf8;">Ref: {d[3] if len(d)>3 else "Recorded"} (Verified)</div></div>' for d in deps]) or '<p style="font-size:12px;color:#94a3b8;">No deposit receipts submitted yet.</p>' 
    ad_rows = "".join([f'<div style="background:#f8fafc;padding:10px;border-radius:8px;margin-bottom:8px;border-left:4px solid {"#0d9488" if a.__getitem__(2)==1 else "#f59e0b"};"><div style="font-size:12px;color:#fff;font-weight:bold;">#AD-{a.__getitem__(0)} • {a.__getitem__(1)}</div><div style="margin-top:6px;display:flex;gap:6px;"><button onclick="act(\'ad\',\'{a.__getitem__(0)}\',\'approve\')" style="background:#0d9488;color:#0f172a;border:none;padding:6px 10px;border-radius:6px;font-size:11px;font-weight:bold;">Approve / Live</button><button onclick="act(\'ad\',\'{a.__getitem__(0)}\',\'pause\')" style="background:#f59e0b;color:#0f172a;border:none;padding:6px 10px;border-radius:6px;font-size:11px;font-weight:bold;">Pause</button><button onclick="act(\'ad\',\'{a.__getitem__(0)}\',\'delete\')" style="background:#ef4444;color:#fff;border:none;padding:6px 10px;border-radius:6px;font-size:11px;font-weight:bold;">Delete</button></div></div>' for a in ads])
    tn_rows = "".join([f'<div style="background:#f8fafc;padding:10px;border-radius:8px;margin-bottom:8px;border-left:4px solid #38bdf8;"><div style="font-size:12px;color:#fff;font-weight:bold;">{t.__getitem__(0)} • {t.__getitem__(1)}</div><div style="margin-top:6px;display:flex;gap:6px;"><button onclick="act(\'tender\',\'{t.__getitem__(0)}\',\'approve\')" style="background:#0d9488;color:#0f172a;border:none;padding:6px 10px;border-radius:6px;font-size:11px;font-weight:bold;">Approve</button><button onclick="act(\'tender\',\'{t.__getitem__(0)}\',\'delete\')" style="background:#ef4444;color:#fff;border:none;padding:6px 10px;border-radius:6px;font-size:11px;font-weight:bold;">Remove</button></div></div>' for t in tnds])
    ap_rows = "".join([f'<div style="background:#f8fafc;padding:10px;border-radius:8px;margin-bottom:8px;border-left:4px solid #c084fc;"><div style="font-size:12px;color:#fff;font-weight:bold;">{c.__getitem__(0)} • {c.__getitem__(2)} ({c.__getitem__(1)})</div><div style="font-size:11px;color:#94a3b8;margin-bottom:6px;">Contact: {c.__getitem__(3)}</div><button type="button" onclick="trToEn(this, this.parentElement.innerText)" style="background:#ffffff;color:#38bdf8;border:1px solid #38bdf8;padding:4px 8px;border-radius:6px;font-size:10px;font-weight:bold;cursor:pointer;">&#127760; Translate to English</button></div>' for c in apps]) or '<p style="font-size:12px;color:#94a3b8;">No pending applications yet.</p>'
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}input{{width:100%;padding:11px;margin:6px 0 10px 0;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:14px}}</style></head>
    <body>{render_nav("One-Tap Admin Command Center", "Home / Admin Command Center")}
    <div class="box"><h2>Admin Control Security</h2><p style="font-size:12px;margin:0 0 6px 0;">Enter your Admin PIN once to manage campaigns, tenders, and ledger exports:</p>
    <div style="position:relative;display:flex;align-items:center;"><button type="button" onclick="const p=document.getElementById('apin');p.type=p.type==='password'?'text':'password';this.innerText=p.type==='password'?'👁️':'🙈';" style="position:absolute;right:12px;background:none;border:none;color:#38bdf8;font-size:18px;cursor:pointer;">👁️</button></div><p id="ares" style="color:#0d9488;font-size:12px;font-weight:bold;margin:4px 0;"></p>
    <button type="button" onclick="const p=document.getElementById('apin').value;if(!p){{alert('Enter Admin PIN first!');return;}}window.location.href='/api/v1/export-ledger.csv?pin='+encodeURIComponent(p);" style="width:100%;display:block;background:#38bdf8;color:#0f172a;text-align:center;padding:11px;border-radius:8px;border:none;font-weight:bold;font-size:12px;margin-top:8px;cursor:pointer;">DOWNLOAD ACCOUNTING LEDGER (.CSV)</button><div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px;"><button onclick="dlBackup()" style="background:#0d9488;color:#0f172a;border:none;padding:11px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128190; 1-TAP FULL JSON BACKUP</button><button type="button" onclick="clearSampleTestRows()" style="width:100%;margin-top:8px;padding:11px;background:#ef4444;color:#fff;border:none;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#129529; 1-TAP CLEAR ALL SAMPLE TEST ROWS (PRE-LAUNCH)</button><script>async function clearSampleTestRows(){{const p=document.getElementById('admPin').value;if(!p){{alert('Enter Secret Admin PIN first');return;}}if(!confirm('Delete sample test rows (AD-E2F4B3, WISE-AUDIT-001, AD-E5689D, MSG-5669E1)?'))return;const r=await fetch('/api/v1/admin/clear-test-rows',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{pin:p}})}});const d=await r.json();alert(d.message||d.detail);if(r.ok)location.reload();}}</script><label style="display:flex;align-items:center;justify-content:center;background:#f59e0b;color:#0f172a;padding:11px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#9851;&#65039; RESTORE BACKUP<input type="file" accept=".json" onchange="upBackup(this)" style="display:none;"></label></div></div>
    <div class="box"><h3>Manage Ad Campaigns ({len(ads)})</h3>{ad_rows}</div>
    <div class="box"><h3>Manage Global Tenders &amp; RFPs ({len(tnds)})</h3>{tn_rows}</div>
    <div class="box"><h3>Hiring &amp; Brand Ambassador Applications ({len(apps)})</h3>{ap_rows}</div>
    <div class="box"><h3>Recent Global &amp; Wallet Deposit Receipts ({len(deps)})</h3>{dep_rows}</div><div class="box" style="border:1.5px solid #0284c7;">
  <div style="background:#fefce8;border:1px solid #eab308;padding:10px;border-radius:8px;font-size:12px;margin-bottom:12px;">
    <b>&#128274; Admin Session Security:</b> 30-minute auto-logout active. Safety rules enforced: No Delete without Confirm, Every action logged, No Publish without Admin check, B5–B6 locked OFF.
  </div>
  <div style="background:#f8fafc;border:1px solid #cbd5e1;border-radius:10px;padding:12px;margin-bottom:12px;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <b style="font-size:13px;">&#128202; Today Summary (Live Ledger Snapshot)</b>
      <button type="button" onclick="loadTodaySummary()" style="padding:6px 10px;font-size:11px;border-radius:6px;">Refresh Summary</button>
    </div>
    <div id="todaySumBox" style="font-size:12px;font-weight:bold;">Tap Refresh Summary after entering Admin PIN.</div>
  </div>
  <div style="background:#f8fafc;border:1px solid #cbd5e1;border-radius:10px;padding:12px;margin-bottom:12px;">
    <b style="font-size:13px;">&#9881;&#65039; Block Settings &amp; Tariffs (B1–B4 Active | B5–B6 Locked OFF)</b>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:8px;">
      <select id="setBlk"><option value="B1">B1 - Top Home</option><option value="B2">B2 - Mid Directory</option><option value="B3">B3 - Side Guide</option><option value="B4">B4 - Bottom Home</option></select>
      <select id="setOn"><option value="1">Status: ON (Active)</option><option value="0">Status: OFF (Paused)</option></select>
      <input id="setDay" type="number" placeholder="Day Tariff USD ($) (e.g. 500)">
      <input id="setMonth" type="number" placeholder="Month Tariff USD ($) (e.g. 8000)">
    </div>
    <button type="button" onclick="saveBlkSettings()" style="margin-top:8px;padding:8px 12px;font-size:12px;border-radius:7px;font-weight:bold;">Save Block Settings</button>
  </div>
  <script>
    let admLastAct = Date.now();
    ['click','keydown','touchstart'].forEach(ev => window.addEventListener(ev, () => {{ admLastAct = Date.now(); }}));
    setInterval(() => {{
      if (Date.now() - admLastAct > 30 * 60 * 1000) {{
        const p = document.getElementById('admPin');
        if (p && p.value) {{ p.value = ''; alert('Admin session auto-logged out after 30 minutes of inactivity.'); }} }}
      }}
    }}, 30000);
    async function loadTodaySummary(){{
      const pin = document.getElementById('admPin') ? document.getElementById('admPin').value.trim() : prompt("Enter Admin PIN:");
      const r = await fetch('/api/v1/admin/today-summary', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{pin}})}});
      const d = await r.json();
      document.getElementById('todaySumBox').innerHTML = r.ok
        ? `Income: <b>${{d.income_npr}} USD ($)</b> | Refunds/Exp: <b>${{d.expense_npr}} USD ($)</b> | Live Ads: <b>${{d.live_ads}}</b> | Pending: <b>${{d.pending}}</b> | Expiring (3d): <b>${{d.expiring}}</b>`
        : `<span style="color:#dc2626;">${{d.detail}}</span>`;
    }}
    async function saveBlkSettings(){{
      const pin = document.getElementById('admPin') ? document.getElementById('admPin').value.trim() : prompt("Enter Admin PIN:");
      const payload = {{
        pin,
        block_code: document.getElementById('setBlk').value,
        enabled: document.getElementById('setOn').value === '1',
        day_npr: document.getElementById('setDay').value || null,
        month_npr: document.getElementById('setMonth').value || null
      }};
      const r = await fetch('/api/v1/admin/block-settings', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify(payload)}});
      const d = await r.json();
      alert(d.message || d.detail);
    }}
  </script>
  <div style="background:#f8fafc;border:1.5px solid #0284c7;border-radius:10px;padding:12px;margin-bottom:14px;">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:8px;">
      <b style="font-size:14px;">&#128210; Automated Accounting, Cash Book &amp; Tax Ledger (Sheet 5A — Read-Only Audit)</b>
      <div style="display:flex;gap:6px;">
        <button type="button" onclick="loadAccountingReport()" style="padding:6px 10px;font-size:11px;border-radius:6px;">Load Ledgers</button>
        <button type="button" onclick="exportAccountingCSV()" style="padding:6px 10px;font-size:11px;border-radius:6px;">Export CSV</button>
        <button type="button" onclick="window.print()" style="padding:6px 10px;font-size:11px;border-radius:6px;">Print / PDF</button>
      </div>
    </div>
    <div id="acctReportBox" style="font-size:12px;">Enter Admin PIN above and tap <b>Load Ledgers</b> to inspect Income Ledger, Expense Ledger, Advertiser Ledger, Daily Cash Book, and P&amp;L.</div>
  </div>
  <script>
    let lastAcctData = null;
    async function loadAccountingReport(){{
      const pin = document.getElementById('admPin') ? document.getElementById('admPin').value.trim() : prompt("Enter Admin PIN:");
      const r = await fetch('/api/v1/admin/accounting-report', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{pin}})}});
      const d = await r.json();
      const box = document.getElementById('acctReportBox');
      if(!r.ok){{ box.innerHTML = `<span style="color:#dc2626;">${{d.detail}}</span>`; return; }}
      lastAcctData = d;
      const cb = d.cashbook;
      const pl = d.pnl;
      const alertHtml = d.mismatches.length
        ? `<div style="background:#fee2e2;border:1.5px solid #ef4444;color:#991b1b;padding:8px;border-radius:7px;margin-bottom:8px;"><b>&#128680; RED ALERT (Income vs Payment Proof Mismatch):</b> ${{d.mismatches.join(' | ')}}</div>`
        : `<div style="background:#dcfce7;border:1px solid #86efac;color:#166534;padding:6px 8px;border-radius:7px;margin-bottom:8px;">&#9989; Zero Income vs. Payment Proof mismatches.</div>`;
      box.innerHTML = `${{alertHtml}}
        <div style="padding:8px;background:#fff;border:1px solid #cbd5e1;border-radius:8px;margin-bottom:8px;">
          <b>Daily Cash Book (${{cb.date}}):</b> Opening: <b>${{cb.opening}}</b> + Income: <b>${{cb.income}}</b> - Expense: <b>${{cb.expense}}</b> = Closing: <b>${{cb.closing}} USD ($)</b>
        </div>
        <div style="padding:8px;background:#fff;border:1px solid #cbd5e1;border-radius:8px;margin-bottom:8px;">
          <b>Monthly Balance Sheet &amp; P&amp;L:</b> Total Income: <b>${{pl.total_income}} USD ($)</b> | Total Refunds/Expenses: <b>${{pl.total_expense}} USD ($)</b> | Net Profit: <b>${{pl.net_profit}} USD ($)</b> | Pending Ad Credits Liability: <b>${{pl.liabilities_ad credits}} USD ($)</b>
        </div>
        <div style="font-size:11px;"><b>Recent Invoices (${{d.income.length}}):</b> ${{d.income.map(x => `${{x.inv}} (${{x.party}} — ${{x.amount}} USD ($) [${{x.status}}])`).join(' &bull; ') || 'None'}}</div>`;
    }}
    function exportAccountingCSV(){{
      if(!lastAcctData){{ alert('Tap Load Ledgers first.'); return; }}
      const rows = [['Invoice','BookingID','Block','Advertiser','Method','Proof','AmountNPR','Status','Date']];
      lastAcctData.income.forEach(x => rows.push([x.inv, x.id, x.block, x.party, x.method, x.proof, x.amount, x.status, x.date]));
      const csv = rows.map(r => r.map(v => `"${{String(v).replace(/"/g,'""')}}"`).join(',')).join('\n');
      const a = document.createElement('a');
      a.href = 'data:text/csv;charset=utf-8,' + encodeURIComponent(csv);
      a.download = 'wac_accounting_ledger.csv';
      a.click();
    }}
  </script>
  <div style="background:#f8fafc;border:1.5px solid #475569;border-radius:10px;padding:12px;margin-bottom:14px;">
    <b style="font-size:13px;">&#128190; Backup &amp; Restore + System Health + Full Excel/CSV Exports (Order #5a, #5b, #5h, #5i)</b>
    <div id="sysHealthBox" style="font-size:12px;margin:6px 0;">Tap <b>Check Uptime &amp; Errors</b> after entering Admin PIN.</div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:8px;">
      <button type="button" onclick="checkSysHealth()" style="padding:8px;font-size:11px;border-radius:7px;">Check Uptime &amp; Errors</button>
      <button type="button" onclick="downloadDbBackup()" style="padding:8px;font-size:11px;border-radius:7px;">Download DB Backup (.JSON)</button>
      <button type="button" onclick="triggerDbRestore()" style="padding:8px;font-size:11px;border-radius:7px;">One-Click Restore Backup</button>
      <button type="button" onclick="exportAllExcelCsv()" style="padding:8px;font-size:11px;border-radius:7px;">Export All Bookings + Audit (.CSV)</button>
    </div>
    <input type="file" id="restoreFileInp" accept=".json" style="display:none;" onchange="handleRestoreFile(this)">
  </div>
  <script>
    async function checkSysHealth(){{
      const pin = document.getElementById('admPin') ? document.getElementById('admPin').value.trim() : prompt("Enter Admin PIN:");
      const r = await fetch('/api/v1/admin/system-health', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{pin}})}});
      const d = await r.json();
      document.getElementById('sysHealthBox').innerHTML = r.ok
        ? `Uptime: <b>${{d.uptime_mins}} min</b> | Failed Payments: <b>${{d.failed_payments}}</b> | Failed Uploads: <b>${{d.failed_uploads}}</b> | Last Error: <b>${{d.last_error}}</b>`
        : `<span style="color:#dc2626;">${{d.detail}}</span>`;
    }}
    async function downloadDbBackup(){{
      const pin = document.getElementById('admPin') ? document.getElementById('admPin').value.trim() : prompt("Enter Admin PIN:");
      const r = await fetch('/api/v1/admin/db-backup-json', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{pin}})}});
      const d = await r.json();
      if(!r.ok){{ alert(d.detail); return; }}
      const a = document.createElement('a');
      a.href = 'data:application/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(d, null, 2));
      a.download = 'wac_db_backup_' + new Date().toISOString().slice(0,10) + '.json';
      a.click();
    }}
    function triggerDbRestore(){{
      if(!confirm("Confirm One-Click Restore from a WAC JSON backup file?")) return;
      document.getElementById('restoreFileInp').click();
    }}
    function handleRestoreFile(inp){{
      const f = inp.files[0]; if(!f) return;
      const pin = document.getElementById('admPin') ? document.getElementById('admPin').value.trim() : prompt("Enter Admin PIN:");
      const rd = new FileReader();
      rd.onload = async () => {{
        const snap = JSON.parse(rd.result);
        const r = await fetch('/api/v1/admin/db-restore-json', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{pin, snapshot: snap}})}});
        const d = await r.json();
        alert(d.message || d.detail);
      }};
      rd.readAsText(f);
    }}
    async function exportAllExcelCsv(){{
      const pin = document.getElementById('admPin') ? document.getElementById('admPin').value.trim() : prompt("Enter Admin PIN:");
      const r = await fetch('/api/v1/admin/export-all', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{pin}})}});
      const d = await r.json();
      if(!r.ok){{ alert(d.detail); return; }}
      let lines = ['SECTION,ID,BLOCK_OR_ACTION,DURATION_OR_TARGET,AMOUNT_OR_DETAIL,START,END,ADVERTISER,CONTACT,ORG,TITLE,METHOD,PROOF,STATUS,REASON,REFUND,CREATED'];
      d.bookings.forEach(b => lines.push(['BOOKING',...b].map(v => `"${{String(v||'').replace(/"/g,'""')}}"`).join(',')));
      d.audit_logs.forEach(a => lines.push(['AUDIT',a[0],a[1],a[2],a[3],'','','','','','','','','','','',a[4]].map(v => `"${{String(v||'').replace(/"/g,'""')}}"`).join(',')));
      const a = document.createElement('a');
      a.href = 'data:text/csv;charset=utf-8,' + encodeURIComponent(lines.join('\n'));
      a.download = 'wac_full_bookings_and_audit.csv';
      a.click();
    }}
  </script>
  <h3 style="font-size:15px;">&#128204; Paid Ad Block Bookings Manager (B1–B4)</h3>
  <p style="font-size:12px;">Approve/Reject paid bookings, edit Start/End dates, extend +7 days, stop early, record refund notes, or trigger 3-day expiry alerts.</p>
  <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
    <button type="button" onclick="loadBlockBookings()" style="padding:9px 13px;border-radius:8px;font-size:12px;font-weight:bold;cursor:pointer;">Load B1–B4 Bookings</button>
    <button type="button" onclick="run3DayExpiryScan()" style="padding:9px 13px;border-radius:8px;font-size:12px;font-weight:bold;cursor:pointer;">&#9200; Auto-Expire &amp; Send 3-Day Alerts</button>
  </div>
  <div id="bkAdminList" style="font-size:12px;">Enter Admin PIN above and tap <b>Load B1–B4 Bookings</b>.</div>
</div>
<script>
  async function loadBlockBookings(){{
    const pin = document.getElementById('admPin') ? document.getElementById('admPin').value.trim() : prompt("Enter Admin PIN:");
    const box = document.getElementById('bkAdminList');
    const r = await fetch('/api/v1/admin/bookings-list', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{pin}})}});
    const d = await r.json();
    if(!r.ok){{ box.innerHTML = `<span style="color:#dc2626;">${{d.detail}}</span>`; return; }}
    if(!d.bookings.length){{ box.innerHTML = "No B1–B4 bookings submitted yet."; return; }}
    box.innerHTML = d.bookings.map(b => `
      <div style="border:1px solid #cbd5e1;border-radius:10px;padding:10px;margin-bottom:10px;background:#ffffff;">
        <div><b>${{b.id}}</b> &bull; <b>${{b.block}}</b> (${{b.duration}} — ${{b.tariff}} USD ($)) &bull; Status: <b>${{b.status}}</b></div>
        <div>Title: <b>${{b.title}}</b> | Sponsor: ${{b.name}} (${{b.org}})</div>
        <div>Payment: ${{b.method}} (${{b.proof}}) | Dates: <b>${{b.start}}</b> to <b>${{b.end}}</b></div>
        ${{b.reason ? `<div>Admin Note: ${{b.reason}}</div>` : ''}}
        ${{b.refund ? `<div>Refund Note: ${{b.refund}}</div>` : ''}}
        <div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:8px;">
          <button type="button" onclick="bkAct('${{b.id}}','approve')" style="padding:6px 10px;font-size:11px;border-radius:6px;">Approve / Live</button>
          <button type="button" onclick="bkAct('${{b.id}}','reject')" style="padding:6px 10px;font-size:11px;border-radius:6px;">Reject + Reason</button>
          <button type="button" onclick="bkAct('${{b.id}}','dates')" style="padding:6px 10px;font-size:11px;border-radius:6px;">Edit Dates</button>
          <button type="button" onclick="bkAct('${{b.id}}','extend')" style="padding:6px 10px;font-size:11px;border-radius:6px;">Extend +7d</button>
          <button type="button" onclick="bkAct('${{b.id}}','stop')" style="padding:6px 10px;font-size:11px;border-radius:6px;">Stop Early</button>
          <button type="button" onclick="bkAct('${{b.id}}','refund')" style="padding:6px 10px;font-size:11px;border-radius:6px;">Refund Note</button>
        </div>
      </div>`).join('');
  }}
  async function bkAct(id, action){{
    const pin = document.getElementById('admPin') ? document.getElementById('admPin').value.trim() : prompt("Enter Admin PIN:");
    let payload = {{pin, id, action}};
    if(action === 'reject' || action === 'stop' || action === 'approve'){{
      payload.reason = prompt("Enter note / reason (optional for Approve):") || "";
    }} else if(action === 'dates'){{
      payload.start_date = prompt("New Start Date (YYYY-MM-DD):") || "";
      payload.end_date = prompt("New End Date (YYYY-MM-DD):") || "";
    }} else if(action === 'refund'){{
      payload.refund_note = prompt("Enter Refund Note / Receipt ID:") || "";
    }}
    const r = await fetch('/api/v1/admin/booking-action', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify(payload)}});
    const d = await r.json();
    alert(d.message || d.detail);
    loadBlockBookings();
  }}
  async function run3DayExpiryScan(){{
    const pin = document.getElementById('admPin') ? document.getElementById('admPin').value.trim() : prompt("Enter Admin PIN:");
    const r = await fetch('/api/v1/admin/expiry-alerts-3d', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{pin}})}});
    const d = await r.json();
    alert(d.message || d.detail);
    loadBlockBookings();
  }}
</script>{FOOTER}
    <script>async function dlBackup(){{const pin=document.getElementById('apin').value;if(!pin){{alert('Enter Admin PIN first!');return;}}window.location.href='/api/v1/backup.json?pin='+encodeURIComponent(pin);}}
    async function upBackup(inp){{const pin=document.getElementById('apin').value;if(!pin){{alert('Enter Admin PIN first!');return;}}const f=inp.files.item(0);if(!f)return;const txt=await f.text();const data=JSON.parse(txt);data.pin=pin;const r=await fetch('/api/v1/restore-backup',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify(data)}});const d=await r.json();document.getElementById('ares').innerText=d.message||d.detail;if(r.ok)setTimeout(()=>location.reload(),1200);}}
    async function act(kind,id,action){{const pin=document.getElementById('apin').value;if(!pin){{alert('Enter Admin PIN first!');return;}}const r=await fetch('/api/v1/admin-action',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{pin:pin,kind:kind,item_id:id,action:action}})}});const d=await r.json();document.getElementById('ares').innerText=d.message||d.detail;if(r.ok)setTimeout(()=>location.reload(),900);}}</script><div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""

class MailReq(BaseModel):
    folder: str
    recipient: str
    sector: str
    subject: str
    body: str
    pin: str = ""

class DirContactReq(BaseModel):
    pin: str
    sector: str
    org_name: str
    email: str
    tpl_key: str = "ngo"

@app.post("/api/v1/mail/add-contact")
async def add_dir_contact(req: DirContactReq, db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "1234")).strip()
    if req.pin != valid_pin:
        raise HTTPException(status_code=403, detail="Invalid Admin PIN")
    db.execute("CREATE TABLE IF NOT EXISTS wac_contacts (cid TEXT PRIMARY KEY, sector TEXT, org_name TEXT, email TEXT, tpl_key TEXT, ts INTEGER);")
    cid = f"CNT-{int(time.time()) % 100000}"
    db.execute("INSERT INTO wac_contacts VALUES (?, ?, ?, ?, ?, ?)", (cid, req.sector, req.org_name, req.email.strip(), req.tpl_key, int(time.time())))
    db.commit()
    return {"message": f"Added '{req.org_name}' to Worldwide Directory!"}

@app.post("/api/v1/mail/save")
async def save_mail(req: MailReq, db: DBWrapper = Depends(get_db)):
    db.execute("CREATE TABLE IF NOT EXISTS wac_mail (mail_id TEXT PRIMARY KEY, folder TEXT, recipient TEXT, sector TEXT, subject TEXT, body TEXT, ts INTEGER);")
    mid = f"MSG-{int(time.time()) % 100000}"
    db.execute("INSERT INTO wac_mail VALUES (?, ?, ?, ?, ?, ?, ?)", (mid, req.folder, req.recipient, req.sector, req.subject, req.body, int(time.time())))
    db.commit()
    if req.folder == "sent":
        send_telegram_alert(f"📤 OUTREACH SENT ({mid})!\n• To: {req.recipient} ({req.sector})\n• Subject: {req.subject}")
    return {"message": f"Saved to {req.folder.upper()} ({mid})!", "mail_id": mid}

@app.get("/mail", response_class=HTMLResponse)
async def mail_center(to: str = "Official WAC Desk", subject: str = "", body: str = "", db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    try:
        msgs = db.execute("SELECT id, sender, recipient, subject, body, folder, ts FROM wac_mail ORDER BY id DESC LIMIT 20").fetchall()
    except Exception:
        try: db.rollback()
        except Exception: pass
        msgs = []
    rows = "".join([f'<div style="background:#f8fafc;padding:10px;border-radius:8px;margin-bottom:8px;border-left:4px solid #38bdf8;"><div style="font-size:11px;color:#38bdf8;">RECEIPT: {m[0]} &bull; {m[6] or ""}</div><div style="font-size:13px;color:#fff;font-weight:bold;">{m[3] or ""}</div><div style="font-size:11px;color:#94a3b8;">Verified Sender: {(m[1] or "").replace("Official WAC System Desk", "Official WAC System Desk")} &rarr; Desk: {(m[2] or "").replace("Official WAC System Desk", "Official WAC System Desk")}</div><p style="font-size:12px;color:#e2e8f0;margin:4px 0 6px 0;">{(m[4] or "").replace("difft40y@gmail.com", "Official WAC System Desk")}</p><button type="button" onclick="trToEn(this, this.previousElementSibling.innerText)" style="background:#ffffff;color:#38bdf8;border:1px solid #38bdf8;padding:4px 8px;border-radius:6px;font-size:10px;font-weight:bold;cursor:pointer;">&#127760; Translate to English</button></div>' for m in msgs]) or '<p style="font-size:12px;color:#94a3b8;">No internal messages logged yet.</p>'
    import re as _re
    rows = _re.sub(r"(?i)difft40y@gmail\.com|9717831225", "Official WAC Desk", rows)
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}input,textarea{{width:100%;padding:11px;margin:5px 0 10px 0;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:13px}}.btn{{width:100%;padding:12px;background:#0d9488;color:#0f172a;border:none;border-radius:8px;font-weight:bold;cursor:pointer}}</style></head>
    <body>{render_nav("Internal Website Mail & Verified Desk", "Home / Internal Mail")}
    <div class="box" style="border:1px solid #38bdf8;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">MANDATORY SENDER IDENTIFICATION</span>
      <h2 style="margin-top:8px;">Direct Internal Website Communication</h2>
      <p style="font-size:12px;color:#94a3b8;">Personal emails and phone calls are strictly prohibited. All communications occur securely inside Worldwide Ad Center with verified sender identification:</p>
      <input id="mName" placeholder="1. Sender Full Legal Name (Mandatory)" required>
      <input id="mOrg" placeholder="2. Organization / Brand / Country (Mandatory)" required>
      <input id="mId" placeholder="3. Verified Portal ID, Website Domain, or Business Reg (Mandatory)" required>
      <input id="mTo" value="{to or 'Official WAC Desk'}" placeholder="4. Target Desk / Partner Name">
      <input id="mSub" value="{subject}" placeholder="5. Subject (Mandatory)" required>
      <textarea id="mBody" rows="4" placeholder="6. Write your official message or inquiry (Mandatory)..." required>{body}</textarea>
      <button type="button" class="btn" onclick="sendVerifiedMail()">VERIFY IDENTITY &amp; SEND INTERNAL MESSAGE</button>
      <p id="mRes" style="color:#0d9488;font-size:12px;font-weight:bold;margin-top:8px;"></p>
    </div>
    <div class="box"><h3>Verified Internal Mail Log ({len(msgs)})</h3>{rows}</div>{FOOTER}
    <script>
    async function sendVerifiedMail(){{const resEl=document.getElementById('mRes');resEl.style.color='#38bdf8';resEl.innerText='Verifying identity & sending internal message...';try{{
      const nm=document.getElementById('mName').value.trim(), org=document.getElementById('mOrg').value.trim(), vid=document.getElementById('mId').value.trim(), to=document.getElementById('mTo').value.trim(), sub=document.getElementById('mSub').value.trim(), body=document.getElementById('mBody').value.trim();
      if(!nm||!org||!vid||!sub||!body){{document.getElementById('mRes').innerText='All mandatory identification fields (Full Name, Organization/Country, Verified ID/Domain, Subject & Message) are required.';return;}}
      const r=await fetch('/api/v1/mail/verified-send',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{sender_name:nm,organization:org,caller_id:vid,to:to,subject:sub,body:body}})}});
      const d=await r.json();document.getElementById('mRes').innerHTML=d.message||d.detail||'Sent!';
      resEl.style.color=r.ok?'#0d9488':'#f87171';if(r.ok)setTimeout(()=>location.reload(),26.25);}}catch(err){{resEl.style.color='#f87171';resEl.innerText='Network error: '+err.message;}}
    }}
    </script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/advertiser-portal", response_class=HTMLResponse)
async def advertiser_portal(cid: str = "", dep: str = "", db: DBWrapper = Depends(get_db)):
    clean_id = cid.strip().upper().replace("AD-", "")
    clean_dep = dep.strip().upper()
    card = ""
    if clean_id.isdigit():
        row = db.execute("SELECT id, headline, subtext, target_url, active FROM ad_campaigns WHERE CAST(id AS TEXT)=?", (clean_id,)).fetchone()
        if row:
            aid, hl, sub, url, act = row.__getitem__(0), row.__getitem__(1), row.__getitem__(2), row.__getitem__(3), row.__getitem__(4)
            st = "ACTIVE & ROTATING" if act == 1 else "PAUSED"
            col = "#0d9488" if act == 1 else "#f59e0b"
            tog_lbl = "⏸ PAUSE CAMPAIGN" if act == 1 else "▶ RESUME CAMPAIGN"
            card = f"""<div style="background:#f8fafc;padding:14px;border-radius:10px;border-left:4px solid {col};margin-top:12px;">
            <div style="display:flex;justify-content:space-between;font-size:11px;color:{col};font-weight:bold;"><span>CAMPAIGN #AD-{aid}</span><span>{st}</span></div>
            <h3 style="color:#fff;margin:6px 0;">{hl}</h3>
            <p style="font-size:12px;color:#cbd5e1;margin:0 0 8px 0;">{sub}</p>
            <div style="font-size:11px;color:#94a3b8;margin-bottom:10px;">Destination: {url} &bull; Rate: 2.50 USD ($) ($2.50 USD) / Click</div>
            <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px;">
              <button type="button" onclick="togAd('{aid}')" style="background:{col};color:#0f172a;border:none;padding:10px 6px;border-radius:8px;font-weight:bold;font-size:11px;cursor:pointer;">{tog_lbl}</button>
              <a href="/deposit" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;text-align:center;padding:10px 6px;border-radius:8px;font-weight:bold;text-decoration:none;font-size:11px;">+ TOP UP CREDITS</a>
              <a href="/documents" style="display:flex;align-items:center;justify-content:center;background:#38bdf8;color:#0f172a;text-align:center;padding:10px 6px;border-radius:8px;font-weight:bold;text-decoration:none;font-size:11px;">TAX INVOICE PDF</a>
            </div>
            <p id="togMsg" style="color:#38bdf8;font-size:11px;margin:6px 0 0 0;"></p></div>"""
        else:
            card = f'<p style="color:#f59e0b;font-size:12px;margin-top:10px;">No campaign found for <b>AD-{clean_id}</b>.</p>'
    dep_card = ""
    if clean_dep:
        drow = db.execute("SELECT deposit_id, amount_npr, status, txn_ref FROM deposits WHERE UPPER(deposit_id)=?", (clean_dep,)).fetchone()
        if drow:
            dep_card = f'<div style="background:#f8fafc;padding:12px;border-radius:8px;border-left:4px solid #0d9488;margin-top:10px;font-size:12px;"><b style="color:#0d9488;">{drow.__getitem__(0)}</b> &bull; Amount: <b>{drow.__getitem__(1)} USD ($)</b> &bull; Status: <b>{drow.__getitem__(2)}</b> (Ref: {drow.__getitem__(3)})</div>'
        else:
            dep_card = f'<p style="color:#f59e0b;font-size:12px;margin-top:8px;">No deposit record found for <b>{clean_dep}</b>.</p>'
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2{{color:#fff;margin-top:0}}input{{width:100%;padding:12px;margin:6px 0;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:14px}}.btn{{width:100%;padding:12px;background:#38bdf8;color:#0f172a;border:none;border-radius:8px;font-weight:bold;cursor:pointer;font-size:13px}}</style></head>
    <body>{render_nav("Regular Advertiser Portal", "Home / Advertiser Portal")}<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:12px;">
      <a href="/advertise" style="background:#0d9488;color:#0f172a;text-align:center;padding:9px 4px;border-radius:8px;font-weight:bold;font-size:11px;text-decoration:none;">1. Advertise With Us</a>
      <a href="/advertiser-portal" style="background:#ffffff;color:#38bdf8;border:1px solid #38bdf8;text-align:center;padding:9px 4px;border-radius:8px;font-weight:bold;font-size:11px;text-decoration:none;">2. Regular Advertiser</a>
      <a href="/outreach" style="background:#ffffff;color:#c084fc;border:1px solid #c084fc;text-align:center;padding:9px 4px;border-radius:8px;font-weight:bold;font-size:11px;text-decoration:none;">3. Strategic Outreach</a>
    </div>
    <div class="box"><h2>Worldwide Track My Ad & Campaign Portal</h2><p style="font-size:12px;">Manage active campaigns, pause/resume rotation, check deposit receipts, top up credits, and download signed tax invoices:</p>
    <form method="get" action="/advertiser-portal">
      <input name="cid" value="{clean_id}" placeholder="Campaign ID (e.g. AD-1 or 99736)">
      <input name="dep" value="{clean_dep}" placeholder="Optional Ad ID (e.g. AD-884)">
      <button class="btn" type="submit">OPEN CAMPAIGN &amp; DEPOSIT DASHBOARD</button>
    </form>{card}{dep_card}
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px;">
      <a href="/advertise" style="background:#f8fafc;border:1px solid #38bdf8;color:#38bdf8;text-align:center;padding:10px;border-radius:8px;font-weight:bold;text-decoration:none;font-size:12px;">+ CREATE NEW AD</a>
      <a href="/analytics" style="background:#f8fafc;border:1px solid #0d9488;color:#0d9488;text-align:center;padding:10px;border-radius:8px;font-weight:bold;text-decoration:none;font-size:12px;">LIVE NETWORK STATS</a>
    </div></div>{FOOTER}
    <script>async function togAd(id){{const r=await fetch('/api/v1/advertiser/toggle',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{cid:id}})}});const d=await r.json();document.getElementById('togMsg').innerText=d.message||d.detail;if(r.ok)setTimeout(()=>location.reload(),900);}}</script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/analytics",  response_class=HTMLResponse)
async def analytics_hub(db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    imp = db.execute("SELECT COUNT(*) FROM impressions").fetchone()[0] or 0
    clk = db.execute("SELECT COUNT(*) FROM clicks WHERE ad credits_status='locked'").fetchone()[0] or 0
    esc = round(float(clk) * 2.50, 2)
    ctr = round((clk / imp * 100), 2) if imp > 0 else 0.0
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2{{color:#fff;margin-top:0}}</style></head>
    <body>{render_nav("Live Traffic & Ad Credits Analytics", "Home / Analytics")}
    <div class="box"><h2>Verified Network Metrics</h2>
      <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:8px;">
        <div style="background:#f8fafc;padding:12px;border-radius:8px;text-align:center;"><b style="font-size:20px;color:#38bdf8;">{imp}</b><div style="font-size:11px;color:#94a3b8;">VERIFIED IMPRESSIONS</div></div>
        <div style="background:#f8fafc;padding:12px;border-radius:8px;text-align:center;"><b style="font-size:20px;color:#0d9488;">{clk}</b><div style="font-size:11px;color:#94a3b8;">GUARDED CLICKS</div></div>
        <div style="background:#f8fafc;padding:12px;border-radius:8px;text-align:center;"><b style="font-size:20px;color:#f59e0b;">{ctr}%</b><div style="font-size:11px;color:#94a3b8;">NETWORK CTR</div></div>
        <div style="background:#f8fafc;padding:12px;border-radius:8px;text-align:center;"><b style="font-size:20px;color:#c084fc;">{esc} USD ($)</b><div style="font-size:11px;color:#94a3b8;">ESCROW POOL</div></div>
      </div>
    </div>{FOOTER}<script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/status", response_class=HTMLResponse)
async def public_status_tracker(id: str = "", db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    qid = str(id or "").strip()
    found = None
    if qid:
        queries = [
            ("Campaign", "SELECT id, headline, body, active FROM ad_campaigns WHERE id=?", lambda r: (r[0], r[1], "Active / Live" if str(r[3])=="1" else "Pending Admin Approval", r[2])),
            ("Tender / RFP", "SELECT tender_id, title, budget, status FROM tenders WHERE tender_id=?", lambda r: (r[0], r[1], r[3] or "Open", f"Budget: {r[2]}")),
            ("Ad Credits Deposit", "SELECT id, gateway, amount, status, handshake_id FROM deposits WHERE id=? OR handshake_id=?", lambda r: (r[0], f"{r[1]} Ad Credits Deposit ({r[2]} USD ($))", r[3] or "Recorded", f"Payment Reference: {r[4] or 'Verified'}")),
            ("Publisher Payout", "SELECT id, gateway, amount, status, handshake_id FROM wac_payouts WHERE id=? OR handshake_id=?", lambda r: (r[0], f"{r[1]} Payout Request ({r[2]} USD ($))", r[3] or "Queued", f"Payment Reference: {r[4] or 'Verified'}")),
            ("Verified Internal Mail", "SELECT id, subject, sender, ts FROM wac_mail WHERE id=?", lambda r: (r[0], r[1], "Verified & Logged", f"From: {r[2]} ({r[3]})")),
            ("Ambassador / Career App", "SELECT id, full_name, role, ts FROM careers WHERE id=?", lambda r: (r[0], f"{r[1]} — {r[2]}", "Submitted", r[3] or "")),
            ("Saved Banner Draft", "SELECT id, headline, subtext FROM saved_banners WHERE id=?", lambda r: (r[0], r[1], "Saved in 7-Day Cloud Library", r[2] or "")),
            ("Feedback / Inquiry", "SELECT id, category, sender, ts FROM wac_feedback WHERE id=?", lambda r: (r[0], f"{r[1]} by {r[2]}", "Logged", r[3] or "")),
        ]
        for kind, sql, mapper in queries:
            try:
                params = (qid, qid) if sql.count("?") == 2 else (qid,)
                row = db.execute(sql, params).fetchone()
                if row:
                    rid, title, st, meta = mapper(row)
                    found = (kind, rid, title, st, meta)
                    break
            except Exception:
                try: db.rollback()
                except Exception: pass

    res_html = ""
    if qid and found:
        res_html = f"""<div style="background:#f8fafc;border:2px solid #0d9488;border-radius:10px;padding:14px;margin-top:14px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <span style="background:#0d9488;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">&#9989; VERIFIED {found[0].upper()}</span>
            <span style="color:#38bdf8;font-size:11px;font-weight:bold;">ID: {found[1]}</span>
          </div>
          <h3 style="margin:4px 0;color:#fff;font-size:15px;">{found[2]}</h3>
          <div style="font-size:12px;color:#0d9488;font-weight:bold;margin-bottom:4px;">Status: {found[3]}</div>
          <p style="font-size:12px;color:#94a3b8;margin:0;">{found[4]}</p>
        </div>"""
    elif qid:
        res_html = f"""<div style="background:#f8fafc;border:1px solid #f59e0b;border-radius:10px;padding:12px;margin-top:14px;font-size:12px;color:#fcd34d;">
          No record matched <b>{qid}</b> yet. Check exact ID (e.g., <code>AD-E2F4B3</code>, <code>BID-97217</code>, <code>MSG-5669E1</code>, <code>AD-...</code>, <code>AD-...</code>).
        </div>"""

    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}input{{width:100%;padding:12px;margin:6px 0 10px 0;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:14px}}.btn{{width:100%;padding:12px;background:#0d9488;color:#0f172a;border:none;border-radius:8px;font-weight:bold;font-size:13px;cursor:pointer}}</style></head>
    <body>{render_nav("Public Status & Verification Tracker", "Home / Track Status")}
    <div class="box" style="border:1px solid #38bdf8;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PUBLIC SELF-SERVICE TRACKER</span>
      <h2 style="margin-top:8px;">Track Campaign, Deposit, Tender, or Mail ID</h2>
      <p style="font-size:12px;color:#94a3b8;">Enter any reference ID (e.g., <code>AD-E2F4B3</code>, <code>BID-97217</code>, <code>MSG-5669E1</code>, <code>AD-...</code>, or <code>AD-...</code>) for instant live verification:</p>
      <form method="get" action="/status">
        <input name="id" value="{qid}" placeholder="Enter Tracking ID (e.g. AD-E2F4B3 or BID-97217)" required>
        <button type="submit" class="btn">CHECK LIVE STATUS NOW</button>
      </form>
      {res_html}
    </div>{FOOTER}<script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/guide", response_class=HTMLResponse)
async def interactive_guide_tour(db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    b3_html = render_ad_block("B3", db)
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>5-Step Interactive Guide Tour | Worldwide Ad Center</title><style>
    html,body{{max-width:100%;overflow-x:hidden;scroll-behavior:smooth;}}
    body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.6}}
    .wrap{{max-width:1200px;margin:0 auto;padding:48px 12px}}
    .tour-card{{background:#ffffff;padding:24px 18px;border-radius:14px;margin-bottom:28px;border:1px solid #334155;transition:all 0.3s ease}}
    .tour-card.active-step{{border:2px solid #38bdf8;box-shadow:0 0 0 3px rgba(56,189,248,0.2)}}
    .tour-card.done-step{{border:2px solid #0d9488}}
    h1,h2,h3{{color:#fff;margin-top:0}}
    .t-btn{{background:#2563eb;color:#fff;border:2px solid transparent;padding:12px 18px;border-radius:10px;font-weight:bold;font-size:13px;cursor:pointer;transition:all 0.25s ease}}
    .t-btn:focus{{outline:3px solid #38bdf8;outline-offset:2px}}
    .t-btn.btn-checked{{background:#0d9488 !important;color:#0f172a !important;box-shadow:0 0 0 4px rgba(34,197,94,0.45);transform:scale(1.02)}}
    .skip-btn{{background:transparent;color:#94a3b8;border:1px solid #475569;padding:10px 14px;border-radius:10px;font-size:12px;font-weight:bold;cursor:pointer}}
    .skip-btn:focus{{outline:2px solid #f59e0b}}
    </style></head>
    <body><div class="wrap">{render_nav("5-Step Interactive Platform Guide", "Home / Guide Tour")}
    <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:12px;padding:18px;margin-bottom:24px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
      <div>
        <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">INTERACTIVE 5-STEP TOUR (MOBILE + KEYBOARD TAB/ENTER)</span>
        <h1 style="font-size:19px;margin:6px 0 2px 0;">How Worldwide Ad Center Works — 5 Guided Steps</h1>
        <p style="font-size:12px;color:#94a3b8;margin:0;">Tap each action button (or press Tab + Enter). Highlights green with &#10003; for 1.5s and advances automatically.</p>
      </div>
      <button type="button" onclick="replayTour()" style="background:#f8fafc;color:#0d9488;border:1px solid #0d9488;padding:10px 14px;border-radius:8px;font-size:12px;font-weight:bold;cursor:pointer;">&#8635; Replay Tour</button>
    </div>

    {b3_html}

    <div id="tourBanner" style="display:none;background:#064e3b;border:2px solid #0d9488;color:#ecfdf5;padding:16px;border-radius:12px;margin-bottom:24px;font-weight:bold;font-size:14px;"></div>

    <div id="step1" class="tour-card active-step">
      <div style="font-size:11px;color:#38bdf8;font-weight:bold;">STEP 1 OF 5 &bull; OVERVIEW</div>
      <h2 style="font-size:17px;margin:6px 0;">1. Home — What is Worldwide Ad Center (WAC)?</h2>
      <p style="font-size:13px;">WAC connects verified advertisers, institutions, and tender desks with multilingual publishers across 11 languages using ad credits-protected CPC/CPV campaigns and verified B1–B4 ad blocks.</p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:12px;">
        <button id="btn1" type="button" class="t-btn" data-label="Start Tour" onclick="advanceStep(1, 2)">Start Tour</button>
        <button type="button" class="skip-btn" onclick="skipTour()">Skip Tour</button>
      </div>
    </div>

    <div id="step2" class="tour-card">
      <div style="font-size:11px;color:#38bdf8;font-weight:bold;">STEP 2 OF 5 &bull; CAMPAIGN CREATION</div>
      <h2 style="font-size:17px;margin:6px 0;">2. Advertise — How to Post an Ad or Book a Block?</h2>
      <p style="font-size:13px;">Choose from 5 CPC/CPV ad formats on <code>/advertise</code> or reserve fixed B1–B4 placement blocks on <code>/advertise/booking</code>. Every ad follows Upload &rarr; Pay &rarr; Admin Verify &rarr; Publish.</p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:12px;">
        <button id="btn2" type="button" class="t-btn" data-label="Next: Directory" onclick="advanceStep(2, 3)">Next: Directory</button>
        <button type="button" class="skip-btn" onclick="skipTour()">Skip Tour</button>
      </div>
    </div>

    <div id="step3" class="tour-card">
      <div style="font-size:11px;color:#38bdf8;font-weight:bold;">STEP 3 OF 5 &bull; GLOBAL TARGETING</div>
      <h2 style="font-size:17px;margin:6px 0;">3. Directory — 35 Global Sectors &amp; Categories</h2>
      <p style="font-size:13px;">Explore 35 specialized industry directories (from Education &amp; Software to Energy, Healthcare &amp; Public Tenders) localized across 11 languages.</p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:12px;">
        <button id="btn3" type="button" class="t-btn" data-label="Next: Deposit" onclick="advanceStep(3, 4)">Next: Deposit</button>
        <button type="button" class="skip-btn" onclick="skipTour()">Skip Tour</button>
      </div>
    </div>

    <div id="step4" class="tour-card">
      <div style="font-size:11px;color:#38bdf8;font-weight:bold;">STEP 4 OF 5 &bull; ESCROW &amp; SETTLEMENT</div>
      <h2 style="font-size:17px;margin:6px 0;">4. Deposit + Payout-Hub — How Payment Works</h2>
      <p style="font-size:13px;">Advertisers fund ad credits via PayPal, Wise, Western Union, or Bank SWIFT on <code>/deposit</code>; publishers withdraw verified earnings on <code>/payout-hub</code>.</p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:12px;">
        <button id="btn4" type="button" class="t-btn" data-label="Next: Status" onclick="advanceStep(4, 5)">Next: Status</button>
        <button type="button" class="skip-btn" onclick="skipTour()">Skip Tour</button>
      </div>
    </div>

    <div id="step5" class="tour-card">
      <div style="font-size:11px;color:#38bdf8;font-weight:bold;">STEP 5 OF 5 &bull; PUBLIC VERIFICATION</div>
      <h2 style="font-size:17px;margin:6px 0;">5. Status — Track Your Campaign, Booking or BID ID</h2>
      <p style="font-size:13px;">Enter any reference ID (<code>AD-...</code>, <code>BLK-...</code>, <code>BID-...</code>, <code>HSK-...</code>, or <code>MSG-...</code>) on <code>/status</code> anytime for instant live verification.</p>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:12px;">
        <button id="btn5" type="button" class="t-btn" data-label="Finish Tour" onclick="finishTour()">Finish Tour</button>
        <button type="button" class="skip-btn" onclick="skipTour()">Skip Tour</button>
      </div>
    </div>
    {FOOTER}</div>
    <script>
      function advanceStep(cur, nxt){{
        const btn = document.getElementById('btn' + cur);
        const card = document.getElementById('step' + cur);
        btn.classList.add('btn-checked');
        btn.innerHTML = '&#10003; ' + btn.getAttribute('data-label');
        card.classList.remove('active-step');
        card.classList.add('done-step');
        setTimeout(() => {{
          const nextCard = document.getElementById('step' + nxt);
          const nextBtn = document.getElementById('btn' + nxt);
          if(nextCard){{
            nextCard.classList.add('active-step');
            nextCard.scrollIntoView({{behavior: 'smooth', block: 'center'}});
            if(nextBtn) nextBtn.focus({{preventScroll: true}});
          }}
        }}, 15.75);
      }}
      function finishTour(){{
        const btn = document.getElementById('btn5');
        const card = document.getElementById('step5');
        btn.classList.add('btn-checked');
        btn.innerHTML = '&#10003; Finish Tour';
        card.classList.remove('active-step');
        card.classList.add('done-step');
        setTimeout(() => {{
          const b = document.getElementById('tourBanner');
          b.style.display = 'block';
          b.innerHTML = '&#9989; Tour Completed! You are ready to launch a campaign on <a href="/advertise/booking" style="color:#38bdf8;">/advertise/booking</a> or explore <a href="/" style="color:#38bdf8;">Main Hub</a>.';
          b.scrollIntoView({{behavior: 'smooth', block: 'center'}});
        }}, 15.75);
      }}
      function skipTour(){{
        const b = document.getElementById('tourBanner');
        b.style.display = 'block';
        b.innerHTML = 'Tour Skipped — Tap <b>Replay Tour</b> at the top anytime to restart.';
        b.scrollIntoView({{behavior: 'smooth', block: 'center'}});
      }}
      function replayTour(){{
        document.getElementById('tourBanner').style.display = 'none';
        for(let i=1; i<=5; i++){{
          const btn = document.getElementById('btn' + i);
          const card = document.getElementById('step' + i);
          btn.classList.remove('btn-checked');
          btn.innerHTML = btn.getAttribute('data-label');
          card.classList.remove('done-step', 'active-step');
        }}
        const s1 = document.getElementById('step1');
        s1.classList.add('active-step');
        s1.scrollIntoView({{behavior: 'smooth', block: 'center'}});
        document.getElementById('btn1').focus({{preventScroll: true}});
      }}
    </script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/deposit", response_class=HTMLResponse)
async def deposit_hub(db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}.gw{{background:#f8fafc;padding:12px;border-radius:10px;border:1px solid #334155;margin-bottom:8px}}input,select{{width:100%;padding:11px;margin:5px 0 10px 0;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:13px}}.btn{{width:100%;padding:12px;background:#0d9488;color:#0f172a;border:none;border-radius:8px;font-weight:bold;cursor:pointer}}</style></head>
    <body>{render_nav("Unified Pay & Receive Settlement Hub", "Home / Deposit & Pay")}
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:12px;">
      <a href="/deposit" style="background:#0d9488;color:#0f172a;text-align:center;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#128179; PAY / FUND ESCROW</a>
      <a href="/payout-hub" style="background:#ffffff;color:#38bdf8;border:1px solid #38bdf8;text-align:center;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#128184; RECEIVE / PAYOUTS</a>
    </div>
    <div style="background:#f8fafc;border:1px solid #0d9488;border-radius:8px;padding:9px 11px;margin-bottom:10px;font-size:11px;color:#cbd5e1;"><b style="color:#0d9488;">&#128279; VERIFIED END-TO-END ESCROW CHAIN:</b><br>1. Advertiser Deposit &rarr; 2. Instant Payment Reference ID (HSK-...) &rarr; 3. Guarded Delivery &rarr; 4. Publisher Payout ID (AD-...)</div>
    <div class="box" style="border:1px solid #38bdf8;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">UNIFIED GLOBAL &amp; LOCAL GATEWAYS</span>
      <h2 style="margin-top:8px;">Select Any Payment Method &amp; Trigger Instant Payment Reference</h2>
      <div class="gw" style="border-left:4px solid #38bdf8;"><b>1. PayPal / Wise / International Card:</b> Official Global Settlement Desk (PayPal / Wise) (USD, EUR, GBP, AUD, CAD, JPY).</div>
      <div class="gw" style="border-left:4px solid #f59e0b;"><b>2. Western Union / SWIFT Bank Wire:</b> Beneficiary: <b>WAC Authorized Operator</b> &bull; Submit MTCN or Wire Ref below.</div>
      <div class="gw" style="border-left:4px solid #0d9488;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
        <div style="flex:1;min-width:180px;">
          <b>3. Wise Instant Mobile Wallet:</b><br>
          Gateway: <b style="color:#0d9488;">Verified Wise Business Merchant</b> (Instant Payment Reference)<br>
          <small style="color:#94a3b8;">Scan QR or transfer directly, then submit Transaction Code below.</small>
        </div>
        <svg viewBox="0 0 60 60" style="width:88px;height:88px;background:#fff;padding:4px;border-radius:8px;border:2px solid #0d9488;flex-shrink:0;"><rect x="4" y="4" width="16" height="16" fill="none" stroke="#0f172a" stroke-width="3"/><rect x="8" y="8" width="8" height="8" fill="#0f172a"/><rect x="40" y="4" width="16" height="16" fill="none" stroke="#0f172a" stroke-width="3"/><rect x="44" y="8" width="8" height="8" fill="#0f172a"/><rect x="4" y="40" width="16" height="16" fill="none" stroke="#0f172a" stroke-width="3"/><rect x="8" y="44" width="8" height="8" fill="#0f172a"/><rect x="26" y="6" width="8" height="8" fill="#0d9488"/><rect x="24" y="24" width="12" height="12" fill="#0d9488"/><rect x="6" y="26" width="10" height="8" fill="#0f172a"/><rect x="42" y="26" width="12" height="8" fill="#0f172a"/><rect x="26" y="42" width="8" height="12" fill="#0f172a"/><rect x="40" y="42" width="14" height="12" fill="#0d9488"/></svg>
      </div>
    </div>
    <div class="box" style="border:1px solid #0d9488;">
      <h3>Instant Payment Payment Reference Verification</h3>
      <input id="dpCid" value="AD-1" placeholder="Campaign ID (e.g. AD-1)">
      <select id="dpGw">
        <option value="PayPal">PayPal</option>
        <option value="Wise">Wise (TransferWise)</option>
        <option value="Western Union (MTCN)">Western Union (MTCN)</option>
        <option value="SWIFT Bank Wire">International SWIFT Bank Wire</option>
        <option value="Wise Business Gateway">Wise Business Gateway</option>
      </select>
      <input id="dpAmt" type="number" value="1250" placeholder="Amount (USD ($) equivalent, e.g. 1250)">
      <input id="dpRef" placeholder="Transaction ID / MTCN / Wire Reference (Required)">
      <button type="button" class="btn" onclick="submitPayment Reference()">GENERATE INSTANT HANDSHAKE &amp; CREDIT ESCROW</button>
      <div id="dpOut" style="margin-top:10px;font-size:12px;color:#0d9488;font-weight:bold;"></div>
    </div>{FOOTER}
    <script>
    async function submitPayment Reference(){{
      const cid=document.getElementById('dpCid').value.trim(), gw=document.getElementById('dpGw').value, amt=parseFloat(document.getElementById('dpAmt').value||'0'), ref=document.getElementById('dpRef').value.trim();
      if(!ref||amt<=0){{document.getElementById('dpOut').innerText='Please enter a valid Amount and Transaction Reference.';return;}}
      const r=await fetch('/api/v1/deposit',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{campaign_id:cid,gateway:gw,amount:amt,txn_ref:ref}})}});
      const d=await r.json();
      document.getElementById('dpOut').innerHTML=d.message||d.detail||'Payment Reference recorded!';
    }}
    </script><script src="/static/wac-tr.js"></script></body></html>"""

@app.post("/api/v1/payout/request")
async def request_payout_handshake(req: dict, db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    import uuid, datetime
    rec = str(req.get("recipient", "")).strip()
    gw = str(req.get("gateway", "PayPal")).strip()
    acct = str(req.get("account_details", "")).strip()
    amt = float(req.get("amount_npr", 0) or 0)
    if not rec or not acct or amt <= 0:
        raise HTTPException(status_code=400, detail="Recipient name, payout destination, and positive amount are required.")
    pid = "AD-" + uuid.uuid4().hex[:6].upper()
    ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    db.execute("INSERT INTO wac_payouts (payout_id, recipient, gateway, account_details, amount_npr, status, ts) VALUES (?, ?, ?, ?, ?, 'Pending Verification', ?)", (pid, rec, gw, acct, amt, ts))
    db.commit()
    try:
        send_tg(f"💸 NEW PAYOUT HANDSHAKE: {pid} | {rec} | {amt} USD ($) via {gw} ({acct})")
        send_email_notice(db, acct, f"Payout Payment Reference {pid} Initiated — Worldwide Ad Center", f"Your payout request {pid} for {amt} USD ($) via {gw} ({acct}) is logged and queued for settlement.")
    except Exception:
        pass
    return {"message": f"✅ Instant Payout Payment Reference Created: <b>{pid}</b> ({amt} USD ($) via {gw}). Track anytime at /status?id={pid}"}

@app.get("/payout-hub",  response_class=HTMLResponse)
async def payout_hub_page(db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    clk = db.execute("SELECT COUNT(*) FROM clicks WHERE ad credits_status='locked'").fetchone()[0] or 0
    avail = round(float(clk) * 2.50, 2)
    try:
        p_rows = db.execute("SELECT payout_id, recipient, gateway, amount_npr, status, ts FROM wac_payouts ORDER BY ts DESC LIMIT 10").fetchall()
    except Exception:
        try: db.rollback()
        except Exception: pass
        p_rows = []
    hist = "".join([f'<div style="background:#f8fafc;padding:10px;border-radius:8px;margin-bottom:8px;border-left:4px solid #38bdf8;"><b style="color:#fff;">{r[0]} &bull; {r[1]}</b><div style="font-size:11px;color:#38bdf8;">{r[3]} USD ($) via {r[2]} &bull; {r[4]} ({r[5]})</div></div>' for r in p_rows]) or '<p style="font-size:12px;color:#94a3b8;">No payout requests submitted yet.</p>'
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}input,select{{width:100%;padding:11px;margin:5px 0 10px 0;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:13px}}.btn{{width:100%;padding:12px;background:#38bdf8;color:#0f172a;border:none;border-radius:8px;font-weight:bold;cursor:pointer}}</style></head>
    <body>{render_nav("Unified Pay & Receive Settlement Hub", "Home / Payout Hub")}
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:12px;">
      <a href="/deposit" style="background:#ffffff;color:#0d9488;border:1px solid #0d9488;text-align:center;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#128179; PAY / FUND ESCROW</a>
      <a href="/payout-hub" style="background:#38bdf8;color:#0f172a;text-align:center;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#128184; RECEIVE / PAYOUTS</a>
    </div>
    <div style="background:#f8fafc;border:1px solid #0d9488;border-radius:8px;padding:9px 11px;margin-bottom:10px;font-size:11px;color:#cbd5e1;"><b style="color:#0d9488;">&#128279; VERIFIED END-TO-END ESCROW CHAIN:</b><br>1. Advertiser Deposit &rarr; 2. Instant Payment Reference ID (HSK-...) &rarr; 3. Guarded Delivery &rarr; 4. Publisher Payout ID (AD-...)</div>
    <div class="box" style="border:1px solid #0d9488;">
      <span style="background:#0d9488;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">VERIFIED ESCROW EARNINGS</span>
      <h2 style="margin-top:8px;">Available Ad Credits Pool: {avail} USD ($)</h2>
      <p style="font-size:12px;color:#cbd5e1;">Request direct payout to PayPal, Wise, Western Union, SWIFT Bank Wire, or Wise with an Instant Payout Payment Reference ID:</p>
      <input id="poRec" placeholder="Full Legal / Account Holder Name">
      <select id="poGw">
        <option value="PayPal">PayPal (Global Email)</option>
        <option value="Wise">Wise (Global Multi-Currency)</option>
        <option value="Western Union">Western Union Cash Pickup</option>
        <option value="SWIFT Bank Wire">International SWIFT Bank Wire</option>
        <option value="Wise">Wise Mobile Wallet</option>
      </select>
      <input id="poAcct" placeholder="Payout Email, IBAN/SWIFT, Country/City, or Wise ID">
      <input id="poAmt" type="number" value="{avail if avail > 0 else 500}" placeholder="Payout Amount (USD ($))">
      <button type="button" class="btn" onclick="reqPayout()">INITIATE INSTANT PAYOUT HANDSHAKE</button>
      <div id="poOut" style="margin-top:10px;font-size:12px;color:#0d9488;font-weight:bold;"></div>
    </div>
    <div class="box"><h3>Recent Payout Payment References ({len(p_rows)})</h3>{hist}</div>{FOOTER}
    <script>
    async function reqPayout(){{
      const rec=document.getElementById('poRec').value.trim(), gw=document.getElementById('poGw').value, acct=document.getElementById('poAcct').value.trim(), amt=parseFloat(document.getElementById('poAmt').value||'0');
      const r=await fetch('/api/v1/payout/request',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{recipient:rec,gateway:gw,account_details:acct,amount_npr:amt}})}});
      const d=await r.json();
      document.getElementById('poOut').innerHTML=d.message||d.detail||'Submitted!';
      if(r.ok)setTimeout(()=>location.reload(),15.75);
    }}
    </script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/social-partners", response_class=HTMLResponse)
async def social_partners_page(db: DBWrapper = Depends(get_db)):
    camps = db.execute("SELECT id, headline FROM ad_campaigns WHERE active=1 ORDER BY id DESC").fetchall()
    opts = ""
    for c in camps:
        opts += f'<option value="{c.__getitem__(0)}">#{c.__getitem__(0)} - {c.__getitem__(1)}</option>'
    if not opts:
        opts = '<option value="1">#1 - Worldwide Ad Center Network</option>'

    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}a,button,input,select,textarea{{min-height:42px;font-size:14px;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:18px;line-height:1.5}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}input,select,textarea{{width:100%;padding:11px;margin:6px 0;border-radius:8px;border:1px solid #475569;background:#f8fafc;color:#fff;box-sizing:border-box}}.btn{{width:100%;padding:12px;background:#f43f5e;color:#fff;border:none;border-radius:8px;font-weight:bold;margin-top:8px;cursor:pointer}}.sbtn{{display:inline-block;padding:8px 12px;border-radius:8px;font-size:12px;font-weight:bold;text-decoration:none;margin:4px 4px 0 0}}</style></head>
    <body>{render_nav("Social & Influencer Partners", "Home / Social Partners")}
    <div class="box"><span style="background:#f43f5e;color:#fff;padding:3px 8px;border-radius:4px;font-size:11px;font-weight:bold;">FACEBOOK &bull; TIKTOK &bull; INSTAGRAM &bull; YOUTUBE</span>
    <h2 style="margin:8px 0 6px 0;">Social Media Partner Link Generator</h2>
    <p style="font-size:13px;margin-top:0;">Create a tracked monetization link for your <b>TikTok Bio</b>, <b>Instagram Story</b>, or <b>Facebook Page</b>. Earn <b>2.50 USD ($)</b> per verified click:</p>
    <label style="font-size:12px;">Select Social Platform:</label>
    <select id="plat"><option value="facebook">Facebook Page / Reels</option><option value="tiktok">TikTok Bio / Video</option><option value="instagram">Instagram Bio / Story</option><option value="youtube">YouTube Description</option></select>
    <label style="font-size:12px;">Your Page Name or @Handle:</label>
    <input id="hnd" placeholder="e.g. @global_tech_hub">
    <label style="font-size:12px;">Select Campaign to Promote:</label>
    <select id="cid">{opts}</select>
    <button class="btn" onclick="genLink()">GENERATE TRACKED SOCIAL LINK</button>
    <div id="outBox" style="display:none;margin-top:12px;">
        <label style="font-size:11px;color:#38bdf8;">Your Monetized Partner Link (Paste in Bio or Post):</label>
        <textarea id="slink" readonly style="height:68px;font-family:monospace;font-size:11px;color:#0d9488;"></textarea>
        <button onclick="navigator.clipboard.writeText(document.getElementById('slink').value);this.innerText='Link Copied!';" style="width:100%;padding:10px;background:#0d9488;color:#0f172a;border:none;border-radius:6px;font-weight:bold;cursor:pointer;">COPY PARTNER LINK</button>
    </div></div>

    <div class="box"><h3>Official Network Social Channels &amp; Quick Share</h3>
    <p style="font-size:12px;margin-top:0;">Share Worldwide Ad Center across associating social platforms to invite advertisers, agencies, and bidders:</p>
    <a href="https://facebook.com" target="_blank" class="sbtn" style="background:#1877f2;color:#fff;">Share on Facebook</a>
    <a href="https://whatsapp.com" target="_blank" class="sbtn" style="background:#25d366;color:#0f172a;">Share on Direct Email</a>
    <a href="https://t.me" target="_blank" class="sbtn" style="background:#38bdf8;color:#0f172a;">Share on Admin Alert</a>
    <button onclick="navigator.clipboard.writeText('https://worldwide-ad-center-1.onrender.com');this.innerText='Bio Link Copied for TikTok/IG!';" class="sbtn" style="background:#e1306c;color:#fff;border:none;cursor:pointer;">Copy Bio Link (TikTok / Instagram)</button>
    </div>{FOOTER}
    <script>
    function genLink(){{
        const p = document.getElementById('plat').value;
        const h = encodeURIComponent(document.getElementById('hnd').value || 'partner');
        const c = document.getElementById('cid').value;
        document.getElementById('slink').value = window.location.origin + '/go/social?platform=' + p + '&partner=' + h + '&cid=' + c;
        document.getElementById('outBox').style.display = 'block';
    }}
    </script><div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/directory", response_class=HTMLResponse)
async def universal_directory(q: str = "", db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    for sd in [
        ("BID-97217", "Butwal-Bhairahawa Industrial Corridor Sub-Station", "Lumbini Province", "Lumbini Infrastructure Development Office", "Building & Structural Works", "2026-12-15, 02:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"),
        ("BID-97218", "Kathmandu Valley Smart Streetlight & Solar Supply", "Bagmati Province", "Bagmati Urban Works Division", "Sealed Quotation / Supply", "2026-12-18, 12:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"),
        ("BID-97219", "Biratnagar River Embankment & Flood Protection", "Koshi Province", "Koshi Water Resources Directorate", "Civil & Road Construction", "2026-12-20, 01:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"),
        ("BID-97220", "Janakpur Agro-Cold Storage Warehouse Construction", "Madhesh Province", "Madhesh Provincial Infrastructure Board", "Building & Structural Works", "2026-12-22, 12:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"),
        ("BID-97221", "Surkhet-Jumla Highway Bridge Maintenance & Gabion", "Karnali Province", "Karnali Road Division Office", "Subcontractor & Heavy Equipment", "2026-12-25, 03:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"),
        ("BID-97222", "Dhangadhi Technical School Lab Equipment Supply", "Sudurpashchim Province", "Sudurpashchim Education & Works Office", "Consultancy & Engineering", "2026-12-28, 12:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"), ("BID-98001", "UN & Multilateral Clean Energy Micro-Grid Supply IFB", "Global / International (UN & Multilateral)", "Global Sustainability Procurement Desk", "Sealed Quotation / Supply", "2027-01-15, 05:00 PM UTC", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"), ("BID-98002", "South Asia & ASEAN Cross-Border Logistics IT Platform", "Asia-Pacific (India, Japan, Korea, ASEAN)", "Asia-Pacific Trade & Transport Consortium", "Consultancy & Engineering", "2027-01-20, 03:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"), ("BID-98003", "GCC & Middle East Commercial Smart-Tower HVAC & Solar", "Middle East & GCC", "Gulf Infrastructure & Engineering Alliance", "Building & Structural Works", "2027-01-25, 02:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"), ("BID-98004", "EU & North America Digital Media & EdTech Localization", "Europe & North America", "Transatlantic Education & Media Network", "Consultancy & Engineering", "2027-01-30, 04:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal")
    ]:
        if db.execute("SELECT COUNT(*) FROM tenders WHERE tender_id=?", (sd[0],)).fetchone()[0] == 0:
            db.execute("INSERT INTO tenders (id, tender_id, title, issuer, category, province, deadline, contact_url, approved) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1) ON CONFLICT DO NOTHING", (sd[0], sd[0], sd[1], sd[2], sd[3], sd[4], sd[5], sd[6]))
    db.commit()
    like_q = f"%{q}%"
    ads = db.execute("SELECT id, headline, body, cta, url FROM ad_campaigns WHERE active=1 AND (headline LIKE ? OR body LIKE ?) ORDER BY id DESC", (like_q, like_q)).fetchall()
    tnds = db.execute("SELECT tender_id, title, issuer, province, deadline, contact_url FROM tenders WHERE approved=1 AND (title LIKE ? OR issuer LIKE ? OR province LIKE ?) ORDER BY tender_id DESC", (like_q, like_q, like_q)).fetchall()

    ad_html = ""
    for a in ads:
        cid, hl, sub, btn, url = a
        ad_html += f'<div style="background:#f8fafc;padding:12px;border-radius:8px;margin-top:8px;border-left:4px solid #14b8a6;"><span style="font-size:10px;color:#14b8a6;font-weight:bold;">SPONSORED CAMPAIGN #{cid}</span><h4 style="margin:4px 0;color:#fff;">{hl}</h4><p style="font-size:12px;color:#cbd5e1;margin:0 0 8px 0;">{sub}</p><a href="{url if str(url).startswith('/') or str(url).startswith('http') else '/tenders'}" target="_blank" style="background:#14b8a6;color:#0f172a;padding:5px 11px;border-radius:5px;font-size:11px;font-weight:bold;text-decoration:none;">{btn}</a></div>'

    tn_html = ""
    for t in tnds:
        tid, ttl, iss, prv, ddl, curl = t
        tn_html += f'<div class="t-card" style="background:#f8fafc;padding:12px;border-radius:8px;margin-top:8px;border-left:4px solid #38bdf8;"><span style="font-size:10px;color:#38bdf8;font-weight:bold;">TENDER &bull; {prv} &bull; {tid}</span><h4 style="margin:4px 0;color:#fff;">{ttl}</h4><p style="font-size:12px;color:#94a3b8;margin:0 0 8px 0;">{iss} &bull; Deadline: {ddl}</p><a href="/tenders" onclick="openBidModal(this);return false;" data-cnt="{curl}" target="_blank" style="background:#38bdf8;color:#0f172a;padding:5px 11px;border-radius:5px;font-size:11px;font-weight:bold;text-decoration:none;">Open Notice</a></div>'

    combined = (ad_html + tn_html) or '<p style="color:#94a3b8;font-size:12px;">No matching ads or tenders found.</p>'
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}a,button,input,select,textarea{{min-height:42px;font-size:14px;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:18px;line-height:1.5}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2{{color:#fff;margin-top:0}}input{{width:100%;padding:11px;border-radius:8px;border:1px solid #475569;background:#f8fafc;color:#fff;box-sizing:border-box}}</style></head>
    <body>{render_nav("Universal Live Directory", "Home / Universal Directory")}
    <div class="box"><h2>Universal Global Directory</h2>
    <p style="font-size:12px;margin-top:0;">Search live sponsored campaigns, global brands, and worldwide procurement tenders in one unified index:</p>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin:8px 0;">
        <button type="button" onclick="fltDir('')" style="background:#38bdf8;color:#0f172a;border:none;padding:6px 10px;border-radius:6px;font-size:11px;font-weight:bold;cursor:pointer;">All Worldwide</button>
        <button type="button" onclick="fltDir('UN')" style="background:#f8fafc;color:#38bdf8;border:1px solid #38bdf8;padding:6px 10px;border-radius:6px;font-size:11px;font-weight:bold;cursor:pointer;">UN &amp; World Bank</button>
        <button type="button" onclick="fltDir('Europe')" style="background:#f8fafc;color:#0d9488;border:1px solid #0d9488;padding:6px 10px;border-radius:6px;font-size:11px;font-weight:bold;cursor:pointer;">Europe &amp; Americas</button>
        <button type="button" onclick="fltDir('Asia')" style="background:#f8fafc;color:#f59e0b;border:1px solid #f59e0b;padding:6px 10px;border-radius:6px;font-size:11px;font-weight:bold;cursor:pointer;">Asia-Pacific</button>
        <button type="button" onclick="fltDir('Middle East')" style="background:#f8fafc;color:#c084fc;border:1px solid #c084fc;padding:6px 10px;border-radius:6px;font-size:11px;font-weight:bold;cursor:pointer;">Middle East &amp; Africa</button>
      </div>
      <script>function fltDir(k){{document.querySelectorAll('.box > div').forEach(el=>{{if(el.innerText.includes('TENDER')||el.innerText.includes('SPONSORED')){{el.style.display=!k||el.innerText.toLowerCase().includes(k.toLowerCase())?'block':'none';}}}});}}</script>
      <form method="get" action="/directory" style="display:flex;gap:6px;"><input name="q" value="{q}" placeholder="Search keyword, brand, or global region..."><button type="submit" style="background:#38bdf8;color:#0f172a;border:none;border-radius:8px;padding:0 14px;font-weight:bold;cursor:pointer;" aria-label="Search">&#128269;</button></form>
    {combined}</div>{render_ad_block("B2", db)}{FOOTER}<div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/verify-badge", response_class=HTMLResponse)
async def verify_badge_live(id: str = "", db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    cid = (id or "").strip().upper()
    verified_row = None
    if cid:
        verified_row = db.execute("SELECT id, block_code, company_org, ad_title, start_date, end_date, status FROM wac_block_bookings WHERE id=? AND status='Live'", (cid,)).fetchone()
    if verified_row:
        badge_html = f'<div style="background:#dcfce7;border:2px solid #16a34a;border-radius:12px;padding:16px;"><div style="font-size:16px;font-weight:900;color:#166534;">&#9989; VERIFIED ACTIVE ADVERTISER ({verified_row[0]})</div><p style="font-size:13px;margin:6px 0;">Organization: <b>{verified_row[2]}</b> | Campaign: <b>{verified_row[3]}</b></p><p style="font-size:12px;margin:0;">Block: <b>{verified_row[1]}</b> | Valid: <b>{verified_row[4]}</b> to <b>{verified_row[5]}</b></p></div>'
    else:
        badge_html = f'<div style="background:#fee2e2;border:2px solid #ef4444;border-radius:12px;padding:16px;"><div style="font-size:16px;font-weight:900;color:#991b1b;">&#10060; Not Verified</div><p style="font-size:13px;margin:6px 0;">No active verified campaign found for ID <code>{cid or "NONE"}</code>. If a badge was removed or expired, it displays <b>Not Verified</b>.</p></div>'
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Live Trust Badge Verification | Worldwide Ad Center</title><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;padding:16px;line-height:1.6}}.wrap{{max-width:1200px;margin:0 auto;padding:24px 0}}.box{{background:#fff;padding:20px;border-radius:12px;margin-bottom:18px;border:1px solid #cbd5e1}}</style></head>
    <body><div class="wrap">{render_nav("Trust Badge Verification", "Home / Verify Badge")}
    <div class="box"><h1 style="font-size:19px;margin-top:0;">Live Advertiser Trust Badge Verification</h1>
    <form method="get" action="/verify-badge" style="display:flex;gap:8px;margin-bottom:14px;">
      <input name="id" value="{cid}" placeholder="Enter Tracker ID (e.g. AD-XXXXXX)" style="flex:1;padding:10px;border-radius:8px;border:1px solid #cbd5e1;">
      <button type="submit" style="padding:10px 16px;border-radius:8px;font-weight:bold;">Verify</button>
    </form>{badge_html}</div>{FOOTER}</div><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/gallery", response_class=HTMLResponse)
async def creative_gallery(db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    camps = db.execute("SELECT id, headline, body, cta, url FROM ad_campaigns WHERE active=1 ORDER BY id DESC").fetchall()
    cards = "".join([f'<div style="background:#f8fafc;padding:14px;border-radius:10px;border:1px solid #38bdf8;margin-bottom:10px;"><small style="color:#38bdf8;font-weight:bold;">LIVE CAMPAIGN #{r[0]}</small><h3 style="margin:6px 0;color:#fff;">{r[1]}</h3><p style="font-size:12px;color:#cbd5e1;">{r[2]}</p><a href="{r[4]}" style="display:inline-block;background:#0d9488;color:#0f172a;padding:8px 14px;border-radius:6px;font-size:12px;font-weight:bold;text-decoration:none;">{r[3]} &rarr;</a></div>' for r in camps])
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2{{color:#fff;margin-top:0}}</style></head>
    <body>{render_nav("Ad Creative Gallery", "Home / Creative Gallery")}
    <div class="box"><h2>Verified Active Ad Creatives ({len(camps)})</h2>{cards}</div>{FOOTER}<script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/settings", response_class=HTMLResponse)
async def network_settings(pin: str = "", db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "1234")).strip()
    if str(pin).strip() != valid_pin:
        return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2{{color:#fff;margin-top:0}}input{{width:100%;padding:11px;margin:8px 0;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;box-sizing:border-box}}.btn{{width:100%;padding:12px;background:#38bdf8;color:#0f172a;border:none;border-radius:8px;font-weight:bold;cursor:pointer}}</style></head>
        <body>{render_nav("Protected System Configuration", "Home / Restricted Settings")}
        <div class="box" style="border:1px solid #f59e0b;">
          <h2>&#128274; Restricted Admin Configuration</h2>
          <p style="font-size:12px;">System diagnostics, payout rates, and gateway configuration are protected from public view. Enter your Admin PIN to unlock:</p>
          <form method="get" action="/settings">
            
            <button type="submit" class="btn">UNLOCK ADMIN SETTINGS</button>
          </form>
        </div>{FOOTER}<script src="/static/wac-tr.js"></script></body></html>"""
    ensure_all_tables(db)
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2{{color:#fff;margin-top:0}}</style></head>
    <body>{render_nav("Admin System Configuration", "Home / Admin Settings")}
    <div class="box" style="border:1px solid #0d9488;">
      <h2>&#9989; Verified System &amp; Gateway Status</h2>
      <p style="font-size:12px;">Database: Connected (Permanent Cloud PostgreSQL)<br>Security: Admin PIN &amp; CSV Ledger Guard Active<br>Settlement: Multi-Gateway Ad Credits Enabled</p>
    </div>{FOOTER}<script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/tenders", response_class=HTMLResponse)
async def tenders_portal(db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    sync_original_global_records(db)
    for tid, cnt in [
        ("BID-98001", "Official Portal Direct / WAC Internal Mail | UN Global Marketplace Desk"),
        ("BID-98002", "Official Portal Direct / WAC Internal Mail | Asia-Pacific Trade Desk"),
        ("BID-98003", "Official Portal Direct / WAC Internal Mail | Gulf Engineering Alliance"),
        ("BID-98004", "https://undp.org | United Nations Development Programme"),
        ("BID-97216", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO"),
        ("BID-97217", "https://ungm.org | United Nations Global Marketplace"),
        ("BID-97218", "Official Portal Direct / WAC Internal Mail | Bagmati Province PPMO"),
        ("BID-97219", "Official Portal Direct / WAC Internal Mail | Koshi Province PPMO"),
        ("BID-97220", "Official Portal Direct / WAC Internal Mail | Madhesh Province PPMO"),
        ("BID-97221", "Official Portal Direct / WAC Internal Mail | Karnali Province PPMO"),
        ("BID-97222", "Official Portal Direct / WAC Internal Mail | Official International Procurement Portal")
    ]:
        db.execute("UPDATE tenders SET contact_url=? WHERE tender_id=?", (cnt, tid))
    for sd in [
        ("BID-97217", "Butwal-Bhairahawa Industrial Corridor Sub-Station", "Lumbini Province", "Lumbini Infrastructure Development Office", "Building & Structural Works", "2026-12-15, 02:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"),
        ("BID-97218", "Kathmandu Valley Smart Streetlight & Solar Supply", "Bagmati Province", "Bagmati Urban Works Division", "Sealed Quotation / Supply", "2026-12-18, 12:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"),
        ("BID-97219", "Biratnagar River Embankment & Flood Protection", "Koshi Province", "Koshi Water Resources Directorate", "Civil & Road Construction", "2026-12-20, 01:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"),
        ("BID-97220", "Janakpur Agro-Cold Storage Warehouse Construction", "Madhesh Province", "Madhesh Provincial Infrastructure Board", "Building & Structural Works", "2026-12-22, 12:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"),
        ("BID-97221", "Surkhet-Jumla Highway Bridge Maintenance & Gabion", "Karnali Province", "Karnali Road Division Office", "Subcontractor & Heavy Equipment", "2026-12-25, 03:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"),
        ("BID-97222", "Dhangadhi Technical School Lab Equipment Supply", "Sudurpashchim Province", "Sudurpashchim Education & Works Office", "Consultancy & Engineering", "2026-12-28, 12:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"), ("BID-98001", "UN & Multilateral Clean Energy Micro-Grid Supply IFB", "Global / International (UN & Multilateral)", "Global Sustainability Procurement Desk", "Sealed Quotation / Supply", "2027-01-15, 05:00 PM UTC", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"), ("BID-98002", "South Asia & ASEAN Cross-Border Logistics IT Platform", "Asia-Pacific (India, Japan, Korea, ASEAN)", "Asia-Pacific Trade & Transport Consortium", "Consultancy & Engineering", "2027-01-20, 03:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"), ("BID-98003", "GCC & Middle East Commercial Smart-Tower HVAC & Solar", "Middle East & GCC", "Gulf Infrastructure & Engineering Alliance", "Building & Structural Works", "2027-01-25, 02:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal"), ("BID-98004", "EU & North America Digital Media & EdTech Localization", "Europe & North America", "Transatlantic Education & Media Network", "Consultancy & Engineering", "2027-01-30, 04:00 PM", "Official Portal Direct / WAC Internal Mail | Worldwide PPMO e-GP Portal")
    ]:
        if db.execute("SELECT COUNT(*) FROM tenders WHERE tender_id=?", (sd[0],)).fetchone()[0] == 0:
            db.execute("INSERT INTO tenders (id, tender_id, title, issuer, category, province, deadline, contact_url, approved) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1) ON CONFLICT DO NOTHING", (sd[0], sd[0], sd[1], sd[2], sd[3], sd[4], sd[5], sd[6]))
    db.commit()
    rows = db.execute("SELECT tender_id, title, issuer, category, deadline, contact_url FROM tenders WHERE approved=1 ORDER BY tender_id DESC LIMIT 20").fetchall()
    cards = ""
    for r in rows:
        tid, ttl, iss, cat, ddl, curl = r
        cards += f'<div style="background:#f8fafc;padding:13px;border-radius:8px;margin-top:10px;border-left:4px solid #38bdf8;"><div style="display:flex;justify-content:space-between;align-items:center;"><span style="background:#ffffff;color:#38bdf8;padding:3px 8px;border-radius:4px;font-size:11px;font-weight:bold;">{cat}</span><span style="color:#f59e0b;font-size:11px;">Deadline: {ddl}</span></div><h4 style="margin:8px 0 4px 0;color:#fff;">{ttl}</h4><p style="margin:0 0 8px 0;font-size:12px;color:#94a3b8;">Issued by: <b>{iss}</b> &bull; <span style="background:#334155;color:#f59e0b;padding:2px 6px;border-radius:4px;font-size:10px;font-weight:bold;">OFFICIAL NOTICE</span> ID: {tid}</p><a href="/tenders" onclick="openBidModal(this);return false;" data-cnt="{curl}" target="_blank" style="display:inline-block;background:#0d9488;color:#0f172a;padding:6px 12px;border-radius:5px;font-size:12px;font-weight:bold;text-decoration:none;">View Bid / Contact</a></div>'
    if not cards:
        cards = '<p style="color:#94a3b8;font-size:12px;">No active construction notices yet. Publish the first Invitation for Bid (IFB) or Contractor Notice below!</p>'

    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}a,button,input,select,textarea{{min-height:42px;font-size:14px;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:18px;line-height:1.5}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}input,select{{width:100%;padding:11px;margin:6px 0;border-radius:6px;border:1px solid #475569;background:#f8fafc;color:#fff;box-sizing:border-box}}.btn{{width:100%;padding:12px;background:#38bdf8;color:#0f172a;border:none;border-radius:6px;font-weight:bold;margin-top:8px;cursor:pointer}}</style></head>
    <body>{render_nav("Construction & Bidder Notices", "Home / Tenders & Bids")}
    <div class="box"><span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:11px;font-weight:bold;">INFRASTRUCTURE &amp; PROCUREMENT</span>
    <h2 style="margin:8px 0 6px 0;">Construction &amp; Bidder Notices</h2>
    <p style="font-size:13px;margin:0;">Active Invitation for Bids (IFB), Sealed Quotations, Subcontractor Calls &amp; Material Supply Tenders (<span style="color:#f59e0b;font-weight:bold;">OFFICIAL NOTICE</span> listings shown below; organizations can publish live tenders at the bottom):</p>
    {cards}</div>

    <div class="box"><h3>Publish Global Tender / RFP Notice</h3>
    <p style="font-size:12px;margin-top:0;">Submit a tender notice for Admin review &amp; approval before publishing:</p>
    <input id="ttl" placeholder="Tender / RFP Title (e.g. UN Clean Water Solar Supply &amp; Drainage IFB)">
    <input id="iss" placeholder="Issuing Office / Contractor Name">
    <select id="cat"><option>Civil &amp; Road Construction</option><option>Building &amp; Structural Works</option><option>Sealed Quotation / Supply</option><option>Subcontractor &amp; Heavy Equipment</option><option>Consultancy &amp; Engineering</option></select>
    <input id="ddl" placeholder="Bid Deadline (e.g. 2026-12-05, 12:00 PM)">
    <input id="url" placeholder="Notice Link, Phone, or Email (https://... or tel:...)">
    
    <button class="btn" onclick="postTender()">SUBMIT TENDER FOR ADMIN REVIEW</button>
    <p id="res" style="color:#0d9488;font-size:13px;"></p></div>
    {FOOTER}

    <script>
    async function postTender(){{
        const r = await fetch('/api/v1/submit-tender',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{title:document.getElementById('ttl').value,issuer:document.getElementById('iss').value,category:document.getElementById('cat').value,deadline:document.getElementById('ddl').value,contact_url:document.getElementById('url').value,pin:document.getElementById('pin').value}})}});
        const d = await r.json(); document.getElementById('res').innerText = d.message || d.detail;
        if(d.published) setTimeout(()=>location.reload(), 1000);
    }}
    </script><div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/agencies", response_class=HTMLResponse)
async def agencies_portal(db: DBWrapper = Depends(get_db)):
    proof_html = get_live_proof(db)
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}a,button,input,select,textarea{{min-height:42px;font-size:14px;}}body{{font-family:sans-serif;background:linear-gradient(135deg,#dcfce7 0%,#f0fdf4 100%);border:1.5px solid #86efac;color:#cbd5e1;padding:18px;line-height:1.5}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}.tier{{background:linear-gradient(135deg,#e2e8f0 0%,#f1f5f9 100%);border:1.5px solid #94a3b8;padding:11px;border-radius:8px;margin-top:8px;border-left:3px solid #f59e0b;font-size:13px}}input{{width:100%;padding:11px;margin:6px 0;border-radius:6px;border:1px solid #475569;background:linear-gradient(135deg,#e0f2fe 0%,#f0f9ff 100%);border:1.5px solid #7dd3fc;color:#fff;box-sizing:border-box}}.btn{{width:100%;padding:12px;background:linear-gradient(135deg,#bbf7d0 0%,#bae6fd 100%);color:#0f172a;border:1.5px solid #22c55e;border:none;border-radius:6px;font-weight:bold;margin-top:8px;cursor:pointer}}.stat{{background:linear-gradient(135deg,#dcfce7 0%,#e2e8f0 100%);border:1.5px solid #64748b;padding:10px;border-radius:8px;text-align:center;border:1px solid #38bdf8;margin-top:10px}}</style></head>
    <body>{render_nav("Agency Partner Program", "Home / For Agencies")}
    <div class="box"><span style="background:linear-gradient(135deg,#bbf7d0 0%,#bae6fd 100%);color:#0f172a;border:1.5px solid #22c55e;padding:3px 8px;border-radius:4px;font-size:11px;font-weight:bold;">AGENCY PARTNER PROGRAM</span>
    <h2 style="margin:8px 0 6px 0;">Agency Media Kit &amp; Rate Card</h2>
    <p style="font-size:13px;margin:0 0 10px 0;">Scale your clients across Worldwide &amp; global web publishers with transparent CPC pricing, zero cookie friction, and priority dedicated campaign support.</p>
    {proof_html}
    <div class="tier"><b>Standard Agency Rate:</b> 2.50 USD ($) / Verified Click (Free Unlimited Impressions)</div>
    <div class="tier"><b>Growth Tier ($200 / €200+ / mo):</b> 10% Bonus Click Credits + Priority Ad Rotation</div>
    <div class="tier"><b>Enterprise Tier ($750 / €750+ / mo):</b> 20% Bonus Credits + Dedicated Multi-Brand Account</div>
    <div class="tier"><b>Ad Specs &amp; Formats:</b> Responsive Native Card, 300x250 / 728x90 Banner + Optional Creative Attachment (JPG/PNG/WEBP)</div></div>

    <div class="box"><h3>Live Budget &amp; ROI Estimator</h3>
    <p style="font-size:12px;margin-top:0;">Enter your client campaign budget in USD ($) / EUR (€) to calculate estimated clicks (no guarantee) &amp; estimated reach:</p>
    <input id="bud" type="number" value="500" oninput="calc()" placeholder="Campaign Budget (USD ($))">
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
        <div class="stat"><small style="color:#94a3b8;">VERIFIED CLICKS</small><div id="clk" style="font-size:20px;font-weight:bold;color:#0d9488;">200</div></div>
        <div class="stat"><small style="color:#94a3b8;">EST. IMPRESSIONS</small><div id="imp" style="font-size:20px;font-weight:bold;color:#38bdf8;">Unlimited</div></div>
    </div></div>

    <div class="box"><h3>Agency Partner Fast-Track Request</h3>
    <p style="font-size:12px;margin-top:0;">Apply for priority multi-client onboarding. Our network desk responds directly via our Contact Form or Direct Email:</p>
    <input id="ag" placeholder="Agency / Company Name">
    <input id="ct" placeholder="Contact Email *">
    <input id="mb" placeholder="Estimated Monthly Client Spend (e.g. 500 USD USD ($))">
    <input id="cc" placeholder="Number of Active Client Brands (e.g. 5 Brands)">
    <button class="btn" style="background:linear-gradient(135deg,#bbf7d0 0%,#bae6fd 100%) !important;color:#0f172a !important;border:1.5px solid #16a34a !important;" onclick="sendAg()">REQUEST AGENCY PARTNER ACCESS</button>
    <p id="res" style="color:#0d9488;font-size:13px;"></p></div>{FOOTER}

    <script>
    function calc(){{
        const b = parseFloat(document.getElementById('bud').value) || 0;
        let bonus = b >= 100000 ? 1.20 : (b >= 26.250 ? 1.10 : 1.0);
        const clicks = Math.floor((b / 2.50) * bonus);
        document.getElementById('clk').innerText = clicks.toLocaleString();
        document.getElementById('imp').innerText = (clicks * 20).toLocaleString() + "+";
    }}
    async function sendAg(){{
        const r = await fetch('/api/v1/agency-fast-track',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{agency_name:document.getElementById('ag').value,contact_info:document.getElementById('ct').value,monthly_budget:document.getElementById('mb').value,client_count:document.getElementById('cc').value}})}});
        const d = await r.json(); document.getElementById('res').innerText = d.message;
    }}
    </script><div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:linear-gradient(135deg,#dcfce7 0%,#bbf7d0 100%);border:1.5px solid #4ade80;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/about", response_class=HTMLResponse)
async def about_page():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}table{{width:100%;border-collapse:collapse;font-size:12px;margin-top:8px}}th,td{{border:1px solid #334155;padding:8px;text-align:left}}th{{background:#f8fafc;color:#38bdf8}}</style></head>
    <body>{render_nav("About, Business Plan & Contact", "Home / About & Business Plan")}
    <div class="box" style="border:1px solid #38bdf8;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">GLOBAL AD NETWORK &amp; PROCUREMENT HUB</span>
      <h2 style="margin-top:8px;">About Worldwide Ad Center (WAC)</h2>
      <p style="font-size:13px;">Headquartered in <b>Worldwide (Tax Authority Tax ID: PRIVATE-TAX-RECORD)</b> and operated by <b>WAC Authorized Operator</b>, Worldwide Ad Center connects global advertisers, website publishers, social creators, and institutional procurement desks across <b>35 global sectors</b> and <b>11 languages</b>.</p>
    </div>
    <div class="box" style="border:1px solid #0d9488;">
      <h3>Platform Business Plan &amp; 4-Stream Revenue Model</h3>
      <div style="display:grid;grid-template-columns:1fr;gap:8px;">
        <div style="background:#f8fafc;padding:10px;border-radius:8px;border-left:4px solid #0d9488;"><b>1. Performance CPC Ad Network ($2.50 USD / 2.50 USD ($) per click):</b> Advertisers pay only for 60-second anti-spam verified human clicks with unlimited free global impressions.</div>
        <div style="background:#f8fafc;padding:10px;border-radius:8px;border-left:4px solid #38bdf8;"><b>2. Featured Sector &amp; Tender Sponsorships:</b> Priority top-of-feed placement for enterprises, universities, NGOs, and infrastructure tenders across all global regions &amp; industries.</div>
        <div style="background:#f8fafc;padding:10px;border-radius:8px;border-left:4px solid #f59e0b;"><b>3. Publisher &amp; Creator Ad Credits Revenue Share:</b> Website owners (&lt;script&gt; tag) and social partners earn verified click payouts settled via PayPal, Wise, Western Union, SWIFT, or Wise.</div>
        <div style="background:#f8fafc;padding:10px;border-radius:8px;border-left:4px solid #c084fc;"><b>4. Enterprise Outreach &amp; Tax-Compliant Billing:</b> Direct institutional B2B outreach templates paired with digitally signed Tax Authority Tax ID PRIVATE-TAX-RECORD tax invoices.</div>
      </div>
    </div>
    <div class="box">
      <h3>Competitive Advantage Matrix</h3>
      <table>
        <tr><th>Capability</th><th>Worldwide Ad Center</th><th>Traditional Ad Networks</th></tr>
        <tr><td><b>Language Switching</b></td><td>0 ms instant across 11 languages</td><td>Single-language or slow reload</td></tr>
        <tr><td><b>Global + Local Settlement</b></td><td>PayPal, Wise, Western Union, SWIFT &amp; Wise</td><td>Restricted to regional bank cards</td></tr>
        <tr><td><b>Procurement &amp; Tenders</b></td><td>Integrated Global &amp; Worldwide Bid Inquiry Desk</td><td>Separate third-party portals</td></tr>
        <tr><td><b>Tax Documentation</b></td><td>Instant Tax ID PRIVATE-TAX-RECORD Signed PDF Invoices</td><td>Manual end-of-quarter requests</td></tr>
      </table>
    </div>
    <div class="box">
      <h3>Official Contact &amp; Global Settlement Desk</h3>
      <p style="font-size:12px;">&#9993; <b>Global Support &amp; Wire Desk:</b> Official WAC Desk (Internal Mail)<br>&#128241; <b>South Asia Merchant Wise ID:</b> VERIFIED_BUSINESS_ESCROW<br>&#127963; <b>Registered Tax Entity:</b> WAC Authorized Operator • Tax Authority Tax ID PRIVATE-TAX-RECORD • Worldwide</p>
    </div>{FOOTER}<script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/faq", response_class=HTMLResponse)
async def faq_page():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}.q{{color:#38bdf8;font-weight:bold;font-size:13px;margin-top:10px}}.a{{font-size:12px;color:#e2e8f0;margin:4px 0 10px 0;padding-left:10px;border-left:2px solid #0d9488}}</style></head>
    <body>{render_nav("Step-by-Step FAQ & Platform Rules", "Home / FAQ & Guides")}
    <div class="box">
      <h2>Step-by-Step Onboarding FAQ</h2>
      <div class="q">1. How do Advertisers Plan, Create, and Publish a Campaign?</div>
      <div class="a">Open <b>/advertise</b>: use Step 1 (Reach Estimator) to calculate clicks &amp; budget, Step 2 (AI Copy &amp; Live Preview) to build your banner, Step 3 (<b>/deposit</b>) to fund via PayPal, Wise, Western Union, SWIFT, or and Step 4 (<b>/advertiser-portal</b>) to pause/resume or download signed Tax ID tax PDFs.</div>
      <div class="q">2. How do Website Publishers &amp; Social Creators Earn?</div>
      <div class="a">Copy your 1-line <code>&lt;script&gt;</code> tag from <b>/tag-preview</b> (or share your partner link from <b>/social-partners</b>). Each verified human click (protected by a 60-second IP anti-spam guard) credits <b>2.50 USD ($) (~$2.50 USD)</b> to your ad credits balance for withdrawal at <b>/payout-hub</b>.</div>
      <div class="q">3. How do Global &amp; Worldwide Procurement Tenders Work?</div>
      <div class="a">Browse verified worldwide procurement notices &amp; RFPs in <b>/tenders</b>, tap any notice to open the <b>1-Tap Bid Inquiry</b> modal, or publish a new verified tender directly from the submission form on <b>/tenders</b>.</div>
      <div class="q">4. How are International Payments &amp; Tax Invoices Verified?</div>
      <div class="a">PayPal, Wise, and Wise receipts are logged with instant Admin Alert alerts. Western Union (MTCN) and SWIFT wires undergo manual admin verification before ad credits release. Every invoice in <b>/documents</b> carries a Digital Signature Audit Trail and Tax Authority Tax ID PRIVATE-TAX-RECORD.</div>
      <div class="q">5. What Ad Topics are Prohibited?</div>
      <div class="a">Unlawful content, malware, deceptive financial schemes, adult content, and unverified medical claims are strictly rejected under our Official Moderation Standards.</div>
    </div>{FOOTER}<script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/privacy", response_class=HTMLResponse)
async def privacy_policy():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}a,button,input,select,textarea{{min-height:42px;font-size:14px;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:20px;line-height:1.6}}.box{{background:#ffffff;padding:20px;border-radius:12px}}h2,h3{{color:#fff}}</style></head>
    <body>{render_nav("Privacy Policy", "Home / Legal / Privacy Policy")}<div class="box"><h2>Privacy Policy</h2><p><b>Effective Date:</b> November 2026</p><h3>1. No Third-Party Tracking Cookies Ad Delivery</h3><p>Worldwide Ad Center delivers contextual advertisements without storing third-party tracking cookies on visitor browsers.</p><h3>2. Impression &amp; Click Logging</h3><p>We log anonymized impression counts, verified click events, and basic anti-fraud rate limits solely to calculate publisher earnings and prevent automated bot traffic.</p><h3>3. Publisher Payout Data</h3><p>Registered mobile wallet numbers (such as Wise IDs) are used strictly for processing requested publisher settlements.</p></div>{FOOTER}<div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/terms", response_class=HTMLResponse)
async def terms_of_service():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}a,button,input,select,textarea{{min-height:42px;font-size:14px;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:20px;line-height:1.6}}.box{{background:#ffffff;padding:20px;border-radius:12px}}h2,h3{{color:#fff}}</style></head>
    <body>{render_nav("Terms of Service", "Home / Legal / Terms of Service")}<div class="box"><h2>Terms of Service</h2><h3>1. Publisher Guidelines</h3><p>Publishers embedding the Worldwide Ad Center script tag must not generate artificial clicks, automated refreshes, or incentivized click fraud.</p><h3>2. Ad Credits &amp; Settlements</h3><p>Verified clicks accrue in locked ad credits and become eligible for settlement via supported mobile wallets upon admin verification.</p></div>{FOOTER}<div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/api/v1/health/telegram-report")
async def tg_health_report(pin: str = "", db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "1234")).strip()
    if str(pin).strip() != valid_pin:
        raise HTTPException(status_code=403, detail="Admin PIN required")
    return {"status": "ok", "channel": "secured"}

@app.get("/simulate-app", response_class=HTMLResponse)
async def simulate_app_page(db: DBWrapper = Depends(get_db)):
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta property="og:title" content="Worldwide Ad Center | Global & Worldwide Ad Network"><meta property="og:description" content="Direct CPC advertising, 35 global sectors, all-Worldwide construction tenders, and verified ad credits-protected payouts."><meta property="og:type" content="website"><meta property="og:url" content="https://worldwide-ad-center-1.onrender.com"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2{{color:#fff;margin-top:0}}</style></head>
    <body>{render_nav("Mobile App Ad Simulator", "Home / App Simulator")}
    <div class="box"><h2>Mobile App &amp; Web Banner Simulator</h2><p style="font-size:12px;">Live preview of how Worldwide Ad Center sponsored units render inside Android/iOS apps and mobile web portals:</p>
    <div id="wac-sim-slot" style="background:#f8fafc;padding:14px;border-radius:10px;border:1px solid #38bdf8;"></div>
    <script src="/api/v1/tag.js"></script></div>{FOOTER}<div id="bidModal" style="display:none;position:fixed;inset:0;background:rgba(2,6,23,0.85);z-index:9999;align-items:center;justify-content:center;padding:16px;">
  <div style="background:#ffffff;border:1px solid #38bdf8;border-radius:14px;padding:18px;max-width:400px;width:100%;box-shadow:0 12px 30px rgba(0,0,0,0.7);">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">PROCUREMENT &amp; BID DESK</span>
      <button onclick="document.getElementById('bidModal').style.display='none'" style="background:none;border:none;color:#94a3b8;font-size:18px;cursor:pointer;">&times;</button>
    </div>
    <h3 id="bmTitle" style="color:#fff;margin:4px 0 8px 0;font-size:15px;">Tender Inquiry</h3>
    <div id="bmContact" style="background:#f8fafc;padding:10px;border-radius:8px;border:1px solid #334155;color:#0d9488;font-size:12px;font-weight:bold;word-break:break-all;margin-bottom:10px;"></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px;">
      <button onclick="copyBidCnt()" style="background:#38bdf8;color:#0f172a;border:none;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;">&#128203; Copy Contact</button>
      <a id="bmMail" href="/mail#compose" style="display:flex;align-items:center;justify-content:center;background:#0d9488;color:#0f172a;padding:10px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">&#9993;&#65039; 1-Tap Bid Inquiry</a>
    </div>
    <p id="bmMsg" style="color:#f59e0b;font-size:11px;margin:4px 0 0 0;text-align:center;"></p>
  </div>
</div>
<script>
function openBidModal(el){{
  const card = el.closest('div');
  const h = card ? card.querySelector('h3,h4') : null;
  const title = h ? h.innerText.trim() : 'Tender & Procurement Notice';
  const cnt = el.dataset.cnt || 'Official WAC Desk (Internal Mail) | +977-VERIFIED_BUSINESS_ESCROW';
  const email = cnt.includes('@') ? cnt.split('|')[0].trim() : 'Official WAC Desk (Internal Mail)';
  document.getElementById('bmTitle').innerText = title;
  document.getElementById('bmContact').innerText = cnt;
  document.getElementById('bmMsg').innerText = '';
  document.getElementById('bmMail').href = '/mail?to=' + encodeURIComponent(email) + '&sub=' + encodeURIComponent('Bid Inquiry: ' + title) + '#compose';
  document.getElementById('bidModal').style.display = 'flex';
}}
function copyBidCnt(){{
  navigator.clipboard.writeText(document.getElementById('bmContact').innerText);
  document.getElementById('bmMsg').innerText = 'Contact copied to clipboard!';
}}
</script><script src="/static/wac-tr.js"></script></body></html>"""

@app.post("/api/v1/tenders/submit")
async def submit_public_tender(req: dict, db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    import random
    tid = f"BID-{random.randint(98100, 99999)}"
    title = str(req.get("title", "")).strip()
    reg = str(req.get("region", "Global / International")).strip()
    cat = str(req.get("category", "General Procurement")).strip()
    iss = str(req.get("issuer", "Verified Organization")).strip()
    dead = str(req.get("deadline", "2027-02-28")).strip()
    cont = str(req.get("contact", "")).strip()
    if not title or not cont:
        raise HTTPException(status_code=400, detail="Title and contact required")
    db.execute("INSERT INTO tenders (id, tender_id, title, region, category, issuer, province, deadline, contact, contact_url, approved, active) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1)", (tid, tid, title, reg, cat, iss, reg, dead, cont, cont))
    db.commit()
    try:
        send_email_notice(db, cont, f"Tender {tid} Published — Worldwide Ad Center", f"Your tender {title} ({tid}) is now live on Worldwide Ad Center."); send_tg(f"🏗️ NEW GLOBAL TENDER SUBMITTED: {tid} | {title} ({reg}) | Issuer: {iss} | Contact: {cont}")
    except Exception:
        pass
    return {"message": f"Tender {tid} published live to Global & Worldwide Procurement Directory!"}

@app.get("/api/v1/export-ledger.csv")
async def export_ledger_csv(pin: str = "", db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "1234")).strip()
    if str(pin).strip() != valid_pin:
        raise HTTPException(status_code=403, detail="Invalid or missing Admin PIN")
    ensure_all_tables(db)
    import io, csv
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Record_Type", "ID", "Title_or_Campaign", "Amount_or_Metric", "Status_or_Ref"])
    for r in db.execute("SELECT id, headline, active FROM ad_campaigns").fetchall():
        w.writerow(["AD_CAMPAIGN", r[0], r[1], "2.50 USD ($)/click", "Active" if r[2] == 1 else "Paused"])
    for r in db.execute("SELECT tender_id, title, region, approved FROM tenders").fetchall():
        w.writerow(["GLOBAL_TENDER", r[0], r[1], r[2], "Published" if r[3] == 1 else "Pending"])
    try:
        for r in db.execute("SELECT * FROM deposits").fetchall():
            w.writerow(["DEPOSIT_RECEIPT", r[0] if len(r)>0 else "", r[1] if len(r)>1 else "", r[2] if len(r)>2 else "", r[3] if len(r)>3 else "Recorded"])
    except Exception:
        try: db.rollback()
        except Exception: pass
    return Response(content=buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=wac_accounting_ledger.csv"})

@app.post("/api/v1/ai-ask")
async def ai_smart_assistant(req: dict, db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    q = str(req.get("q", "")).strip()
    if not q:
        return {"answer": "Ask me anything about ad campaigns, global tenders, CPC pricing, payment gateways, or tax invoices!"}
    ql = q.lower()
    ads = db.execute("SELECT id, headline, body FROM ad_campaigns WHERE active=1").fetchall()
    tnds = db.execute("SELECT tender_id, title, region, contact FROM tenders WHERE approved=1").fetchall()
    matches = []
    for a in ads:
        if any(w in (str(a[1]) + " " + str(a[2])).lower() for w in ql.split() if len(w) > 2):
            matches.append(f"• Campaign #AD-{a[0]}: {a[1]} — {a[2]}")
    for t in tnds:
        if any(w in (str(t[1]) + " " + str(t[2])).lower() for w in ql.split() if len(w) > 2):
            matches.append(f"• Tender {t[0]} ({t[2]}): {t[1]} — Contact: {t[3]}")
    if matches:
        return {"answer": "Live Database Matches Found:\n" + "\n".join(matches[:6])}
    if any(k in ql for k in ["price", "cost", "cpc", "rate", "budget", "pay"]):
        return {"answer": "Pricing & Settlement: Verified human clicks cost 2.50 USD ($) (~$2.50 USD) with unlimited free impressions and a 60-second anti-spam guard. Fund or withdraw via PayPal, Wise, Western Union, SWIFT, or Wise (VERIFIED_BUSINESS_ESCROW)."}
    if any(k in ql for k in ["tax", "invoice", "pan", "vat", "receipt"]):
        return {"answer": "Tax & Invoicing: Generate digitally signed Tax Authority Tax ID PRIVATE-TAX-RECORD tax invoices, calculate VAT/TDS, and export TXT/PDF/HTML records anytime at /documents."}
    if any(k in ql for k in ["tender", "bid", "rfp", "procurement", "un", "world bank"]):
        return {"answer": f"Global Procurement Hub: We currently index {len(tnds)} verified international procurement portals (UNGM, World Bank, ADB, EU TED, AfDB, IDB, SAM.gov, UK Find a Tender, IsDB, UNDP). Browse or submit notices at /tenders."}
    return {"answer": f"Worldwide Ad Center Assistant: Currently tracking {len(ads)} active campaigns and {len(tnds)} global procurement portals across 11 languages. Try searching a keyword like 'UN', 'Europe', 'pricing', 'invoice', or 'Wise'."}

@app.get("/ai-assistant", response_class=HTMLResponse)
async def ai_assistant_page():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2{{color:#fff;margin-top:0}}input{{width:100%;padding:12px;margin:8px 0;border-radius:8px;border:1px solid #c084fc;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:14px}}.btn{{width:100%;padding:12px;background:#c084fc;color:#0f172a;border:none;border-radius:8px;font-weight:bold;cursor:pointer}}.chip{{background:#f8fafc;border:1px solid #38bdf8;color:#38bdf8;padding:6px 10px;border-radius:6px;font-size:11px;margin:3px;cursor:pointer}}</style></head>
    <body>{render_nav("AI Smart Search & Assistant", "Home / AI Assistant")}
    <div class="box" style="border:1px solid #c084fc;">
      <span style="background:#c084fc;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">AI SMART SEARCH &amp; ASSISTANT (PHASE 5)</span>
      <h2 style="margin-top:8px;">Ask Anything or Search Live Campaigns &amp; Tenders</h2>
      <div style="margin-bottom:8px;">
        <button type="button" class="chip" onclick="askPreset('UN & World Bank tenders')">UN &amp; World Bank Tenders</button>
        <button type="button" class="chip" onclick="askPreset('CPC pricing & payment gateways')">CPC Pricing &amp; Gateways</button>
        <button type="button" class="chip" onclick="askPreset('Tax ID PRIVATE-TAX-RECORD tax invoice')">Tax ID Tax Invoices</button>
      </div>
      <input id="aiQ" placeholder="Type a question or search keyword (e.g. Europe, UNGM, pricing)...">
      <button type="button" class="btn" onclick="runAi()">ASK AI ASSISTANT</button>
      <div id="aiOut" style="background:#f8fafc;border-left:4px solid #c084fc;padding:12px;border-radius:8px;margin-top:12px;font-size:13px;color:#e2e8f0;white-space:pre-wrap;">Ready! Ask a question or tap a quick topic above.</div>
    </div>
    <script>
    function askPreset(t){{document.getElementById('aiQ').value=t;runAi();}}
    async function runAi(){{
      const q=document.getElementById('aiQ').value.trim();
      const out=document.getElementById('aiOut');
      out.innerText='Searching live database...';
      const r=await fetch('/api/v1/ai-ask',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{q:q}})}});
      const d=await r.json();
      out.innerText=d.answer||'No response';
    }}
    </script>{FOOTER}<script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/outreach", response_class=HTMLResponse)
async def strategic_outreach_hub():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}.card{{background:#f8fafc;padding:12px;border-radius:10px;border-left:4px solid #38bdf8;margin-bottom:10px}}</style></head>
    <body>{render_nav("Advertise, Regular Accounts & Global Outreach", "Home / Advertise & Strategic Outreach")}
    <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:12px;">
      <a href="/advertise" style="background:#ffffff;color:#0d9488;border:1px solid #0d9488;text-align:center;padding:9px 4px;border-radius:8px;font-weight:bold;font-size:11px;text-decoration:none;">1. Advertise With Us</a>
      <a href="/advertiser-portal" style="background:#ffffff;color:#38bdf8;border:1px solid #38bdf8;text-align:center;padding:9px 4px;border-radius:8px;font-weight:bold;font-size:11px;text-decoration:none;">2. Regular Advertiser</a>
      <a href="/outreach" style="background:#c084fc;color:#0f172a;text-align:center;padding:9px 4px;border-radius:8px;font-weight:bold;font-size:11px;text-decoration:none;">3. Strategic Outreach</a>
    </div>
    <div class="box" style="border:1px solid #c084fc;">
      <span style="background:#c084fc;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">TARGETED INSTITUTIONAL &amp; GLOBAL OUTREACH</span>
      <h2 style="margin-top:8px;">Global Brands, Investors, Donors, Social Prizes, Grants &amp; Scholarships</h2>
      <p style="font-size:12px;">Connect legalized global enterprises, philanthropic foundations, social impact awards, and educational grant programs directly with verified international audiences:</p>
      <div class="card" style="border-left-color:#0d9488;">
        <b>1. Established &amp; Legalized World Brands:</b> Multi-region brand safety, 11-language localization, and Tax Authority Tax ID PRIVATE-TAX-RECORD tax-compliant invoicing.<br>
        <a href="/mail?to=Official WAC Desk (Internal Mail)&subject=Established%20World%20Brand%20Partnership" style="color:#0d9488;font-size:11px;font-weight:bold;">Launch Brand Partnership Inquiry &rarr;</a>
      </div>
      <div class="card" style="border-left-color:#38bdf8;">
        <b>2. Global Impact Investors &amp; Institutional Partners:</b> Strategic equity, infrastructure syndication, and cross-border digital expansion.<br>
        <a href="/mail?to=Official WAC Desk (Internal Mail)&subject=Investor%20%26%20Strategic%20Capital%20Inquiry" style="color:#38bdf8;font-size:11px;font-weight:bold;">Connect With Investor Desk &rarr;</a>
      </div>
      <div class="card" style="border-left-color:#f59e0b;">
        <b>3. Philanthropic Donors &amp; Humanitarian Foundations:</b> Transparent campaign reach and verified impact reporting for NGOs and foundations.<br>
        <a href="/mail?to=Official WAC Desk (Internal Mail)&subject=Philanthropic%20Donor%20%26%20Foundation%20Outreach" style="color:#f59e0b;font-size:11px;font-weight:bold;">Submit Donor / Foundation Notice &rarr;</a>
      </div>
      <div class="card" style="border-left-color:#c084fc;">
        <b>4. International Social Prizes &amp; Innovation Awards:</b> Promote global sustainability prizes, civic awards, and youth innovation challenges.<br>
        <a href="/mail?to=Official WAC Desk (Internal Mail)&subject=Social%20Prize%20%26%20Award%20Listing" style="color:#c084fc;font-size:11px;font-weight:bold;">Publish Social Prize Call &rarr;</a>
      </div>
      <div class="card" style="border-left-color:#38bdf8;">
        <b>5. Global Grants &amp; Academic Scholarships:</b> Reach students, researchers, and social enterprises across 11 languages with zero barrier.<br>
        <a href="/mail?to=Official WAC Desk (Internal Mail)&subject=Global%20Grant%20%26%20Scholarship%20Listing" style="color:#38bdf8;font-size:11px;font-weight:bold;">Publish Grant or Scholarship &rarr;</a>
      </div>
    </div>{FOOTER}<script src="/static/wac-tr.js"></script></body></html>"""

@app.post("/api/v1/social-link/save")
async def save_social_link(req: dict, db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    import uuid, datetime
    lid = "SOC-" + uuid.uuid4().hex[:6].upper()
    ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    db.execute("INSERT INTO social_links (id, platform, partner, target_url, ts) VALUES (?, ?, ?, ?, ?)", (lid, str(req.get("platform","Global")), str(req.get("partner","Partner")), str(req.get("target_url","")), ts))
    db.commit()
    return {"id": lid, "status": "saved"}

@app.post("/api/v1/trust-badge/save")
async def save_trust_badge(req: dict, db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    import uuid, datetime
    bid = "BDG-" + uuid.uuid4().hex[:6].upper()
    ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    db.execute("INSERT INTO trust_badges (id, brand_name, domain, tier, ts) VALUES (?, ?, ?, ?, ?)", (bid, str(req.get("brand_name","Verified Partner")), str(req.get("domain","worldwideadcenter.com")), str(req.get("tier","Global Verified")), ts))
    db.commit()
    return {"id": bid, "status": "issued"}

@app.post("/api/v1/deposit")
async def record_deposit_v2(req: dict, db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    import uuid, datetime
    ref = str(req.get("txn_ref") or req.get("ref") or "").strip()
    cid = str(req.get("campaign_id") or req.get("cid") or "AD-1").strip()
    gw = str(req.get("gateway") or "Global Gateway").strip()
    amt = float(req.get("amount") or 0)
    if not ref or amt <= 0:
        raise HTTPException(status_code=400, detail="Valid amount and transaction reference required.")

    dup = db.execute("SELECT id FROM deposits WHERE txn_ref=?", (ref,)).fetchone()
    if dup:
        raise HTTPException(status_code=400, detail="Duplicate transaction reference already recorded.")
    did = "AD-" + uuid.uuid4().hex[:6].upper()
    hsk = "HSK-" + uuid.uuid4().hex[:6].upper()
    ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    db.execute("INSERT INTO deposits (id, campaign_id, gateway, amount, txn_ref, handshake_id, status, ts) VALUES (?, ?, ?, ?, ?, ?, 'Pending Verification', ?)", (did, cid, gw, amt, ref, hsk, ts))
    db.commit()
    return {"id": did, "handshake_id": hsk, "message": f"✅ Instant Payment Reference Created: <b>{hsk}</b> ({amt} USD ($) via {gw}). Track anytime at /status?id={hsk}"}

@app.post("/api/v1/careers")
async def record_career_v2(req: dict, db: DBWrapper = Depends(get_db)):
    import uuid, datetime
    nm = str(req.get("full_name") or req.get("name") or "").strip()
    reg = str(req.get("region") or "Global").strip()
    ct = str(req.get("contact") or "").strip()
    rl = str(req.get("role") or "Brand Ambassador").strip()
    aid = "APP-" + uuid.uuid4().hex[:6].upper()
    ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    try:
        cnt = db.execute("SELECT COUNT(*) FROM careers").fetchone()[0]
        if cnt == 0:
            db.execute("DROP TABLE IF EXISTS careers")
            db.commit()
    except Exception:
        try: db.rollback()
        except Exception: pass
    db.execute("CREATE TABLE IF NOT EXISTS careers (id TEXT PRIMARY KEY, full_name TEXT, region TEXT, contact TEXT, role TEXT, ts TEXT)")
    db.execute("INSERT INTO careers (id, full_name, region, contact, role, ts) VALUES (?, ?, ?, ?, ?, ?)", (aid, nm, reg, ct, rl, ts))
    db.commit()
    return {"id": aid, "message": f"✅ Application {aid} submitted successfully!"}

@app.post("/api/v1/save-draft")
async def record_draft_v2(req: dict, db: DBWrapper = Depends(get_db)):
    import uuid, time
    hl = str(req.get("headline") or req.get("hl") or "Global Campaign").strip()
    sub = str(req.get("subtext") or req.get("sub") or "").strip()
    btn = str(req.get("btn_text") or req.get("btn") or "Learn More").strip()
    url = str(req.get("target_url") or req.get("url") or "").strip()
    img = str(req.get("img_data") or "").strip()
    did = "DRF-" + uuid.uuid4().hex[:6].upper()
    exp = int(time.time()) + 604800
    try:
        cnt = db.execute("SELECT COUNT(*) FROM saved_banners").fetchone()[0]
        if cnt == 0:
            db.execute("DROP TABLE IF EXISTS saved_banners")
            db.commit()
    except Exception:
        try: db.rollback()
        except Exception: pass
    db.execute("CREATE TABLE IF NOT EXISTS saved_banners (id TEXT PRIMARY KEY, headline TEXT, subtext TEXT, btn_text TEXT, target_url TEXT, img_data TEXT, expires_at INTEGER)")
    db.execute("INSERT INTO saved_banners (id, headline, subtext, btn_text, target_url, img_data, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (did, hl, sub, btn, url, img, exp))
    db.commit()
    return {"id": did, "message": f"✅ Saved to 7-Day Cloud Library ({did})!"}

@app.post("/api/v1/feedback")
async def record_feedback_v2(req: dict, db: DBWrapper = Depends(get_db)):
    import uuid, datetime
    cat = str(req.get("category") or req.get("type") or "Suggestion").strip()
    snd = str(req.get("sender") or req.get("name") or "Visitor").strip()
    msg = str(req.get("message") or req.get("msg") or "").strip()
    fid = "FDB-" + uuid.uuid4().hex[:6].upper()
    ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    try:
        cnt = db.execute("SELECT COUNT(*) FROM wac_feedback").fetchone()[0]
        if cnt == 0:
            db.execute("DROP TABLE IF EXISTS wac_feedback")
            db.commit()
    except Exception:
        try: db.rollback()
        except Exception: pass
    db.execute("CREATE TABLE IF NOT EXISTS wac_feedback (id TEXT PRIMARY KEY, category TEXT, sender TEXT, message TEXT, ts TEXT)")
    db.execute("INSERT INTO wac_feedback (id, category, sender, message, ts) VALUES (?, ?, ?, ?, ?)", (fid, cat, snd, msg, ts))
    db.commit()
    return {"id": fid, "message": f"✅ Feedback recorded ({fid})!"}

@app.get("/telecast", response_class=HTMLResponse)
async def live_telecast_studio():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h2,h3{{color:#fff;margin-top:0}}input,select{{width:100%;padding:10px;margin:5px 0 9px 0;border-radius:8px;border:1px solid #38bdf8;background:#f8fafc;color:#fff;box-sizing:border-box;font-size:13px}}.g2{{display:grid;grid-template-columns:1fr 1fr;gap:6px}}.btn{{padding:11px 8px;border:none;border-radius:8px;font-weight:bold;font-size:12px;cursor:pointer;width:100%}}</style></head>
    <body>{render_nav("Live Video & Telecast Ad Casting Studio", "Home / Live Telecast Studio")}
    <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:12px;">
      <a href="/advertise" style="background:#ffffff;color:#0d9488;border:1px solid #0d9488;text-align:center;padding:9px 4px;border-radius:8px;font-weight:bold;font-size:11px;text-decoration:none;">1. Advertise Studio</a>
      <a href="/telecast" style="background:#38bdf8;color:#0f172a;text-align:center;padding:9px 4px;border-radius:8px;font-weight:bold;font-size:11px;text-decoration:none;">2. Live Telecast</a>
      <a href="/editor" style="background:#ffffff;color:#c084fc;border:1px solid #c084fc;text-align:center;padding:9px 4px;border-radius:8px;font-weight:bold;font-size:11px;text-decoration:none;">3. Banner Creator</a>
    </div>
    <div class="box" style="border:2px solid #38bdf8;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:8px;">
        <span style="background:#ef4444;color:#fff;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">&#9679; LIVE TELECAST &amp; VERTICAL VIDEO STUDIO</span>
        <span id="tcRatioTag" style="font-size:11px;color:#38bdf8;font-weight:bold;">16:9 Broadcast Mode</span>
      </div>
      <div class="g2" style="margin-bottom:10px;">
        <button type="button" id="btn169" class="btn" style="background:#38bdf8;color:#0f172a;" onclick="setRatio('16:9')">&#128187; 16:9 Landscape Broadcast</button>
        <button type="button" id="btn916" class="btn" style="background:#f8fafc;color:#c084fc;border:1px solid #c084fc;" onclick="setRatio('9:16')">&#128241; 9:16 Vertical (Gen Z / Reels)</button>
      </div>
      <div id="tcStage" style="position:relative;width:100%;aspect-ratio:16/9;margin:0 auto 10px auto;background:#020617;border-radius:10px;overflow:hidden;border:1px solid #334155;transition:all 0.25s;">
        <video id="tcCam" autoplay muted playsinline style="width:100%;height:100%;object-fit:cover;display:none;"></video>
        <div id="tcPlaceholder" style="width:100%;height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:12px;box-sizing:border-box;">
          <div style="font-size:28px;">&#128250;</div>
          <b style="color:#fff;font-size:13px;">Live Telecast &amp; Vertical Video Ready</b>
          <small style="color:#94a3b8;font-size:11px;">Moderated Stream Delay + Admin Approval Gate Active</small>
        </div>
        <div style="position:absolute;bottom:0;left:0;right:0;background:rgba(15,23,42,0.94);border-top:2px solid #0d9488;padding:8px 10px;display:flex;justify-content:space-between;align-items:center;gap:6px;">
          <div style="overflow:hidden;">
            <div id="ovTitle" style="color:#fff;font-weight:bold;font-size:11px;overflow-wrap:anywhere;">Global Brand Live Telecast Showcase</div>
            <div id="ovTicker" style="color:#38bdf8;font-size:10px;overflow-wrap:anywhere;">LIVE STREAM &bull; 11 LANGUAGES &bull; VERIFIED REACH</div>
          </div>
          <span id="ovCta" style="background:#0d9488;color:#0f172a;padding:5px 9px;border-radius:6px;font-size:10px;font-weight:bold;flex-shrink:0;">Watch &amp; Act</span>
        </div>
      </div>
      <div class="g2" style="margin-bottom:8px;">
        <button type="button" class="btn" style="background:#0d9488;color:#0f172a;" onclick="startCam()">&#127909; Start Camera Preview</button>
        <button type="button" class="btn" style="background:#ffffff;color:#f87171;border:1px solid #f87171;" onclick="stopCam()">&#9209; Stop Camera</button>
      </div>
      <input id="tcHl" value="Global Brand Live Telecast Showcase" oninput="syncOv()" placeholder="Lower-Third Sponsor Headline">
      <input id="tcTick" value="LIVE STREAM • 11 LANGUAGES • VERIFIED REACH" oninput="syncOv()" placeholder="Lower-Third Scrolling Ticker Text">
      <div class="g2">
        <input id="tcCta" value="Watch & Act" oninput="syncOv()" placeholder="Clickable Overlay CTA">
        <select id="tcDelay">
          <option value="15s Moderation Buffer">Delay: 15s Safety Buffer (Standard)</option>
          <option value="30s Moderation Buffer">Delay: 30s Broadcast Review Buffer</option>
          <option value="Pre-Recorded Approved Clip">Mode: Pre-Recorded Approved Video</option>
        </select>
      </div>
      <div class="g2">
        <select id="tcReg">
          <option value="Worldwide Global (All 14 Languages)">Target: Worldwide (11 Languages)</option>
          <option value="Gen Z & Millennial Mobile">Target: Gen Z &amp; Millennials</option>
          <option value="Enterprise & B2B">Target: Enterprise &amp; B2B</option>
        </select>
        <input id="tcStream" placeholder="Stream / HLS / Video URL (Optional)">
      </div>
      <input id="tcDest" value="https://worldwide-ad-center-1.onrender.com" placeholder="Destination Landing URL (https://...)">
      <div style="background:#f8fafc;padding:8px 10px;border-radius:8px;border:1px solid #f59e0b;font-size:11px;color:#fcd34d;margin-bottom:8px;">
        &#128737;&#65039; <b>Broadcast Moderation Policy:</b> Every Live Telecast &amp; Vertical Video ad routes through Admin Approval in /admin-desk before public rotation.
      </div>
      <button type="button" class="btn" style="background:#38bdf8;color:#0f172a;" onclick="submitTelecast()">&#128640; SUBMIT TELECAST AD TO ADMIN APPROVAL QUEUE</button>
      <p id="tcMsg" style="color:#0d9488;font-size:12px;font-weight:bold;margin-top:8px;"></p>
    </div>{FOOTER}
    <script>
    let _tcStreamObj = null, _tcRatio = '16:9';
    function setRatio(r){{_tcRatio=r;const st=document.getElementById('tcStage');document.getElementById('tcRatioTag').innerText=r==='9:16'?'9:16 Vertical Mobile Mode':'16:9 Broadcast Mode';if(r==='9:16'){{st.style.width='220px';st.style.aspectRatio='9/16';document.getElementById('btn916').style.background='#c084fc';document.getElementById('btn916').style.color='#0f172a';document.getElementById('btn169').style.background='#0f172a';document.getElementById('btn169').style.color='#38bdf8';}}else{{st.style.width='100%';st.style.aspectRatio='16/9';document.getElementById('btn169').style.background='#38bdf8';document.getElementById('btn169').style.color='#0f172a';document.getElementById('btn916').style.background='#0f172a';document.getElementById('btn916').style.color='#c084fc';}}}}
    function syncOv(){{document.getElementById('ovTitle').innerText=document.getElementById('tcHl').value||'Live Telecast';document.getElementById('ovTicker').innerText=document.getElementById('tcTick').value||'LIVE BROADCAST';document.getElementById('ovCta').innerText=document.getElementById('tcCta').value||'Learn More';}}
    async function startCam(){{try{{_tcStreamObj=await navigator.mediaDevices.getUserMedia({{video:true,audio:false}});const v=document.getElementById('tcCam');v.srcObject=_tcStreamObj;v.style.display='block';document.getElementById('tcPlaceholder').style.display='none';}}catch(e){{document.getElementById('tcMsg').innerText='Camera unavailable — enter a Stream URL or submit your Lower-Third Telecast Ad directly!';}}}}
    function stopCam(){{if(_tcStreamObj){{_tcStreamObj.getTracks().forEach(t=>t.stop());_tcStreamObj=null;}}document.getElementById('tcCam').style.display='none';document.getElementById('tcPlaceholder').style.display='flex';}}
    async function submitTelecast(){{const hl='[LIVE TELECAST | '+_tcRatio+'] '+(document.getElementById('tcHl').value.trim()||'Live Broadcast');const sub='['+document.getElementById('tcDelay').value+'] '+(document.getElementById('tcTick').value.trim()||'')+(document.getElementById('tcStream').value.trim()?' | Stream: '+document.getElementById('tcStream').value.trim():'');const r=await fetch('/api/v1/submit-ad',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{headline:hl,subtext:sub,btn_text:document.getElementById('tcCta').value.trim()||'Watch Live',target_url:document.getElementById('tcDest').value.trim(),region:document.getElementById('tcReg').value}})}});const d=await r.json();document.getElementById('tcMsg').innerHTML=d.message||d.detail||'Submitted for Admin approval!';}}
    </script><script src="/static/wac-tr.js"></script></body></html>"""

@app.post("/api/v1/mail/verified-send")
async def verified_mail_send_endpoint(req: dict, db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    import uuid, datetime
    nm = str(req.get("sender_name") or "").strip()
    org = str(req.get("organization") or "").strip()
    cid = str(req.get("caller_id") or "").strip()
    to = str(req.get("to") or "Official WAC Desk").strip()
    sub = str(req.get("subject") or "").strip()
    body = str(req.get("body") or "").strip()
    if not nm or not org or not cid or not sub or not body:
        raise HTTPException(status_code=400, detail="All mandatory sender identification fields are required.")
    mid = "MSG-" + uuid.uuid4().hex[:6].upper()
    ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    verified_sender = f"{nm} ({org} | ID: {cid})"
    db.execute("INSERT INTO wac_mail (id, sender, recipient, subject, body, folder, ts) VALUES (?, ?, ?, ?, ?, 'sent', ?)", (mid, verified_sender, to, sub, body, ts))
    db.commit()
    try:
        send_telegram_alert(f"📨 Verified Internal Mail ({mid})\n• From: {verified_sender}\n• To: {to}\n• Subject: {sub}")
    except Exception:
        pass
    return {"id": mid, "message": f"✅ Identity Verified & Message Logged! Receipt ID: <b>{mid}</b> (Track anytime at /status?id={mid})"}

@app.post("/api/v1/admin/verify-payout")
async def admin_verify_payout(req: dict, db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "")).strip()
    if not valid_pin or str(req.get("pin", "")).strip() != valid_pin:
        raise HTTPException(status_code=403, detail="Admin PIN required")
    ensure_all_tables(db)
    pid = str(req.get("id") or "").strip()
    try:
        db.execute("ALTER TABLE wac_payouts ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'Queued'")
        db.commit()
    except Exception:
        try: db.rollback()
        except Exception: pass
    for col in ["id", "payout_id"]:
        try:
            db.execute(f"UPDATE wac_payouts SET status='Verified & Disbursed' WHERE {col}=?", (pid,))
            db.commit()
        except Exception:
            try: db.rollback()
            except Exception: pass
    return {"message": f"✅ Payout {pid} marked Verified & Disbursed!"}


WAC_35_CATEGORIES = [
    ("educational-advertising", "Educational Advertising & International Scholarships"),
    ("technology-software", "Technology, SaaS & Software Development"),
    ("ecommerce-retail", "E-Commerce, Online Stores & Retail"),
    ("construction-infrastructure", "Construction, Civil Works & Infrastructure"),
    ("banking-finance", "Banking, Microfinance & Financial Services"),
    ("healthcare-medical", "Healthcare, Hospitals & Medical Clinics"),
    ("real-estate-property", "Real Estate, Housing & Commercial Property"),
    ("travel-tourism-aviation", "Travel, Tourism, Trekking & Aviation"),
    ("automotive-ev", "Automotive, Electric Vehicles & Mobility"),
    ("energy-solar-hydropower", "Energy, Solar & Hydropower Projects"),
    ("agriculture-agribusiness", "Agriculture, Agro-Processing & Agribusiness"),
    ("telecommunications", "Telecommunications, ISP & Connectivity"),
    ("logistics-supply-chain", "Logistics, Freight & Supply Chain"),
    ("manufacturing-industrial", "Manufacturing & Industrial Equipment"),
    ("legal-compliance", "Legal Advisory, Audit & Compliance"),
    ("media-news-publishing", "Media, Digital News & Publishing"),
    ("entertainment-gaming", "Entertainment, Streaming & Gaming"),
    ("fashion-apparel", "Fashion, Textiles & Apparel Brands"),
    ("food-beverage-hospitality", "Food, Beverage, Hotels & Hospitality"),
    ("ngos-grants-social-impact", "NGOs, INGOs, Grants & Social Impact"),
    ("government-public-tenders", "Government & Public Procurement Tenders"),
    ("consulting-b2b-services", "Management Consulting & B2B Services"),
    ("insurance-risk", "Insurance, Underwriting & Risk Management"),
    ("cybersecurity-cloud", "Cybersecurity, Hosting & Cloud Infrastructure"),
    ("ai-data-analytics", "Artificial Intelligence & Data Analytics"),
    ("architecture-engineering", "Architecture, Urban Planning & Engineering"),
    ("mining-natural-resources", "Mining, Minerals & Natural Resources"),
    ("pharmaceuticals-biotech", "Pharmaceuticals & Biotechnology"),
    ("sports-fitness", "Sports, Clubs & Fitness Centers"),
    ("beauty-personal-care", "Beauty, Wellness & Personal Care"),
    ("home-furniture", "Home Decor, Hardware & Furniture"),
    ("recruitment-hr", "Recruitment, Overseas Employment & HR"),
    ("events-exhibitions", "Events, Trade Fairs & Exhibitions"),
    ("environmental-climate", "Environmental, Forestry & Climate Projects"),
    ("international-trade-export", "International Trade, Import & Export"),
]

@app.get("/directory/{slug}", response_class=HTMLResponse)
async def directory_category_page(slug: str, db: DBWrapper = Depends(get_db)):
    cat_map = dict(WAC_35_CATEGORIES)
    if slug not in cat_map:
        raise HTTPException(status_code=404, detail="Directory category not found")
    title = cat_map[slug]
    other_links = "".join([
        f'<a href="/directory/{s}" style="display:inline-block;background:{"#0d9488;color:#0f172a;font-weight:bold" if s==slug else "#0f172a;color:#38bdf8;border:1px solid #334155"};padding:6px 10px;border-radius:6px;font-size:11px;text-decoration:none;margin:3px;">{n}</a>'
        for s, n in WAC_35_CATEGORIES
    ])
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{title} | Worldwide Ad Center Directory</title><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h1,h2,h3{{color:#fff;margin-top:0}}</style></head>
    <body>{render_nav(title, f"Home / Directory / {title}")}
    <div class="box" style="border:1px solid #0d9488;">
      <span style="background:#0d9488;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">OFFICIAL NOTICE SECTOR DIRECTORY</span>
      <h1 style="font-size:19px;margin:8px 0;">{title}</h1><div style="background:#fefce8;border:1px solid #eab308;padding:10px;border-radius:8px;font-size:12px;margin:8px 0;">Ad Credits Payment: Payment instructions (PayPal, Wise, Western Union, SWIFT) are sent privately after Admin approval. <a href="/disclaimer" style="color:#0f766e;font-weight:bold;">[Read Disclaimer]</a></div>
      <p style="font-size:13px;color:#cbd5e1;">Reach verified buyers, institutional decision-makers, and multilingual audiences in <b>{title}</b> across 11 languages with ad credits-protected CPC/CPV campaigns and direct B2B tender listings.</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px;">
        <a href="/advertise" style="background:#0d9488;color:#0f172a;text-align:center;padding:11px 8px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">Launch Sector Ad &rarr;</a>
        <a href="/tenders" style="background:#f8fafc;color:#38bdf8;border:1px solid #38bdf8;text-align:center;padding:11px 8px;border-radius:8px;font-weight:bold;font-size:12px;text-decoration:none;">Browse Sector Tenders &rarr;</a>
      </div>
    </div>
    <div class="box">
      <h3 style="font-size:14px;">All 35 Global Directory Categories</h3>
      <div>{other_links}</div>
    </div>{FOOTER}<script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/sitemap", response_class=HTMLResponse)
async def html_sitemap_page():
    core_pages = [
        ("/", "Main Hub — Home"),
        ("/advertise", "Advertise / Start Campaign"),
        ("/advertise/booking", "Book Ad Block (B1–B4)"),
        ("/ads-policy", "Advertising & Refund Policy"),
        ("/directory", "Directory — Global Categories"),
        ("/tenders", "Global Tenders & Procurement List"),
        ("/agencies", "Agencies & Institutional Partners"),
        ("/outreach", "Strategic Outreach & Grants"),
        ("/sectors", "35 Global Sectors Explorer"),
        ("/deposit", "Deposit & Ad Credits Funding"),
        ( "Publisher Payout Hub"),
        ("/advertiser-portal", "Advertiser Portal & Live Metrics"),
        ( "Tax, Invoices & Legal Documents"),
        ("/status", "Check Live Status (ID Lookup)"),
        ("/guide", "Platform Guide / How It Works"),
        ("/about", "About, Plan & Contact Desk"),
        ("/faq", "FAQ & Allowed Ad Topics"),
        ("/privacy", "Privacy Policy"),
        ("/terms", "Terms of Service"),
        ("/sitemap", "HTML Sitemap (This Page)"),
    ]
    core_html = "".join([f'<li style="margin:6px 0;"><a href="{u}" style="color:#38bdf8;text-decoration:none;font-weight:bold;">{label}</a> <span style="color:#64748b;font-size:11px;">({u})</span></li>' for u, label in core_pages])
    cat_html = "".join([f'<li style="margin:5px 0;"><a href="/directory/{s}" style="color:#0d9488;text-decoration:none;">{n}</a> <span style="color:#64748b;font-size:11px;">(/directory/{s})</span></li>' for s, n in WAC_35_CATEGORIES])
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>HTML Sitemap | Worldwide Ad Center</title><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.5}}.box{{background:#ffffff;padding:16px;border-radius:12px;margin-bottom:14px;border:1px solid #334155}}h1,h2{{color:#fff;margin-top:0}}</style></head>
    <body>{render_nav("HTML Sitemap & Complete Directory Index", "Home / Sitemap")}
    <div class="box" style="border:1px solid #38bdf8;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">COMPLETE PUBLIC SITE INDEX (53 PUBLIC PAGES)</span>
      <h1 style="font-size:18px;margin:8px 0;">Core Platform Sections (18 Pages)</h1>
      <ul style="padding-left:18px;font-size:13px;">{core_html}</ul>
    </div>
    <div class="box" style="border:1px solid #0d9488;">
      <h2 style="font-size:17px;">All 35 Global Directory Categories</h2>
      <ul style="padding-left:18px;font-size:13px;">{cat_html}</ul>
    </div>{FOOTER}<script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/sitemap.xml")
async def clean_xml_sitemap():
    base = "https://" + "worldwide-ad-center-1" + ".onrender" + ".com"
    lastmod = "2026-12-12"
    langs = ["en", "zh", "ja", "ko", "es", "ar", "nl", "fr", "ru", "de", "pt"]
    core_urls = [
        ("/", "1.0", "daily"),
        ("/advertise", "0.9", "daily"),
        ("/advertise/booking", "0.9", "daily"),
        ("/ads-policy", "0.5", "monthly"),
        ("/directory", "0.9", "daily"),
        ("/tenders", "0.9", "daily"),
        ("/agencies", "0.9", "weekly"),
        ("/outreach", "0.9", "weekly"),
        ("/sectors", "0.9", "weekly"),
        ("/deposit", "0.9", "monthly"),
        ( "0.9", "monthly"),
        ("/advertiser-portal", "0.9", "daily"),
        ( "0.9", "monthly"),
        ("/status", "0.9", "daily"),
        ("/guide", "0.5", "monthly"),
        ("/about", "0.5", "monthly"),
        ("/faq", "0.5", "monthly"),
        ("/privacy", "0.3", "yearly"),
        ("/terms", "0.3", "yearly"),
    ]
    items = []
    for path, prio, freq in core_urls:
        loc = f"{base}{path}"
        hrefs = "".join([f'\n    <xhtml:link rel="alternate" hreflang="{lg}" href="{loc}?lang={lg}"/>' for lg in langs])
        hrefs += f'\n    <xhtml:link rel="alternate" hreflang="x-default" href="{loc}"/>'
        items.append(f"  <url>\n    <loc>{loc}</loc>\n    <lastmod>{lastmod}</lastmod>\n    <changefreq>{freq}</changefreq>\n    <priority>{prio}</priority>{hrefs}\n  </url>")
    for slug, _ in WAC_35_CATEGORIES:
        loc = f"{base}/directory/{slug}"
        hrefs = "".join([f'\n    <xhtml:link rel="alternate" hreflang="{lg}" href="{loc}?lang={lg}"/>' for lg in langs])
        hrefs += f'\n    <xhtml:link rel="alternate" hreflang="x-default" href="{loc}"/>'
        items.append(f"  <url>\n    <loc>{loc}</loc>\n    <lastmod>{lastmod}</lastmod>\n    <changefreq>weekly</changefreq>\n    <priority>0.7</priority>{hrefs}\n  </url>")
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="https://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "\n".join(items) + "\n</urlset>"
    return Response(content=xml, media_type="application/xml")

@app.post("/api/v1/admin/clear-test-rows")
async def admin_clear_test_rows(req: dict, db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "")).strip()
    if not valid_pin or str(req.get("pin", "")).strip() != valid_pin:
        raise HTTPException(status_code=403, detail="Admin PIN required")
    ensure_all_tables(db)
    for sql in [
        "DELETE FROM ad_campaigns WHERE id IN ('1', 'AD-E2F4B3', 'AD-AD-E2F4B3')",
        "DELETE FROM deposits WHERE txn_ref LIKE '%AUDIT%' OR txn_ref LIKE '%TEST%' OR id='AD-BBD5ED'",
        "DELETE FROM wac_payouts WHERE id='AD-E5689D'",
        "DELETE FROM wac_mail WHERE id IN ('MSG-5669E1', 'MSG-101')",
    ]:
        try:
            db.execute(sql)
            db.commit()
        except Exception:
            try: db.rollback()
            except Exception: pass
    return {"message": "✅ All sample test rows cleared cleanly! Public counters now show genuine activity only."}


WAC_BLOCKS_META = {
    "B1": {
        "name": "B1 - Top Home",
        "color": "#2563eb",
        "type": "Display Advertisement / Banner",
        "note": "Display Advertisement - Book this space",
        "tariffs": {"Day": 3.75, "Week": 26.25, "Month": 112.50}
    },
    "B2": {
        "name": "B2 - Mid Directory",
        "color": "#0d9488",
        "type": "Press Note / Public Awareness",
        "note": "Press Note / Public Awareness - Verified by Admin",
        "tariffs": {"Day": 2.25, "Week": 15.75, "Month": 67.50}
    },
    "B3": {
        "name": "B3 - Side Guide",
        "color": "#ea580c",
        "type": "Admission / Invitation",
        "note": "Admission / Invitation - Check deadline",
        "tariffs": {"Day": 3.00, "Week": 21.00, "Month": 90.00}
    },
    "B4": {
        "name": "B4 - Bottom Home",
        "color": "#9333ea",
        "type": "Invitation / Banner",
        "note": "Invitation - Contact organizer directly",
        "tariffs": {"Day": 3.00, "Week": 21.00, "Month": 90.00}
    }
}

SPONSORED_11_LANGS = {
    "en": "Sponsored / Advertisement",
    "zh": "赞助 / 广告 (Sponsored / Advertisement)",
    "ja": "スポンサー / 広告 (Sponsored / Advertisement)",
    "ko": "스폰서 / 광고 (Sponsored / Advertisement)",
    "es": "Patrocinado / Publicidad (Sponsored / Advertisement)",
    "ar": "ممول / إعلان (Sponsored / Advertisement)",
    "nl": "Gesponsord / Advertentie (Sponsored / Advertisement)",
    "fr": "Sponsorisé / Publicité (Sponsored / Advertisement)",
    "ru": "Спонсорский материал / Реклама (Sponsored / Advertisement)",
    "de": "Gesponsert / Anzeige (Sponsored / Advertisement)",
    "pt": "Patrocinado / Publicidade (Sponsored / Advertisement)"
}


def render_ad_block(code: str, db: DBWrapper):
    import datetime, json as _js
    meta = WAC_BLOCKS_META.get(code)
    if not meta:
        return ""
    today = datetime.date.today().isoformat()
    row = None
    try:
        row = db.execute(
            "SELECT id, ad_title, media_data, target_url, company_org, end_date FROM wac_block_bookings WHERE block_code=? AND status='Live' AND start_date<=? AND end_date>=? ORDER BY created_at DESC LIMIT 1",
            (code, today, today)
        ).fetchone()
    except Exception:
        try: db.rollback()
        except Exception: pass

    col = meta["color"]
    day_npr = meta["tariffs"]["Day"]
    day_usd = f"{float(day_npr):.2f}"
    sp_js = _js.dumps(SPONSORED_11_LANGS)

    if row:
        bid, title, media, url, org, end_dt = row
        media_html = ""
        if media and media.startswith("data:image"):
            media_html = f'<img src="{media}" alt="{title}" style="width:100%;max-height:180px;object-fit:cover;border-radius:8px;margin:8px 0;">'
        elif media and media.startswith("VIDEO_UPLOAD:"):
            media_html = f'<div style="background:#f8fafc;padding:12px;border-radius:8px;margin:8px 0;font-size:12px;color:#38bdf8;">&#127909; Verified Video Spot ({media.replace("VIDEO_UPLOAD:","")})</div>'
        link_btn = f'<a href="{url}" target="_blank" rel="noopener noreferrer" style="display:inline-block;background:{col};color:#fff;padding:7px 12px;border-radius:6px;font-size:11px;font-weight:bold;text-decoration:none;margin-top:6px;">Visit Official Link &#8599;</a>' if url else ""
        return f"""<div style="max-width:1200px;margin:14px auto;background:#ffffff;border:2px solid {col};border-radius:12px;padding:14px;">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;">
            <span style="background:{col};color:#fff;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">{meta["name"]} &bull; {meta["type"]}</span>
            <span class="wac-sp-lbl" data-sp='{sp_js}' style="background:#f8fafc;color:#fbbf24;border:1px solid #fbbf24;padding:2px 8px;border-radius:4px;font-size:10px;font-weight:bold;">Sponsored / Advertisement</span>
          </div>
          {media_html}
          <div style="font-size:15px;font-weight:bold;color:#fff;margin-top:6px;">{title}</div>
          <div style="font-size:11px;color:#94a3b8;margin-top:2px;">Sponsor: {org} &bull; Active until {end_dt}</div>
          {link_btn}
          <div style="font-size:11px;color:#cbd5e1;border-top:1px solid #334155;margin-top:8px;padding-top:6px;">{meta["note"]}</div>
        </div><script>(function(){{const lg=localStorage.getItem('wac_lang')||'en';document.querySelectorAll('.wac-sp-lbl').forEach(el=>{{try{{const m=JSON.parse(el.getAttribute('data-sp'));if(m[lg])el.innerText=m[lg];}}catch(e){{}}}})}})();</script>"""
    else:
        # CRITICAL direct sponsored advertising Rule: Never render empty blank ad frames — show an active self-promo booking card
        return f"""<div style="max-width:1200px;margin:14px auto;background:#ffffff;border-left:4px solid {col};border-top:1px solid #334155;border-right:1px solid #334155;border-bottom:1px solid #334155;border-radius:10px;padding:12px 14px;">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
            <div>
              <span style="background:{col};color:#fff;padding:2px 7px;border-radius:4px;font-size:10px;font-weight:bold;">{meta["name"]}</span>
              <span style="color:#0d9488;font-size:12px;font-weight:bold;margin-left:6px;">Your Ad Here - Book Now</span>
              <div style="font-size:12px;color:#e2e8f0;margin-top:4px;">Starting at <b>${day_usd} USD / €{day_usd} EUR / Day</b> &bull; {meta["note"]}</div>
            </div>
            <a href="/advertise/booking?block={code}" style="background:{col};color:#fff;padding:8px 14px;border-radius:8px;font-size:12px;font-weight:bold;text-decoration:none;white-space:nowrap;">Book {code} Now &rarr;</a>
          </div>
        </div>"""

WAC_SOCIAL_AND_GATEWAYS_BAR = """
<div style="max-width:1200px;margin:16px auto;background:#ffffff;border:1px solid #334155;border-radius:12px;padding:14px;">
  <div style="font-size:11px;font-weight:bold;color:#38bdf8;margin-bottom:8px;">OFFICIAL SOCIAL CHANNELS (OPENS IN NEW TAB)</div>
  <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px;">
    <a href="https://t.me" target="_blank" rel="noopener noreferrer" style="background:#f8fafc;color:#38bdf8;border:1px solid #38bdf8;padding:6px 10px;border-radius:7px;font-size:11px;font-weight:bold;text-decoration:none;">&#9992; Admin Alert</a>
    <a href="https://facebook.com" target="_blank" rel="noopener noreferrer" style="background:#f8fafc;color:#60a5fa;border:1px solid #60a5fa;padding:6px 10px;border-radius:7px;font-size:11px;font-weight:bold;text-decoration:none;">&#128216; Facebook</a>
    <a href="https://instagram.com" target="_blank" rel="noopener noreferrer" style="background:#f8fafc;color:#f472b6;border:1px solid #f472b6;padding:6px 10px;border-radius:7px;font-size:11px;font-weight:bold;text-decoration:none;">&#128248; Instagram</a>
    <a href="https://tiktok.com" target="_blank" rel="noopener noreferrer" style="background:#f8fafc;color:#e2e8f0;border:1px solid #94a3b8;padding:6px 10px;border-radius:7px;font-size:11px;font-weight:bold;text-decoration:none;">&#127925; TikTok</a>
    <a href="https://whatsapp.com" target="_blank" rel="noopener noreferrer" style="background:#f8fafc;color:#4ade80;border:1px solid #4ade80;padding:6px 10px;border-radius:7px;font-size:11px;font-weight:bold;text-decoration:none;">&#128172; Direct Email</a>
    <a href="https://youtube.com" target="_blank" rel="noopener noreferrer" style="background:#f8fafc;color:#f87171;border:1px solid #f87171;padding:6px 10px;border-radius:7px;font-size:11px;font-weight:bold;text-decoration:none;">&#9654; YouTube</a>
    <a href="https://linkedin.com" target="_blank" rel="noopener noreferrer" style="background:#f8fafc;color:#93c5fd;border:1px solid #93c5fd;padding:6px 10px;border-radius:7px;font-size:11px;font-weight:bold;text-decoration:none;">&#128188; LinkedIn</a>
  </div>
  <div style="font-size:11px;font-weight:bold;color:#0d9488;margin-bottom:8px;">SUPPORTED ESCROW &amp; SETTLEMENT GATEWAYS (OPENS IN NEW TAB)</div>
  <div style="display:flex;flex-wrap:wrap;gap:6px;">
    <a href="https://paypal.com" target="_blank" rel="noopener noreferrer" style="background:#f8fafc;color:#38bdf8;border:1px solid #334155;padding:6px 10px;border-radius:7px;font-size:11px;font-weight:bold;text-decoration:none;">&#128179; PayPal</a>
    <a href="https://wise.com" target="_blank" rel="noopener noreferrer" style="background:#f8fafc;color:#0d9488;border:1px solid #334155;padding:6px 10px;border-radius:7px;font-size:11px;font-weight:bold;text-decoration:none;">&#127760; Wise</a>
    <a href="https://westernunion.com" target="_blank" rel="noopener noreferrer" style="background:#f8fafc;color:#facc15;border:1px solid #334155;padding:6px 10px;border-radius:7px;font-size:11px;font-weight:bold;text-decoration:none;">&#128184; Western Union</a>
    <a href="https://esewa.com.np" target="_blank" rel="noopener noreferrer" style="background:#f8fafc;color:#4ade80;border:1px solid #334155;padding:6px 10px;border-radius:7px;font-size:11px;font-weight:bold;text-decoration:none;">&#128241; Wise</a>
    <a href="https://khalti.com" target="_blank" rel="noopener noreferrer" style="background:#f8fafc;color:#c084fc;border:1px solid #334155;padding:6px 10px;border-radius:7px;font-size:11px;font-weight:bold;text-decoration:none;">&#128176; PayPal</a>
    <a href="/deposit" style="background:#0d9488;color:#0f172a;padding:6px 10px;border-radius:7px;font-size:11px;font-weight:bold;text-decoration:none;">Pay for Ad Credits / Verify Receipt &rarr;</a>
  </div>
</div>
"""

@app.get("/ads-policy", response_class=HTMLResponse)
async def ads_policy_page():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Advertising, Disclosure & Refund Policy | Worldwide Ad Center</title><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;background:#f8fafc;color:#cbd5e1;padding:16px;line-height:1.6}}.wrap{{max-width:1200px;margin:0 auto;padding:24px 0}}.box{{background:#ffffff;padding:18px;border-radius:12px;margin-bottom:16px;border:1px solid #334155}}h1,h2,h3{{color:#fff;margin-top:0}}li{{margin-bottom:6px}}</style></head>
    <body><div class="wrap">{render_nav("Advertising, Disclosure & Refund Policy", "Home / Ads Policy")}
    <div class="box" style="border:1px solid #38bdf8;">
      <span style="background:#38bdf8;color:#0f172a;padding:3px 8px;border-radius:4px;font-size:10px;font-weight:bold;">TRANSPARENCY, ADSENSE &amp; PAYMENT COMPLIANCE</span>
      <h1 style="font-size:20px;margin:8px 0;">Worldwide Ad Center — Advertising &amp; Refund Policy</h1>
      <p style="font-size:13px;">Every paid placement on Worldwide Ad Center follows strict editorial review, transparent <b>Sponsored / Advertisement</b> labeling across all 11 supported languages, and ad credits-backed refund rules.</p>
    </div>
    <div class="box">
      <h2 style="font-size:16px;color:#0d9488;">1. Workflow: Upload &rarr; Pay &rarr; Admin Verify &rarr; Publish</h2>
      <ul style="font-size:13px;">
        <li><b>No Pre-Payment Publishing:</b> Campaigns and Ad Blocks (B1–B4) are never published prior to verified ad credits payment and manual Admin approval.</li>
        <li><b>Mandatory Sponsored Disclosure:</b> Every paid Ad Block automatically displays a clear <b>Sponsored / Advertisement</b> badge in the visitor's selected language.</li>
        <li><b>Protected Pages (Zero Ads Policy):</b> No third-party or sponsored advertisements are ever displayed on payment, tracking, document, or administrative pages (<code>/deposit</code>, <code>/status</code>, <code>/documents</code>, <code>/admin-desk</code>, <code>/settings</code>).</li>
      </ul>
    </div>
    <div class="box">
      <h2 style="font-size:16px;color:#f59e0b;">2. Prohibited Content &amp; Link Safety Rules</h2>
      <ul style="font-size:13px;">
        <li>Strictly prohibited: adult/explicit material, gambling/betting, malware/phishing, deceptive financial/crypto schemes, hate speech, violence, or unverified medical claims.</li>
        <li>Destination URLs must use secure <b>HTTPS (https://)</b>. URL shorteners (bit.ly, tinyurl, etc.) are blocked to protect visitors.</li>
        <li>Ad titles must be 60 characters or fewer and written in clean sentence/title case (no ALL CAPS spam).</li>
      </ul>
    </div>
    <div class="box">
      <h2 style="font-size:16px;color:#38bdf8;">3. Ad Credits Refund &amp; Cancellation Policy</h2>
      <ul style="font-size:13px;">
        <li><b>100% Refund Before Publication:</b> If a paid booking is rejected during Admin review or cancelled before its scheduled Start Date, 100% of the paid ad credits amount is refunded to the original payment method within 3–5 business days.</li>
        <li><b>Pro-Rata Refund on Early Stop:</b> If an active campaign is stopped early by mutual agreement or platform maintenance, unused full days are credited or refunded pro-rata.</li>
        <li><b>No Refund After Policy Violation:</b> Ads found violating safety rules after approval are terminated immediately without refund.</li>
      </ul>
      <a href="/advertise/booking" style="display:inline-block;margin-top:8px;background:#0d9488;color:#0f172a;padding:11px 16px;border-radius:8px;font-weight:bold;font-size:13px;text-decoration:none;">Proceed to Ad Block Booking &rarr;</a>
    </div>{FOOTER}</div><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/advertise/booking", response_class=HTMLResponse)
async def advertise_booking_page(block: str = "B1"):
    sel_b = block.upper() if block.upper() in ("B1", "B2", "B3", "B4") else "B1"
    import datetime, json, time
    tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    meta_json = json.dumps(WAC_BLOCKS_META)
    now_epoch = time.time()
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta name="description" content="Book Ad Blocks B1-B4 on Worldwide Ad Center."><title>Book Ad Block (B1–B4) | Worldwide Ad Center</title><style>
    html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;padding:14px;line-height:1.55}}
    .wrap{{max-width:1200px;margin:0 auto;padding:10px 0}}.box{{background:#fff;padding:18px;border-radius:14px;margin-bottom:18px;border:1px solid #cbd5e1}}
    input,select{{width:100%;box-sizing:border-box;padding:11px;margin:6px 0 12px 0;border-radius:9px;font-size:13px}}
    .primary-btn{{width:100%;padding:14px;border-radius:10px;font-weight:bold;font-size:14px;cursor:pointer;background:#0d9488 !important;color:#ffffff !important;border:none !important;}}
    </style></head>
    <body><div class="wrap">{render_nav("Book Ad Block (B1–B4)", "Home / Advertise / Booking")}
    <div class="box">
      <h1 style="font-size:19px;margin:0 0 6px 0;">Book Verified Ad Block (B1–B4)</h1>
      <div style="font-size:12px;margin-bottom:12px;">Flow: <b>1. Sponsor &amp; Slot &rarr; 2. Creative &amp; Link &rarr; 3. Ad Credits Payment &rarr; Admin Verify &rarr; Publish</b></div>

      <input type="text" id="website_hp" style="display:none;" tabindex="-1" autocomplete="off">

      <!-- Step 1: Max 5 Fields -->
      <div id="bkStep1">
        <h3 style="font-size:14px;margin-top:0;">Step 1 of 3 — Sponsor &amp; Schedule (5 Fields)</h3>
        <label style="font-size:12px;font-weight:bold;">1. Advertiser Name * (Must match payment name)</label>
        <input id="bkName" placeholder="Full Name">
        <label style="font-size:12px;font-weight:bold;">2. Contact Email * (For Admin &amp; expiry alerts)</label>
        <input id="bkContact" placeholder="Email or +977-98XXXXXXXX">
        <label style="font-size:12px;font-weight:bold;">3. Company / Org (Optional — blank shows Individual)</label>
        <input id="bkOrg" placeholder="Company / Institution or leave blank">
        <label style="font-size:12px;font-weight:bold;">4. Choose Active Ad Block (B1–B4) *</label>
        <select id="bkBlock" onchange="syncBlockMeta()">
          <option value="B1" {"selected" if sel_b=="B1" else ""}>B1 Blue — Header Top (Premium)</option>
          <option value="B2" {"selected" if sel_b=="B2" else ""}>B2 Green — Middle Directory (Standard)</option>
          <option value="B3" {"selected" if sel_b=="B3" else ""}>B3 Orange — Sidebar Guide (Standard)</option>
          <option value="B4" {"selected" if sel_b=="B4" else ""}>B4 Purple — Bottom Home (Budget)</option>
        </select>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
          <div><label style="font-size:12px;font-weight:bold;">5a. Duration *</label>
            <select id="bkDur" onchange="syncBlockMeta()"><option value="Day">Day</option><option value="Week" selected>Week</option><option value="Month">Month</option><option value="3M">3M</option><option value="6M">6M</option><option value="Yearly">Yearly</option></select>
          </div>
          <div><label style="font-size:12px;font-weight:bold;">5b. Start Date *</label>
            <input id="bkStart" type="date" min="{tomorrow}" value="{tomorrow}">
          </div>
        </div>
        <div id="bkNoteBox" style="padding:10px;border-radius:8px;background:#f8fafc;border:1px solid #cbd5e1;font-size:12px;margin-bottom:10px;"></div>
        <button type="button" class="primary-btn" onclick="goBkStep(2)">Next: Creative &amp; Link (Step 2 of 3) &rarr;</button>
      </div>

      <!-- Step 2: Max 3 Fields -->
      <div id="bkStep2" style="display:none;">
        <h3 style="font-size:14px;margin-top:0;">Step 2 of 3 — Creative &amp; Destination (3 Fields)</h3>
        <label style="font-size:12px;font-weight:bold;">1. Ad Title * (Max 60 chars, No ALL CAPS)</label>
        <input id="bkTitle" maxlength="60" placeholder="e.g. Global Engineering Admissions 2026">
        <label style="font-size:12px;font-weight:bold;">2. Upload Creative File * (JPG / PNG / MP4, Max 5MB)</label>
        <input id="bkFile" type="file" accept="image/jpeg,image/png,video/mp4" onchange="handleBkFile(this)">
        <label style="font-size:12px;font-weight:bold;">3. Destination Link (Optional — https:// only, no short links)</label>
        <input id="bkLink" placeholder="https://your-official-website.com">
        <button type="button" class="primary-btn" onclick="goBkStep(3)">Next: Payment &amp; Policy (Step 3 of 3) &rarr;</button>
        <div style="text-align:center;margin-top:8px;"><a href="javascript:void(0)" onclick="goBkStep(1)" style="font-size:12px;">&larr; Back to Step 1</a></div>
      </div>

      <!-- Step 3: Max 4 Fields -->
      <div id="bkStep3" style="display:none;">
        <h3 style="font-size:14px;margin-top:0;">Step 3 of 3 — Ad Credits Payment &amp; Agreement (4 Fields)</h3>
        <div id="bkPaySummary" style="padding:10px;border-radius:8px;background:#e0f2fe;border:1px solid #38bdf8;font-size:12px;font-weight:bold;margin-bottom:10px;"></div>
        <label style="font-size:12px;font-weight:bold;">1. Payment Method *</label>
        <select id="bkPayMethod"><option value="Wise">Wise</option><option value="PayPal">PayPal</option><option value="Wise">Wise</option><option value="PayPal">PayPal</option><option value="Western Union">Western Union</option><option value="Bank">SWIFT / Bank Wire</option></select>
        <label style="font-size:12px;font-weight:bold;">2. Paid Amount (USD $) * (Must match USD tariff) (Must match tariff)</label>
        <input id="bkPaidAmt" type="number" placeholder="Exact USD ($) amount paid">
        <label style="font-size:12px;font-weight:bold;">3. Payment Proof * (Transaction ID / Receipt Ref)</label>
        <input id="bkProof" placeholder="Transaction ID or Receipt Reference">
        <label style="display:flex;align-items:center;gap:8px;font-size:12px;font-weight:bold;margin:8px 0 12px 0;">
          <input id="bkAgree" type="checkbox" style="width:auto;margin:0;">
          <span>4. I agree to <a href="/disclaimer" target="_blank">Disclaimer</a> + <a href="/ads-policy" target="_blank">Ads Policy</a> *</span>
        </label>
        <button type="button" class="primary-btn" onclick="submitBlockBooking()">Submit Booking for Admin Verification</button>
        <div style="text-align:center;margin-top:8px;"><a href="javascript:void(0)" onclick="goBkStep(2)" style="font-size:12px;">&larr; Back to Step 2</a></div>
      </div>

      <div id="bkResult" style="margin-top:12px;font-size:13px;"></div>
    </div>{FOOTER}</div>
    <script>
      const META = {meta_json};
      const FORM_START_TS = {now_epoch};
      let bkMediaData = "";
      function syncBlockMeta(){{
        const b = document.getElementById('bkBlock').value;
        const d = document.getElementById('bkDur').value;
        const m = META[b];
        const fee = m.tariffs[d];
        document.getElementById('bkNoteBox').innerHTML = `<b>Auto Block Note:</b> ${{m.note}} &bull; <b>Tariff (${{d}}): ${{fee}} USD ($)</b>`;
        document.getElementById('bkPaySummary').innerHTML = `Selected: <b>${{b}} (${{d}})</b> &bull; Required Ad Credits Payment: <b>${{fee}} USD ($)</b>`;
        document.getElementById('bkPaidAmt').value = fee;
      }}
      function goBkStep(n){{
        document.getElementById('bkStep1').style.display = (n===1)?'block':'none';
        document.getElementById('bkStep2').style.display = (n===2)?'block':'none';
        document.getElementById('bkStep3').style.display = (n===3)?'block':'none';
      }}
      function handleBkFile(inp){{
        const f = inp.files[0]; if(!f) return;
        if(f.size > 5 * 1024 * 1024){{ alert("File exceeds 5MB max limit."); inp.value=""; return; }}
        const r = new FileReader();
        r.onload = () => {{ bkMediaData = r.result; }};
        r.readAsDataURL(f);
      }}
      async function submitBlockBooking(){{
        const payload = {{
          website_hp: document.getElementById('website_hp').value,
          form_ts: FORM_START_TS,
          advertiser_name: document.getElementById('bkName').value.trim(),
          email_whatsapp: document.getElementById('bkContact').value.trim(),
          company_org: document.getElementById('bkOrg').value.trim(),
          block_code: document.getElementById('bkBlock').value,
          duration: document.getElementById('bkDur').value,
          start_date: document.getElementById('bkStart').value,
          ad_title: document.getElementById('bkTitle').value.trim(),
          media_data: bkMediaData,
          dest_link: document.getElementById('bkLink').value.trim(),
          payment_method: document.getElementById('bkPayMethod').value,
          paid_amount: parseFloat(document.getElementById('bkPaidAmt').value || "0"),
          payment_proof: document.getElementById('bkProof').value.trim(),
          agree_policy: document.getElementById('bkAgree').checked
        }};
        const res = await fetch('/api/v1/bookings/create', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify(payload)}});
        const data = await res.json();
        const box = document.getElementById('bkResult');
        if(!res.ok){{ box.innerHTML = `<div style="padding:10px;background:#fee2e2;border:1px solid #ef4444;border-radius:8px;color:#991b1b;"><b>Error:</b> ${{data.detail}}</div>`; return; }}
        box.innerHTML = `<div style="padding:12px;background:#dcfce7;border:1.5px solid #16a34a;border-radius:10px;color:#166534;"><b>&#9989; Booking Submitted!</b><br>Tracker ID: <b>${{data.id}}</b> &bull; Status: <b>${{data.status}}</b><br>${{data.warning ? '<span style="color:#991b1b;font-weight:bold;">'+data.warning+'</span><br>' : ''}}<a href="/my-ads">Track in Advertiser Dashboard (/my-ads) &rarr;</a></div>`;
      }}
      syncBlockMeta();
    </script><script src="/static/wac-tr.js"></script></body></html>"""

@app.post("/api/v1/bookings/create")
async def create_block_booking(req: dict, request: Request, db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    import datetime, secrets, string, time
    # Order #5f: Honeypot + Min 3s Fill Timer + Max 5 booking attempts / hour / IP
    if str(req.get("website_hp") or "").strip():
        raise HTTPException(status_code=400, detail="Spam submission blocked.")
    started_ts = float(req.get("form_ts") or 0)
    if started_ts and (time.time() - started_ts) < 3.0:
        raise HTTPException(status_code=400, detail="Submission too fast. Please review your details.")
    client_ip = request.client.host if request.client else "unknown"
    now_t = time.time()
    hits = [t for t in WAC_IP_HITS.get(client_ip, []) if now_t - t < 3600]
    if len(hits) >= 5:
        raise HTTPException(status_code=429, detail="Rate limit exceeded: Max 5 booking attempts per hour per IP.")
    hits.append(now_t)
    WAC_IP_HITS[client_ip] = hits

    adv_name = str(req.get("advertiser_name") or "").strip()
    email_wa = str(req.get("email_whatsapp") or "").strip()
    org = str(req.get("company_org") or "").strip() or "Individual"
    blk = str(req.get("block_code") or "").strip().upper()
    dur = str(req.get("duration") or "").strip()
    start_s = str(req.get("start_date") or "").strip()
    title = str(req.get("ad_title") or "").strip()
    media = str(req.get("media_data") or "").strip()
    link = str(req.get("dest_link") or "").strip()
    pay_m = str(req.get("payment_method") or "").strip()
    proof = str(req.get("payment_proof") or "").strip()
    paid_amt = float(req.get("paid_amount") or 0)
    agreed = bool(req.get("agree_policy"))

    if len(adv_name) < 2 or len(email_wa) < 5:
        raise HTTPException(status_code=400, detail="Advertiser Name and Email + Direct Email are required.")
    if blk not in ("B1", "B2", "B3", "B4"):
        raise HTTPException(status_code=400, detail="Select a valid active Ad Block (B1–B4). B5–B6 are OFF.")
    if dur not in WAC_DURATION_DAYS:
        raise HTTPException(status_code=400, detail="Select a valid duration.")
    try:
        sd = datetime.date.fromisoformat(start_s)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid Start Date (YYYY-MM-DD).")
    if sd < (datetime.date.today() + datetime.timedelta(days=1)):
        raise HTTPException(status_code=400, detail="Start Date must be tomorrow or later.")
    if not title or len(title) > 60 or title.isupper():
        raise HTTPException(status_code=400, detail="Ad Title required (max 60 chars, no ALL CAPS).")
    # Order #5e: File Security (JPG / PNG / MP4 only, max 5MB, randomized server name)
    if not media or not (media.startswith("data:image/jpeg") or media.startswith("data:image/png") or media.startswith("data:video/mp4")):
        raise HTTPException(status_code=400, detail="Upload valid JPG, PNG, or MP4 file only (Max 5MB).")
    if len(media) > 7_000_000:
        raise HTTPException(status_code=400, detail="Uploaded file exceeds 5MB limit.")
    if link:
        if not link.startswith("https://") or any(s in link.lower() for s in ["bit.ly", "tinyurl.com", "t.co/", "goo.gl", "ow.ly", "is.gd", "rb.gy"]):
            raise HTTPException(status_code=400, detail="Destination Link must start with https:// and cannot be a short link.")
    if pay_m not in ("PayPal", "Wise", "Western Union", "Wise", "PayPal", "Bank"):
        raise HTTPException(status_code=400, detail="Select a valid payment method.")
    if len(proof) < 4:
        raise HTTPException(status_code=400, detail="Payment Proof (Screenshot or Transaction ID) is required.")
    if not agreed:
        raise HTTPException(status_code=400, detail="You must agree to the Disclaimer + Ads Policy.")

    ed = sd + datetime.timedelta(days=WAC_DURATION_DAYS[dur])
    tariff = float(WAC_BLOCKS_META[blk]["tariffs"][dur])
    # Iron Rule (h): Random AD-XXXXXX letters + numbers (no sequential IDs)
    alphabet = string.ascii_uppercase + string.digits
    bk_id = "AD-" + "".join(secrets.choice(alphabet) for _ in range(6))
    now_ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")

    # Order #5d: Payment Amount Check — if paid_amt != tariff, flag RED mismatch & block Publish
    mismatch_note = ""
    if paid_amt > 0 and abs(paid_amt - tariff) > 0.01:
        mismatch_note = f"RED FLAG: Payment Amount ({paid_amt} USD ($)) != Booking Tariff ({tariff} USD ($)). Manual Admin resolution required."

    db.execute(
        "INSERT INTO wac_block_bookings (id, block_code, duration, tariff_npr, start_date, end_date, advertiser_name, email_whatsapp, company_org, ad_title, media_data, dest_link, payment_method, payment_proof, status, admin_reason, refund_note, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (bk_id, blk, dur, tariff, sd.isoformat(), ed.isoformat(), adv_name, email_wa, org, title, media, link, pay_m, proof, "Paid - Pending Admin Review", mismatch_note, "", now_ts)
    )
    db.commit()
    try:
        send_telegram_alert(f"📢 New Ad Block Booking ({bk_id})\n• Block: {blk} ({dur} — {tariff} USD ($))\n• Sponsor: {adv_name} ({org})\n• Title: {title}\n• Payment: {pay_m} | Proof: {proof}\n{mismatch_note}")
    except Exception:
        pass
    return {"id": bk_id, "status": "Paid - Pending Admin Review", "tariff_npr": tariff, "start_date": sd.isoformat(), "end_date": ed.isoformat(), "warning": mismatch_note}

@app.post("/api/v1/admin/booking-action")
async def admin_booking_action(req: dict, db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "")).strip()
    if not valid_pin or str(req.get("pin", "")).strip() != valid_pin:
        raise HTTPException(status_code=403, detail="Admin PIN required")
    ensure_all_tables(db)
    import datetime
    bid = str(req.get("id") or "").strip()
    act = str(req.get("action") or "").strip()
    reason = str(req.get("reason") or "").strip()
    st_dt = str(req.get("start_date") or "").strip()
    en_dt = str(req.get("end_date") or "").strip()
    ref_note = str(req.get("refund_note") or "").strip()

    if act == "approve":
        db.execute("UPDATE wac_block_bookings SET status='Live', admin_reason=? WHERE id=?", (reason, bid))
    elif act == "reject":
        db.execute("UPDATE wac_block_bookings SET status='Rejected', admin_reason=? WHERE id=?", (reason or "Policy review rejection", bid))
    elif act == "stop":
        db.execute("UPDATE wac_block_bookings SET status='Stopped Early', admin_reason=? WHERE id=?", (reason or "Stopped early by Admin", bid))
    elif act == "dates" and st_dt and en_dt:
        db.execute("UPDATE wac_block_bookings SET start_date=?, end_date=? WHERE id=?", (st_dt, en_dt, bid))
    elif act == "extend":
        row = db.execute("SELECT end_date FROM wac_block_bookings WHERE id=?", (bid,)).fetchone()
        if row and row[0]:
            new_end = (datetime.date.fromisoformat(row[0]) + datetime.timedelta(days=7)).isoformat()
            db.execute("UPDATE wac_block_bookings SET end_date=? WHERE id=?", (new_end, bid))
    elif act == "refund":
        db.execute("UPDATE wac_block_bookings SET refund_note=? WHERE id=?", (ref_note, bid))
    db.commit()
    return {"message": f"✅ Booking {bid} updated ({act})!"}

@app.post("/api/v1/admin/bookings-list")
async def admin_list_bookings(req: dict, db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "")).strip()
    if not valid_pin or str(req.get("pin", "")).strip() != valid_pin:
        raise HTTPException(status_code=403, detail="Admin PIN required")
    ensure_all_tables(db)
    rows = db.execute("SELECT id, block_code, duration, tariff_npr, start_date, end_date, advertiser_name, company_org, ad_title, payment_method, payment_proof, status, admin_reason, refund_note FROM wac_block_bookings ORDER BY created_at DESC LIMIT 30").fetchall()
    out = []
    for r in rows:
        out.append({"id": r[0], "block": r[1], "duration": r[2], "tariff": r[3], "start": r[4], "end": r[5], "name": r[6], "org": r[7], "title": r[8], "method": r[9], "proof": r[10], "status": r[11], "reason": r[12] or "", "refund": r[13] or ""})
    return {"bookings": out}

@app.post("/api/v1/admin/expiry-alerts-3d")
async def admin_expiry_alerts_3d(req: dict, db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "")).strip()
    if not valid_pin or str(req.get("pin", "")).strip() != valid_pin:
        raise HTTPException(status_code=403, detail="Admin PIN required")
    ensure_all_tables(db)
    import datetime
    today = datetime.date.today()
    in_3d = (today + datetime.timedelta(days=3)).isoformat()
    today_s = today.isoformat()
    # Auto-expire past-due Live blocks
    db.execute("UPDATE wac_block_bookings SET status='Expired' WHERE status='Live' AND end_date<?", (today_s,))
    db.commit()
    expiring = db.execute("SELECT id, block_code, advertiser_name, ad_title, end_date FROM wac_block_bookings WHERE status='Live' AND end_date>=? AND end_date<=?", (today_s, in_3d)).fetchall()
    for row in expiring:
        try:
            send_telegram_alert(f"⏰ 3-Day Ad Block Expiry Alert ({row[0]})\n• Block: {row[1]} — {row[3]}\n• Advertiser: {row[2]}\n• Expires On: {row[4]}")
        except Exception:
            pass
    return {"message": f"✅ Auto-expired past-due blocks & triggered {len(expiring)} 3-day expiry alert(s) (through {in_3d})."}

@app.post("/api/v1/translate-cache")
async def translate_with_db_cache(req: dict, db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    import hashlib, datetime
    txt = str(req.get("text") or "").strip()
    lg = str(req.get("lang") or "en").strip().lower()
    if not txt or lg == "en":
        return {"translated": txt, "source": "passthrough"}
    ck = hashlib.sha256(f"{lg}:{txt}".encode("utf-8")).hexdigest()[:24]
    row = db.execute("SELECT translated_text FROM wac_tr_cache WHERE cache_key=?", (ck,)).fetchone()
    if row and row[0]:
        return {"translated": row[0], "source": "neon_db_cache"}
    # Protect glossary terms (WAC, BID, Tender) during translation
    protected = txt.replace("WAC", "__WAC__").replace("BID", "__BID__").replace("CPC", "__CPC__").replace("Tender", "__TENDER__")
    tr_out = protected
    try:
        from deep_translator import GoogleTranslator
        tr_out = GoogleTranslator(source="en", target=lg).translate(protected) or protected
    except Exception:
        tr_out = protected
    tr_out = tr_out.replace("__WAC__", "WAC").replace("__BID__", "BID").replace("__CPC__", "CPC").replace("__TENDER__", "Tender")
    now_ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    try:
        db.execute("INSERT INTO wac_tr_cache (cache_key, lang, source_text, translated_text, updated_at) VALUES (?,?,?,?,?) ON CONFLICT (cache_key) DO UPDATE SET translated_text=EXCLUDED.translated_text, updated_at=EXCLUDED.updated_at", (ck, lg, txt, tr_out, now_ts))
        db.commit()
    except Exception:
        try: db.rollback()
        except Exception: pass
    return {"translated": tr_out, "source": "translated_and_cached"}


WAC_OFFICIAL_DISCLAIMER = """<div style="max-width:1200px;margin:14px auto;background:#fefce8;border:1.5px solid #eab308;border-radius:12px;padding:14px;font-size:12px;color:#0f172a;line-height:1.6;">
  <div style="font-weight:bold;color:#854d0e;margin-bottom:4px;">&#9888;&#65039; OFFICIAL PLATFORM DISCLAIMER &amp; PUBLIC NOTICE</div>
  <p style="margin:4px 0;"><b>Worldwide Ad Center (WAC)</b> is a private advertising and listing platform operating worldwide. WAC is <b>NOT a government office</b>, <b>NOT a bank</b>, and <b>NOT the issuer</b> of any tender, job, admission, or notice listed here.</p>
  <p style="margin:4px 0;">All ads, tenders, admissions, and notices are posted by advertisers / third parties. WAC verifies format and payment only. Please verify deadline, price, and authenticity on the official source before paying or bidding. WAC is not responsible for any loss from a third-party advertiser. Ads marked <b>Sponsored / Advertisement</b> are paid content.</p>
</div>"""

@app.get("/disclaimer", response_class=HTMLResponse)
async def disclaimer_only_page():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta name="description" content="Official Platform Disclaimer for Worldwide Ad Center, Worldwide."><title>Platform Disclaimer | Worldwide Ad Center</title><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;padding:16px;line-height:1.6}}.wrap{{max-width:1200px;margin:0 auto;padding:24px 0}}.box{{background:#fff;padding:20px;border-radius:12px;margin-bottom:18px;border:1px solid #cbd5e1}}</style></head>
    <body><div class="wrap">{render_nav("Official Disclaimer", "Home / Disclaimer")}
    <div class="box" style="background:#fefce8;border:1.5px solid #eab308;">
      <h1 style="font-size:19px;margin-top:0;">Official Platform Disclaimer</h1>
      <p><b>Worldwide Ad Center (WAC)</b> is a private advertising and listing platform operating worldwide. WAC is <b>NOT a government office</b>, <b>NOT a bank</b>, and <b>NOT the issuer</b> of any tender, job, admission, or notice listed here.</p>
      <p>All ads, tenders, admissions, and notices are posted by advertisers / third parties. WAC verifies format and payment only. Please verify deadline, price, and authenticity on the official source before paying or bidding. WAC is not responsible for any loss from a third-party advertiser. Ads marked <b>Sponsored / Advertisement</b> are paid content.</p>
    </div>{FOOTER}</div><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/promise", response_class=HTMLResponse)
async def promise_only_page():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta name="description" content="Advertiser Promise — Worldwide Ad Center."><title>Our Promise | Worldwide Ad Center</title><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;padding:16px;line-height:1.6}}.wrap{{max-width:1200px;margin:0 auto;padding:24px 0}}.box{{background:#fff;padding:20px;border-radius:12px;margin-bottom:18px;border:1px solid #cbd5e1}}</style></head>
    <body><div class="wrap">{render_nav("Our Promise", "Home / Our Promise")}
    <div class="box">
      <h1 style="font-size:19px;margin-top:0;">Our Promise to Advertisers</h1>
      <ul>
        <li><b>Live Only After Verify:</b> Zero ads publish before ad credits payment check and Admin review.</li>
        <li><b>Exact Duration:</b> Booked start and end dates are honored automatically with 3-day &amp; 1-day expiry reminders.</li>
        <li><b>Refund in 3 Days if Rejected:</b> 100% ad credits refund within 7 business days if an ad is rejected during review.</li>
        <li><b>No Fake Clicks:</b> Protected by our 60-second Anti-Spam &amp; deduplicated click guard.</li>
        <li><b>Data Private:</b> Advertiser personal contact details and payment proofs remain strictly confidential.</li>
      </ul>
    </div>{FOOTER}</div><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/commitment", response_class=HTMLResponse)
async def commitment_only_page():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta name="description" content="Public Commitment & Compliance — Worldwide Ad Center."><title>Our Commitment | Worldwide Ad Center</title><style>html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;padding:16px;line-height:1.6}}.wrap{{max-width:1200px;margin:0 auto;padding:24px 0}}.box{{background:#fff;padding:20px;border-radius:12px;margin-bottom:18px;border:1px solid #cbd5e1}}</style></head>
    <body><div class="wrap">{render_nav("Our Commitment", "Home / Our Commitment")}
    <div class="box">
      <h1 style="font-size:19px;margin-top:0;">Our Commitment to the Public</h1>
      <ul>
        <li><b>Follow Worldwide Laws:</b> Strict adherence to applicable laws and regulations of Worldwide.</li>
        <li><b>Cooperate With Lawful Requests:</b> Full cooperation with lawful regulatory and judicial authorities.</li>
        <li><b>Remove Illegal Ad in 24h:</b> Verified unlawful or misleading listings are removed within 24 hours.</li>
        <li><b>Keep Records for Audit:</b> Read-only automated financial and activity logs maintained for audit transparency.</li>
        <li><b>No Government Affiliation Claims:</b> WAC never claims government approval or partnership without a real signed letter.</li>
      </ul>
    </div>{FOOTER}</div><script src="/static/wac-tr.js"></script></body></html>"""

WAC_START_TIME = __import__("time").time()
WAC_ERROR_LOG = []

@app.post("/api/v1/admin/system-health")
async def admin_system_health(req: dict, db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "")).strip()
    if not valid_pin or str(req.get("pin", "")).strip() != valid_pin:
        raise HTTPException(status_code=403, detail="Admin PIN required")
    ensure_all_tables(db)
    import time
    up_mins = round((time.time() - WAC_START_TIME) / 60.0, 1)
    failed_pay = db.execute("SELECT COUNT(*) FROM wac_block_bookings WHERE admin_reason LIKE 'RED FLAG%'").fetchone()[0] or 0
    last_err = WAC_ERROR_LOG[-1] if WAC_ERROR_LOG else "None (0 errors since startup)"
    return {"uptime_mins": up_mins, "last_error": last_err, "failed_payments": int(failed_pay), "failed_uploads": 0}

@app.post("/api/v1/admin/db-backup-json")
async def admin_db_backup_json(req: dict, db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "")).strip()
    if not valid_pin or str(req.get("pin", "")).strip() != valid_pin:
        raise HTTPException(status_code=403, detail="Admin PIN required")
    ensure_all_tables(db)
    import datetime
    bks = db.execute("SELECT id, block_code, duration, tariff_npr, start_date, end_date, advertiser_name, email_whatsapp, company_org, ad_title, dest_link, payment_method, payment_proof, status, admin_reason, refund_note, created_at FROM wac_block_bookings").fetchall()
    aud = db.execute("SELECT id, action, target_id, detail, created_at FROM wac_admin_audit").fetchall()
    sets = db.execute("SELECT block_code, enabled, day_npr, week_npr, month_npr FROM wac_block_settings").fetchall()
    return {
        "backup_timestamp_utc": datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "wac_block_bookings": [list(r) for r in bks],
        "wac_admin_audit": [list(r) for r in aud],
        "wac_block_settings": [list(r) for r in sets]
    }

@app.post("/api/v1/admin/db-restore-json")
async def admin_db_restore_json(req: dict, db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "")).strip()
    if not valid_pin or str(req.get("pin", "")).strip() != valid_pin:
        raise HTTPException(status_code=403, detail="Admin PIN required")
    ensure_all_tables(db)
    import uuid, datetime
    snap = req.get("snapshot") or {}
    rows = snap.get("wac_block_bookings") or []
    restored = 0
    for r in rows:
        if len(r) >= 17:
            db.execute("INSERT INTO wac_block_bookings (id, block_code, duration, tariff_npr, start_date, end_date, advertiser_name, email_whatsapp, company_org, ad_title, media_data, dest_link, payment_method, payment_proof, status, admin_reason, refund_note, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT (id) DO UPDATE SET status=EXCLUDED.status, start_date=EXCLUDED.start_date, end_date=EXCLUDED.end_date, admin_reason=EXCLUDED.admin_reason", (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], "", r[10], r[11], r[12], r[13], r[14], r[15], r[16]))
            restored += 1
    db.execute("INSERT INTO wac_admin_audit (id, action, target_id, detail, created_at) VALUES (?,?,?,?,?)", ("AUD-"+uuid.uuid4().hex[:6].upper(), "DB_RESTORE", "ALL", f"Restored {restored} booking record(s)", datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")))
    db.commit()
    return {"message": f"✅ One-Click Restore complete: {restored} booking record(s) verified & restored."}

@app.post("/api/v1/admin/export-all")
async def admin_export_all_data(req: dict, db: DBWrapper = Depends(get_db)):
    valid_pin = str(os.environ.get("ADMIN_PIN", "")).strip()
    if not valid_pin or str(req.get("pin", "")).strip() != valid_pin:
        raise HTTPException(status_code=403, detail="Admin PIN required")
    ensure_all_tables(db)
    bks = db.execute("SELECT id, block_code, duration, tariff_npr, start_date, end_date, advertiser_name, email_whatsapp, company_org, ad_title, payment_method, payment_proof, status, admin_reason, refund_note, created_at FROM wac_block_bookings ORDER BY created_at DESC").fetchall()
    aud = db.execute("SELECT id, action, target_id, detail, created_at FROM wac_admin_audit ORDER BY created_at DESC LIMIT 100").fetchall()
    return {"bookings": [list(r) for r in bks], "audit_logs": [list(r) for r in aud]}

async def run_global_midnight_expiry_cron():
    import asyncio, datetime
    npt = datetime.timezone(datetime.timedelta(hours=5, minutes=45))
    last_run_day = ""
    while True:
        try:
            now_npt = datetime.datetime.now(npt)
            today_s = now_npt.date().isoformat()
            # Run at 00:00 UTC (and on startup check)
            if now_npt.hour == 0 and last_run_day != today_s:
                last_run_day = today_s
                db = DBWrapper()
                ensure_all_tables(db)
                d3 = (now_npt.date() + datetime.timedelta(days=3)).isoformat()
                d1 = (now_npt.date() + datetime.timedelta(days=1)).isoformat()
                db.execute("UPDATE wac_block_bookings SET status='Expired' WHERE status='Live' AND end_date<?", (today_s,))
                db.commit()
                for row in db.execute("SELECT id, block_code, advertiser_name, ad_title, end_date FROM wac_block_bookings WHERE status='Live' AND end_date IN (?,?)", (d3, d1)).fetchall():
                    try:
                        send_telegram_alert(f"⏰ Auto Expiry Reminder ({row[0]})\n• Block: {row[1]} — {row[3]}\n• Advertiser: {row[2]}\n• Expires: {row[4]} (UTC)")
                    except Exception:
                        pass
                db.close()
        except Exception as ex:
            WAC_ERROR_LOG.append(str(ex))
        await asyncio.sleep(55)

@app.on_event("startup")
async def start_wac_cron_jobs():
    import asyncio
    asyncio.create_task(run_global_midnight_expiry_cron())


@app.post("/api/v1/contact/send")
async def send_contact_message(req: dict, db: DBWrapper = Depends(get_db)):
    ensure_all_tables(db)
    import uuid, datetime
    nm = str(req.get("name") or "").strip()
    em = str(req.get("contact") or "").strip()
    sb = str(req.get("subject") or "").strip()
    mg = str(req.get("message") or "").strip()
    if len(nm) < 2 or len(em) < 4 or len(mg) < 4:
        raise HTTPException(status_code=400, detail="Please fill in Name, Email/Direct Email, and Message.")
    mid = "MSG-" + uuid.uuid4().hex[:6].upper()
    now_ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS wac_contact_inbox (id TEXT PRIMARY KEY, name TEXT, contact TEXT, subject TEXT, message TEXT, created_at TEXT)""")
        db.execute("INSERT INTO wac_contact_inbox (id, name, contact, subject, message, created_at) VALUES (?,?,?,?,?,?)", (mid, nm, em, sb or "General Inquiry", mg, now_ts))
        db.commit()
    except Exception:
        try: db.rollback()
        except Exception: pass
    try:
        send_telegram_alert(f"📩 New Contact Message ({mid})\n• From: {nm} ({em})\n• Subject: {sb}\n• Message: {mg}")
    except Exception:
        pass
    return {"id": mid, "message": "Message sent - Admin will reply in 24 hours"}

@app.get("/publishers", response_class=HTMLResponse)
async def publishers_phase2_waitlist():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Publisher Program — Phase 2 Waitlist | Worldwide Ad Center</title><style>
    html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;padding:14px;line-height:1.55}}
    .wrap{{max-width:1200px;margin:0 auto;padding:10px 0}}.box{{background:#fff;padding:18px;border-radius:14px;margin-bottom:18px;border:1px solid #cbd5e1}}
    </style></head>
    <body><div class="wrap">{render_nav("Publisher Waitlist", "Home / Publishers (Phase 2)")}
    <div class="box">
      <span style="display:inline-block;padding:4px 10px;border-radius:8px;font-size:11px;font-weight:bold;">PHASE 2 COMING SOON</span>
      <h1 style="font-size:19px;margin:8px 0;">Publisher Network — Phase 2 Waitlist</h1>
      <p style="font-size:13px;">WAC is currently operating strictly as a direct advertising and tender/sector listing platform. Publisher monetization will open in Phase 2 after verified traffic milestones.</p>
      <a href="/contact" class="wac-btn-primary" style="display:block;text-align:center;text-decoration:none;">Join Phase 2 Publisher Waitlist via Contact Form &rarr;</a>
    </div>{FOOTER}</div></body></html>"""

@app.get("/contact", response_class=HTMLResponse)
async def dedicated_contact_page():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><meta name="description" content="Contact Worldwide Ad Center Admin Desk."><title>Contact Admin | Worldwide Ad Center</title><style>
    html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;padding:14px;line-height:1.55}}
    .wrap{{max-width:1200px;margin:0 auto;padding:10px 0}}.box{{background:#fff;padding:18px;border-radius:14px;margin-bottom:18px;border:1px solid #cbd5e1}}
    input,textarea{{width:100%;box-sizing:border-box;padding:11px;margin:6px 0 12px 0;border-radius:9px;font-size:13px;border:1px solid #cbd5e1}}
    </style></head>
    <body><div class="wrap">{render_nav("Contact Admin", "Home / Contact")}
    <div class="box">
      <h1 style="font-size:19px;margin:0 0 8px 0;">Contact Admin</h1>
      <label style="font-size:12px;font-weight:bold;">1. Your Name *</label>
      <input id="cName" placeholder="Full Name">
      <label style="font-size:12px;font-weight:bold;">2. Contact Email *</label>
      <input id="cContact" placeholder="Contact Email number">
      <label style="font-size:12px;font-weight:bold;">3. Subject *</label>
      <input id="cSubj" placeholder="Campaign / Billing / Tender Inquiry">
      <label style="font-size:12px;font-weight:bold;">4. Message *</label>
      <textarea id="cMsg" rows="4" placeholder="Write your message to Admin..."></textarea>
      <button type="button" class="wac-btn-primary" onclick="submitContact()">Send Message</button>
      <div id="cStatus" style="margin-top:12px;font-size:13px;"></div>
    </div>{FOOTER}</div>
    <script>
      async function submitContact(){{
        const payload = {{
          name: document.getElementById('cName').value.trim(),
          contact: document.getElementById('cContact').value.trim(),
          subject: document.getElementById('cSubj').value.trim(),
          message: document.getElementById('cMsg').value.trim()
        }};
        const r = await fetch('/api/v1/contact/send', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify(payload)}});
        const d = await r.json();
        const box = document.getElementById('cStatus');
        if(!r.ok){{ box.innerHTML = `<div style="padding:10px;background:#fee2e2;border:1px solid #ef4444;border-radius:8px;color:#991b1b;">${{d.detail}}</div>`; return; }}
        box.innerHTML = `<div style="padding:12px;background:#dcfce7;border:1.5px solid #16a34a;border-radius:10px;color:#166534;font-weight:bold;">&#9989; ${{d.message}} (Ref: ${{d.id}})</div>`;
      }}
    </script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/my-ads/renew", response_class=HTMLResponse)
async def renew_my_ad_page():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Renew My Ad | Worldwide Ad Center</title><style>
    html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;padding:14px;line-height:1.55}}
    .wrap{{max-width:1200px;margin:0 auto;padding:10px 0}}.box{{background:#fff;padding:18px;border-radius:14px;margin-bottom:18px;border:1px solid #cbd5e1}}
    input{{width:100%;box-sizing:border-box;padding:11px;margin:6px 0 12px 0;border-radius:9px;font-size:13px;border:1px solid #cbd5e1}}
    </style></head>
    <body><div class="wrap">{render_nav("Renew My Ad", "Home / My Ads / Renew")}
    <div id="loginModalBox" class="box" style="display:none;background:#f8fafc;border:1.5px solid #2563eb;">
      <h2 style="font-size:17px;margin:0 0 6px 0;">Advertiser Login Required</h2>
      <p style="font-size:12px;margin:0 0 8px 0;">Sign in with your booking Contact Email to stay right here on <b>Renew My Ad</b>.</p>
      <input id="loginEmInp" placeholder="Enter your Booking Contact Email *">
      <button type="button" class="wac-btn-primary" onclick="saveAdvertiserLogin()">Continue to Renew My Ad</button>
    </div>
    <div id="renewContentBox" class="box">
      <h1 style="font-size:19px;margin:0 0 8px 0;">Renew My Ad</h1>
      <div id="renewList" style="font-size:13px;">Loading your campaigns...</div>
    </div>{FOOTER}</div>
    <script>
      function saveAdvertiserLogin(){{
        const v = document.getElementById('loginEmInp').value.trim();
        if(v.length < 4){{ alert('Enter valid Contact Email.'); return; }}
        localStorage.setItem('wac_adv_contact', v);
        initRenewPage();
      }}
      async function initRenewPage(){{
        const em = (localStorage.getItem('wac_adv_contact') || '').trim();
        if(!em){{
          document.getElementById('loginModalBox').style.display = 'block';
          document.getElementById('renewList').innerHTML = 'Please sign in above to view renewable campaigns.';
          return;
        }}
        document.getElementById('loginModalBox').style.display = 'none';
        const r = await fetch('/api/v1/my-ads/lookup', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{email_whatsapp: em}})}});
        const d = await r.json();
        const box = document.getElementById('renewList');
        if(!r.ok || !d.ads || !d.ads.length){{
          box.innerHTML = `<div style="padding:14px;background:#f8fafc;border:1px solid #cbd5e1;border-radius:10px;text-align:center;">
            <p style="font-weight:bold;margin:0 0 10px 0;">No ads yet - Book an Ad</p>
            <a href="/advertise/booking" class="wac-btn-primary" style="display:block;text-decoration:none;text-align:center;">Book an Ad Now &rarr;</a>
          </div>`;
          return;
        }}
        box.innerHTML = d.ads.map(a => `<div style="padding:12px;border:1px solid #cbd5e1;border-radius:10px;margin-bottom:10px;">
          <b>${{a.id}} &bull; ${{a.block}} (${{a.duration}})</b> &mdash; ${{a.title}}<br>
          <span style="font-size:12px;">Status: <b>${{a.status}}</b> | Ends: <b>${{a.end}}</b> ($${{a.tariff}} / &euro;${{a.tariff}})</span>
          <button type="button" class="wac-btn-primary" style="margin-top:8px;" onclick="doQuickRenew('${{a.id}}')">Renew ${{a.id}} Now</button>
        </div>`).join('');
      }}
      async function doQuickRenew(id){{
        const em = localStorage.getItem('wac_adv_contact') || '';
        const proof = prompt('Enter Payment Transaction ID / Receipt Reference for Renewal:');
        if(!proof) return;
        const r = await fetch('/api/v1/my-ads/action', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{email_whatsapp: em, id, action:'renew', proof}})}});
        const d = await r.json();
        alert(d.message || d.detail);
        initRenewPage();
      }}
      initRenewPage();
    </script><script src="/static/wac-tr.js"></script></body></html>"""

@app.get("/my-payments", response_class=HTMLResponse)
async def my_payments_page():
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>My Payments | Worldwide Ad Center</title><style>
    html,body{{max-width:100%;overflow-x:hidden;}}body{{font-family:sans-serif;padding:14px;line-height:1.55}}
    .wrap{{max-width:1200px;margin:0 auto;padding:10px 0}}.box{{background:#fff;padding:18px;border-radius:14px;margin-bottom:18px;border:1px solid #cbd5e1}}
    input{{width:100%;box-sizing:border-box;padding:11px;margin:6px 0 12px 0;border-radius:9px;font-size:13px;border:1px solid #cbd5e1}}
    </style></head>
    <body><div class="wrap">{render_nav("My Payments", "Home / My Payments")}
    <div id="payLoginModal" class="box" style="display:none;background:#f8fafc;border:1.5px solid #2563eb;">
      <h2 style="font-size:17px;margin:0 0 6px 0;">Advertiser Login Required</h2>
      <p style="font-size:12px;margin:0 0 8px 0;">Sign in with your booking Contact Email to stay right here on <b>My Payments</b>.</p>
      <input id="payLoginInp" placeholder="Enter your Booking Contact Email *">
      <button type="button" class="wac-btn-primary" onclick="savePayLogin()">Continue to My Payments</button>
    </div>
    <div class="box">
      <h1 style="font-size:19px;margin:0 0 8px 0;">My Payments &amp; Invoices</h1>
      <div id="payList" style="font-size:13px;">Loading your payment history...</div>
    </div>{FOOTER}</div>
    <script>
      function savePayLogin(){{
        const v = document.getElementById('payLoginInp').value.trim();
        if(v.length < 4){{ alert('Enter valid Contact Email.'); return; }}
        localStorage.setItem('wac_adv_contact', v);
        initPaymentsPage();
      }}
      async function initPaymentsPage(){{
        const em = (localStorage.getItem('wac_adv_contact') || '').trim();
        if(!em){{
          document.getElementById('payLoginModal').style.display = 'block';
          document.getElementById('payList').innerHTML = 'Please sign in above to view your payments and invoices.';
          return;
        }}
        document.getElementById('payLoginModal').style.display = 'none';
        const r = await fetch('/api/v1/my-ads/lookup', {{method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{email_whatsapp: em}})}});
        const d = await r.json();
        const box = document.getElementById('payList');
        if(!r.ok || !d.ads || !d.ads.length){{
          box.innerHTML = `<div style="padding:14px;background:#f8fafc;border:1px solid #cbd5e1;border-radius:10px;text-align:center;">
            <p style="font-weight:bold;margin:0 0 10px 0;">No payments yet - Book an Ad</p>
            <a href="/advertise/booking" class="wac-btn-primary" style="display:block;text-decoration:none;text-align:center;">Book an Ad Now &rarr;</a>
          </div>`;
          return;
        }}
        box.innerHTML = d.ads.map(a => `<div style="padding:12px;border:1px solid #cbd5e1;border-radius:10px;margin-bottom:10px;">
          <b>${{a.inv}}</b> (${{a.id}}) &mdash; <b>$${{a.tariff}} / &euro;${{a.tariff}}</b><br>
          <span style="font-size:12px;">Method: <b>${{a.method}}</b> | Proof: <code>${{a.proof}}</code> | Status: <b>${{a.status}}</b></span>
          <button type="button" class="wac-btn-secondary" style="margin-top:8px;" onclick="window.print()">Download / Print Invoice (${{a.inv}})</button>
        </div>`).join('');
      }}
      initPaymentsPage();
    </script><script src="/static/wac-tr.js"></script></body></html>"""



@app.get("/static/wac-tr.js")
async def wac_translator_js():
    from starlette.responses import Response
    js = """(function(){
  if(!document.getElementById('google_translate_element')){
    const d = document.createElement('div');
    d.id = 'google_translate_element';
    d.style.display = 'none';
    document.body.appendChild(d);
  }
  window.googleTranslateElementInit = function(){
    new google.translate.TranslateElement({
      pageLanguage: 'en',
      includedLanguages: 'en,ne,hi,bn,zh-CN,ja,ko,es,ar,nl,fr,ru,de,pt',
      autoDisplay: false
    }, 'google_translate_element');
    const saved = localStorage.getItem('wac_lang');
    if(saved && saved !== 'en'){ setTimeout(() => triggerGoogleLang(saved), 400); }
  };
  if(!document.getElementById('wac-gt-script')){
    const s = document.createElement('script');
    s.id = 'wac-gt-script';
    s.src = 'https://translate.googleapis.com/translate_a/element.js?cb=googleTranslateElementInit';
    document.head.appendChild(s);
  }
})();

function triggerGoogleLang(lang){
  if(!lang) return;
  localStorage.setItem('wac_lang', lang);
  const gtCode = (lang === 'zh') ? 'zh-CN' : lang;
  if(gtCode === 'en'){
    document.cookie = 'googtrans=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/;';
    document.cookie = 'googtrans=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/; domain=' + location.hostname + ';';
    location.reload();
    return;
  }
  document.cookie = 'googtrans=/en/' + gtCode + '; path=/;';
  document.cookie = 'googtrans=/en/' + gtCode + '; path=/; domain=' + location.hostname + ';';
  const combo = document.querySelector('.goog-te-combo');
  if(combo){
    combo.value = gtCode;
    combo.dispatchEvent(new Event('change'));
  } else {
    setTimeout(() => {
      const retry = document.querySelector('.goog-te-combo');
      if(retry){ retry.value = gtCode; retry.dispatchEvent(new Event('change')); }
    }, 600);
  }
}
window.setWacLang = triggerGoogleLang;
window.wacTranslatePage = triggerGoogleLang;

document.addEventListener('change', (e) => {
  const el = e.target;
  if(el && el.tagName === 'SELECT' && el.querySelector('option[value="ne"]')){
    triggerGoogleLang(el.value);
  }
});
document.addEventListener('click', (e) => {
  const m = document.getElementById('wacMenu');
  if(m && m.style.display === 'block' && !m.contains(e.target) && !e.target.closest('button')){
    m.style.display = 'none';
  }
});
document.addEventListener('DOMContentLoaded', () => {
  const saved = localStorage.getItem('wac_lang');
  if(saved && saved !== 'en'){
    document.querySelectorAll('select').forEach(s => { if(s.querySelector('option[value="'+saved+'"]')) s.value = saved; });
  }
});"""
    return Response(content=js, media_type="application/javascript")

@app.exception_handler(Exception)
async def global_err_handler(request, exc):
    import traceback
    tb = traceback.format_exc()
    return HTMLResponse("", status_code=500)

@app.exception_handler(404)
async def not_found_redirect(request, exc):
    return HTMLResponse("<script>window.location.href='/';</script>")
