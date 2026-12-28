"use strict";
const $ = (id) => document.getElementById(id);
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const paths = {
  plus: "M5 12h14M12 5v14",
  folder: "M3 6h7l2 3h9v11H3ZM3 6V4h7l2 2h8v3",
  up: "M12 15V4M7 9l5-5 5 5M4 14v6h16v-6",
  down: "M12 4v11M7 10l5 5 5-5M4 14v6h16v-6",
  close: "M5 5l14 14M5 19L19 5",
  play: "M7 4l12 8-12 8Z",
  time: "M4 5v5h5M4 10a8.5 8.5 0 1 1 1 7M12 8v5l3 2",
  info: "M12 11v5M12 7.5v.1M3 12a9 9 0 1 1 18 0 9 9 0 1 1-18 0",
  zoom: "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5",
  ok: "M4 12l5 5L20 6",
  archive: "M3 4h18v5H3ZM5 9v11h14V9M10 13h4",
  edit: "M4 16 16 4l4 4L8 20H4ZM13 7l4 4",
  send: "M3 3l18 9-18 9 3-9ZM6 12h15",
  eye: "M2 12Q12-2 22 12Q12 26 2 12ZM9 12a3 3 0 1 1 6 0 3 3 0 1 1-6 0",
  box: "M3 8l9-5 9 5v10l-9 5-9-5ZM3 8l9 5 9-5M12 13v10M8 5l9 5",
  reload: "M20 10a8 8 0 1 0-2 8M20 4v6h-6",
  chat: "M3 4h18v13H10l-6 4V4M8 9h9M8 13h6",
};
function icon(k) {
  return '<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="' + paths[k] + '"/></svg>';
}
let zh =
  (new URL(location.href).searchParams.get("lang") || localStorage.getItem("proof-lang") || "zh") !==
  "en";
const t = (cn, en) => (zh ? cn : en);
const amount = (n) => Number(n).toLocaleString(zh ? "zh-CN" : "en-US");
const dt = (s) =>
  new Date(s).toLocaleString(zh ? "zh-CN" : "en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
const version = (v) => "V" + String(v).padStart(2, "0");
const label = (k) =>
  ({
    queued: t("排队中", "Queued"),
    running: t("制作中", "Rendering"),
    working: t("制作中", "Rendering"),
    failed: t("未出图", "Render failed"),
    blocked: t("质检未过", "Blocked"),
    ready: t("待送审", "Ready"),
    review: t("待客户确认", "In review"),
    changes: t("需修改", "Changes"),
    approved: t("已通过", "Approved"),
    packed: t("待签收", "Awaiting receipt"),
    received: t("已签收", "Received"),
    sand: t("杏沙", "Dune"),
    mint: t("薄荷", "Mint"),
    ink: t("午夜", "Midnight"),
    mix: t("轮换三款布景", "Rotate all three"),
    studio: t("本地布景", "Local studio"),
    comfy: "ComfyUI",
    upload: t("手工返图", "Uploaded edit"),
    image: t("成片", "Output"),
    source: t("底图", "Plate"),
    mask: t("蒙版", "Mask"),
    compare: t("对比", "Compare"),
    pass: t("通过", "Passed"),
    leak: t("保护区被改动", "Product pixels changed"),
    unchanged: t("背景改动不足", "Not enough change"),
    empty_mask: t("蒙版缺少有效区域", "Mask has no usable area"),
    interrupted: t("进程曾中断", "Interrupted"),
    render_error: t("无法生成成片", "Could not render"),
    engine_error: t("检查本机 ComfyUI 服务及工作流", "Check your local ComfyUI service and workflow"),
  })[k] || String(k || "");
const pill = (k) =>
  '<span class="pill ' +
  (["queued", "running", "working"].includes(k)
    ? "progress"
    : ["blocked", "failed", "changes"].includes(k)
      ? "trouble"
      : ["review", "packed"].includes(k)
        ? "waiting"
        : "") +
  '">' +
  esc(label(k)) +
  "</span>";
const button = (a, title, ico = "", css = "", attrs = "") =>
  '<button type="button" data-do="' +
  a +
  '" class="' +
  css +
  '" ' +
  attrs +
  ">" +
  (ico ? icon(ico) : "") +
  title +
  "</button>";
const link = (href, title, ico = "", css = "") =>
  '<a class="btn ' +
  css +
  '" href="' +
  esc(href) +
  '" download>' +
  (ico ? icon(ico) : "") +
  title +
  "</a>";
const key = (k, v) => '<div class="key"><span>' + k + "</span><b>" + esc(v) + "</b></div>";
const opts = (list, sel) =>
  list
    .map(
      (x) =>
        '<option value="' +
        x +
        '" ' +
        (x === sel ? "selected" : "") +
        ">" +
        esc(label(x)) +
        "</option>",
    )
    .join("");
const imgPath = (i, v, part = "image") => "/api/images/" + i + "/" + v + "/" + part;
const ctx = {
  list: [],
  comfy: false,
  archived: false,
  p: null,
  item: null,
  v: null,
  mode: "image",
  pending: false,
};
const item = () => ctx.p?.items.find((i) => i.id === ctx.item);
const endpoint = () => "/api/projects/" + ctx.p.id;
let generation = 0,
  timer,
  snack;
function errorText(key) {
  return (
    {
      bad_text: t("请检查名称和输入长度。", "Check the name and length of your input."),
      bad_file: t(
        "图片无效，请选有效的 PNG、JPEG 或 WebP。成片必须不透明，尺寸与底图相同。",
        "Choose a readable PNG, JPEG or WebP. Edits must be opaque and match the plate.",
      ),
      bad_size: t("图片尺寸不符，请使用原尺寸成片。", "The edit must match the plate dimensions."),
      bad_json: t(
        "无法读取回传文件，请选择审片单或签收页导出的 JSON。",
        "Choose the JSON from the review or receipt page.",
      ),
      invalid_review: t(
        "反馈内容不完整，请让客户重新导出。",
        "Incomplete review. Export the decisions again.",
      ),
      invalid_receipt: t("回执中的成片与本次交付不符。", "This receipt does not match your delivery."),
      wrong_project: t("这是另一个项目的回传文件。", "This file belongs to another project."),
      not_found: t("找不到该记录，请检查是否选对了项目。", "Record not found. Check the project."),
      stale: t("这个版本或轮次已经过期，页面将刷新。", "This version or review round is out of date."),
      sealed: t("本次交付已锁定。", "This delivery is locked."),
      locked: t("此版本已锁定，请刷新查看。", "This version is locked. Refresh the page."),
      round_open: t("请先收回正在审阅的版本。", "Recall the active review first."),
      no_comfy: t("尚未配置 ComfyUI 工作流。", "No ComfyUI workflow configured."),
      oversized: t(
        "单张原图最多 20 MiB，单批请求最多 128 MiB。",
        "20 MiB per image and 128 MiB per request.",
      ),
      file_count: t("请添加 1 至 50 张原图。", "Choose 1–50 images."),
      empty_source: t("原图不能完全透明。", "The image must contain a visible subject."),
      unresolved: t("还有未处理的图片。", "Some items still need work."),
      damaged: t("成片校验未通过，已停止下载。", "File verification failed. Download blocked."),
    }[key] ||
    t(
      "操作未完成。请检查本机服务、文件格式和可用磁盘空间。",
      "Could not finish. Check the local service, file format and free space.",
    )
  );
}
async function api(path, data) {
  const options = { credentials: "same-origin", cache: "no-store" };
  if (data !== undefined) {
    options.method = "POST";
    options.headers = { "X-Proofroom": "1" };
    if (data instanceof FormData) options.body = data;
    else {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(data);
    }
  }
  const r = await fetch(path, options);
  const out = await r.json();
  if (!r.ok) throw Error(out.error || "request_error");
  return out;
}
function toast(msg) {
  clearTimeout(snack);
  if ($("modal").open && $("err")) {
    $("err").textContent = msg;
    return;
  }
  $("toast").hidden = false;
  $("toast").textContent = msg;
  snack = setTimeout(() => {
    $("toast").hidden = true;
  }, 4500);
}
function close() {
  $("modal").close();
  $("modal").innerHTML = "";
}
function dialog(title, body, preview = false) {
  const el = $("modal");
  el.className = preview ? "previewDialog" : "";
  el.innerHTML =
    '<div class="dialog"><h2>' +
    esc(title) +
    button("close", "", "close", "minor", 'aria-label="' + t("关闭", "Close") + '"') +
    "</h2>" +
    body +
    '<div class="error" id="err" role="alert"></div></div>';
  el.showModal();
}
function footer(title, ico = "ok") {
  return (
    "<footer>" +
    button("close", t("取消", "Cancel"), "", "minor") +
    '<button class="primary" type="submit">' +
    icon(ico) +
    title +
    "</button></footer>"
  );
}
function drawRail() {
  document.documentElement.lang = zh ? "zh-CN" : "en";
  document.title = "Proofroom · " + t("交片室", "Studio");
  $("lang").textContent = t("EN", "中文");
  $("place").textContent = t("交片室", "Production desk");
  $("local").textContent = t("数据保存在本机", "Stored on this device");
  $("drawer").innerHTML = icon("folder") + t("项目", "Projects");
  const list = ctx.list.filter((p) => !!p.archived === ctx.archived);
  $("rail").innerHTML =
    button("new", t("新建项目", "New project"), "plus", "ink new") +
    '<div class="navlist"><div class="stub">' +
    t(ctx.archived ? "已归档" : "全部项目", ctx.archived ? "Archived" : "Projects") +
    '<span class="num">' +
    list.length +
    "</span></div>" +
    list
      .map(
        (p) =>
          '<button type="button" data-do="project" data-id="' +
          p.id +
          '" class="entry ' +
          (p.id === ctx.p?.id ? "active" : "") +
          '" title="' +
          esc(p.title) +
          '"><strong>' +
          esc(p.title) +
          "</strong><small>" +
          pill(p.status) +
          "<b>" +
          p.approved +
          " / " +
          p.count +
          "</b></small></button>",
      )
      .join("") +
    '</div><div class="foot">' +
    button("sample", t("导入示例订单", "Sample order"), "play", "minor") +
    button(
      "archives",
      ctx.archived ? t("返回项目", "All projects") : t("归档项目", "Archive"),
      "archive",
      "minor",
    ) +
    button("help", t("使用说明", "How it works"), "info", "minor") +
    "</div>";
}
async function refresh(pid = ctx.p?.id, reset = false) {
  clearTimeout(timer);
  const serial = ++generation;
  const info = await api("/api/projects");
  if (serial !== generation) return;
  ctx.list = info.projects;
  ctx.comfy = info.comfy;
  const visible = info.projects.filter((p) => !!p.archived === ctx.archived);
  const id = visible.find((p) => p.id === pid)?.id || visible[0]?.id;
  const p = id ? await api("/api/projects/" + id) : null;
  if (serial !== generation) return;
  if (reset || id !== ctx.p?.id) {
    ctx.item = null;
    ctx.v = null;
    ctx.mode = "image";
  }
  ctx.p = p;
  if (p && !item()) {
    ctx.item = (
      p.items.find((i) => ["changes", "failed", "blocked"].includes(i.state)) || p.items[0]
    ).id;
  }
  if (p && !p.archived) localStorage.setItem("proof-last", p.id);
  drawRail();
  draw();
  if (p?.status === "working" || info.projects.some((i) => i.status === "working")) {
    timer = setTimeout(() => refresh().catch(() => toast(errorText("offline"))), 1000);
  }
}
function empty() {
  return (
    '<div class="empty panel"><div><span class="eyebrow">PROOFROOM / STUDIO</span><h1>' +
    (ctx.archived
      ? t("暂无归档", "Archive is empty")
      : t("从原图到客户签收", "From product shot to sign-off")) +
    "</h1><p>" +
    t(
      "上传商品图，批量布景并检查商品有没有被改动。把审片单发给客户，按反馈改稿，再交付原尺寸成片。",
      "Build product shots, check protected pixels and send a review sheet. Revise only what comes back, then deliver the full-size files.",
    ) +
    '</p><div class="actions">' +
    button("new", t("新建项目", "New project"), "plus", "ink") +
    button("sample", t("试用示例订单", "Try a sample"), "play") +
    '</div></div><img src="/sample.png" alt="ORBE"></div>'
  );
}
function workflow(p) {
  const again = button("import", t("导入反馈", "Import feedback"), "up", "primary");
  const getReview = link(
    endpoint() + "/review/" + p.round + "?lang=" + t("zh", "en"),
    t("下载审片单", "Review sheet"),
    "down",
  );
  const getZip = link(
    endpoint() + "/pack/" + p.pack?.id,
    t("下载交付包", "Download ZIP"),
    "down",
    "ink",
  );
  if (p.archived)
    return [
      button("archive", t("恢复项目", "Restore"), "reload", "ink"),
      t("项目已归档。恢复后可继续处理。", "Restore this project to continue."),
    ];
  switch (p.status) {
    case "working":
      return [
        button("refresh", t("刷新进度", "Refresh"), "reload"),
        t("正在本机处理图片，完成后自动更新。", "Processing locally. Progress updates automatically."),
      ];
    case "ready":
      return [
        button("send", t("导出审片单", "Export review"), "send", "primary"),
        t(
          "把离线 HTML 发给客户。客户可以逐张标注，导出一份 JSON 反馈。",
          "Send the offline HTML to your client. They can mark each image and return a single JSON file.",
        ),
      ];
    case "review":
      return [
        getReview + again,
        t(
          "等待客户回传审片 JSON。收回后旧审片单立即失效。",
          "Awaiting the review JSON. Recalling the sheet invalidates all decisions made on it.",
        ),
      ];
    case "approved":
      return [
        button("pack", t("打包成片", "Package files"), "box", "primary"),
        t(
          "全部成片已通过。打包后锁定版本，包内含原尺寸 PNG、清单和签收页。",
          "Approved. Packaging locks these versions and includes PNGs, a manifest and a receipt page.",
        ),
      ];
    case "packed":
      return [
        getZip + button("import", t("导入签收回执", "Import receipt"), "up", "primary"),
        t(
          "请客户解压后打开 receipt.html，选中所有 PNG 核对，回传下载的 JSON。",
          "Ask your client to extract the ZIP, open receipt.html, verify the PNGs and return the JSON receipt.",
        ),
      ];
    case "received":
      return [getZip, t("签收人 ", "Received by ") + p.receipt + " · " + dt(p.confirmed)];
    default:
      return [
        button("problem", t("定位待处理图片", "Find next issue"), "edit", "ink"),
        t(
          "先处理退回、未出图或质检未过的图片。已通过的版本会保留。",
          "Fix rejected, failed or blocked images. Approved versions remain locked.",
        ),
      ];
  }
}
function picture(i, v) {
  const has = v.has_image;
  const picture = (part, cls = "") =>
    '<img draggable="false" alt="' +
    esc(i.sku + " " + label(part)) +
    '" src="' +
    imgPath(i.id, v.version, part) +
    '" class="' +
    cls +
    '">';
  let pic = "";
  if (has) {
    const compare = ctx.mode === "compare";
    pic = '<div class="picture" style="--drag:50%">' + picture(compare ? "image" : ctx.mode);
    if (compare)
      pic +=
        picture("source", "base") +
        '<span class="line"></span><input type="range" aria-label="' +
        t("拖动比较", "Comparison slider") +
        '" min="0" max="100" value="50">';
    if (v.x != null && v.y != null && ctx.mode === "image")
      pic +=
        '<span class="pin" style="left:' +
        v.x * 100 +
        "%;top:" +
        v.y * 100 +
        '%" title="' +
        esc(v.note) +
        '">1</span>';
    pic += "</div>";
    if (compare)
      pic +=
        '<span class="tag">' +
        label("source") +
        '</span><span class="tag end">' +
        label("image") +
        "</span>";
    if (ctx.mode === "mask")
      pic +=
        '<span class="tag">' +
        t("黑色保护商品 · 白色可编辑", "Black protects · White allows edits") +
        "</span>";
    pic += button("zoom", "", "zoom", "zoom", 'aria-label="' + t("放大", "Enlarge") + '"');
  } else
    pic =
      '<div class="placeholder">' +
      (v.state === "failed"
        ? esc(label(i.reason) || label("failed"))
        : label(v.state) + '<span class="track"></span>') +
      "</div>";
  return '<div class="viewport">' + pic + "</div>";
}
function draw() {
  const p = ctx.p,
    i = item(),
    desk = $("desk");
  if (!p || !i) {
    desk.innerHTML = empty();
    return;
  }
  const v = i.history.find((h) => h.version === ctx.v) || i.history[0];
  const old = v.version !== i.version,
    editable =
      !old && !p.archived && !p.round && ["blocked", "failed", "changes", "ready"].includes(i.state);
  const prev = i.history.find((h) => h.state === "changes" && h.version < v.version);
  const [cta, step] = workflow(p);
  const actionable = p.items.filter((x) => ["failed", "changes", "blocked"].includes(x.state));
  const selectMode =
    '<div class="chooser"><div class="switch">' +
    ["image", "compare", "mask"]
      .map((k) =>
        button(
          "display",
          label(k),
          "",
          ctx.mode === k ? "on" : "",
          'aria-pressed="' + (ctx.mode === k) + '" data-view="' + k + '"',
        ),
      )
      .join("") +
    "</div></div>";
  const head =
    '<section class="head"><div><h1>' +
    esc(p.title) +
    "</h1><p>" +
    [p.client, p.side + " × " + p.side + " px", p.count + t(" 张成片", " images")]
      .filter(Boolean)
      .map((x) => "<span>" + esc(x) + "</span>")
      .join("") +
    '</p></div><div class="actions">' +
    button("events", t("记录", "History"), "time", "minor") +
    cta +
    "</div></section>";
  const film =
    '<div class="film" aria-label="' +
    t("选取成片", "Images") +
    '">' +
    p.items
      .map((x) => {
        const thumb = x.history[0].has_image
          ? '<img loading="lazy" alt="" src="' + imgPath(x.id, x.version, "thumb") + '">'
          : '<div class="blank"></div>';
        const tag = ["failed", "changes", "blocked"].includes(x.state)
          ? "warn"
          : x.state === "approved"
            ? ""
            : "wait";
        return (
          '<button type="button" title="' +
          esc(x.sku + " · " + label(x.state)) +
          '" data-do="item" data-item="' +
          x.id +
          '" aria-pressed="' +
          (i.id === x.id) +
          '" class="cell ' +
          (i.id === x.id ? "active" : "") +
          '">' +
          thumb +
          '<i class="' +
          tag +
          '"></i><strong>' +
          esc(x.sku) +
          "</strong></button>"
        );
      })
      .join("") +
    "</div>";
  const art =
    '<div><article class="panel"><div class="bar"><div class="sku"><h2>' +
    esc(i.sku) +
    '</h2><span class="ver">' +
    version(v.version) +
    "</span></div>" +
    (v.has_image ? selectMode : "") +
    "</div>" +
    picture(i, v) +
    film +
    "</article>" +
    '<div class="endline">' +
    (v.has_image
      ? link(imgPath(i.id, v.version, "source") + "?save=1", t("下载底图", "Plate"), "down", "minor") +
        link(imgPath(i.id, v.version, "mask") + "?save=1", t("下载蒙版", "Mask"), "down", "minor")
      : "") +
    (!v.has_image && v.engine === "comfy" && v.state === "failed"
      ? link(imgPath(i.id, v.version, "source") + "?save=1", t("下载底图", "Plate"), "down", "minor") +
        link(imgPath(i.id, v.version, "mask") + "?save=1", t("下载蒙版", "Mask"), "down", "minor")
      : "") +
    (!p.round && p.status !== "working"
      ? button(
          "archive",
          p.archived ? t("恢复", "Restore") : t("归档项目", "Archive"),
          "archive",
          "minor",
        )
      : "") +
    "</div></div>";
  const status =
    '<section class="info panel"><h3>' +
    t("交付进度", "Delivery") +
    pill(p.status) +
    '</h3><div class="meter">' +
    p.items
      .map(
        (x) =>
          '<i class="' +
          (x.state === "approved"
            ? "filled"
            : x.state === "review"
              ? "review"
              : ["changes", "blocked", "failed"].includes(x.state)
                ? "orange"
                : "") +
          '"></i>',
      )
      .join("") +
    "</div>" +
    key(t("客户通过", "Approved"), p.approved + " / " + p.count) +
    (actionable.length ? key(t("待处理", "To fix"), actionable.length) : "") +
    "<p>" +
    esc(step) +
    "</p>" +
    (p.round ? button("recall", t("收回审片单", "Recall sheet"), "reload", "minor fill") : "") +
    "</section>";
  const current = old ? null : i.qc;
  const note = v.note
    ? '<div class="note">' + esc(v.reviewer) + " · " + esc(v.note) + "</div>"
    : prev && !old
      ? '<div class="note">' + t("上次反馈", "Last feedback") + " · " + esc(prev.note) + "</div>"
      : "";
  const controls = editable
    ? '<div class="actions">' +
      button("revise", t("重新出图", "Rework"), "edit") +
      button("upload", t("上传返图", "Upload edit"), "up") +
      "</div>"
    : "";
  const detail =
    '<section class="info panel"><h3>' +
    t("当前版本", "Version") +
    pill(v.state) +
    "</h3>" +
    (i.history.length > 1
      ? '<div class="path">' +
        i.history
          .map((h) =>
            button(
              "version",
              version(h.version),
              "",
              v.version === h.version ? "on" : "",
              'data-v="' + h.version + '"',
            ),
          )
          .join("") +
        "</div>"
      : "") +
    key(
      t("制作方式", "Production"),
      label(v.engine) + (v.engine !== "upload" ? " · " + label(v.style) : ""),
    ) +
    note +
    (current
      ? '<div class="metrics"><div><small>' +
        t("保护像素", "Protected pixels") +
        "</small><b>" +
        amount(current.protected) +
        "</b></div><div><small>" +
        t("越界像素", "Changed outside") +
        "</small><b>" +
        amount(current.leaked) +
        "</b></div></div>" +
        "<p>" +
        esc(
          current.passed ? t("商品保护区通过检查", "Protected pixels passed") : label(current.reason),
        ) +
        "</p>"
      : "") +
    (old ? "<p>" + t("历史版本只供核对。", "Past version, for reference only.") + "</p>" : "") +
    controls +
    "</section>";
  const brief =
    '<section class="info panel"><details open><summary>' +
    t("制作要求", "Production brief") +
    "</summary><p>" +
    esc(p.brief || t("未填写", "No brief provided")) +
    "</p></details>" +
    '<div class="section">' +
    key(t("出图 / 退回", "Renders / changes"), p.stats.renders + " / " + p.stats.revisions) +
    key(t("累计处理时间", "Processing time"), (p.stats.ms / 1000).toFixed(1) + " s") +
    (p.unit
      ? key(t("预估制作成本", "Estimated cost"), "¥" + ((p.stats.renders * p.unit) / 100).toFixed(2))
      : "") +
    "</div></section>";
  let offset = desk.querySelector(".film")?.scrollLeft || 0;
  desk.innerHTML =
    head +
    '<div class="board">' +
    art +
    '<div class="aside">' +
    status +
    detail +
    brief +
    "</div></div>";
  const strip = desk.querySelector(".film"),
    active = strip.querySelector(".active");
  strip.scrollLeft = offset;
  const rect = active.getBoundingClientRect(),
    outer = strip.getBoundingClientRect();
  if (rect.left < outer.left || rect.right > outer.right)
    strip.scrollLeft += rect.left - outer.left - 25;
}
function newProject() {
  const form =
    '<form id="newProject"><div class="fields"><label>' +
    t("项目名", "Project") +
    '<input name="title" required maxlength="100" placeholder="' +
    t("例：夏季饮品上新", "Summer campaign") +
    '"></label><label>' +
    t("客户", "Client") +
    '<input name="client" maxlength="80" placeholder="' +
    t("选填", "Optional") +
    '"></label></div>' +
    '<label class="drop" id="drop">' +
    icon("up") +
    '<strong id="selection">' +
    t("点击或拖入商品图", "Choose or drop your product photos") +
    "</strong><span>" +
    t("PNG、JPEG、WebP，最多 50 张，合计 127 MiB", "PNG, JPEG or WebP · 50 max · 127 MiB total") +
    '</span><input id="photos" type="file" accept=".png,.jpg,.jpeg,.webp" required multiple></label>' +
    '<p class="muted">' +
    t(
      "透明 PNG 会保留商品轮廓。普通照片整张装框，不会自动抠图。",
      "Transparent PNGs keep their silhouette. Other photos are framed intact.",
    ) +
    "</p>" +
    "<label>" +
    t("制作要求（客户可见）", "Brief (shown to client)") +
    '<textarea name="brief" maxlength="2000" placeholder="' +
    t("需要哪些画面？哪些地方不能动？", "What should change? What must stay the same?") +
    '"></textarea></label>' +
    '<div class="fields"><label>' +
    t("布景", "Backdrop") +
    '<select name="style">' +
    opts(["sand", "mint", "ink", "mix"], "sand") +
    "</select></label><label>" +
    t("方图尺寸", "Square size") +
    '<select name="side">' +
    [800, 1024, 1200, 1600, 2048]
      .map(
        (n) =>
          "<option " +
          (n === 1200 ? "selected" : "") +
          ' value="' +
          n +
          '">' +
          n +
          " × " +
          n +
          "</option>",
      )
      .join("") +
    "</select></label></div>" +
    '<div class="fields"><label>' +
    t("制作方式", "Production") +
    '<select name="engine" id="engine">' +
    engines("studio") +
    "</select></label><label>" +
    t("每版成本估算（元）", "Estimate per render (CNY)") +
    '<input name="price" type="number" min="0" max="100000" step=".01" value="0"></label></div>' +
    promptField("") +
    footer(t("开始制作", "Start batch"), "play") +
    "</form>";
  dialog(t("新建交付项目", "New project"), form);
  $("engine").onchange = togglePrompt;
  togglePrompt();
  const files = $("photos"),
    drop = $("drop");
  files.onchange = () => {
    $("selection").textContent =
      files.files.length +
      t(" 张 · ", " images · ") +
      (Array.from(files.files).reduce((s, f) => s + f.size, 0) / 1048576).toFixed(1) +
      " MiB";
  };
  drop.ondragover = (e) => {
    e.preventDefault();
    drop.classList.add("over");
  };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => {
    e.preventDefault();
    drop.classList.remove("over");
    files.files = e.dataTransfer.files;
    files.onchange();
  };
}
function engines(engine) {
  return (
    '<option value="studio">' +
    label("studio") +
    '</option><option value="comfy" ' +
    (ctx.comfy ? (engine === "comfy" ? "selected" : "") : "disabled") +
    ">ComfyUI" +
    (ctx.comfy ? "" : t(" · 未配置", " · not set up")) +
    "</option>"
  );
}
function promptField(value) {
  return (
    '<label id="promptField">' +
    t("工作流提示词", "Workflow prompt") +
    '<textarea name="prompt" maxlength="2000">' +
    esc(value) +
    '</textarea></label><p class="muted" id="engineHelp"></p>'
  );
}
function togglePrompt() {
  const use = $("engine").value === "comfy";
  $("promptField").style.display = use ? "grid" : "none";
  $("engineHelp").textContent = use
    ? t(
        "图像与提示词仅交给配置的本机流程。是否使用提示词取决于工作流。",
        "Sent to the configured local workflow. Prompt support depends on the graph.",
      )
    : t(
        "本地布景使用固定灯光和背景模板，不调用模型。",
        "Local studio applies a lighting and background template without a model.",
      );
}
function reviseDialog() {
  const i = item(),
    note = [...i.history].find((h) => h.state === "changes")?.note;
  dialog(
    t("重新出图", "Revise") + " · " + i.sku,
    '<form id="reviseForm">' +
      (note ? '<div class="note">' + esc(note) + "</div>" : "") +
      '<div class="fields"><label>' +
      t("布景", "Backdrop") +
      '<select name="style">' +
      opts(["sand", "mint", "ink"], i.style) +
      "</select></label>" +
      "<label>" +
      t("制作方式", "Production") +
      '<select name="engine" id="engine">' +
      engines(i.engine) +
      "</select></label></div>" +
      promptField(i.prompt || ctx.p.brief) +
      '<p class="muted">' +
      t(
        "模板参数相同会得到相同的图。如需修改细节，可下载底图和蒙版，在外部修好后上传返图。",
        "The same preset gives the same result. For a custom change, edit the plate externally and upload your revision.",
      ) +
      "</p>" +
      footer(t("生成新版本", "Create version"), "reload") +
      "</form>",
  );
  $("engine").onchange = togglePrompt;
  togglePrompt();
}
function events() {
  const p = ctx.p;
  const names = {
    created: t("创建项目", "Project created"),
    ready: t("成片通过质检", "Quality check passed"),
    blocked: t("未通过质检", "Quality check failed"),
    sent_for_review: t("已生成审片单", "Review sheet created"),
    recalled: t("已收回审片单", "Sheet recalled"),
    reviewed: t("收到客户反馈", "Review imported"),
    revised: t("重新制作", "Rework queued"),
    uploaded: t("上传返图", "Edit submitted"),
    packed: t("交付包已锁定", "Delivery packaged"),
    received: t("收到签收回执", "Receipt imported"),
    archive: t("已归档", "Archived"),
    restore: t("已恢复", "Restored"),
  };
  dialog(
    t("项目记录", "Project history"),
    p.events
      .map((e) => {
        const d = e.detail;
        const desc = [
          names[e.action] || label(e.action),
          d.sku,
          d.version ? version(d.version) : "",
          d.reviewer || d.recipient,
          d.approved != null
            ? d.approved + "/" + d.count + t(" 通过", " approved")
            : d.count
              ? d.count + t(" 张", " images")
              : "",
        ].filter(Boolean);
        return '<div class="event">' + esc(desc.join(" · ")) + "<small>" + dt(e.at) + "</small></div>";
      })
      .join(""),
  );
}
function help() {
  const steps = [
    t(
      "新建项目，上传透明商品图，或把普通照片整张放进画框。每张图生成一个交付项。",
      "Create a project from cutouts or ordinary photos. Each upload becomes one line item.",
    ),
    t(
      "切换成片、对比和蒙版。黑色区域内的任一 RGB 通道变化超过 4 级就会拦截。质检只检查像素，不判断构图与文案。",
      "Compare the output with its plate. A change greater than 4 in any RGB channel in the black area blocks review. This is a pixel check, not an art review.",
    ),
    t(
      "导出 HTML 给客户，对方在浏览器中逐张审批，再把导出的 JSON 发回。需要返工的图可以重新制作或上传同尺寸的成品。",
      "Send the HTML review by your usual channel and import the returned JSON. Regenerate or upload a full-size edit for rejected items.",
    ),
    t(
      "全数通过后打包。客户解压，打开 receipt.html 选择所有 PNG，核对后回传回执。回执用于记录交接，不验证收件人身份。",
      "Once approved, send the ZIP. Ask the client to open receipt.html, check the PNG files and send the receipt back. It records a handoff and does not authenticate identity.",
    ),
    t(
      "原图、版本和记录只保存在本机。归档不删除原文件。审片页只内嵌预览和制作要求，不能远程撤回已发出的文件。",
      "Images, versions and decisions live on this machine. Archive keeps the files. A downloaded preview cannot be remotely revoked.",
    ),
  ];
  dialog(
    t("交片室使用说明", "Using Proofroom"),
    steps.map((s, n) => '<div class="event"><b>0' + (n + 1) + "</b>　" + esc(s) + "</div>").join(""),
  );
}
function ask(title, msg, approve, action) {
  dialog(
    title,
    '<p class="muted">' +
      esc(msg) +
      "</p><footer>" +
      button("close", t("取消", "Cancel"), "", "minor") +
      button(action, approve, "", "primary") +
      "</footer>",
  );
}
async function guard(f) {
  if (ctx.pending) return;
  ctx.pending = true;
  const btn = $("modal").querySelector("button[type=submit]");
  let old = "";
  if (btn) {
    old = btn.textContent;
    btn.disabled = true;
    btn.textContent = t("正在保存…", "Saving…");
  }
  try {
    await f();
  } catch (e) {
    if (e.message === "stale") {
      close();
      await refresh().catch(() => {});
    }
    toast(errorText(e.message));
  } finally {
    ctx.pending = false;
    if (btn?.isConnected) {
      btn.disabled = false;
      btn.textContent = old;
    }
  }
}
function save(href) {
  const a = document.createElement("a");
  a.href = href;
  a.download = "";
  document.body.append(a);
  a.click();
  a.remove();
}
function selectItem(id) {
  ctx.item = id;
  ctx.v = null;
  ctx.mode = "image";
  draw();
}
async function act(node) {
  const a = node.dataset.do,
    id = node.dataset.id,
    p = ctx.p;
  $("rail").classList.remove("show");
  if (a === "close") {
    close();
    return;
  }
  if (a === "new") {
    newProject();
    return;
  }
  if (a === "help") {
    help();
    return;
  }
  if (a === "sample") {
    const out = await api("/api/sample", { lang: t("zh", "en") });
    ctx.archived = false;
    await refresh(out.id, true);
    return;
  }
  if (a === "project") {
    await refresh(id, true);
    return;
  }
  if (a === "archives") {
    ctx.archived = !ctx.archived;
    await refresh(null, true);
    return;
  }
  if (!p) return;
  if (a === "item") {
    selectItem(node.dataset.item);
    return;
  }
  if (a === "problem") {
    selectItem(p.items.find((r) => ["failed", "changes", "blocked"].includes(r.state)).id);
    return;
  }
  if (a === "version") {
    ctx.v = Number(node.dataset.v);
    ctx.mode = "image";
    draw();
    return;
  }
  if (a === "display") {
    ctx.mode = node.dataset.view;
    draw();
    return;
  }
  if (a === "events") {
    events();
    return;
  }
  if (a === "revise") {
    reviseDialog();
    return;
  }
  if (a === "zoom") {
    const i = item(),
      v = ctx.v || i.version;
    dialog(
      i.sku + " · " + version(v),
      '<img class="fit" src="' +
        imgPath(i.id, v, ctx.mode === "mask" ? "mask" : "image") +
        '" alt="' +
        esc(i.sku) +
        '">',
      true,
    );
    return;
  }
  if (a === "archive") {
    await api(endpoint() + "/archive", { archived: !p.archived });
    ctx.archived = false;
    await refresh(p.archived ? p.id : null, true);
    return;
  }
  if (a === "import" || a === "upload") {
    const input = $(a === "upload" ? "revisionFile" : "returnFile");
    input.dataset.pid = p.id;
    input.dataset.iid = ctx.item;
    input.dataset.version = String(item().version);
    input.value = "";
    input.click();
    return;
  }
  if (a === "send") {
    const result = await api(endpoint() + "/review", {});
    await refresh();
    save(endpoint() + "/review/" + result.id + "?lang=" + t("zh", "en"));
    toast(t("审片单已生成，下载的 HTML 可直接发给客户。", "Send the downloaded HTML to the client."));
    return;
  }
  if (a === "recall") {
    ask(
      t("收回这轮审片？", "Recall this round?"),
      t(
        "已下载的文件仍可打开，旧反馈将不再接受。",
        "Downloaded files will still open. Their replies will no longer be accepted.",
      ),
      t("收回", "Recall"),
      "doRecall",
    );
    return;
  }
  if (a === "doRecall") {
    await api(endpoint() + "/recall", { round_id: p.round });
    close();
    await refresh();
    return;
  }
  if (a === "pack") {
    const pack = await api(endpoint() + "/pack", {});
    await refresh();
    save(endpoint() + "/pack/" + pack.id);
    toast(t("交付包已生成。请保留原始文件名。", "Package created. Keep the exported filenames."));
    return;
  }
  if (a === "refresh") await refresh();
}
document.addEventListener("click", (e) => {
  const node = e.target.closest("[data-do]");
  if (node) {
    guard(() => act(node));
    return;
  }
  if (!e.target.closest("nav,#drawer")) $("rail").classList.remove("show");
});
$("drawer").onclick = () => $("rail").classList.toggle("show");
$("lang").onclick = () => {
  if (ctx.pending) return;
  zh = !zh;
  localStorage.setItem("proof-lang", t("zh", "en"));
  const url = new URL(location.href);
  url.searchParams.set("lang", t("zh", "en"));
  history.replaceState(null, "", url);
  drawRail();
  draw();
};
$("desk").oninput = (e) => {
  if (e.target.type === "range")
    e.target.closest(".picture").style.setProperty("--drag", e.target.value + "%");
};
$("modal").addEventListener("cancel", (e) => {
  if (ctx.pending) e.preventDefault();
});
$("modal").onsubmit = (e) => {
  e.preventDefault();
  const form = e.target,
    fields = Object.fromEntries(new FormData(form));
  guard(async () => {
    if (form.id === "newProject") {
      const files = Array.from($("photos").files);
      if (!files.length || files.length > 50) throw Error("file_count");
      if (
        files.some((f) => f.size > 20 * 1048576) ||
        files.reduce((n, f) => n + f.size, 0) > 127 * 1048576
      )
        throw Error("oversized");
      const fd = new FormData();
      fields.side = Number(fields.side);
      fields.unit = Math.round(Number(fields.price || 0) * 100);
      if (fields.engine === "studio") fields.prompt = "";
      fd.set("data", JSON.stringify(fields));
      for (const f of files) fd.append("files", f);
      const created = await api("/api/projects", fd);
      ctx.archived = false;
      close();
      await refresh(created.id, true);
    } else if (form.id === "reviseForm") {
      fields.version = item().version;
      if (fields.engine === "studio") fields.prompt = "";
      await api(endpoint() + "/items/" + ctx.item, fields);
      close();
      ctx.v = null;
      ctx.mode = "image";
      await refresh();
    }
  });
};
$("returnFile").onchange = (e) =>
  guard(async () => {
    const file = e.target.files[0];
    if (!file) return;
    if (ctx.p.id !== e.target.dataset.pid || file.size > 1024 * 1024) throw Error("bad_json");
    let data;
    try {
      data = JSON.parse((await file.text()).replace(/^\uFEFF/, ""));
    } catch {
      throw Error("bad_json");
    }
    if (!data || typeof data !== "object") throw Error("bad_json");
    const res = await api(endpoint() + "/import", data);
    ctx.item = null;
    ctx.v = null;
    ctx.mode = "image";
    await refresh();
    toast(
      res.changed
        ? t("回传文件已导入。", "Response imported.")
        : t("这份文件已经处理过。", "This response is already on file."),
    );
  });
$("revisionFile").onchange = (e) =>
  guard(async () => {
    const file = e.target.files[0];
    if (!file) return;
    const meta = e.target.dataset;
    if (ctx.p.id !== meta.pid || ctx.item !== meta.iid || item().version !== Number(meta.version))
      throw Error("stale");
    if (file.size > 20 * 1048576) throw Error("oversized");
    const fd = new FormData();
    fd.set("data", JSON.stringify({ version: item().version }));
    fd.append("files", file);
    await api(endpoint() + "/items/" + ctx.item, fd);
    ctx.mode = "image";
    ctx.v = null;
    await refresh();
    toast(
      item().state === "ready"
        ? t("返图已通过像素检查。", "Edit passed pixel checks.")
        : t("返图未过质检，已拦截。", "Edit blocked by the pixel check."),
    );
  });
refresh(localStorage.getItem("proof-last")).catch(() => {
  $("desk").innerHTML =
    '<div class="panel errorPage">' +
    esc(errorText("offline")) +
    " " +
    button("retry", t("重试", "Retry"), "reload") +
    "</div>";
  document.querySelector('[data-do="retry"]').onclick = () => location.reload();
});
