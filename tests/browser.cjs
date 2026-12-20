// Optional end-to-end smoke test. Requires Playwright and a local Chrome.
const { chromium } = require("playwright");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const fs = require("node:fs"), os = require("node:os"), path = require("node:path");
const assert = require("node:assert/strict");
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "webjects-test-"));
let server, browser;
async function start() {
  server = spawn("python3", ["-B", "-m", "webjects", path.join(dir, "image")],
    {stdio:["ignore","pipe","inherit"]});
  const [chunk] = await once(server.stdout,"data");
  const url = chunk.toString().match(/http:\S+/)[0];
  const page = await browser.newPage({viewport:{width:1160,height:850}});
  page.setDefaultTimeout(6000);
  page.on("pageerror", e => console.error(e.message));
  await page.goto(url);
  await page.getByText("Local",{exact:true}).waitFor();
  return page;
}
async function stop() {
  if (server && server.exitCode === null) {
    server.kill("SIGINT");
    await once(server,"exit");
  }
}
(async () => {
  browser = await chromium.launch({channel:"chrome",headless:true});
  const page = await start();
  const editor = page.getByLabel("Python",{exact:true});
  const run = page.getByRole("button",{name:/Do it/});
  const click = async button => {
    await Promise.all([page.waitForResponse(r=>r.url().endsWith("/event")),button.click()]);
    await page.waitForFunction(()=>!document.querySelector("main").inert);
  };
  if (process.argv[2]) await page.screenshot({path:process.argv[2]});
  await click(run);
  assert.match(await page.locator(".transcript textarea").inputValue(),/Hello from Webjects!/);
  await editor.fill("1 + 1\n2 + 3");
  await editor.evaluate(el => el.setSelectionRange(6,11));
  await click(page.getByRole("button",{name:/Print it/}));
  assert.equal(await page.locator(".transcript textarea").inputValue(),"5");
  await editor.fill("if (");
  await click(run);
  assert.match(await page.locator("#error").textContent(),/SyntaxError/);
  await editor.fill(`Button.render = Method("""
def render(self, path):
    return dict(kind='button', path=path, label=self.text.upper())
""")`);
  await page.getByLabel("Trust method edits").check();
  await click(run);
  await page.getByRole("button",{name:/DO IT/}).waitFor();
  await page.close();
  await stop();
  const again = await start();
  await again.getByRole("button",{name:/PRINT IT/}).waitFor();
  await again.getByLabel("Python",{exact:true}).fill(fs.readFileSync("examples/inspector.py","utf8"));
  await again.getByLabel("Trust method edits").check();
  await again.getByRole("button",{name:/DO IT/}).click();
  await again.getByLabel("Name",{exact:true}).fill("workspace");
  await again.getByRole("button",{name:"INSPECT",exact:true}).click();
  await again.waitForFunction(()=>document.getElementById("desktop.inspector.result").value.includes("editor"));
  await again.setViewportSize({width:390,height:760});
  assert(await again.evaluate(()=>document.body.scrollWidth <= innerWidth));
  console.log("Desktop browser checks passed");
})().catch(e=>{console.error(e.message); process.exitCode=1}).finally(async()=>{
  await stop();
  if(browser) await browser.close();
  fs.rmSync(dir,{recursive:true,force:true});
});
