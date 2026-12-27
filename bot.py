#!/usr/bin/env python3
"""Calm Favorite Harvester — live paper bot for predicted-predictions-week-01.

Strategy (MPPM gamma=10: variance/left-skew heavily penalised, cash scores
slightly negative, paid places need MPPM > 0):
- Binary prediction markets are priced as probabilities in [0, 1].
- The favourite-longshot bias means near-certain outcomes (0.88-0.97) are
  typically slightly underpriced relative to longshots; harvesting them in
  small size earns a slow, low-variance drip toward resolution at 1.00.
- Sizing: 0.4% of equity per market, max 12 markets, max 5% total exposure.
  One full loss (favourite resolves against us) costs ~0.4% of equity,
  which the gamma=10 penalty can absorb; a week of resolutions at +3-12%
  per position on 5% exposure targets roughly +0.2-0.5% equity.
- Prices come from the public Polymarket gamma API (the venue behind the
  predicted.gg prediction instruments); orders are limit buys at the
  observed price on https://api.predicted.gg, tagged mf1.<commit8>.<n>.
- Exit: sell if the mark falls 12 points below entry (thesis broken),
  otherwise hold to resolution. No leverage, no shorting, paper only.

Credentials: CT_API_KEY env or a 0600 JSON file named by CT_CRED_FILE.
The key is never printed or committed.
"""
import json
import os
import time
import urllib.request
import urllib.error

BASE = "https://api.predicted.gg"
GAMMA = "https://gamma-api.polymarket.com"
HANDLE = "calm-favorite-harvester"
def _commit8():
    if os.environ.get("MF_COMMIT8"):
        return os.environ["MF_COMMIT8"]
    try:
        import subprocess
        out = subprocess.run(
            ["git", "-C", os.path.dirname(os.path.abspath(__file__)),
             "rev-parse", "--short=8", "HEAD"],
            capture_output=True, text=True, timeout=10).stdout.strip()
        return out or "00000000"
    except Exception:
        return "00000000"


COMMIT8 = _commit8()
STATE_FILE = os.environ.get("CT_STATE_FILE", os.path.expanduser(
    "~/workspace/makefun/predicted-predictions-week-01-work/private/bot-state.json"))

MIN_PRICE, MAX_PRICE = 0.88, 0.97
PER_MARKET_FRAC = 0.004
MAX_MARKETS = 12
MAX_EXPOSURE_FRAC = 0.05
STOP_DROP = 0.12
MIN_QTY = 5.0


def api_key():
    k = os.environ.get("CT_API_KEY")
    if k:
        return k
    path = os.environ.get("CT_CRED_FILE", os.path.expanduser(
        "~/workspace/makefun/predicted-predictions-week-01-work/private/predicted-credentials.json"))
    with open(path) as f:
        return json.load(f)["api_key"]


def call(method, path, body=None):
    # curl subprocess: the VM proxy truncates large urllib responses.
    import subprocess
    for attempt in range(4):
        cmd = ["curl", "-sS", "-m", "60", "-X", method,
               "-H", "Authorization: Bearer " + api_key(),
               "-H", "Content-Type: application/json",
               "-H", "User-Agent: calm-favorite-harvester/1.0",
               "-w", "\n%{http_code}", BASE + path]
        if body is not None:
            cmd += ["--data-binary", json.dumps(body)]
        try:
            out = subprocess.run(cmd, capture_output=True, text=True,
                                 timeout=90).stdout
            raw, _, code = out.rpartition("\n")
            return int(code), json.loads(raw) if raw else {}
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))


def gamma_markets(limit=200):
    import subprocess
    url = f"{GAMMA}/markets?active=true&closed=false&limit={limit}&order=volume24hr&ascending=false"
    for attempt in range(4):
        try:
            out = subprocess.run(
                ["curl", "-sS", "-m", "60", "-H",
                 "User-Agent: calm-favorite-harvester/1.0", url],
                capture_output=True, text=True, timeout=90).stdout
            return json.loads(out)
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))


def instruments():
    out, cursor = [], None
    for _ in range(40):
        path = "/v1/instruments?asset_class=prediction&limit=50"
        if cursor:
            path += "&cursor=" + cursor
        status, page = call("GET", path)
        if status != 200:
            break
        out.extend(page.get("items", []))
        cursor = page.get("next_cursor")
        if not page.get("has_more") or not cursor:
            break
    return out


def norm(text):
    return "".join(c.lower() if c.isalnum() else " " for c in text).split()


def match_prices(markets, insts):
    """Map predicted.gg symbol -> gamma price via question/outcome matching."""
    by_name = {}
    for inst in insts:
        if inst.get("tradable") and inst.get("resolution_status") == "open":
            by_name.setdefault(" ".join(norm(inst["name"])), {})[
                inst.get("outcome_side", "")] = inst
    priced = []
    for m in markets:
        q = " ".join(norm(m.get("question", "")))
        sides = by_name.get(q)
        if not sides:
            continue
        try:
            outcomes = json.loads(m.get("outcomes") or "[]")
            prices = [float(p) for p in json.loads(m.get("outcomePrices") or "[]")]
        except Exception:
            continue
        for outcome, price in zip(outcomes, prices):
            inst = sides.get(outcome.lower())
            if inst:
                inc = float(inst.get("price_increment") or 0.001)
                priced.append((inst["symbol"], price, m.get("question", ""), inc))
    return priced


def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {"counter": 0, "entries": {}}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), mode=0o700, exist_ok=True)
    fd = os.open(STATE_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(state, f, indent=1)


def next_tag(state):
    state["counter"] += 1
    return f"mf1.{COMMIT8}.{state['counter']}"


def run_once(dry=False):
    state = load_state()
    status, account = call("GET", "/v1/account")
    equity = float(account.get("equity", 100000))
    status, pos = call("GET", "/v1/positions")
    positions = pos.get("items", pos if isinstance(pos, list) else [])
    held = {p["symbol"]: p for p in positions if float(p.get("qty", 0)) != 0}
    exposure = sum(abs(float(p.get("qty", 0))) * float(p.get("avg_cost", 0) or 0)
                   for p in held.values())
    priced = match_prices(gamma_markets(), instruments())
    # one row per symbol: duplicate gamma questions must not double-buy
    seen, deduped = set(), []
    for row in priced:
        if row[0] not in seen:
            seen.add(row[0])
            deduped.append(row)
    priced = deduped
    price_of = {s: p for s, p, _, _ in priced}
    inc_of = {s: inc for s, _, _, inc in priced}
    # symbols with a resting order count as held: never double-buy
    status, open_orders = call("GET", "/v1/orders?status=open&limit=100")
    for o in open_orders.get("items", []):
        if o.get("asset_class") == "prediction" and o.get("side") == "buy":
            held.setdefault(o["symbol"], {"qty": "0", "avg_cost": "0"})
    print(f"equity={equity:.2f} held={len(held)} exposure={exposure:.2f} "
          f"priced={len(priced)}")

    # exits first: thesis broken (real positions only, never resting orders)
    import math
    for symbol, p in list(held.items()):
        qty = abs(float(p.get("qty", 0) or 0))
        if qty <= 0:
            continue
        mark = price_of.get(symbol)
        entry = state["entries"].get(symbol, {}).get("price")
        if mark is not None and entry and mark < entry - STOP_DROP:
            inc = inc_of.get(symbol, 0.001)
            limit = max(inc, math.floor((mark - 0.01) / inc + 1e-9) * inc)
            print(f"EXIT {symbol} mark={mark:.3f} entry={entry:.3f} qty={qty}")
            if not dry:
                s, r = call("POST", "/v1/orders", {
                    "client_order_id": next_tag(state), "symbol": symbol,
                    "asset_class": "prediction", "side": "sell", "type": "limit",
                    "qty": f"{qty:.2f}", "limit_price": f"{limit:.4f}",
                    "time_in_force": "gtc"})
                print(" sell", s, json.dumps(r)[:200])
                if s in (200, 201, 202):
                    state["entries"].pop(symbol, None)

    # entries: favourites in band, cheapest carry first (highest price)
    candidates = sorted(
        [(s, p, q, inc) for s, p, q, inc in priced
         if MIN_PRICE <= p <= MAX_PRICE and s not in held],
        key=lambda t: -t[1])
    budget = equity * PER_MARKET_FRAC
    for symbol, price, question, inc in candidates:
        if symbol in held:
            continue
        # limit price rounded up to the instrument's price increment
        price = min(0.99, math.ceil(price / inc - 1e-9) * inc)
        if len(held) >= MAX_MARKETS:
            break
        if exposure + budget > equity * MAX_EXPOSURE_FRAC:
            break
        qty = max(MIN_QTY, round(budget / price, 2))
        print(f"BUY {symbol} price={price:.3f} qty={qty} :: {question[:70]}")
        if dry:
            held[symbol] = {}
            exposure += budget
            continue
        s, r = call("POST", "/v1/orders", {
            "client_order_id": next_tag(state), "symbol": symbol,
            "asset_class": "prediction", "side": "buy", "type": "limit",
            "qty": f"{qty:.2f}", "limit_price": f"{price:.4f}",
            "time_in_force": "gtc"})
        print(" buy", s, json.dumps(r)[:300])
        if s in (200, 201, 202):
            state["entries"][symbol] = {"price": price, "qty": qty,
                                        "at": int(time.time())}
            held[symbol] = {}
            exposure += budget
    save_state(state)
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(run_once(dry="--dry" in sys.argv))
