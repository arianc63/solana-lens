/* Shared Canvas Chart & Shareable PNG Card Renderer for Solana Lens + Embeds */

window.SolanaCharts = (() => {
  function fmtCompact(num) {
    if (num == null || Number.isNaN(num)) return "-";
    if (num === 0) return "0";
    const abs = Math.abs(num);
    if (abs >= 1e9) return (num / 1e9).toFixed(2) + "B";
    if (abs >= 1e6) return (num / 1e6).toFixed(2) + "M";
    if (abs >= 1e3) return (num / 1e3).toFixed(1) + "K";
    if (abs >= 1) return num.toFixed(2);
    return num.toPrecision(3);
  }

  function setupCanvas(canvas) {
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(300, rect.width || 600);
    const h = Math.max(200, rect.height || 300);
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    const ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);
    return { ctx, w, h };
  }

  function drawDualLineChart(canvas, labels, primary, secondary, opts = {}) {
    if (!canvas || !primary.length) return;
    const { ctx, w, h } = setupCanvas(canvas);
    const pad = { top: 28, right: 64, bottom: 34, left: 64 };
    const cw = w - pad.left - pad.right;
    const ch = h - pad.top - pad.bottom;

    ctx.clearRect(0, 0, w, h);

    // Grid
    ctx.strokeStyle = "rgba(30, 45, 69, 0.7)";
    ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const y = pad.top + (ch * i) / 4;
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(w - pad.right, y);
      ctx.stroke();
    }

    const pMin = Math.min(...primary);
    const pMax = Math.max(...primary);
    const pSpan = pMax - pMin || 1;

    const sValid = secondary && secondary.length === primary.length;
    const sMin = sValid ? Math.min(...secondary) : 0;
    const sMax = sValid ? Math.max(...secondary) : 1;
    const sSpan = sMax - sMin || 1;

    // Secondary area/bars (e.g. holders or volume)
    if (sValid) {
      ctx.beginPath();
      secondary.forEach((val, idx) => {
        const x = pad.left + (idx / Math.max(1, secondary.length - 1)) * cw;
        const y = pad.top + ch - ((val - sMin) / sSpan) * ch;
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.strokeStyle = opts.secondaryColor || "#38bdf8";
      ctx.lineWidth = 2;
      ctx.setLineDash([5, 4]);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // Primary line + gradient fill
    const grad = ctx.createLinearGradient(0, pad.top, 0, pad.top + ch);
    grad.addColorStop(0, "rgba(20, 241, 149, 0.28)");
    grad.addColorStop(1, "rgba(20, 241, 149, 0.01)");

    ctx.beginPath();
    primary.forEach((val, idx) => {
      const x = pad.left + (idx / Math.max(1, primary.length - 1)) * cw;
      const y = pad.top + ch - ((val - pMin) / pSpan) * ch;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = opts.primaryColor || "#14f195";
    ctx.lineWidth = 2.4;
    ctx.stroke();

    ctx.lineTo(pad.left + cw, pad.top + ch);
    ctx.lineTo(pad.left, pad.top + ch);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();

    // Axis labels
    ctx.fillStyle = "#8ea0b8";
    ctx.font = "11px Inter, sans-serif";
    ctx.textAlign = "right";
    for (let i = 0; i <= 4; i++) {
      const val = pMax - (pSpan * i) / 4;
      const y = pad.top + (ch * i) / 4 + 4;
      ctx.fillText((opts.primaryPrefix || "$") + fmtCompact(val), pad.left - 8, y);
    }

    if (sValid) {
      ctx.textAlign = "left";
      ctx.fillStyle = opts.secondaryColor || "#38bdf8";
      for (let i = 0; i <= 4; i++) {
        const val = sMax - (sSpan * i) / 4;
        const y = pad.top + (ch * i) / 4 + 4;
        ctx.fillText((opts.secondaryPrefix || "") + fmtCompact(val), w - pad.right + 8, y);
      }
    }

    // X-axis endpoints & midpoint
    ctx.fillStyle = "#8ea0b8";
    ctx.textAlign = "center";
    if (labels.length > 1) {
      const picks = [0, Math.floor(labels.length / 2), labels.length - 1];
      picks.forEach((idx) => {
        const x = pad.left + (idx / Math.max(1, labels.length - 1)) * cw;
        ctx.fillText(labels[idx], x, h - 10);
      });
    }

    // Legend top-left
    ctx.textAlign = "left";
    ctx.font = "600 11.5px Inter, sans-serif";
    ctx.fillStyle = opts.primaryColor || "#14f195";
    ctx.fillText("● " + (opts.primaryLabel || "Primary"), pad.left, 16);
    if (sValid) {
      ctx.fillStyle = opts.secondaryColor || "#38bdf8";
      ctx.fillText("┄ " + (opts.secondaryLabel || "Secondary"), pad.left + 140, 16);
    }
  }

  function drawHorizontalBarChart(canvas, items, opts = {}) {
    if (!canvas || !items.length) return;
    const { ctx, w, h } = setupCanvas(canvas);
    const pad = { top: 18, right: 155, bottom: 20, left: 155 };
    const cw = w - pad.left - pad.right;
    const ch = h - pad.top - pad.bottom;

    ctx.clearRect(0, 0, w, h);
    const slice = items.slice(0, opts.limit || 8);
    const maxVal = Math.max(...slice.map((d) => d.value), 1);
    const rowH = ch / slice.length;
    const barH = Math.min(24, rowH * 0.62);

    slice.forEach((item, i) => {
      const y = pad.top + i * rowH + (rowH - barH) / 2;
      const bw = Math.max(3, (item.value / maxVal) * cw);

      ctx.fillStyle = "#cbd5e1";
      ctx.font = "12px Inter, sans-serif";
      ctx.textAlign = "right";
      const label = item.label.length > 20 ? item.label.slice(0, 19) + "…" : item.label;
      ctx.fillText(label, pad.left - 10, y + barH * 0.72);

      const grad = ctx.createLinearGradient(pad.left, 0, pad.left + bw, 0);
      grad.addColorStop(0, item.colorStart || "#9945ff");
      grad.addColorStop(1, item.colorEnd || "#14f195");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.roundRect(pad.left, y, bw, barH, 5);
      ctx.fill();

      ctx.fillStyle = "#e6edf7";
      ctx.font = "600 11.5px Inter, sans-serif";
      ctx.textAlign = "left";
      ctx.fillText(item.valueText || fmtCompact(item.value), pad.left + bw + 8, y + barH * 0.72);
    });
  }

  function drawScatterChart(canvas, points) {
    if (!canvas || !points.length) return;
    const { ctx, w, h } = setupCanvas(canvas);
    const pad = { top: 28, right: 28, bottom: 38, left: 58 };
    const cw = w - pad.left - pad.right;
    const ch = h - pad.top - pad.bottom;

    ctx.clearRect(0, 0, w, h);

    const xs = points.map((p) => p.x);
    const ys = points.map((p) => p.y);
    const xMin = Math.min(0, ...xs);
    const xMax = Math.max(10, ...xs) * 1.12;
    const yMin = Math.min(-5, ...ys) * 1.1;
    const yMax = Math.max(10, ...ys) * 1.15;
    const xSpan = xMax - xMin || 1;
    const ySpan = yMax - yMin || 1;

    // Grid & zero line
    ctx.strokeStyle = "rgba(30, 45, 69, 0.75)";
    ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const y = pad.top + (ch * i) / 4;
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(w - pad.right, y);
      ctx.stroke();
    }

    const zeroY = pad.top + ch - ((0 - yMin) / ySpan) * ch;
    if (zeroY >= pad.top && zeroY <= pad.top + ch) {
      ctx.strokeStyle = "rgba(255,255,255,0.22)";
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(pad.left, zeroY);
      ctx.lineTo(w - pad.right, zeroY);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    const maxSize = Math.max(...points.map((p) => p.size || 1), 1);

    const sortedPts = [...points].sort((a, b) => a.x - b.x);
    sortedPts.forEach((p, idx) => {
      const cx = pad.left + ((p.x - xMin) / xSpan) * cw;
      const cy = pad.top + ch - ((p.y - yMin) / ySpan) * ch;
      const r = 7 + Math.sqrt((p.size || 1) / maxSize) * 16;

      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.fillStyle = p.y >= 0 ? "rgba(20, 241, 149, 0.25)" : "rgba(251, 113, 133, 0.25)";
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = p.y >= 0 ? "#14f195" : "#fb7185";
      ctx.stroke();

      ctx.fillStyle = "#e6edf7";
      ctx.font = "600 11px Inter, sans-serif";
      ctx.textAlign = "center";
      const labelY = idx % 2 === 1 && cy + r + 16 < h - 22 ? cy + r + 14 : cy - r - 6;
      ctx.fillText(p.label, cx, labelY);
    });

    ctx.fillStyle = "#8ea0b8";
    ctx.font = "11px Inter, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("Capital Velocity (24h Vol / Market Cap %)", pad.left + cw / 2, h - 10);

    ctx.textAlign = "right";
    for (let i = 0; i <= 4; i++) {
      const val = yMax - (ySpan * i) / 4;
      const y = pad.top + (ch * i) / 4 + 4;
      ctx.fillText(val.toFixed(1) + "%", pad.left - 8, y);
    }
  }

  function exportStoryPngCard(storyPayload, obs) {
    const c = document.createElement("canvas");
    c.width = 1200;
    c.height = 675;
    const ctx = c.getContext("2d");

    // Background
    const bg = ctx.createLinearGradient(0, 0, 1200, 675);
    bg.addColorStop(0, "#070b12");
    bg.addColorStop(1, "#111b2e");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, 1200, 675);

    // Accent top bar
    const bar = ctx.createLinearGradient(0, 0, 1200, 0);
    bar.addColorStop(0, "#9945ff");
    bar.addColorStop(1, "#14f195");
    ctx.fillStyle = bar;
    ctx.fillRect(0, 0, 1200, 6);

    ctx.fillStyle = "#14f195";
    ctx.font = "700 18px Inter, sans-serif";
    ctx.fillText("SOLANA LENS  •  CAPITAL & SURVIVAL INTELLIGENCE", 56, 56);

    ctx.fillStyle = "#e6edf7";
    ctx.font = "700 30px Inter, sans-serif";
    const words = (storyPayload.headline || "").split(" ");
    let line = "";
    let y = 108;
    for (const w of words) {
      const test = line + w + " ";
      if (ctx.measureText(test).width > 1080) {
        ctx.fillText(line.trim(), 56, y);
        line = w + " ";
        y += 38;
      } else {
        line = test;
      }
    }
    if (line.trim()) ctx.fillText(line.trim(), 56, y);

    // 4 KPI boxes
    const kpis = [
      ["SOL PRICE", "$" + (obs.sol_macro.price_usd || 0).toFixed(2), (obs.sol_macro.change_24h_pct >= 0 ? "+" : "") + obs.sol_macro.change_24h_pct + "% 24h"],
      ["PUBLIC TREASURIES", fmtCompact(obs.treasuries.total_holdings_sol) + " SOL", obs.treasuries.supply_dominance_pct + "% of supply (" + obs.treasuries.company_count + " firms)"],
      ["TOP VELOCITY", (obs.narratives[0]?.name || "-"), (obs.narratives[0]?.capital_velocity_pct || 0) + "% Vol/MCap"],
      ["NEW POOL >$10K", (obs.cohorts.new_pools_cohort?.above_10k_liquidity_pct || 0) + "%", (obs.cohorts.new_pools_cohort?.sub_5k_fragile_pct || 0) + "% sub-$5k fragile"],
    ];

    kpis.forEach((k, idx) => {
      const bx = 56 + idx * 276;
      const by = 215;
      ctx.fillStyle = "#0e1522";
      ctx.strokeStyle = "#1e2d45";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.roundRect(bx, by, 256, 128, 12);
      ctx.fill();
      ctx.stroke();

      ctx.fillStyle = "#8ea0b8";
      ctx.font = "600 13px Inter, sans-serif";
      ctx.fillText(k[0], bx + 18, by + 32);

      ctx.fillStyle = "#e6edf7";
      ctx.font = "700 26px Inter, sans-serif";
      ctx.fillText(k[1], bx + 18, by + 72);

      ctx.fillStyle = "#14f195";
      ctx.font = "600 14px Inter, sans-serif";
      ctx.fillText(k[2], bx + 18, by + 104);
    });

    // Takeaways
    ctx.fillStyle = "#8ea0b8";
    ctx.font = "700 15px Inter, sans-serif";
    ctx.fillText("KEY ANALYST FINDINGS", 56, 390);

    let ty = 426;
    (storyPayload.key_takeaways || []).slice(0, 4).forEach((t) => {
      ctx.fillStyle = "#14f195";
      ctx.fillText("▸", 56, ty);
      ctx.fillStyle = "#dbe5f4";
      ctx.font = "500 17px Inter, sans-serif";
      const clipped = t.length > 106 ? t.slice(0, 103) + "..." : t;
      ctx.fillText(clipped, 80, ty);
      ty += 44;
    });

    // Attribution footer
    ctx.fillStyle = "#8ea0b8";
    ctx.font = "500 14px Inter, sans-serif";
    ctx.fillText("Snapshot #" + (storyPayload.snapshot_hash || "") + "  •  Market & onchain data powered by CoinGecko API (coingecko.com)", 56, 638);

    const link = document.createElement("a");
    link.download = `solana-lens-brief-${storyPayload.snapshot_hash || "live"}.png`;
    link.href = c.toDataURL("image/png");
    link.click();
  }

  return {
    fmtCompact,
    drawDualLineChart,
    drawHorizontalBarChart,
    drawScatterChart,
    exportStoryPngCard,
  };
})();
