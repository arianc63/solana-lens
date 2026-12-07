"""Pure analytics, narrative synthesis, and Solana Blink transaction engine for Solana Lens."""

from __future__ import annotations

import base64
import hashlib
import math
import statistics
from datetime import datetime, timezone
from typing import Any

TRACKED_CATEGORIES = {
    "solana-ecosystem": "Solana Ecosystem",
    "solana-meme-coins": "Solana Meme",
    "pump-fun": "Pump.fun Ecosystem",
    "depin": "DePIN",
    "ai-agents": "AI Agents",
    "ai-agent-launchpad": "AI Agent Launchpad",
    "real-world-assets-rwa": "Real World Assets (RWA)",
    "ai-meme-coins": "AI Meme",
    "decentralized-finance-defi": "DeFi",
}

MEMO_PROGRAM_ID = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"
_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_INDEX = {c: i for i, c in enumerate(_B58_ALPHABET)}


def safe_float(val: Any, default: float = 0.0) -> float:
    """Convert arbitrary numeric input into a finite float."""
    try:
        if val is None or val == "":
            return default
        num = float(val)
        return num if math.isfinite(num) else default
    except (TypeError, ValueError):
        return default


def safe_int(val: Any, default: int = 0) -> int:
    """Convert arbitrary integer input safely."""
    try:
        if val is None or val == "":
            return default
        return int(float(val))
    except (TypeError, ValueError):
        return default


def b58decode(text: str) -> bytes:
    """Decode a Base58 string into raw bytes."""
    num = 0
    for ch in text.strip():
        if ch not in _B58_INDEX:
            raise ValueError(f"Invalid base58 character: {ch}")
        num = num * 58 + _B58_INDEX[ch]
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num > 0 else b""
    leading_zeros = len(text) - len(text.lstrip("1"))
    return (b"\x00" * leading_zeros) + raw


def b58encode(data: bytes) -> str:
    """Encode raw bytes into a Base58 string."""
    num = int.from_bytes(data, "big")
    chars: list[str] = []
    while num > 0:
        num, rem = divmod(num, 58)
        chars.append(_B58_ALPHABET[rem])
    leading_zeros = len(data) - len(data.lstrip(b"\x00"))
    return ("1" * leading_zeros) + "".join(reversed(chars))


def _encode_short_vec(length: int) -> bytes:
    """Encode an integer using Solana's compact-u16 short_vec format."""
    out = bytearray()
    val = length
    while True:
        elem = val & 0x7F
        val >>= 7
        if val == 0:
            out.append(elem)
            break
        out.append(elem | 0x80)
    return bytes(out)


def build_solana_memo_transaction(
    payer_pubkey: str,
    recent_blockhash: str,
    memo_text: str,
) -> str:
    """Build an unsigned base64-encoded Solana legacy transaction with an SPL Memo instruction."""
    payer_bytes = b58decode(payer_pubkey)
    memo_prog_bytes = b58decode(MEMO_PROGRAM_ID)
    blockhash_bytes = b58decode(recent_blockhash)
    if len(payer_bytes) != 32:
        raise ValueError("Invalid Solana payer public key length.")
    if len(blockhash_bytes) != 32:
        raise ValueError("Invalid Solana recent blockhash length.")

    memo_bytes = memo_text.encode("utf-8")[:240]

    # Legacy message header: 1 required signer, 0 readonly signed, 1 readonly unsigned (Memo program)
    header = bytes([1, 0, 1])
    account_keys = _encode_short_vec(2) + payer_bytes + memo_prog_bytes
    # 1 instruction: program_id_index=1 (Memo), accounts=[0] (payer signer), data=memo_bytes
    instruction = (
        bytes([1])
        + _encode_short_vec(1)
        + bytes([0])
        + _encode_short_vec(len(memo_bytes))
        + memo_bytes
    )
    message = header + account_keys + blockhash_bytes + _encode_short_vec(1) + instruction
    # Transaction envelope: 1 empty 64-byte signature slot + serialized message
    tx = _encode_short_vec(1) + (b"\x00" * 64) + message
    return base64.b64encode(tx).decode("ascii")


def analyze_corporate_treasuries(payload: dict[str, Any], sol_price_usd: float) -> dict[str, Any]:
    """Analyze public companies holding SOL treasuries, cost basis, concentration, and price shocks."""
    raw_companies = payload.get("companies") or []
    total_sol = safe_float(payload.get("total_holdings"))
    total_val = safe_float(payload.get("total_value_usd"))
    supply_pct = safe_float(payload.get("market_cap_dominance"))
    effective_price = sol_price_usd if sol_price_usd > 0 else (total_val / total_sol if total_sol > 0 else 0.0)

    companies: list[dict[str, Any]] = []
    country_totals: dict[str, float] = {}
    disclosed_entry_sol = 0.0
    disclosed_entry_usd = 0.0
    disclosed_current_usd = 0.0
    hhi_sum = 0.0

    for item in raw_companies:
        holdings = safe_float(item.get("total_holdings"))
        entry_val = safe_float(item.get("total_entry_value_usd"))
        curr_val = safe_float(item.get("total_current_value_usd"))
        pct_supply = safe_float(item.get("percentage_of_total_supply"))
        country = (item.get("country") or "N/A").upper()

        share_of_corp = (holdings / total_sol * 100.0) if total_sol > 0 else 0.0
        hhi_sum += share_of_corp ** 2
        country_totals[country] = country_totals.get(country, 0.0) + holdings

        avg_cost = (entry_val / holdings) if (entry_val > 0 and holdings > 0) else None
        unrealized_pnl = (curr_val - entry_val) if entry_val > 0 else None
        unrealized_pct = ((curr_val / entry_val - 1.0) * 100.0) if entry_val > 0 else None

        if entry_val > 0 and holdings > 0:
            disclosed_entry_sol += holdings
            disclosed_entry_usd += entry_val
            disclosed_current_usd += curr_val

        companies.append({
            "name": item.get("name") or "Unknown",
            "symbol": item.get("symbol") or "-",
            "country": country,
            "holdings_sol": round(holdings, 2),
            "current_value_usd": round(curr_val, 2),
            "entry_value_usd": round(entry_val, 2) if entry_val > 0 else None,
            "avg_cost_usd": round(avg_cost, 2) if avg_cost is not None else None,
            "unrealized_pnl_usd": round(unrealized_pnl, 2) if unrealized_pnl is not None else None,
            "unrealized_pnl_pct": round(unrealized_pct, 2) if unrealized_pct is not None else None,
            "pct_total_supply": round(pct_supply, 4),
            "share_of_corporate_pct": round(share_of_corp, 2),
        })

    companies.sort(key=lambda c: c["holdings_sol"], reverse=True)
    countries = [
        {"country": k, "holdings_sol": round(v, 2), "share_pct": round((v / total_sol * 100.0) if total_sol > 0 else 0.0, 1)}
        for k, v in sorted(country_totals.items(), key=lambda kv: kv[1], reverse=True)
    ]

    stress_shocks = [-50, -25, 0, 50, 100]
    stress_matrix = []
    for shock in stress_shocks:
        sim_price = effective_price * (1.0 + shock / 100.0)
        sim_val = total_sol * sim_price
        stress_matrix.append({
            "shock_pct": shock,
            "sol_price_usd": round(sim_price, 2),
            "treasury_value_usd": round(sim_val, 2),
            "delta_usd": round(sim_val - total_val, 2),
        })

    disclosed_avg_cost = (disclosed_entry_usd / disclosed_entry_sol) if disclosed_entry_sol > 0 else None
    disclosed_pnl_pct = ((disclosed_current_usd / disclosed_entry_usd - 1.0) * 100.0) if disclosed_entry_usd > 0 else None

    return {
        "company_count": len(companies),
        "total_holdings_sol": round(total_sol, 2),
        "total_value_usd": round(total_val, 2),
        "supply_dominance_pct": round(supply_pct, 2),
        "effective_sol_price_usd": round(effective_price, 2),
        "hhi_concentration": round(hhi_sum, 1),
        "disclosed_cost_basis": {
            "companies_disclosing": sum(1 for c in companies if c["entry_value_usd"] is not None),
            "disclosed_sol": round(disclosed_entry_sol, 2),
            "avg_cost_per_sol_usd": round(disclosed_avg_cost, 2) if disclosed_avg_cost is not None else None,
            "unrealized_pnl_usd": round(disclosed_current_usd - disclosed_entry_usd, 2) if disclosed_entry_usd > 0 else None,
            "unrealized_pnl_pct": round(disclosed_pnl_pct, 2) if disclosed_pnl_pct is not None else None,
        },
        "countries": countries,
        "stress_matrix": stress_matrix,
        "companies": companies,
    }


def analyze_narrative_rotation(categories_raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compute capital velocity and rotation signals across Solana and adjacent market narratives."""
    results: list[dict[str, Any]] = []
    for cat in categories_raw or []:
        cid = cat.get("id") or ""
        if cid not in TRACKED_CATEGORIES:
            continue
        mcap = safe_float(cat.get("market_cap"))
        vol24 = safe_float(cat.get("volume_24h"))
        chg24 = safe_float(cat.get("market_cap_change_24h"))
        velocity = (vol24 / mcap * 100.0) if mcap > 0 else 0.0

        if velocity >= 15.0 and chg24 > 3.0:
            signal = "High-Velocity Breakout"
        elif chg24 >= 5.0:
            signal = "Leading Momentum"
        elif velocity >= 8.0:
            signal = "Active Rotation"
        elif chg24 < 0:
            signal = "Cooling"
        else:
            signal = "Steady"

        results.append({
            "id": cid,
            "name": TRACKED_CATEGORIES[cid],
            "market_cap_usd": round(mcap, 2),
            "volume_24h_usd": round(vol24, 2),
            "change_24h_pct": round(chg24, 2),
            "capital_velocity_pct": round(velocity, 2),
            "signal": signal,
            "top_3_coins_id": cat.get("top_3_coins_id") or [],
        })

    results.sort(key=lambda x: x["capital_velocity_pct"], reverse=True)
    return results


def _parse_pool_record(pool: dict[str, Any], fallback_dex: str = "") -> dict[str, Any]:
    """Normalize a CoinGecko on-chain pool record with survival and churn diagnostics."""
    attrs = pool.get("attributes") or {}
    rels = pool.get("relationships") or {}
    dex_id = ((rels.get("dex") or {}).get("data") or {}).get("id") or fallback_dex or "unknown"
    base_id = ((rels.get("base_token") or {}).get("data") or {}).get("id") or ""
    base_mint = base_id.replace("solana_", "") if base_id.startswith("solana_") else base_id

    reserve = safe_float(attrs.get("reserve_in_usd"))
    vol24 = safe_float((attrs.get("volume_usd") or {}).get("h24"))
    fdv = safe_float(attrs.get("fdv_usd"))
    mcap = safe_float(attrs.get("market_cap_usd"))
    chg24 = safe_float((attrs.get("price_change_percentage") or {}).get("h24"))
    tx24 = (attrs.get("transactions") or {}).get("h24") or {}
    buys = safe_int(tx24.get("buys"))
    sells = safe_int(tx24.get("sells"))
    buyers = safe_int(tx24.get("buyers"))
    sellers = safe_int(tx24.get("sellers"))

    created_raw = attrs.get("pool_created_at") or ""
    age_days = 0.0
    if created_raw:
        try:
            dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
            age_days = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 86400.0)
        except ValueError:
            age_days = 0.0

    turnover = (vol24 / reserve) if reserve > 0 else 0.0
    buyer_seller_ratio = (buyers / max(sellers, 1)) if (buyers or sellers) else 1.0

    if reserve < 5000:
        health = "Fragile Liquidity"
    elif turnover > 15.0:
        health = "High Churn Risk"
    elif buyer_seller_ratio >= 1.05 and reserve >= 25000:
        health = "Organic Traction"
    else:
        health = "Stable Pool"

    return {
        "pool_address": attrs.get("address") or "",
        "name": attrs.get("name") or "Unknown Pool",
        "dex": dex_id,
        "base_mint": base_mint,
        "price_usd": safe_float(attrs.get("base_token_price_usd")),
        "reserve_usd": round(reserve, 2),
        "volume_24h_usd": round(vol24, 2),
        "fdv_usd": round(fdv, 2),
        "market_cap_usd": round(mcap, 2),
        "change_24h_pct": round(chg24, 2),
        "buys_24h": buys,
        "sells_24h": sells,
        "buyers_24h": buyers,
        "sellers_24h": sellers,
        "buyer_seller_ratio": round(buyer_seller_ratio, 2),
        "turnover_ratio": round(turnover, 2),
        "age_days": round(age_days, 1),
        "created_at": created_raw,
        "health_flag": health,
    }


def analyze_launchpad_cohorts(
    dex_pools_map: dict[str, list[dict[str, Any]]],
    new_pools_raw: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare survival, liquidity depth, and wash-churn risk across Solana DEXes & launchpads."""
    dex_summaries: list[dict[str, Any]] = []
    all_pools: list[dict[str, Any]] = []

    for dex_id, raw_list in dex_pools_map.items():
        parsed = [_parse_pool_record(p, fallback_dex=dex_id) for p in (raw_list or [])]
        if not parsed:
            continue
        all_pools.extend(parsed)
        reserves = [p["reserve_usd"] for p in parsed]
        vols = [p["volume_24h_usd"] for p in parsed]
        ages = [p["age_days"] for p in parsed if p["age_days"] > 0]
        turnovers = [p["turnover_ratio"] for p in parsed if p["reserve_usd"] > 0]
        survived_25k = sum(1 for p in parsed if p["reserve_usd"] >= 25000)
        churn_flagged = sum(1 for p in parsed if p["turnover_ratio"] > 15.0)

        dex_summaries.append({
            "dex": dex_id,
            "sample_count": len(parsed),
            "total_volume_24h_usd": round(sum(vols), 2),
            "median_reserve_usd": round(statistics.median(reserves), 2) if reserves else 0.0,
            "median_age_days": round(statistics.median(ages), 1) if ages else 0.0,
            "median_turnover": round(statistics.median(turnovers), 2) if turnovers else 0.0,
            "survival_25k_pct": round(survived_25k / len(parsed) * 100.0, 1),
            "churn_risk_pct": round(churn_flagged / len(parsed) * 100.0, 1),
        })

    dex_summaries.sort(key=lambda d: d["total_volume_24h_usd"], reverse=True)
    all_pools.sort(key=lambda p: p["volume_24h_usd"], reverse=True)

    new_parsed = [_parse_pool_record(p) for p in (new_pools_raw or [])]
    new_survived_10k = sum(1 for p in new_parsed if p["reserve_usd"] >= 10000)
    new_micro = sum(1 for p in new_parsed if p["reserve_usd"] < 5000)

    return {
        "dex_cohorts": dex_summaries,
        "top_pools": all_pools[:30],
        "new_pools_cohort": {
            "sample_count": len(new_parsed),
            "above_10k_liquidity_count": new_survived_10k,
            "above_10k_liquidity_pct": round((new_survived_10k / len(new_parsed) * 100.0) if new_parsed else 0.0, 1),
            "sub_5k_fragile_pct": round((new_micro / len(new_parsed) * 100.0) if new_parsed else 0.0, 1),
            "pools": new_parsed[:15],
        },
    }


def analyze_token_story(
    mint: str,
    info_payload: dict[str, Any],
    pools_payload: dict[str, Any],
    holders_payload: dict[str, Any],
    top_holders_payload: dict[str, Any],
    ohlcv_payload: dict[str, Any],
) -> dict[str, Any]:
    """Synthesize a token's 30-day price, liquidity, and holder-retention data story."""
    info_attrs = ((info_payload.get("data") or {}).get("attributes") or {})
    pools_raw = pools_payload.get("data") or []
    parsed_pools = [_parse_pool_record(p) for p in pools_raw]
    parsed_pools.sort(key=lambda p: p["reserve_usd"], reverse=True)

    holder_points_raw = (
        ((holders_payload.get("data") or {}).get("attributes") or {}).get("token_holders_list") or []
    )
    holder_series = [
        {"ts": pt[0], "holders": safe_int(pt[1])}
        for pt in holder_points_raw
        if isinstance(pt, list) and len(pt) >= 2
    ]

    ohlcv_list = (
        ((ohlcv_payload.get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
    )
    price_series = [
        {"ts": int(row[0]), "open": safe_float(row[1]), "high": safe_float(row[2]), "low": safe_float(row[3]), "close": safe_float(row[4]), "volume": safe_float(row[5])}
        for row in reversed(ohlcv_list)
        if isinstance(row, list) and len(row) >= 6
    ]

    holders_start = holder_series[0]["holders"] if holder_series else 0
    holders_end = holder_series[-1]["holders"] if holder_series else 0
    holders_7d_ago = holder_series[-8]["holders"] if len(holder_series) >= 8 else holders_start
    holder_delta_30d = holders_end - holders_start
    holder_growth_30d_pct = ((holders_end / holders_start - 1.0) * 100.0) if holders_start > 0 else 0.0
    holder_growth_7d_pct = ((holders_end / holders_7d_ago - 1.0) * 100.0) if holders_7d_ago > 0 else 0.0

    price_start = price_series[0]["close"] if price_series else 0.0
    price_end = price_series[-1]["close"] if price_series else (parsed_pools[0]["price_usd"] if parsed_pools else 0.0)
    price_change_30d_pct = ((price_end / price_start - 1.0) * 100.0) if price_start > 0 else 0.0

    top_holders_raw = (((top_holders_payload.get("data") or {}).get("attributes") or {}).get("holders") or [])
    top_holders = [
        {
            "rank": safe_int(h.get("rank")),
            "address": h.get("address") or "",
            "percentage": round(safe_float(h.get("percentage")), 2),
            "value_usd": round(safe_float(h.get("value")), 2),
            "label": h.get("label"),
        }
        for h in top_holders_raw[:10]
    ]
    top10_pct = round(sum(h["percentage"] for h in top_holders), 2)
    total_liquidity = round(sum(p["reserve_usd"] for p in parsed_pools), 2)
    total_vol_24h = round(sum(p["volume_24h_usd"] for p in parsed_pools), 2)

    if holder_growth_30d_pct >= 2.0 and price_change_30d_pct >= 0 and total_liquidity >= 50000:
        verdict = "Organic Adoption"
        explanation = f"30-day holders expanded {holder_growth_30d_pct:+.2f}% alongside {price_change_30d_pct:+.1f}% price action and ${total_liquidity:,.0f} pool liquidity."
    elif holder_growth_30d_pct >= 2.0 and price_change_30d_pct < 0:
        verdict = "Stealth Holder Accumulation"
        explanation = f"Price pulled back {price_change_30d_pct:+.1f}% over 30d while unique holders still climbed {holder_growth_30d_pct:+.2f}% (+{holder_delta_30d:,})."
    elif price_change_30d_pct > 15.0 and holder_growth_30d_pct < 1.0:
        verdict = "Price Outrunning Holders"
        explanation = f"Price gained {price_change_30d_pct:+.1f}% while holder growth stayed muted ({holder_growth_30d_pct:+.2f}%), signaling concentrated flow."
    elif total_liquidity < 25000:
        verdict = "Thin Liquidity Risk"
        explanation = f"Combined pool depth is only ${total_liquidity:,.0f}; price swings can amplify slippage."
    else:
        verdict = "Consolidation / Range"
        explanation = f"Holders shifted {holder_growth_30d_pct:+.2f}% over 30d with {price_change_30d_pct:+.1f}% price change across {len(parsed_pools)} pools."

    return {
        "mint": mint,
        "name": info_attrs.get("name") or (parsed_pools[0]["name"].split("/")[0].strip() if parsed_pools else mint[:8]),
        "symbol": info_attrs.get("symbol") or "TOKEN",
        "image_url": info_attrs.get("image_url") or "",
        "coingecko_coin_id": info_attrs.get("coingecko_coin_id"),
        "price_usd": price_end,
        "price_change_30d_pct": round(price_change_30d_pct, 2),
        "total_liquidity_usd": total_liquidity,
        "total_volume_24h_usd": total_vol_24h,
        "holders_current": holders_end,
        "holder_delta_30d": holder_delta_30d,
        "holder_growth_30d_pct": round(holder_growth_30d_pct, 2),
        "holder_growth_7d_pct": round(holder_growth_7d_pct, 2),
        "top10_concentration_pct": top10_pct,
        "verdict": verdict,
        "explanation": explanation,
        "holder_series": holder_series,
        "price_series": price_series,
        "top_holders": top_holders,
        "pools": parsed_pools[:8],
    }


def generate_data_story(
    sol_macro: dict[str, Any],
    treasuries: dict[str, Any],
    narratives: list[dict[str, Any]],
    cohorts: dict[str, Any],
) -> dict[str, Any]:
    """Generate a live citation-backed newsletter brief and X thread from observatory metrics."""
    sol_price = sol_macro.get("price_usd", 0.0)
    sol_chg = sol_macro.get("change_24h_pct", 0.0)
    corp_count = treasuries.get("company_count", 0)
    corp_sol = treasuries.get("total_holdings_sol", 0.0)
    corp_val = treasuries.get("total_value_usd", 0.0)
    corp_dom = treasuries.get("supply_dominance_pct", 0.0)
    top_corp = (treasuries.get("companies") or [{}])[0]

    top_vel = narratives[0] if narratives else {"name": "Solana Meme", "capital_velocity_pct": 0.0, "change_24h_pct": 0.0}
    top_gain = max(narratives, key=lambda n: n["change_24h_pct"]) if narratives else top_vel

    dex_list = cohorts.get("dex_cohorts") or []
    top_dex = dex_list[0] if dex_list else {"dex": "pumpswap", "total_volume_24h_usd": 0.0, "survival_25k_pct": 0.0}
    new_cohort = cohorts.get("new_pools_cohort") or {}
    new_surv = new_cohort.get("above_10k_liquidity_pct", 0.0)
    new_fragile = new_cohort.get("sub_5k_fragile_pct", 0.0)

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    snapshot_hash = hashlib.sha256(f"{today_str}:{sol_price}:{corp_sol}:{top_vel['name']}".encode()).hexdigest()[:12]

    headline = (
        f"Solana Capital Funnel ({today_str}): {corp_count} Public Companies Hold {corp_dom:.2f}% of SOL "
        f"While {new_fragile:.0f}% of New Pools Remain Sub-$5k"
    )

    key_takeaways = [
        f"Institutional Supply Sink: {corp_count} public firms hold {corp_sol:,.0f} SOL (${corp_val / 1e9:.2f}B, {corp_dom:.2f}% of supply), led by {top_corp.get('name', 'Top Holder')} ({top_corp.get('holdings_sol', 0):,.0f} SOL).",
        f"Narrative Capital Velocity: {top_vel['name']} leads turnover at {top_vel['capital_velocity_pct']:.1f}% Vol/MCap ({top_vel['change_24h_pct']:+.1f}% 24h), while {top_gain['name']} posted {top_gain['change_24h_pct']:+.1f}% 24h.",
        f"New-Pool Reality Check: Only {new_surv:.1f}% of the latest Solana pools hold >$10k liquidity; {new_fragile:.1f}% sit below $5k reserve.",
        f"Top Venue Depth: {top_dex['dex']} generated ${top_dex['total_volume_24h_usd'] / 1e6:.1f}M across its top 20 pools with {top_dex['survival_25k_pct']:.0f}% holding >=$25k liquidity.",
    ]

    newsletter_md = (
        f"# {headline}\n\n"
        f"*Live intelligence brief generated by Solana Lens — Data powered by CoinGecko API (`coingecko.com`)*\n\n"
        f"## 1. Macro & Corporate SOL Absorption\n"
        f"With SOL trading at **${sol_price:,.2f}** ({sol_chg:+.2f}% 24h), corporate balance sheets now absorb **{corp_sol:,.0f} SOL** "
        f"(**${corp_val / 1e6:,.1f}M**), equal to **{corp_dom:.2f}%** of total SOL supply across **{corp_count}** public companies.\n\n"
        f"## 2. Where Attention Is Rotating\n"
        f"**{top_vel['name']}** exhibits the highest capital velocity at **{top_vel['capital_velocity_pct']:.1f}%** (24h volume / market cap), "
        f"signaling active short-term positioning compared to broader sector benchmarks.\n\n"
        f"## 3. Launchpad & Pool Survival Reality\n"
        f"Scanning live Solana DEX cohorts shows **{top_dex['dex']}** leading sample turnover (**${top_dex['total_volume_24h_usd'] / 1e6:.1f}M** 24h), "
        f"while among brand-new pools only **{new_surv:.1f}%** clear **$10,000** in liquidity and **{new_fragile:.1f}%** remain under **$5,000**.\n\n"
        f"---\n"
        f"Snapshot Verification ID: `{snapshot_hash}` | Attribution: Market & onchain data powered by CoinGecko API.\n"
    )

    x_thread = [
        (
            f"1/ Solana Capital Reality Check ({today_str}):\n\n"
            f"• SOL: ${sol_price:,.2f} ({sol_chg:+.2f}% 24h)\n"
            f"• {corp_count} public companies hold {corp_sol:,.0f} SOL (${corp_val / 1e9:.2f}B — {corp_dom:.2f}% of supply)\n"
            f"• Yet {new_fragile:.0f}% of newly launched pools hold <$5k liquidity.\n\n"
            f"Data via @coingecko_api ↓"
        ),
        (
            f"2/ Institutional Sink:\n\n"
            f"Top corporate holder {top_corp.get('name', '')} ({top_corp.get('symbol', '')}) holds {top_corp.get('holdings_sol', 0):,.0f} SOL "
            f"({top_corp.get('pct_total_supply', 0):.2f}% of total supply).\n\n"
            f"Corporate treasury HHI sits at {treasuries.get('hhi_concentration', 0):,.0f}, showing heavy top-3 concentration."
        ),
        (
            f"3/ Narrative Velocity:\n\n"
            f"{top_vel['name']} leads sector turnover at {top_vel['capital_velocity_pct']:.1f}% (24h Vol / MCap) and {top_vel['change_24h_pct']:+.1f}% 24h.\n"
            f"Strongest 24h category move: {top_gain['name']} ({top_gain['change_24h_pct']:+.1f}%)."
        ),
        (
            f"4/ Launchpad Survival:\n\n"
            f"Across {new_cohort.get('sample_count', 0)} newest Solana pools, only {new_surv:.1f}% hold >$10k liquidity.\n"
            f"Always check 30d holder retention vs. volume churn before chasing spikes.\n\n"
            f"Built with Solana Lens | Powered by @coingecko_api"
        ),
    ]

    return {
        "snapshot_hash": snapshot_hash,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "headline": headline,
        "key_takeaways": key_takeaways,
        "newsletter_markdown": newsletter_md,
        "x_thread": x_thread,
    }
