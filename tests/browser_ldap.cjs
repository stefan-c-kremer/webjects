// Start the packaged application on loopback with a fictional, in-memory directory.
// No university login or network access to LDAP is used.
const {chromium} = require("playwright");
const {spawn} = require("node:child_process");
const {once} = require("node:events");
const {X509Certificate,createHash} = require("node:crypto");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const server = spawn("python3",["-B","-c",`
from tempfile import TemporaryDirectory
from pathlib import Path
from webjects.transport import HTTPS, local_certificate
from webjects.course import Course, initialize
from webjects.developer import membership,set_administrator
from webjects import Storage,welcome
from webjects.desktop_worker import serve
from threading import Thread
class Fictional:
    def verify(self, name, password):
        return name in ("example","teststudent") and password == "test-only password"
with TemporaryDirectory(dir="/tmp") as tmp:
    directory = Path(tmp)
    store = directory / "class.db"
    initialize(store, "Teaching lab", "example", ldap=True)
    import contextlib,io
    with contextlib.redirect_stdout(io.StringIO()):
        membership(store,"example",True)
        with Storage(store) as db, db.transaction():
            welcome.grant(db,"example")
            set_administrator(db,"example",True)
    import socketserver,json
    class FakeHost(socketserver.StreamRequestHandler):
        def handle(self):
            data=json.loads(self.rfile.readline())
            assert data["actor"]=="example"
            if data["action"]=="status":
                reply=dict(release="academic-006",ticket="fake",services=[dict(name="Website",state="active")],history=[],
                    logs=["Started example"],releases=[dict(name="trial",digest="test")],backups=[],sources=[dict(name="Example.py",id="source")])
            elif data["action"]=="source":
                reply=dict(name="Example.py",text="<script>example</script>")
            else:
                assert data["action"]=="backup" and data["ticket"]=="fake"
                reply=dict(accepted=True)
            self.wfile.write(json.dumps(reply).encode()+bytes([10]))
    fake=socketserver.UnixStreamServer(str(directory/"administration.sock"),FakeHost)
    Thread(target=fake.serve_forever,daemon=True).start()
    (directory/"example").mkdir()
    Thread(target=serve,args=("example",directory/"work",directory/"example"),daemon=True).start()
    app = Course(store, None, directory=Fictional(),workspaces=directory)
    cert, key = local_certificate(directory)
    server = HTTPS(app, 0, cert, key, threads=8)
    app.origin = server.origin
    print(app.origin, cert, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
`], {stdio:["ignore","pipe","inherit"]});
let browser;
(async () => {
  const [chunk] = await once(server.stdout,"data");
  const [url, file] = chunk.toString().trim().split(" ");
  const cert = new X509Certificate(fs.readFileSync(file));
  const pin = createHash("sha256").update(cert.publicKey.export({type:"spki",format:"der"})).digest("base64");
  browser = await chromium.launch({channel:"chrome",headless:true,
    args:["--ignore-certificate-errors-spki-list=" + pin]});
  const context = await browser.newContext();
  const page = await context.newPage();
  page.setDefaultTimeout(5000); page.setDefaultNavigationTimeout(7000); page.on("pageerror",e=>console.log(e.message));
  await page.clock.install();
  const signIn = await page.goto(url+"/developer");
  assert.equal(signIn.status(),200);
  assert.equal(page.url(),url+"/");
  assert.equal((await signIn.request().redirectedFrom().response()).status(),303);
  await page.getByRole("heading",{name:"Course sign in"}).waitFor();
  const cookieInfo = page.locator(".cookie-notice summary");
  await page.getByText("Helpdesk uses one required cookie to keep you signed in.").waitFor();
  await cookieInfo.click();
  await page.getByText(/30 minutes of inactivity or 8 hours/).waitFor();
  await cookieInfo.click();
  for (const asset of ["style.css","desktop.js","session.js"]) {
    assert.equal(await page.evaluate(async name=>(await fetch("/developer/"+name)).status,asset),401);
  }
  await page.getByLabel("Central Login username").fill("example");
  await page.getByLabel("Password").fill("test-only password");
  await page.getByRole("button",{name:"Sign in"}).click();
  await page.getByRole("heading",{name:"Teaching lab"}).waitFor();
  assert.equal(await page.evaluate(()=>document.cookie),"");
  await page.locator("footer .cookie-notice summary").click();
  await page.getByText(/30 minutes of inactivity or 8 hours/).waitFor();
  assert.equal((await page.context().cookies(url)).filter(c=>c.name==="__Host-WebjectsCourse").length,1);
  const summary = title => page.locator("summary").filter({hasText:title}).first().click();
  const button = name => page.getByRole("button",{name,exact:true}).click();
  await button("Developer Mode");
  await button("Server Administration");
  await page.getByText("Hosted server · academic-006").waitFor();
  await button("Releases");
  await page.getByText("trial",{exact:true}).waitFor();
  await button("Logs");
  await page.getByText("Started example").waitFor();
  await button("Source");
  await button("View");
  await page.getByText("<script>example</script>",{exact:true}).waitFor();
  assert.equal(await page.locator("#server-content script").count(),0);
  await button("Back to overview");
  await button("Backups");
  page.once("dialog",d=>d.accept());
  await button("Create backup");
  await page.getByText(/Request accepted/).waitFor();
  await page.locator("#server-close").click();
  console.log("Hosted administration, approved releases, logs, read-only source and backup request passed");
  const python=page.getByLabel("Python",{exact:true});
  await python.fill("12 * 3");
  await page.getByRole("button",{name:/Print it/}).click();
  await page.waitForFunction(()=>document.querySelector(".transcript textarea")?.value==="36");
  for (const width of [1440, 1024, 390]) {
    await page.setViewportSize({width,height:850});
    for (const name of ["Welcome page","Cookie disclosure","Request guide","Server Administration","Sign out"]) {
      const control=page.getByRole("button",{name,exact:true});
      await control.waitFor();
      for (const hover of [false,true]) {
        if (hover) await control.hover();
        const [fg,bg,fits]=await control.evaluate(el=>{
          const style=getComputedStyle(el), box=el.getBoundingClientRect();
          return [style.color,style.backgroundColor,box.left>=0 && box.right<=innerWidth &&
            el.scrollWidth<=el.clientWidth && box.bottom<=el.closest("header").getBoundingClientRect().bottom];
        });
        assert.equal(fg,"rgb(22, 40, 66)");
        assert.ok(["rgb(255, 255, 255)","rgb(238, 244, 255)"].includes(bg));
        assert.ok(fits);
      }
    }
  }
  await page.setViewportSize({width:1280,height:850});
  console.log("Toolbar contrast and layout passed");
  await button("Welcome page");
  const draft="Welcome <script>private</script>";
  await page.locator(".object-field").filter({hasText:"heading"}).locator(".object-preview").click();
  await page.getByLabel("Value of heading").fill(draft);
  await button("Save");
  await page.locator(".object-info .saved").waitFor();
  await button("Preview privately");
  await page.getByRole("heading",{name:draft,exact:true}).waitFor();
  const visitor=await browser.newPage();
  await visitor.goto(url);
  await visitor.getByRole("heading",{name:"Helpdesk",exact:true}).waitFor();
  page.once("dialog", d=>d.accept());
  await button("Publish to live site");
  await page.getByText(/Live now · Revision 2/).waitFor();
  await visitor.reload();
  await visitor.getByRole("heading",{name:draft,exact:true}).waitFor();
  assert.equal(await visitor.locator(".welcome-card script").count(),0);
  await button("Back to Inspector");
  await button("Preview privately");
  await page.getByText("Earlier revisions").click();
  page.once("dialog", d=>d.accept());
  await button("Restore revision 1");
  await page.getByText(/Live now · Revision 3/).waitFor();
  await visitor.reload();
  await visitor.getByRole("heading",{name:"Helpdesk",exact:true}).waitFor();
  await button("Back to Inspector");
  await page.locator("#inspector nav button").first().click();
  await page.keyboard.press("Escape");
  await page.getByRole("button",{name:"Discussion guide"}).waitFor();
  await button("Request guide");
  const guideHeading="Scheduling requests";
  await page.locator(".object-field").filter({hasText:"heading"}).locator(".object-preview").click();
  await page.getByLabel("Value of heading").fill(guideHeading);
  await button("Save");
  await page.locator(".object-info .saved").waitFor();
  await button("Preview privately");
  await page.getByRole("heading",{name:guideHeading,exact:true}).waitFor();
  const reader=await page.context().newPage();
  await reader.goto(url);
  await reader.getByRole("heading",{name:"Extensions and special consideration"}).waitFor();
  page.once("dialog",d=>d.accept());
  await button("Publish to live site");
  await page.getByText(/Live now · Revision 2/).waitFor();
  await reader.reload();
  await reader.getByRole("heading",{name:guideHeading}).waitFor();
  await visitor.reload();
  assert.equal((await visitor.content()).includes(guideHeading),false);
  await button("Back to Inspector");
  await button("Preview privately");
  await page.getByText("Earlier revisions").click();
  page.once("dialog",d=>d.accept());
  await button("Restore revision 1");
  await page.getByText(/Live now · Revision 3/).waitFor();
  await reader.reload();
  await reader.getByRole("heading",{name:"Extensions and special consideration"}).waitFor();
  await reader.close();
  await button("Back to Inspector");
  await page.locator("#inspector nav button").first().click();
  await page.keyboard.press("Escape");
  console.log("Request guide preview, signed-in publication and restore passed");
  await button("Cookie disclosure");
  const text = "Private notice <script>test</script>";
  await page.locator(".object-field").filter({hasText:"summary"}).locator(".object-preview").click();
  await page.getByLabel("Value of summary").fill(text);
  await button("Save");
  await page.locator(".object-info .saved").waitFor();
  await button("Preview privately");
  await page.getByText(text,{exact:true}).waitFor();
  await visitor.reload();
  assert.equal(await visitor.getByText(text,{exact:true}).count(),0);
  page.once("dialog",d=>d.accept());
  await button("Publish to live site");
  await page.getByText(/Live now · Revision 2/).waitFor();
  await visitor.reload();
  await visitor.getByText(text,{exact:true}).waitFor();
  assert.equal(await visitor.locator("form script").count(),0);
  const signedIn=await page.context().newPage();
  await signedIn.goto(url);
  await signedIn.locator("footer").getByText(text,{exact:true}).waitFor();
  await signedIn.close();
  await button("Back to Inspector");
  await button("Preview privately");
  await page.getByText("Earlier revisions").click();
  page.once("dialog",d=>d.accept());
  await button("Restore revision 1");
  await page.getByText(/Live now · Revision 3/).waitFor();
  await visitor.reload();
  await visitor.getByText("Helpdesk uses one required cookie to keep you signed in.").waitFor();
  console.log("Private cookie draft, independent revisions, signed-out and signed-in publication and restore passed");
  await visitor.close();
  await button("Back to Inspector");
  await page.locator("#inspector nav button").first().click();
  await page.keyboard.press("Escape");
  console.log("Welcome editor, private preview, publication and restore passed");
  await button("Inspect workspace");
  await page.getByRole("button",{name:"application",exact:true}).waitFor();
  await page.keyboard.press("Escape");
  await button("Live image");
  await page.locator("#inspector .object-key").filter({hasText:"developers"}).click();
  await page.locator("#inspector .object-key").filter({hasText:"example"}).waitFor();
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await button("Course");
  await summary("Course roster");
  await page.getByLabel("Central Login username").fill("teststudent");
  await page.getByRole("checkbox",{name:"Student",exact:true}).check();
  await button("Enroll user");
  await page.getByText("Course roster · 2").waitFor();
  await summary("Course roster");
  await button("View as teststudent");
  await page.getByText(/Read-only preview/).waitFor();
  assert.equal(await page.locator("main form :enabled").count(),0);
  assert.equal(await page.evaluate(async()=>(await fetch("/developer")).status),403);
  await button("Return to my account");
  await summary("Course details");
  await page.getByLabel("Instructor name (optional)").fill("Alex Doe");
  await page.getByLabel("Instructor email (optional)").fill("alex@uoguelph.ca");
  await button("Save course details");
  await page.getByText(/Instructor contact · Alex Doe/).waitFor();
  await summary("Identify this offering");
  await page.getByLabel("Course code").first().fill("CIS*1500");
  await page.getByLabel("Term (F26").first().fill("F26");
  await button("Save course and term");
  await page.getByText("Offering updated.").waitFor();
  await summary("Import classlist");
  await page.getByLabel("Classlist CSV").setInputFiles({name:"students.csv",mimeType:"text/csv",
    buffer:Buffer.from("Student ID,Last Name,First Name,Section,Course,Term,E-mail\n01234,Smith,Ada,02,CIS*1500,F26,adasmith@uoguelph.ca")});
  await button("Review classlist");
  await page.getByText(/Add · adasmith/).waitFor();
  await button("Confirm import");
  await page.getByRole("status").filter({hasText:"1 added, 0 updated"}).waitFor();
  await summary("Course roster");
  await page.getByLabel("Search roster").fill("01234");
  await page.getByText("Ada Smith · adasmith").waitFor();
  await page.getByLabel("Filter by role").selectOption("gta");
  await page.getByText("Showing 0 of 0 matching accounts").waitFor();
  await page.getByLabel("Filter by role").selectOption("student");
  await summary("Edit roles");
  await page.locator(".entry").getByRole("checkbox",{name:"Undergraduate TA",exact:true}).check();
  await button("Save roles");
  await page.getByText("Roles saved.").waitFor();
  console.log("Course details, CSV review and import, filters and multi-role editing passed");
  const learner=await browser.newPage();
  learner.setDefaultTimeout(6000);
  await learner.goto(url+"/");
  await learner.getByLabel("Central Login username").fill("teststudent");
  await learner.getByLabel("Password").fill("test-only password");
  const studentButton=name=>learner.getByRole("button",{name,exact:true}).click();
  await studentButton("Sign in");
  await learner.locator("summary").filter({hasText:"Ask a question"}).click();
  assert.equal(await learner.getByLabel("Who can read this?").inputValue(),"staff");
  assert.deepEqual(await learner.getByLabel("Who can read this?").locator("option").evaluateAll(os=>os.map(o=>o.value)),["staff","instructors"]);
  await learner.getByLabel("Subject",{exact:true}).fill("Clarifying input");
  await learner.getByLabel("Your question",{exact:true}).fill("Obsolete question");
  await studentButton("Post question");
  await learner.locator(".thread summary").getByText("Clarifying input").waitFor();
  await learner.locator("summary").filter({hasText:"Ask a question"}).click();
  assert.equal(await learner.getByRole("button",{name:"Post question"}).count(),0);
  await learner.getByRole("button",{name:/Open “Clarifying input”/}).click();
  assert.equal(await learner.getByLabel("Update your question").inputValue(),"Obsolete question");
  await learner.getByLabel("Update your question").fill("Can the file be empty?");
  await studentButton("Update question");
  await learner.getByText("Question updated.",{exact:true}).waitFor();
  assert.equal(await learner.locator(".thread").count(),1);
  await button("Refresh");
  await page.locator(".thread summary").click();
  await page.getByText("Can the file be empty?",{exact:true}).waitFor();
  assert.equal(await page.getByText("Obsolete question").count(),0);
  await button("Claim for 15 minutes");
  await page.getByText(/Claimed by example/).waitFor();
  await page.getByLabel("Your answer").fill("Yes, empty files are fine.");
  await button("Post answer");
  await page.getByText("Yes, empty files are fine.",{exact:true}).waitFor();
  await studentButton("Refresh");
  await learner.locator(".thread-state").filter({hasText:"Answered"}).waitFor();
  await learner.locator(".thread summary").click();
  await learner.getByText("Yes, empty files are fine.",{exact:true}).waitFor();
  await learner.getByLabel("Your reply").fill("What about blank lines?");
  await studentButton("Post follow-up");
  await learner.locator(".thread-state").filter({hasText:"Needs an answer"}).waitFor();
  await summary("Post assignment");
  await page.getByLabel("Assignment title").fill("Take-home lab");
  await page.getByLabel("Instructions").fill("Sample task");
  await page.getByLabel("Due date").fill("2030-03-01T12:00");
  await button("Post assignment");
  await page.getByText("Assignment posted.").waitFor();
  await studentButton("Refresh");
  await learner.locator("summary").filter({hasText:"Request an extension"}).click();
  await learner.getByLabel("Requested deadline").fill("2030-03-03T12:00");
  await learner.getByLabel("Reason for extension").fill("A conflict");
  await studentButton("Save draft");
  await learner.getByText(/Saved at/).waitFor();
  await learner.reload();
  await learner.getByText(/Draft restored/).waitFor();
  assert.equal(await learner.getByLabel("Requested deadline").inputValue(),"2030-03-03T12:00");
  await studentButton("Send request");
  await learner.getByText("Request sent.").waitFor();
  await button("Refresh");
  await page.locator("summary").filter({hasText:"teststudent · Extension"}).click();
  await page.getByLabel("Decision",{exact:true}).selectOption("approved");
  await page.getByLabel("Approved deadline").fill("2030-03-04T12:00");
  await page.getByLabel("Message to student").fill("Monday confirmed");
  await button("Send decision");
  await page.getByText("Decision sent.").waitFor();
  await studentButton("Refresh");
  await learner.getByText(/Your approved deadline · 2030-03-04 12:00/).waitFor();
  await learner.locator(".support summary").filter({hasText:"Request special consideration"}).click();
  await learner.locator(".support").getByLabel("Arrangement requested").fill("Alternate sitting");
  await studentButton("Send request");
  await learner.getByText("Request sent.").waitFor();
  await button("Refresh");
  await page.locator("summary").filter({hasText:"teststudent · Special consideration"}).click();
  await page.getByRole("combobox",{name:"Decision",exact:true}).selectOption("clarify");
  await page.getByRole("textbox",{name:"Message to student"}).fill("Which day works?");
  await button("Send decision");
  await page.getByText("Decision sent.").waitFor();
  await studentButton("Refresh");
  await learner.locator(".support summary").filter({hasText:"More information needed"}).click();
  await learner.getByText("Which day works?").waitFor();
  await learner.locator(".support").getByLabel("Arrangement requested").fill("Tuesday");
  await studentButton("Send clarification");
  await learner.getByText("Request sent.").waitFor();
  await learner.locator(".support summary").filter({hasText:"Awaiting instructor"}).waitFor();
  learner.once("dialog",d=>d.accept());
  await studentButton("Withdraw request");
  await learner.getByText("Request withdrawn.").waitFor();
  console.log("Extension draft, personal deadline, special consideration, clarification and withdrawal passed");
  await learner.close();
  console.log("Question, staff claim, answer and follow-up passed");
  await summary("Create another offering");
  await page.getByLabel("Course name").fill("Spring lab");
  await page.getByLabel("Course code").last().fill("CIS*1500");
  await page.getByLabel("Term (F26").last().fill("S27");
  await button("Create offering");
  await page.getByRole("heading",{name:"Spring lab"}).waitFor();
  await summary("Post assignment");
  await page.getByLabel("Instructions").fill("keep this draft");
  await page.clock.fastForward(2100);
  await page.getByText(/Saved at/).waitFor();
  await page.clock.fastForward(1510000);
  await button("Continue session");
  await page.locator("aside").waitFor({state:"hidden"});
  assert.equal(await page.getByLabel("Instructions").inputValue(),"keep this draft");
  await page.clock.fastForward(1801000);
  await page.getByRole("heading",{name:"Course sign in"}).waitFor();
  assert.equal(await page.locator("textarea").count(),0);
  await page.getByLabel("Central Login username").fill("example");
  await page.getByLabel("Password").fill("test-only password");
  await button("Sign in");
  await page.getByText(/Draft restored/).waitFor();
  assert.equal(await page.getByLabel("Instructions").inputValue(),"keep this draft");
  await page.reload();
  await page.getByLabel("Course offering").selectOption({index:1});
  await page.getByText(/Draft restored/).waitFor();
  assert.equal(await page.getByLabel("Instructions").inputValue(),"keep this draft");
  await button("Sign out");
  await page.getByText("Signed out.").waitFor();
  assert.equal(await cookieInfo.count(),1);
  assert.equal(await page.locator("footer .cookie-notice").count(),0);
  console.log("Cookie disclosure before login, in course and after logout passed");
  await page.reload();
  await page.getByRole("heading",{name:"Course sign in"}).waitFor();
  await page.getByLabel("Central Login username").fill("example");
  await page.getByLabel("Password").fill("test-only password");
  await button("Sign in");
  await page.getByLabel("Course offering").selectOption({index:1});
  await page.getByText(/Draft restored/).waitFor();
  page.once("dialog",dialog=>dialog.accept());
  await button("Discard draft");
  await page.getByText("Draft discarded").waitFor();
  assert.equal(await page.getByLabel("Instructions").inputValue(),"");
  console.log("LDAP sessions, draft restoration and discard checks passed");
})().catch(err=>{console.error(err);process.exitCode=1}).finally(async()=>{
  if(browser) await browser.close();
  server.kill("SIGINT");
});
