"""
build_static.py
---------------
بيحوّل الموقع لنسخة ثابتة (من غير Flask) في فولدر docs/ عشان تتنشر على GitHub Pages.

التشغيل:  python scripts/build_static.py
بعدها ارفعي فولدر docs/ على GitHub وفعّلي Pages (Settings > Pages > Branch: main > Folder: /docs).
"""
import json
import re
import shutil
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
OUT, WEB, DOCS = ROOT / "outputs", ROOT / "web", ROOT / "docs"

profiles = json.loads((OUT / "customer_profiles.json").read_text(encoding="utf-8"))
overview = json.loads((OUT / "overview.json").read_text(encoding="utf-8"))

if DOCS.exists():
    shutil.rmtree(DOCS)
(DOCS / "data" / "c").mkdir(parents=True)
(DOCS / "static").mkdir()

dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
(DOCS / "data" / "overview.json").write_text(dump(overview), encoding="utf-8")

rows = []
for p in profiles.values():
    rows.append({
        "user_id": p["user_id"], "city": p["city"], "user_type": p["user_type"],
        "orders_delivered": p["orders_delivered"], "total_spend": p.get("total_spend", 0),
        "top_category": p["top_categories"][0]["category"] if p.get("has_purchases") else None,
        "offer_segment": p.get("offer_segment", "بدون مشتريات"),
        "is_lapsed": bool(p.get("is_lapsed")), "status_state": p.get("status_state"),
        "rfm_segment": p.get("rfm_segment"), "rfm_code": p.get("rfm_code"),
        "days_since_last_order": p.get("days_since_last_order"),
    })
    (DOCS / "data" / "c" / f"{p['user_id'].upper()}.json").write_text(dump(p), encoding="utf-8")
(DOCS / "data" / "customers.json").write_text(dump(rows), encoding="utf-8")
(DOCS / "data" / "filters.json").write_text(dump({
    "cities": sorted({r["city"] for r in rows}), "user_types": sorted({r["user_type"] for r in rows}),
    "segments": sorted({r["offer_segment"] for r in rows}),
}), encoding="utf-8")

# الصفحة: نفس الـ HTML بس بمسارات عادية بدل Flask
html = (WEB / "templates" / "index.html").read_text(encoding="utf-8")
html = re.sub(r"\{\{ url_for\('static', filename='([^']+)'\) \}\}", r"static/\1", html)
(DOCS / "index.html").write_text(html, encoding="utf-8")
shutil.copy(WEB / "static" / "style.css", DOCS / "static" / "style.css")

# الـ JS: نفس الملف، بس دالة api بتقرأ من ملفات JSON وتعمل الفلترة في المتصفح
js = (WEB / "static" / "app.js").read_text(encoding="utf-8")
STATIC_API = r'''
const _cache = {};
async function _json(p) {
  if (!_cache[p]) {
    const res = await fetch(p);
    if (!res.ok) throw new Error("الملف مش موجود");
    _cache[p] = await res.json();
  }
  return _cache[p];
}
async function api(path) {
  if (path === "/api/overview") return _json("data/overview.json");
  if (path === "/api/filters") return _json("data/filters.json");
  const m = path.match(/^\/api\/customers\/(.+)$/);
  if (m) {
    try { return await _json(`data/c/${decodeURIComponent(m[1]).toUpperCase()}.json`); }
    catch (e) { throw new Error(`العميل ${decodeURIComponent(m[1])} مش موجود`); }
  }
  if (path.startsWith("/api/customers")) {
    const a = new URLSearchParams(path.split("?")[1] || "");
    const q = (a.get("q") || "").trim().toLowerCase();
    let rows = (await _json("data/customers.json")).filter((p) =>
      (!q || p.user_id.toLowerCase().includes(q)) && (!a.get("city") || p.city === a.get("city")) &&
      (!a.get("user_type") || p.user_type === a.get("user_type")) && (!a.get("status") || p.status_state === a.get("status")) &&
      (!a.get("rfm") || p.rfm_segment === a.get("rfm")));
    let sort = a.get("sort") || "total_spend";
    if (!["total_spend", "orders_delivered", "days_since_last_order", "user_id"].includes(sort)) sort = "total_spend";
    const desc = sort === "total_spend" || sort === "orders_delivered";
    const cmp = (x, y) => (typeof x[sort] === "string" ? x[sort].localeCompare(y[sort]) : x[sort] - y[sort]) * (desc ? -1 : 1);
    rows = [...rows.filter((r) => r[sort] != null).sort(cmp), ...rows.filter((r) => r[sort] == null)];
    const limit = Math.max(1, Math.min(parseInt(a.get("limit") || "50", 10) || 50, 200));
    return { total: rows.length, customers: rows.slice(0, limit) };
  }
  throw new Error("مسار غير معروف");
}
'''
pat = re.compile(r"async function api\(path\) \{.*?\n\}\n", re.S)
assert pat.search(js), "مش لاقية دالة api في app.js"
js = pat.sub(lambda _: STATIC_API.lstrip("\n"), js, count=1)
(DOCS / "static" / "app.js").write_text(js, encoding="utf-8")
(DOCS / ".nojekyll").write_text("", encoding="utf-8")

size = sum(f.stat().st_size for f in DOCS.rglob("*") if f.is_file()) / 1e6
print(f"تمام: docs/ جاهز ({size:.1f} MB، {len(rows)} عميل)")
