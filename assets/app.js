/* 곡소리샘 — 화면 */
(() => {
  "use strict";

  const ARC_LEN = 276.5; // π × 88

  const BANDS = [
    { max: 25, key: "calm", label: "평온", color: "#10b981", line: "오늘은 곡소리가 거의 안 들려. 숨 고르는 중이야." },
    { max: 45, key: "restless", label: "술렁", color: "#e6a700", line: "여기저기서 한숨이 들려. 아직은 버티는 쪽이야." },
    { max: 65, key: "scream", label: "비명", color: "#fb7a3c", line: "종토방에 비명이 터졌어. 손절 버튼 위에 손이 올라가 있어." },
    { max: 85, key: "panic", label: "패닉", color: "#e0324b", line: "시장 전체가 곡소리야. 오늘은 창 닫고 나가는 게 나을지도." },
    { max: 101, key: "bottom", label: "바닥 시그널", color: "#8b5cf6", line: "곡소리가 최고조야. 이런 날엔 판을 뒤집어 보는 사람들이 있어." },
  ];

  const SAMPLE = [
    "삼성전자 18만원 물렸는데 이제 손절 타이밍인가요",
    "외인들 개밥주고 도망간다 진짜 망했다",
    "한강 가야되는 거 아니냐 구조대 불러라",
    "존버하면 반등 온다 풀매수 간다",
    "오늘 다 떡락했네 ㅋㅋㅋ 포기했다 이제 세금만 내자",
    "물타기 할 돈도 없어 빚투햇는데 인생 끝났다",
  ].join("\n");

  const $ = (id) => document.getElementById(id);

  const state = {
    data: null,
    lex: null,
    sort: "score",
    query: "",
  };

  // ------------------------------------------------------------ utils

  const bandOf = (score) => BANDS.find((b) => score < b.max) || BANDS[BANDS.length - 1];

  const fmtPrice = (v) =>
    v === null || v === undefined || Number.isNaN(v) ? "—" : Math.round(v).toLocaleString("ko-KR");

  const fmtChg = (v) => {
    if (v === null || v === undefined || Number.isNaN(v)) return "—";
    const sign = v > 0 ? "+" : "";
    return `${sign}${Number(v).toFixed(2)}%`;
  };

  const chgClass = (v) => (v > 0.001 ? "up" : v < -0.001 ? "down" : "flat");

  const setBandColor = (el, score) => {
    el.style.setProperty("--band-color", bandOf(score).color);
  };

  // ------------------------------------------------------------ render: today

  function renderToday(data) {
    const score = Number(data.market_index) || 0;
    const band = bandOf(score);

    $("heroScore").textContent = score;
    $("heroBadge").textContent = band.label;
    setBandColor($("heroBadge"), score);
    $("heroLine").textContent = band.line;

    const fill = $("gaugeFill");
    fill.style.strokeDashoffset = String(ARC_LEN * (1 - Math.min(100, Math.max(0, score)) / 100));

    // 지수
    const row = $("indexRow");
    row.innerHTML = "";
    const indices = data.indices || {};
    const names = Object.keys(indices);
    if (names.length) {
      for (const name of names) {
        const q = indices[name] || {};
        const item = document.createElement("div");
        item.className = "index-item";
        item.innerHTML = `
          <span class="index-name">${name}</span>
          <span class="index-val">${Number(q.value || 0).toLocaleString("ko-KR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
          <span class="index-chg ${chgClass(q.change_pct)}">${fmtChg(q.change_pct)}</span>`;
        row.appendChild(item);
      }
    } else {
      row.innerHTML = `<div class="index-item"><span class="index-name">평균 등락률</span>
        <span class="index-val">${fmtChg(data.avg_change_pct)}</span></div>`;
    }

    // TOP 3
    const top = (data.top && data.top.length ? data.top : [...(data.stocks || [])].sort((a, b) => b.goksori - a.goksori)).slice(0, 3);
    const grid = $("topGrid");
    grid.innerHTML = "";
    top.forEach((s, i) => {
      const full = (data.stocks || []).find((x) => x.code === s.code) || s;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "top-card";
      setBandColor(btn, s.goksori);
      btn.innerHTML = `
        <span class="rank">TOP ${i + 1}</span>
        <span class="name">${s.name}</span>
        <span class="score">${s.goksori}<em>점</em></span>
        <span class="chg ${chgClass(full.change_pct)}">${fmtChg(full.change_pct)}</span>`;
      btn.addEventListener("click", () => {
        switchView("rank");
        state.query = s.name;
        $("searchInput").value = s.name;
        renderRank();
        window.scrollTo({ top: 0, behavior: "smooth" });
      });
      grid.appendChild(btn);
    });

    $("topMeta").textContent = `${data.total_count || 0}종목 · 하락 ${data.down_count ?? "-"}`;
    $("thermoMarker").style.left = `${Math.min(100, Math.max(0, score))}%`;

    if (data.market_state === "open") {
      $("thermoNote").textContent = "곡소리가 극단으로 갈 때 시장은 반대편을 준비해 왔어. 지금은 판단 재료로만 봐.";
    } else if (data.market_state === "closed") {
      $("thermoNote").textContent = "장이 끝난 뒤 숫자야. 다음 장이 열리면 다시 재볼게.";
    }

    const updated = timeText(data.updated_at || data.generated_at);
    $("footNote").textContent = updated
      ? `${updated} 기준 · 커뮤니티 심리 참고용 지표야. 투자 권유가 아니야.`
      : "커뮤니티 심리 참고용 지표야. 투자 권유가 아니야.";
  }

  function timeText(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    const mm = String(d.getMinutes()).padStart(2, "0");
    return `${d.getMonth() + 1}월 ${d.getDate()}일 ${d.getHours()}:${mm}`;
  }

  // ------------------------------------------------------------ render: rank

  function filteredStocks() {
    const list = [...(state.data?.stocks || [])].sort((a, b) => b.goksori - a.goksori);
    const q = state.query.trim().toLowerCase();
    if (!q) return list;
    return list.filter((s) => s.name.toLowerCase().includes(q) || String(s.code).includes(q));
  }

  function renderRank() {
    const wrap = $("rankList");
    const list = filteredStocks();
    wrap.innerHTML = "";
    $("rankMeta").textContent = state.data ? `${list.length}종목` : "";

    if (!list.length) {
      wrap.innerHTML = `<div class="empty">그 이름의 종목은 없어. TOP 20 안에서만 볼 수 있어.</div>`;
      return;
    }

    list.forEach((s, i) => {
      const band = bandOf(s.goksori);
      const item = document.createElement("div");
      item.className = "rank-item";
      setBandColor(item, s.goksori);

      const stop = new Set((state.lex && state.lex.display_stop) || []);
      const kw =
        (s.keywords || [])
          .filter((k) => k.length >= 2 && !stop.has(k) && !/^[ㅋㅎ]+$/.test(k))
          .slice(0, 2)
          .join(" · ") || "종토방 글 없음";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "rank-btn";
      btn.innerHTML = `
        <span class="rank-no">${i + 1}</span>
        <span class="rank-main">
          <span class="rank-name-row"><span class="rank-name">${s.name}</span></span>
          <span class="rank-kw">${kw}</span>
        </span>
        <span class="rank-right">
          <span class="rank-score" style="color:${band.color}">${s.goksori}</span>
          <span class="rank-price">${fmtPrice(s.price)}원</span>
          <span class="rank-chg ${chgClass(s.change_pct)}">${fmtChg(s.change_pct)}</span>
        </span>`;
      btn.addEventListener("click", () => item.classList.toggle("is-open"));

      const bar = document.createElement("div");
      bar.className = "rank-bar";
      bar.innerHTML = `<i style="width:${Math.max(3, s.goksori)}%"></i>`;

      const detail = document.createElement("div");
      detail.className = "rank-detail";
      const mix = [];
      if (s.fear_pct !== undefined) mix.push(`공포 ${s.fear_pct}%`);
      if (s.hope_pct !== undefined) mix.push(`희망 ${s.hope_pct}%`);
      if (s.resign_pct !== undefined) mix.push(`해탈 ${s.resign_pct}%`);
      const posts = (s.samples || [])
        .map(
          (p) => `<a class="detail-post" href="${p.url}" target="_blank" rel="noopener">
              <span class="t">${escapeHtml(p.title)}</span><span class="h">${p.time || ""}</span></a>`
        )
        .join("");
      detail.innerHTML = `
        <div class="mix-row">${mix.map((m) => `<span class="mix-chip">${m}</span>`).join("")}</div>
        ${posts ? `<p class="detail-title">최근 종토방</p>${posts}` : `<p class="detail-title">최근 글을 못 읽었어</p>`}
        ${s.board_stale ? `<p class="detail-title">종토방 대신 이전 글 분위기를 썼어</p>` : ""}`;

      item.appendChild(btn);
      item.appendChild(bar);
      item.appendChild(detail);
      wrap.appendChild(item);
    });
  }

  function escapeHtml(str) {
    return String(str).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  // ------------------------------------------------------------ reader

  function countFamily(text, table) {
    let total = 0;
    for (const [word, weight] of Object.entries(table)) {
      let count = 0;
      let idx = text.indexOf(word);
      while (idx !== -1) {
        count += 1;
        idx = text.indexOf(word, idx + word.length);
      }
      if (count) total += weight * Math.max(1, count);
    }
    return total;
  }

  function scoreText(text) {
    const lex = state.lex || { fear: {}, hope: {}, resign: {} };
    const lower = text.toLowerCase();
    const fear = countFamily(lower, lex.fear || {});
    const hope = countFamily(lower, lex.hope || {});
    const resign = countFamily(lower, lex.resign || {});

    const weightedFear = fear + 0.6 * resign;
    const denom = weightedFear + hope;
    const score = denom <= 0 ? 50 : Math.round((100 * weightedFear + 50 * 4) / (denom + 4));

    const total = fear + hope + resign;
    let fearPct = 0;
    let hopePct = 0;
    let resignPct = 0;
    if (total > 0) {
      fearPct = Math.round((fear / total) * 100);
      resignPct = Math.round((resign / total) * 100);
      hopePct = Math.max(0, 100 - fearPct - resignPct);
    }

    const counts = {};
    for (const family of ["fear", "hope", "resign"]) {
      const table = lex[family] || {};
      for (const word of Object.keys(table)) {
        let count = 0;
        let idx = lower.indexOf(word);
        while (idx !== -1) {
          count += 1;
          idx = lower.indexOf(word, idx + word.length);
        }
        if (count) {
          const weight = Number(table[word]) || 1;
          const prev = counts[word];
          counts[word] = { score: (prev ? prev.score : 0) + weight * count, count: (prev ? prev.count : 0) + count };
        }
      }
    }
    const stop = new Set(lex.display_stop || []);
    const keywords = Object.entries(counts)
      .filter(([w]) => !stop.has(w) && w.length >= 2 && !/^[ㅋㅎ]+$/.test(w))
      .sort((a, b) => b[1].score - a[1].score || b[1].count - a[1].count || a[0].localeCompare(b[0]))
      .slice(0, 5)
      .map(([w]) => w);

    return { score: Math.max(0, Math.min(100, score)), fearPct, hopePct, resignPct, keywords };
  }

  function readerLine(r) {
    if (r.fearPct + r.hopePct + r.resignPct === 0) {
      return "곡소리 단어를 못 찾았어. 손절·물타기·떡상 같은 말이 있으면 더 잘 읽어.";
    }
    if (r.fearPct >= 60) return `공포 ${r.fearPct}%. 이 글들에선 비명만 들려.`;
    if (r.resignPct >= 30) return `해탈 ${r.resignPct}%. 팔 사람은 이미 다 판 분위기야.`;
    if (r.hopePct >= 50) return `희망 ${r.hopePct}%. 아직 더 담을 사람이 남아 있어.`;
    return `공포 ${r.fearPct}% · 희망 ${r.hopePct}%. 아직 엇갈리는 중이야.`;
  }

  function renderReader() {
    const text = $("readerInput").value.trim();
    const box = $("readerResult");
    if (!text) {
      box.hidden = true;
      $("readerInput").focus();
      return;
    }
    const r = scoreText(text);
    const band = bandOf(r.score);
    $("rrScore").textContent = r.score;
    $("rrBadge").textContent = band.label;
    setBandColor($("rrBadge"), r.score);
    $("rrLine").textContent = readerLine(r);
    $("rbFear").style.width = `${r.fearPct}%`;
    $("rbHope").style.width = `${r.hopePct}%`;
    $("rbResign").style.width = `${r.resignPct}%`;
    $("rvFear").textContent = `${r.fearPct}%`;
    $("rvHope").textContent = `${r.hopePct}%`;
    $("rvResign").textContent = `${r.resignPct}%`;
    $("rrKeywords").innerHTML = r.keywords.map((k) => `<span class="kw">${escapeHtml(k)}</span>`).join("");
    box.hidden = false;
    box.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  // ------------------------------------------------------------ views

  function switchView(name) {
    for (const view of document.querySelectorAll(".view")) {
      view.hidden = view.id !== `view-${name}`;
    }
    for (const tab of document.querySelectorAll(".tab")) {
      tab.classList.toggle("is-active", tab.dataset.view === name);
    }
    window.scrollTo({ top: 0, behavior: "auto" });
  }

  // ------------------------------------------------------------ data

  function setStatus(kind, text) {
    $("statusDot").className = `status-dot ${kind}`;
    $("statusText").textContent = text;
  }

  async function load() {
    setStatus("", "불러오는 중");
    try {
      const res = await fetch(`data/goksori.json?v=${Date.now()}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      state.data = await res.json();
    } catch (err) {
      console.error(err);
      setStatus("is-error", "연결 실패");
      $("heroLine").textContent = "데이터를 못 불러왔어. 위 버튼을 눌러 다시 시도해 줘.";
      return;
    }

    if (!state.lex) {
      try {
        const res = await fetch(`data/keywords.json?v=${Date.now()}`, { cache: "no-store" });
        state.lex = await res.json();
      } catch (err) {
        console.warn("keywords 불러오기 실패", err);
      }
    }

    const open = state.data.market_state === "open";
    const stamp = new Date(state.data.updated_at || state.data.generated_at || 0).getTime();
    const stale = stamp && Date.now() - stamp > 2.5 * 60 * 60 * 1000;
    if (stale) {
      setStatus("is-closed", "업데이트 지연");
    } else {
      setStatus(open ? "is-open" : "is-closed", open ? "장중" : "장 마감");
    }

    renderToday(state.data);
    renderRank();
  }

  // ------------------------------------------------------------ init

  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => switchView(tab.dataset.view));
  });

  $("statusPill").addEventListener("click", load);

  $("searchInput").addEventListener("input", (e) => {
    state.query = e.target.value;
    renderRank();
  });

  $("readBtn").addEventListener("click", renderReader);
  $("sampleBtn").addEventListener("click", () => {
    $("readerInput").value = SAMPLE;
    renderReader();
  });
  $("readerInput").addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") renderReader();
  });

  load();
})();
