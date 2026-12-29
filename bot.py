"""Silver Raven Options: a conservative live paper bot for predicted.gg.

Race: make.fun predicted-options-all-week-01 (options only, five NYSE
sessions). Scoring is annualized MPPM(gamma=10) over the session
splits, which punishes variance hard and pays only above the cash
floor (MPPM > 0). A far-out-of-the-money option is a lottery ticket
and gamma=10 hates it; the steady end of the options book is the
opposite corner:

- Deep in-the-money long calls on modest-priced underlyings (spot
  roughly $20-$120), strike near 88% of spot, expiry at least six
  weeks out. Delta is close to 1, theta is small, and one contract
  costs only a few hundred dollars of premium, so a handful of
  contracts is a low-single-digit-percent equity exposure that
  tracks a diversified basket of large caps.
- One new contract per session (two sessions per NYSE day), never
  averaging down, at most eight contracts held. Buying across the
  week spreads fills over sessions instead of bunching them.
- On the final session day (2027-01-04) every contract is sold in
  its own order before the close, so no position takes expiry or
  overnight risk past the race window and the fill count clears
  the 10-fill minimum with room to spare.
- A closed market (weekend, holiday, early close) is a quiet no-op
  session, not an error.
- Every race order is tagged client_order_id mf1.<commit8>.<n>.

The API key comes from CT_API_KEY or a key file outside the repo
(CT_KEY_FILE); state lives outside the repo too (CT_STATE_FILE), so
the submitted commit never changes during the race.
"""

import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://predicted.gg"
CANDIDATES = ("INTC", "AMD", "XOM", "JPM", "WMT", "AAPL", "MSFT", "NVDA")
MAX_HELD = 8
MAX_PREMIUM_USD = 1200.0      # estimated intrinsic value cap per contract
STRIKE_FRACTION = 0.88        # deep in the money
EXPIRY_MIN = "2027-02-01"     # at least ~6 weeks out: small theta
EXPIRY_MAX = "2027-03-31"
FINAL_DAY = "2027-01-04"      # last NYSE session of the race window


def api_key() -> str:
    key = os.environ.get("CT_API_KEY", "").strip()
    if key:
        return key
    key_file = os.environ.get("CT_KEY_FILE", "")
    if key_file:
        return json.loads(Path(key_file).read_text())["api_key"]
    raise SystemExit("set CT_API_KEY or CT_KEY_FILE (key file outside the repo)")


def call(method: str, path: str, key: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        API + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as err:
        payload = err.read().decode(errors="replace")
        raise SystemExit(f"{method} {path} -> HTTP {err.code}: {payload}") from err


def load_state() -> dict:
    path = Path(os.environ.get("CT_STATE_FILE", "bot-state.json"))
    if path.exists():
        return json.loads(path.read_text())
    return {"n": 0}


def save_state(state: dict) -> None:
    Path(os.environ.get("CT_STATE_FILE", "bot-state.json")).write_text(
        json.dumps(state, indent=1)
    )


def next_tag(state: dict) -> str:
    commit8 = os.environ.get("CT_COMMIT8", "").strip()
    if len(commit8) != 8:
        raise SystemExit("set CT_COMMIT8 to the first 8 chars of the repo commit")
    state["n"] += 1
    return f"mf1.{commit8}.{state['n']}"


def place(key: str, state: dict, **order) -> dict | None:
    order["client_order_id"] = next_tag(state)
    try:
        result = call("POST", "/v1/orders", key, order)
    except SystemExit as exc:
        if "session_closed" in str(exc) or "extended_hours" in str(exc):
            print(f"market closed, skipping: {order['side']} {order['symbol']}")
            save_state(state)
            return None
        raise
    save_state(state)
    print(json.dumps({"sent": order, "answer": result}, default=str)[:2000])
    return result


def spot_price(key: str, ticker: str) -> float | None:
    # Instruments carry no price; the public asset price history (last
    # point of the 1d window) is the bot's own market data source.
    try:
        data = call("GET", f"/v1/assets/stock/{ticker.lower()}/prices?window=1d", key)
    except SystemExit:
        return None
    points = data.get("points") or []
    if points:
        try:
            return float(points[-1]["price"])
        except (KeyError, TypeError, ValueError):
            return None
    return None


def deep_itm_call(key: str, ticker: str, spot: float) -> dict | None:
    """Highest-strike call at or below STRIKE_FRACTION of spot, in the
    expiry window, whose intrinsic value fits the premium cap."""
    target = spot * STRIKE_FRACTION
    best = None
    cursor = None
    for _ in range(40):
        path = (
            f"/v1/instruments?instrument_type=option&underlying={ticker}&limit=500"
        )
        if cursor:
            path += f"&cursor={urllib.parse.quote(cursor)}"
        data = call("GET", path, key)
        items = data.get("items") or []
        expiries = [str(i.get("expiration", "")) for i in items]
        for inst in items:
            if inst.get("option_type") != "call":
                continue
            expiry = str(inst.get("expiration", ""))
            if not (EXPIRY_MIN <= expiry <= EXPIRY_MAX):
                continue
            try:
                strike = float(inst["strike"])
            except (KeyError, TypeError, ValueError):
                continue
            if strike > target:
                continue
            if (spot - strike) * 100 > MAX_PREMIUM_USD:
                continue
            # Earliest expiry in window, then highest strike: the
            # cheapest deep-ITM contract that still has small theta.
            if (
                best is None
                or expiry < best[0]
                or (expiry == best[0] and strike > best[1])
            ):
                best = (expiry, strike, inst)
        cursor = data.get("next_cursor")
        if not cursor or (expiries and min(expiries) > EXPIRY_MAX):
            break
    return best[2] if best else None


def main() -> None:
    key = api_key()
    state = load_state()
    account = call("GET", "/v1/account", key)
    equity = float(account.get("equity") or account.get("cash") or 0)
    positions = call("GET", "/v1/positions", key)
    held = [
        p for p in (positions.get("positions") or positions.get("items") or [])
        if float(p.get("qty") or p.get("quantity") or 0) != 0
    ]
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    print(f"equity={equity} held={len(held)} utc_date={today}")

    if today >= FINAL_DAY:
        # Final session: sell every contract in its own order.
        for pos in held:
            qty = float(pos.get("qty") or pos.get("quantity") or 0)
            place(
                key, state,
                symbol=pos["symbol"], asset_class="option",
                side="sell" if qty > 0 else "buy",
                qty=str(abs(qty)), type="market", time_in_force="gtc",
                position_effect="close",
            )
            time.sleep(2)
        save_state(state)
        return

    if len(held) >= MAX_HELD:
        print("book full; holding")
        save_state(state)
        return

    held_underlyings = {
        "".join(ch for ch in str(p["symbol"]) if ch.isalpha())[:4] for p in held
    }
    for ticker in CANDIDATES:
        if ticker in held_underlyings:
            continue
        spot = spot_price(key, ticker)
        if spot is None or not (20 <= spot <= 160):
            print(f"{ticker}: spot {spot} outside band, skipping")
            continue
        inst = deep_itm_call(key, ticker, spot)
        if inst is None:
            print(f"{ticker}: no deep-ITM call in window, skipping")
            continue
        print(
            f"buying {inst['symbol']} expiry={inst['expiration']} "
            f"strike={inst['strike']} spot={spot}"
        )
        place(
            key, state,
            symbol=inst["symbol"], asset_class="option", side="buy",
            qty="1", type="market", time_in_force="gtc",
            position_effect="open",
        )
        break
    save_state(state)


if __name__ == "__main__":
    sys.exit(main())
