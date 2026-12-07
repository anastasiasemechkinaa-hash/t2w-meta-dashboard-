"""JEDNORAZOWO, uruchamia Anastasiia u siebie w Terminalu (nie w czacie):
   export OLX_CLIENT_ID=...  OLX_CLIENT_SECRET=...
   python3 olx/olx_token.py            -> wypisze link do zgody OLX (tylko odczyt)
   python3 olx/olx_token.py <KOD>      -> wypisze refresh token do wklejenia w GitHub Secrets (OLX_REFRESH_TOKEN)
"""
import json, os, sys, urllib.request, urllib.parse, secrets
CID, SEC = os.environ.get("OLX_CLIENT_ID"), os.environ.get("OLX_CLIENT_SECRET")
REDIRECT = "https://anastasiasemechkinaa-hash.github.io/t2w-meta-dashboard-/olx.html"
if not CID: sys.exit("Ustaw najpierw: export OLX_CLIENT_ID=... OLX_CLIENT_SECRET=...")
if len(sys.argv) < 2:
    q = urllib.parse.urlencode({"client_id": CID, "response_type": "code", "scope": "v2 read", "state": secrets.token_hex(8), "redirect_uri": REDIRECT})
    print("Otwórz w przeglądarce i zatwierdź:\nhttps://www.olx.pl/oauth/authorize/?" + q); sys.exit()
body = {"grant_type": "authorization_code", "client_id": CID, "client_secret": SEC, "code": sys.argv[1], "scope": "v2 read", "redirect_uri": REDIRECT}
r = urllib.request.Request("https://www.olx.pl/api/open/oauth/token", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
t = json.load(urllib.request.urlopen(r, timeout=30))
print("Zakres:", t.get("scope"))
if "write" in (t.get("scope") or ""): print("UWAGA: token ma 'write' – nie wklejaj go, daj znać Claude.")
else: print("Skopiuj ten refresh token do GitHub Secrets jako OLX_REFRESH_TOKEN:\n" + t["refresh_token"])
