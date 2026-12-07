"""Solana Lens - Backend server powered by CoinGecko Analyst/Pro API & Solana Mainnet RPC."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from analytics_engine import (
    analyze_corporate_treasuries,
    analyze_launchpad_cohorts,
    analyze_narrative_rotation,
    analyze_token_story,
    build_solana_memo_transaction,
    generate_data_story,
    safe_float,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
WSOL_MINT = "So11111111111111111111111111111111111111112"
SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
SPL_TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"

LAUNCHPAD_DEXES = [
    "pumpswap",
    "raydium-launchlab",
    "meteora-dbc",
    "raydium",
    "orca",
    "meteora",
]

PRESET_TOKENS = [
    {"symbol": "JUP", "name": "Jupiter", "mint": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"},
    {"symbol": "BONK", "name": "Bonk", "mint": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"},
    {"symbol": "RAY", "name": "Raydium", "mint": "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R"},
    {"symbol": "PYTH", "name": "Pyth Network", "mint": "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3"},
    {"symbol": "WIF", "name": "dogwifhat", "mint": "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm"},
    {"symbol": "PENGU", "name": "Pudgy Penguins", "mint": "2zMMhcVQEXDtdE6vsFS7S7D5oUodfJHE8vd1gnBouauv"},
]

_CACHE: dict[str, tuple[float, Any]] = {}


def load_env_file() -> None:
    """Load key=value pairs from .env if present without overriding existing env vars."""
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip())


def cg_config() -> tuple[str, str, dict[str, str]]:
    """Resolve CoinGecko core base, onchain base, and auth headers."""
    api_key = os.environ.get("COINGECKO_API_KEY", "").strip()
    tier = os.environ.get("COINGECKO_API_TIER", "pro").strip().lower()
    headers = {"Accept": "application/json", "User-Agent": "SolanaLens/1.0"}
    if api_key and tier == "pro":
        headers["x-cg-pro-api-key"] = api_key
        return "https://pro-api.coingecko.com/api/v3", "https://pro-api.coingecko.com/api/v3/onchain", headers
    if api_key:
        headers["x-cg-demo-api-key"] = api_key
        return "https://api.coingecko.com/api/v3", "https://api.coingecko.com/api/v3/onchain", headers
    return "https://api.coingecko.com/api/v3", "https://api.geckoterminal.com/api/v2", headers


def fetch_json(url: str, headers: dict[str, str] | None = None, payload: dict | None = None, timeout: int = 18) -> Any:
    """Perform an HTTP GET or POST JSON request."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req_headers = dict(headers or {})
    if payload is not None:
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST" if payload else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def safe_fetch(url: str, headers: dict[str, str], default: Any = None) -> Any:
    """Fetch JSON safely, returning default on HTTP or network failure."""
    try:
        return fetch_json(url, headers=headers)
    except Exception:
        return default


def cached_get(key: str, ttl_seconds: int, loader) -> Any:
    """Simple TTL cache wrapper."""
    now = time.time()
    hit = _CACHE.get(key)
    if hit and (now - hit[0]) < ttl_seconds:
        return hit[1]
    val = loader()
    _CACHE[key] = (now, val)
    return val


def solana_rpc(method: str, params: list[Any]) -> Any:
    """Execute a Solana Mainnet JSON-RPC request."""
    rpc_url = os.environ.get("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com").strip()
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    resp = fetch_json(rpc_url, headers={"User-Agent": "SolanaLens/1.0"}, payload=body, timeout=18)
    if "error" in resp:
        raise RuntimeError(resp["error"].get("message") or str(resp["error"]))
    return resp.get("result")


def build_observatory_data() -> dict[str, Any]:
    """Fetch and synthesize macro, corporate treasuries, narrative rotation, and launchpad survival."""
    core_base, onchain_base, headers = cg_config()

    urls = {
        "sol_chart": f"{core_base}/coins/solana/market_chart?vs_currency=usd&days=30&interval=daily",
        "sol_eco": f"{core_base}/coins/markets?vs_currency=usd&category=solana-ecosystem&order=market_cap_desc&per_page=12&page=1&sparkline=true&price_change_percentage=24h,7d",
        "categories": f"{core_base}/coins/categories?order=market_cap_desc",
        "treasury": f"{core_base}/companies/public_treasury/solana",
        "new_pools": f"{onchain_base}/networks/solana/new_pools?page=1",
    }
    for dex in LAUNCHPAD_DEXES:
        urls[f"dex:{dex}"] = (
            f"{onchain_base}/pools/megafilter?networks=solana&dexes={urllib.parse.quote(dex)}"
            f"&sort=h24_volume_usd_desc&page=1"
        )

    results: dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {name: pool.submit(safe_fetch, url, headers, {}) for name, url in urls.items()}
        for name, fut in futures.items():
            results[name] = fut.result()

    sol_chart_raw = results.get("sol_chart") or {}
    prices = sol_chart_raw.get("prices") or []
    volumes = sol_chart_raw.get("total_volumes") or []
    sol_series = []
    for idx, pt in enumerate(prices):
        if not isinstance(pt, list) or len(pt) < 2:
            continue
        vol = volumes[idx][1] if idx < len(volumes) and isinstance(volumes[idx], list) and len(volumes[idx]) >= 2 else 0.0
        sol_series.append({"ts": int(pt[0]), "price_usd": round(safe_float(pt[1]), 2), "volume_usd": round(safe_float(vol), 2)})

    sol_eco_raw = results.get("sol_eco") or []
    sol_coin = next((c for c in sol_eco_raw if c.get("id") == "solana"), None)
    sol_price = safe_float((sol_coin or {}).get("current_price")) or (sol_series[-1]["price_usd"] if sol_series else 0.0)
    sol_chg24 = safe_float((sol_coin or {}).get("price_change_percentage_24h"))
    sol_mcap = safe_float((sol_coin or {}).get("market_cap"))

    sol_macro = {
        "price_usd": round(sol_price, 2),
        "change_24h_pct": round(sol_chg24, 2),
        "market_cap_usd": round(sol_mcap, 2),
        "series_30d": sol_series,
    }

    ecosystem_leaders = [
        {
            "id": c.get("id"),
            "symbol": (c.get("symbol") or "").upper(),
            "name": c.get("name"),
            "image": c.get("image"),
            "price_usd": safe_float(c.get("current_price")),
            "market_cap_usd": round(safe_float(c.get("market_cap")), 2),
            "fdv_usd": round(safe_float(c.get("fully_diluted_valuation")), 2),
            "fdv_mcap_ratio": round(
                safe_float(c.get("fully_diluted_valuation")) / safe_float(c.get("market_cap")), 2
            )
            if safe_float(c.get("market_cap")) > 0 and safe_float(c.get("fully_diluted_valuation")) > 0
            else 1.0,
            "volume_24h_usd": round(safe_float(c.get("total_volume")), 2),
            "change_24h_pct": round(safe_float(c.get("price_change_percentage_24h_in_currency") or c.get("price_change_percentage_24h")), 2),
            "change_7d_pct": round(safe_float(c.get("price_change_percentage_7d_in_currency")), 2),
            "sparkline_7d": (c.get("sparkline_in_7d") or {}).get("price") or [],
        }
        for c in sol_eco_raw
    ]

    treasuries = analyze_corporate_treasuries(results.get("treasury") or {}, sol_price)
    categories_raw = results.get("categories") if isinstance(results.get("categories"), list) else []
    narratives = analyze_narrative_rotation(categories_raw)

    dex_map = {
        dex: (results.get(f"dex:{dex}") or {}).get("data") or []
        for dex in LAUNCHPAD_DEXES
    }
    new_pools_raw = (results.get("new_pools") or {}).get("data") or []
    cohorts = analyze_launchpad_cohorts(dex_map, new_pools_raw)
    story = generate_data_story(sol_macro, treasuries, narratives, cohorts)

    return {
        "sol_macro": sol_macro,
        "treasuries": treasuries,
        "narratives": narratives,
        "ecosystem_leaders": ecosystem_leaders,
        "cohorts": cohorts,
        "story": story,
        "presets": PRESET_TOKENS,
        "attribution": "Market & onchain data powered by CoinGecko API (coingecko.com)",
    }


def build_token_story(mint: str) -> dict[str, Any]:
    """Fetch token info, pools, 30d holders, top holders, and 30d daily OHLCV."""
    _, onchain_base, headers = cg_config()
    clean_mint = mint.strip()
    enc_mint = urllib.parse.quote(clean_mint, safe="")

    with ThreadPoolExecutor(max_workers=4) as pool:
        f_info = pool.submit(safe_fetch, f"{onchain_base}/networks/solana/tokens/{enc_mint}/info", headers, {})
        f_pools = pool.submit(safe_fetch, f"{onchain_base}/networks/solana/tokens/{enc_mint}/pools", headers, {})
        f_holders = pool.submit(safe_fetch, f"{onchain_base}/networks/solana/tokens/{enc_mint}/holders_chart?days=30", headers, {})
        f_top = pool.submit(safe_fetch, f"{onchain_base}/networks/solana/tokens/{enc_mint}/top_holders", headers, {})
        info_p = f_info.result() or {}
        pools_p = f_pools.result() or {}
        holders_p = f_holders.result() or {}
        top_p = f_top.result() or {}

    pools_list = pools_p.get("data") or []
    if not pools_list and not info_p.get("data"):
        raise ValueError(f"Token mint '{clean_mint}' not found on Solana onchain API.")

    top_pool_addr = ((pools_list[0].get("attributes") or {}).get("address")) if pools_list else None
    ohlcv_p = {}
    if top_pool_addr:
        ohlcv_p = safe_fetch(
            f"{onchain_base}/networks/solana/pools/{urllib.parse.quote(top_pool_addr, safe='')}/ohlcv/day?aggregate=1&limit=30",
            headers,
            {},
        ) or {}

    story = analyze_token_story(clean_mint, info_p, pools_p, holders_p, top_p, ohlcv_p)
    story["attribution"] = "Onchain token & holder data powered by CoinGecko API (coingecko.com)"
    return story


def audit_solana_wallet(address: str) -> dict[str, Any]:
    """Audit a Solana Mainnet wallet using RPC balances + CoinGecko token liquidity & holder trends."""
    addr = address.strip()
    if len(addr) < 32 or len(addr) > 44:
        raise ValueError("Invalid Solana wallet address.")

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_bal = pool.submit(solana_rpc, "getBalance", [addr, {"commitment": "confirmed"}])
        f_spl = pool.submit(
            solana_rpc,
            "getTokenAccountsByOwner",
            [addr, {"programId": SPL_TOKEN_PROGRAM}, {"encoding": "jsonParsed"}],
        )
        f_spl22 = pool.submit(
            solana_rpc,
            "getTokenAccountsByOwner",
            [addr, {"programId": SPL_TOKEN_2022_PROGRAM}, {"encoding": "jsonParsed"}],
        )
        lamports = (f_bal.result() or {}).get("value", 0)
        spl_accounts = (f_spl.result() or {}).get("value") or []
        spl22_accounts = (f_spl22.result() or {}).get("value") or []

    sol_balance = lamports / 1e9
    holdings_by_mint: dict[str, float] = {}
    for acc in spl_accounts + spl22_accounts:
        parsed = (((acc.get("account") or {}).get("data") or {}).get("parsed") or {}).get("info") or {}
        mint = parsed.get("mint")
        amount_ui = safe_float((parsed.get("tokenAmount") or {}).get("uiAmount"))
        if mint and amount_ui > 0:
            holdings_by_mint[mint] = holdings_by_mint.get(mint, 0.0) + amount_ui

    _, onchain_base, headers = cg_config()
    mints_to_price = [WSOL_MINT] + [m for m in holdings_by_mint if m != WSOL_MINT][:29]
    joined_mints = urllib.parse.quote(",".join(mints_to_price), safe=",")
    multi_resp = safe_fetch(f"{onchain_base}/networks/solana/tokens/multi/{joined_mints}", headers, {}) or {}
    token_meta = {
        ((item.get("attributes") or {}).get("address") or ""): (item.get("attributes") or {})
        for item in (multi_resp.get("data") or [])
    }

    sol_price = safe_float((token_meta.get(WSOL_MINT) or {}).get("price_usd"))
    positions: list[dict[str, Any]] = [
        {
            "symbol": "SOL",
            "name": "Solana Native",
            "mint": WSOL_MINT,
            "balance": round(sol_balance, 4),
            "price_usd": sol_price,
            "value_usd": round(sol_balance * sol_price, 2),
            "reserve_usd": safe_float((token_meta.get(WSOL_MINT) or {}).get("total_reserve_in_usd")),
            "volume_24h_usd": safe_float(((token_meta.get(WSOL_MINT) or {}).get("volume_usd") or {}).get("h24")),
            "holder_growth_30d_pct": None,
        }
    ]

    for mint, qty in holdings_by_mint.items():
        attrs = token_meta.get(mint) or {}
        price = safe_float(attrs.get("price_usd"))
        val = qty * price
        reserve = safe_float(attrs.get("total_reserve_in_usd"))
        vol24 = safe_float((attrs.get("volume_usd") or {}).get("h24"))
        positions.append({
            "symbol": attrs.get("symbol") or mint[:6],
            "name": attrs.get("name") or "SPL Token",
            "mint": mint,
            "balance": round(qty, 4),
            "price_usd": price,
            "value_usd": round(val, 2),
            "reserve_usd": round(reserve, 2),
            "volume_24h_usd": round(vol24, 2),
            "holder_growth_30d_pct": None,
        })

    positions.sort(key=lambda p: p["value_usd"], reverse=True)
    valued_positions = [p for p in positions if p["value_usd"] > 0.01][:15]
    total_usd = round(sum(p["value_usd"] for p in valued_positions), 2)

    # Fetch 30d holder trend for top 4 non-SOL SPL holdings
    spl_top4 = [p for p in valued_positions if p["mint"] != WSOL_MINT][:4]
    if spl_top4:
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = {
                p["mint"]: pool.submit(
                    safe_fetch,
                    f"{onchain_base}/networks/solana/tokens/{urllib.parse.quote(p['mint'], safe='')}/holders_chart?days=30",
                    headers,
                    {},
                )
                for p in spl_top4
            }
            for pos in valued_positions:
                if pos["mint"] in futs:
                    hc = futs[pos["mint"]].result() or {}
                    pts = ((hc.get("data") or {}).get("attributes") or {}).get("token_holders_list") or []
                    if len(pts) >= 2 and safe_float(pts[0][1]) > 0:
                        pos["holder_growth_30d_pct"] = round((safe_float(pts[-1][1]) / safe_float(pts[0][1]) - 1.0) * 100.0, 2)

    liquid_usd = sum(p["value_usd"] for p in valued_positions if p["mint"] == WSOL_MINT or p["reserve_usd"] >= 50000)
    health_score = round((liquid_usd / total_usd * 100.0) if total_usd > 0 else 0.0, 1)

    return {
        "address": addr,
        "total_value_usd": total_usd,
        "sol_balance": round(sol_balance, 4),
        "spl_token_count": len(holdings_by_mint),
        "liquidity_health_score": health_score,
        "positions": valued_positions,
        "attribution": "Solana RPC + CoinGecko Onchain API (coingecko.com)",
    }


class SolanaLensHandler(SimpleHTTPRequestHandler):
    """HTTP handler serving static frontend, embed widgets, API routes, and Solana Actions."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, Accept")
        self.send_header("X-Action-Version", "2.1.3")
        self.send_header("X-Blockchain-Ids", "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp")
        super().end_headers()

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.end_headers()

    def _send_json(self, data: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_file(self, filename: str, content_type: str = "text/html; charset=utf-8") -> None:
        target = STATIC_DIR / filename
        if not target.exists():
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
            return
        raw = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/actions.json":
            self._send_json({
                "rules": [
                    {"pathPattern": "/api/actions/**", "apiPath": "/api/actions/**"},
                ]
            })
            return

        if path == "/api/health":
            self._send_json({"ok": True, "service": "solana-lens"})
            return

        if path == "/api/observatory":
            try:
                refresh = qs.get("refresh", ["0"])[0] == "1"
                if refresh:
                    _CACHE.pop("observatory", None)
                data = cached_get("observatory", 90, build_observatory_data)
                self._send_json(data)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_GATEWAY)
            return

        if path == "/api/token-story":
            mint = (qs.get("mint") or [PRESET_TOKENS[0]["mint"]])[0].strip()
            try:
                data = cached_get(f"token:{mint}", 90, lambda: build_token_story(mint))
                self._send_json(data)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_GATEWAY)
            return

        if path == "/api/wallet-audit":
            address = (qs.get("address") or [""])[0].strip()
            if not address:
                self._send_json({"error": "Missing address parameter."}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                data = cached_get(f"wallet:{address}", 60, lambda: audit_solana_wallet(address))
                self._send_json(data)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_GATEWAY)
            return

        if path == "/api/actions/verify":
            obs = cached_get("observatory", 90, build_observatory_data)
            snap_hash = (obs.get("story") or {}).get("snapshot_hash", "live")
            corp_dom = (obs.get("treasuries") or {}).get("supply_dominance_pct", 0)
            self._send_json({
                "type": "action",
                "icon": "https://coin-images.coingecko.com/coins/images/4128/large/solana.png",
                "title": "Solana Lens — Onchain Research Attestation",
                "description": (
                    f"Sign an SPL Memo attesting CoinGecko snapshot #{snap_hash} "
                    f"(Corporate SOL Dominance: {corp_dom:.2f}% of supply)."
                ),
                "label": "Attest Snapshot on Solana",
                "links": {
                    "actions": [
                        {
                            "type": "transaction",
                            "label": f"Attest Snapshot #{snap_hash}",
                            "href": f"/api/actions/verify?hash={snap_hash}",
                        }
                    ]
                },
            })
            return

        if path.startswith("/embed/"):
            self._serve_file("embed.html")
            return

        if path == "/":
            self._serve_file("index.html")
            return

        super().do_GET()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/api/actions/verify":
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            body = json.loads(raw_body)
            account = (body.get("account") or "").strip()
            if not account:
                self._send_json({"error": "Missing Solana account public key."}, status=HTTPStatus.BAD_REQUEST)
                return

            obs = cached_get("observatory", 90, build_observatory_data)
            snap_hash = (obs.get("story") or {}).get("snapshot_hash", "live")
            sol_px = (obs.get("sol_macro") or {}).get("price_usd", 0)
            memo = f"SolanaLens|CoinGeckoSnapshot:{snap_hash}|SOL:${sol_px}"

            bh_res = solana_rpc("getLatestBlockhash", [{"commitment": "confirmed"}])
            blockhash = ((bh_res or {}).get("value") or {}).get("blockhash")
            if not blockhash:
                raise RuntimeError("Failed to fetch latest Solana blockhash.")

            tx_b64 = build_solana_memo_transaction(account, blockhash, memo)
            self._send_json({
                "type": "transaction",
                "transaction": tx_b64,
                "message": f"Attesting Solana Lens snapshot #{snap_hash} (SOL ${sol_px}) via SPL Memo.",
            })
        except ValueError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_GATEWAY)


def run_server(port: int = 8765) -> None:
    """Start the Solana Lens threaded HTTP server."""
    load_env_file()
    actual_port = int(os.environ.get("PORT", str(port)))
    server = ThreadingHTTPServer(("127.0.0.1", actual_port), SolanaLensHandler)
    print(f"Solana Lens running at http://127.0.0.1:{actual_port}")
    server.serve_forever()


if __name__ == "__main__":
    run_server()
