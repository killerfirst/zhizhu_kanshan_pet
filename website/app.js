(() => {
  "use strict";

  const get = (id) => document.getElementById(id);
  const petNames = { classic: "经典看山", pixel: "像素看山", christmas: "圣诞围巾看山", office: "打工看山" };
  const media = window.matchMedia("(prefers-reduced-motion: reduce)");
  let paused = media.matches;
  let outfit = "pixel";
  let heroAction = null;
  let actionTimer = null;
  let greeting = 0;

  const greetings = ["嘿，今天也很高兴见到你！", "把刚刚学会的知识喂给我吧！", "我正在研究下一本书的内容。", "休息一会儿，我们继续探索！"];
  const stages = [
    { tag: "好奇心", title: "今天遇到一个问题。", text: "把屏幕里的陌生概念框选出来，让看山帮你开始理解。", concept: "P(A|B) = ?", pet: "read", feedback: "本地 OCR 识别，审阅后才会发送必要文本。" },
    { tag: "理解", title: "原来是这样！", text: "简单解释或深入追问，让那些难懂的概念慢慢清晰起来。", concept: "已知 B，再看 A 的可能性。", pet: "think", feedback: "看不懂、深入解释、举个例子，由你选择。" },
    { tag: "投喂", title: "把这份理解送给看山。", text: "把回答里的像素饼干拖给看山，或者点击饼干，体验一次投喂。", concept: "知识饼干 · 条件概率", pet: "feed", feedback: "点击饼干或把它拖到看山身上。" },
    { tag: "新书入架", title: "我学会啦！", text: "一条知识笔记化为一本像素书。下一次打开书架，你仍然可以找到它。", concept: "《条件概率》 · 新书入架", pet: "celebrate", feedback: "一本新的示意书已经放上书架。" },
    { tag: "回忆", title: "这个好像学过！", text: "看山在本地找出相关笔记，由你选择是否把必要片段加入新问题。", concept: "想起了《条件概率》", pet: "read", feedback: "回忆来自本地笔记，不会自动发送原图。" },
    { tag: "再次探索", title: "带着理解继续出发。", text: "把过去的知识与今天的新问题连起来，让每一次学习都能成为下一次探索的起点。", concept: "条件概率 → 贝叶斯公式", pet: "pixel", feedback: "新的问题，新的理解，新的书。" },
  ];
  let stage = 0;

  function setSprite(img, name) {
    const src = `./assets/pets/${name}.${paused ? "png" : "gif"}`;
    if (img.getAttribute("src") !== src) img.setAttribute("src", src);
  }

  function refreshMotion() {
    setSprite(get("hero-pet"), heroAction || outfit);
    setSprite(get("demo-pet"), stages[stage].pet);
    get("motion-toggle").textContent = paused ? "播放动画" : "暂停动画";
    get("motion-toggle").setAttribute("aria-pressed", String(paused));
  }

  function cancelHeroAction() {
    if (actionTimer !== null) window.clearTimeout(actionTimer);
    actionTimer = null;
    heroAction = null;
  }

  get("motion-toggle").addEventListener("click", () => {
    paused = !paused;
    cancelHeroAction();
    refreshMotion();
  });
  media.addEventListener("change", (event) => {
    paused = event.matches;
    cancelHeroAction();
    refreshMotion();
  });
  get("hero-pet-button").addEventListener("click", () => {
    cancelHeroAction();
    get("hero-dialogue").textContent = greetings[greeting++ % greetings.length];
    get("pet-mood").textContent = "看山向你打招呼";
    if (!paused && outfit === "pixel") {
      heroAction = "heart";
      actionTimer = window.setTimeout(() => {
        cancelHeroAction();
        get("pet-mood").textContent = "看山正在陪伴你";
        refreshMotion();
      }, 1250);
    }
    refreshMotion();
  });

  document.querySelectorAll("[data-outfit]").forEach((button) => {
    button.addEventListener("click", () => {
      const name = button.dataset.outfit;
      if (!Object.hasOwn(petNames, name)) return;
      outfit = name;
      cancelHeroAction();
      document.querySelectorAll("[data-outfit]").forEach((item) => {
        const selected = item.dataset.outfit === outfit;
        item.classList.toggle("selected", selected);
        item.setAttribute("aria-pressed", String(selected));
      });
      get("hero-pet").alt = petNames[outfit];
      get("hero-dialogue").textContent = "换好了！一起开启今天的学习吧。";
      get("pet-mood").textContent = "当前装扮：" + petNames[outfit];
      get("outfit-feedback").textContent = "当前选择：" + petNames[outfit] + " · 首屏看山已换装";
      refreshMotion();
    });
  });

  function setStage(index, focus = false) {
    stage = (index + stages.length) % stages.length;
    const value = stages[stage];
    document.querySelectorAll("[data-stage]").forEach((button) => {
      const active = Number(button.dataset.stage) === stage;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
      if (active && focus) button.focus({ preventScroll: true });
    });
    get("demo-tag").textContent = value.tag;
    get("demo-title").textContent = value.title;
    get("demo-text").textContent = value.text;
    get("demo-concept").textContent = value.concept;
    get("demo-feedback").textContent = value.feedback;
    get("feed-cookie").hidden = stage !== 2;
    get("new-book").classList.toggle("visible", stage >= 3);
    get("feed-target").classList.remove("drag-over");
    get("next-stage").textContent = stage === 2 ? "投喂看山 →" : stage === 5 ? "重新探索 ↺" : "下一步 →";
    refreshMotion();
  }

  document.querySelectorAll("[data-stage]").forEach((button) => {
    button.addEventListener("click", () => setStage(Number(button.dataset.stage)));
  });
  get("next-stage").addEventListener("click", () => setStage(stage + 1));
  const feed = () => { if (stage === 2) setStage(3, true); };
  const cookie = get("feed-cookie");
  const target = get("feed-target");
  cookie.addEventListener("click", feed);
  cookie.addEventListener("dragstart", (event) => {
    if (stage !== 2) { event.preventDefault(); return; }
    event.dataTransfer.setData("text/plain", "kanshan-demo-cookie");
    event.dataTransfer.effectAllowed = "move";
    target.classList.add("drag-over");
  });
  cookie.addEventListener("dragend", () => target.classList.remove("drag-over"));
  target.addEventListener("dragover", (event) => {
    if (stage === 2 && event.dataTransfer.types.includes("text/plain")) {
      event.preventDefault();
      event.dataTransfer.dropEffect = "move";
    }
  });
  target.addEventListener("drop", (event) => {
    event.preventDefault();
    if (event.dataTransfer.getData("text/plain") === "kanshan-demo-cookie") feed();
    target.classList.remove("drag-over");
  });

  // No external API or local storage: the story and outfit selection are local presentation only.
  function validHttps(value) {
    try {
      const url = new URL(value);
      return url.protocol === "https:" && !url.username && !url.password ? url : null;
    } catch { return null; }
  }

  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, (ch) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
    ));
  }

  const ARTIFACT_TYPES = [
    { id: "portable", name: "便携版", ext: "zip", description: "无需安装，完整解压后即可启动。" },
    { id: "installer", name: "安装器版", ext: "exe", description: "通过安装向导完成安装，适合日常使用。" },
  ];

  function assetState(asset, version, ext, repoRoot) {
    const validName = typeof asset.fileName === "string" &&
      new RegExp("^[A-Za-z0-9][A-Za-z0-9._-]*\\." + ext + "$", "i").test(asset.fileName);
    const validMetadata = version && validName && Number.isSafeInteger(asset.sizeBytes) && asset.sizeBytes > 0 &&
      typeof asset.sizeLabel === "string" && asset.sizeLabel.trim() &&
      typeof asset.sha256 === "string" && /^[a-fA-F0-9]{64}$/.test(asset.sha256);
    const prepared = Boolean(validMetadata && ["prepared", "published"].includes(asset.status));
    const url = validHttps(asset.downloadUrl);
    const expected = prepared && repoRoot ? `${repoRoot}/releases/download/${version}/${asset.fileName}` : "";
    const published = Boolean(prepared && asset.status === "published" && url && expected && url.href === expected);
    return { prepared, published, url: published ? url : null };
  }

  function renderArtifact(rel, type, repoRoot) {
    const version = typeof rel.version === "string" && /^[\w.-]+$/.test(rel.version) ? rel.version : "";
    const asset = rel.artifacts?.[type.id] || {};
    const { prepared, published, url } = assetState(asset, version, type.ext, repoRoot);
    const status = published ? "published" : prepared ? "prepared" : "pending";
    const statusText = published ? "可下载" : prepared ? "已打包 · 待发布" : "准备中";
    let html = `<article class="release-asset"><div class="release-asset-heading"><h3>${escapeHtml(type.name)} · ${type.ext.toUpperCase()}</h3><span class="release-status" data-state="${status}">${statusText}</span></div><p>${escapeHtml(type.description)}</p>`;
    if (prepared) {
      html += `<p class="release-file">${escapeHtml(asset.fileName)} · ${escapeHtml(asset.sizeLabel)}</p><details class="release-checksum"><summary>查看 SHA256 校验值</summary><code>${escapeHtml(String(asset.sha256).toLowerCase())}</code></details>`;
      if (published) {
        html += `<a class="pixel-button primary" href="${escapeHtml(url.href)}">下载${escapeHtml(type.name)} ${type.ext.toUpperCase()} <span aria-hidden="true">↓</span></a>`;
        const mirror = validHttps(asset.mirrorUrl);
        if (mirror) html += `<a class="text-link" href="${escapeHtml(mirror.href)}">国内备用下载 ↗</a>`;
      }
    } else {
      html += `<button class="pixel-button pending" type="button" disabled>准备中</button>`;
    }
    return html + `</article>`;
  }

  function renderRelease(rel, repoRoot) {
    const version = typeof rel.version === "string" && /^[\w.-]+$/.test(rel.version) ? rel.version : "";
    const title = (rel.latest ? "最新版本 · " : "") + (version ? version + " · Windows x64" : "发行包");
    let html = `<div class="release-box"><strong>${escapeHtml(title)}</strong>`;
    if (rel.latest) html += `<p class="release-reminder">建议使用最新版本。</p>`;
    html += ARTIFACT_TYPES.map((type) => renderArtifact(rel, type, repoRoot)).join("") + `</div>`;
    return html;
  }

  function setupRelease() {
    const config = window.KANSHAN_SITE_CONFIG || {};
    const repo = validHttps(config.repositoryUrl || window.KANSHAN_REPOSITORY);
    let repoRoot = "";
    if (repo?.hostname === "github.com" && /^\/[\w.-]+\/[\w.-]+\/?$/.test(repo.pathname) && !repo.search && !repo.hash) {
      repoRoot = repo.origin + repo.pathname.replace(/\/$/, "");
      document.querySelectorAll("[data-repo-link]").forEach((link) => { link.href = repoRoot; link.hidden = false; });
      document.querySelectorAll("[data-releases-link]").forEach((link) => { link.href = repoRoot + "/releases"; link.hidden = false; });
      get("repository-pending").hidden = true;
    }
    const versions = Array.isArray(config.release?.versions) ? config.release.versions : [];
    const list = get("release-list");
    if (list) list.innerHTML = versions.map((rel) => renderRelease(rel, repoRoot)).join("");
    const latest = versions.find((rel) => rel.latest) || versions[0];
    if (!latest) return;
    const version = typeof latest.version === "string" && /^[\w.-]+$/.test(latest.version) ? latest.version : "";
    const summaries = [];
    let available = 0;
    for (const type of ARTIFACT_TYPES) {
      const { prepared, published } = assetState(latest.artifacts?.[type.id] || {}, version, type.ext, repoRoot);
      if (published) available += 1;
      summaries.push(type.name + (published ? "可下载" : prepared ? "已打包，待发布" : "准备中"));
    }
    const summary = summaries.join("；");
    document.querySelectorAll("[data-release-status]").forEach((label) => { label.textContent = version + " · " + summary; });
    if (available) {
      document.querySelectorAll("[data-download-cta]").forEach((link) => { link.href = "#download"; });
      document.querySelectorAll("[data-cta-label]").forEach((label) => { label.textContent = "选择 Windows 版"; });
    }
  }

  // Start with readable static content even when JavaScript or animations are unavailable.
  setStage(0);
  setupRelease();
  if (!media.matches && "IntersectionObserver" in window) {
    const observer = new IntersectionObserver((entries) => {
      entries.forEach(({ isIntersecting, target: element }) => {
        if (isIntersecting) { element.classList.add("reveal"); observer.unobserve(element); }
      });
    }, { threshold: 0.12 });
    document.querySelectorAll(".feature-row, .shelf-feature, .outfit-rack").forEach((element) => observer.observe(element));
  }
})();
