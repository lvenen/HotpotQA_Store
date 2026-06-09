const palette = ["#1f6feb", "#16875d", "#c26a16", "#7457d6", "#c0342b", "#138aa0"];

const statusEl = document.querySelector("#status");
const totalDocsEl = document.querySelector("#totalDocs");
const splitCountEl = document.querySelector("#splitCount");
const typeCountEl = document.querySelector("#typeCount");
const resultsEl = document.querySelector("#results");
const detailEl = document.querySelector("#detail");
const answerBoxEl = document.querySelector("#answerBox");
const resultCountEl = document.querySelector("#resultCount");
const clusterLegendEl = document.querySelector("#clusterLegend");

const charts = {};

function formatNumber(value) {
  return new Intl.NumberFormat("zh-CN").format(value || 0);
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  if (response.status === 401) {
    window.location.href = "/login";
    return {};
  }
  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || response.statusText);
  }
  return response.json();
}

function chart(id) {
  if (!window.echarts) return null;
  if (!charts[id]) charts[id] = echarts.init(document.getElementById(id));
  return charts[id];
}

function setChart(id, option) {
  const instance = chart(id);
  if (!instance) {
    document.getElementById(id).textContent = "ECharts 加载失败，请检查网络或改用本地 echarts.min.js。";
    return;
  }
  instance.setOption({
    color: palette,
    textStyle: { fontFamily: "Arial, Microsoft YaHei, sans-serif" },
    tooltip: { trigger: "item", backgroundColor: "#172033", borderWidth: 0, textStyle: { color: "#fff" } },
    ...option,
  });
}

function currentParams() {
  const params = new URLSearchParams();
  const q = document.querySelector("#queryInput").value.trim();
  const split = document.querySelector("#splitFilter").value;
  const type = document.querySelector("#typeFilter").value;
  if (q) params.set("q", q);
  if (split) params.set("split", split);
  if (type) params.set("type", type);
  params.set("limit", "20");
  return params;
}

async function loadStats() {
  const health = await fetchJson("/api/health");
  statusEl.textContent = "MongoDB 已连接";
  statusEl.classList.add("ok");

  const [stats, dashboard] = await Promise.all([
    fetchJson("/api/stats"),
    fetchJson("/api/dashboard"),
  ]);

  totalDocsEl.textContent = formatNumber(stats.total || health.documents);
  splitCountEl.textContent = stats.by_split.length;
  typeCountEl.textContent = stats.by_type.length;
  renderStatsCharts(stats, dashboard);
}

function renderStatsCharts(stats, dashboard) {
  setChart("splitChart", {
    title: { text: "数据集占比", left: 12, top: 8, textStyle: { fontSize: 15 } },
    legend: { bottom: 4 },
    series: [{
      name: "数据量",
      type: "pie",
      radius: ["42%", "70%"],
      center: ["50%", "50%"],
      data: stats.by_split.map((row) => ({ name: row._id, value: row.count })),
      label: { formatter: "{b}\n{d}%" },
    }],
  });

  setChart("typeChart", {
    title: { text: "问题类型分布", left: 12, top: 8, textStyle: { fontSize: 15 } },
    grid: { left: 112, right: 24, top: 54, bottom: 28 },
    xAxis: { type: "value", axisLabel: { formatter: (value) => formatNumber(value) } },
    yAxis: { type: "category", data: stats.by_type.map((row) => row._id).reverse() },
    series: [{
      type: "bar",
      data: stats.by_type.map((row) => row.count).reverse(),
      barWidth: 16,
      itemStyle: { borderRadius: [0, 8, 8, 0] },
    }],
  });

  setChart("hopChart", {
    title: { text: "多跳路径长度", left: 12, top: 8, textStyle: { fontSize: 15 } },
    grid: { left: 48, right: 24, top: 54, bottom: 36 },
    xAxis: { type: "category", data: stats.hop_counts.map((row) => `${row._id} hop`) },
    yAxis: { type: "value", axisLabel: { formatter: (value) => formatNumber(value) } },
    series: [{
      name: "数量",
      type: "bar",
      data: stats.hop_counts.map((row) => row.count),
      itemStyle: { borderRadius: [8, 8, 0, 0] },
    }],
  });

  const answerRows = dashboard.answer_lengths.map((row) => ({
    name: typeof row._id === "number" ? `${row._id}+ words` : String(row._id),
    value: row.count,
  }));
  setChart("answerChart", {
    title: { text: "答案长度分布", left: 12, top: 8, textStyle: { fontSize: 15 } },
    legend: { bottom: 4 },
    series: [{
      type: "pie",
      radius: "68%",
      center: ["50%", "52%"],
      roseType: "radius",
      data: answerRows,
    }],
  });

  setChart("entityChart", {
    title: { text: "上下文实体数量", left: 12, top: 8, textStyle: { fontSize: 15 } },
    grid: { left: 54, right: 24, top: 54, bottom: 36 },
    xAxis: { type: "category", data: dashboard.entity_counts.map((row) => `${row._id}+`) },
    yAxis: { type: "value", axisLabel: { formatter: (value) => formatNumber(value) } },
    series: [{
      type: "line",
      smooth: true,
      symbolSize: 8,
      areaStyle: { opacity: 0.14 },
      data: dashboard.entity_counts.map((row) => row.count),
    }],
  });

  const splits = [...new Set(dashboard.split_type.map((row) => row._id.split))];
  const types = [...new Set(dashboard.split_type.map((row) => row._id.type))];
  const heatData = dashboard.split_type.map((row) => [
    splits.indexOf(row._id.split),
    types.indexOf(row._id.type),
    row.count,
  ]);
  const maxValue = Math.max(...dashboard.split_type.map((row) => row.count), 1);
  setChart("matrixChart", {
    title: { text: "数据集 x 类型热力图", left: 12, top: 8, textStyle: { fontSize: 15 } },
    grid: { left: 112, right: 24, top: 64, bottom: 40 },
    xAxis: { type: "category", data: splits },
    yAxis: { type: "category", data: types },
    visualMap: { min: 0, max: maxValue, calculable: true, orient: "horizontal", left: "center", bottom: 0 },
    series: [{
      type: "heatmap",
      data: heatData,
      label: { show: true, formatter: (item) => formatNumber(item.value[2]) },
      emphasis: { itemStyle: { shadowBlur: 10, shadowColor: "rgba(0, 0, 0, 0.25)" } },
    }],
  });
}

function renderResults(results) {
  resultsEl.innerHTML = "";
  resultCountEl.textContent = `${results.length} 条`;
  if (!results.length) {
    resultsEl.textContent = "没有匹配结果。";
    return;
  }

  results.forEach((doc) => {
    const item = document.createElement("article");
    item.className = "result-item";
    item.innerHTML = `
      <strong>${escapeHtml(doc.question)}</strong>
      <p>${escapeHtml(doc.answer || "")}</p>
      <div class="meta">
        <span class="tag">${escapeHtml(doc.split)}</span>
        <span class="tag">${escapeHtml(doc.type)}</span>
        <span class="tag">${doc.hop_count || 0} hops</span>
        <span class="tag">${doc.entity_count || 0} entities</span>
      </div>
    `;
    item.addEventListener("click", () => loadDetail(doc.id));
    resultsEl.appendChild(item);
  });
}

async function runSearch() {
  answerBoxEl.classList.add("hidden");
  const data = await fetchJson(`/api/search?${currentParams().toString()}`);
  renderResults(data.results || []);
  if (data.results?.[0]) loadDetail(data.results[0].id);
}

function renderDetail(doc) {
  const supportTitles = new Set((doc.supporting_facts || []).map((item) => Array.isArray(item) ? item[0] : ""));
  const contextHtml = (doc.context || []).slice(0, 12).map((ctx) => {
    const marked = supportTitles.has(ctx.title) ? "证据" : "上下文";
    const sentences = (ctx.sentences || []).slice(0, 4).map((sentence) => `<p>${escapeHtml(sentence)}</p>`).join("");
    return `<h4>${escapeHtml(ctx.title)} <span class="tag">${marked}</span></h4>${sentences}`;
  }).join("");

  detailEl.innerHTML = `
    <p><strong>${escapeHtml(doc.question)}</strong></p>
    <p>答案：${escapeHtml(doc.answer || "")}</p>
    <div class="meta">
      <span class="tag">${escapeHtml(doc.id)}</span>
      <span class="tag">${escapeHtml(doc.split)}</span>
      <span class="tag">${escapeHtml(doc.type)}</span>
    </div>
    <h4>证据链</h4>
    <pre>${escapeHtml(JSON.stringify(doc.evidences || doc.supporting_facts || [], null, 2))}</pre>
    <h4>上下文</h4>
    ${contextHtml || "无上下文"}
  `;
}

async function loadDetail(id) {
  const doc = await fetchJson(`/api/question/${encodeURIComponent(id)}`);
  renderDetail(doc);
}

async function runAsk() {
  const params = currentParams();
  if (!params.get("q")) return;
  const data = await fetchJson(`/api/ask?${params.toString()}`);
  answerBoxEl.classList.remove("hidden");
  answerBoxEl.innerHTML = `
    <strong>答案候选：${escapeHtml(data.answer || "未找到")}</strong>
    <p>匹配问题：${escapeHtml(data.matched_question || "")}</p>
    <p>证据段落：${escapeHtml((data.evidence_path || []).map((item) => item.title).join(" → ") || "无")}</p>
  `;
  renderResults(data.candidates || []);
}

async function loadClusters() {
  clusterLegendEl.textContent = "聚类计算中...";
  const data = await fetchJson("/api/clusters?limit=700");
  renderClusterChart(data.points || []);
  renderClusterSummary(data.clusters || []);
}

function renderClusterChart(points) {
  const grouped = {};
  points.forEach((point) => {
    grouped[point.cluster] ||= [];
    grouped[point.cluster].push({
      value: [point.x, point.y],
      name: point.question,
      answer: point.answer,
      split: point.split,
      type: point.type,
    });
  });

  setChart("clusterChart", {
    title: { text: "问题语义聚类散点", left: 12, top: 8, textStyle: { fontSize: 16 } },
    grid: { left: 44, right: 28, top: 58, bottom: 42 },
    legend: { top: 30, right: 18 },
    tooltip: {
      trigger: "item",
      formatter: (item) => {
        const data = item.data;
        return `<strong>${escapeHtml(data.name)}</strong><br>答案：${escapeHtml(data.answer)}<br>${escapeHtml(data.split)} / ${escapeHtml(data.type)}`;
      },
    },
    xAxis: { type: "value", name: "SVD-1", splitLine: { lineStyle: { color: "#e9eef6" } } },
    yAxis: { type: "value", name: "SVD-2", splitLine: { lineStyle: { color: "#e9eef6" } } },
    series: Object.keys(grouped).map((key) => ({
      name: `Cluster ${key}`,
      type: "scatter",
      symbolSize: 9,
      emphasis: { focus: "series", scale: 1.8 },
      data: grouped[key],
    })),
  });
}

function renderClusterSummary(clusters) {
  clusterLegendEl.innerHTML = "";
  if (!clusters.length) {
    clusterLegendEl.textContent = "暂无聚类结果。";
    return;
  }
  clusters.forEach((cluster) => {
    const item = document.createElement("div");
    item.className = "cluster-item";
    item.innerHTML = `
      <strong>Cluster ${cluster.cluster} · ${cluster.count} 条</strong>
      <span>主类型：${escapeHtml(cluster.main_type)}</span>
      <span>关键词：${escapeHtml((cluster.keywords || []).join(", "))}</span>
    `;
    clusterLegendEl.appendChild(item);
  });
}

document.querySelector("#refreshStats").addEventListener("click", loadStats);
document.querySelector("#searchForm").addEventListener("submit", (event) => {
  event.preventDefault();
  runSearch().catch((error) => {
    resultsEl.textContent = error.message;
  });
});
document.querySelector("#askButton").addEventListener("click", () => {
  runAsk().catch((error) => {
    answerBoxEl.classList.remove("hidden");
    answerBoxEl.textContent = error.message;
  });
});
document.querySelector("#loadClusters").addEventListener("click", () => {
  loadClusters().catch((error) => {
    clusterLegendEl.textContent = error.message;
  });
});

window.addEventListener("resize", () => {
  Object.values(charts).forEach((instance) => instance.resize());
});

loadStats().then(runSearch).catch((error) => {
  statusEl.textContent = "连接失败";
  detailEl.textContent = error.message;
});
