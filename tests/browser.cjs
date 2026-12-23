// Optional end-to-end smoke test. Requires Playwright and a local Chrome.
const { chromium } = require("playwright");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const fs = require("node:fs"), os = require("node:os"), path = require("node:path");
const assert = require("node:assert/strict");
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "webjects-test-"));
let server, browser;
async function start(folder="image", action="") {
  server = spawn("python3", ["-B", "-m", "webjects", path.join(dir, folder), ...(action ? ["--library"] : [])],
    {stdio:["ignore","pipe","inherit"]});
  const [chunk] = await once(server.stdout,"data");
  const url = chunk.toString().match(/https:\S+/)[0];
  if (!browser) {
    const {X509Certificate, createHash} = require("node:crypto");
    const cert = new X509Certificate(fs.readFileSync(path.join(dir,folder,".webjects-tls","loopback.crt")));
    const pin = createHash("sha256").update(cert.publicKey.export({type:"spki",format:"der"})).digest("base64");
    browser = await chromium.launch({channel:"chrome",headless:true,
      args:["--ignore-certificate-errors-spki-list=" + pin]});
  }
  const page = await browser.newPage({viewport:{width:1160,height:850}});
  page.setDefaultTimeout(6000);
  page.on("pageerror", e => console.error(e.message));
  await page.goto(url);
  const password = "temporary browser test";
  if (action === "course") {
    await page.getByRole("button",{name:"Start from academic-006"}).click();
    await page.getByRole("checkbox").check();
    await page.getByRole("button",{name:"Install and open"}).click();
    await page.getByLabel("Username").fill("owner");
    await page.getByLabel("New password").fill(password);
    await page.getByLabel("Confirm password").fill(password);
    await page.getByRole("button",{name:"Create owner account"}).click();
    await page.getByRole("button",{name:"Server Administration"}).click();
    await page.getByText(/Local HTTPS desktop/).waitFor();
    await page.getByRole("button",{name:"Create backup"}).click();
    await page.getByText(/Backup saved in/).waitFor();
    await page.locator("#server-close").click();
    await page.locator("#site-open").click();
    await page.locator("#site-state").filter({hasText:"Saved"}).waitFor();
    await page.locator("#site-title").fill("Course announcements");
    await page.locator("#site-save").click();
    await page.locator("#site-preview").click();
    const [visitor] = await Promise.all([page.waitForEvent("popup"),page.locator("#site-link").click()]);
    await visitor.getByRole("heading",{name:"Course announcements"}).waitFor();
    assert.notEqual(new URL(page.url()).origin,new URL(visitor.url()).origin);
    assert.equal((await visitor.goto(new URL("/desktop",visitor.url()).href)).status(),404);
    const [zip] = await Promise.all([page.waitForEvent("download"),page.locator("#site-download").click()]);
    assert.equal(zip.suggestedFilename(),"website.zip");
    await page.locator("#site-close").click();
    await page.locator("#course-open").click();
    const setup = page.locator("#course-setup");
    await setup.getByLabel("Course name").fill("Programming 101");
    await setup.locator("button").click();
    async function openRole(name) {
      const [tab] = await Promise.all([page.waitForEvent("popup"),page.getByRole("link",{name:name+" ↗",exact:true}).click()]);
      tab.setDefaultTimeout(8000);
      await tab.getByRole("heading",{name:"Programming 101"}).waitFor();
      return tab;
    }
    let course = await openRole("Instructor");
    const click = text => course.getByRole("button",{name:text,exact:true}).click();
    await course.locator("summary").filter({hasText:"Post assignment"}).click();
    await course.getByLabel("Assignment title").fill("First program");
    await course.getByLabel("Instructions").fill("Print a greeting");
    await course.getByLabel("Due date").fill("Friday at noon EDT");
    await click("Post assignment");
    await course.getByText("Assignment posted.").waitFor();
    const student = course = await openRole("Student");
    await course.locator("summary").filter({hasText:"Submit work"}).click();
    await course.getByLabel("Your work").fill("print('Hello')");
    await click("Submit work");
    await course.getByText("Work submitted.").waitFor();
    course = await openRole("TA");
    await course.locator("summary").filter({hasText:"Submissions"}).click();
    await course.getByLabel("Grade").fill("10");
    await course.getByLabel("Feedback").fill("Well done");
    await click("Return feedback");
    await course.getByText("Feedback returned.").waitFor();
    await student.reload();
    await student.locator("summary").filter({hasText:"My submission"}).click();
    await student.getByText(/Well done/).waitFor();
    const other = await openRole("Second student");
    assert(!(await other.content()).includes("Well done"));
    return page;
  }
  if (action === "reopen") {
    await page.getByRole("button",{name:"Open saved copy",exact:true}).click();
    await page.getByRole("heading",{name:"Sign in"}).waitFor();
    return page;
  }
  if (action === "inspector" || action === "editing") {
    await page.getByRole("button",{name:action === "editing" ? "Start from boot-002" : "Start from boot-001"}).click();
    await page.getByRole("checkbox").check();
    await page.getByRole("button",{name:"Install and open"}).click();
    await page.getByLabel("Username").fill("owner");
    await page.getByLabel("New password").fill(password);
    await page.getByLabel("Confirm password").fill(password);
    await page.getByRole("button",{name:"Create owner account"}).click();
    const editor = page.getByLabel("Python",{exact:true});
    await editor.fill("pending draft");
    await page.getByRole("button",{name:"Inspect",exact:true}).click();
    const inspector = page.locator("#inspector");
    const choose = name => inspector.getByText(name,{exact:true}).first().click();
    if (action === "editing") {
      const rows = inspector.locator(".object-field");
      const colors = row => row.evaluate(el => {
        const style = getComputedStyle(el);
        return [style.backgroundColor, style.borderTopColor];
      });
      await rows.first().hover();
      const before = await colors(rows.nth(1));
      await rows.nth(1).hover();
      const after = await colors(rows.nth(1));
      assert.notEqual(after[0], before[0]);
      assert.equal(after[1], before[1]);
      assert.deepEqual(await colors(rows.first()), before);
      await choose("application");
      const form = page.locator("#member-dialog");
      const name = form.getByLabel("Name",{exact:true});
      const create = form.locator("#member-submit");
      await inspector.getByText("New field").click();
      await name.fill("greeting");
      await form.getByRole("textbox",{name:"Initial value"}).fill("hello");
      await create.click();
      await inspector.getByText("hello",{exact:true}).waitFor();
      await inspector.getByText("New field").click();
      await name.fill("greeting");
      await create.click();
      await form.getByText(/already defined/).waitFor();
      await form.getByRole("button",{name:"Cancel"}).click();
      await inspector.getByText("New method").click();
      await name.fill("welcome");
      const method = form.getByLabel("Python source");
      assert.equal(await method.inputValue(), "def welcome(self):\n  pass\n");
      await form.locator('[data-vim="Function"]').filter({hasText:"welcome"}).waitFor();
      const invalid = "def welcome(self):\n  if '🌸'\n    return 42";
      await method.fill(invalid);
      const problem = form.locator(".method-check button");
      await problem.filter({hasText:/Line 2, column 9 .*expected ':'/}).waitFor();
      assert.equal(await form.locator(".method-lines").textContent(),"1\n2\n3");
      await problem.click();
      assert.equal(await method.evaluate(el=>el.selectionStart), invalid.lastIndexOf("\n"));
      await form.locator(".method-marker").click();
      assert.equal(await method.inputValue(), invalid);
      await method.fill("def welcome(self):");
      await method.press("Enter");
      assert.equal(await method.inputValue(), "def welcome(self):\n  ");
      await method.press("Tab");
      assert((await method.inputValue()).endsWith("\n    "));
      await method.press("Shift+Tab");
      assert((await method.inputValue()).endsWith("\n  "));
      await method.press("Backspace");
      assert((await method.inputValue()).endsWith("\n"));
      await method.fill("def welcome(self):\n  # hello 🌿\n  return 12 + len('world')");
      for (const group of ["Comment","Number","String","Statement","Operator","Identifier"])
        await form.locator('[data-vim="'+group+'"]').first().waitFor();
      assert.equal(await form.locator(".method-colors").textContent(),await method.inputValue()+"\n ");
      await method.fill("def welcome(self):\n  return self.greeting");
      await form.getByText("Syntax OK",{exact:true}).waitFor();
      assert(await form.locator(".method-marker").isHidden());
      await form.getByRole("button",{name:"Add docstring"}).click();
      await page.locator("#doc-text").fill("Greet a visitor.\n\nReturns a short message.");
      await page.locator("#apply-doc").click();
      await form.locator(".method-doc summary").filter({hasText:"Greet a visitor."}).waitFor();
      assert((await method.inputValue()).includes('"""Greet a visitor.'));
      await create.click();
      await form.getByText(/check the trust box above/).waitFor();
      assert(await form.locator("#member-trust").evaluate(el=>el === document.activeElement));
      await form.getByRole("checkbox").check();
      await create.click();
      await inspector.getByText("welcome",{exact:true}).waitFor();
      await inspector.getByLabel("Filter fields").fill("visitor");
      await inspector.getByText("Greet a visitor.", {exact:true}).waitFor();
      await inspector.getByLabel("Filter fields").fill("");
      await choose("welcome");
      const back = inspector.getByRole("button",{name:"Back to application", exact:true});
      const opened = inspector.getByLabel("Method source");
      const savedSource = await opened.inputValue();
      await opened.fill(savedSource + "# unsaved");
      await back.click();
      await inspector.getByText("Save or cancel this edit first.").waitFor();
      assert.equal(await opened.inputValue(), savedSource + "# unsaved");
      await opened.press("Escape");
      assert.equal(await opened.inputValue(),savedSource);
      await back.click();
      await inspector.getByText("welcome",{exact:true}).waitFor();
      for (const key of ["welcome", "greeting"]) {
        const remove = inspector.getByRole("button",{name:"Delete " + key});
        await remove.click();
        await form.getByRole("button",{name:"Cancel"}).click();
        await remove.click();
        await create.click();
        await remove.waitFor({state:"detached"});
        await inspector.getByText("Saved",{exact:true}).waitFor();
        assert.equal(await inspector.getByText(key,{exact:true}).count(),0);
      }
      await inspector.getByRole("button",{name:"Image",exact:true}).click();
    }
    await choose("classes");
    await choose("Button");
    await inspector.getByLabel("Filter fields").fill("render");
    await choose("render");
    if (action === "editing") {
      const source = inspector.getByLabel("Method source"), save = inspector.locator("#save-edit");
      const original = await source.inputValue();
      assert(original.includes("def render"));
      await inspector.locator('[data-vim="Function"]').filter({hasText:"render"}).waitFor();
      await source.fill("def render(self):\npass");
      await inspector.locator(".method-check button").filter({hasText:/indent/}).waitFor();
      assert.equal(await source.getAttribute("aria-invalid"), "true");
      await save.click();
      await inspector.getByText("Fix the marked error before saving.").waitFor();
      const longDraft = "def render(self):\n" + "  # example\n".repeat(50) + "  if self.text";
      await source.fill(longDraft);
      await inspector.locator(".method-check button").filter({hasText:"Line 52,"}).click();
      assert.equal(await source.evaluate(el=>el.selectionStart),longDraft.length);
      await page.waitForFunction(() => {
        const el = document.querySelector("#edit-text");
        const mark = document.querySelector("#inspector .method-marker").getBoundingClientRect();
        const rect = el.getBoundingClientRect();
        return el.scrollTop > 0 && mark.top > rect.top && mark.bottom <= rect.bottom;
      });
      await source.fill("discard me");
      await source.press("Escape");
      assert.equal(await source.inputValue(), original);
      await inspector.getByText("Syntax OK",{exact:true}).waitFor();
      assert.equal(await save.textContent(), "Saved");
      assert(await save.isDisabled());
      await inspector.getByRole("button",{name:"Add docstring"}).click();
      const docs = page.locator("#doc-dialog");
      await docs.locator("#doc-text").fill("Render a button.\n\nReturns the label and path.");
      await docs.getByText("Apply to draft").click();
      await inspector.locator(".method-doc summary").filter({hasText:"Render a button."}).waitFor();
      assert.equal(await save.textContent(), "Save");
      assert(await save.isEnabled());
      assert.equal(await inspector.getByRole("button",{name:/docstring/i}).count(), 0);
      await source.fill((await source.inputValue()).replace("Render a button.", "Updated summary."));
      await inspector.locator(".method-doc summary").filter({hasText:"Updated summary."}).click();
      await inspector.locator(".method-doc details div").filter({hasText:"Returns the label and path."}).waitFor();
      await source.fill(original);
      await inspector.getByRole("button",{name:"Add docstring"}).waitFor();
      assert.equal(await source.inputValue(),original);
      assert.equal(await save.textContent(), "Saved");
      await source.fill(original + "  # first draft");
      await save.click();
      const trust = inspector.locator("#trust-source");
      await inspector.getByText(/check the trust box above/).waitFor();
      assert(await trust.evaluate(el=>el === document.activeElement));
      await trust.check();
      await source.fill(original.replace("  return", '  """Render a button."""\n  return') + "  # reviewed edit");
      assert(!(await trust.isChecked()));
      await source.press("Meta+s");
      await inspector.getByText(/check the trust box above/).waitFor();
      await trust.check();
      await save.click();
      await inspector.getByRole("button",{name:"Saved",exact:true}).waitFor();
      await inspector.locator(".method-doc summary").filter({hasText:"Render a button."}).waitFor();
      assert(await save.isDisabled());
      assert((await source.inputValue()).includes("reviewed edit"));
      await source.press("Escape");
      await inspector.getByLabel("Filter fields").waitFor();
      assert.equal(await inspector.getByLabel("Filter fields").inputValue(),"render");
      await inspector.getByRole("button",{name:"Image",exact:true}).click();
      for (const part of ["desktop","workspace","execute"]) await choose(part);
      await page.setViewportSize({width:390,height:760});
      const visible = inspector.locator(".object-field").filter({has:page.locator(".object-key",{hasText:/^visible$/})});
      await visible.locator(".object-preview").click();
      await visible.getByLabel("Value of visible").selectOption("False");
      await visible.getByText(/Changes Webject/).waitFor();
      assert(await inspector.evaluate(el=>el.scrollWidth <= el.clientWidth));
      await visible.getByRole("button",{name:"Cancel"}).click();
      await visible.getByText("True",{exact:true}).waitFor();
      await inspector.getByLabel("Filter fields").fill("text");
      const row = inspector.locator(".object-field").filter({has:page.locator(".object-key",{hasText:/^text$/})});
      const preview = row.locator(".object-preview"), field = row.getByLabel("Value of text");
      await preview.click();
      await field.fill("discard");
      await field.press("Escape");
      assert.equal(await preview.textContent(),"Do it");
      await preview.click();
      await field.fill("Run script");
      await field.press("Enter");
      await row.getByText("Run script",{exact:true}).waitFor();
      assert.equal(await inspector.getByLabel("Filter fields").inputValue(),"text");
      await row.locator(".object-key").click();
      assert.equal(await inspector.getByLabel("Value of text").inputValue(),"Run script");
    } else await inspector.locator("pre").filter({hasText:"def render"}).waitFor();
    await inspector.getByRole("button",{name:"Image",exact:true}).click();
    await choose("security");
    await choose("principalOwner");
    await choose("username");
    await inspector.locator("pre").filter({hasText:"owner"}).waitFor();
    await page.setViewportSize({width:390,height:760});
    assert(await inspector.evaluate(el=>el.scrollWidth <= el.clientWidth));
    if (action === "editing") {
      for (const parent of ["principalOwner","security","Image","Workspace"])
        await inspector.getByRole("button",{name:"Back to " + parent, exact:true}).click();
      await inspector.waitFor({state:"hidden"});
    } else await inspector.getByRole("button",{name:"Close"}).click();
    if (action === "editing") await page.locator("#desk").getByText("Run script",{exact:true}).waitFor();
    assert.equal(await editor.inputValue(), "pending draft");
    return page;
  }
  if (action === "starter") {
    await page.getByRole("button",{name:"Start from boot-000"}).click();
    await page.getByLabel("Name for your new copy").waitFor();
    assert.equal(await page.getByLabel("Name for your new copy").inputValue(), "boot-000-local-3");
    await page.getByRole("checkbox").check();
    await page.getByRole("button",{name:"Install and open"}).click();
    await page.getByRole("heading",{name:"Create owner account"}).waitFor();
    await page.goBack();
    await page.getByText("boot-000-local-3",{exact:true}).waitFor();
    await page.getByRole("listitem").filter({hasText:"boot-000-local-3"}).getByText(/boot-000 .*Finish owner setup/).waitFor();
    await page.getByRole("button",{name:"Start from boot-000"}).click();
    await page.waitForFunction(() => document.querySelector("input[name=imageName]").value === "boot-000-local-4");
    const row = page.getByRole("listitem").filter({hasText:"boot-000-local-3"});
    await row.getByText("Rename").click();
    await page.getByLabel("Saved copy name").fill("Demo");
    await page.locator("#confirm").click();
    await page.getByRole("listitem").filter({hasText:"Demo"}).getByText("Upgrade to boot-001").click();
    assert.equal(await page.getByLabel("Saved copy name").inputValue(), "Demo");
    await page.locator("#confirm").click();
    await page.getByText(/boot-000 → boot-001 .*Finish owner setup/).waitFor();
    return page;
  }
  if (action) {
    await page.getByRole("button",{name:"Import ZIP"}).click();
    const input = page.locator("#file");
    await input.setInputFiles({name:"broken.zip",mimeType:"application/zip",buffer:Buffer.from("broken")});
    await page.getByText(/Invalid image ZIP/).waitFor();
    await input.setInputFiles(path.join(dir,action+".zip"));
    await page.getByText(action === "private" ? /Private transfer/ : /Public template/).waitFor();
    const install = page.getByRole("button",{name:"Install and open"});
    assert(await install.isDisabled());
    await page.locator("summary").click();
    await page.locator("pre").filter({hasText:/./}).waitFor();
    await page.getByLabel("Image file").selectOption("image.json");
    await page.locator("pre").filter({hasText:/pyrsisto_commit/}).waitFor();
    assert(!(await page.locator("pre").textContent()).includes('"verifier"'));
    await page.locator("summary").click();
    await page.getByRole("checkbox").check();
    await install.click();
    if (action === "public") {
      await page.getByRole("heading",{name:"Create owner account"}).waitFor();
      return page;
    }
    await page.getByRole("heading",{name:"Activate image"}).waitFor();
    await page.getByLabel("Username").fill("new-owner");
    await page.getByLabel("Temporary password").fill("private delivery passphrase");
    await page.getByLabel("New password").fill("recipient permanent password");
    await page.getByLabel("Confirm password").fill("recipient permanent password");
    await page.getByRole("button",{name:"Activate image"}).click();
    await page.getByText("Local",{exact:true}).waitFor();
    return page;
  }
  await page.getByLabel("Username").fill("alice");
  if (new URL(page.url()).pathname === "/setup") {
    assert.equal(await page.locator('input[autocomplete="new-password"]').count(), 2);
    await page.getByLabel("New password").fill(password);
    await page.getByLabel("Confirm password").fill("incorrect confirmation");
    await page.locator("form button").click();
    await page.getByText("Passwords do not match.").waitFor();
    await page.getByLabel("Confirm password").fill(password);
  } else {
    await page.locator('input[autocomplete="current-password"]').fill(password);
  }
  await page.locator("form button").click();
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

  const page = await start();
  const editor = page.getByLabel("Python",{exact:true});
  const run = page.getByRole("button",{name:/Do it/});
  const click = async button => {
    await Promise.all([page.waitForResponse(r=>r.url().endsWith("/event")),button.click()]);
    await page.waitForFunction(()=>!document.querySelector("main").inert);
  };
  if (process.argv[2]) await page.screenshot({path:process.argv[2]});
  await page.getByRole("button",{name:"Users",exact:true}).click();
  const manager = page.locator("#accounts");
  await manager.getByText(/alice .*Principal owner/).waitFor();
  await manager.getByLabel("Username").fill("reviewer");
  await manager.getByLabel("New password").fill("a temporary test password");
  await manager.getByLabel("Confirm password").fill("a temporary test password");
  await manager.getByRole("button",{name:"Create account"}).click();
  await manager.getByRole("button",{name:"Disable"}).click();
  await manager.getByText(/reviewer .*Disabled/).waitFor();
  await manager.getByRole("button",{name:"Close"}).click();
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
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button",{name:"Lock",exact:true}).click();
  await page.getByRole("button",{name:"Sign in"}).waitFor();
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
  const exporter = again.locator("#image-export");

  for (const mode of ["public","private"]) {
    await again.getByRole("button",{name:"Export",exact:true}).click();
    await exporter.getByLabel("Image name").fill("sample");
    if (mode === "private") {
      await exporter.getByLabel("Private transfer").check();
      await exporter.getByLabel("Temporary password",{exact:true}).fill("private delivery passphrase");
      await exporter.getByLabel("Confirm temporary password").fill("private delivery passphrase");
      await exporter.getByLabel("Clear application data").check();
    }
    const [file] = await Promise.all([again.waitForEvent("download"),
      exporter.getByRole("button",{name:"Download ZIP"}).click()]);
    assert.equal(file.suggestedFilename(), "sample-" + mode + ".zip");
    await file.saveAs(path.join(dir,mode+".zip"));
  }
  await browser.close();
  browser = null;
  await stop();
  const recipient = await start("recipient", "private");
  await recipient.getByRole("button",{name:"Users",exact:true}).click();
  await recipient.getByText(/new-owner .*Principal owner/).waitFor();
  assert.equal(await recipient.locator("#accounts li").count(),1);
  await stop();
  await start("recipient", "reopen");
  await stop();
  await start("recipient", "public");
  await stop();
  await start("recipient", "starter");
  await stop();
  await start("recipient", "inspector");
  await stop();
  await start("recipient", "editing");
  await stop();
  await start("recipient", "course");
  console.log("Desktop browser checks passed");
})().catch(e=>{console.error(e.message); process.exitCode=1}).finally(async()=>{
  await stop();
  if(browser) await browser.close();
  fs.rmSync(dir,{recursive:true,force:true});
});
