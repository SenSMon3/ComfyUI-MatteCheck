const assert = require("node:assert/strict"),
  fs = require("node:fs"),
  path = require("node:path"),
  { pathToFileURL } = require("node:url");
const S = path.resolve(__dirname, "..");
const { chromium } = require("playwright-core");
const {
  PROOFROOM_TEST_URL: origin,
  PROOFROOM_TEST_DIR: qa,
  PROOFROOM_TEST_PYTHON: python,
} = process.env;
assert.ok(
  /^http:\/\/127\.0\.0\.1:\d+$/.test(origin) && qa && python,
  "Run python -m tests_proofroom.browser",
);
(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.PROOFROOM_BROWSER || undefined,
    args: [
      "--no-first-run",
      "--disable-gpu",
      "--disable-sync",
      "--disable-extensions",
      "--disable-background-networking",
    ],
  });
  const errors = [];
  async function newpage(w, h = 880) {
    const p = await browser.newPage({
      viewport: { width: w, height: h },
      acceptDownloads: true,
      serviceWorkers: "block",
    });
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("requestfailed", (r) => {
      if (r.failure()?.errorText !== "net::ERR_ABORTED")
        errors.push(r.url().slice(0, 150) + " " + r.failure().errorText);
    });
    await p.route("**/*", (r) => {
      const u = r.request().url();
      if (!u.startsWith(origin + "/") && !u.startsWith("file:") && !u.startsWith("data:")) {
        errors.push("external " + u.slice(0, 65));
        return r.abort();
      }
      return r.continue();
    });
    p.setDefaultTimeout(15000);
    return p;
  }
  async function shot(p, slug, full = true) {
    await p.evaluate(() => Promise.all(Array.from(document.images).map((i) => i.decode())));
    await p.screenshot({ path: path.join(qa, slug + ".png"), fullPage: full });
  }
  const click = (p, d) =>
    p
      .locator('[data-do="' + d + '"]:visible')
      .first()
      .click();
  const download = async (p, fn, dest) => {
    const [file] = await Promise.all([p.waitForEvent("download"), fn()]);
    const save = path.join(qa, dest || file.suggestedFilename());
    await file.saveAs(save);
    return save;
  };
  const visible = (p, d) =>
    p
      .locator('[data-do="' + d + '"]:visible')
      .first()
      .waitFor({ timeout: 45000 });
  try {
    const p = await newpage(1376, 930);
    const photo = path.join(S, "proofroom/samples/orbe.png");
    await p.goto(origin + "/?lang=zh");
    await visible(p, "new");
    await click(p, "new");
    const title = "ORBE · 包装打样";
    await p.locator("input[name=title]").fill(title);
    await p.locator("input[name=client]").fill("ORBE studio");
    await p.locator("textarea[name=brief]").fill("主图背景用纯色，保留杯身和商标。");
    await p.locator("#photos").setInputFiles([photo, photo]);
    await p.locator("select[name=side]").selectOption("800");
    await p.locator("select[name=style]").selectOption("mix");
    await p.locator("input[name=price]").fill("1.25");
    await p.locator("#newProject [type=submit]").click();
    await p.getByRole("heading", { name: title }).waitFor();
    await visible(p, "send");
    assert.equal(await p.locator(".cell").count(), 2);
    assert.equal(await p.locator(".cell strong").nth(1).textContent(), "orbe-2");
    assert.ok((await p.locator(".aside").innerText()).includes("2.50"));
    const reference = await download(
      p,
      () => p.locator('a[href*="/source?save"]').click(),
      "plate.png",
    );

    let upload = await Promise.all([p.waitForEvent("filechooser"), click(p, "upload")]);
    await upload[0].setFiles(reference);
    await visible(p, "problem");
    assert.equal(await p.locator("[data-do=send]").count(), 0);
    await shot(p, "quality-blocked");
    await click(p, "revise");
    await p.locator("select[name=style]").selectOption("ink");
    await p.locator("#reviseForm button[type=submit]").click();
    await visible(p, "send");
    const review = async (reject, num) => {
      const file = await download(p, () => click(p, "send"), "review-" + num + ".html");

      const q = await newpage(940, 850);
      await q.goto(pathToFileURL(file).href);
      await q.locator("#strip .thumb").first().waitFor();
      assert.equal(await q.locator("#strip .thumb").count(), reject ? 2 : 1);
      await q.locator("#reviewer").fill("样稿验收");
      await q.locator("#approve").click();
      if (reject) {
        await q.locator("#next").click();
        await q.locator("#changes").click();
        const box = await q.locator("#photo").boundingBox();
        await q.locator("#photo").click({ position: { x: box.width * 0.77, y: box.height * 0.52 } });
        await q.locator("#note").fill("这一张背景换暖色，保留杯子的颜色。");
        await shot(q, "review-changes");
      }
      await q.locator("#download:enabled").waitFor();
      const answer = await download(q, () => q.locator("#download").click(), "reply-" + num + ".json");
      await q.close();
      await visible(p, "import");
      const [chooser] = await Promise.all([p.waitForEvent("filechooser"), click(p, "import")]);
      await chooser.setFiles(answer);
    };
    await review(true, 1);
    await visible(p, "problem");
    await p.locator(".pin").waitFor();
    await p.locator("#toast").waitFor({ state: "hidden" });
    await shot(p, "revision-note");
    await click(p, "revise");
    await p.locator("select[name=style]").selectOption("sand");
    await p.locator("#reviseForm button[type=submit]").click();
    await visible(p, "send");
    await review(false, 2);
    await visible(p, "pack");
    const z = await download(p, () => click(p, "pack"), "package.zip");
    console.log("package", fs.statSync(z).size);
    const extract = path.join(qa, "unpacked");
    fs.mkdirSync(extract, { recursive: true });
    require("node:child_process").execFileSync(python, ["-B", "-m", "zipfile", "-e", z, extract]);
    const manifest = JSON.parse(fs.readFileSync(path.join(extract, "manifest.json"), "utf8"));
    assert.deepEqual(
      manifest.files.map((f) => f.version),
      [3, 2],
    );
    const q = await newpage(760, 920);
    await q.goto(pathToFileURL(path.join(extract, "receipt.html")).href);
    await q.locator("#recipient").fill("验收员");
    const names = manifest.files.map((f) => path.join(extract, f.name));
    await q.locator("#images").setInputFiles(names.slice(0, 1));
    assert.ok(await q.locator("#save").isDisabled());
    await q.locator("#images").setInputFiles(names);
    await q.locator("#save:enabled").waitFor();
    const rec = await download(q, () => q.locator("#save").click(), "receipt.json");
    await q.close();
    const [chooser] = await Promise.all([p.waitForEvent("filechooser"), click(p, "import")]);
    await chooser.setFiles(rec);
    await p.locator(".aside").getByText("已签收", { exact: true }).waitFor();
    await p.reload();
    await p.locator(".aside").getByText("已签收", { exact: true }).waitFor();
    await shot(p, "received");
    await p.locator("#lang").click();
    assert.equal(await p.locator("html").getAttribute("lang"), "en");
    await click(p, "archive");
    await p.locator("h1").filter({ hasNotText: title }).waitFor();
    await click(p, "archives");
    await p.locator("h1").filter({ hasText: title }).waitFor();
    console.log("end to end accepted");
    await p.close();
  } finally {
    await browser.close();
    console.log("errors", errors.slice(0, 5));
  }
  assert.deepEqual(errors, []);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
