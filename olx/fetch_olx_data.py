"""Pobiera ogłoszenia OLX i ich statystyki (TYLKO odczyt, scope „v2 read”) -> olx_data.json.
Sekrety z GitHub Actions: OLX_CLIENT_ID, OLX_CLIENT_SECRET, OLX_REFRESH_TOKEN.
Nowy refresh_token zapisuje do pliku new_refresh_token.txt (workflow zapisuje go z powrotem do sekretu)."""
import json, os, urllib.request, datetime
API = "https://www.olx.pl/api"
def post(url, body):
    r = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=30))
def get(path, tok):
    r = urllib.request.Request(API + "/partner" + path, headers={"Authorization": "Bearer " + tok, "Version": "2.0"})
    return json.load(urllib.request.urlopen(r, timeout=30))
t = post(API + "/open/oauth/token", {"grant_type": "refresh_token", "client_id": os.environ["OLX_CLIENT_ID"],
          "client_secret": os.environ["OLX_CLIENT_SECRET"], "refresh_token": os.environ["OLX_REFRESH_TOKEN"]})
tok = t["access_token"]
if t.get("refresh_token") and t["refresh_token"] != os.environ["OLX_REFRESH_TOKEN"]:
    open("new_refresh_token.txt", "w").write(t["refresh_token"])
ads, off = [], 0
while True:
    d = get(f"/adverts?offset={off}&limit=50", tok).get("data", [])
    ads += d
    if len(d) < 50: break
    off += 50
out = []
for a in ads:
    st = {}
    try: st = get(f"/adverts/{a['id']}/statistics", tok).get("data", {})
    except Exception as e: st = {"error": str(e)[:100]}
    # aplikacje = rozmowy (wiadomości / CV) przy ogłoszeniu; liczymy tylko ilość, treści nie zapisujemy
    apl = 0
    try:
        o2 = 0
        while True:
            th = get(f"/threads?advert_id={a['id']}&offset={o2}&limit=50", tok)
            th = th.get("data", th) if isinstance(th, dict) else th
            apl += len(th or [])
            if len(th or []) < 50: break
            o2 += 50
    except Exception: apl = None
    out.append({"applications": apl, "id": a.get("id"), "title": a.get("title"), "status": a.get("status"), "url": a.get("url"),
                "created_at": a.get("created_at"), "valid_to": a.get("valid_to"),
                "views": st.get("advert_views"), "phone_views": st.get("phone_views"), "observers": st.get("users_observing", st.get("observers"))})
json.dump({"updated": datetime.datetime.utcnow().isoformat() + "Z", "adverts": out}, open("olx_data.json", "w"), ensure_ascii=False, indent=1)
print(f"OK: {len(out)} ogłoszeń")
# historia dzienna (do porównań miesięcznych, np. Meta vs OLX)
try: hist = json.load(open("olx_history.json"))
except Exception: hist = {}
dzien = datetime.datetime.utcnow().strftime("%Y-%m-%d")
hist[dzien] = {str(a["id"]): {"t": a["title"], "s": a["status"], "v": a["views"], "a": a["applications"], "p": a["phone_views"], "o": a["observers"]}
               for a in out if a["status"] in ("active", "limited", "moderated", "new", "unpaid") or a["applications"] or a["views"]}
json.dump(hist, open("olx_history.json", "w"), ensure_ascii=False, indent=0)
