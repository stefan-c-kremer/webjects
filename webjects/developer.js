"use strict";
window.hostedDesktop = (() => {
  let actor, timer;
  const events = typeof BroadcastChannel === "function" ? new BroadcastChannel("course.access") : null;
  function exit() {
    document.body.replaceChildren();
    location.replace("/");
  }
  async function call(action, fields={}, signal) {
    const response = await fetch("/course",{
      method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({action,actor,...fields}),redirect:"error",signal
    });
    if (response.status===401 || response.status===403) {
      exit();
      throw Error("Developer access ended.");
    }
    const result = await response.json();
    if (!response.ok) throw Error(result.error || "Unable to open this object.");
    if (result.clock) {
      clearTimeout(timer);
      timer=setTimeout(exit,result.clock.remaining*1000);
    }
    return result;
  }
  async function check() {
    const identity=await call("developerStatus");
    actor=identity.actor;
    const admin=document.querySelector("#server-open");
    if (admin) {
      admin.hidden=!identity.administrator;
      if (admin.hidden) document.querySelector("#server-panel")?.close();
    }
    document.querySelector(".image").textContent=actor+" · Private workspace";
  }
  const ready=check();
  if (events) events.onmessage=e=>{
    if (e.data==="logout") exit();
    if (e.data==="check") check().catch(exit);
  };
  window.addEventListener("pageshow",e=>{ if (e.persisted) location.reload(); });
  document.addEventListener("visibilitychange",()=>{ if (!document.hidden) check().catch(exit); });
  setInterval(()=>check().catch(exit),60000);
  const logout=document.createElement("button");
  logout.textContent="Sign out";
  logout.onclick=async()=>{
    await call("logout");
    events?.postMessage("logout");
    exit();
  };
  document.querySelector(".top").append(logout);
  return {
    live:false,
    async administer(operation) {
      await ready;
      return (await call("serverAdmin",{operation})).panel;
    },
    content: async (component,fields) => { await ready; return call(fields ? "contentPublish" : "contentReview",{component,...fields}); },
    async event(url, options) {
      await ready;
      const result=await call("develop",{message:JSON.parse(options.body)},options.signal);
      return {ok:true,json:async()=>result};
    },
    async inspect(path) {
      await ready;
      return (await call("live",{path})).view;
    }
  };
})();
