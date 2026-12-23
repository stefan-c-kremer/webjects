"use strict";
(async () => {
  const $ = selector => document.querySelector(selector);
  const storageKey = "webjects.library";
  if (location.hash) {
    sessionStorage.setItem(storageKey, location.hash.slice(1));
    history.replaceState(null, "", "/");
  }
  const key = sessionStorage.getItem(storageKey);
  if (!key) return;
  const request = async (path, data = {}) => {
    const upload = path === "/inspect";
    const response = await fetch(path, {method:"POST", headers:{
      "Authorization":"Bearer " + key, "Content-Type":upload ? "application/zip" : "application/json"
    }, body:upload ? data : JSON.stringify(data)});
    if (response.status === 413) throw Error("ZIP exceeds the local import limit.");
    if (!response.ok) throw Error(await response.text() || "Reopen Webjects Images to start a new session.");
    return response.json();
  };
  const form = $("form"), file = $("#file"), error = $("[role=alert]");
  const {imageName, trust} = form.elements;
  const submit = $("button[type=submit]");
  let ticket;
  const installed = new Set();
  async function showImages() {
    const images = await request("/list");
    $("#notice").textContent = "";
    $("#library").hidden = false;
    $("#empty").hidden = images.length > 0;
    installed.clear();
    $("ul").replaceChildren();
    $("#resume").hidden = !images.length;
    for (const saved of images) {
      // A launcher that was already running can still return a list of strings.
      const copy = typeof saved === "string" ? {name:saved} : saved;
      const name = copy.name;
      installed.add(name.toLowerCase());
      const li = document.createElement("li");
      const open = document.createElement("button");
      const label = document.createElement("div");
      const title = document.createElement("strong");
      const description = document.createElement("span");
      title.textContent = name;
      const actions = {login:"Sign in with your existing account", setup:"Finish owner setup",
                       activate:"Enter the temporary password"};
      const origin = copy.legacyAcademic ? "Original boot-003 · Academic Helpdesk (legacy)" : copy.history ? copy.history.join(" → ") :
        copy.interface ? "Matches " + copy.interface + " interface" : "Unknown starter";
      description.textContent = [origin, actions[copy.state] || "Saved on this computer"].filter(Boolean).join(" · ");
      label.append(title, description);
      li.append(label);
      open.textContent = "Open saved copy";
      open.onclick = () => launch("/open", {name});
      const buttons = document.createElement("div");
      buttons.append(open);
      for (const target of [null, copy.upgrade].filter(v => v !== undefined)) {
        const button = document.createElement("button");
        button.textContent = target ? "Upgrade to " + target : "Rename";
        button.onclick = () => manage(name, target);
        buttons.append(button);
      }
      li.append(buttons);
      $("ul").append(li);
    }
  }
  function available(base) {
    let suggestion = base;
    for (let n = 2; installed.has(suggestion.toLowerCase()); n++) {
      const suffix = "-" + n;
      suggestion = base.slice(0,64-suffix.length) + suffix;
    }
    return suggestion;
  }
  function manage(name, target) {
    const dialog = $("dialog"), edit = $("#manage"), input = edit.elements.newName;
    const action = target ? "Upgrade" : "Rename";
    const message = $("dialog [role=alert]");
    message.textContent = "";
    $("#action").textContent = action + " " + name;
    $("#plan").textContent = target ?
      (target === "boot-005" ? "Add editable site content from " : target === "boot-004" ? "Add welcome page editing from " : target === "boot-003" ? "Add website publishing from " : target === "boot-002" ? "Add field and method editing from " : "Add the Object Inspector from ") + target + ". Webjects saves a private backup first and stops if local edits conflict." :
      "Your starter history and saved work stay with this copy.";
    input.value = target && /^(boot-00[012]-local(-[0-9]+)?|Bootstrap-Image-10)$/.test(name)
      ? available(target + "-local") : name;
    $("#confirm").textContent = action;
    $("#cancel").onclick = () => dialog.close();
    edit.onsubmit = async event => {
      event.preventDefault();
      $("#confirm").disabled = true;
      try {
        const result = await request(target ? "/upgrade" : "/rename", {name, target, newName:input.value.trim()});
        dialog.close();
        await showImages();
        $("#notice").textContent = result.backup ? "Upgraded " + result.name + ". Private backup saved in " + result.backup : "Renamed to " + result.name;
      } catch (e) {
        message.textContent = e.message;
      } finally {
        $("#confirm").disabled = false;
      }
    };
    dialog.showModal();
    input.select();
  }
  async function launch(path, body) {
    error.textContent = "";
    file.disabled = submit.disabled = true;
    try {
      const url = await request(path, body);
      location.assign(url);
    } catch (e) {
      error.textContent = e.message;
      file.disabled = false;
      submit.disabled = !trust.checked;
    }
  }
  async function reviewFile() {
    const selected = $("#files").value;
    const current = ticket;
    $("pre").textContent = "Loading…";
    try {
      const text = await request("/source", {ticket, file:selected});
      if (ticket === current && selected === $("#files").value) $("pre").textContent = text;
    } catch (e) {
      $("pre").textContent = e.message;
    }
  }
  $("details").ontoggle = () => { if ($("details").open) reviewFile(); };
  $("#files").onchange = reviewFile;
  function clearReview() {
    form.reset();
    form.hidden = submit.disabled = true;
    $("details").open = false;
    $("pre").textContent = error.textContent = "";
    ticket = null;
  }
  function choose(starter) {
    clearReview();
    file.value = "";
    for (const card of $("#templates").children) card.classList.remove("selected");
    $("#starter").setAttribute("aria-pressed", String(starter));
    $("#upload").setAttribute("aria-pressed", String(!starter));
    $("#templates").hidden = !starter;
    $("#import").hidden = starter;
  }
  async function showStarters() {
    const entries = await request("/catalogue");
    if (!entries.length) return;
    for (const entry of entries) {
      const card = document.createElement("article");
      card.dataset.starter = entry.id;
      const id = document.createElement("small");
      const title = document.createElement("h3");
      const description = document.createElement("p");
      const use = document.createElement("button");
      id.textContent = entry.fork ? entry.id + " · Fork of " + entry.parent : entry.id;
      if (entry.fork) card.classList.add("fork");
      title.textContent = entry.title;
      description.textContent = entry.description;
      use.textContent = "Start from " + entry.id;
      use.onclick = () => prepare(entry);
      card.append(id, title, description, use);
      $("#templates").append(card);
    }
    $("#choices").hidden = false;
    $("#starter").onclick = () => choose(true);
    $("#upload").onclick = () => choose(false);
    choose(true);
  }
  async function prepare(entry) {
    const id = entry?.id;
    for (const card of $("#templates").children) card.classList.remove("selected");
    clearReview();
    const zip = file.files[0];
    if (!id && !zip) return;
    const controls = document.querySelectorAll("#templates button, #choices button, #file");
    controls.forEach(el => el.disabled = true);
    $("#notice").textContent = "Checking the image…";
    try {
      const info = id ? await request("/template", {id}) : await request("/inspect", zip);
      ticket = info.ticket;
      if (entry) {
        for (const card of $("#templates").children) card.classList.toggle("selected", card.dataset.starter === id);
      }
      const source = entry ? entry.title + " (" + id + ")" :
        (info.private ? "Private transfer" : "Public template") + " · " + zip.name;
      const next = info.private ? "Activate by " + new Date(info.expires * 1000).toLocaleString() :
        "You’ll create a new owner account.";
      $("#summary").textContent = "New copy of " + source + " · " + next;
      const base = entry ? entry.suggestedName || id + "-local" : info.interface ? info.interface + "-local" :
        zip.name.replace(/(-public|-private)?\.zip$/i,"").replace(/[^a-z0-9 _-]+/ig," ")
          .replace(/^[ _-]+/,"").slice(0,64).trim() || "My image";
      imageName.value = available(base);
      $("#files").replaceChildren(...info.files.map(name => new Option(name, name)));
      form.hidden = false;
      imageName.select();
    } catch (e) {
      error.textContent = (id || zip.name) + " — " + e.message;
      file.value = "";
    } finally {
      controls.forEach(el => el.disabled = false);
      $("#notice").textContent = "";
    }
  }
  file.onchange = () => prepare(null);
  trust.onchange = () => { submit.disabled = !trust.checked; };
  form.onsubmit = event => {
    event.preventDefault();
    if (ticket && trust.checked) launch("/install", {name:imageName.value.trim(), trust:true, ticket});
  };
  window.onpageshow = event => { if (event.persisted) location.reload(); };
  try {
    await showImages();
    await showStarters();
  } catch (e) {
    $("#notice").textContent = $("#library").hidden ? e.message :
      "Reopen Webjects Images.command to load the starter catalogue. ZIP import is available here.";
  }
})();
