"use strict";
(async () => {
  const storage = sessionStorage;
  const session = "webjects.launch"; // Existing image browser reads this key.
  const link = "webjects.private";
  const post = (route, key, value = null) => fetch(route, {
    method: "POST", headers: {"Content-Type":"application/json",
      Authorization: "Bearer " + storage.getItem(key)}, body: JSON.stringify(value)
  });
  if (location.pathname === "/desktop") {
    const lock = document.createElement("button");
    lock.id = "owner-lock";
    lock.textContent = "Lock";
    (document.querySelector("header .top") || document.body).append(lock);
    const leave = () => {
      storage.removeItem(session);
      location.replace("/");
    };
    let timer;
    const reset = () => {
      clearTimeout(timer);
      timer = setTimeout(leave, 900000);
    };
    reset();
    const dialog = document.querySelector("#accounts");
    if (dialog) {
      const open = document.createElement("button");
      open.textContent = "Users";
      open.id = "owner-users";
      lock.before(open);
      const list = dialog.querySelector("ul");
      const form = dialog.querySelector("form");
      const error = dialog.querySelector("[role=alert]");
      dialog.querySelector("#accounts-close").onclick = () => dialog.close();
      dialog.onclose = () => { form.reset(); list.replaceChildren(); };
      async function refresh(payload) {
        error.textContent = "";
        try {
          const response = await post("/accounts", session, payload);
          if (!response.ok) {
            error.textContent = await response.text() || "Account management unavailable.";
            return;
          }
          const users = await response.json();
          reset();
          form.reset();
          list.replaceChildren();
          for (const user of users) {
            const li = document.createElement("li");
            li.textContent = user.username + " · " + user.groups.join(", ") +
              (user.principal ? " · Principal owner" : "") + (user.enabled ? "" : " · Disabled");
            if (!user.principal && !user.current) {
              const toggle = document.createElement("button");
              toggle.textContent = user.enabled ? "Disable" : "Enable";
              toggle.onclick = () => refresh({action:user.enabled ? "disable" : "enable", username:user.username});
              li.append(toggle);
            }
            list.append(li);
          }
        } catch {
          error.textContent = "Could not reach Webjects.";
        }
      }
      open.onclick = () => { dialog.showModal(); refresh(); };
      form.onsubmit = async event => {
        event.preventDefault();
        const {username, group, password, confirmation} = form.elements;
        if (password.value !== confirmation.value) {
          error.textContent = "Passwords do not match.";
          return;
        }
        if (group.value === "owners" && !confirm("Grant full Python access on this Mac?")) return;
        await refresh({action:"create", username:username.value, group:group.value, password:password.value});
      };
    }
    const exporter = document.querySelector("#image-export");
    if (exporter) {
      const open = document.createElement("button");
      open.id = "owner-export";
      open.textContent = "Export";
      lock.before(open);
      const form = exporter.querySelector("form");
      const {imageName, mode, temporary, repeat, clearApplication} = form.elements;
      const fields = exporter.querySelector("#transfer-fields");
      const error = exporter.querySelector("[role=alert]");
      const submit = exporter.querySelector("[type=submit]");
      const update = () => {
        fields.hidden = fields.disabled = mode.value !== "private";
        error.textContent = "";
        if (fields.disabled) temporary.value = repeat.value = "";
      };
      form.onchange = update;
      open.onclick = () => { update(); exporter.showModal(); };
      exporter.querySelector("[type=button]").onclick = () => exporter.close();
      exporter.onclose = () => { form.reset(); update(); };
      form.onsubmit = async event => {
        event.preventDefault();
        const options = {name:imageName.value, mode:mode.value, clearApplication:clearApplication.checked};
        if (mode.value === "private") {
          if (temporary.value !== repeat.value) {
            error.textContent = "Temporary passwords do not match.";
            return;
          }
          options.temporary = temporary.value;
        }
        submit.disabled = true;
        error.textContent = "";
        try {
          const response = await post("/export", session, options);
          if (!response.ok) {
            error.textContent = await response.text() || "Export failed. Check your session.";
            return;
          }
          const a = document.createElement("a");
          a.href = URL.createObjectURL(await response.blob());
          a.download = options.name + "-" + options.mode + ".zip";
          document.body.append(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(a.href), 60000);
          reset();
          exporter.close();
        } catch {
          error.textContent = "Could not download this image.";
        } finally {
          submit.disabled = false;
        }
      };
    }
    const status = document.querySelector("#status");
    const error = document.querySelector("#error");
    if (status) new MutationObserver(() => {
      if (status.textContent === "Local") reset();
    }).observe(status, {childList:true});
    if (error) new MutationObserver(() => {
      if (error.textContent.startsWith("Request failed (403)")) leave();
    }).observe(error, {childList:true});
    lock.onclick = async () => {
      if (!confirm("Lock the desktop? Unsubmitted edits will be lost.")) return;
      try { await post("/logout", session); } finally { leave(); }
    };
    return;
  }
  const error = document.querySelector("[role=alert]");
  if (location.pathname === "/") {
    if (location.hash) {
      storage.setItem(link, location.hash.slice(1));
      history.replaceState(null, "", "/");
    }
    if (!storage.getItem(link)) return;
    try {
      const status = await post("/status", link);
      if (status.ok) {
        const route = await status.text();
        if (["setup", "login", "activate"].includes(route)) location.replace("/" + route);
      }
    } catch {
      error.textContent = "Could not reach Webjects.";
    }
    return;
  }
  const form = document.querySelector("form");
  const {username, password, confirmation} = form.elements;
  const submit = form.querySelector("button");
  form.onsubmit = async event => {
    event.preventDefault();
    if (confirmation && password.value !== confirmation.value) {
      error.textContent = "Passwords do not match.";
      return;
    }
    submit.disabled = true;
    try {
      const result = await post(location.pathname, link, {
        username: username.value.trim(), password: password.value, temporary: form.elements.temporary?.value
      });
      const message = await result.text();
      if (!result.ok) {
        error.textContent = message || "Reopen the private launch link.";
        return;
      }
      storage.setItem(session, message);
      location.replace("/desktop");
    } catch {
      error.textContent = "Could not reach Webjects.";
    } finally {
      submit.disabled = false;
    }
  };
})();
