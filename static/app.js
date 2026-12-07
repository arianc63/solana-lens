/* Frontend controller for Solana Lens */

(() => {
  const {
    fmtCompact,
    drawDualLineChart,
    drawHorizontalBarChart,
    drawScatterChart,
    exportStoryPngCard,
  } = window.SolanaCharts;

  let observatory = null;
  let currentToken = null;
  let activeTab = "overview";
  let connectedWallet = null;

  const $ = (id) => document.getElementById(id);

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function pctSpan(val) {
    const num = Number(val || 0);
    const cls = num >= 0 ? "pos" : "neg";
    return `<span class="${cls}">${num >= 0 ? "+" : ""}${num.toFixed(2)}%</span>`;
  }

  function badgeClass(flag) {
    if (/organic|leading|breakout/i.test(flag)) return "badge-green";
    if (/active|stealth|accumulation|steady/i.test(flag)) return "badge-cyan";
    if (/churn|risk|fragile|thin|cooling/i.test(flag)) return "badge-rose";
    return "badge-amber";
  }

  function switchTab(tabName) {
    activeTab = tabName;
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tabName);
    });
    document.querySelectorAll(".panel").forEach((p) => {
      p.classList.toggle("active", p.id === `panel-${tabName}`);
    });
    redrawActiveCharts();
  }

  function redrawActiveCharts() {
    if (!observatory) return;
    if (activeTab === "overview") {
      const s = observatory.sol_macro.series_30d || [];
      drawDualLineChart(
        $("chart-sol-macro"),
        s.map((x) => new Date(x.ts).toISOString().slice(5, 10)),
        s.map((x) => x.price_usd),
        s.map((x) => x.volume_usd),
        { primaryLabel: "SOL Price", secondaryLabel: "24h Volume", secondaryPrefix: "$" }
      );
    } else if (activeTab === "treasuries") {
      const items = (observatory.treasuries.companies || []).slice(0, 9).map((c) => ({
        label: `${c.name} (${c.symbol})`,
        value: c.holdings_sol,
        valueText: `${fmtCompact(c.holdings_sol)} SOL ($${fmtCompact(c.current_value_usd)})`,
      }));
      drawHorizontalBarChart($("chart-treasury-bars"), items, { limit: 9 });
    } else if (activeTab === "launchpads") {
      const pts = (observatory.narratives || []).map((n) => ({
        label: n.name,
        x: n.capital_velocity_pct,
        y: n.change_24h_pct,
        size: n.volume_24h_usd,
      }));
      drawScatterChart($("chart-narratives"), pts);

      const dexItems = (observatory.cohorts.dex_cohorts || []).map((d) => ({
        label: d.dex,
        value: d.survival_25k_pct,
        valueText: `${d.survival_25k_pct}% (med $${fmtCompact(d.median_reserve_usd)})`,
        colorStart: "#38bdf8",
        colorEnd: "#14f195",
      }));
      drawHorizontalBarChart($("chart-dex-survival"), dexItems, { limit: 8 });
    } else if (activeTab === "token" && currentToken) {
      drawTokenChart(currentToken);
    }
  }

  function renderObservatory(obs) {
    observatory = obs;
    const sol = obs.sol_macro;
    const tr = obs.treasuries;
    const narr = obs.narratives || [];
    const newCohort = obs.cohorts.new_pools_cohort || {};

    $("kpi-sol").textContent = `$${Number(sol.price_usd || 0).toFixed(2)}`;
    $("kpi-sol-sub").innerHTML = `${pctSpan(sol.change_24h_pct)} 24h • MCap $${fmtCompact(sol.market_cap_usd)}`;

    $("kpi-corp").textContent = `${fmtCompact(tr.total_holdings_sol)} SOL`;
    $("kpi-corp-sub").textContent = `${tr.company_count} public firms • ${tr.supply_dominance_pct}% of supply ($${fmtCompact(tr.total_value_usd)})`;

    const topN = narr[0] || { name: "-", capital_velocity_pct: 0, change_24h_pct: 0 };
    $("kpi-narr").textContent = topN.name;
    $("kpi-narr-sub").innerHTML = `${topN.capital_velocity_pct}% Vol/MCap • ${pctSpan(topN.change_24h_pct)}`;

    $("kpi-surv").textContent = `${newCohort.above_10k_liquidity_pct || 0}%`;
    $("kpi-surv-sub").textContent = `${newCohort.above_10k_liquidity_count || 0}/${newCohort.sample_count || 0} newest pools > $10k liq`;

    // Story & Overview
    $("snap-badge").textContent = `Snapshot #${obs.story.snapshot_hash}`;
    $("story-headline").textContent = obs.story.headline;
    $("story-takeaways").innerHTML = (obs.story.key_takeaways || []).map((t) => `<li>${esc(t)}</li>`).join("");
    $("story-markdown").textContent = obs.story.newsletter_markdown || "";
    $("story-thread").textContent = (obs.story.x_thread || []).join("\n\n---\n\n");

    $("table-leaders").innerHTML = (obs.ecosystem_leaders || [])
      .map(
        (c) => `<tr>
          <td><strong>${esc(c.name)}</strong> <span class="mono" style="color:var(--muted)">${esc(c.symbol)}</span></td>
          <td>$${c.price_usd >= 1 ? c.price_usd.toFixed(2) : c.price_usd.toPrecision(4)}</td>
          <td>$${fmtCompact(c.market_cap_usd)}</td>
          <td>${c.fdv_mcap_ratio.toFixed(2)}x</td>
          <td>$${fmtCompact(c.volume_24h_usd)}</td>
          <td>${pctSpan(c.change_24h_pct)}</td>
          <td>${pctSpan(c.change_7d_pct)}</td>
        </tr>`
      )
      .join("");

    // Corporate Treasuries
    $("treasury-hhi").textContent = `Concentration HHI: ${tr.hhi_concentration}`;
    const basis = tr.disclosed_cost_basis || {};
    $("treasury-cost-basis-note").textContent = basis.avg_cost_per_sol_usd
      ? `${basis.companies_disclosing} companies disclose entry cost basis (avg $${basis.avg_cost_per_sol_usd}/SOL, unrealized ${basis.unrealized_pnl_pct >= 0 ? "+" : ""}${basis.unrealized_pnl_pct}%).`
      : "Corporate SOL holdings via CoinGecko Public Treasury API.";

    $("table-stress").innerHTML = (tr.stress_matrix || [])
      .map(
        (s) => `<tr>
          <td>${s.shock_pct === 0 ? "Current Baseline" : (s.shock_pct > 0 ? "+" : "") + s.shock_pct + "% Shock"}</td>
          <td>$${s.sol_price_usd.toFixed(2)}</td>
          <td>$${fmtCompact(s.treasury_value_usd)}</td>
          <td class="${s.delta_usd >= 0 ? "pos" : "neg"}">${s.delta_usd >= 0 ? "+" : ""}$${fmtCompact(s.delta_usd)}</td>
        </tr>`
      )
      .join("");

    $("table-treasuries").innerHTML = (tr.companies || [])
      .map(
        (c) => `<tr>
          <td><strong>${esc(c.name)}</strong></td>
          <td class="mono">${esc(c.symbol)}</td>
          <td>${esc(c.country)}</td>
          <td>${Number(c.holdings_sol).toLocaleString()}</td>
          <td>$${fmtCompact(c.current_value_usd)}</td>
          <td>${c.entry_value_usd ? "$" + fmtCompact(c.entry_value_usd) : "Undisclosed"}</td>
          <td>${c.avg_cost_usd ? "$" + c.avg_cost_usd.toFixed(2) : "-"}</td>
          <td>${c.unrealized_pnl_pct != null ? pctSpan(c.unrealized_pnl_pct) : "-"}</td>
          <td>${c.pct_total_supply.toFixed(3)}%</td>
        </tr>`
      )
      .join("");

    updateStressSlider();

    // Narratives & Launchpads
    $("table-narratives").innerHTML = narr
      .map(
        (n) => `<tr>
          <td><strong>${esc(n.name)}</strong></td>
          <td>$${fmtCompact(n.market_cap_usd)}</td>
          <td>$${fmtCompact(n.volume_24h_usd)}</td>
          <td><strong>${n.capital_velocity_pct.toFixed(2)}%</strong></td>
          <td>${pctSpan(n.change_24h_pct)}</td>
          <td><span class="badge ${badgeClass(n.signal)}">${esc(n.signal)}</span></td>
        </tr>`
      )
      .join("");

    $("table-dex-cohorts").innerHTML = (obs.cohorts.dex_cohorts || [])
      .map(
        (d) => `<tr>
          <td class="mono"><strong>${esc(d.dex)}</strong></td>
          <td>${d.sample_count}</td>
          <td>$${fmtCompact(d.total_volume_24h_usd)}</td>
          <td>$${fmtCompact(d.median_reserve_usd)}</td>
          <td>${d.median_age_days}d</td>
          <td>${d.median_turnover.toFixed(2)}x</td>
          <td><span class="badge ${d.survival_25k_pct >= 60 ? "badge-green" : "badge-amber"}">${d.survival_25k_pct}%</span></td>
          <td><span class="badge ${d.churn_risk_pct > 25 ? "badge-rose" : "badge-cyan"}">${d.churn_risk_pct}%</span></td>
        </tr>`
      )
      .join("");

    $("table-pools").innerHTML = (obs.cohorts.top_pools || [])
      .map(
        (p) => `<tr>
          <td><strong>${esc(p.name)}</strong></td>
          <td class="mono">${esc(p.dex)}</td>
          <td>$${p.price_usd >= 1 ? p.price_usd.toFixed(2) : p.price_usd.toPrecision(4)}</td>
          <td>$${fmtCompact(p.reserve_usd)}</td>
          <td>$${fmtCompact(p.volume_24h_usd)}</td>
          <td>${p.turnover_ratio.toFixed(2)}x</td>
          <td>${p.buyers_24h} / ${p.sellers_24h} (${p.buyer_seller_ratio}x)</td>
          <td><span class="badge ${badgeClass(p.health_flag)}">${esc(p.health_flag)}</span></td>
          <td><button class="btn inspect-pool-btn" data-mint="${esc(p.base_mint)}">Inspect Story</button></td>
        </tr>`
      )
      .join("");

    document.querySelectorAll(".inspect-pool-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mint = btn.dataset.mint;
        if (mint) {
          $("input-mint").value = mint;
          switchTab("token");
          loadTokenStory(mint);
        }
      });
    });

    // Presets
    $("token-presets").innerHTML = (obs.presets || [])
      .map((p) => `<button class="preset-pill" data-mint="${esc(p.mint)}">${esc(p.symbol)} • ${esc(p.name)}</button>`)
      .join("");
    document.querySelectorAll(".preset-pill").forEach((b) => {
      b.addEventListener("click", () => {
        $("input-mint").value = b.dataset.mint;
        loadTokenStory(b.dataset.mint);
      });
    });

    redrawActiveCharts();
    updateEmbedPreview();
  }

  function updateStressSlider() {
    if (!observatory) return;
    const shock = Number($("shock-slider").value || 0);
    const basePrice = observatory.treasuries.effective_sol_price_usd || observatory.sol_macro.price_usd || 0;
    const totalSol = observatory.treasuries.total_holdings_sol || 0;
    const curVal = observatory.treasuries.total_value_usd || 0;
    const simPrice = basePrice * (1 + shock / 100);
    const simVal = totalSol * simPrice;
    const delta = simVal - curVal;

    $("shock-label").textContent = `${shock >= 0 ? "+" : ""}${shock}%`;
    $("shock-price-badge").textContent = `Simulated SOL: $${simPrice.toFixed(2)}`;
    $("shock-summary").innerHTML = `
      <li>At <strong>$${simPrice.toFixed(2)}/SOL</strong>, public company treasuries (${fmtCompact(totalSol)} SOL) would be worth <strong>$${fmtCompact(simVal)}</strong> (${delta >= 0 ? "+" : ""}$${fmtCompact(delta)} vs. today).</li>
    `;
  }

  function drawTokenChart(tok) {
    const pMap = new Map((tok.price_series || []).map((p) => [new Date(p.ts * 1000).toISOString().slice(0, 10), p.close]));
    let labels = [];
    let prices = [];
    let holders = [];
    if ((tok.holder_series || []).length > 1) {
      labels = tok.holder_series.map((h) => h.ts.slice(5, 10));
      holders = tok.holder_series.map((h) => h.holders);
      prices = tok.holder_series.map((h) => pMap.get(h.ts.slice(0, 10)) || tok.price_usd || 0);
    } else {
      labels = (tok.price_series || []).map((p) => new Date(p.ts * 1000).toISOString().slice(5, 10));
      prices = (tok.price_series || []).map((p) => p.close);
    }
    drawDualLineChart($("chart-token-story"), labels, prices, holders, {
      primaryLabel: `${tok.symbol} Price`,
      secondaryLabel: "Onchain Holders",
    });
  }

  async function loadTokenStory(mint) {
    $("tok-title").textContent = "Loading token story...";
    try {
      const res = await fetch(`/api/token-story?mint=${encodeURIComponent(mint)}`);
      const tok = await res.json();
      if (tok.error) throw new Error(tok.error);
      currentToken = tok;
      $("tok-title").textContent = `${tok.name} (${tok.symbol})`;
      $("tok-mint-label").textContent = tok.mint;
      $("tok-verdict").textContent = tok.verdict;
      $("tok-verdict").className = `badge ${badgeClass(tok.verdict)}`;
      $("tok-explanation").textContent = tok.explanation;
      $("tok-metrics").innerHTML = [
        `<li>Price: <strong>$${tok.price_usd >= 1 ? tok.price_usd.toFixed(2) : tok.price_usd.toPrecision(4)}</strong> (${pctSpan(tok.price_change_30d_pct)} 30d)</li>`,
        `<li>Onchain Holders: <strong>${Number(tok.holders_current || 0).toLocaleString()}</strong> (30d: ${pctSpan(tok.holder_growth_30d_pct)} | 7d: ${pctSpan(tok.holder_growth_7d_pct)})</li>`,
        `<li>Combined Pool Liquidity: <strong>$${fmtCompact(tok.total_liquidity_usd)}</strong> • 24h Vol: <strong>$${fmtCompact(tok.total_volume_24h_usd)}</strong></li>`,
        `<li>Top-10 Holder Concentration: <strong>${tok.top10_concentration_pct}%</strong></li>`,
      ].join("");
      drawTokenChart(tok);
      updateEmbedPreview();
    } catch (err) {
      $("tok-title").textContent = "Token lookup failed";
      $("tok-explanation").textContent = err.message;
    }
  }

  function updateEmbedPreview() {
    const widget = $("embed-widget-select").value;
    const mint = (currentToken && currentToken.mint) || $("input-mint").value.trim() || "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN";
    const path = widget === "token" ? `/embed/token?mint=${encodeURIComponent(mint)}` : `/embed/${widget}`;
    const fullUrl = `${window.location.origin}${path}`;
    $("embed-code-box").textContent = `<iframe src="${fullUrl}" width="100%" height="360" style="border:0;border-radius:12px;overflow:hidden;" loading="lazy"></iframe>`;
    $("embed-preview").src = path;
  }

  async function auditWallet(addr) {
    $("wallet-summary").innerHTML = "<li>Auditing Solana Mainnet RPC &amp; CoinGecko holder momentum...</li>";
    try {
      const res = await fetch(`/api/wallet-audit?address=${encodeURIComponent(addr)}`);
      const w = await res.json();
      if (w.error) throw new Error(w.error);
      $("wallet-summary").innerHTML = `
        <li>Total Valued Balance: <strong>$${fmtCompact(w.total_value_usd)}</strong> (${w.sol_balance} SOL + ${w.spl_token_count} SPL mints)</li>
        <li>Liquidity Health Score: <strong>${w.liquidity_health_score}%</strong> of portfolio value sits in &gt;$50k liquidity pools or native SOL</li>
      `;
      $("table-wallet").innerHTML = (w.positions || [])
        .map(
          (p) => `<tr>
            <td><strong>${esc(p.symbol)}</strong> <span style="color:var(--muted)">${esc(p.name)}</span></td>
            <td>${Number(p.balance).toLocaleString()}</td>
            <td>$${fmtCompact(p.value_usd)}</td>
            <td>$${fmtCompact(p.reserve_usd)}</td>
            <td>${p.holder_growth_30d_pct != null ? pctSpan(p.holder_growth_30d_pct) : "-"}</td>
          </tr>`
        )
        .join("");
    } catch (err) {
      $("wallet-summary").innerHTML = `<li style="border-color:var(--rose);">Error: ${esc(err.message)}</li>`;
    }
  }

  async function connectPhantom() {
    const provider = window.solana || (window.phantom && window.phantom.solana);
    if (!provider || !provider.isPhantom) {
      $("blink-output").textContent = "Phantom wallet extension not detected in this browser. You can still paste any Solana address above or test the Blink Action API directly.";
      return;
    }
    const resp = await provider.connect();
    connectedWallet = resp.publicKey.toString();
    $("input-wallet").value = connectedWallet;
    await auditWallet(connectedWallet);
  }

  async function inspectBlink() {
    const res = await fetch("/api/actions/verify");
    const data = await res.json();
    $("blink-output").textContent = JSON.stringify(data, null, 2);
  }

  async function buildBlinkTx(signIt = false) {
    const account = ($("input-wallet").value || connectedWallet || "EXJHiMkj6NRFDfhWBMKccHNwdSpCT7tdvQeRf87yHm6T").trim();
    const res = await fetch("/api/actions/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ account }),
    });
    const data = await res.json();
    $("blink-output").textContent = JSON.stringify(data, null, 2);

    if (signIt) {
      const provider = window.solana || (window.phantom && window.phantom.solana);
      if (!provider || !provider.isPhantom) {
        $("blink-output").textContent += "\n\n[Info] Phantom not found in this browser — base64 transaction ready above for any Solana wallet/Blink client.";
        return;
      }
      if (!connectedWallet) {
        const c = await provider.connect();
        connectedWallet = c.publicKey.toString();
      }
      const bytes = Uint8Array.from(atob(data.transaction), (c) => c.charCodeAt(0));
      const signed = await provider.request({ method: "signAndSendTransaction", params: { message: bytes } });
      $("blink-output").textContent += `\n\nSigned & Submitted: ${JSON.stringify(signed)}`;
    }
  }

  async function loadObservatory(force = false) {
    const res = await fetch(`/api/observatory${force ? "?refresh=1" : ""}`);
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    renderObservatory(data);
    if (!currentToken && data.presets && data.presets.length) {
      $("input-mint").value = data.presets[0].mint;
      loadTokenStory(data.presets[0].mint);
    }
  }

  // Wire events
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  $("btn-refresh").addEventListener("click", () => loadObservatory(true));
  $("btn-export-png").addEventListener("click", () => {
    if (observatory) exportStoryPngCard(observatory.story, observatory);
  });
  $("btn-copy-md").addEventListener("click", () => navigator.clipboard?.writeText($("story-markdown").textContent));
  $("btn-copy-thread").addEventListener("click", () => navigator.clipboard?.writeText($("story-thread").textContent));
  $("shock-slider").addEventListener("input", updateStressSlider);
  $("btn-load-token").addEventListener("click", () => {
    const m = $("input-mint").value.trim();
    if (m) loadTokenStory(m);
  });
  $("embed-widget-select").addEventListener("change", updateEmbedPreview);
  $("btn-copy-embed").addEventListener("click", () => navigator.clipboard?.writeText($("embed-code-box").textContent));
  $("btn-audit-wallet").addEventListener("click", () => {
    const a = $("input-wallet").value.trim();
    if (a) auditWallet(a);
  });
  $("btn-sample-wallet").addEventListener("click", () => {
    const sample = "EXJHiMkj6NRFDfhWBMKccHNwdSpCT7tdvQeRf87yHm6T";
    $("input-wallet").value = sample;
    auditWallet(sample);
  });
  $("btn-connect-phantom").addEventListener("click", connectPhantom);
  $("btn-inspect-blink").addEventListener("click", inspectBlink);
  $("btn-build-blink-tx").addEventListener("click", () => buildBlinkTx(false));
  $("btn-sign-blink").addEventListener("click", () => buildBlinkTx(true));
  window.addEventListener("resize", redrawActiveCharts);

  loadObservatory(false).catch((err) => {
    $("story-headline").textContent = "Failed to load observatory: " + err.message;
  });
})();
