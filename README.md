# Solana Lens — Capital Flow, Narrative & Launchpad Observatory

**Solana Lens** is an end-to-end market intelligence and media publishing studio for the Solana ecosystem. Instead of showing isolated token tickers, it connects **three real capital layers**—**Public Corporate SOL Treasuries**, **Narrative Capital Velocity**, and **Launchpad & DEX Survival Cohorts**—and transforms live CoinGecko & Solana RPC data into **shareable data stories, X threads, embeddable `<iframe>` charts, exportable 16:9 PNG cards, and verifiable Solana Blinks**.

Built for the **Superteam × CoinGecko Long Tail Hackathon** (*Analytics, Data & Media* track).

---

## Key Features & Original Insights

1. **Overview & Auto-Written Data Story Studio**
   - Combines SOL 30-day macro price/volume with corporate supply absorption and new-pool attrition.
   - Generates a live, citation-backed **Newsletter / Substack Brief (Markdown)**, a **4-part X Thread**, and a **1200×675 PNG Story Card** exporter with one click.
   - Tracks FDV/Market Cap unlock overhang across Solana Ecosystem blue-chip leaders.

2. **Corporate SOL Treasury & Stress-Test Observatory**
   - Audits **24 publicly traded companies** holding SOL on their balance sheets (18.82M+ SOL / ~3.17% of supply).
   - Computes corporate concentration (**HHI**), geographic breakdown, **disclosed entry cost basis & unrealized PnL**, and an interactive **SOL Price Shock Simulator (-60% to +150%)**.

3. **Narrative Rotation & Launchpad Survival Audit**
   - Measures **Capital Velocity (`24h Volume / Market Cap`)** across Solana Meme, AI Meme, Pump.fun Ecosystem, AI Agents, AI Agent Launchpads, DePIN, RWA, and DeFi.
   - Compares **PumpSwap**, **Raydium LaunchLab**, **Meteora DBC**, **Raydium**, **Orca**, and **Meteora** via CoinGecko's onchain **Megafilter**—measuring **> $25k Liquidity Survival %**, median pool age, buyer/seller breadth, and **Churn Risk (>15x turnover)**.
   - Audits the newest 20 pools (`new_pools`) to separate real liquidity from fragile sub-$5k launches.

4. **Token Data-Story Inspector & Live `<iframe>` Embeds**
   - Overlays **30-day Daily OHLCV Price** against **30-day Onchain Holder Growth** and **Top-10 Whale Concentration** to diagnose *Organic Adoption*, *Stealth Holder Accumulation*, or *Price Outrunning Holders*.
   - Generates copy-ready **`<iframe>` Embed Widgets** (`/embed/treasuries`, `/embed/narratives`, `/embed/launchpads`, `/embed/token?mint=...`) for Substack, Ghost, and research blogs.

5. **Solana Wallet Exposure Audit & Solana Blink / Action Attestation**
   - Connects **Phantom** or audits any Solana address via **Solana Mainnet RPC**, scoring portfolio liquidity health and 30-day holder momentum across SPL & Token-2022 holdings.
   - Exposes a live **Solana Action / Blink** (`/actions.json` + `/api/actions/verify`) that builds valid unsigned base64 **SPL Memo transactions** attesting the live CoinGecko research snapshot hash on-chain.

---

## Screenshots

| Overview & Data Story Studio | Corporate SOL Treasuries & Stress Simulator |
|---|---|
| ![Overview and Data Story](docs/screenshots/01-overview-data-story.png) | ![Corporate Treasuries](docs/screenshots/02-corporate-treasuries.png) |

| Narrative Velocity & Launchpad Survival | Token 30d Holder Divergence & Embed Studio |
|---|---|
| ![Narratives and Launchpads](docs/screenshots/03-narratives-launchpads.png) | ![Token Story and Embeds](docs/screenshots/04-token-story-embeds.png) |

---

## How CoinGecko API is Used

Solana Lens uses CoinGecko Pro/Analyst API endpoints concurrently on the backend (`server.py`) with TTL caching and clear attribution in every UI footer, embed widget, generated brief, and exported PNG card:

- `GET /api/v3/companies/public_treasury/solana` — Public company SOL holdings, entry cost basis, current USD value, country breakdown, and % of total supply.
- `GET /api/v3/coins/categories` — Market cap, 24h change, and 24h volume across Solana, AI Agents, DePIN, RWA, and Meme categories to compute Capital Velocity.
- `GET /api/v3/coins/solana/market_chart` & `/api/v3/coins/markets?category=solana-ecosystem` — 30-day SOL macro series and ecosystem blue-chip FDV/MCap overhang.
- `GET /api/v3/onchain/pools/megafilter` — Filtered per-DEX across `pumpswap`, `raydium-launchlab`, `meteora-dbc`, `raydium`, `orca`, and `meteora` to benchmark survival and churn risk.
- `GET /api/v3/onchain/networks/solana/new_pools` — Live cohort of newly created pools for sub-$5k / >$10k attrition rates.
- `GET /api/v3/onchain/networks/solana/tokens/{mint}/holders_chart`, `/top_holders`, `/info`, `/pools`, `/multi/{mints}`, and `/pools/{pool}/ohlcv/day` — 30-day holder growth curves, whale concentration, daily price OHLCV, and wallet SPL enrichment.

---

## How Solana is Used

- **Solana Mainnet JSON-RPC (`server.py`):** Queries `getBalance` and `getTokenAccountsByOwner` across both classic **SPL Token** (`TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA`) and **Token-2022** (`TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb`) programs to audit real wallet holdings.
- **Phantom Wallet Integration (`static/app.js`):** Connects browser wallets to inspect personal SPL holdings and sign verification memos.
- **Solana Actions / Blinks (`actions.json`, `/api/actions/verify`, `analytics_engine.py`):** Implements the Solana Actions v2.1.3 specification, fetching `getLatestBlockhash` from Solana Mainnet RPC and serializing a valid unsigned legacy transaction invoking the **SPL Memo Program** (`MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr`) to attest each research snapshot hash on-chain.

---

## Quick Start

### 1. Prerequisites
- Python 3.10+ (zero third-party pip dependencies required)
- A CoinGecko Pro / Analyst API key (optional public fallback included, Analyst key recommended for `/holders_chart`, `/top_holders`, and `/megafilter`)

### 2. Setup
```bash
git clone https://github.com/arianc63/solana-lens.git
cd solana-lens
cp .env.example .env
```

Edit `.env` and add your CoinGecko key (never commit `.env`):
```env
COINGECKO_API_KEY=your_coingecko_api_key_here
COINGECKO_API_TIER=pro
SOLANA_RPC_URL=https://api.mainnet-beta.solana.com
PORT=8765
```

### 3. Run the Server
```bash
python server.py
```
Open **http://127.0.0.1:8765** in your browser.

### 4. Run Automated Tests
```bash
python -m unittest test_lens.py -v
```

---

## Attribution

Market & onchain data powered by **[CoinGecko API](https://www.coingecko.com/en/api)**.
