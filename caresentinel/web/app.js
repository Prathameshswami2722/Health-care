"use strict";
const root = document.getElementById("root");
const toast = document.getElementById("toast");
const staff = new Set(["admin", "doctor", "nurse", "coordinator"]);
const clinicians = new Set(["doctor", "nurse", "coordinator"]);
const registryRoles = new Set([...staff, "patient", "caregiver"]);
const modelRoles = new Set(["admin", "doctor", "researcher"]);
const labels = {oncology:"Oncology",heart_failure:"Heart failure",type2_diabetes:"Type 2 diabetes"};
const names = {overview:"Command Centre",patients:"Patient Registry",queue:"Clinical Priority Queue",tasks:"Care Coordination",
  appointments:"Appointments",documents:"Clinical Documents",assistant:"Clinical Assistant",analytics:"Population Analytics",
  impact:"Impact Analytics",models:"AI Model Laboratory",simulation:"Simulation Centre",integrations:"Data Integrations",audit:"Audit Logs",
  settings:"Settings",inbox:"Notifications",portal:"My care",health:"Measurements"};
const icons = {overview:"▦",patients:"⊞",queue:"◈",tasks:"☷",appointments:"▣",documents:"▤",assistant:"⌕",
  analytics:"▥",impact:"◫",models:"◇",simulation:"▷",integrations:"⇄",audit:"≡",settings:"⚙",inbox:"◉"};
const state = {user:null,page:"",id:"",tab:"",menu:[],socket:null,live:false,filters:{},offset:0,generation:0,language:"en",refresh:0};
let toastTimer;

function el(tag, attrs={}, children=[]) {
  const node = document.createElement(tag);
  for (const [key,value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "text") node.textContent = value;
    else if (key.startsWith("on") && typeof value === "function") node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of (Array.isArray(children) ? children : [children])) {
    if (child !== null && child !== undefined) node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

const p = (text, className) => el("p", {text, class:className});
const h = (level, text) => el("h"+level, {text});
const caption = text => el("small", {text});
const button = (text, handler, primary=false) => el("button", {type:"button",class:"btn"+(primary?" primary":""),text,onclick:handler});
const link = (text, target) => el("a", {class:"btn",href:target,text});
const tag = (text, warning=false) => el("span",{class:"tag"+(warning?" warning":""),text:human(text)});
const actionRow = (...nodes) => el("div",{class:"actions"},nodes);
const empty = message => p(message, "empty");
const human = value => String(value ?? "Unknown").replaceAll("_"," ").replace(/^\w/, char => char.toUpperCase());
const local = value => value ? new Date(value).toLocaleString([], {dateStyle:"medium",timeStyle:"short"}) : "Unknown";
const number = value => value == null ? "—" : new Intl.NumberFormat(undefined,{maximumFractionDigits:1}).format(value);
const percent = value => value == null ? "—" : new Intl.NumberFormat(undefined,{style:"percent",maximumFractionDigits:1}).format(value);

async function api(path, method="GET", body) {
  const result = await fetch("/api/v1"+path, {method,headers:body === undefined ? {} : {"Content-Type":"application/json"},
    body:body === undefined ? undefined : JSON.stringify(body)});
  const value = await result.json();
  if (!result.ok) {
    if (result.status === 401 && state.user) resetSession();
    throw new Error(value.error || "The request did not complete");
  }
  return value;
}

function say(text) {
  toast.textContent = text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.textContent=""; },3500);
}

function card(title, subtitle, ...children) {
  return el("section",{class:"card"},[
    title ? el("header",{class:"card-head"},el("div",{},[h(2,title),subtitle?p(subtitle):null])) : null,
    ...children,
  ]);
}

function heading(title, subtitle, ...actions) {
  return el("header",{class:"heading"},[el("div",{},[h(1,title),subtitle?p(subtitle):null]),actions.length?actionRow(...actions):null]);
}

function table(head, records, mapping, message="No records to display.") {
  if (!records.length) return empty(message);
  return el("div",{class:"table-wrap"},el("table",{},[
    el("thead",{},el("tr",{},head.map(text=>el("th",{scope:"col",text})))),
    el("tbody",{},records.map(item => el("tr",{},mapping(item).map(child=>el("td",{},child))))),
  ]));
}

function selectOptions(options, selected) {
  return (Array.isArray(options) ? options.map(x=>[x,human(x)]) : Object.entries(options))
    .map(([value,text])=>el("option",{value,text,selected:value===selected}));
}

function field(name,text,type="text",attrs={}) {
  const {options,...properties}=attrs;
  let control;
  if (type==="select") control=el("select",{name,...properties},selectOptions(options,properties.value));
  else if (type==="textarea") control=el("textarea",{name,...properties},properties.value ?? "");
  else control=el("input",{name,type,...properties});
  return el("label",{class:"field"},[text,control]);
}

function form(fields, submitLabel, handler) {
  const error = p("", "form-error");
  error.setAttribute("role","alert");
  const submit = el("button",{type:"submit",class:"btn primary",text:submitLabel});
  const node = el("form",{class:"stack"},[...fields,error,actionRow(submit)]);
  node.addEventListener("submit", async event => {
    event.preventDefault();
    if (submit.disabled) return;
    submit.disabled = true;
    error.textContent="";
    try { await handler(Object.fromEntries(new FormData(node)),node); }
    catch (exception) { error.textContent=exception.message; }
    finally { submit.disabled=false; }
  });
  return node;
}

function dialog(title,fields,submit,handler) {
  const node=el("dialog",{"aria-label":title},[el("header",{class:"card-head"},[h(2,title),button("Close",()=>node.close())]),
    form(fields,submit,async (values,formNode)=>{await handler(values,formNode);node.close();await render();})]);
  node.addEventListener("close",()=>node.remove());
  document.body.append(node);
  node.showModal();
}

function chart(items, series, axis, options={}) {
  if (!items.length) return empty(options.empty || "No observations in this period.");
  const canvas = el("canvas",{class:"chart",role:"img","aria-label":options.description || "Trend chart"});
  const colors = ["#258b7c","#ca815c","#7196bc"];
  const observer = new ResizeObserver(() => {
    if (!canvas.isConnected) return observer.disconnect();
    const width=canvas.clientWidth, height=canvas.clientHeight, scale=window.devicePixelRatio || 1;
    if (width<50) return;
    canvas.width=width*scale; canvas.height=height*scale;
    const ctx=canvas.getContext("2d"); ctx.scale(scale,scale);
    const styles=getComputedStyle(canvas), left=48,right=13,top=16,bottom=29;
    const values=items.flatMap(i=>series.map(s=>Number(i[s.key])));
    const low=options.zero?0:Math.min(...values);
    const high=Math.max(...values,low+1);
    const x=i=>left+(items.length===1?(width-left-right)/2:i*(width-left-right)/(items.length-1));
    const y=value=>height-bottom-(value-low)*(height-top-bottom)/(high-low);
    ctx.font="11px system-ui"; ctx.fillStyle=styles.getPropertyValue("--muted"); ctx.strokeStyle=styles.getPropertyValue("--line");
    for(let i=0;i<=4;i++) {
      const value=low+(high-low)*i/4, line=y(value);
      ctx.beginPath();ctx.moveTo(left,line);ctx.lineTo(width-right,line);ctx.stroke();ctx.fillText(number(value),2,line+3);
    }
    const ticks=[...new Set([0,Math.floor((items.length-1)/2),items.length-1])];
    for(const index of ticks) {
      const label=axis(items[index]);
      ctx.fillText(label,Math.max(left,Math.min(width-ctx.measureText(label).width-4,x(index)-18)),height-9);
    }
    series.forEach((s,index)=>{
      ctx.strokeStyle=colors[index%colors.length]; ctx.fillStyle=ctx.strokeStyle; ctx.lineWidth=2;
      ctx.beginPath();
      items.forEach((item,i)=>{if(i)ctx.lineTo(x(i),y(item[s.key]));else ctx.moveTo(x(i),y(item[s.key]));});
      ctx.stroke();
      items.forEach((item,i)=>{ctx.beginPath();ctx.arc(x(i),y(item[s.key]),3,0,Math.PI*2);ctx.fill();});
    });
  });
  observer.observe(canvas);
  return el("div",{},[canvas,caption(series.map(x=>x.label).join(" · ")),
    el("details",{class:"fine"},[el("summary",{text:"Chart data"}),table(["Period",...series.map(x=>x.label)],items,i=>[axis(i),...series.map(x=>number(i[x.key]))])])]);
}

function brand() {
  return el("div",{class:"brand"},[el("span",{class:"logo","aria-hidden":"true",text:"✚"}),
    el("div",{},[el("strong",{text:"CareSentinel AI"}),caption("Clinical operations")])]);
}

function menuGroups(role) {
  if (!staff.has(role)) {
    if (role==="researcher") return [["Research",["models","settings"]]];
    return [["My care",["portal","health","appointments","documents","inbox","settings"]]];
  }
  return [
    ["Operations",["overview","patients","queue","tasks","appointments","inbox"]],
    ["Intelligence",["analytics","impact",...(modelRoles.has(role)?["models"]:[])]],
    ["Clinical tools",["documents",...(clinicians.has(role)?["assistant"]:[]),"integrations"]],
    ["Administration",[...(role==="admin"?["simulation","audit"]:[]),"settings"]],
  ];
}

function loginView() {
  const demoButton = button("Explore interactive demo", async () => {
    demoButton.disabled = true;
    demoButton.textContent = "Preparing your demo…";
    try {
      await api("/auth/demo", "POST");
      state.user = await api("/auth/me");location.hash="";route();connect();
    } catch (error) {
      say(error.message);
      demoButton.disabled = false;
      demoButton.textContent = "Explore interactive demo";
    }
  }, true);
  const demo = el("div", {class:"actions"}, [demoButton, p("Start a private synthetic workspace without an account or password.","muted")]);
  demo.style.display = "none";
  api("/auth/demo").then(config => { demo.style.display = config.enabled ? "" : "none"; }).catch(() => {});
  root.replaceChildren(el("main",{class:"auth",id:"content"},[
    el("section",{class:"auth-about"},[brand(),el("div",{},[h(1,"Continuous care between visits"),
      p("Predict. Monitor. Intervene. Evaluate.")]),caption("Research platform for synthetic patient workflows")]),
    el("section",{class:"auth-panel"},card(null,null,h(1,"Sign in"),
      demo,
      p("Use your hospital account to open your workspace.","muted"),
      form([field("username","Username","text",{required:true,autocomplete:"username"}),
        field("password","Password","password",{required:true,autocomplete:"current-password"})],"Sign in",async values=>{
        await api("/auth/login","POST",values);
        state.user=await api("/auth/me");location.hash="";route();connect();
      }))),
  ]));
}

function resetSession() {
  state.user=null;
  state.socket?.close();
  state.socket=null;
  state.live=false;
  state.language="en";
  state.filters={};
  state.offset=0;
  state.generation++;
  loginView();
}

function connect() {
  if (!state.user || state.socket) return;
  const protocol=location.protocol === "https:" ? "wss:" : "ws:";
  const socket=new WebSocket(protocol+"//"+location.host+"/api/v1/live");
  state.socket=socket;
  socket.onmessage=event=>{
    if (socket!==state.socket) return;
    const message=JSON.parse(event.data);
    if(message.type==="ready"){state.live=true;updateLive();}
    if(message.type==="refresh" && (["overview","queue","health","analytics","impact"].includes(state.page)||(state.page==="patients"&&state.tab==="trends"))
      && !document.querySelector("dialog[open]") && !document.activeElement?.matches("input,select,textarea")) render(false);
  };
  socket.onclose=()=>{
    if (socket!==state.socket) return;
    state.socket=null;state.live=false;updateLive();
    if(state.user) setTimeout(connect,2500);
  };
}

function updateLive(){
  const indicator=document.getElementById("live");
  if(indicator){indicator.classList.toggle("connected",state.live);indicator.textContent=state.live?"Live sync":"Reconnecting";}
}

function go(page,id="",tab="") {
  const hash=[page,id,tab].filter(Boolean).map(encodeURIComponent).join("/");
  if(location.hash==="#"+hash) render();
  else location.hash=hash;
}

const navButton=(page,className="nav-btn")=>el("button",{class:className,type:"button","aria-current":state.page===page?"page":null,
  onclick:()=>go(page)},[className==="nav-btn"?el("span",{class:"nav-icon","aria-hidden":"true",text:icons[page]||"·"}):null,names[page]]);

function route() {
  if (!state.user) return loginView();
  const groups=menuGroups(state.user.role);
  state.menu=groups.flatMap(item=>item[1]);
  let chunks=[];
  try {chunks=location.hash.slice(1).split("/").map(decodeURIComponent);} catch (_) { chunks=[]; }
  const [requested,id="",tab=""]=chunks;
  const page=state.menu.includes(requested)?requested:state.menu[0];
  if(page!==state.page){state.offset=0;state.filters={};}
  Object.assign(state,{page,id,tab});
  const isPortal=["patient","caregiver"].includes(state.user.role);
  const nav=el("aside",{class:"sidebar"},[
    brand(),...groups.map(([title,pages])=>el("nav",{class:"nav-group","aria-label":title},[el("span",{class:"nav-label",text:title}),...pages.map(page=>navButton(page))])),
    el("div",{class:"sidebar-foot"},[el("strong",{text:state.user.hospital}),human(state.user.role)]),
  ]);
  const top=el("header",{class:"topbar"},[
    isPortal?brand():el("div",{class:"crumb",text:state.user.hospital+" / "+names[page]}),
    !isPortal?el("select",{class:"mobile-nav","aria-label":"Move to section",onchange:event=>go(event.target.value)},
      selectOptions(Object.fromEntries(state.menu.map(x=>[x,names[x]])),page)):null,
    actionRow(el("span",{id:"live",class:"live"}),button("Theme",toggleTheme),
      button("Sign out",async()=>{try{await api("/auth/logout","POST");resetSession();}catch(error){say(error.message);}})),
  ]);
  const main=el("main",{class:"workspace"+(isPortal?" portal":""),id:"content",tabindex:"-1"});
  const shell=el("div",{class:"main-shell"},[top,isPortal?el("nav",{class:"patient-nav","aria-label":"My care navigation"},state.menu.map(x=>navButton(x,"btn"))):null,main]);
  root.replaceChildren(isPortal?shell:el("div",{class:"app-shell"},[nav,shell]));
  updateLive();
  render();
}

function toggleTheme() {
  const theme=document.documentElement.dataset.theme==="dark"?"light":"dark";
  document.documentElement.dataset.theme=theme;localStorage.setItem("caresentinel-theme",theme);
  window.dispatchEvent(new Event("resize"));
  render(false);
}

function filterQuery(extra={}) {
  return "?"+new URLSearchParams({...state.filters,...extra});
}

function filterForm(options) {
  const lay=el("form",{class:"filters","aria-label":"Cohort filters"});
  const config={search:["Patient name or ID","search"],department:["Department","text"],condition:["Condition","select",{options:{"":"All conditions",...labels}}],
    clinician:["Clinician ID","text"],monitoring:["Monitoring","select",{options:{"":"All plans",active:"Active",inactive:"Inactive"}}],
    order:["Sort by","select",{options:{name:"Patient name",newest:"Newest first"}}],from:["From date","date"],to:["Through date","date"]};
  options.forEach(key=>{
    const [text,type,extra]=config[key];
    lay.append(field(key,text,type,{...extra,value:state.filters[key]?.slice(0,key==="from"||key==="to"?10:undefined)}));
  });
  lay.append(el("button",{class:"btn primary",type:"submit",text:"Apply filters"}),button("Clear",()=>{state.filters={};state.offset=0;render();}));
  lay.onsubmit=event=>{
    event.preventDefault();
    state.filters=Object.fromEntries([...new FormData(lay)].filter(([,value])=>value).map(([key,value])=>[
      key,key==="to"?new Date(Date.parse(value)+86400000).toISOString():key==="from"?value+"T00:00:00Z":value,
    ]));
    state.offset=0;render();
  };
  return lay;
}

function metric(title,value,detail) {
  return el("section",{class:"card metric"},[p(title),el("strong",{text:number(value)}),el("span",{text:detail})]);
}

function openRecord(id,tab="summary") {go("patients",id,tab);}
const patientButton=(name,id)=>el("button",{class:"table-link",type:"button",text:name,onclick:()=>openRecord(id)});
const metricsGrid=(...items)=>el("div",{class:"grid metrics"},items);
const split=(...items)=>el("div",{class:"grid split"},items);

async function dashboard() {
  const [data,queue]=await Promise.all([api("/analytics/overview"+filterQuery()),api("/alerts"+filterQuery({limit:6}))]);
  const total=data.registered || 1;
  return [heading("Command Centre","Monitor patient activity and prioritise clinical review.",
    button("Patient registry",()=>go("patients")),button("Open review queue",()=>go("queue"),true)),
    filterForm(["department","condition","clinician","monitoring","from","to"]),
    metricsGrid(metric("Registered patients",data.registered,"Patients in this cohort"),metric("Active monitoring",data.monitored,"At least one active plan"),
      metric("Awaiting review",data.awaiting_review,number(data.priority_alerts)+" priority alerts"),metric("Completed check-ins",data.completed,number(data.missed)+" missed submissions")),
    split(card("Monitoring activity","Scheduled check-ins by day",
      chart(data.monitoring_trend,[{key:"completed",label:"Completed"},{key:"missed",label:"Missed"}],x=>x.day.slice(5),{zero:true})),
    card("Department coverage","Registered patient distribution",
      data.department_distribution.length?el("div",{class:"rail"},data.department_distribution.map(x=>
        el("div",{class:"rail-item"},[el("div",{class:"line"},[x.department,el("strong",{text:number(x.count)})]),
          el("progress",{value:x.count,max:total,"aria-label":x.department})]))):empty("Register patients to see departmental coverage."),
      actionRow(button("Population analytics",()=>go("analytics"))))),
    card("Clinical review queue","Open alerts for the selected cohort",queueTable(queue)),
  ];
}

function queueTable(items) {
  return table(["Patient","Reason for review","Priority","State",""],items,item=>[
    patientButton(item.patient_name,item.patient_id),item.explanation,tag(item.priority>=2?"Priority":"Review",item.priority>=2),
    tag(item.state),button("Review",()=>go("queue",item.id)),
  ],"No open alerts in this cohort.");
}

async function registry() {
  if (state.id) return record();
  const query=filterQuery({limit:25,offset:state.offset});
  const data=await api("/patients"+query);
  const register=()=>{
    dialog("Register patient",[field("name","Patient name","text",{required:true}),field("department","Department","text",{required:true}),
      field("birth_date","Date of birth","date")],"Register patient",async values=>{
      if(!values.birth_date) delete values.birth_date;
      const item=await api("/patients","POST",values);say("Patient registered");openRecord(item.id);
    });
  };
  return [heading("Patient Registry","Search assigned longitudinal health records.",
    ["admin","doctor"].includes(state.user.role)?button("Register patient",register,true):null),
    filterForm(["search","department","condition","clinician","monitoring","order"]),
    card("Patient directory",number(data.total)+" records",
      table(["Patient","Department","Date of birth","Registered","Record ID"],data.items,item=>[
        patientButton(item.name,item.id),item.department,item.birth_date||"Unknown",local(item.created),caption(item.id)]),
      actionRow(state.offset>0?button("Previous",()=>{state.offset-=25;render();}):null,
        state.offset+25<data.total?button("Next",()=>{state.offset+=25;render();}):null))];
}

async function record() {
  const id=state.id, data=await api("/patients/"+id), tab=state.tab||"summary", doctor=state.user.role==="doctor";
  const tabs={summary:"Overview",timeline:"Medical timeline",monitoring:"Monitoring plans",trends:"Observation trends",care:"Care team"};
  const content=[heading(data.name,data.department+" · "+data.id,button("Back to registry",()=>go("patients"))),
    el("nav",{class:"tablist","aria-label":"Patient record"},Object.entries(tabs).map(([key,title])=>
      el("button",{type:"button",class:"btn"+(key===tab?" active":""),"aria-current":key===tab?"page":null,text:title,onclick:()=>openRecord(id,key)})))];
  if(tab==="summary"){
    const actions=doctor?button("Record diagnosis",()=>dialog("Record diagnosis",[
      field("condition","Monitoring condition","select",{options:labels}),field("label","Recorded diagnosis","text",{required:true}),
    ],"Save diagnosis",async values=>{await api("/patients/"+id+"/diagnoses","POST",values);say("Diagnosis recorded");}),true):null;
    content.push(card("Patient details",null,p("Date of birth · "+(data.birth_date||"Unknown")),p("Record source · "+(data.synthetic?"Synthetic demonstration":"Hospital entry")),actionRow(actions)),
      card("Diagnoses",null,table(["Diagnosis","Condition","Recorded"],data.diagnoses,d=>[d.label,labels[d.condition]||d.condition,local(d.created)])));
  } else if(tab==="timeline") {
    const [entries,discharges]=await Promise.all([api("/patients/"+id+"/timeline?limit=100"),api("/patients/"+id+"/discharges")]);
    const kinds=doctor?["history","encounter","admission","discharge","medication","allergy","lab","procedure","treatment","clinical_note","outcome","care_instruction","communication"]:
      ["history","encounter","lab","procedure","treatment","clinical_note","outcome","communication"];
    content.push(card("Discharge and follow-up",null,
      actionRow(doctor?button("Record discharge",()=>dischargeDialog(id),true):null),
      table(["Recorded","Medication reconciliation","Education","Investigations","Caregiver involvement"],discharges,
        x=>[local(x.created),tag(x.checklist.medication_reconciliation),tag(x.checklist.patient_education),
          tag(x.checklist.investigations),tag(x.checklist.caregiver_involvement)])),
      card("Longitudinal events","Recorded history, observations, check-ins, appointments and alerts",
      actionRow(clinicians.has(state.user.role)?button("Record event",()=>dialog("Add medical timeline event",[
        field("kind","Record type","select",{options:kinds}),field("title","Title","text",{required:true}),
        field("detail","Recorded details","textarea",{required:true}),
      ],"Save event",async values=>{await api("/patients/"+id+"/records","POST",values);say("Medical event recorded");}),true):null),
      table(["Date","Event","Details","Source"],entries,x=>[local(x.effective),[el("strong",{text:x.title}),p(human(x.kind),"fine")],x.detail,x.source?" "+human(x.source):"Unknown"])));
  } else if(tab==="monitoring") {
    const [plans,checks]=await Promise.all([api("/patients/"+id+"/monitoring-plans"),api("/patients/"+id+"/check-ins?limit=100")]);
    content.push(card("Monitoring plans","Approved schedules and questionnaire versions",
      actionRow(doctor&&data.diagnoses.length?button("Approve monitoring plan",()=>planDialog(data),true):null),
      table(["Condition","Frequency","Next due","Status",""],plans,x=>[
        labels[x.questionnaire.condition],x.interval_hours+" h",local(x.next_due),tag(x.status),
        doctor&&x.status!=="completed"?button("Change status",()=>dialog("Change monitoring status",
          [field("status","Status","select",{options:["active","suspended","completed"],value:x.status})],"Save status",
          async values=>{await api("/monitoring-plans/"+x.id,"PATCH",values);say("Monitoring status updated");})):null])),
      card("Scheduled submissions","Latest 100 entries",table(["Scheduled","Condition","Status","Assessment"],checks,
        x=>[local(x.due),labels[x.questionnaire.condition],tag(x.status==="pending"&&new Date(x.due)<new Date()?"Due":x.status,x.status==="missed"),
          x.evaluation?.explanation||"—"])));
  } else if(tab==="trends"){
    content.push(...await trends(id));
  } else if(tab==="care"){
    content.push(card("Assigned care team",null,table(["Account","Role"],data.care_team,x=>[x.username,human(x.role)]),
      actionRow(["doctor","admin"].includes(state.user.role)?button("Manage access",()=>accessDialog(id),true):null)));
  }
  return content;
}

function dischargeDialog(id) {
  const statuses={recorded:"Recorded",pending:"Pending",not_applicable:"Not applicable"};
  dialog("Record clinician-confirmed discharge",[
    field("summary","Discharge summary","textarea",{required:true}),
    field("medication_reconciliation","Medication reconciliation","select",{options:statuses}),
    field("patient_education","Patient education","select",{options:statuses}),
    field("investigations","Investigations","select",{options:statuses}),
    field("pending_investigations","Pending investigations","textarea"),
    field("caregiver_involvement","Caregiver involvement","select",{options:statuses}),
    field("monitoring_requirements","Monitoring requirements","textarea"),
    field("communication_preferences","Communication preferences","textarea"),
    field("approved_instructions","Approved patient-facing instructions","textarea"),
    field("appointment","Optional follow-up appointment","datetime-local"),
  ],"Record discharge",async values=>{
    const payload=Object.fromEntries(Object.entries(values).filter(([key,value])=>key!=="appointment"&&value));
    if(values.appointment)payload.follow_up={title:"Discharge follow-up",scheduled:new Date(values.appointment).toISOString()};
    await api("/patients/"+id+"/discharges","POST",payload);say("Discharge recorded");
  });
}

function planDialog(patient) {
  dialog("Approve monitoring plan",[
    field("diagnosis_id","Diagnosis","select",{options:Object.fromEntries(patient.diagnoses.map(x=>[x.id,x.label]))}),
    field("interval_hours","Hours between check-ins","number",{required:true,min:1,max:2160,value:24}),
    field("grace_hours","Hours allowed to submit","number",{required:true,min:1,value:12}),
    field("mode","Review policy","select",{options:patient.synthetic?{patient_request:"Patient-requested review",synthetic:"Synthetic combined symptoms"}:{patient_request:"Patient-requested review"}}),
    field("extra_question","Additional patient-specific question"),
    field("end","Optional end date and time","datetime-local"),
  ],"Approve and schedule",async values=>{
    const payload={...values,patient_id:patient.id,interval_hours:Number(values.interval_hours),grace_hours:Number(values.grace_hours)};
    if(values.end)payload.end=new Date(values.end).toISOString();else delete payload.end;
    if(!values.extra_question)delete payload.extra_question;
    await api("/monitoring-plans","POST",payload);say("Monitoring plan approved");
  });
}

async function accessDialog(id) {
  try {
    const users=await api("/users");
    if(!users.length)return say("No eligible accounts are available.");
    dialog("Patient access",[
      field("user_id","Account","select",{options:Object.fromEntries(users.filter(u=>!["admin","researcher"].includes(u.role)).map(u=>[u.id,u.username+" · "+human(u.role)]))}),
      field("operation","Action","select",{options:{grant:"Grant access",revoke:"Revoke access"}})],
      "Save access",async values=>{await api("/patients/"+id+"/access","POST",values);say("Access updated");});
  } catch (error){say(error.message);}
}

async function trends(id) {
  const observations=await api("/patients/"+id+"/observations?limit=100");
  const metrics=[...new Set(observations.map(x=>x.metric))];
  return [actionRow(button("Add measurement",()=>recordMeasurement(id),true)),
    ...(metrics.length?metrics.map(key=>{
      const values=observations.filter(x=>x.metric===key).reverse();
      return card(human(key),values[0].unit+" · Latest recorded values",chart(values,[{key:"value",label:human(key)}],x=>x.effective.slice(5,10)),
        table(["Measured","Reading","Source"],values.slice(-5).reverse(),x=>[local(x.effective),number(x.value)+" "+x.unit,human(x.source)]));
    }):[card("No measurements",null,empty("Measurements will appear after a check-in or manual entry."))])];
}

function recordMeasurement(id){
  dialog("Record measurement",[field("metric","Measurement","select",{options:{weight:"Weight",glucose:"Blood glucose",temperature:"Temperature",heart_rate:"Heart rate",spo2:"Oxygen saturation",systolic:"Systolic pressure",diastolic:"Diastolic pressure",respiratory_rate:"Respiratory rate"}}),
    field("value","Reading","number",{required:true,step:"any"}),field("unit","Unit","select",{options:{"kg":"kg","lb":"lb","Cel":"°C","[degF]":"°F","mg/dL":"mg/dL","mmol/L":"mmol/L","/min":"per minute","%":"%","mm[Hg]":"mmHg"}}),
    field("effective","Measurement date and time","datetime-local")],"Save measurement",async values=>{
      const payload={...values,value:Number(values.value),event_key:crypto.randomUUID()};
      if(values.effective)payload.effective=new Date(values.effective).toISOString();else delete payload.effective;
      await api("/patients/"+id+"/observations","POST",payload);say("Measurement recorded");
    });
}

async function queuePage(){
  if(!state.id){
    const items=await api("/alerts"+filterQuery({limit:50,offset:state.offset,state:state.tab||"open"}));
    return [heading("Clinical Priority Queue","Review and document clinical follow-up.",
      button(state.tab==="all"?"Show open alerts":"Include resolved alerts",()=>go("queue",state.tab==="all"?"":"list",state.tab==="all"?"":"all"))),
      filterForm(["search","department","condition","monitoring"]),
      card("Review queue",null,queueTable(items),actionRow(state.offset>0?button("Previous",()=>{state.offset-=50;render();}):null,
        items.length===50?button("Next",()=>{state.offset+=50;render();}):null))];
  }
  if(state.id==="list"){
    const items=await api("/alerts"+filterQuery({limit:100,state:"all"}));
    return [heading("Clinical Priority Queue","Showing open and resolved alerts.",button("Show open alerts",()=>go("queue"))),
      filterForm(["search","department","condition"]),card("Alert history",null,queueTable(items))];
  }
  const [item,tasks]=await Promise.all([api("/alerts/"+state.id),api("/clinical-tasks?limit=100")]);
  const patient=await api("/patients/"+item.patient_id);
  const transitions={new:["acknowledge","escalate"],assigned:["acknowledge","escalate"],acknowledged:["review","record_action","escalate"],
    under_review:["record_action","escalate"],action_recorded:["resolve","escalate"],escalated:["acknowledge"],reopened:["acknowledge","escalate"],resolved:["reopen"]};
  const doctor=state.user.role==="doctor";
  const actions=clinicians.has(state.user.role)?(transitions[item.state]||[]).filter(x=>doctor||!["resolve","reopen"].includes(x)):[];
  const options=patient.care_team;
  const perform=(action,fields=[])=>dialog(human(action),[...fields,field("reason","Document the reason and outcome","textarea",{required:true})],
    "Save alert update",async values=>{
      const body={...values,action,revision:item.revision};
      if(body.priority)body.priority=Number(body.priority);
      await api("/alerts/"+item.id+"/transition","POST",body);say("Alert updated");
    });
  const assessment=item.evaluation;
  return [heading(patient.name,human(item.category),button("Back to queue",()=>go("queue")),button("Open patient record",()=>openRecord(patient.id),true)),
    split(card("Review details",local(item.created),tag(item.state),p(item.explanation),
      actionRow(...actions.map(action=>button(human(action),()=>perform(action),action==="acknowledge")),
        doctor?button("Override priority",()=>perform("override",[field("priority","Review priority","select",{options:{"1":"Review","2":"Priority","3":"Clinician escalated"}})])):null,
        doctor&&options.length?button("Reassign",()=>perform("reassign",[field("assignee","Care-team member","select",{options:Object.fromEntries(options.map(x=>[x.id,x.username]))})])):null)),
    card("Evaluation evidence",assessment?("Protocol "+assessment.protocol_version+" · "+human(assessment.policy_mode)):"Schedule event",
      assessment?p(assessment.completeness.answered+" of "+assessment.completeness.shown+" questions answered"):empty("The check-in was missed."),
      ...(assessment?.rules||[]).map(rule=>p(rule.explanation)),
      ...(assessment?.trends||[]).map(t=>p(human(t.metric)+" changed "+number(t.latest_change)+" "+t.unit+" since the previous entry.")),
      assessment?el("details",{},[el("summary",{text:"Supporting responses"}),el("pre",{class:"code",text:JSON.stringify(assessment.supporting_answers,null,2)})]):null)),
    card("Follow-up tasks",null,taskTable(tasks.filter(t=>t.alert_id===item.id)),
      actionRow(clinicians.has(state.user.role)&&item.state!=="resolved"&&options.length?button("Assign follow-up",()=>taskDialog(patient,item.id),true):null)),
    card("Review history",null,table(["Time","Event","Reason"],item.events,x=>[local(x.created),human(x.action),x.reason])),
  ];
}

function taskDialog(patient,alertId) {
  dialog("Assign follow-up task",[field("title","Task title","text",{required:true}),
    field("assignee","Assigned team member","select",{options:Object.fromEntries(patient.care_team.map(x=>[x.id,x.username+" · "+human(x.role)]))})],
    "Assign task",async values=>{
      const payload={...values,patient_id:patient.id};
      if(alertId)payload.alert_id=alertId;
      await api("/clinical-tasks","POST",payload);say("Follow-up task assigned");
    });
}

function taskTable(items){
  return table(["Task","Status","Outcome",""],items,item=>[item.title,tag(item.status,item.status==="unable_to_contact"),item.outcome||"—",
    item.status==="open" && (state.user.id===item.assignee||state.user.role==="doctor")?button("Record outcome",()=>dialog("Record follow-up outcome",[
      field("status","Outcome status","select",{options:{completed:"Completed",unable_to_contact:"Unable to contact"}}),
      field("outcome","Follow-up notes","textarea",{required:true})],"Submit outcome",async values=>{
        await api("/clinical-tasks/"+item.id+"/complete","POST",values);say("Follow-up outcome recorded");
      })):null]);
}

async function tasksPage(){
  const result=await api("/clinical-tasks?limit=50&offset="+state.offset);
  const entry=async()=>{
    try {
      const patients=await api("/patients?limit=100");
      if(!patients.items.length)return say("Register a patient first.");
      dialog("Choose a patient",[field("patient_id","Patient","select",{options:Object.fromEntries(patients.items.map(x=>[x.id,x.name]))})],
        "Continue",async values=>{
          const p=await api("/patients/"+values.patient_id);
          if(!p.care_team.length)throw Error("Assign a care team for this patient first.");
          queueMicrotask(()=>taskDialog(p));
        });
    }catch(error){say(error.message);}
  };
  return [heading("Care Coordination","Track assigned follow-up and patient contact outcomes.",clinicians.has(state.user.role)?button("Assign task",entry,true):null),
    card("Clinical tasks",null,taskTable(result),pagination(result.length,50))];
}

function pagination(count,limit){
  return actionRow(state.offset>0?button("Previous",()=>{state.offset-=limit;render();}):null,
    count===limit?button("Next",()=>{state.offset+=limit;render();}):null);
}

async function appointments(){
  const items=await api("/appointments?limit=50&offset="+state.offset);
  const schedule=async()=>{
    try{
      const patients=await api("/patients?limit=100");
      if(!patients.items.length)return say("Register a patient first.");
      dialog("Schedule appointment",[field("patient_id","Patient","select",{options:Object.fromEntries(patients.items.map(x=>[x.id,x.name]))}),
        field("title","Appointment title","text",{required:true}),field("scheduled","Date and time","datetime-local",{required:true})],
        "Schedule",async values=>{await api("/appointments","POST",{...values,scheduled:new Date(values.scheduled).toISOString()});say("Appointment scheduled");});
    }catch(error){say(error.message);}
  };
  function update(item){
    dialog("Update appointment",[field("status","Status","select",{options:["scheduled","completed","cancelled","missed"]}),
      field("scheduled","Reschedule date and time","datetime-local"),field("notes","Outcome notes","textarea")],"Save appointment",async values=>{
      if(values.scheduled)values.scheduled=new Date(values.scheduled).toISOString();else delete values.scheduled;
      if(!values.notes)delete values.notes;
      await api("/appointments/"+item.id,"PATCH",values);say("Appointment updated");
    });
  }
  return [heading("Appointments","Scheduled care and follow-up visits.",clinicians.has(state.user.role)?button("Schedule visit",schedule,true):null),
    card("Appointment schedule",null,table(["Visit","Patient","Scheduled","Status",""],items,x=>[x.title,x.patient_name,local(x.scheduled),tag(x.status),
      clinicians.has(state.user.role)&&x.status==="scheduled"?button("Update",()=>update(x)):null]),pagination(items.length,50))];
}

async function inbox(){
  const items=await api("/notifications?limit=40&offset="+state.offset);
  return [heading("Notifications","Messages recorded in your CareSentinel inbox."),card("In-app messages",null,
    table(["Time","Message","Status",""],items,item=>[local(item.created),item.message,tag(item.read_at?"Read":"Unread"),
      !item.read_at?button("Mark as read",async()=>{try{await api("/notifications/"+item.id+"/read","POST");render();}catch(error){say(error.message);}}):null]),
    pagination(items.length,40))];
}

async function choosePatient(label,callback){
  try{
    const patients=await api("/patients?limit=100");
    if(!patients.items.length)return say("No assigned patients.");
    dialog(label,[field("patient_id","Patient","select",{options:Object.fromEntries(patients.items.map(x=>[x.id,x.name]))})],"Continue",
      async values=>queueMicrotask(()=>callback(values.patient_id)));
  }catch(error){say(error.message);}
}

function uploadDialog(id){
  dialog("Upload clinical document",[field("document","PDF or UTF-8 text, up to 2 MiB","file",{accept:".pdf,.txt,application/pdf,text/plain",required:true})],
    "Upload",async values=>{
      const file=values.document;
      if(!file.size||file.size>2*1024*1024)throw Error("Choose a file between 1 byte and 2 MiB.");
      const data=await new Promise((resolve,reject)=>{
        const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(",")[1]);reader.onerror=()=>reject(Error("Could not read the file."));reader.readAsDataURL(file);
      });
      const result=await api("/documents/upload","POST",{patient_id:id,name:file.name,content:data,
        media_type:file.name.toLowerCase().endsWith(".pdf")?"application/pdf":"text/plain"});
      say(result.duplicate?"This document was already uploaded.":"Document uploaded.");go("documents",result.id);
    });
}

async function documentsPage(){
  if(state.id){
    const doc=await api("/documents/"+state.id);
    return [heading(doc.name,"Clinical document · "+human(doc.status),button("Back to documents",()=>go("documents")),
      link("Download original","/api/v1/documents/"+doc.id+"/download")),
      card("Verification",doc.verified_at?"Verified "+local(doc.verified_at):"Awaiting clinician review",p(doc.verification_note||""),
        actionRow(clinicians.has(state.user.role)&&doc.status!=="verified"?button("Extract text",async()=>{
          try{await api("/documents/"+doc.id+"/extract","POST");say("Text extracted");render();}catch(error){say(error.message);}
        }):null,
        state.user.role==="doctor"&&doc.status==="extracted"?button("Verify document",()=>dialog("Verify document",
          [field("notes","Review note","textarea",{required:true})],"Record verification",async values=>{
            await api("/documents/"+doc.id+"/verify","POST",values);say("Verification saved");
          }),true):null)),
      ...doc.pages.map(page=>card("Source page "+page.page,null,el("pre",{class:"code",text:page.text})))];
  }
  const items=await api("/documents?limit=35&offset="+state.offset);
  return [heading("Clinical Documents","Upload clinical reports and review their source text.",button("Upload document",()=>choosePatient("Choose a patient",uploadDialog),true)),
    card("Document register",null,table(["Document","Patient","Uploaded","Status",""],items,x=>[x.name,x.patient_name,local(x.created),tag(x.status),
      button("Open",()=>go("documents",x.id))]),pagination(items.length,35))];
}

async function assistant(){
  const patients=await api("/patients?limit=100");
  const response=el("div",{class:"stack","aria-live":"polite"});
  return [heading("Clinical Assistant","Retrieve source excerpts from an assigned patient record."),
    card("Patient-scoped evidence","Search verified documents, clinical entries, observations, tasks and alert explanations.",
      patients.items.length?form([field("patient_id","Patient","select",{options:Object.fromEntries(patients.items.map(x=>[x.id,x.name]))}),
        field("question","Search or ask a question","textarea",{required:true,maxlength:500,placeholder:"Which follow-up tasks are open?"})],"Retrieve evidence",async values=>{
        const result=await api("/clinical-assistant/query","POST",values);
        response.replaceChildren(card("Retrieved evidence",result.answer,...result.sources.map(x=>el("article",{class:"record"},[
          h(3,x.title),p(x.excerpt),caption(human(x.source_type)+" · "+x.source_id+(x.page?" · page "+x.page:"")),
          x.source_type==="document"?link("Open cited document","#documents/"+x.source_id):null,
        ]))));
      }):empty("Register or assign a patient first.")),response];
}

async function analyticsPage(impact=false){
  const suffix=filterQuery();
  const [summary,readmission]=await Promise.all([api("/analytics/overview"+suffix),api("/analytics/readmissions"+suffix)]);
  const eligible=summary.completed+summary.missed;
  return [heading(impact?"Impact Analytics":"Population Analytics",impact?"Measured care operations and review workload.":"Hospital outcomes and monitoring performance by cohort."),
    filterForm(["department","condition","clinician","monitoring","from","to"]),
    metricsGrid(metric("Admitted patients",summary.admitted,"Latest admission/discharge status"),metric("Recorded discharges",summary.discharged,"Patients with a discharge in range"),
      metric("Mean acknowledgement",summary.mean_ack_minutes,"Minutes after alert creation"),metric("Mean documented action",summary.mean_action_minutes,"Minutes after alert creation")),
    split(card("Adherence and follow-up","Recorded operational activity",
      table(["Measure","Value"],[
        ["Adherence",percent(eligible?summary.completed/eligible:null)],["Missed check-ins",summary.missed],["Pending check-ins",summary.pending],
        ["Follow-up completion",percent(summary.tasks_total?summary.tasks_completed/summary.tasks_total:null)],
        ["Unable to contact",summary.tasks_unable_to_contact],["Unresolved alerts",summary.unresolved_alerts]],x=>x)),
      card("Recorded local readmission",readmission.definition,table(["Department","Eligible","Returns","Rate"],readmission.departments,
        x=>[x.department,x.eligible_discharges,x.observed_returns,percent(x.rate)]))),
    card("Monitoring activity","Completed, missed and scheduled check-ins",chart(summary.monitoring_trend,
      [{key:"completed",label:"Completed"},{key:"missed",label:"Missed"},{key:"scheduled",label:"Scheduled"}],x=>x.day.slice(5),{zero:true})),
    impact&&state.user.role==="admin"?card("Synthetic workload comparison","Measured runs and their review assumptions",
      actionRow(button("Open simulation results",()=>go("simulation")))):null];
}

async function modelLab() {
  const [registry,monitor]=await Promise.all([api("/models"),api("/model-monitoring")]);
  const supported=registry.find(x=>x.status==="research_only");
  const output=el("div",{class:"stack","aria-live":"polite"});
  const content=[heading("AI Model Laboratory","Review historical validation and run a synthetic discharge assessment."),
    card("Model registry",null,table(["Model","Status","Intended scope"],registry,x=>[x.id,tag(x.status),x.reason||human(x.condition)])),
    metricsGrid(metric("Research requests",monitor.requests,"Most recent 500 requests"),metric("Scored encounters",monitor.scored,"Synthetic discharge only"),
      metric("Rejected inputs",monitor.rejected,"Validation or availability failures"),metric("Mean inference",monitor.mean_inference_ms,"Milliseconds"))];
  if (!supported) return content;
  const report=await api("/models/"+supported.id+"/performance");
  const key=report.reference;
  content.push(split(
    card("Held-out research evaluation",number(report.test_rows)+" hospital encounters across "+number(report.test_patients)+" held-out patients",
      table(["Measure","Result"],[["AUROC",report.metrics.roc_auc.toFixed(3)],["Average precision",report.metrics.auprc.toFixed(3)],
        ["Recall",percent(report.metrics.recall)],["Specificity",percent(report.metrics.specificity)],["Brier score",report.metrics.brier.toFixed(3)],
        ["Constant-prevalence Brier",report.baseline.brier.toFixed(3)]],x=>x),
      chart(report.calibration,[{key:"mean_score",label:"Mean model score"},{key:"observed_fraction",label:"Observed fraction"}],
        bin=>percent(bin.mean_score),{zero:true,description:"Held-out calibration by score bin"})),
    card("Synthetic discharge assessment","Feature contributions describe model behaviour. Scores are uncalibrated and kept outside the clinical queue.",
      form([field("features","Synthetic feature inputs","textarea",{value:JSON.stringify(key,null,2),required:true})],"Run research assessment",async values=>{
        let features;
        try{features=JSON.parse(values.features);}catch(_){throw Error("Enter a valid JSON encounter object.");}
        const result=await api("/risk-assessments","POST",{model:supported.id,cohort:"hospitalized_diabetes_cohort",horizon_days:30,
          prediction_point:"discharge",synthetic:true,features});
        output.replaceChildren(card("Research result",result.explanation_method||result.reason,
          result.status==="research_only"?p("Uncalibrated model score "+percent(result.score)+" · reference "+percent(result.reference_score)):null,
          table(["Feature","Contribution"],result.contributions||[],x=>[human(x.feature),percent(x.contribution)])));
      }),output)),
    card("Observed feature shift",monitor.window+" compared with historical training bins",
      table(["Feature","Total variation","Scored requests"],monitor.numeric_feature_shift,x=>[human(x.feature),percent(x.total_variation),x.sample_size])),
    card("Global permutation importance","Original held-out F1 sensitivity to shuffled features",
      table(["Feature","Mean","Standard deviation"],report.global_permutation_importance.slice(0,10),
        x=>[human(x.feature),percent(Number(x.importance_mean)),percent(Number(x.importance_std))])),
    card("Held-out subgroup metrics","Reported groups have at least 100 encounters and both outcomes.",
      table(["Dimension","Group","Encounters","AUROC","AUPRC"],report.subgroups,x=>[human(x.dimension),x.group,x.rows,
        Number(x.auroc).toFixed(3),Number(x.auprc).toFixed(3)])));
  return content;
}

async function simPage(){
  const runs=await api("/simulations");
  const active=runs.find(x=>["queued","running","paused"].includes(x.status));
  if(active&&!document.querySelector("dialog[open]"))setTimeout(()=>{
    if(state.page==="simulation"&&state.user&&!document.activeElement?.matches("input,select,textarea"))render(false);
  },1600);
  function control(item,status){
    return button(human(status==="running"?"resume":status==="paused"?"pause":"cancel"),async()=>{
      try{await api("/simulations/"+item.id,"PATCH",{status});render();}catch(error){say(error.message);}
    });
  }
  return [heading("Simulation Centre","Reproduce monitoring activity with labelled synthetic patients.",
    button("Refresh",()=>render())),
    split(card("New synthetic run","Deterministic scenario assignments from a seed.",active? p("A run is already active."):form([
      field("population","Synthetic patients","number",{min:1,max:1000,value:500,required:true}),
      field("rounds","Daily check-in rounds","number",{min:1,max:14,value:3,required:true}),
      field("seed","Random seed","number",{min:0,max:2147483647,value:42,required:true})],
      "Start simulation",async values=>{
        await api("/simulations","POST",Object.fromEntries(Object.entries(values).map(([k,v])=>[k,Number(v)])));
        say("Synthetic run queued");render();
      })),card("Scenario coverage",null,p("Stable submissions, worsening reports, sudden reports, missed check-ins, incomplete readings, disconnection, duplicate events, out-of-order readings, concurrent conditions, and simulated recovery."))),
    card("Run history","Synthetic population and actual processing timings",
      table(["Started","Patients","Rounds","Status","Submissions","Missed","Actions"],runs,x=>[local(x.started),x.population,x.rounds,tag(x.status),
        number(x.stats?.completed),number(x.stats?.simulated_missing),actionRow(x.status==="paused"?control(x,"running"):["queued","running"].includes(x.status)?control(x,"paused"):null,
          ["queued","running","paused"].includes(x.status)?control(x,"cancelled"):null)]),
      ...runs.filter(x=>x.stats).slice(0,4).map(x=>el("details",{class:"record"},[
        el("summary",{text:"Run "+x.id.slice(0,8)+" · "+human(x.status)}),
        el("pre",{class:"code",text:JSON.stringify(x.stats,null,2)}),
      ]))),
  ];
}

async function integrations() {
  const patients=await api("/patients?limit=100");
  return [heading("Data Integrations","Exchange the supported FHIR R4 record subset.",link("Interactive API","/docs")),
    card("FHIR R4 patient exchange","Export includes Patient, Condition and supported Observation resources.",
      patients.items.length?table(["Patient","FHIR export"],patients.items,x=>[x.name,
        link("Export collection","/api/v1/fhir/patients/"+x.id+"/export")]):empty("No assigned patients."),
      actionRow(clinicians.has(state.user.role)&&patients.items.length?button("Import observations",()=>dialog("Import FHIR observations",[
        field("patient_id","Patient","select",{options:Object.fromEntries(patients.items.map(x=>[x.id,x.name]))}),
        field("bundle","Collection Bundle JSON","textarea",{required:true})],"Import",async values=>{
        let data;
        try{data=JSON.parse(values.bundle);}catch(_){throw Error("Enter a valid JSON Bundle.");}
        await api("/fhir/patients/"+values.patient_id+"/observations","POST",data);say("Observations imported");
      }),true):null))];
}

async function audit(){
  const entries=await api("/audit-logs?limit=50&offset="+state.offset);
  return [heading("Audit Logs","Hospital activity with hash-linked records."),card("Audit events",null,
    table(["Time","Action","Patient","Actor","Target","Hash"],entries,x=>[local(x.created),x.action,caption(x.patient_id||"—"),
      caption(x.user_id||"Service"),caption(x.target),caption(x.hash.slice(0,12))]),pagination(entries.length,50))];
}

async function settings(){
  const admin=state.user.role==="admin";
  const users=admin?await api("/users"):[];
  return [heading("Settings","Accounts, session details and documentation."),
    card("Current session",null,p(state.user.username+" · "+human(state.user.role)),p(state.user.hospital),actionRow(link("Interactive API","/docs"))),
    admin?card("Hospital accounts",null,table(["Username","Role","ID"],users,x=>[x.username,human(x.role),caption(x.id)]),
      actionRow(button("Create account",()=>dialog("Create hospital account",
        [field("username","Username","text",{required:true}),field("password","Initial password","password",{required:true,minlength:12}),
          field("role","Access role","select",{options:["admin","doctor","nurse","coordinator","patient","caregiver","researcher"]})],
        "Create account",async values=>{await api("/users","POST",values);say("Account created");}),true))):null];
}

async function portal(health=false) {
  const all=await api("/patients?limit=100");
  const id=state.id||all.items[0]?.id;
  const title=health?"Measurements":"My care";
  if(!id)return [heading(title,"Your care team can grant access to your personal record."),card("No linked records",null,empty("Contact your care team for help setting up access."))];
  const person=all.items.find(x=>x.id===id);
  const section=health?"health":"portal";
  const data=await api("/patients/"+id);
  const head=[heading(title,person?.name||data.name),all.items.length>1?el("label",{class:"field"},["Choose a care record",
    el("select",{onchange:event=>go(section,event.target.value)},selectOptions(Object.fromEntries(all.items.map(i=>[i.id,i.name])),id))]):null];
  if(health)return [...head,...await trends(id)];
  const [checks,timeline]=await Promise.all([api("/patients/"+id+"/check-ins?limit=25"),api("/patients/"+id+"/timeline?limit=50")]);
  const reminders=timeline.filter(x=>["medication","care_instruction"].includes(x.kind));
  return [...head,el("div",{class:"banner warning",role:"note",text:"For severe or emergency symptoms, seek immediate local medical assistance. This service does not provide emergency response."}),
    card("Health check-in","Answer questions from your care team.",
      el("label",{class:"field"},["Questionnaire language",el("select",{onchange:event=>{state.language=event.target.value;render(false);}},
        selectOptions({en:"English",hi:"हिन्दी",mr:"मराठी"},state.language))]),
      ...checks.filter(x=>x.status==="pending").map(check=>checkinForm(check)),
      checks.some(x=>x.status==="pending")?null:empty("There is no check-in due right now."),
      table(["Recent check-in","Status"],checks.filter(x=>x.status!=="pending").slice(0,5),x=>[local(x.due),tag(x.status,x.status==="missed")])),
    card("Care instructions and medicines",null,...reminders.map(x=>el("article",{class:"record"},[h(3,x.title),p(x.detail)])),
      reminders.length?null:empty("Your care team has not recorded instructions or medicines.")),
    card("Your care team",null,table(["Account","Role"],data.care_team,x=>[x.username,human(x.role)]),
      state.user.role==="patient"?actionRow(button("Manage caregiver access",()=>accessDialog(id))):null)];
}

function checkinForm(check) {
  const language=state.language, questions=check.questionnaire.questions;
  const locales={en:{yes:"Yes",no:"No",skip:"Choose an answer",submit:"Send health check-in"},
    hi:{yes:"हाँ",no:"नहीं",skip:"उत्तर चुनें",submit:"स्वास्थ्य जानकारी भेजें"},
    mr:{yes:"होय",no:"नाही",skip:"उत्तर निवडा",submit:"आरोग्य माहिती पाठवा"}};
  const locale=locales[language];
  const fields=questions.map(q=>{
    if(q.type==="boolean")return field(q.id,q.labels[language],"select",{required:!!q.required,options:{"":locale.skip,yes:locale.yes,no:locale.no}});
    if(q.type==="choice")return field(q.id,q.labels[language],"select",{options:{"":locale.skip,...Object.fromEntries(Object.entries(q.options).map(([k,v])=>[k,v[language]]))}});
    return field(q.id,q.labels[language],q.type==="number"?"number":"textarea",q.type==="number"?{step:"any"}:{maxlength:2000});
  });
  const node=form(fields,locale.submit,async values=>{
    const answers={};
    questions.forEach((q,index)=>{
      if(fields[index].hidden||values[q.id]===""||values[q.id]===undefined)return;
      answers[q.id]=q.type==="number"?Number(values[q.id]):q.type==="boolean"?values[q.id]==="yes":values[q.id];
    });
    await api("/check-ins/"+check.id+"/submit","POST",{answers,language});
    say("Your check-in was submitted.");render();
  });
  function update(){
    const values=new FormData(node);
    questions.forEach((q,i)=>{
      const show=Object.entries(q.when||{}).every(([k,v])=>values.get(k)===(v?"yes":"no"));
      fields[i].hidden=!show;
      fields[i].querySelector("input,select,textarea").disabled=!show;
    });
  }
  node.addEventListener("change",update);update();
  return el("fieldset",{class:"checkin",lang:language},[el("legend",{text:labels[check.questionnaire.condition]}),
    caption("Submit by "+local(check.deadline)),node]);
}

const pages={overview:dashboard,patients:registry,queue:queuePage,tasks:tasksPage,appointments,documents:documentsPage,assistant,
  analytics:()=>analyticsPage(false),impact:()=>analyticsPage(true),models:modelLab,simulation:simPage,integrations,audit,settings,
  portal:()=>portal(false),health:()=>portal(true),inbox};

async function render(skeleton=true){
  const main=document.getElementById("content");
  if(!main||!state.user)return;
  const generation=++state.generation;
  if(skeleton)main.replaceChildren(el("div",{class:"skeleton",role:"status","aria-label":"Loading records"}));
  try{
    const children=await pages[state.page]();
    if(generation!==state.generation)return;
    if(state.user.synthetic)children.unshift(el("div",{class:"banner",text:"Synthetic demonstration environment"}));
    main.replaceChildren(...children.filter(Boolean));
  }catch(error){
    if(generation!==state.generation)return;
    main.replaceChildren(heading(names[state.page],""),card("Could not load this view",null,p(error.message,"error"),
      actionRow(button("Retry",()=>render(),true))));
  }
}

window.addEventListener("hashchange",route);
document.documentElement.dataset.theme=localStorage.getItem("caresentinel-theme")||"light";
(async()=>{
  try{state.user=await api("/auth/me");route();connect();}catch(_){loginView();}
})();
