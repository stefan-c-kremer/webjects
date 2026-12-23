(() => {
  const dialog = $("#course-start"), form = $("#course-setup");
  const links = $("#course-links"), error = $("#course-error");
  async function open(options) {
    error.textContent = "";
    form.inert = true;
    try {
      const response = await fetch("/open-course", {method:"POST", headers:{
        Authorization:"Bearer " + token, "Content-Type":"application/json"},
        body:JSON.stringify(options)});
      if (!response.ok) throw Error(await response.text() || "Check your session or update the runtime.");
      const result = await response.json();
      form.hidden = !result.setup;
      links.replaceChildren();
      for (const [name, url] of Object.entries(result.links || {})) {
        const label = {"sample-instructor":"Instructor","sample-ta":"TA","sample-student":"Student","other-student":"Second student"}[name];
        const link = add(links,"a",label + " ↗");
        link.href = url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
      }
    } catch (e) { error.textContent = e.message; }
    finally { form.inert = false; }
  }
  $("#course-open").onclick = hosted ? () => location.assign("/") : () => { dialog.showModal(); open({}); };
  form.onsubmit = event => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    open({...data,initialize:true});
  };
  $("#course-close").onclick = () => dialog.close();
  dialog.onclose = () => form.reset();
})();
