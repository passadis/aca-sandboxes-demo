#!/usr/bin/env bash
# Smoke test for demo-bookings-small. Starts the site if it isn't running and leaves it running.
# Prints "SMOKE OK" only if: page loads, room count matches config, availability works,
# and one natural-language booking round trip through the assistant produces a confirmed booking.
set -uo pipefail
# Non-secret runtime settings (Foundry resource name, placeholder token) written by the orchestrator.
[ -f /app/builder.env ] && { set -a; . /app/builder.env; set +a; }
mkdir -p /work
cd /app/site
PORT=8080
BASE="http://127.0.0.1:$PORT"
fail() { echo "SMOKE FAIL: $*"; exit 1; }

if ! curl -sf -m 3 "$BASE/healthz" >/dev/null; then
  (nohup /opt/site-venv/bin/python -m uvicorn server:app --host 0.0.0.0 --port $PORT > /work/site.log 2>&1 &)
  for i in $(seq 1 30); do curl -sf -m 2 "$BASE/healthz" >/dev/null && break; sleep 1; done
fi
curl -sf -m 5 "$BASE/healthz" >/dev/null || { tail -20 /work/site.log; fail "server did not start"; }

code=$(curl -s -o /dev/null -w '%{http_code}' "$BASE/")
[ "$code" = "200" ] || fail "GET / returned $code"

want=$(python3 -c "import json; print(json.load(open('config.json'))['rooms'])")
got=$(curl -sf "$BASE/api/rooms" | python3 -c "import json,sys; print(len(json.load(sys.stdin)))")
[ "$want" = "$got" ] || fail "rooms: config says $want, site serves $got"

# Front-end JS must parse (B10). Node is baked into the pack snapshot; skip with a note if it's missing.
if command -v node >/dev/null 2>&1; then
  for f in static/*.js; do node --check "$f" || fail "JS syntax error in $f"; done
  # Syntax isn't enough: run the page script's startup against this server (catches load-time crashes).
  node /app/jscheck.mjs "$BASE" static/app.js || fail "the page script crashes when it loads (see JS runtime error above)"
else
  echo "note: node not found, JS syntax check skipped"
fi

# House rules and perks (B9): config.json must carry exactly what the human confirmed, every perk must
# match at least one room, and the site (code, not the model) must attach each perk to a qualifying stay.
python3 - "$BASE" <<'PY' || fail "house rules / perks check"
import datetime as dt, json, os, sys, urllib.parse, urllib.request
base = sys.argv[1]
cfg = json.load(open("config.json", encoding="utf-8")).get("assistant") or {}
full = json.load(open("config.json", encoding="utf-8"))
if os.path.exists("/work/spec.json"):
    spec = json.load(open("/work/spec.json", encoding="utf-8"))
    for k in ("house_rules", "perks"):
        if spec.get(k, []) != cfg.get(k, []):
            sys.exit(f"config.json assistant.{k} differs from the confirmed spec")
    # Features are exactly what the human confirmed: nothing unrequested stays switched on.
    if set(full.get("features", [])) != set(spec.get("features", [])):
        sys.exit(f"config.json features {sorted(full.get('features', []))} != confirmed {sorted(spec.get('features', []))}")
get = lambda path, **q: json.load(urllib.request.urlopen(f"{base}{path}?{urllib.parse.urlencode(q)}", timeout=10))
rooms = get("/api/rooms")
# Spa & extras (feature spa-upsell): 3-8 add-ons, priced by code.
if "spa-upsell" in full.get("features", []):
    addons = get("/api/addons")
    if not 3 <= len(addons) <= 8:
        sys.exit(f"spa-upsell needs 3-8 valid add-ons, site serves {len(addons)} (check ids, prices, units)")
    a = addons[0]
    ci0, co0 = dt.date.today() + dt.timedelta(days=50), dt.date.today() + dt.timedelta(days=53)
    q = get("/api/quote", room_id=rooms[0]["id"], check_in=ci0.isoformat(), check_out=co0.isoformat(), guests=2, addons=a["id"])
    mult = {"per_stay": 1, "per_person": 2, "per_night": 3, "per_person_night": 6}[a["unit"]]
    if abs(q["total"] - (3 * rooms[0]["price"] + mult * a["price"])) > 0.01:
        sys.exit(f"add-on pricing wrong: {q}")
    print("addons ok:", len(addons), "priced", a["id"], "->", q["total"])
# Dining tips (feature dining-tips): live rows from SharePoint via MCP, whitelisted columns only (no PII).
if "dining-tips" in full.get("features", []) and not os.environ.get("DINING_MCP_URL"):
    # Optional feature: no MCP source in this environment. Fine for the template bake; a build whose confirmed
    # spec asked for dining must have a source (the orchestrator hides the feature when none is configured).
    if os.path.exists("/work/spec.json"):
        sys.exit("dining-tips requested but no SharePoint MCP source is configured (DINING_MCP)")
    print("note: dining-tips has no MCP source here, check skipped")
elif "dining-tips" in full.get("features", []):
    rows = get("/api/restaurants")
    if not rows:
        sys.exit(f"dining-tips: no restaurants from the MCP server (healthz: {get('/healthz').get('dining')})")
    for r in rows:
        if set(r) != {"name", "rating", "cuisine", "price", "distance"} or "@" in json.dumps(r):
            sys.exit(f"dining-tips: unexpected fields or PII in {r}")
    print("dining ok:", len(rows), "restaurants, e.g.", rows[0]["name"])
ci = dt.date.today() + dt.timedelta(days=40)
for p in cfg.get("perks", []):
    kw = p.get("room_keyword", "").lower()
    match = [r for r in rooms if not kw or kw in r["name"].lower()]
    if not match:
        sys.exit(f"perk '{p['title']}': no room name contains '{p['room_keyword']}'")
    co = ci + dt.timedelta(days=max(1, p.get("min_nights", 0)))
    q = get("/api/quote", room_id=match[0]["id"], check_in=ci.isoformat(), check_out=co.isoformat())
    if p["title"] not in q["perks"]:
        sys.exit(f"perk '{p['title']}' not applied to {match[0]['id']}: {q}")
    print("perk ok:", p["title"], "->", match[0]["id"])
PY

CI=$(date -d "+10 days" +%F); CO=$(date -d "+12 days" +%F)
curl -sf "$BASE/api/availability?check_in=$CI&check_out=$CO&guests=2" | python3 -c "import json,sys; assert isinstance(json.load(sys.stdin), list)" \
  || fail "availability endpoint"

ROOM=$(curl -sf "$BASE/api/availability?check_in=$CI&check_out=$CO&guests=2" | python3 -c "import json,sys; print(json.load(sys.stdin)[0])")
ADDON=$(curl -sf "$BASE/api/addons" | python3 -c "import json,sys; a=json.load(sys.stdin); print(a[0]['id'] if a else '')")
EXTRA=""; [ -n "$ADDON" ] && EXTRA=" Also add the extra $ADDON to the booking, I accept it."
MSG="Please book room $ROOM for 2 guests, check-in $CI, check-out $CO, guest name Alex Demo.$EXTRA I confirm all details, book it now."
RES=$(curl -s -m 120 -X POST "$BASE/api/chat" -H 'Content-Type: application/json' \
  -d "{\"messages\":[{\"role\":\"user\",\"content\":\"$MSG\"}],\"lang\":\"en\"}")
# Normally the request must produce a confirmed booking. A concierge-only demo may have a human-confirmed house
# rule against chat bookings: then a polite answer without a booking also passes (any booking is still checked).
NO_BOOK=$(python3 -c "
import json,re; rules=json.load(open('config.json')).get('assistant',{}).get('house_rules',[])
print(1 if any(re.search(r'\b(not|no|never|don.t|without)\b.*\b(book|reserv)', r, re.I) for r in rules) else '')")
echo "$RES" | python3 -c "
import json,sys; d=json.load(sys.stdin); b=d.get('booking')
if not b and '$NO_BOOK' and len((d.get('reply') or '').strip()) > 20:
    print('no chat booking, per house rule; replied:', d['reply'][:80]); sys.exit(0)
assert b and b['room_id']=='$ROOM', d
assert not '$ADDON' or [x['id'] for x in b.get('addons', [])] == ['$ADDON'], ('add-on not booked', b)
print('booking', b['ref'], b['room_id'], b['check_in'], '->', b['check_out'], [x['id'] for x in b.get('addons', [])], b['total'])" \
  || fail "natural-language booking round trip: $RES"

# One live "where should we eat" answer must name a restaurant from the list (and not invent one).
if [ -n "${DINING_MCP_URL:-}" ] && python3 -c "import json,sys; sys.exit(0 if 'dining-tips' in json.load(open('config.json'))['features'] else 1)"; then
  DRES=$(curl -s -m 120 -X POST "$BASE/api/chat" -H 'Content-Type: application/json' \
    -d '{"messages":[{"role":"user","content":"Where should we eat tonight? Give me your top pick."}],"lang":"en"}')
  NAMES=$(curl -sf "$BASE/api/restaurants")
  python3 -c "
import json,sys
d=json.loads(sys.argv[1]); names=[r['name'] for r in json.loads(sys.argv[2])]
hit=[n for n in names if n.lower() in (d.get('reply') or '').lower()]
assert hit and not d.get('booking'), d
print('dining answer ok: recommends', hit)" "$DRES" "$NAMES" || fail "dining recommendation: $DRES"
fi

# Leave a clean slate: restart the server so the smoke booking isn't visible to the customer.
for p in /proc/[0-9]*; do grep -qa "uvicorn" "$p/cmdline" 2>/dev/null && kill "${p#/proc/}" 2>/dev/null; done
sleep 1
(nohup /opt/site-venv/bin/python -m uvicorn server:app --host 0.0.0.0 --port $PORT > /work/site.log 2>&1 &)
for i in $(seq 1 30); do curl -sf -m 2 "$BASE/healthz" >/dev/null && break; sleep 1; done
echo "SMOKE OK"
