"use strict";
(() => {
  const main = document.querySelector("main"), nav = document.querySelector("nav");
  const key = "course.demo";
  if (location.hash) {
    sessionStorage.setItem(key, location.hash.slice(1));
    history.replaceState(null,"","/");
  }
  const labels = {student:"Student",uta:"Undergraduate TA",gta:"Graduate TA",ta:"Teaching assistant",instructor:"Instructor"};
  let pending = false, current = null, drafts = null, warning, expiry, generation = 0;
  const channel = typeof BroadcastChannel === "function" ? new BroadcastChannel("course.access") : null;
  const notice = add(document.body,"aside");
  notice.hidden = true;
  notice.setAttribute("role","alert");

  function stopClock() {
    clearTimeout(warning);
    clearTimeout(expiry);
    notice.hidden = true;
  }
  function schedule(clock) {
    stopClock();
    const deadline = Date.now()+clock.remaining*1000;
    function warn() {
      const seconds = Math.ceil((deadline-Date.now())/1000);
      if (seconds <= 0) return;
      notice.hidden = false;
      notice.replaceChildren();
      add(notice,"span","Session ends in "+Math.ceil(seconds/60)+" min. ");
      if (clock.absolute > clock.remaining)
        add(notice,"button","Continue session").onclick = () => send({action:"continue"},notice);
      else add(notice,"span","Sign in again at the eight-hour limit.");
      warning = setTimeout(warn,60000);
    }
    warning = setTimeout(warn,Math.max(0,clock.remaining-300)*1000);
    expiry = setTimeout(() => lockScreen("Session expired. Sign in again."),clock.remaining*1000);
  }
  function lockScreen(message, recover=true) {
    generation++;
    pending = false;
    if (!recover) drafts = null;
    if (recover && current && !current.preview) {
      const forms = new Map();
      for (const f of main.querySelectorAll("form[data-draft]")) {
        const fields = [...f.querySelectorAll("textarea,input[type=text],input[type=datetime-local],select")];
        if (f.autosave?.dirty)
          forms.set(f.dataset.draft,{revision:f.autosave.revision,fields:fields.map(el=>[el.name,el.value])});
      }
      drafts = (forms.size || draftForms().some(f=>f.autosave.revision)) ? {actor:current.actor,offering:current.offering,forms} : null;
    }
    login(message+(drafts ? " Unsent text can be recovered in this tab." : ""));
  }
  function recoverDrafts(v) {
    const saved = drafts;
    drafts = null;
    if (!saved || v.preview || saved.actor!==v.actor || saved.offering!==v.offering) return;
    let restored = false;
    for (const f of main.querySelectorAll("form[data-draft]")) {
      const local = saved.forms.get(f.dataset.draft);
      if (!local) continue;
      for (const [field,value] of local.fields) f.elements.namedItem(field).value = value;
      f.autosave.revision = local.revision;
      f.dispatchEvent(new Event("input"));
      f.closest("details").open = true;
      restored = true;
    }
    if (restored) add(main,"div","Draft restored. Review it before submitting.").setAttribute("role","status");
  }
  if (channel) channel.onmessage = e => {
    if (e.data==="logout") { if (current?.ldap || drafts || pending) lockScreen("Signed out.",false); }
    else if (current?.ldap && e.data==="check") send({action:"status"},notice);
  };
  document.addEventListener("visibilitychange",()=>{
    if (!document.hidden && current?.ldap) send({action:"status"},notice);
  });
  function add(parent, tag, text="", cls="") {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = cls;
    parent.append(node);
    return node;
  }
  function block(parent, title) {
    const section = add(parent,"details");
    add(section,"summary",title);
    return section;
  }
  function headersForCourse() {
    const headers = {"Content-Type":"application/json"};
    if (sessionStorage.getItem(key)) headers.Authorization = "Bearer "+sessionStorage.getItem(key);
    return headers;
  }
  function enableDraft(f,action,extra) {
    const saved = current.drafts?.[f.dataset.draft];
    const state = f.autosave = {dirty:false, revision:saved?.revision ?? null};
    const tools = add(f,"div","","draft");
    const status = add(tools,"small","Private draft · Saves automatically");
    status.setAttribute("aria-live","polite");
    const save = add(tools,"button","Save draft");
    const discard = add(tools,"button","Discard draft");
    save.type = discard.type = "button";
    save.hidden = true;
    discard.hidden = !saved;
    if (saved) {
      for (const [field,value] of Object.entries(saved.fields)) {
        const control=f.elements.namedItem(field);
        if (control) control.value=value;
      }
      f.closest("details").open = true;
      status.textContent = "Draft restored · "+new Date(saved.saved).toLocaleString();
    }
    const actor=current.actor, offering=current.offering;
    let timer, serial=0;
    function schedule() {
      if (!timer) timer = setTimeout(()=>state.flush(),2000);
    }
    f.oninput = () => {
      if (action==="ask" && !state.revision && !state.dirty && !f.elements.subject.value && !f.elements.message.value) return;
      serial++;
      state.dirty = true;
      status.textContent = "Editing…";
      save.hidden = discard.hidden = false;
      if (!state.busy) schedule();
    };
    state.flush = async (remove=false) => {
      clearTimeout(timer);
      timer = null;
      if (state.busy) {
        await state.busy;
        if (!f.isConnected || state.failed) return false;
      }
      if (!state.dirty && !remove) return true;
      if (!f.isConnected) return false;
      const version = serial;
      const data = {action:"draft",actor,offering,kind:action,...extra,revision:state.revision,
                    fields:Object.fromEntries(new FormData(f)),discard:remove};
      status.textContent = remove ? "Discarding…" : "Saving…";
      save.disabled = discard.disabled = true;
      state.failed=false;
      state.busy = (async () => {
        try {
          const res = await fetch("/course",{method:"POST",headers:headersForCourse(),
            redirect:"error",body:JSON.stringify(data)});
          const result = await res.json();
          if (!f.isConnected) return false;
          if (res.status===401) { lockScreen("Sign in to recover your unsent text."); return false; }
          if (res.status===403) { lockScreen("Course access changed.",false); return false; }
          if (!res.ok) throw Error(result.error || "Please retry.");
          state.revision = result.revision;
          state.dirty = serial!==version;
          if (state.dirty) {
            status.textContent="Editing…";
            schedule();
          } else {
            if (remove) f.reset();
            status.textContent = remove ? "Draft discarded" : "Saved at "+new Date(result.saved).toLocaleTimeString()+" · Private";
            save.hidden = true;
            discard.hidden = remove;
          }
          return true;
        } catch(e) {
          state.failed=true;
          status.textContent="Not saved. "+e.message;
          return false;
        } finally {
          save.disabled = discard.disabled = false;
          state.busy=null;
        }
      })();
      return state.busy;
    };
    save.onclick=()=>state.flush();
    discard.onclick=()=>{ if (confirm("Discard this draft and restore the original form?")) state.flush(true); };
  }
  function draftForms() {
    return [...main.querySelectorAll("form[data-draft]")].filter(f=>f.autosave);
  }
  window.addEventListener("beforeunload",event=>{
    if (draftForms().some(f=>f.autosave.dirty)) {
      event.preventDefault();
      event.returnValue="";
    }
  });
  document.addEventListener("visibilitychange",()=>{
    if (document.hidden) for (const f of draftForms()) if (f.autosave.dirty) f.autosave.flush();
  });
  const audiences = {staff:"Private · author and teaching team",instructors:"Private · author and instructors"};
  const topics = {requirements:"Requirements",howTo:"How to",debugging:"Debugging",grading:"Grading",other:"Other"};
  function selectField(parent,name,label,options) {
    const line=add(parent,"label",label);
    const select=add(line,"select");
    select.name=name;
    select.setAttribute("aria-label",label);
    for (const [value,text] of options) select.append(new Option(text,value));
    return select;
  }
  function questionBoard(v,alert) {
    const board=add(main,"section","","questions");
    add(board,"h2",v.discussionGuide?.heading || "Questions for staff");
    if (v.discussionGuide) add(board,"p",v.discussionGuide.message);
    const scopes=[["","Whole course"],...v.assignments.map(a=>[a.id,a.title])];
    const team=v.roles.some(r=>["uta","ta","gta","instructor"].includes(r));
    let ask, routeTopic;
    if (!v.preview) {
      ask=block(board,"Ask a question");
      form(ask,"ask","Post question",[
        ["assignment","About",scopes],["category","Question type",Object.entries(topics)],
        ["audience","Who can read this?",Object.entries(audiences)],
        ["subject","Subject"],["message","Your question","area"]]);
      const f=ask.querySelector("form"), audience=f.elements.audience;
      const hint=add(ask,"small","Only you and the selected staff can read this thread. They will see your login. The audience cannot be changed after posting.");
      const existing=add(f,"div");
      existing.setAttribute("aria-live","polite");
      const editor=add(f,"div");
      editor.append(f.elements.subject.parentElement,f.elements.message.parentElement);
      const submit=f.querySelector("button:not([type])");
      f.insertBefore(editor,f.querySelector(".draft"));
      f.insertBefore(existing,editor);
      routeTopic=()=>{
        const category=f.elements.category.value;
        for (const option of audience.options) option.disabled=category==="grading" && option.value!=="instructors";
        if (category==="grading") audience.value="instructors";
        const matches=v.threads.filter(t=>t.author===v.name && t.assignment===f.elements.assignment.value && t.category===category);
        const t=matches.find(t=>t.state==="open") || matches.find(t=>t.audience===audience.value);
        existing.replaceChildren();
        submit.disabled=submit.hidden=!!t;
        editor.hidden=!!t && !f.elements.subject.value && !f.elements.message.value;
        for (const field of [f.elements.subject,f.elements.message]) field.required=!t;
        if (!t) return;
        const different=t.audience!==audience.value;
        add(existing,"p",different
          ? "You already have a pending question for a different audience. Close it first to change audiences."
          : t.state==="open" ? "Update your pending question or close it if you have solved it."
          : "Continue this topic in your existing conversation.");
        if (!editor.hidden) add(existing,"small","Your unsent text below stays in this draft. Copy any changes into the existing conversation.");
        const jump=add(existing,"button","Open “"+t.subject+"” · "+audiences[t.audience]);
        jump.type="button";
        jump.onclick=()=>{
          mode.value=scope.value="all"; search.value=""; filter();
          const {row}=cards.find(c=>c.t===t);
          row.open=true;
          row.scrollIntoView({block:"start"});
          row.querySelector("summary").focus({preventScroll:true});
        };
      };
      f.addEventListener("input",routeTopic,true);
      f.addEventListener("reset",()=>queueMicrotask(routeTopic));
      routeTopic();
      f.insertBefore(hint,f.querySelector(".draft"));
    }
    const filters=add(board,"div","","thread-filters");
    const search=add(add(filters,"label","Search discussions"),"input");
    search.type="search";
    search.placeholder="Subject, message or login";
    const scope=selectField(filters,"scope","Discussion scope",[["all","All topics"],...scopes]);
    const modes=[["all","All visible"],["mine","My questions"],["open","Needs an answer"],["answered","Answered"],["closed","Closed"]];
    if (team) modes.unshift(["queue","Staff queue"],["claimed","Claimed by me"],["skipped","Skipped by me"]);
    const mode=selectField(filters,"mode","Show threads",modes);
    mode.value="all";
    const count=add(board,"small");
    count.setAttribute("aria-live","polite");
    const list=add(board,"div");
    const cards=[];
    for (const t of v.threads) {
      const row=block(list,"");
      row.className="thread";
      const heading=row.querySelector("summary");
      add(heading,"span",t.subject);
      add(heading,"span",({open:"Needs an answer",answered:"Answered",closed:"Closed"})[t.state],"thread-state "+t.state);
      const about=scopes.find(([id])=>id===t.assignment)?.[1] || "Whole course";
      const meta=[about,topics[t.category],audiences[t.audience],t.author,(t.messages.length-1)+" replies"];
      if (t.claimed) meta.push("Claimed by "+t.claimed);
      add(heading,"small",meta.join(" · "));
      const controls=add(row,"div","","thread-actions");
      function action(title,action) {
        add(controls,"button",title).onclick=()=>send({action,thread:t.key,version:t.version},alert);
      }
      if (!v.preview && t.state==="open" && t.staff) {
        if (!t.claimed) action("Claim for 15 minutes","claim");
        else if (t.claimed===v.name || v.roles.includes("instructor")) action("Release claim","release");
        if (!t.skipped) action("Skip for now","skip");
      }
      if (!v.preview && t.manage) {
        if (t.state==="closed") action("Reopen question","reopenThread");
        else action("Close question","closeThread");
      }
      const parents=[];
      const numbers=new Map();
      for(const [index,m] of t.messages.entries()) {
        const node=add(row,"article","","entry "+m.kind);
        const title="#"+(index+1)+" · "+m.author+" · "+m.kind;
        numbers.set(m.key,index+1);
        parents.push([m.key,title+" · "+m.message.slice(0,50)]);
        add(node,"strong",title);
        add(node,"small",new Date(m.date).toLocaleString()+(m.revised?" · Updated":"")+(m.parent?" · in reply to #"+numbers.get(m.parent):""));
        add(node,"p",m.message);
      }
      if (!v.preview) {
        const draft=v.drafts?.[JSON.stringify(["respond",{thread:t.key}])];
        const last=t.messages.at(-1);
        const updating=t.author===v.name && t.state==="open" && last.author===v.name;
        const revision=v.drafts?.[JSON.stringify(["revise",{thread:t.key}])];
        if (revision && !updating) {
          add(row,"strong","Unsent edit · "+revision.fields.subject);
          add(row,"p",revision.fields.message);
        }
        if (updating) {
          add(row,"small","Updating replaces the pending question and moves it to the back of the staff queue. If you no longer need help, close the question.");
          form(row,"revise","Update question",
               [["subject","Update subject","text",t.subject],["message","Update your question","area",last.message]],
               {thread:t.key,version:t.version});
        } else if (t.state!=="closed" && (!t.claimed || t.claimed===v.name)) {
          form(row,"respond",t.staff?"Post answer":"Post follow-up",
               [["parent","Reply to",parents.reverse()],["message",t.staff?"Your answer":"Your reply","area"]],
               {thread:t.key,version:t.version});
        } else {
          add(row,"small",t.state==="closed"?"This question is closed.":"Claimed by "+t.claimed+". Refresh to check availability.");
          if (draft) {
            add(row,"strong","Your private draft");
            add(row,"p",draft.fields.message);
          }
        }
      }
      if (t.key===v.focusThread) row.open=true;
      cards.push({row,t,haystack:[t.subject,about,topics[t.category],...t.messages.map(m=>m.author+" "+m.message)].join(" ").toLowerCase()});
    }
    function filter() {
      let total=0;
      const q=search.value.trim().toLowerCase();
      const queue=mode.value==="queue";
      for (const {row,t,haystack} of cards) {
        const matches=mode.value==="all" || mode.value===t.state ||
          (mode.value==="mine" && t.author===v.name) ||
          (queue && t.staff && !t.skipped && t.state==="open" && (!t.claimed || t.claimed===v.name)) ||
          (mode.value==="claimed" && t.claimed===v.name) ||
          (mode.value==="skipped" && t.skipped && t.state==="open");
        row.hidden=!(matches && (scope.value==="all" || scope.value===t.assignment) && haystack.includes(q));
        if (!row.hidden) total++;
      }
      const sorted=queue ? [...cards].sort((a,b)=>a.t.updated.localeCompare(b.t.updated)) : cards;
      for (const card of sorted) list.append(card.row);
      count.textContent=total+" visible thread"+(total===1?"":"s")+(queue?" · oldest waiting first":"");
    }
    search.oninput=scope.onchange=mode.onchange=filter;
    filter();
    return {
      focus:()=>cards.find(c=>c.t.key===v.focusThread)?.row.scrollIntoView({block:"start"}),
      show(id) {
        search.value=""; scope.value=id; mode.value="all"; filter();
        if (ask) {
          const f=ask.querySelector("form");
          if (!f.autosave.dirty && !f.autosave.revision) {
            f.elements.assignment.value=id;
            routeTopic();
            ask.open=true;
          }
        }
        board.scrollIntoView({block:"start"});
      }
    };
  }
  function form(parent, action, button, fields, extra={}) {
    const f = add(parent,"form");
    f.method = "post";
    if (["requestSupport","reviewSupport","ask","revise","respond","post","submit","grade","decide","extension"].includes(action))
      f.dataset.draft = JSON.stringify([action,["respond","revise"].includes(action)?{thread:extra.thread}:extra]);
    for (const [field, label, type="text", preset="", required=true] of fields) {
      if (Array.isArray(type)) {
        selectField(f,field,label,type);
        continue;
      }
      if (type==="role") {
        const set = add(f,"fieldset");
        add(set,"legend",label);
        for (const [id,title] of Object.entries(labels)) {
          const row = add(set,"label");
          const box = add(row,"input");
          box.type="checkbox"; box.value=id; box.name="roles";
          box.checked = (preset || ["student"]).includes(id);
          row.append(title);
        }
        continue;
      }
      const wrapper = add(f,"label",label);
      const control = add(wrapper, type === "area" ? "textarea" : "input");
      if (type !== "area") control.type = type;
      control.defaultValue = preset;
      control.name = field;
      control.required = required;
    }
    if (f.dataset.draft && !current.preview) enableDraft(f,action,extra);
    const submit = add(f,"button",button);
    const error = add(f,"div");
    error.setAttribute("role","alert");
    f.onsubmit = async e => {
      e.preventDefault();
      if (submit.hidden) return;
      submit.disabled = true;
      const fields = new FormData(f);
      const data = Object.fromEntries(fields);
      if (f.querySelector("fieldset")) data.roles = fields.getAll("roles");
      await send({action, ...data, ...extra},error);
      submit.disabled = false;
    };
  }
  function cookieNotice(parent) {
    const template = document.querySelector("#cookie-disclosure");
    if (template) parent.append(template.content.cloneNode(true));
  }
  function login(message="") {
    stopClock();
    current = null;
    main.replaceChildren();
    nav.replaceChildren();
    document.querySelector("#course-footer").replaceChildren();
    const welcome = document.querySelector("#welcome");
    if (welcome) main.append(welcome.content.cloneNode(true));
    const box = add(main,"section","","login");
    add(box,"h1","Course sign in");
    add(box,"small","Use your University of Guelph Central Login username and password.");
    const f = add(box,"form");
    f.method = "post";
    const username = add(add(f,"label","Central Login username"),"input");
    username.name = username.autocomplete = "username";
    username.autocapitalize = "off";
    username.spellcheck = false;
    const password = add(add(f,"label","Password"),"input");
    password.name = password.type = "password";
    password.autocomplete = "current-password";
    username.required = password.required = true;
    cookieNotice(f);
    const button = add(f,"button","Sign in");
    const alert = add(f,"div",message);
    alert.setAttribute("role","alert");
    f.onsubmit = async e => {
      e.preventDefault();
      button.disabled = true;
      alert.textContent = "Signing in…";
      const credentials = {action:"login",username:username.value,password:password.value};
      password.value = "";
      await send(credentials,alert);
      button.disabled = false;
    };
    if (drafts?.forms.size) add(box,"button","Discard local edits").onclick = () => lockScreen("Drafts discarded.",false);
    username.focus();
  }
  function importClasslist(admin, selected) {
    const panel = block(admin,"Import classlist");
    if (!selected.term) {
      add(panel,"p","Identify this offering before importing a classlist.");
      return;
    }
    add(panel,"p","Import students into "+selected.code+" · "+selected.term+". Only student profiles are updated. Existing roles and disabled accounts are preserved. Nobody is removed.");
    add(panel,"small","UTF-8 CSV · up to 200 KB and 1,500 rows. Include Student ID, Last Name, First Name, Section, Course, Term and E-mail. Use @uoguelph.ca addresses.");
    const file = add(add(panel,"label","Classlist CSV"),"input");
    file.type = "file";
    file.accept = ".csv,text/csv";
    const review = add(panel,"button","Review classlist");
    const error = add(panel,"div");
    error.setAttribute("role","alert");
    const result = add(panel,"div");
    file.onchange = ()=>{ error.textContent=""; result.replaceChildren(); };
    review.onclick = async ()=>{
      const source = file.files[0];
      error.textContent="";
      result.replaceChildren();
      if (!source || source.size>200000) {
        error.textContent="Select a classlist CSV up to 200 KB.";
        return;
      }
      review.disabled=true;
      try {
        const csv = new TextDecoder("utf-8",{fatal:true}).decode(await source.arrayBuffer());
        if (!file.isConnected || source!==file.files[0]) return;
        const plan = await send({action:"reviewRoster",csv},error);
        if (!plan || !file.isConnected || source!==file.files[0]) return;
        const counts = {};
        for (const r of plan.rows) counts[r.status]=(counts[r.status]||0)+1;
        add(result,"h3","Review · "+selected.code+" · "+selected.term);
        add(result,"p",Object.entries(counts).map(([k,n])=>k+" "+n).join(" · "));
        const table=add(result,"div","","import-preview");
        for (const r of plan.rows)
          add(table,"div",[r.status,r.name,r.studentID,r.lastName+", "+r.firstName,r.section].filter(Boolean).join(" · "));
        if (counts.Add || counts["Update profile"]) {
          const apply = add(result,"button","Confirm import");
          apply.onclick = async ()=>{
            if (source!==file.files[0]) return;
            apply.disabled=true;
            await send({action:"importRoster",csv,revision:plan.revision},error);
            apply.disabled=false;
          };
        }
      } catch { error.textContent="Unable to read this file. Choose a UTF-8 CSV."; }
      finally { review.disabled=false; }
    };
  }
  function roster(admin,v,alert) {
    const list = block(admin,"Course roster · " + v.roster.length);
    const controls=add(list,"div","","roster-filters");
    const search=add(add(controls,"label","Search roster"),"input");
    search.type="search";
    search.placeholder="Name, login, ID or section";
    const role=add(add(controls,"label","Filter by role"),"select");
    role.append(new Option("All roles",""));
    for (const [key,label] of Object.entries(labels)) role.append(new Option(label,key));
    const state=add(add(controls,"label","Filter by access"),"select");
    state.append(new Option("All accounts",""),new Option("Enabled","true"),new Option("Disabled","false"));
    const status=add(list,"small");
    status.setAttribute("aria-live","polite");
    const rows=add(list,"div");
    const more=add(list,"button","Show 25 more");
    let limit=25;
    function draw() {
      const needle=search.value.trim().toLowerCase();
      const accounts=v.roster.filter(u=>(!role.value || u.roles.includes(role.value)) &&
        (!state.value || String(u.enabled)===state.value) &&
        [u.name,u.firstName+" "+u.lastName,u.lastName+", "+u.firstName,u.studentID,u.email,u.section]
          .some(s=>s.toLowerCase().includes(needle)));
      status.textContent="Showing "+Math.min(limit,accounts.length)+" of "+accounts.length+" matching accounts";
      more.hidden=accounts.length<=limit;
      rows.replaceChildren();
      for (const u of accounts.slice(0,limit)) {
        const entry=add(rows,"div","","entry");
        const full=[u.firstName,u.lastName].filter(Boolean).join(" ");
        add(entry,"strong",full ? full+" · "+u.name : u.name);
        const profile=[u.studentID,u.section && "Section "+u.section,u.email].filter(Boolean);
        if (profile.length) add(entry,"small",profile.join(" · "));
        add(entry,"p",u.roles.map(r=>labels[r]).join(", ")+(u.enabled ? "" : " · disabled"));
        if (u.name===v.founder) add(entry,"small","Founding instructor · protected");
        if (u.name===v.name || u.name===v.founder) continue;
        if (u.enabled && !u.roles.includes("instructor"))
          add(entry,"button","View as "+u.name).onclick = () => send({action:"preview",username:u.name},alert);
        form(block(entry,"Edit roles"),"roles","Save roles",[["roles","Course roles","role",u.roles]],{username:u.name});
        if (!v.demo) add(entry,"button",u.enabled ? "Disable access" : "Enable access").onclick = () => {
          if (confirm((u.enabled?"Disable":"Enable")+" access for "+u.name+" in "+v.title+"?"))
            send({action:"access",username:u.name,enabled:!u.enabled},alert);
        };
      }
    }
    more.onclick=()=>{limit+=25;draw();};
    search.oninput=role.onchange=state.onchange=()=>{limit=25;draw();};
    draw();
    if (!v.demo || v.offering!=="main") {
      add(list,"h3","Enrol a user");
      if (v.demo) add(list,"small","Use sample-ta, sample-student or other-student.");
      add(list,"small","Select all applicable roles. Graduate TAs, teaching assistants and instructors can see other students’ submissions. Instructors can manage this roster.");
      form(list,"enroll","Enroll user",[["username",v.demo ? "Fictional username" : v.ldap ? "Central Login username" : "University SSO identifier"],["role","Course role","role"]]);
    }
  }
  const supportLabels={pending:"Awaiting instructor",clarify:"More information needed",
    approved:"Approved",declined:"Declined",withdrawn:"Withdrawn",recorded:"Earlier decision"};
  const whenDue=value=>value.replace("T"," ")+" · Guelph time";
  function requestsPanel(v,student,instructor,alert) {
    if (!student && !instructor) return;
    const panel=add(main,"section","","support");
    add(panel,"h2",v.requestGuide?.heading || "Extensions and special consideration");
    add(panel,"p",v.requestGuide?.message || "Explain the impact on coursework. Leave out medical records and sensitive details.");
    add(panel,"small","Only the requesting student and course instructors can see the request and replies. Deadline changes require approval.");
    const card=(parent,kind,id,name,record)=>{
      const ext=kind==="extension", own=name===v.name;
      const assignment=v.assignments.find(a=>a.id===id);
      const pending=["pending","clarify"].includes(record?.status);
      const target={id,kindOfRequest:kind,student:name,version:record?.version??0};
      const label=ext?"Extension":"Special consideration";
      const line=block(parent,own ? (ext?"Request an extension":"Request special consideration") : name+" · "+label+" · "+(assignment?.title||"Whole course"));
      line.className="support-case";
      const summary=line.querySelector("summary");
      if (v.focusRequest && v.focusRequest.id===id && v.focusRequest.student===name && v.focusRequest.kindOfRequest===kind) {
        line.open=true;
        line.dataset.focus="yes";
        if (parent.tagName==="DETAILS") parent.open=true;
      }
      if (record) {
        add(summary,"span",supportLabels[record.status],"thread-state "+(pending?"open":record.status==="approved"?"answered":""));
      }
      if (ext) add(line,"small","Assignment deadline · "+assignment.due+(record?.approved?" · Approved deadline · "+whenDue(record.approved):""));
      for (const event of record?.events||[]) {
        const entry=add(line,"article","","entry");
        add(entry,"strong",event.status==="pending"?"Request":supportLabels[event.status]);
        add(entry,"small",[event.actor,event.date && new Date(event.date).toLocaleString()].filter(Boolean).join(" · "));
        if (event.deadline) add(entry,"p",(event.status==="approved"?"Approved deadline · ":"Requested deadline · ")+whenDue(event.deadline));
        if (event.message) add(entry,"p",event.message);
      }
      if (v.preview) return;
      if (own && student) {
        const legacy=ext && v.drafts?.[JSON.stringify(["extension",{id}])];
        const fields=[["request",ext?"Reason for extension":"Arrangement requested and impact on coursework","area",
          pending && record.status==="pending"?record.request:legacy?.fields?.request||""]];
        if (ext) fields.unshift(["proposed","Requested deadline (Guelph time)","datetime-local",pending?record.proposed:""]);
        const caption=record?.status==="clarify"?"Send clarification":pending?"Update request":record?"Send new request":"Send request";
        form(line,"requestSupport",caption,fields,target);
        if (pending) add(line,"button","Withdraw request","withdraw").onclick=()=>{
          if (confirm("Withdraw this request? The conversation will remain available.")) send({action:"withdrawSupport",...target},alert);
        };
      } else if (!own && instructor && record.status==="pending") {
        const legacy=ext && v.drafts?.[JSON.stringify(["decide",{id,student:name}])];
        const fields=[["outcome","Decision",[["","Choose an outcome"],["approved","Approve"],["declined","Decline"],["clarify","Ask for clarification"]]],
          ["decision","Message to student","area",legacy?.fields?.decision||""]];
        if (ext) fields.push(["deadline","Approved deadline (Guelph time)","datetime-local",record.proposed,false]);
        form(line,"reviewSupport","Send decision",fields,target);
        const f=line.querySelector("form"), outcome=f.elements.outcome;
        outcome.required=true;
        if (ext) {
          const refresh=()=>{
            const grant=outcome.value==="approved";
            f.elements.deadline.parentElement.hidden=!grant;
            f.elements.deadline.disabled=!grant;
            f.elements.deadline.required=grant;
          };
          f.addEventListener("input",refresh,true);
          f.addEventListener("reset",()=>queueMicrotask(refresh));
          refresh();
        }
      }
    };
    if (instructor) {
      const records=v.support.filter(r=>r.student!==v.name);
      const waiting=records.filter(r=>r.status==="pending").sort((a,b)=>a.updated.localeCompare(b.updated));
      const queue=block(panel,"Awaiting review · "+waiting.length);
      queue.open=waiting.length>0;
      for (const r of waiting) card(queue,r.kind,r.id,r.student,r);
      const others=records.filter(r=>r.status!=="pending").sort((a,b)=>b.updated.localeCompare(a.updated));
      const history=block(panel,"Waiting for students and past decisions · "+others.length);
      for (const r of others) card(history,r.kind,r.id,r.student,r);
    }
    if (student) {
      const render=(parent,kind,id)=>card(parent,kind,id,v.name,v.support.find(r=>r.student===v.name && r.kind===kind && r.id===id));
      render(panel,"consideration","");
      return (box,a)=>{
        render(box,"extension",a.id);
        render(box,"consideration",a.id);
      };
    }
  }
  function display(v, message) {
    current = v;
    main.replaceChildren();
    nav.replaceChildren();
    const alert = add(main,"div");
    alert.setAttribute("role","alert");
    const footer = document.querySelector("#course-footer");
    footer.replaceChildren();
    if (v.ldap) cookieNotice(footer);
    if (v.ldap) add(nav,"button","Sign out").onclick = () => send({action:"logout"},alert);
    if (v.developer && !v.preview) {
      add(nav,"button","Developer Mode").onclick = async () => {
        if (pending) return;
        for (const f of draftForms()) if (!await f.autosave.flush() || f.autosave.dirty) return;
        location.assign("/developer");
      };
      if (!v.offerings.length) {
        add(main,"h1","Welcome, "+v.actor);
        add(main,"p","Open Developer Mode to work on this image. You have no course assignments.");
        return;
      }
    }
    if (v.demo) add(nav,"strong","Local test · fictional data only");
    if (v.preview) {
      const banner = add(main,"div","Read-only preview of "+v.name+" · Signed in as "+v.actor,"preview");
      add(banner,"button","Return to my account").onclick = () => send({action:"read"},alert);
    } else {
      add(nav,"button","Refresh").onclick = () => send({action:"read"},alert);
      if (v.offerings.length>1) {
        const choose = add(nav,"select");
        choose.setAttribute("aria-label","Course offering");
        for (const c of v.offerings)
          choose.append(new Option([c.code,c.term,c.title].filter(Boolean).join(" · "),c.key,false,c.key===v.offering));
        choose.onchange = () => { const offering = choose.value; choose.value=v.offering; send({action:"read",offering},alert); };
      }
    }
    const selected = v.offerings.find(c=>c.key===v.offering);
    if (selected.code) add(main,"small",selected.code+" · "+selected.term);
    add(main,"h1",v.title);
    if (v.contact || v.contactEmail)
      add(main,"p","Instructor contact · "+[v.contact,v.contactEmail].filter(Boolean).join(" · "));
    const instructor = v.roles.includes("instructor"), student = v.roles.includes("student");
    const staff = instructor || v.roles.includes("ta") || v.roles.includes("gta");
    add(main,"small",v.name + " · " + v.roles.map(r=>labels[r]).join(" · "));
    if (message) add(main,"div",message).setAttribute("role","status");
    if (instructor) {
      const admin = add(main,"section");
      add(admin,"h2","Course administration");
      const settings = block(admin,"Course details");
      add(settings,"small","Shown to members of this offering. Contact details do not grant access.");
      form(settings,"settings","Save course details",[
        ["title","Course title","text",v.title],
        ["contact","Instructor name (optional)","text",v.contact,false],
        ["contactEmail","Instructor email (optional)","email",v.contactEmail,false]]);
      const offeringFields = [["code","Course code (CIS*1500)"],["term","Term (F26, W27 or S27)"]];
      if (!selected.term) form(block(admin,"Identify this offering"),"identify","Save course and term",offeringFields);
      if (v.manager) {
        const next = block(admin,"Create another offering");
        add(next,"small","Start with no assignments. You will be the founding instructor. Adding an instructor grants full course and roster access.");
        const fields=[["title","Course name"],...offeringFields];
        if (!v.demo) fields.push(["instructor","Additional instructor login (optional)","text","",false]);
        form(next,"create","Create offering",fields);
      }
      const post = block(admin,"Post assignment");
      form(post,"post","Post assignment",[["title","Assignment title"],["instructions","Instructions","area"],["due","Due date, time and time zone"]]);
      roster(admin,v,alert);
      if (v.manager && v.ldap) importClasslist(admin,selected);
      const events = block(admin,"Recent course activity");
      for (const event of v.audit)
        add(events,"p",[new Date(event.date).toLocaleString(),event.actor,event.action,event.target].filter(Boolean).join(" · "));
    }
    const questions=questionBoard(v,alert);
    const requestForms=requestsPanel(v,student,instructor,alert);
    add(main,"h2","Assignments");
    if (!v.assignments.length) add(main,"p","No assignments posted yet.");
    for (const a of v.assignments) {
      const box = add(main,"section");
      add(box,"h2",a.title);
      add(box,"small","Due "+a.due);
      if (a.personalDue) add(box,"p","Your approved deadline · "+whenDue(a.personalDue),"feedback");
      add(box,"p",a.instructions);
      const target = {id:a.id};
      if (student && !a.submissions.some(s=>s.student===v.name)) {
        const submission = block(box,"Submit work");
        add(submission,"small","One text submission. Review it before submitting. The submission time is recorded.");
        form(submission,"submit","Submit work",[["work","Your work","area"]],target);
      }
      if (student || staff) {
      const work = block(box, staff ? "Submissions · "+a.submissions.length : "My submission and feedback");
      if (!a.submissions.length) add(work,"small","Nothing submitted yet.");
      for (const s of a.submissions) {
        const entry = add(work,"div","","entry");
        add(entry,"h3",s.student);
        add(entry,"small",new Date(s.submitted).toLocaleString());
        add(entry,"p",s.work);
        if (s.grade) add(entry,"p","Grade · "+s.grade+"\n"+s.feedback,"feedback");
        if (staff && s.student!==v.name) form(entry,"grade","Return feedback",[["grade","Grade","text",s.grade],["feedback","Feedback","area",s.feedback]],
          {...target,student:s.student,version:String(s.version)});
      }
      }
      requestForms?.(box,a);
      const n=v.threads.filter(t=>t.assignment===a.id).length;
      add(box,"button","Assignment questions · "+n).onclick=()=>questions.show(a.id);
      const oldDraft=v.drafts?.[JSON.stringify(["reply",target])];
      if (!a.discussion.length && !oldDraft) continue;
      const discussion = block(box,"Earlier posts (read-only) · "+a.discussion.length);
      for (const p of a.discussion) {
        const entry = add(discussion,"div","","entry");
        add(entry,"small",p.author+" · "+new Date(p.date).toLocaleString());
        add(entry,"p",p.message);
      }
      if (oldDraft) {
        add(discussion,"strong","Your unsent draft · copy into a new private question if needed");
        add(discussion,"p",oldDraft.fields.message);
      }
    }
    if (v.preview) for (const control of main.querySelectorAll("form input,form textarea,form button")) control.disabled = true;
    recoverDrafts(v);
    if (v.focusRequest) main.querySelector(".support-case[data-focus]")?.scrollIntoView({block:"start"});
    else if (v.focusThread) questions.focus();
    else window.scrollTo(0,0);
  }
  async function send(data, error) {
    if (pending && data.action==="logout") {
      generation++;
      pending = false;
    }
    if (pending) return;
    if (current?.preview && !["read","continue","status","logout"].includes(data.action)) return;
    if (current) data = {actor:current.actor,offering:current.offering,...data};
    if (current && ["create","identify","settings","roles","enroll","access","reviewRoster","importRoster"].includes(data.action))
      data.adminVersion=current.adminVersion;
    const epoch = generation;

    pending = true;
    try {
      if (!["status","continue"].includes(data.action)) {
        for (const f of draftForms()) {
          const ok = await f.autosave.flush();
          if (epoch!==generation || !f.isConnected) return;
          if (!ok || f.autosave.dirty) {
            if (data.action==="logout" && confirm("Some edits are not saved. Sign out anyway?")) break;
            error.textContent="Check your unsaved draft before continuing.";
            return;
          }
          if (f.contains(error)) data.revision=f.autosave.revision;
        }
      }
      const headers = headersForCourse();
      const body = JSON.stringify(data);
      delete data.password;
      const res = await fetch("/course",{method:"POST",redirect:"error",headers,body});
      if (epoch!==generation) return;
      if (res.status === 401) {
        if (data.action === "login") error.textContent = "Sign-in failed. Check your credentials and course enrollment.";
        else lockScreen("Sign in to access your course.");
        return;
      }
      if (res.status === 403 || res.redirected) throw Object.assign(Error("Access denied"),{denied:true});
      const result = await res.json();
      if (epoch!==generation) return;
      if (!res.ok) throw Error(result.error || "Request failed. Check your entry.");

      if (result.signedOut) { channel?.postMessage("logout"); lockScreen("Signed out.",false); return; }
      if (result.clock) {
        schedule(result.clock);
        if (data.action!=="status") channel?.postMessage("check");
        if (!result.view) return result.plan;
      }
      if (drafts && data.action==="login" && drafts.actor===result.view.actor &&
          drafts.offering!==result.view.offering && result.view.offerings.some(c=>c.key===drafts.offering)) {
        pending=false;
        return await send({action:"read",actor:drafts.actor,offering:drafts.offering},error);
      }
      if (draftForms().some(f=>f.autosave.dirty) && data.action!=="login") { error.textContent="New edits detected. Refresh after saving."; return; }
      if (result.plan) return result.plan;
      display(result.view, ({ask:"Question posted.",revise:"Question updated.",respond:"Response posted.",claim:"Claimed for 15 minutes.",release:"Claim released.",skip:"Skipped in your queue.",closeThread:"Question closed.",reopenThread:"Question reopened.",settings:"Course details saved.",importRoster:result.view.importSummary,roles:"Roles saved.",create:"Offering created.",identify:"Offering updated.",post:"Assignment posted.",submit:"Work submitted.",grade:"Feedback returned.",reply:"Message posted.",
        requestSupport:"Request sent.",reviewSupport:"Decision sent.",withdrawSupport:"Request withdrawn.",extension:"Request sent.",decide:"Decision sent.",enroll:"User enrolled.",access:"Access updated."})[data.action]);
    } catch (e) {
      if (epoch!==generation) return;
      if (e.denied) {
        if (current?.ldap) { lockScreen("Course access changed. Sign in again.",false); return; }
        main.replaceChildren();
        nav.replaceChildren();
        add(main,"h1","Course access required");
        add(main,"p","Check your university sign-in and course enrollment, then reload this page.");
      } else error.textContent = e.message;
    } finally { if (generation===epoch) pending = false; }
  }
  const status = add(main,"p","Checking course access…");
  send({action:"read"},status);
  window.addEventListener("pageshow",event => { if (event.persisted) location.reload(); });
})();
