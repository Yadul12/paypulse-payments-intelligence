/* PayPulse Static Analytical Workbench — Client-Side Engine */
(() => {
  'use strict';

  const state = {
    data: {},
    filters: { startMonth: '', endMonth: '', category: 'ALL', rail: 'ALL', channel: 'ALL' },
    charts: {},
    tableSorts: {},
    activeTab: 'overview',
  };

  const COLORS = {
    cyan: '#06b6d4',
    indigo: '#6366f1',
    emerald: '#10b981',
    amber: '#f59e0b',
    rose: '#f43f5e',
    slate: '#64748b',
    violet: '#8b5cf6',
  };

  const fmtInt = (v) => (v == null || isNaN(v) ? '0' : Math.round(v).toLocaleString('en-US'));
  const fmtPct = (v, d = 2) => (v == null || isNaN(v) ? '0.00%' : `${Number(v).toFixed(d)}%`);
  const fmtUsdCompact = (v) => {
    if (v == null || isNaN(v)) return '$0';
    const abs = Math.abs(v), sign = v < 0 ? '-' : '';
    if (abs >= 1e9) return `${sign}$${(abs / 1e9).toFixed(2)}B`;
    if (abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(2)}M`;
    if (abs >= 1e3) return `${sign}$${(abs / 1e3).toFixed(1)}K`;
    return `${sign}$${abs.toFixed(2)}`;
  };
  const fmtUsdFull = (v) =>
    v == null || isNaN(v)
      ? '$0.00'
      : (v < 0 ? '-' : '') + '$' + Math.abs(Number(v)).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  const esc = (s) =>
    String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  Chart.defaults.color = '#94a3b8';
  Chart.defaults.borderColor = 'rgba(148, 163, 184, 0.12)';
  Chart.defaults.font.family = "'Inter', system-ui, sans-serif";
  Chart.defaults.font.size = 11;

  function renderChart(id, config) {
    const canvas = document.getElementById(id);
    if (!canvas) return;
    if (state.charts[id]) state.charts[id].destroy();
    state.charts[id] = new Chart(canvas.getContext('2d'), config);
  }

  async function loadAllData() {
    const files = ['metadata', 'overview', 'trends', 'segments', 'deep_dive', 'insights'];
    const loaded = await Promise.all(
      files.map((f) =>
        fetch(`./data/${f}.json`).then((r) => {
          if (!r.ok) throw new Error(`Failed to load ./data/${f}.json (${r.status})`);
          return r.json();
        })
      )
    );
    files.forEach((f, i) => { state.data[f] = loaded[i]; });
  }

  function populateFilters() {
    const f = state.data.metadata.filters;
    const s = document.getElementById('flt-start-month');
    const e = document.getElementById('flt-end-month');
    s.innerHTML = f.months.map((m) => `<option value="${m}">${m}</option>`).join('');
    e.innerHTML = f.months.map((m) => `<option value="${m}">${m}</option>`).join('');
    s.value = f.months[0];
    e.value = f.months[f.months.length - 1];
    state.filters.startMonth = f.months[0];
    state.filters.endMonth = f.months[f.months.length - 1];

    const fill = (id, list, allLbl) => {
      const el = document.getElementById(id);
      el.innerHTML = `<option value="ALL">${allLbl}</option>` + list.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join('');
      el.value = 'ALL';
    };
    fill('flt-category', f.categories, 'All Verticals (10)');
    fill('flt-rail', f.rails, 'All Payment Rails (7)');
    fill('flt-channel', f.channels, 'All Channels (5)');
  }

  function filterCube() {
    const { startMonth, endMonth, category, rail, channel } = state.filters;
    return state.data.overview.cube.filter((r) => {
      if (r.m < startMonth || r.m > endMonth) return false;
      if (category !== 'ALL' && r.c !== category) return false;
      if (rail !== 'ALL' && r.pm !== rail) return false;
      if (channel !== 'ALL' && r.ch !== channel) return false;
      return true;
    });
  }

  function aggregateKPIs(rows) {
    let n = 0, sn = 0, fn = 0, rn = 0, pn = 0;
    let tv = 0, sv = 0, fv = 0, rv = 0, fee = 0, refn = 0, refv = 0, lmdr = 0;
    for (const r of rows) {
      n += r.n; sn += r.sn; fn += r.fn; rn += r.rn; pn += r.pn;
      tv += r.tv; sv += r.sv; fv += r.fv; rv += r.rv;
      fee += r.fee; refn += r.refn; refv += r.refv; lmdr += r.lmdr;
    }
    const base = state.data.overview.baseline_kpis;
    return {
      total_transactions: n,
      successful_transactions: sn,
      failed_transactions: fn,
      reversed_transactions: rn,
      pending_transactions: pn,
      total_tpv: tv,
      settled_tpv: sv,
      failed_tpv: fv,
      reversed_tpv: rv,
      success_rate_pct: n > 0 ? (sn / n) * 100 : 0,
      failure_rate_pct: n > 0 ? (fn / n) * 100 : 0,
      reversal_rate_pct: n > 0 ? (rn / n) * 100 : 0,
      refund_count: refn,
      refund_value: refv,
      refund_rate_pct: sn > 0 ? (refn / sn) * 100 : 0,
      avg_ticket: n > 0 ? tv / n : 0,
      processing_fees: fee,
      lost_mdr: lmdr,
      unique_customers: base.unique_customers,
      active_merchants: base.active_merchants,
    };
  }

  function groupCube(rows, prop) {
    const m = new Map();
    for (const r of rows) {
      const k = r[prop];
      if (!m.has(k)) m.set(k, { key: k, n: 0, sn: 0, fn: 0, rn: 0, tv: 0, sv: 0, fv: 0, refn: 0, refv: 0, lmdr: 0 });
      const g = m.get(k);
      g.n += r.n; g.sn += r.sn; g.fn += r.fn; g.rn += r.rn;
      g.tv += r.tv; g.sv += r.sv; g.fv += r.fv;
      g.refn += r.refn; g.refv += r.refv; g.lmdr += r.lmdr;
    }
    return Array.from(m.values()).map((g) => ({
      ...g,
      succ_rate: g.n > 0 ? (g.sn / g.n) * 100 : 0,
      fail_rate: g.n > 0 ? (g.fn / g.n) * 100 : 0,
      rev_rate: g.n > 0 ? (g.rn / g.n) * 100 : 0,
      refund_rate: g.sn > 0 ? (g.refn / g.sn) * 100 : 0,
      avg_ticket: g.n > 0 ? g.tv / g.n : 0,
    }));
  }

  function renderKPIStrip(k) {
    const cards = [
      { key: 'total_transactions', label: 'Cleaned Transactions', val: fmtInt(k.total_transactions), sub: `${fmtInt(k.successful_transactions)} settled • Avg ${fmtUsdFull(k.avg_ticket)}`, cls: '' },
      { key: 'total_tpv', label: 'Total Payment Volume', val: fmtUsdCompact(k.total_tpv), sub: `Fees ${fmtUsdCompact(k.processing_fees)} • Lost MDR ${fmtUsdCompact(k.lost_mdr)}`, cls: '' },
      { key: 'settled_tpv', label: 'Settled Payment Value', val: fmtUsdCompact(k.settled_tpv), sub: `${fmtPct(k.total_tpv > 0 ? (k.settled_tpv / k.total_tpv) * 100 : 0)} of attempted TPV`, cls: 'good' },
      { key: 'success_rate', label: 'Payment Success Rate', val: fmtPct(k.success_rate_pct), sub: `Target benchmark: 88%–90%`, cls: k.success_rate_pct >= 85 ? 'good' : 'warn' },
      { key: 'failure_rate', label: 'Payment Failure Rate', val: fmtPct(k.failure_rate_pct), sub: `${fmtInt(k.failed_transactions)} failed (${fmtUsdCompact(k.failed_tpv)})`, cls: k.failure_rate_pct > 14 ? 'bad' : 'warn' },
      { key: 'reversal_rate', label: 'Reversal Rate', val: fmtPct(k.reversal_rate_pct), sub: `${fmtInt(k.reversed_transactions)} reversed (${fmtUsdCompact(k.reversed_tpv)})`, cls: 'warn' },
      { key: 'refund_rate', label: 'Processed Refund Rate', val: fmtPct(k.refund_rate_pct), sub: `${fmtInt(k.refund_count)} refunds (${fmtUsdCompact(k.refund_value)})`, cls: '' },
      { key: 'active_entities', label: 'Active Accounts (Portfolio)', val: `${fmtInt(k.unique_customers)} / ${fmtInt(k.active_merchants)}`, sub: `Customers / Active Merchants`, cls: 'good' },
    ];

    document.getElementById('kpi-strip').innerHTML = cards
      .map(
        (c) => `
      <div class="kpi-card">
        <div class="kpi-top">
          <span class="kpi-label">${esc(c.label)}</span>
          <button class="kpi-help" data-metric="${esc(c.key)}" title="Metric definition" type="button">?</button>
        </div>
        <div class="kpi-value">${esc(c.val)}</div>
        <div class="kpi-sub ${c.cls}">${esc(c.sub)}</div>
      </div>`
      )
      .join('');
    document.getElementById('active-slice-badge').textContent = `${fmtInt(k.total_transactions)} txns • ${fmtUsdCompact(k.total_tpv)}`;
  }

  function renderOverviewCharts(rows) {
    const byM = groupCube(rows, 'm').sort((a, b) => a.key.localeCompare(b.key));
    renderChart('chart-ov-monthly', {
      type: 'bar',
      data: {
        labels: byM.map((r) => r.key),
        datasets: [
          { label: 'Settled Value ($M)', data: byM.map((r) => +(r.sv / 1e6).toFixed(2)), backgroundColor: 'rgba(6, 182, 212, 0.78)', borderRadius: 4, yAxisID: 'y' },
          { label: 'Failed + Reversed ($M)', data: byM.map((r) => +((r.tv - r.sv) / 1e6).toFixed(2)), backgroundColor: 'rgba(244, 63, 94, 0.68)', borderRadius: 4, yAxisID: 'y' },
          { type: 'line', label: 'Success Rate (%)', data: byM.map((r) => +r.succ_rate.toFixed(2)), borderColor: COLORS.emerald, tension: 0.25, yAxisID: 'y1' },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        onClick: (_, els) => {
          if (els.length > 0) {
            const m = byM[els[0].index].key;
            state.filters.startMonth = m;
            state.filters.endMonth = m;
            document.getElementById('flt-start-month').value = m;
            document.getElementById('flt-end-month').value = m;
            refreshAll();
          }
        },
        scales: {
          y: { stacked: true, title: { display: true, text: 'TPV ($M)' } },
          x: { stacked: true },
          y1: { position: 'right', grid: { drawOnChartArea: false }, min: 75, max: 95, title: { display: true, text: 'Success Rate (%)' } },
        },
      },
    });

    const byPm = groupCube(rows, 'pm').sort((a, b) => b.fail_rate - a.fail_rate);
    renderChart('chart-ov-rails', {
      type: 'bar',
      data: {
        labels: byPm.map((r) => r.key),
        datasets: [
          { label: 'Attempted TPV ($M)', data: byPm.map((r) => +(r.tv / 1e6).toFixed(2)), backgroundColor: 'rgba(99, 102, 241, 0.72)', yAxisID: 'y' },
          { type: 'line', label: 'Failure Rate (%)', data: byPm.map((r) => +r.fail_rate.toFixed(2)), borderColor: COLORS.rose, yAxisID: 'y1' },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        onClick: (_, els) => {
          if (els.length > 0) {
            const pm = byPm[els[0].index].key;
            state.filters.rail = state.filters.rail === pm ? 'ALL' : pm;
            document.getElementById('flt-rail').value = state.filters.rail;
            refreshAll();
          }
        },
        scales: {
          y: { title: { display: true, text: 'TPV ($M)' } },
          y1: { position: 'right', grid: { drawOnChartArea: false }, title: { display: true, text: 'Failure Rate (%)' } },
        },
      },
    });

    const byCat = groupCube(rows, 'c').sort((a, b) => b.tv - a.tv);
    renderChart('chart-ov-categories', {
      type: 'bar',
      data: {
        labels: byCat.map((r) => r.key),
        datasets: [
          { label: 'TPV ($M)', data: byCat.map((r) => +(r.tv / 1e6).toFixed(2)), backgroundColor: COLORS.cyan, yAxisID: 'y' },
          { type: 'line', label: 'Success Rate (%)', data: byCat.map((r) => +r.succ_rate.toFixed(2)), borderColor: COLORS.amber, yAxisID: 'y1' },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { title: { display: true, text: 'TPV ($M)' } },
          y1: { position: 'right', grid: { drawOnChartArea: false }, min: 75, max: 95, title: { display: true, text: 'Success (%)' } },
        },
      },
    });

    const byCh = groupCube(rows, 'ch').sort((a, b) => b.tv - a.tv);
    renderChart('chart-ov-channels', {
      type: 'bar',
      data: {
        labels: byCh.map((r) => r.key),
        datasets: [
          { label: 'TPV ($M)', data: byCh.map((r) => +(r.tv / 1e6).toFixed(2)), backgroundColor: COLORS.emerald, yAxisID: 'y' },
          { type: 'line', label: 'Failure Rate (%)', data: byCh.map((r) => +r.fail_rate.toFixed(2)), borderColor: COLORS.rose, yAxisID: 'y1' },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { title: { display: true, text: 'TPV ($M)' } },
          y1: { position: 'right', grid: { drawOnChartArea: false }, title: { display: true, text: 'Failure (%)' } },
        },
      },
    });

    // Rail scorecard table (filtered!)
    state.currentRailRows = byPm.map((r) => ({
      rail: r.key, txns: r.n, tpv: r.tv, settled_tpv: r.sv, avg_ticket: r.avg_ticket,
      success_rate: r.succ_rate, failure_rate: r.fail_rate, reversal_rate: r.rev_rate, refund_rate: r.refund_rate,
    }));
    renderSortableTable(
      'table-rails',
      [
        { key: 'rail', label: 'Payment Rail' },
        { key: 'txns', label: 'Transactions', num: true, fmt: fmtInt },
        { key: 'tpv', label: 'Attempted TPV', num: true, fmt: fmtUsdCompact },
        { key: 'settled_tpv', label: 'Settled Value', num: true, fmt: fmtUsdCompact },
        { key: 'avg_ticket', label: 'Avg Ticket', num: true, fmt: fmtUsdFull },
        { key: 'success_rate', label: 'Success %', num: true, fmt: (v) => fmtPct(v) },
        { key: 'failure_rate', label: 'Failure %', num: true, fmt: (v) => fmtPct(v) },
        { key: 'reversal_rate', label: 'Reversal %', num: true, fmt: (v) => fmtPct(v) },
        { key: 'refund_rate', label: 'Refund %', num: true, fmt: (v) => fmtPct(v) },
      ],
      state.currentRailRows,
      'search-rail-table'
    );
  }

  function renderPerformanceTab() {
    const hr = state.data.trends.hourly_profile;
    renderChart('chart-perf-hourly', {
      type: 'bar',
      data: {
        labels: hr.map((r) => `${String(r.hour).padStart(2, '0')}:00`),
        datasets: [
          { label: 'Failed TPV ($K)', data: hr.map((r) => +(r.fail_val / 1e3).toFixed(1)), backgroundColor: 'rgba(244, 63, 94, 0.65)', yAxisID: 'y' },
          { type: 'line', label: 'Failure Rate (%)', data: hr.map((r) => r.fail_rate_pct), borderColor: COLORS.amber, tension: 0.25, yAxisID: 'y1' },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { title: { display: true, text: 'Failed Volume ($K)' } },
          y1: { position: 'right', grid: { drawOnChartArea: false }, title: { display: true, text: 'Failure Rate (%)' } },
        },
      },
    });

    const sdk = state.data.segments.sdk_versions;
    renderChart('chart-perf-sdk', {
      type: 'bar',
      data: {
        labels: sdk.map((r) => r.gateway_version),
        datasets: [
          { label: 'Success Rate (%)', data: sdk.map((r) => r.success_rate_pct), backgroundColor: COLORS.emerald },
          { label: 'Failure Rate (%)', data: sdk.map((r) => r.failure_rate_pct), backgroundColor: COLORS.rose },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false, scales: { y: { title: { display: true, text: 'Rate (%)' } } } },
    });

    const tk = state.data.segments.ticket_buckets;
    renderChart('chart-perf-tickets', {
      type: 'bar',
      data: {
        labels: tk.map((r) => r.bucket),
        datasets: [
          { label: 'Transactions', data: tk.map((r) => r.txns), backgroundColor: 'rgba(6, 182, 212, 0.72)', yAxisID: 'y' },
          { type: 'line', label: 'Failure Rate (%)', data: tk.map((r) => r.failure_rate_pct), borderColor: COLORS.rose, yAxisID: 'y1' },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { title: { display: true, text: 'Transactions' } },
          y1: { position: 'right', grid: { drawOnChartArea: false }, title: { display: true, text: 'Failure Rate (%)' } },
        },
      },
    });

    const seg = state.data.segments.customer_segments;
    renderChart('chart-perf-segments', {
      type: 'bar',
      data: {
        labels: seg.map((r) => r.customer_segment),
        datasets: [
          { label: 'Total TPV ($M)', data: seg.map((r) => +(r.tpv / 1e6).toFixed(2)), backgroundColor: COLORS.indigo, yAxisID: 'y' },
          { type: 'line', label: 'Avg Ticket ($)', data: seg.map((r) => r.avg_ticket), borderColor: COLORS.amber, yAxisID: 'y1' },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { title: { display: true, text: 'TPV ($M)' } },
          y1: { position: 'right', grid: { drawOnChartArea: false }, title: { display: true, text: 'Avg Ticket ($)' } },
        },
      },
    });
  }

  function renderFailuresTab() {
    const dd = state.data.deep_dive;
    const fr = dd.failure_reasons;
    state.currentFailureRows = fr;
    renderChart('chart-fail-reasons', {
      type: 'bar',
      data: {
        labels: fr.map((r) => r.failure_reason),
        datasets: [
          { label: 'Failed Txns', data: fr.map((r) => r.txns), backgroundColor: fr.map((r) => (r.is_technical ? COLORS.amber : COLORS.rose)), borderRadius: 4 },
        ],
      },
      options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
    });

    const ret = dd.retry_funnel;
    renderChart('chart-fail-retries', {
      type: 'bar',
      data: {
        labels: ret.map((r) => r.attempt_bucket),
        datasets: [
          { label: 'Settled TPV ($M)', data: ret.map((r) => +(r.settled_tpv / 1e6).toFixed(2)), backgroundColor: COLORS.emerald, yAxisID: 'y' },
          { type: 'line', label: 'Final Success Rate (%)', data: ret.map((r) => r.success_rate_pct), borderColor: COLORS.cyan, yAxisID: 'y1' },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { title: { display: true, text: 'Settled TPV ($M)' } },
          y1: { position: 'right', grid: { drawOnChartArea: false }, min: 0, max: 100, title: { display: true, text: 'Success (%)' } },
        },
      },
    });

    const ref = dd.refund_by_category;
    renderChart('chart-fail-refunds', {
      type: 'bar',
      data: {
        labels: ref.map((r) => r.merchant_category),
        datasets: [
          { label: 'Refund Rate (%)', data: ref.map((r) => r.refund_rate_pct), backgroundColor: COLORS.rose, yAxisID: 'y' },
          { label: 'Refund Value ($K)', data: ref.map((r) => +(r.refund_val / 1e3).toFixed(1)), backgroundColor: 'rgba(99, 102, 241, 0.55)', yAxisID: 'y1' },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { title: { display: true, text: 'Refund Rate (%)' } },
          y1: { position: 'right', grid: { drawOnChartArea: false }, title: { display: true, text: 'Refund Value ($K)' } },
        },
      },
    });

    const sla = dd.refund_sla_buckets;
    renderChart('chart-fail-sla', {
      type: 'bar',
      data: {
        labels: sla.map((r) => r.bucket),
        datasets: [{ label: 'Processed Refunds', data: sla.map((r) => r.count), backgroundColor: [COLORS.emerald, COLORS.cyan, COLORS.amber, COLORS.rose], borderRadius: 4 }],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
    });

    renderSortableTable(
      'table-failures',
      [
        { key: 'failure_reason', label: 'Decline / Failure Reason' },
        { key: 'classification', label: 'Category' },
        { key: 'txns', label: 'Failed Txns', num: true, fmt: fmtInt },
        { key: 'share_pct', label: 'Share of Fails %', num: true, fmt: (v) => fmtPct(v) },
        { key: 'lost_val', label: 'Lost Demand ($)', num: true, fmt: fmtUsdFull },
      ],
      fr,
      null
    );
  }

  function renderMerchantsTab() {
    const dd = state.data.deep_dive;
    const par = dd.merchant_pareto;
    renderChart('chart-merch-pareto', {
      type: 'line',
      data: {
        labels: par.map((r) => `Top ${r.pct_merchants}%`),
        datasets: [
          { label: 'Cumulative TPV Share (%)', data: par.map((r) => r.cum_tpv_share_pct), borderColor: COLORS.cyan, backgroundColor: 'rgba(6, 182, 212, 0.18)', fill: true, tension: 0.25 },
          { label: 'Equality Line (%)', data: par.map((r) => r.pct_merchants), borderColor: COLORS.slate, borderDash: [5, 5], pointRadius: 0 },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false, scales: { y: { max: 100, title: { display: true, text: 'Cumulative TPV (%)' } } } },
    });

    const tiers = state.data.segments.merchant_tiers;
    renderChart('chart-merch-tiers', {
      type: 'bar',
      data: {
        labels: tiers.map((r) => r.merchant_tier),
        datasets: [
          { label: 'Total TPV ($M)', data: tiers.map((r) => +(r.tpv / 1e6).toFixed(2)), backgroundColor: COLORS.indigo, yAxisID: 'y' },
          { type: 'line', label: 'Success Rate (%)', data: tiers.map((r) => r.success_rate_pct), borderColor: COLORS.emerald, yAxisID: 'y1' },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { title: { display: true, text: 'TPV ($M)' } },
          y1: { position: 'right', grid: { drawOnChartArea: false }, min: 75, max: 95, title: { display: true, text: 'Success (%)' } },
        },
      },
    });

    const mRows = dd.merchants_scorecard;
    state.currentMerchantRows = mRows;
    renderSortableTable(
      'table-merchants',
      [
        { key: 'merchant_id', label: 'ID' },
        { key: 'merchant_name', label: 'Merchant Name' },
        { key: 'merchant_category', label: 'Vertical' },
        { key: 'merchant_tier', label: 'Tier' },
        { key: 'gateway_version', label: 'SDK' },
        { key: 'txns', label: 'Txns', num: true, fmt: fmtInt },
        { key: 'tpv', label: 'Total TPV', num: true, fmt: fmtUsdCompact },
        { key: 'success_rate_pct', label: 'Success %', num: true, fmt: (v) => fmtPct(v) },
        { key: 'failure_rate_pct', label: 'Failure %', num: true, fmt: (v) => fmtPct(v) },
        { key: 'refund_rate_pct', label: 'Refund %', num: true, fmt: (v) => fmtPct(v) },
      ],
      mRows,
      'search-merchant-table'
    );
  }

  function renderAnomaliesTab() {
    const daily = state.data.trends.daily_timeseries;
    renderChart('chart-anom-daily', {
      type: 'line',
      data: {
        labels: daily.map((r) => r.txn_date),
        datasets: [
          {
            label: 'Daily Failure Rate (%)',
            data: daily.map((r) => r.fail_rate_pct),
            borderColor: COLORS.cyan,
            pointRadius: daily.map((r) => (r.is_daily_spike ? 5 : 0)),
            pointBackgroundColor: COLORS.rose,
            borderWidth: 1.5,
          },
          { label: '14-Day Rolling Avg (%)', data: daily.map((r) => r.prior_14d_avg), borderColor: COLORS.amber, borderDash: [4, 4], pointRadius: 0, borderWidth: 1.5 },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false, scales: { x: { ticks: { maxTicksLimit: 12 } }, y: { title: { display: true, text: 'Daily Failure Rate (%)' } } } },
    });

    const anom = state.data.deep_dive.anomalies;
    renderChart('chart-anom-rules', {
      type: 'bar',
      data: {
        labels: anom.rule_counts.map((r) => r.rule),
        datasets: [{ label: 'Flagged Signals (Analyst Triage)', data: anom.rule_counts.map((r) => r.count), backgroundColor: [COLORS.amber, COLORS.indigo, COLORS.cyan, COLORS.rose, COLORS.violet], borderRadius: 4 }],
      },
      options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
    });

    renderSortableTable(
      'table-anom-velocity',
      [
        { key: 'customer_id', label: 'Account ID' },
        { key: 'customer_segment', label: 'Segment' },
        { key: 'peak_txns_in_3h', label: 'Peak Txns / 3h', num: true, fmt: fmtInt },
        { key: 'flagged_txn_count', label: 'Flagged Txns', num: true, fmt: fmtInt },
        { key: 'total_flagged_value_usd', label: 'Flagged Value', num: true, fmt: fmtUsdFull },
      ],
      anom.velocity_customers,
      null
    );

    renderSortableTable(
      'table-anom-failures',
      [
        { key: 'customer_id', label: 'Account ID' },
        { key: 'peak_fails_in_1h', label: 'Peak Fails / 1h', num: true, fmt: fmtInt },
        { key: 'flagged_failed_txns', label: 'Flagged Fails', num: true, fmt: fmtInt },
        { key: 'failed_value_usd', label: 'Failed Value', num: true, fmt: fmtUsdFull },
        { key: 'primary_reason', label: 'Primary Reason' },
      ],
      anom.repeated_fail_customers,
      null
    );

    state.currentAnomalyRows = anom.flagged_queue;
    renderSortableTable(
      'table-anomalies',
      [
        { key: 'transaction_id', label: 'Transaction ID' },
        { key: 'timestamp', label: 'Timestamp' },
        { key: 'merchant_category', label: 'Vertical' },
        { key: 'method_name', label: 'Payment Rail' },
        { key: 'amount', label: 'Amount', num: true, fmt: fmtUsdFull },
        { key: 'status', label: 'Status' },
        { key: 'anomaly_reasons', label: 'Triage Signal(s)' },
        { key: 'cat_z_score', label: 'Cat Z', num: true, fmt: (v) => Number(v).toFixed(2) },
        { key: 'txns_in_3h_window', label: '3h Burst', num: true, fmt: fmtInt },
        { key: 'failed_in_1h_window', label: '1h Fails', num: true, fmt: fmtInt },
      ],
      anom.flagged_queue,
      'search-anomaly-table'
    );
  }

  function renderInsightsTab() {
    const ins = state.data.insights;
    const drawCards = (q = '') => {
      const term = q.trim().toLowerCase();
      const list = ins.insights.filter(
        (x) => !term || x.title.toLowerCase().includes(term) || x.supporting_analysis.toLowerCase().includes(term) || x.recommended_action.toLowerCase().includes(term)
      );
      document.getElementById('insights-grid').innerHTML = list
        .map(
          (x) => `
        <article class="insight-card">
          <div class="insight-head">
            <h3 class="insight-title">${esc(x.id)}: ${esc(x.title)}</h3>
            <span class="tag ${x.priority.startsWith('P0') ? 'tag-red' : x.priority.startsWith('P1') ? 'tag-amber' : 'tag-cyan'}">${esc(x.priority)}</span>
          </div>
          <div class="insight-row"><strong>Headline Metric:</strong> <span class="tag tag-green">${esc(x.metric)}</span></div>
          <div class="insight-row"><strong>Supporting Analysis:</strong> ${esc(x.supporting_analysis)}</div>
          <div class="insight-row"><strong>Interpretation:</strong> ${esc(x.business_interpretation)}</div>
          <div class="insight-row"><strong>Recommended Action:</strong> ${esc(x.recommended_action)}</div>
          <div class="insight-row"><strong>Monitoring KPI:</strong> ${esc(x.monitoring_kpi)}</div>
        </article>`
        )
        .join('');
    };
    drawCards();
    document.getElementById('search-insights').addEventListener('input', (e) => drawCards(e.target.value));

    renderSortableTable(
      'table-roadmap',
      [
        { key: 'horizon', label: 'Horizon' },
        { key: 'initiative', label: 'Operational Initiative' },
        { key: 'targets', label: 'Target Insights' },
        { key: 'focus', label: 'Expected Operational Focus' },
      ],
      ins.roadmap,
      null
    );

    const dq = ins.data_quality_audit;
    if (dq && dq.table_counts) {
      const rows = Object.entries(dq.table_counts)
        .map(([k, v]) => `<tr><td><code>${esc(k)}</code></td><td class="num">${fmtInt(v)}</td></tr>`)
        .join('');
      document.getElementById('dq-summary-box').innerHTML = `
        <div class="table-scroll"><table class="data-table"><thead><tr><th>Warehouse Table</th><th class="num">Cleaned Row Count</th></tr></thead><tbody>${rows}</tbody></table></div>`;
    }

    const figs = state.data.metadata.figures || [];
    document.getElementById('figures-gallery').innerHTML = figs
      .map(
        (f) => `
      <div class="figure-card">
        <img src="./figures/${esc(f.filename)}" alt="${esc(f.label)}" loading="lazy" />
        <div class="figure-caption">${esc(f.label)}</div>
      </div>`
      )
      .join('');
  }

  function renderSortableTable(containerId, columns, rows, searchInputId) {
    const container = document.getElementById(containerId);
    if (!container) return;
    const render = () => {
      const q = searchInputId ? (document.getElementById(searchInputId)?.value || '').trim().toLowerCase() : '';
      let filtered = q ? rows.filter((r) => columns.some((c) => String(r[c.key] ?? '').toLowerCase().includes(q))) : [...rows];
      const sort = state.tableSorts[containerId];
      if (sort) {
        filtered.sort((a, b) => {
          const av = a[sort.key], bv = b[sort.key];
          if (av == null && bv == null) return 0;
          if (av == null) return 1;
          if (bv == null) return -1;
          if (typeof av === 'number' && typeof bv === 'number') return sort.asc ? av - bv : bv - av;
          return sort.asc ? String(av).localeCompare(String(bv)) : String(bv).localeCompare(String(av));
        });
      }
      const ths = columns
        .map((c) => {
          const arrow = sort && sort.key === c.key ? (sort.asc ? ' ▲' : ' ▼') : '';
          return `<th class="${c.num ? 'num' : ''}" data-col="${esc(c.key)}">${esc(c.label)}${arrow}</th>`;
        })
        .join('');
      const trs = filtered
        .map((r) => `<tr>${columns.map((c) => `<td class="${c.num ? 'num' : ''}">${esc(c.fmt ? c.fmt(r[c.key]) : r[c.key] ?? '—')}</td>`).join('')}</tr>`)
        .join('');
      container.innerHTML = `<table class="data-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`;
      container.querySelectorAll('thead th').forEach((th) => {
        th.addEventListener('click', () => {
          const key = th.dataset.col;
          const prev = state.tableSorts[containerId];
          state.tableSorts[containerId] = { key, asc: prev && prev.key === key ? !prev.asc : false };
          render();
        });
      });
    };
    render();
    if (searchInputId) {
      const inp = document.getElementById(searchInputId);
      if (inp && !inp.dataset.bound) {
        inp.dataset.bound = '1';
        inp.addEventListener('input', render);
      }
    }
  }

  function downloadFile(filename, content, mime = 'text/csv;charset=utf-8;') {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); a.remove();
    URL.revokeObjectURL(url);
  }

  function toCSV(rows) {
    if (!rows || rows.length === 0) return '';
    const keys = Object.keys(rows[0]);
    const escCsv = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    return [keys.join(','), ...rows.map((r) => keys.map((k) => escCsv(r[k])).join(','))].join('\n');
  }

  function openModal(title, html) {
    document.getElementById('modal-title').textContent = title;
    document.getElementById('modal-body').innerHTML = html;
    document.getElementById('modal-backdrop').classList.add('open');
  }

  function refreshAll() {
    const rows = filterCube();
    const k = aggregateKPIs(rows);
    state.currentKPIs = k;
    renderKPIStrip(k);
    renderOverviewCharts(rows);
  }

  function bindEvents() {
    document.querySelectorAll('.tab-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'));
        document.querySelectorAll('.tab-panel').forEach((p) => p.classList.remove('active'));
        btn.classList.add('active');
        state.activeTab = btn.dataset.tab;
        document.getElementById(`panel-${state.activeTab}`).classList.add('active');
      });
    });

    const bindSel = (id, key) => {
      document.getElementById(id).addEventListener('change', (e) => {
        state.filters[key] = e.target.value;
        if (state.filters.startMonth > state.filters.endMonth) {
          state.filters.endMonth = state.filters.startMonth;
          document.getElementById('flt-end-month').value = state.filters.endMonth;
        }
        refreshAll();
      });
    };
    bindSel('flt-start-month', 'startMonth');
    bindSel('flt-end-month', 'endMonth');
    bindSel('flt-category', 'category');
    bindSel('flt-rail', 'rail');
    bindSel('flt-channel', 'channel');

    document.getElementById('btn-reset-filters').addEventListener('click', () => {
      const ms = state.data.metadata.filters.months;
      state.filters = { startMonth: ms[0], endMonth: ms[ms.length - 1], category: 'ALL', rail: 'ALL', channel: 'ALL' };
      document.getElementById('flt-start-month').value = ms[0];
      document.getElementById('flt-end-month').value = ms[ms.length - 1];
      document.getElementById('flt-category').value = 'ALL';
      document.getElementById('flt-rail').value = 'ALL';
      document.getElementById('flt-channel').value = 'ALL';
      refreshAll();
    });

    const dd = document.getElementById('export-dropdown');
    document.getElementById('btn-export-toggle').addEventListener('click', (e) => { e.stopPropagation(); dd.classList.toggle('open'); });
    document.addEventListener('click', () => dd.classList.remove('open'));

    document.querySelectorAll('[data-export]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const t = btn.dataset.export;
        if (t === 'kpi-csv') downloadFile('paypulse_filtered_kpis.csv', toCSV([{ ...state.filters, ...state.currentKPIs }]));
        if (t === 'merchant-csv') downloadFile('paypulse_merchant_scorecard.csv', toCSV(state.currentMerchantRows));
        if (t === 'anomaly-csv') downloadFile('paypulse_anomaly_triage_queue.csv', toCSV(state.currentAnomalyRows));
        if (t === 'exec-md') downloadFile('PayPulse_Executive_Insights_Report.md', state.data.insights.executive_report_md, 'text/markdown;charset=utf-8;');
        if (t === 'dict-md') downloadFile('PayPulse_Data_Dictionary.md', state.data.insights.data_dictionary_md, 'text/markdown;charset=utf-8;');
      });
    });

    document.querySelectorAll('[data-table-csv]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const k = btn.dataset.tableCsv;
        if (k === 'rails') downloadFile('paypulse_rail_scorecard.csv', toCSV(state.currentRailRows));
        if (k === 'failures') downloadFile('paypulse_failure_reasons.csv', toCSV(state.currentFailureRows));
        if (k === 'merchants') downloadFile('paypulse_merchant_scorecard.csv', toCSV(state.currentMerchantRows));
        if (k === 'anomalies') downloadFile('paypulse_anomaly_triage_queue.csv', toCSV(state.currentAnomalyRows));
      });
    });

    const showGlossary = (hl = null) => {
      const defs = state.data.metadata.metric_definitions;
      const html = Object.entries(defs)
        .map(
          ([k, d]) => `
        <div style="padding:10px 12px; margin-bottom:8px; border-radius:8px; border:1px solid ${k === hl ? 'var(--accent)' : 'var(--border-subtle)'}; background:${k === hl ? 'var(--accent-soft)' : 'rgba(15,23,42,0.6)'}">
          <div style="font-weight:700; color:#fff;">${esc(d.name)}</div>
          <div style="font-size:12px; color:#cbd5e1; margin-top:3px;">${esc(d.formula)}</div>
          <div style="font-size:11.5px; color:#94a3b8; margin-top:3px;">${esc(d.notes)}</div>
        </div>`
        )
        .join('');
      openModal('Canonical Payment Metric Definitions', html);
    };
    document.getElementById('btn-glossary').addEventListener('click', () => showGlossary(null));
    document.getElementById('kpi-strip').addEventListener('click', (e) => {
      const h = e.target.closest('.kpi-help');
      if (h) showGlossary(h.dataset.metric);
    });

    document.getElementById('modal-close').addEventListener('click', () => document.getElementById('modal-backdrop').classList.remove('open'));
    document.getElementById('modal-backdrop').addEventListener('click', (e) => {
      if (e.target.id === 'modal-backdrop') e.target.classList.remove('open');
    });
  }

  async function init() {
    try {
      await loadAllData();
      const meta = state.data.metadata;
      document.getElementById('pill-window').textContent = `Window: ${meta.date_start} to ${meta.date_end}`;
      document.getElementById('pill-built').textContent = `Snapshot Built: ${meta.built_at_utc}`;
      document.getElementById('footer-meta').textContent = `Window ${meta.date_start} to ${meta.date_end} • Built ${meta.built_at_utc} • 100% Synthetic Dataset`;
      populateFilters();
      bindEvents();
      refreshAll();
      renderPerformanceTab();
      renderFailuresTab();
      renderMerchantsTab();
      renderAnomaliesTab();
      renderInsightsTab();
    } catch (err) {
      document.querySelector('main.container').innerHTML = `<div class="callout callout-warn"><strong>Failed to load static snapshot:</strong> ${esc(err.message)}</div>`;
      console.error(err);
    }
  }

  document.addEventListener('DOMContentLoaded', init);
})();
