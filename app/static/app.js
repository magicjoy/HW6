"use strict";
const $ = (s) => document.querySelector(s);
const names = { breakfast: "아침", lunch: "점심", dinner: "저녁" };
const tags = {
  rice: "밥",
  noodle: "면",
  bread: "빵",
  none: "주식 없음",
  mixed: "비빔",
  soup: "국물",
  raw: "비가열",
  rolled: "말이",
  grilled: "구이",
  stirfried: "볶음",
  stew: "찌개",
  fried: "튀김",
  baked: "오븐",
  steam: "찜·삶기",
  beef: "소고기",
  pork: "돼지고기",
  chicken: "닭고기",
  egg: "달걀",
  tofu: "두부",
  fish: "생선",
  seafood: "해물",
  dairy: "유제품",
};
let state,
  slot = "lunch",
  refresh = 0,
  busy = false,
  currentView = "recommend",
  catalogChanged = false,
  editingId = null;
const element = (tag, cls, text) => {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined) el.textContent = text;
  return el;
};
const menu = (id) => state.catalog.find((m) => m.id === id);
function button(text, cls, action) {
  const b = element("button", cls, text);
  b.type = "button";
  b.addEventListener("click", action);
  return b;
}
function notify(text, error = false) {
  const el = $("#notification");
  el.textContent = text;
  el.hidden = !text;
  el.classList.toggle("error", error);
}
async function api(path, method = "GET", body) {
  const response = await fetch(path, {
    method,
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": state?.csrf_token || "",
    },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  const result = await response.json();
  if (!response.ok) {
    const error = new Error(result.error || "요청에 실패했어요.");
    error.status = response.status;
    error.result = result;
    throw error;
  }
  return result;
}
async function work(fn) {
  if (busy) return;
  busy = true;
  document.body.setAttribute("aria-busy", "true");
  lock();
  try {
    await fn();
  } catch (error) {
    notify(error.message, true);
  } finally {
    busy = false;
    document.body.removeAttribute("aria-busy");
    lock();
  }
}
function lock() {
  document
    .querySelectorAll("button,input,select")
    .forEach((el) => (el.disabled = busy));
}
function empty(target, title, copy, icon = "🍽️") {
  const box = element("div", "empty-state");
  box.append(
    element("span", "empty-icon", icon),
    element("strong", "", title),
    element("p", "", copy),
  );
  target.replaceChildren(box);
}
function setView(view) {
  currentView = view;
  document.querySelectorAll("[data-view]").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === view);
    if (b.dataset.view === view) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  ["recommend", "history", "excluded", "catalog"].forEach(
    (v) => ($("#view-" + v).hidden = v !== view),
  );
  if (view === "recommend" && catalogChanged)
    work(async () => {
      await recommendations();
      catalogChanged = false;
    });
}
async function loadState() {
  const day = $("#selected-date").value;
  state = await api("/api/state" + (day ? "?date=" + day : ""));
  $("#selected-date").value = state.selected_date;
  renderState();
}
function renderState() {
  const day = state.selected_date;
  $("#date-caption").textContent =
    day === state.today
      ? "오늘"
      : new Date(day + "T12:00:00").toLocaleDateString("ko-KR", {
          weekday: "long",
        });
  $("#excluded-count").textContent = state.excluded.length;
  document.querySelectorAll("[data-slot]").forEach((b) => {
    b.classList.toggle("active", b.dataset.slot === slot);
    b.setAttribute("aria-pressed", b.dataset.slot === slot ? "true" : "false");
  });
  const daily = $("#daily-meals");
  daily.replaceChildren();
  for (const s of Object.keys(names)) {
    const record = state.meals.find((r) => r.date === day && r.slot === s),
      m = record && menu(record.menu_id);
    const row = element("div", "daily-meal"),
      info = element("div", "daily-info");
    info.append(
      element("small", "", names[s]),
      element("p", "", m ? m.name : "아직 기록이 없어요"),
    );
    row.append(
      element(
        "span",
        "daily-icon",
        m ? m.emoji : { breakfast: "☀", lunch: "◐", dinner: "☾" }[s],
      ),
      info,
      button(m ? "수정" : "기록", "text-button", () => openRecord(s, record)),
    );
    daily.append(row);
  }
  const history = $("#history-list");
  history.replaceChildren();
  const ordered = [...state.meals].sort(
    (a, b) =>
      b.date.localeCompare(a.date) ||
      Object.keys(names).indexOf(a.slot) - Object.keys(names).indexOf(b.slot),
  );
  if (!ordered.length)
    empty(
      history,
      "아직 식사 기록이 없어요",
      "먹은 메뉴를 기록하면 다음 추천에 반영할게요.",
      "📖",
    );
  for (const r of ordered) {
    const m = menu(r.menu_id),
      row = element("div", "list-row"),
      info = element("div", "list-content");
    info.append(
      element("strong", "", m.name),
      element("p", "", `${r.date} · ${names[r.slot]}`),
    );
    row.append(
      element("span", "list-emoji", m.emoji),
      info,
      button("수정", "button secondary", () => openRecord(r.slot, r)),
      button("삭제", "text-button", () =>
        work(async () => {
          if (!confirm("이 식사 기록을 삭제할까요?")) return;
          await api("/api/meals/" + r.id, "DELETE");
          await loadState();
          await recommendations();
          notify("식사 기록을 삭제했어요.");
        }),
      ),
    );
    history.append(row);
  }
  renderExcluded();
  renderCatalog();
  $("#service-status").textContent = state.llm_configured
    ? "AI 추천을 사용할 수 있어요. 응답 검증에 실패하면 규칙 기반 추천으로 전환해요."
    : "규칙 기반 추천으로 동작 중이에요. AI 설정 없이도 기록과 추천을 사용할 수 있어요.";
  const metrics = $("#metrics");
  metrics.replaceChildren();
  for (const [key, label] of Object.entries({
    calls: "LLM 호출",
    failures: "호출·검증 실패",
    discarded: "검증 탈락 항목",
    fallbacks: "대체 추천",
  }))
    metrics.append(
      element("span", "metric", `${label} ${state.metrics[key]}회`),
    );
}
function renderExcluded() {
  const list = $("#excluded-list"),
    query = $("#excluded-search").value.trim();
  list.replaceChildren();
  const items = state.excluded.map(menu).filter((m) => m.name.includes(query));
  if (!items.length)
    empty(
      list,
      query ? "검색 결과가 없어요" : "제외한 메뉴가 없어요",
      query
        ? "다른 메뉴 이름으로 검색해 보세요."
        : "배달할 곳이 없는 메뉴는 추천 카드에서 제외할 수 있어요.",
      "🌿",
    );
  for (const m of items) {
    const row = element("div", "list-row"),
      info = element("div", "list-content");
    info.append(
      element("strong", "", m.name),
      element("p", "", "주변에 배달하는 곳이 없어요"),
    );
    row.append(
      element("span", "list-emoji", m.emoji),
      info,
      button("제외 해제", "button secondary", () =>
        work(async () => {
          await api("/api/exclusions/" + m.id, "PUT", { excluded: false });
          await loadState();
          await recommendations();
          notify(m.name + "을 다시 추천에 포함할게요.");
        }),
      ),
    );
    list.append(row);
  }
}

function renderCatalog() {
  const query = $("#catalog-search").value.trim().toLocaleLowerCase();
  const custom = state.catalog.filter((m) => m.id.startsWith("custom-"));
  $("#catalog-count").textContent = `총 ${state.catalog.length}개 · 내가 추가한 메뉴 ${custom.length}개 · 추천 제외 중 ${state.excluded.length}개`;
  const progress = state.menu_progress;
  $("#catalog-progress").textContent = progress.cleanup_pending
    ? "AI 중복 정리가 대기 중이에요. 저장된 메뉴는 그대로 사용할 수 있어요."
    : `메뉴 ${progress.until_cleanup}개를 더 추가하면 AI가 중복을 한 번 정리해요. 중복 메뉴의 기록과 제외 설정은 대표 메뉴로 이어져요.`;
  $("#cleanup-menus").hidden = !progress.cleanup_pending;
  const list = $("#catalog-list");
  list.replaceChildren();
  const matches = state.catalog.filter((m) => m.name.toLocaleLowerCase().includes(query));
  if (!matches.length) {
    empty(list, "검색 결과가 없어요", "위 입력창에서 원하는 메뉴를 직접 추가해 보세요.");
    return;
  }
  for (const m of matches) {
    const card = element("article", "catalog-card");
    const info = element("div", "list-content");
    const heading = element("div", "catalog-card-heading");
    heading.append(element("h3", "", m.name));
    if (m.id.startsWith("custom-")) heading.append(element("span", "tag", "내 메뉴"));
    info.append(heading, element("p", "", m.description));
    const excluded = state.excluded.includes(m.id);
    card.append(element("span", "list-emoji", m.emoji), info,
      button(excluded ? "제외 해제" : "추천에서 제외", "text-button", () => work(async () => {
        await api("/api/exclusions/" + m.id, "PUT", { excluded: !excluded });
        await loadState();
        catalogChanged = true;
        notify(excluded ? m.name + "을 다시 추천에 포함해요." : m.name + "을 추천에서 제외했어요.");
      })));
    if (excluded) card.classList.add("catalog-excluded");
    list.append(card);
  }
}

function describeCleanup(result) {
  if (result.status === "done") return ` AI 중복 정리 완료: ${result.merged}개 통합.`;
  if (result.status === "pending") return " AI 중복 정리는 대기 중이에요. 아래에서 다시 시도할 수 있어요.";
  return "";
}

$("#catalog-search").addEventListener("input", renderCatalog);
$("#menu-add-form").addEventListener("submit", (event) => {
  event.preventDefault();
  work(async () => {
    $("#menu-add-status").textContent = "AI가 메뉴를 확인하고 있어요. 매 5개째에는 중복도 함께 정리해요.";
    try {
      const result = await api("/api/menus", "POST", { name: $("#new-menu-name").value });
      $("#new-menu-name").value = "";
      await loadState();
      catalogChanged = true;
      notify(result.menu.name + "을 메뉴 목록에 반영했어요." + describeCleanup(result.cleanup));
    } finally {
      $("#menu-add-status").textContent = "";
    }
  });
});
$("#cleanup-menus").addEventListener("click", () => work(async () => {
  $("#menu-add-status").textContent = "AI가 중복 메뉴를 정리하고 있어요.";
  try {
    const result = await api("/api/menus/cleanup", "POST", {});
    await loadState();
    catalogChanged = true;
    notify(result.status === "not_due" ? "현재 정리할 메뉴가 없어요." : describeCleanup(result));
  } finally {
    $("#menu-add-status").textContent = "";
  }
}));
$("#import-menus").addEventListener("click", () => $("#menu-import-file").click());
$("#menu-import-file").addEventListener("change", (event) => {
  const file = event.target.files[0];
  if (!file) return;
  work(async () => {
    let added = 0, duplicate = 0, rejected = 0, interrupted = "";
    try {
      if (file.size > 32768) throw new Error("32KB 이하의 메뉴 JSON 파일을 선택해 주세요.");
      let data;
      try { data = JSON.parse((await file.text()).replace(/^\uFEFF/, "")); }
      catch { throw new Error("JSON 파일을 읽을 수 없어요. 내보낸 파일인지 확인해 주세요."); }
      const checked = await api("/api/menus/import-check", "POST", data);
      if (!checked.names.length) { notify("가져올 추가 메뉴가 없어요."); return; }
      if (!confirm(`${checked.names.length}개 이름을 확인할까요? 새 메뉴마다 AI를 호출하고 5개 추가마다 중복을 정리해요. 중복과 이전 거절 이름은 호출하지 않아요.`)) return;
      for (let i = 0; i < checked.names.length; i++) {
        $("#menu-add-status").textContent = `메뉴 가져오는 중 ${i + 1}/${checked.names.length} · ${checked.names[i]}`;
        try {
          await api("/api/menus", "POST", { name: checked.names[i] });
          added++;
        } catch (error) {
          if (error.result?.status === "duplicate") duplicate++;
          else if (error.result?.status === "rejected") rejected++;
          else { interrupted = error.message; break; }
        }
      }
      await loadState();
      if (added) catalogChanged = true;
      notify(`가져오기 결과: 추가 ${added}개, 기존 중복 ${duplicate}개, 거절 ${rejected}개.` +
        (interrupted ? ` 중단: ${interrupted} 다시 가져오면 저장된 이름은 건너뛰어요.` : ""), Boolean(interrupted));
    } finally {
      $("#menu-add-status").textContent = "";
      $("#menu-import-file").value = "";
    }
  });
});
async function recommendations() {
  const cards = $("#cards");
  empty(
    cards,
    "다음 한 끼를 고르고 있어요",
    "기록과 제외 목록을 함께 살펴볼게요.",
    "🌿",
  );
  cards.firstChild.classList.add("busy");
  const result = await api("/api/recommendations", "POST", {
    date: state.selected_date,
    slot,
    refresh,
  });
  cards.replaceChildren();
  $("#mode-badge").textContent =
    result.mode === "llm" ? "AI 추천 · 검증 완료" : "식사 다양성 추천";
  const earlier = state.meals.filter(
    (r) =>
      r.date === state.selected_date &&
      Object.keys(names).indexOf(r.slot) < Object.keys(names).indexOf(slot),
  );
  $("#recommend-context").textContent = earlier.length
    ? `${earlier.map((r) => menu(r.menu_id).name).join(" · ")} 다음으로 골랐어요`
    : `${names[slot]}에 먹기 좋은 메뉴를 골랐어요`;
  $("#candidate-caption").textContent =
    `추천 가능한 메뉴 ${result.eligible_count}개 · ${state.excluded.length}개 제외 중`;
  if (!result.items.length) {
    empty(
      cards,
      "추천 가능한 메뉴가 없어요",
      "제외한 메뉴를 해제하거나 기록을 확인해 주세요. 제외 조건은 자동으로 바꾸지 않아요.",
      "🥣",
    );
    cards.firstChild.append(
      button("제외 목록 보기", "button secondary", () => setView("excluded")),
    );
  }
  result.items.forEach((item, i) => {
    const m = item.menu,
      card = element("article", "menu-card"),
      visual = element("div", "menu-visual"),
      content = element("div", "menu-content");
    visual.append(
      element("span", "menu-index", "PICK 0" + (i + 1)),
      element("span", "food-emoji", m.emoji),
    );
    const pills = element("div", "tag-row");
    for (const text of [
      tags[m.staple],
      tags[m.method],
      m.vegetables ? "채소 포함" : null,
    ].filter(Boolean))
      pills.append(element("span", "tag", text));
    const details = element("details", "rule-details"),
      ul = element("ul");
    item.rules.forEach((r) => ul.append(element("li", "", r)));
    const aiScore = item.score_source === "llm";
    details.append(element("summary", "", aiScore ? "AI 점수 평가 이유 보기" : "규칙 점수 계산 보기"), ul);
    content.append(
      element("h3", "", m.name),
      pills,
      element("p", "menu-reason", item.reason),
      element("p", "score-line", aiScore
        ? `AI 다양성 점수 ${item.score}/100 · 식사 이력·메뉴 속성 평가`
        : `규칙 기반 대체 점수 ${item.score} · 기본 50점 기준`),
      details,
      button("✓ 먹었어요", "button dark full", () =>
        work(async () => {
          if (state.selected_date > state.today) {
            notify("미래 식사는 기록할 수 없어요.", true);
            return;
          }
          const old = state.meals.find(
            (r) => r.date === state.selected_date && r.slot === slot,
          );
          if (
            old &&
            !confirm(`${names[slot]} 기록을 ${m.name}(으)로 바꿀까요?`)
          )
            return;
          await api("/api/meals", "POST", {
            date: state.selected_date,
            slot,
            menu_id: m.id,
          });
          await loadState();
          await recommendations();
          notify(m.name + "을 먹은 메뉴로 기록했어요.");
        }),
      ),
      button("주변에 배달하는 곳이 없어요", "exclude-button", () =>
        work(async () => {
          await api("/api/exclusions/" + m.id, "PUT", { excluded: true });
          await loadState();
          await recommendations();
          notify(m.name + "은 다음 추천부터 제외할게요.");
        }),
      ),
    );
    card.append(visual, content);
    cards.append(card);
  });
  await loadState();
}
function fillMenuOptions(selected) {
  const select = $("#record-menu"),
    query = $("#menu-search").value.trim();
  select.replaceChildren();
  for (const m of state.catalog.filter((m) => m.name.includes(query))) {
    const option = element("option", "", m.name);
    option.value = m.id;
    select.append(option);
  }
  if (selected && [...select.options].some((o) => o.value === selected))
    select.value = selected;
}
function openRecord(s = slot, record) {
  editingId = record?.id ?? null;
  $("#record-date").value = record?.date || state.selected_date;
  $("#record-date").max = state.today;
  $("#record-slot").value = s;
  $("#menu-search").value = "";
  $("#record-error").textContent = "";
  fillMenuOptions(record?.menu_id);
  $("#record-dialog").showModal();
}
document
  .querySelectorAll("[data-view]")
  .forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));
document.querySelectorAll("[data-slot]").forEach((b) =>
  b.addEventListener("click", () =>
    work(async () => {
      slot = b.dataset.slot;
      refresh = 0;
      renderState();
      await recommendations();
    }),
  ),
);
$("#selected-date").addEventListener("change", () =>
  work(async () => {
    refresh = 0;
    await loadState();
    await recommendations();
  }),
);
$("#refresh").addEventListener("click", () =>
  work(async () => {
    refresh++;
    await recommendations();
  }),
);
$("#excluded-search").addEventListener("input", renderExcluded);
$("#manual-record").addEventListener("click", () => openRecord());
$("#history-add").addEventListener("click", () => openRecord());
$("#close-dialog").addEventListener("click", () => $("#record-dialog").close());
$("#menu-search").addEventListener("input", () => fillMenuOptions());
$("#record-form").addEventListener("submit", (event) => {
  event.preventDefault();
  work(async () => {
    try {
      await api(
        editingId === null ? "/api/meals" : "/api/meals/" + editingId,
        editingId === null ? "POST" : "PATCH",
        {
          date: $("#record-date").value,
          slot: $("#record-slot").value,
          menu_id: $("#record-menu").value,
        },
      );
      $("#record-dialog").close();
      await loadState();
      await recommendations();
      notify("먹은 메뉴를 저장했어요.");
    } catch (error) {
      $("#record-error").textContent = error.message;
      throw error;
    }
  });
});
work(async () => {
  const hour = Number(
    new Intl.DateTimeFormat("en-US", {
      timeZone: "Asia/Seoul",
      hour: "numeric",
      hourCycle: "h23",
    }).format(new Date()),
  );
  slot = hour < 11 ? "breakfast" : hour < 17 ? "lunch" : "dinner";
  await loadState();
  await recommendations();
});
