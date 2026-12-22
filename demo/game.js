"use strict";
const $ = id => document.getElementById(id);
const rulers = ["裴行简","杜怀远","陆秉文","沈明远","周定边","崔景衡","田知礼","萧正则","石守谦","韩靖","屈承安","顾清和","严维岳"];
const routes = [[3,3],[5,3],[6,3],[2,3],[1,2],[5,2],[7,2],[6,4],[4,2],[6,1],[4,5],[7,5],[2,5]];
const modes = ["开仓赈济","跨州调粮","就地籴粮"];
const key = "dynasty.spring.1";
const total = (list,fn) => list.reduce((n,p)=>n+fn(p),0);
const fmt = n => Number(n.toFixed(2)).toLocaleString("zh-CN");
const date = t => t>=9 ? "四月初一" : ["正月","二月","三月"][Math.floor(t/3)]+["上旬","中旬","下旬"][t%3];
const title = i => i===4 ? "西凉王" : i===0 ? "直隶州牧" : "州牧";
function fresh(){
  const states=opening.states.map((r,i)=>({
    ...r,i,name:r.province,stock:r.stock/10000,allow:Math.floor(r.stock/100000),
    need:Math.max(0,Math.ceil(-r.net_kg/2400000)),given:0,bought:0
  }));
  return {states,t:0,orders:2,cost:0,queue:[],logs:[
    {time:0,body:"户部奏报　凉、雍、幽三州告急。请在三月底前补齐缺粮，每月末查验一次。"}
  ],miss:0};
}
let game=fresh(), current=4,mode=0,view="state",filter="all",source=0;
try{
  const s=JSON.parse(localStorage.getItem(key));
  if(s?.game?.states?.length===13 && s.game.states[s.current]){
    game=s.game;current=s.current;
  }
}catch{}
const region=()=>game.states[current];
const due=p=>Math.ceil(p.need*Math.min(3,Math.floor(game.t/3)+1)/3);
const inbound=p=>total(game.queue.filter(q=>q.to===p.i),q=>q.n);
const gap=p=>Math.max(0,p.need-p.given-inbound(p));
const unmet=p=>p.need-p.given;
const urgent=p=>Math.max(0,due(p)-p.given);
const budget=()=>300000-game.cost;
const freight=i=>{
  const d=total([0,1],k=>Math.abs(routes[i][k]-routes[current][k]));
  return {days:d<=3?1:2,rate:800+d*220};
};
const log=body=>game.logs.unshift({time:game.t,body});
function save(){
  try{
    localStorage.setItem(key,JSON.stringify({game,current}));
    $("save").textContent="本机自动存档　·　仅在当前浏览器有效";
  }catch{$("save").textContent="本次仅内存运行，关闭即重置";}
}
function portrait(i){
  const robe=i===4?"#894030":i%2?"#295952":"#405469";
  const hat=i===4?'<path d="M21 24L18 8L29 13L36 3L44 13L54 8L51 24" fill="#b18549"/><circle cx="36" cy="14" r="3" fill="#9c3321"/>':
  '<path d="M21 24V10Q36 0 51 10V24M23 17L3 13V17L23 21M49 17L69 13V17L49 21" fill="#243b39"/>';
  return `<svg viewBox="0 0 72 80" aria-hidden="true"><path d="M0 84L6 61L30 50H42L66 61L72 84Z" fill="${robe}"/><path d="M20 55L34 78L50 55L45 52L34 68L25 52" fill="#ede7d5"/><path d="M21 21H51V43L40 54H32L21 43" fill="#dfb98d"/>${hat}<path fill="#243330" d="M20 20H52V37L48 24H24L20 37M20 36L28 47L36 49L44 47L52 36L47 54L36 ${i%3===0?58:65}L25 54M26 48Q36 34 46 48L36 44Z"/><path stroke="#372e28" stroke-width="1.6" d="M25 29L33 31M39 31L47 29M27 34H32M40 34H45"/><path d="M36 32L34 39H38" fill="none" stroke="#ad785d"/></svg>`;
}
function badge(p){
  if(!p.need)return '<span class="tag ok">安定</span>';
  if(!unmet(p))return '<span class="tag ok">已济</span>';
  if(inbound(p))return '<span class="tag wait">在途</span>';
  return urgent(p)?'<span class="tag bad">告急</span>':'<span class="tag wait">待备</span>';
}
function pick(i){
  current=i;view="state";mode=region().allow?0:1;
  if(filter==="risk"&&!unmet(region()))filter="all";
  render();
  if(innerWidth<=800)$("detail").scrollIntoView({behavior:"smooth"});
}
function render(){
  save();
  const s=game.states;
  const remain=total(s,unmet);
  $("date").textContent="景和元年 · "+date(game.t);
  $("mission").textContent=game.t===9?"春荒已过，查阅本季赈务考成。":"三月底前补齐各州粮缺，每月末查验赈济进度。";
  $("next").textContent=game.t===9?"查看结局":game.t===8?"结算春荒　»":"推进一旬　»";
  $("summary").innerHTML=[
    ["天下人口",fmt(total(s,p=>p.population)/1e8),"亿人"],
    ["常备军",fmt(total(s,p=>p.regular)/1e4),"万人"],
    ["官仓存粮",fmt(total(s,p=>p.stock)),"万石"],
    ["赈务余款",fmt(budget()/10000),"万贯"],
    ["尚缺粮食",remain,"万石"],
    ["本旬诏令",game.t===9?"—":game.orders+" / 2","道"]
  ].map(([label,v,u],i)=>`<div><span>${label}</span><b class="${i===4&&remain?'bad':''}">${v}<em>${u}</em></b></div>`).join("");
  $("news").innerHTML="<strong>最新奏报</strong><span></span>";
  $("news").lastChild.textContent=game.logs[0].body;
  document.querySelectorAll("[data-view]").forEach(b=>b.classList.toggle("active",b.dataset.view===view));
  const list=$("list");
  if(view==="history"){
    list.innerHTML='<div class="head"><h2>诏令与奏报</h2><small>最新在前</small></div>';
    for(const entry of game.logs){
      const div=document.createElement("div");
      div.className="history";
      div.innerHTML="<small>"+date(entry.time)+"</small>";
      div.append(entry.body);
      list.append(div);
    }
  }else{
    const people=view==="people";
    const states=s.filter(p=>people||filter==="all"||unmet(p)).sort((a,b)=>Number(!!unmet(b))-Number(!!unmet(a)) || a.i-b.i);
    list.innerHTML=`<div class="head"><h2>${people?"地方官员":"天下州情"}</h2>${people?"<small>各州主政 · 十三人</small>":`<div class="tabs"><button data-filter="all" class="${filter==="all"?"active":""}">全部 13</button><button data-filter="risk" class="${filter==="risk"?"active":""}">缺粮 ${s.filter(unmet).length}</button></div>`}</div>
    <table><thead><tr><th>州名</th>${people?"<th>主政者</th><th>官职</th><th>身份</th>":'<th>人口<small> / 万</small></th><th class="hide">驻军 / 万</th><th>仓粮 / 万石</th><th>尚缺 / 万石</th>'}<th>州情</th></tr></thead>
    <tbody>${states.map(p=>`<tr tabindex="0" data-id="${p.i}" class="${current===p.i?"chosen":""}" aria-selected="${current===p.i}"><td>${p.name}</td>${people?`<td>${rulers[p.i]}</td><td>${title(p.i)}</td><td>${p.i===4?"世袭亲王":"朝廷实授"}</td>`:`<td>${fmt(p.population/1e4)}</td><td class="hide">${fmt(p.regular/1e4)}</td><td>${p.stock}</td><td class="${unmet(p)?"bad":""}">${unmet(p)||"—"}</td>`}<td>${badge(p)}</td></tr>`).join("")}</tbody></table>
    <div class="note">${states.length?"点选州名查看奏报、下达诏令。尚缺数含未抵达的粮食。":"各州粮缺已补齐，可继续推进。"}</div>`;
    list.querySelectorAll("[data-filter]").forEach(b=>b.onclick=()=>{filter=b.dataset.filter;render()});
    list.querySelectorAll("tr[data-id]").forEach(r=>{
      r.onclick=()=>pick(Number(r.dataset.id));
      r.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();r.click()}};
    });
  }
  detail();
}
function detail(){
  const p=region();
  const extras=p.i===4?"世袭罔替，掌八千西凉铁骑，仍受朝廷节制。":p.i===0?"拱卫京畿，长安为帝国都城。":"奉朝命治理州政，督察属官。";
  const q=game.queue.filter(t=>t.to===current);
  const arrived=p.given;
  $("detail").innerHTML=`<div class="head"><h2>${p.name} · 州务</h2>${badge(p)}</div>
    <div class="bio"><div class="portrait">${portrait(current)}<div><h3>${rulers[current]}　<small>${title(current)}</small></h3><small>${p.region}　·　${p.resources.join("、")}</small></div></div>
    <p>${extras}</p></div>
    <div class="orders"><div class="pair"><strong>本季已济　${arrived} / ${p.need} 万石</strong><small>驻军 ${fmt(p.regular/1e4)} 万</small></div>
    <div class="pair"><span>本月末累计应济 ${due(p)} 万石</span><strong class="${urgent(p)?"bad":"ok"}">还需 ${urgent(p)} 万石</strong></div>
    ${q.map(t=>`<div class="note">${game.states[t.from].name}发粮 ${t.n} 万石 · ${date(t.arrival)}到</div>`).join("")}
    <div id="controls"></div></div>`;
  const controls=$("controls");
  if(game.t===9){controls.innerHTML="<p>本季已结。点击「查看结局」查阅考成。</p>";return}
  if(!gap(p)){
    const target=game.states.filter(gap).sort((a,b)=>urgent(b)-urgent(a))[0];
    controls.innerHTML=`<p class="muted">${unmet(p)?"所需粮食均已在途。":"本州无待办粮缺。"}本季尚可动用官仓 ${p.allow} 万石。</p>`+
      (target?`<button id="assist" class="primary">前往${target.name}处理粮缺</button>`:"<p>暂无待发粮食。推进时间查看下一旬奏报。</p>");
    if(target)$("assist").onclick=()=>pick(target.i);
    return;
  }
  const donors=game.states.filter(o=>!unmet(o)&&o.i!==current&&o.allow>0);
  if(!donors.some(o=>o.i===source))source=donors[0]?.i??0;
  controls.innerHTML=`<div class="tabs">${modes.map((m,i)=>`<button class="${mode===i?"active":""}" data-mode="${i}">${m}</button>`).join("")}</div>
   ${mode===1?`<label class="pair">发粮州<select id="from">${donors.map(o=>`<option value="${o.i}" ${o.i===source?"selected":""}>${o.name} · 可调 ${o.allow} 万石</option>`).join("")}</select></label>`:""}
   <label class="pair">下令数量<span><input id="qty" type="number" min="1" step="1"> 万石</span></label>
   <input type="range" id="slider" aria-label="下令数量（万石）" min="1">
   <div class="pair"><small id="limit"></small><button id="max">用足额度</button></div>
   <div id="estimate"></div><button class="primary" id="issue">颁布诏令</button>`;
  controls.querySelectorAll("[data-mode]").forEach(b=>b.onclick=()=>{mode=Number(b.dataset.mode);detail()});
  if($("from"))$("from").onchange=()=>{source=Number($("from").value);detail()};
  const cap=capacity();
  $("qty").max=cap;
  $("slider").max=Math.max(1,cap);
  $("qty").value=$("slider").value=Math.min(cap,urgent(p)||cap);
  $("slider").disabled=$("qty").disabled=$("max").disabled=!cap;
  $("slider").oninput=()=>{$("qty").value=$("slider").value;estimate()};
  $("qty").oninput=()=>{$("slider").value=$("qty").value;estimate()};
  $("max").onclick=()=>{$("qty").value=$("slider").value=cap;estimate()};
  $("limit").textContent="本次最多 "+cap+" 万石";
  $("issue").onclick=issue;
  estimate();
}

function plan(){
  if(mode===1)return freight(source);
  return {days:0,rate:mode===2?12000:0};
}
function capacity(){
  const p=region(),f=plan(),o=game.states[source];
  if(game.t+f.days>9)return 0;
  const limit=mode===0?p.allow:mode===1?(o&&o!==p&&!unmet(o)?o.allow:0):8-p.bought;
  return Math.min(limit,gap(p),f.rate?Math.floor(budget()/f.rate):Infinity);
}
function estimate(){
  const n=Number($("qty").value),f=plan(),cap=capacity();
  const invalid=!Number.isInteger(n)||n<1||n>cap;
  const boundary=(Math.floor(game.t/3)+1)*3;
  const when=f.days?date(game.t+f.days)+"到":"即刻送达";
  const msg=!game.orders?"本旬诏令已用尽，请推进一旬。":
    game.t+f.days>9?"来不及抵达，请改用本地粮源。":
    !cap?"本项额度不足，请换一种赈济方式。":
    invalid?"请填写额度内的正整数。":
    game.t+f.days>boundary?"赶不上本月查验。":
    ["动用本州官仓，免运费。","发运即扣粮款，抵达后计入赈济。","向本州商户买粮，每旬限购 8 万石。"][mode];
  $("estimate").innerHTML=`<div class="pair"><strong>${invalid?"—":when}</strong><strong>支出 ${invalid?"—":fmt(n*f.rate)} 贯</strong></div><div class="${invalid||!game.orders||game.t+f.days>boundary?"bad":"muted"}">${msg}</div>`;
  $("issue").disabled=invalid||!game.orders;
  $("issue").textContent=game.orders?"颁布诏令　·　耗 1 道":"本旬诏令已用尽";
}
function issue(){
  const n=Number($("qty").value),p=region(),f=plan();
  if(game.t>=9||!game.orders||!Number.isInteger(n)||n<1||n>capacity())return;
  game.orders--;game.cost+=n*f.rate;
  if(mode===2)p.bought+=n;
  else{
    const donor=mode===0?p:game.states[source];
    donor.stock-=n;donor.allow-=n;
  }
  if(mode===1){
    game.queue.push({from:source,to:current,n,arrival:game.t+f.days});
    log(`诏调${game.states[source].name}仓粮 ${n} 万石支援${p.name}，运费 ${fmt(n*f.rate)} 贯，${date(game.t+f.days)}抵达。`);
  }else{
    p.given+=n;
    log(`${title(p.i)}${rulers[p.i]}奉诏，${p.name}${modes[mode]} ${n} 万石，已发至灾民。支出 ${fmt(n*f.rate)} 贯。`);
  }
  if(!gap(p)&&game.orders){
    const next=game.states.find(o=>urgent(o)>inbound(o));
    if(next){current=next.i;mode=next.allow?0:1}
  }
  render();
}
function settle(){
  if(game.t>=9)return ending();
  game.t++;game.orders=2;
  for(const p of game.states)p.bought=0;
  const arrivals=game.queue.filter(q=>q.arrival===game.t);
  game.queue=game.queue.filter(q=>q.arrival>game.t);
  const events=[];
  for(const q of arrivals){
    game.states[q.to].given+=q.n;
    events.push(`${game.states[q.from].name}所调 ${q.n} 万石已到${game.states[q.to].name}，发放完毕。`);
  }
  if(game.t%3===0){
    const late=game.states.filter(p=>p.given<Math.ceil(p.need*game.t/9));
    game.miss+=late.length;
    events.push(late.length?`月末查验，${late.map(p=>p.name).join("、")}未达进度。逾期累计 ${game.miss} 州次。`:"月末查验，各州均如期完成。");
  }
  if(game.t===3){
    game.states[4].need+=12;
    events.push("西凉王急奏，河西遇倒春寒，凉州粮缺追加 12 万石。");
  }
  if(game.t===6){
    game.states[3].need+=15;
    events.push("雍州春汛，沿河灾民增多，须再筹粮 15 万石。");
  }
  log(events.join(" ")||"各州暂无新报，尚在途中的粮队依令前行。");
  const target=game.states.filter(gap).sort((a,b)=>urgent(b)-inbound(b)-urgent(a)+inbound(a))[0];
  if(target){current=target.i;mode=target.allow?0:1}
  render();
  if(game.t===9)ending();
}
function dialog(title,body,label,fn){
  $("content").innerHTML="<h2>"+title+"</h2>"+body;
  $("buttons").innerHTML=(fn?'<button id="back">返回</button>':"")+`<button class="primary" id="confirm">${label}</button>`;
  if(fn)$("back").onclick=()=>$("modal").close();
  $("confirm").onclick=()=>{$("modal").close();if(fn)fn()};
  $("modal").showModal();
}
function restart(){
  game=fresh();current=4;mode=0;view="state";source=0;filter="all";render();
}
function ending(){
  const missing=total(game.states,unmet);
  dialog(missing?"春荒未平":game.miss?"迟来的赈粮":"仓廪济民",
  `<p>${missing?"仍有 "+missing+" 万石未能筹齐。"+game.states.filter(unmet).map(p=>p.name+"缺 "+unmet(p)+" 万石").join("，")+"。":"三州粮缺全部补齐。"+(game.miss?"仍有州府未按期领到赈粮。":"三次月考，均无一州逾期。")}</p>
  <p>已济 ${total(game.states,p=>p.given)} 万石，花费 ${fmt(game.cost)} 贯，逾期 ${game.miss} 州次。</p><p>返回可查阅诏令簿，复盘每笔调拨。</p>`,"再试一次",restart);
}
$("next").onclick=()=>{
  if(game.t===9)return ending();
  if(game.orders&&game.states.some(gap)){
    dialog("推进一旬",`<p>本旬还有 ${game.orders} 道诏令未用，推进后不会保留。${game.t%3===2?"本次将进行月末查验。":""}</p>`,"仍然推进",settle);
  }else settle();
};
$("help").onclick=()=>dialog("御前须知",`
<p>你是周姓天子。正月至三月共九旬，每旬可下两道诏令。选择缺粮州，安排赈济，再推进一旬。上、中、下旬各算一回合。</p>
<p>每月末分别查验当时总需求的三分之一、三分之二和全部，向上取整。粮队先到再查验，月末新灾情从次月起生效。三月末补齐各州缺口即可过关，无一次逾期为上等。</p>
<p>开仓即时免费，每州全季最多动用期初官仓一成。跨州从已无缺口的州调粮，运费随距离变化，需一至二旬。就地籴粮每石 1.2 贯，每州每旬限 8 万石。赈务共可花 30 万贯。</p>
<p>人口、驻军、仓粮来自经济库。开局缺粮取各州年粮食净缺口的四分之一，按每石 60 公斤折算，向上取整到万石。年号、人名、灾情、运距和预算限额为试玩设定。此局独立存档，不改正式数据库。</p>`,"明白了");
$("reset").onclick=()=>dialog("重新开局","<p>将清除本局诏令和进度，回到正月上旬。</p>","确认重开",restart);
document.querySelectorAll("[data-view]").forEach(b=>b.onclick=()=>{view=b.dataset.view;render()});
render();
