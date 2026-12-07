"""Automated unit tests for Solana Lens analytics and Solana transaction engine."""

import base64
import unittest

from analytics_engine import (
    MEMO_PROGRAM_ID,
    analyze_corporate_treasuries,
    analyze_launchpad_cohorts,
    analyze_narrative_rotation,
    analyze_token_story,
    b58decode,
    b58encode,
    build_solana_memo_transaction,
    generate_data_story,
)


class TestSolanaLensEngine(unittest.TestCase):
    """Verify core analytics, data story synthesis, and Solana transaction serialization."""

    def test_corporate_treasuries_and_stress_matrix(self) -> None:
        sample = {
            "total_holdings": 1000.0,
            "total_value_usd": 100000.0,
            "market_cap_dominance": 2.5,
            "companies": [
                {
                    "name": "Alpha Corp",
                    "symbol": "ALPH.US",
                    "country": "US",
                    "total_holdings": 700.0,
                    "total_entry_value_usd": 140000.0,
                    "total_current_value_usd": 70000.0,
                    "percentage_of_total_supply": 1.75,
                },
                {
                    "name": "Beta Ltd",
                    "symbol": "BETA.CA",
                    "country": "CA",
                    "total_holdings": 300.0,
                    "total_entry_value_usd": 0.0,
                    "total_current_value_usd": 30000.0,
                    "percentage_of_total_supply": 0.75,
                },
            ],
        }
        res = analyze_corporate_treasuries(sample, sol_price_usd=100.0)
        self.assertEqual(res["company_count"], 2)
        self.assertEqual(res["hhi_concentration"], 5800.0)  # 70^2 + 30^2
        self.assertEqual(res["disclosed_cost_basis"]["avg_cost_per_sol_usd"], 200.0)
        self.assertEqual(res["disclosed_cost_basis"]["unrealized_pnl_pct"], -50.0)
        shock_neg50 = next(s for s in res["stress_matrix"] if s["shock_pct"] == -50)
        self.assertEqual(shock_neg50["treasury_value_usd"], 50000.0)

    def test_narrative_rotation_velocity(self) -> None:
        cats = [
            {"id": "solana-meme-coins", "market_cap": 1000.0, "volume_24h": 250.0, "market_cap_change_24h": 8.0},
            {"id": "depin", "market_cap": 2000.0, "volume_24h": 100.0, "market_cap_change_24h": -2.0},
            {"id": "ignored-cat", "market_cap": 500.0, "volume_24h": 100.0, "market_cap_change_24h": 1.0},
        ]
        res = analyze_narrative_rotation(cats)
        self.assertEqual(len(res), 2)
        self.assertEqual(res[0]["id"], "solana-meme-coins")
        self.assertEqual(res[0]["capital_velocity_pct"], 25.0)
        self.assertEqual(res[0]["signal"], "High-Velocity Breakout")
        self.assertEqual(res[1]["signal"], "Cooling")

    def test_launchpad_cohort_survival_and_churn(self) -> None:
        dex_map = {
            "pumpswap": [
                {
                    "attributes": {
                        "address": "pool1",
                        "name": "A / SOL",
                        "base_token_price_usd": "1.0",
                        "reserve_in_usd": "50000",
                        "volume_usd": {"h24": "100000"},
                        "transactions": {"h24": {"buys": 100, "sells": 80, "buyers": 60, "sellers": 40}},
                    },
                    "relationships": {"dex": {"data": {"id": "pumpswap"}}, "base_token": {"data": {"id": "solana_mint1"}}},
                },
                {
                    "attributes": {
                        "address": "pool2",
                        "name": "B / SOL",
                        "base_token_price_usd": "0.1",
                        "reserve_in_usd": "2000",
                        "volume_usd": {"h24": "40000"},
                        "transactions": {"h24": {"buys": 50, "sells": 50, "buyers": 10, "sellers": 20}},
                    },
                    "relationships": {"dex": {"data": {"id": "pumpswap"}}, "base_token": {"data": {"id": "solana_mint2"}}},
                },
            ]
        }
        new_pools = [dex_map["pumpswap"][0], dex_map["pumpswap"][1]]
        out = analyze_launchpad_cohorts(dex_map, new_pools)
        self.assertEqual(out["dex_cohorts"][0]["survival_25k_pct"], 50.0)
        self.assertEqual(out["dex_cohorts"][0]["churn_risk_pct"], 50.0)
        self.assertEqual(out["new_pools_cohort"]["above_10k_liquidity_pct"], 50.0)
        self.assertEqual(out["new_pools_cohort"]["sub_5k_fragile_pct"], 50.0)

    def test_token_story_stealth_accumulation(self) -> None:
        info = {"data": {"attributes": {"name": "Sample", "symbol": "SMP"}}}
        pools = {
            "data": [
                {
                    "attributes": {"address": "p1", "name": "SMP / SOL", "reserve_in_usd": "100000", "volume_usd": {"h24": "50000"}, "base_token_price_usd": "0.9"},
                    "relationships": {"dex": {"data": {"id": "raydium"}}, "base_token": {"data": {"id": "solana_MINT"}}},
                }
            ]
        }
        holders = {
            "data": {
                "attributes": {
                    "token_holders_list": [
                        ["2026-11-07T00:00:00Z", 1000],
                        ["2026-12-01T00:00:00Z", 1080],
                        ["2026-12-07T00:00:00Z", 1150],
                    ]
                }
            }
        }
        top_holders = {"data": {"attributes": {"holders": [{"rank": 1, "address": "abc", "percentage": "12.5", "value": "1000"}]}}}
        ohlcv = {"data": {"attributes": {"ohlcv_list": [[1700100000, 1, 1, 1, 0.9, 100], [1700000000, 1, 1, 1, 1.0, 100]]}}}
        story = analyze_token_story("MINT", info, pools, holders, top_holders, ohlcv)
        self.assertEqual(story["verdict"], "Stealth Holder Accumulation")
        self.assertEqual(story["holder_growth_30d_pct"], 15.0)
        self.assertEqual(story["top10_concentration_pct"], 12.5)

    def test_generate_data_story_and_solana_memo_tx(self) -> None:
        story = generate_data_story(
            {"price_usd": 62.5, "change_24h_pct": 3.2},
            {"company_count": 24, "total_holdings_sol": 18822495, "total_value_usd": 1178883315, "supply_dominance_pct": 3.17, "hhi_concentration": 2500, "companies": [{"name": "Forward", "symbol": "FWDI.US", "holdings_sol": 8727694, "pct_total_supply": 1.47}]},
            [{"name": "Solana Meme", "capital_velocity_pct": 18.8, "change_24h_pct": 7.3}],
            {"dex_cohorts": [{"dex": "pumpswap", "total_volume_24h_usd": 12000000, "survival_25k_pct": 65.0}], "new_pools_cohort": {"sample_count": 20, "above_10k_liquidity_pct": 25.0, "sub_5k_fragile_pct": 60.0}},
        )
        self.assertEqual(len(story["x_thread"]), 4)
        self.assertIn("CoinGecko API", story["newsletter_markdown"])

        payer = "EXJHiMkj6NRFDfhWBMKccHNwdSpCT7tdvQeRf87yHm6T"
        self.assertEqual(b58encode(b58decode(payer)), payer)
        tx_b64 = build_solana_memo_transaction(payer, "11111111111111111111111111111111", "SolanaLens|Test")
        raw = base64.b64decode(tx_b64)
        self.assertEqual(raw[0], 1)  # 1 signature slot
        self.assertIn(b58decode(MEMO_PROGRAM_ID), raw)


if __name__ == "__main__":
    unittest.main()
