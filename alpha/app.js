"use strict";
let returnSeat=null;
let S, page="天下舆图", area="凉州", busy=false, timer=null, toastTimer, tab="全部", query="", branch="全部", tableMode=false;
const $=id=>document.getElementById(id);
const money=n=>Number((n/10000).toFixed(2)).toLocaleString("zh-CN");
const num=n=>n.toLocaleString("zh-CN");
const sum=(rows,f)=>rows.reduce((s,r)=>s+f(r),0);
const regions=()=>Object.values(S.provinces);
const entry=id=>S.people[id];
const post=id=>S.posts[id];
const personName=id=>entry(id)?.name||"暂缺";
const label=p=>!p.alive?"已故":post(p.post)?.label||(p.grade?"候补":p.origin);
const grade=p=>S.grades[p.grade]||"—";
const roster=()=>Object.values(S.people);
const btn=(name,attr,cls="")=>`<button class="${cls}" ${attr}>${name}</button>`;
const navBtn=(name,text="查看全部 →")=>btn(text,`data-page="${name}"`,"link");
const tag=(name,warn=false)=>`<span class="tag ${warn?'warn':''}">${name}</span>`;
const title=(name,right="")=>`<div class="title"><h2>${name}</h2>${right}</div>`;
const pair=(a,b)=>`<div class="row"><span>${a}</span><span>${b}</span></div>`;
const facts=items=>`<div class="facts">${items.map(([k,v])=>`<div><small>${k}</small><b>${v}</b></div>`).join("")}</div>`;
const table=(headers,body)=>`<div class="scroll"><table><thead><tr>${headers.split(" ").map(h=>"<th>"+h+"</th>").join("")}</tr></thead><tbody>${body}</tbody></table></div>`;
const link=id=>id?btn(personName(id),`data-person="${id}"`,"link"):"暂缺";
const signed=n=>n>0?"+"+n:n;
let debugView=false;
const socialTabs=["人际关系","社会身份","恩怨往事","政治归属","承诺与义务","已知情报"];
const escapeGenealogy=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function familyPanel(id,g){
 const e=escapeGenealogy,p=entry(id),f=g.family;
 const roles=f.guardians.map(r=>'<div class="item">'+pair(link(r.ward===id?r.guardian:r.ward),
   tag((r.ward===id?'监护人':'受监护人')+(r.active?' · 在任':' · 已结束')))+
   '<small>第 '+r.start+' 日起 · '+(r.active?'成年为止':e(r.reason))+' · '+e(r.source)+'</small></div>').join("");
 const files=f.events.map(r=>'<div class="item">'+pair(e(r.kind)+' · '+e(r.id),tag(e(r.status),r.status==='退回'))+
   '<p>'+link(r.actor)+' → '+link(r.other)+(r.child?' · 新生 '+link(r.child):'')+'</p>'+
   '<small>第 '+r.due+' 日结算 · '+e(r.evidence)+(r.result?' · '+e(r.result):'')+'</small></div>').join("");
 const ops=p.age>=18?[["婚姻","登记合婚呈请"],...(g.marriages.some(r=>r.legal_status==="在册"&&r.stop===null)?[["出生","登记孕报"]]:[])]:
   [["收养","登记收养呈请"],["监护","登记监护裁定"]];
 const form=f.jurisdiction&&p.alive&&!S.ended?`<form id="familyForm" class="family-form">
   <label>案由 <select name="op">${ops.map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join("")}</select></label>
   <label id="familyOther">另一方 <select name="other" required></select></label>
   <label>案牍编号或凭据 <input name="evidence" required minlength="3" maxlength="80" placeholder="如：宗正合婚簿第七号"></label>
   <label class="family-attest"><input type="checkbox" name="attested" required> 已核验双方呈请、法定监护人同意或有效裁定；孕报须有合法婚姻</label>
   <button class="jade" type="submit">送交宗正登记</button>
   <small>此处仅录入已具凭据的周氏宗籍案卷，不代当事人决定婚育。婚姻、收养与监护次日审结；登记孕报后按 280 日自动结算。</small></form>`:"";
 return '<h3>宗正案卷</h3>'+form+(files||'<p class="muted">无已知案卷</p>')+
   '<h3>法定监护</h3>'+(roles||'<p class="muted">无已知记录</p>');
}
function genealogyPanel(id,g,h){
 const e=escapeGenealogy;
 const group=(name,rows)=>'<h3>'+name+'</h3>'+(rows.join("")||'<p class="muted">无已知记录</p>');
 const evidence=r=>'<small>第 '+r.start+' 日起'+(r.stop===null?'':' · 第 '+r.stop+' 日止')+' · '+e(r.source)+'</small>';
 const member=g.memberships.map(r=>'<div class="item">'+pair(e(r.clan)+(r.branch?' · '+e(r.branch):' · 房支未载'),tag(e(r.legal_status)))+evidence(r)+'</div>');
 const relative=g.relatives.map(r=>'<div class="item">'+pair(link(r.parent===id?r.child:r.parent),tag(r.kind+(r.parent===id?'子女':'父母')))+'<p>'+e(r.descent)+' · '+e(r.legal_status)+'</p>'+evidence(r)+'</div>');
 const marriage=g.marriages.map(r=>'<div class="item">'+pair(link(r.spouse_a===id?r.spouse_b:r.spouse_a),tag(e(r.legal_status)))+evidence(r)+'</div>');
 const ancestors=g.ancestors.map(r=>pair(link(r.person),'上溯 '+r.generation+' 代'));
 const legal=g.legal_ancestors.filter(r=>!g.ancestors.some(b=>b.person===r.person&&b.generation===r.generation)).map(r=>pair(link(r.person),'上溯 '+r.generation+' 代'));
 return genealogyTrees(id,h)+familyPanel(id,g)+'<p>只列御前可查的宗籍与亲缘凭据。同姓不等于亲属；无记录不等于没有亲属。</p>'+
 group("宗族与房支",member)+group("亲子与收养",relative)+group("婚姻",marriage)+
 group("血缘祖先",ancestors)+group("其他谱系记录（含收养）",legal);
}
const openSocial=(id,name,text=name)=>btn(text,'data-social="'+id+'" data-view="'+name+'"',"compact");
function intelligence(rows){
 return rows.map(([id,author,path,day,arrive,confidence,claim,proof])=>`<div class="item">${pair(link(id),tag(path))}<h3>${claim}</h3><small>第 ${day} 日取证 · 第 ${arrive} 日抵达 · ${personName(author)} · 可信度 ${confidence}% · ${proof}</small></div>`).join("")||'<p class="pad">暂无回报。可从人物的「已知情报」发起调查。</p>';
}
function obligationList(rows){
 return rows.map(([key,kind,n,due,state,a,b])=>`<div class="item">${pair(personName(a)+" → "+personName(b),tag(state,state==="逾期"))}<p>${kind} ${n?num(n)+" 贯":""}　·　第 ${due} 日到期</p>
 ${kind==="许官"?navBtn("官职任免","查官缺"):btn(kind==="借款"?"免除借款":"兑现赏金",'data-order="'+(kind==="借款"?"免除":"履行")+'" data-who="'+(a===S.emperor?b:a)+'" data-contract="'+key+'"',"compact")}</div>`).join("")||'<p class="pad">没有未结约定。</p>';
}
function court(){
 const list=roster().filter(p=>p.id!==S.emperor);
 const tab=page==="君臣关系"?"政治归属":page==="朝野人脉"?"社会身份":"人际关系";
 if(page==="情报档案")return `<div class="grid"><section class="card">${title("已收回报",tag(S.reports.length+" 件"))}${intelligence(S.reports)}</section><section class="card">${title("调查人物")}<div class="pad"><select id="subject">${list.filter(p=>p.alive).map(p=>'<option value="'+p.id+'">'+p.name+' · '+label(p)+'</option>').join("")}</select> ${btn("选择渠道","data-probe","jade")}</div></section></div>`;
 const rows=()=>list.filter(p=>(p.name+label(p)+p.home+p.loyal).includes(query)).map(p=>`<tr><td>${link(p.id)}</td><td>${label(p)}</td><td>${p.home}</td><td>${p.loyal}</td><td>${openSocial(p.id,page==="恩赏与问责"?"互动":tab,page==="恩赏与问责"?"下谕":tab)} ${openSocial(p.id,"已知情报","调查")}</td></tr>`).join("");
 const side=page==="恩赏与问责"?`<section class="card">${title("未结约定",tag(S.terms.length+" 件"))}${obligationList(S.terms)}</section>`:"";
 return `<div class="stack">${side}<section class="card">${title(page,tag("第 "+S.day+" 日"))}<div class="pad"><p>${page==="朝野人脉"?"查阅各人有凭据的社会身份，点关联人物可继续追查。":page==="君臣关系"?"态度取自最近收到的判断。传闻可能失实，旧报告也可能过时。":"赏金和调查开支由内库支付。许官须在三十天内实际授职。"} </p><input id="courtQuery" placeholder="姓名、籍贯、官职或态度"></div>
 ${table("姓名 差遣 籍贯 最近判断 查阅",rows())}</section></div>`;
}
function socialPanel(id,x,section,interact=false){
 const z=x.social,p=entry(id),self=id===S.emperor,can=!self&&p.alive&&!S.ended;
 const order=(op,label=op)=>btn(label,'data-order="'+op+'" data-who="'+id+'"',"compact");
 const inquiry=z.reports.filter(r=>!["查阅履历","查账"].includes(r[2]));
 const doc=()=>z.roles.map(([b,role,source,start,stop])=>`<div class="item">${pair(link(b),tag("本人为其"+role))}<small>第 ${start} 日起 · ${source} ${stop==null?"":" · 第 "+stop+" 日止"}</small></div>`).join("")||"暂无可查身份";
 if(section==="人际关系")return `<h3>${self?"御前往来":"对天子的态度 · "+p.loyal}</h3><p>御前已知往来 ${z.events.length} 件，已核身份 ${z.roles.length} 条。</p>
 ${can&&interact?`<h3>恩赏与问责</h3><label>金额（贯） <input id="amount" type="number" min="1" value="1000"></label><p>内库可用 ${num(S.funds.内库)} 贯 · 每令耗时 1 小时</p><div class="filters">${["日常召见","赏赐财物","当众训斥","许官","赏金","借款"].map(k=>order(k,({赏金:"许诺赏金",借款:"出借银钱"})[k]||k)).join("")}</div><small>召见限在京者。许官限文武候补。许官、赏金与借款均约定 30 日，借款到期次日自动尝试收回。</small>`:""}
 <div class="line"></div>${openSocial(id,"社会身份")} ${openSocial(id,"恩怨往事")} ${openSocial(id,"承诺与义务")}${x.debug?'<h3>调试 · 对天子</h3>'+Object.entries(x.debug.axes).map(([k,v])=>pair(k,v)).join(""):""}`;
 if(section==="社会身份")return doc()+'<div class="line"></div>'+btn("查阅宗谱",'data-section="宗谱"',"compact");
 if(section==="恩怨往事")return (x.debug?x.debug.memories.map(m=>`<details><summary>调试 · ${m.claim} · 强度 ${round2(100*m.strength)}%</summary><p>第 ${m.received} 日获知 · ${m.half?m.half+" 日半衰":"终身"} · ${m.source}</p>${Object.entries(m.effects).map(([k,v])=>pair(k,signed(round2(v*m.strength)))).join("")}</details>`).join(""):"")+z.events.map(([d,received,a,b,name,detail,n,proof])=>`<div class="item">${pair(name,tag("第 "+d+" 日"))}<p>${link(a)} → ${link(b)}　${detail} ${n?num(n)+" 贯":""}</p><small>第 ${received} 日获知 · ${proof}</small></div>`).join("")||"尚无已知往事";
 if(section==="政治归属")return `<h3>${p.faction} · ${self?"天子":p.loyal}</h3><p>对君主、皇室、国家、家族、集团及私人恩主分别记录。以下只列已收到的态度判断。</p>${intelligence(inquiry)}${openSocial(id,"已知情报")}${x.debug?`<h3>调试 · 归属与意愿</h3>${x.debug.loyalties.map(([k,b,n])=>pair(k+" · "+(entry(b)?.name||b||"无"),n)).join("")}${Object.entries(x.debug.orders).map(([k,r])=>`<details><summary>${k} · ${r.choice} ${r.score??""}</summary>${Object.entries(r.parts).map(([f,[v,w]])=>pair(f,v+" × "+w+"%")).join("")}${Object.entries(r.context||{}).map(([f,v])=>pair(f,v)).join("")}</details>`).join("")}`:""}`;
 if(section==="承诺与义务")return obligationList(z.terms);
 return `<h3>调查渠道</h3><div class="filters">${can?Object.entries(z.channels).map(([op,[cost,days]])=>order(op,op+" · "+cost+"贯 / "+days+"日")).join(""):""}</div><p>另计往返驿程，每令 1 小时。问政限京中，私访需有人脉，交叉验证需两位独立来源。</p>${intelligence(z.reports)}`;
}

const pages={
 "天下舆图":"M2 5L9 2L16 5L22 2V19L16 22L9 19L2 22ZM9 2V19M16 5V22",
 "御前奏折":"M6 5V21H20V6Q20 3 17 3H5Q2 3 2 6V9H6M6 17H22V19Q22 21 20 21M10 8H16M10 12H15",
 "百官名册":"M8 13A5 5 0 1 0 8 3A5 5 0 1 0 8 13M1 22Q1 15 8 15Q15 15 15 22M16 4Q23 8 16 13M18 16Q23 17 23 22",
 "官职任免":"M2 9L12 2L22 9ZM5 10V18M10 10V18M14 10V18M19 10V18M2 19H22M1 22H23",
 "君臣关系":"M2 5H22L18 20H6ZM7 5L12 1L17 5",
 "朝野人脉":"M12 2L2 19H22ZM12 2V19M2 19L17 10M22 19L7 10",
 "恩赏与问责":"M12 3V21M3 7H21M3 7L1 15H7L3 7M21 7L17 15H23L21 7M6 21H18",
 "情报档案":"M10 3A7 7 0 1 0 10 17A7 7 0 1 0 10 3M15 15L22 22",
 "钱粮财政":"M3 6C3 1 21 1 21 6S3 11 3 6V18C3 23 21 23 21 18V6M3 12C3 17 21 17 21 12",
 "军籍将领":"M12 2L3 5V12Q3 19 12 22Q21 19 21 12V5ZM8 12L11 15L16 9",
 "起居注":"M3 3L11 5L21 3V19L11 21L3 19ZM11 5V21M6 8L8 9M14 9L18 8M14 13L18 12",
 "存档与设置":"M4 3H17L21 7V21H3V3ZM7 3V10H16V3M7 21V14H17V21"
};
const geometry={
 "凉州":[158,107,"27,77 105,54 179,70 217,89 296,76 301,120 248,154 190,145 138,158 78,117 32,110"],
 "雍州":[248,184,"190,145 248,154 301,120 334,146 325,199 291,225 239,214 194,231 170,190"],
 "并州":[360,110,"296,76 338,48 394,62 427,85 413,137 387,167 334,146 301,120"],
 "幽州":[505,55,"394,62 447,28 518,21 565,36 633,13 711,30 689,76 636,83 587,64 543,85 478,68 427,85"],
 "冀州":[470,116,"427,85 478,68 543,85 524,128 485,159 449,151 413,137"],
 "直隶":[359,184,"334,146 387,167 413,137 449,151 412,205 366,221 325,199"],
 "青州":[570,145,"524,128 567,113 630,130 676,115 640,155 581,177 540,176 485,159"],
 "兖州":[475,184,"449,151 485,159 540,176 522,207 477,224 412,205"],
 "豫州":[402,246,"366,221 412,205 477,224 489,269 447,292 385,274 333,259 291,225 325,199"],
 "徐州":[551,226,"540,176 581,177 613,222 585,246 524,274 489,269 477,224 522,207"],
 "益州":[225,300,"194,231 239,214 291,225 333,259 318,319 296,374 256,389 211,354 157,364 128,324 147,269"],
 "荆州":[390,334,"333,259 385,274 447,292 489,269 524,274 479,320 460,384 419,410 351,383 296,374 318,319"],
 "扬州":[548,321,"524,274 585,246 613,222 655,257 631,317 595,355 557,400 510,412 460,384 479,320"]
};
function outline(coords){
 const pts=coords.split(" ").map(p=>p.split(",").map(Number));
 return pts.map(([x,y],i)=>{
   const [a,b]=pts[(i+1)%pts.length];
   let s=x+","+y;
   for(let j=1;j<8;j++){
     let t=j/8,shift=Math.sin((x+a)*2+(y+b)+Math.min(j,8-j)*7)*2.7;
     s+=" "+(x+(a-x)*t+shift)+","+(y+(b-y)*t-shift);
   }
   return s;
 }).join(" ");
}
function atlas(){
 const p=S.provinces[area];
 return `<section class="card">${title("十三州形势",btn(tableMode?"切换舆图":"州情列表","data-map"))}
 ${tableMode?table("州名 人口 驻军 仓粮 民心 治安",regions().map(r=>`<tr><td>${btn(r.province,`data-area="${r.province}"`,"link")}</td><td>${money(r.population)}万</td><td>${money(r.regular)}万</td><td>${money(r.stock)}万</td><td>${r.mood}</td><td>${r.order}</td></tr>`).join("")):`
 <div id="map"><svg viewBox="0 0 750 437" aria-label="中华帝国十三州示意图">
 <defs><filter id="grain"><feTurbulence type="fractalNoise" baseFrequency=".48" numOctaves="3" stitchTiles="stitch"/></filter>
 <pattern id="waves" width="25" height="15" patternUnits="userSpaceOnUse"><path d="M0 7Q6 1 12 7T25 7" stroke="#829f9e" opacity=".2" fill="none"/></pattern></defs>
 <rect width="750" height="437" fill="url(#waves)"/>
 ${regions().map((r,i)=>`<polygon class="land ${area===r.province?"picked":""}" role="button" tabindex="0" aria-label="${r.province}" data-area="${r.province}" points="${outline(geometry[r.province][2])}" fill="${["#d9c69a","#e0d4ac","#cfcca3","#d7c9ad","#c3c5a6","#e3d8bb","#c2cfb0","#dfc6a9","#c5caac","#b4c3ae","#cacaa2","#b5c7a4","#c1c7ac"][i]}"/>`).join("")}
 <g pointer-events="none" fill="none" stroke="#658e92" stroke-width="3" opacity=".72">
 <path d="M96 108Q165 104 212 145T299 132Q308 71 372 82Q411 89 388 167T456 182T543 124"/>
 <path d="M167 265Q177 346 259 324T371 315Q435 302 475 317T613 275L642 284"/>
 </g>
 <g stroke="#53674b" fill="none" opacity=".38" pointer-events="none">${[[65,89],[111,106],[212,100],[190,269],[239,251],[269,340],[308,113],[398,106],[590,46],[421,362],[612,300],[509,365],[273,142]].map(([x,y])=>`<path transform="translate(${x} ${y})" d="M-16 7L-5 -9L1 0L6 -6L16 7M-9 7L-5 -9M1 6L6 -6"/>`).join("")}</g>
 <rect width="750" height="437" filter="url(#grain)" opacity=".12" pointer-events="none"/>
 ${regions().map(r=>{
 const [x,y]=geometry[r.province],c=r.province===area?"#fff5d7":"#263d32";
 return `<g transform="translate(${x} ${y})" fill="${c}" pointer-events="none"><text>${r.province}</text><text class="count" y="18">${money(r.regular)} 万</text>${S.pending.some(a=>a.area===r.province)?'<circle cx="29" cy="-11" r="5" fill="#b4432b" stroke="#fff4cc" stroke-width="1.4"/>':""}${r.province==="直隶"?'<path fill="#a53925" d="M-32 -13l7 7 -7 7 -7 -7Z"/>':""}</g>`}).join("")}
 <text class="sea" x="688" y="231">东海</text>
 <g transform="translate(65 253)" stroke="#587975"><path fill="#587975" d="M0 -27L7 9L0 3L-7 9Z"/><text y="-34" stroke="none" fill="#587975">北</text></g>
 </svg></div><div class="row pad muted" style="padding-block:8px"><span>数字为驻军人数　<span class="bad">●</span> 待批奏折　<span class="bad">◆</span> 长安</span><span>州界示意</span></div>`}
 <div class="region pad">${pair(`<h2>${area}　<small style="display:inline">${p.region}</small></h2>`,link(post(p.seat).actor))}
 ${facts([["户口",money(p.population)+" 万"],["官仓",money(p.stock)+" 万石"],["驻军",money(p.regular)+" 万"],["民心 / 治安",p.mood+" / "+p.order],["年产粮豆",money(p.grain_t)+" 万吨"],["水利增益","+"+p.works+"%"]])}
 ${pair(p.resources.join(" · "),btn("查看州政",`data-region="${area}"`,"compact"))}</div></section>`;
}
function memorials(){
 return `<section class="card">${title("御前奏折",tag("待批 "+S.pending.length,!!S.pending.length))}
 ${S.pending.map(r=>`<button data-paper="${r.id}" class="paper"><div class="row"><strong>${r.title}</strong>${tag(r.urgent?"急奏":"常奏",r.urgent)}</div><small>${r.area}　·　${personName(r.author)}　/　${r.until-S.day} 日后逾期</small></button>`).join("")||'<p class="pad">奏折已清。每季有新奏抵达。</p>'}</section>`;
}
function events(limit){
 return `<section class="card">${title("起居注",limit?navBtn("起居注"):"<small>最近 120 条</small>")}${S.events.slice(0,limit||120).map(r=>`<div class="item"><small>${r.date}</small>${r.text}</div>`).join("")}</section>`;
}
function paper(id){
 const r=S.pending.find(x=>x.id===id);
 if(!r)return;
 show(`<h2>${r.title}</h2><p>${r.office}　${personName(r.author)}　${tag(r.urgent?"急奏":"常奏",r.urgent)}</p>
 <div class="region pad" style="font:19px/1.8 var(--kai)">${r.body}</div><p class="muted">限 ${r.deadline} 前批复，逾期当地民心 −4、皇权 −2。</p>
 ${r.options.map(([name,cost,...v],i)=>`<button class="choice" data-answer="${id}" data-choice="${i}" ${cost>S.funds.国库?"disabled":""}>
 ${pair("<strong>"+name+"</strong>",cost?money(cost)+" 万贯":"不动国库")}<small>${v.map((n,j)=>n?["民心","治安","忠诚","皇权","水利","王府入账"][j]+signed(n):"").filter(Boolean).join("　")}</small></button>`).join("")}`);
}

function regionPage(n){
 const p=S.provinces[n];
 show(`<h2>${n} · 州政</h2><p>${p.region}　${p.resources.join(" · ")}</p>${facts([["民心",p.mood],["治安",p.order],["仓粮",money(p.stock)+" 万石"],["年粮食净余",money(p.net_kg/1000)+" 万吨"],["上月田商税",money(p.last||0)+" 万贯"],["年田赋基准",money(p.tax)+" 万贯"]])}
 ${[p.seat,...p.team].map(id=>`<div class="item row"><strong>${post(id).label}</strong>${link(post(id).actor)}${post(id).locked?tag("世袭"):btn("任免",`data-seat="${id}"`,"compact")}</div>`).join("")}
 ${n==="凉州"?"<p>西凉王世袭罔替，凉州田赋、商税留八成。点击王名查看节制权。</p>":""}
 <small>粮食净余按开局年计算，未分摊军马精料。</small>`);
}
function influence(s){
 if(!s)return "";
 if(s.id==="户部/户部尚书")return "财政改革任务影响全国田赋和商税。岗位出力每提高 4 点，征收系数约增 1 个百分点。";
 if(s.force)return "整军训练影响所部季度士气。岗位出力低于 65 时，士气会下降。";
 if(S.provinces[s.area]){
  if(s.label.endsWith("转运使"))return "转运征解影响本州田赋与商税征收。";
  if(s.label.endsWith("劝农使"))return "督农水利影响本州田赋和税粮。";
  if(s.label.endsWith("刺史"))return "查办贪腐与州都督的巡防守备共同影响季度治安。";
  if(s.label.endsWith("州都督"))return "巡防守备与刺史的查办贪腐共同影响季度治安。";
  return "治理州政与廉洁影响本州税收与季度民心。";
 }
 return "任职决定实权与职贴。此职的专项政务尚未接入自动结算。";
}
let profileRequest=0;
const round2=n=>Number(n.toFixed(2));
const meters=values=>`<div class="facts scales">${Object.entries(values).map(([k,v])=>`<div>${pair(k,"<b>"+v+"</b>")}<meter min="0" max="100" value="${v}"></meter></div>`).join("")}</div>`;
const choose=(items,val)=>items.map(k=>`<option ${k===val?"selected":""}>${k}</option>`).join("");
const statusName=p=>p.alive?p.status:"已故";
const detailSections=["能力","禀赋","性格","健康","日程","任务","成长"];
const relationSections=["人际关系","社会身份","恩怨往事","政治归属","承诺与义务","已知情报"];
const profileSection=(name,section=name,active=false)=>btn(name,
 `type="button" data-section="${section}"${active?' aria-current="page"':''}`,active?"compact current":"compact");

const portraitThumbnail=p=>p.portrait?
 `<img class="portrait-thumb" src="${escapeGenealogy(p.portrait)}" alt="" width="34" height="34" loading="lazy" decoding="async">`:
 `<span class="portrait-thumb portrait-initial" aria-hidden="true">${escapeGenealogy(p.name[0])}</span>`;

function profilePortrait(p,id){
 if(p.portrait)return `<div class="folio-portrait folio-painted" aria-hidden="true">
  <img src="${escapeGenealogy(p.portrait)}" width="320" height="320" alt="" decoding="async"></div>`;
 const type=id===S.emperor?"crown":id===S.prince||p.kind==="武"?"war":"civil";
 const hat=type==="crown"?'<path d="M35 39h92v9H35zM48 48v25m14-25v17m40-17v17m14-17v25" class="folio-gold"/>':
  type==="war"?'<path d="M48 76Q46 42 80 34Q114 42 112 76L102 86H58Z" class="folio-cap"/><path d="M80 35l-3-15q12 4 11 14M51 70h58" class="folio-gold"/>':
  '<path d="M53 71l7-30h42l8 30-15 8H65z" class="folio-cap"/><path d="M55 66Q40 62 30 69m77-3q15-4 24 3" class="folio-gold"/>';
 return `<div class="folio-portrait ${type}" aria-hidden="true"><svg viewBox="0 0 160 160" focusable="false">
 <circle cx="80" cy="72" r="48" class="folio-halo"/><path d="M0 129l27-29 25 22 23-34 35 39 22-24 28 18v39H0z" class="folio-land"/>
 <path d="M21 156Q27 127 59 116h42q32 11 38 40z" class="folio-robe"/>
 <path d="M65 105v15l15 17 15-17v-15" class="folio-skin"/><path d="M54 70q-1 48 26 48t26-48q-12-10-26-10t-26 10z" class="folio-skin"/>
 <path d="M62 84h11m15 0h11m-21 5-2 8h8m-15 5q11 4 22 0" class="folio-face"/>
 <path d="M60 119l20 22 20-22m-52 17h15m34 0h15" class="folio-gold"/>${hat}
 </svg><span>${escapeGenealogy(p.name[0])}</span></div>`;
}
let genealogyMode="lineage";
function hierarchyCard(id,context="",view="总览",current=false,description=""){
 const e=escapeGenealogy,p=entry(id),cls="tree-person"+(current?" tree-current":"");
 if(!p)return `<span class="tree-person tree-vacant"><span>空</span><span><strong>暂无在任</strong><small>${e(context)}</small></span></span>`;
 return btn(`${portraitThumbnail(p)}<span><strong>${e(p.name)}</strong><small>${e(context||label(p))}</small></span>`,
    `type="button" data-person="${e(id)}" data-tree-view="${e(view)}" aria-label="${e(p.name+" · "+(context||label(p)))}"${description?` title="${e(description)}"`:""}`,cls);
}
function lineageTree(id,tree){
 const groups=[-1,0,1].map(n=>tree.nodes.filter(p=>p.generation===n).map(p=>p.id));
 const labels=["上一代","本人及配偶","下一代"], w=174,h=62,gap=29,step=118, margin=72;
 const width=Math.max(2,...groups.map(r=>r.length))*(w+gap)+margin, height=groups.length*step+12;
 const points=new Map();
 groups.forEach((row,i)=>row.forEach((a,j)=>points.set(a,[
    margin+(width-margin-(row.length*(w+gap)-gap))/2+(w+gap)*j,25+i*step
 ])));
 const e=escapeGenealogy;
 const lines=tree.edges.map(edge=>{
   const [a,b]=[points.get(edge.start),points.get(edge.end)];
   if(!a||!b)return "";
   const color={"血缘":"blood","收养":"foster","婚姻":"marital"}[edge.kind];
   if(a[1]===b[1]){
     const [l,r]=a[0]<b[0]?[a,b]:[b,a], y=l[1]+h/2;
     return `<path class="${color}" d="M${l[0]+w} ${y}H${r[0]}"><title>${e(edge.kind+" · "+edge.source)}</title></path>`;
   }
   const [u,v]=a[1]<b[1]?[a,b]:[b,a], x1=u[0]+w/2,x2=v[0]+w/2,
      y1=u[1]+h,y2=v[1], mid=(y2+y1)/2+(edge.kind==="收养"?8:-4);
   return `<path class="${color}" d="M${x1} ${y1}V${mid}H${x2}V${y2}"><title>${e(edge.kind+" · "+edge.source)}</title></path>`;
 }).join("");
 const stage=groups.map((row,i)=>{
    const label=`<span class="tree-tier" style="top:${44+i*step}px">${labels[i]}</span>`;
    if(!row.length)return label+`<span class="tree-unknown" style="left:${margin+(width-margin)/2-60}px;top:${42+i*step}px">${i===0?"父母未载":i===2?"子女未载":"本人未载"}</span>`;
    return label+row.map(a=>{
      const [x,y]=points.get(a);
      return `<div class="tree-position" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px">${hierarchyCard(a,labelForKin(a,id,tree),"宗谱",a===id)}</div>`;
    }).join("");
 }).join("");
 return '<div class="tree-legend"><span class="blood">血缘</span><span class="marital">婚姻</span><span class="foster">收养</span></div>'+
   `<div class="tree-viewport" tabindex="0" aria-label="三代家族树"><div class="tree-stage" style="width:${width}px;height:${height}px">
    <svg class="tree-lines" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" aria-hidden="true">${lines}</svg>
    ${stage}</div></div><p class="muted">点姓名以该人为中心查看三代。只画有凭据且有效的记录；未知不补造。</p>`;
}
function labelForKin(actor,focus,tree){
 const who=entry(actor), title=who?label(who):"";
 if(actor===focus)return title+" · 当前人物";
 const here=tree.edges.filter(r=>(r.start===actor&&r.end===focus)||(r.end===actor&&r.start===focus));
 const types=[...new Set(here.map(r=>r.kind==="婚姻"?"配偶":r.kind+(r.start===actor?"父母":"子女")))];
 return [types.join("、"),title].filter(Boolean).join(" · ");
}
function clanTree(clans,id){
 const e=escapeGenealogy;
 if(!clans.length)return '<p class="tree-unknown-block">未有可查的在籍宗族。不会按同姓补宗籍。</p>';
 return '<div class="tree-viewport clan-viewport" tabindex="0" aria-label="宗籍与房支树">'+clans.map(c=>
   `<details open class="tree-branch"><summary>${e(c.name)} <small>宗族</small></summary><div class="tree-children">`+
   c.groups.map(g=>`<details class="tree-branch" ${g.members.includes(id)?"open":""}><summary>${e(g.name)} <small>${g.members.length} 人</small></summary>
   <div class="tree-card-grid">${g.members.map(a=>hierarchyCard(a,"", "宗谱", a===id)).join("")}</div></details>`).join("")+"</div></details>").join("")+
   '</div><p class="muted">这里只展示登记过的宗籍与房支。不连血缘线；房支未载表示未知。</p>';
}
function genealogyTrees(id,x){
 return `<section class="folio-box tree-box"><div class="folio-title"><h3>家族树</h3><div class="folio-shortcuts" aria-label="宗谱视图">
  ${btn("三代家族树",'type="button" data-gene-tree="lineage"', "compact")}
  ${btn("宗籍与房支",'type="button" data-gene-tree="clans"', "compact")}
 </div></div><div id="genealogyTree">${genealogyMode==="clans"?clanTree(x.clans,id):lineageTree(id,x.family)}</div></section>`;
}
function governmentTree(id,g){
 const e=escapeGenealogy, p=entry(id), a=post(p.post)?.area;
 const officeNodes=items=>items.map(s=>hierarchyCard(s.person,s.title,"政权树",s.person===id)).join("");
 const reportNodes=(rows,upstream=false)=>rows.map(r=>{
   const person=entry(r.person);
   // 来源差遣属于该统属关系中的下级，不一定是当前这张卡片的人。
   const ownTitle=upstream?(person?label(person):""):r.basis;
   return hierarchyCard(r.person,[r.role,ownTitle].filter(Boolean).join(" · "),"政权树",false,
      upstream&&r.basis?"统属依据："+r.basis:"");
 }).join("");
 const reports=`<section class="folio-box tree-box"><h3>当前人物 · 有凭据的直属关系</h3>
   <div class="report-tree"><div><h4>直属上级</h4><div class="tree-card-grid">${reportNodes(g.superiors,true)||'<span class="muted">无在任的已知上级</span>'}</div></div>
   <div><h4>当前人物</h4><div class="tree-card-grid">${hierarchyCard(id,"","政权树",true)}</div></div>
   <div><h4>直属属官与部将</h4><div class="tree-card-grid">${reportNodes(g.reports)||'<span class="muted">无在任的已知直属下级</span>'}</div></div></div>
   <small>此处取现任差遣、军籍记载，不以同州、同僚或任命签发人推断上下级。</small></section>`;
 const provinces=g.territories.map(r=>`<details class="tree-branch" ${a&&(a===r.id||a.startsWith(r.id+"/"))?"open":""}>
    <summary>${e(r.name)} · ${e(r.kind)} <small>${r.counties.length} 郡</small></summary>
    <div class="tree-children"><div class="tree-card-grid">${hierarchyCard(r.head,r.mandate?r.mandate.peer+" · 王府主位":"州级主官","政权树",r.head===id)}</div>
    ${r.mandate?'<p class="muted">世袭封域，非独立属国；西凉军政权来自特别敕授，朝廷可以逐项节制。</p>':""}
    <details class="tree-branch" open><summary>州级差遣 <small>辖区相同不等于直属</small></summary><div class="tree-card-grid">${officeNodes(r.offices)||'<small>暂无差遣记录</small>'}</div></details>
    <details class="tree-branch"><summary>下辖郡域 <small>现有疆区，不是属国</small></summary>
      <div class="tree-children tree-county-list">${r.counties.map(c=>c.offices.length?
      `<details class="tree-branch"><summary>${e(c.name)}</summary><div class="tree-card-grid">${officeNodes(c.offices)}</div></details>`:
      `<div class="tree-area"><strong>${e(c.name)}</strong><small>本局无在册郡级差遣</small></div>`).join("")}</div></details></div></details>`).join("");
 return reports+`<section class="folio-box tree-box"><h3>政权与行政疆域树</h3><p>${e(g.note)}</p>
   <div class="tree-viewport realm-viewport" tabindex="0" aria-label="帝国、州域及郡域">
   <details open class="tree-branch"><summary>${e(g.empire.name)} · 帝国朝廷</summary><div class="tree-children">
   <div class="tree-card-grid">${hierarchyCard(g.empire.ruler,"天子","政权树",g.empire.ruler===id)}</div>
   <details class="tree-branch"><summary>中央与宿卫差遣 <small>${g.central.length} 席</small></summary><div class="tree-card-grid">${officeNodes(g.central)}</div></details>
   ${provinces}</div></details></div></section>`;
}
function authorityPanel(h){
 const e=escapeGenealogy;
 const duties=h.duty.label?`<p><strong>${e(h.duty.label)}</strong> · ${e(h.duty.name||"未接入独立日常任务")}</p>`:"<p>没有现任差遣。</p>";
 const mandate=h.mandate?`<p class="folio-force">${e(h.mandate.peer)} · 世袭爵位；${e(h.mandate.territory)}治权另由特别敕授，受朝廷节制。
   在册${e(h.mandate.troops)} ${num(h.mandate.strength)} 骑 · ${h.mandate.troop_active?"现行统领权":"统领权当前不生效"} ·
   ${h.mandate.staff_active?"现行地方任免权":"地方任免权当前不生效"}</p>`:"";
 const command=h.commands.map(c=>`<div class="item">${pair(e(c.action),tag(c.ready?"天子可办理":"暂不可办理",!c.ready))}
 <p>${e(c.description)}</p>${c.ready?(c.route==="节制"?openSocial(S.prince,"互动","查看西凉王节制"):`<span class="folio-shortcuts">${navBtn(c.route,"前往"+c.route)} ${c.route==="御前奏折"?navBtn("钱粮财政","查看钱粮政务")+profileSection("查宗正案卷","宗谱"):""}</span>`):`<small>${e(c.reason)}</small>`}</div>`).join("");
 const rows=h.appointments.map(t=>`<section class="folio-box tree-box"><div class="folio-title"><h3>${e(t.title)} · ${e(t.mode)}</h3>${tag(e(t.scope))}</div>
    <p>${e(t.description||"以实际任命条目为准。")}</p><small>任命 #${t.id} · 第 ${t.start} 日起 · ${t.issuer?"签发："+e(personName(t.issuer)):"开局在册任命"}</small>
    ${t.rights.map(r=>`<div class="authority-right"><div>${pair(e(r.action),tag(e(r.state),r.state!=="生效"))}<small>${e(r.reason)}</small></div>
    <div><b>${e(r.workflow)}</b><p>${e(r.description)}</p></div></div>`).join("")||'<p class="muted">此位无独立法定权项。</p>'}</section>`).join("");
 const examples=h.examples.map(r=>`<details class="folio-box tree-box"><summary>制度对照：${e(r.title)}</summary><p>${e(r.explanation)}</p>${r.rights.map(a=>pair(e(a.action),tag(e(a.workflow)))).join("")}</details>`).join("");
 return `<section class="folio-box tree-box"><div class="folio-title"><h3>岗位职责</h3>${profileSection("查看政权树","政权树")}</div>
   ${duties}<p>${e(h.duty.description)}</p>${mandate}
   <small>爵位、官资和名衔不等于实权；实权按现任差遣、授权范围与节制令列出。</small></section>
   ${command?`<section class="folio-box tree-box"><h3>我能办理的天子政务</h3>${command}<small>这里是进入已有政务的入口，提交时仍逐案复核时间、目标、库存等条件。</small></section>`:
   '<section class="folio-box tree-box"><h3>此人并非当前玩家</h3><p>下面是人物自己的法定权力，不是可以代其执行的按钮。天子对其可做的事见「互动」。</p></section>'}
   ${rows||'<section class="folio-box tree-box"><h3>现行任命与权力</h3><p class="muted">没有生效的任命记录。仅有爵位、身份或官资不产生普通行政权。</p></section>'}${examples}`;
}

const assetOwner=a=>a==="ZHOU"?"周氏族账":personName(a)+" · 个人私账";
const assetMoney=n=>n===null?"未有已入账记录":num(n)+" 文";
function assetAccount(a){
 if(a.startsWith("转换/已到账个人赏款/"))return assetOwner(a.split("/").pop())+"原往来赏款";
 if(a.startsWith("宗正族账/"))return "周氏族账";
 if(a.startsWith("宗正私账/"))return assetOwner(a.split("/").pop());
 return "非宗正账目";
}
function assetProperty(r){
 const e=escapeGenealogy;
 return `<div class="item">${pair(e(r.description),tag(e(r.category+" · "+r.status),r.status!=="有效"))}
   <p>${e(r.id)} · ${e(assetOwner(r.owner))}${r.business?" · 登记号 "+e(r.business)+" · "+num(r.shares_bp/100)+"%":""}
    ${r.quantity===null?"":" · "+num(r.quantity)+" "+e(r.unit)}</p>
   <small>第 ${r.filed} 日登记 · ${e(r.source)}${r.closed===null?"":" · 第 "+r.closed+" 日核销 · "+e(r.closure)}</small></div>`;
}
function assetLoans(rows){
 const e=escapeGenealogy;
 return rows.map(r=>`<div class="item">
  ${pair(e(r.id+" · "+assetMoney(r.principal)),tag(e(r.status),["逾期","冻结"].includes(r.status)))}
  <p>债权人 ${e(assetOwner(r.creditor))} · 债务人 ${e(assetOwner(r.debtor))}</p>
  <small>第 ${r.opened} 日放款 · 第 ${r.due} 日到期 · 凭据 ${e(r.source)} · 流水 ${e(r.issued)}</small>
  ${r.settled?`<p>第 ${r.end_day} 日结清 · 付款：${e(assetOwner(r.payer))} · 流水 ${e(r.settled)}</p>`:""}
  ${r.reason?`<p class="muted">${e(r.reason)}</p>`:""}
  ${r.guarantee_id?`<div class="asset-guarantee"><strong>担保 ${e(r.guarantee_id)} · ${e(r.guarantee_status)}</strong>
   <p>${e(assetOwner(r.guarantor))} · ${assetMoney(r.guarantee_amount)} · 第 ${r.guarantee_due} 日到期</p>
   <small>第 ${r.guarantee_opened} 日登记 · ${e(r.guarantee_source)}${r.guarantee_end===null?"":" · 第 "+r.guarantee_end+" 日终结"}${r.guarantee_movement?" · 代偿流水 "+e(r.guarantee_movement):""}</small></div>`:""}
 </div>`).join("")||'<p class="muted">没有可查的已申报借据。</p>';
}
function assetBook(book, title){
 const e=escapeGenealogy;
 const holdings=book.properties.filter(r=>r.category!=="商号份额").map(assetProperty).join("");
 const shares=book.properties.filter(r=>r.category==="商号份额").map(assetProperty).join("");
 const records=book.movements.map(r=>`<div class="item">${pair(e(r.direction+" "+assetMoney(r.amount)),tag(e(r.id)))}
  <p>${e(assetAccount(r.source))} → ${e(assetAccount(r.dest))}</p>
  <small>第 ${r.day} 日 · ${e(r.kind)} · ${e(r.evidence)}</small></div>`).join("");
 return `<section class="folio-box tree-box"><div class="folio-title"><h3>${title}</h3>
  ${tag(book.cash===null?"现金未见入账":assetMoney(book.cash))}</div>
  <p class="muted">这里只是已入账、可核对的钱，不代表身家。登记田契或份额不增加现金。</p>
  <details open><summary>已申报财产</summary>${holdings||'<p class="muted">没有已申报凭据；不是一无所有。</p>'}</details>
  <details ${shares?"open":""}><summary>共同商号份额</summary>${shares||'<p class="muted">未见已申报商号份额。</p>'}</details>
  <details ${book.loans.length?"open":""}><summary>债权、债务与担保</summary>${assetLoans(book.loans)}</details>
  <details ${records?"open":""}><summary>钱粮流水</summary>${records||'<p class="muted">没有已入账现金流水。</p>'}</details></section>`;
}
function assetPanel(data,id){
 const e=escapeGenealogy;
 if(!data.available)return '<section class="folio-box"><h3>宗正资产簿</h3><p>本案无已登记宗籍授权，不能打开他人私账。</p></section>';
 const unique=(rows=>[...new Map(rows.map(r=>[r.id,r])).values()]);
 const deeds=unique([...data.personal.properties,...data.clan.properties]).filter(r=>r.status==="有效");
 const loans=unique([...data.personal.loans,...data.clan.loans]).filter(r=>
   ["有效","逾期"].includes(r.status)&&[r.creditor,r.debtor].some(a=>a===id||a==="ZHOU"));
 const holderOpts=["ZHOU",...data.candidates].map(a=>'<option value="'+e(a)+'">'+e(assetOwner(a))+'</option>').join("");
 const options=["登记财产",...(deeds.length?["核销财产"]:[]),...(data.receipts.length?["划入赏款"]:[]),"缴入族产","订立借据",...(loans.length?["办理还款"]:[])];
 const input=(name, label, attrs)=>`<label data-asset-field="${name}">${label} <input name="${name}" ${attrs}></label>`;
 const select=(name,label,opts)=>`<label data-asset-field="${name}">${label} <select name="${name}">${opts}</select></label>`;
 const opt=(value,label)=>'<option value="'+e(value)+'">'+e(label)+'</option>';
 const form=data.can_register?`<form id="assetForm" class="family-form asset-form">
   <label>办理 <select name="op">${options.map(a=>opt(a,a)).join("")}</select></label>
   ${select("category","资产分类",["私产","族产","商号份额"].map(a=>opt(a,a)).join(""))}
   ${select("share_owner","持份主体",opt(id,assetOwner(id))+opt("ZHOU",assetOwner("ZHOU")))}
   ${input("description","财物或商号名",'maxlength="96"')}
   ${input("quantity","登记数量（可空）",'type="number" min="1" max="1000000000"')}
   ${input("unit","登记单位（如亩、间）",'maxlength="12"')}
   ${input("business","商号登记号",'maxlength="40"')}
   ${input("share_percent","登记份额（%）",'type="number" min="0.01" max="100" step="0.01"')}
   ${select("property_ref","财产记录",deeds.map(r=>opt(r.id,r.id+" · "+r.description)).join(""))}
   ${select("receipt","已到账原赏款",data.receipts.map(r=>opt(r.id,r.id+" · "+assetMoney(r.amount)+" · 第 "+r.received+" 日收到")).join(""))}
   ${select("creditor","债权人",holderOpts)}
   ${select("debtor","债务人",holderOpts)}
   ${input("amount","金额／本金（文）",'type="number" min="1" max="1000000000"')}
   ${input("days","期限（日）",'type="number" min="1" max="365" value="30"')}
   ${select("guarantor","担保主体",opt("","无担保")+holderOpts)}
   ${input("guarantee_evidence","独立担保凭据",'maxlength="96"')}
   <label data-asset-field="guarantee_attested" class="family-attest"><input type="checkbox" name="guarantee_attested"> 已核验担保方同意到期足额代偿</label>
   ${select("loan_ref","办理归还的借据",loans.map(r=>opt(r.id,r.id+" · "+assetOwner(r.debtor)+" · "+assetMoney(r.principal))).join(""))}
   <label>已核验凭据 <input name="evidence" minlength="3" maxlength="96" required placeholder="案卷编号或契书凭据"></label>
   <label class="family-attest"><input type="checkbox" name="attested" required> 已核验当事人同意、族账代表权限与凭据</label>
   <button type="submit" class="jade">登记并入簿</button>
   <small>借据只涉及周氏宗族或成年宗室，按无息本金登记。到期自动校验，余额不足不调用任何公帑。现金划入只认已收到、未记入且仍有全额余额的本人赏款。没有待划入赏款时，可在其「互动」通过现有恩赏政务先实付。</small>
  </form>`:"<p class='muted'>此案只能查阅。新登记须有在世成年宗室与天子合法权限。</p>";
 return `<section class="folio-box tree-box"><div class="folio-title"><h3>宗正资产簿</h3>${profileSection("返回宗谱","宗谱")}</div>
 <p>只列授权申报的凭据与宗正账，不读取其他私人往来。国库、内库、军需与王府公帑均不入私账。</p>${form}</section>`+
 assetBook(data.personal,"本人已申报私产")+assetBook(data.clan,"已申报周氏族产");
}
function wireAssets(id){
 const form=$("assetForm");
 if(!form)return;
 const f=form.elements;
 f.debtor.value=id;
 const required=new Set(["description","business","share_percent","property_ref","receipt","creditor","debtor","amount","days","guarantee_evidence","guarantee_attested","loan_ref"]);
 const fields=[...form.querySelectorAll("[data-asset-field]")];
 const refresh=()=>{
   const op=f.op.value, cat=f.category.value;
   const show={
    "登记财产":["category","description",...(cat==="商号份额"?["share_owner","business","share_percent"]:["quantity","unit"])],
    "核销财产":["property_ref"],"划入赏款":["receipt"],"缴入族产":["amount"],
    "订立借据":["creditor","debtor","amount","days","guarantor",...(f.guarantor.value?["guarantee_evidence","guarantee_attested"]:[])],
    "办理还款":["loan_ref"]}[op]||[];
   fields.forEach(el=>{
     const key=el.dataset.assetField,on=show.includes(key),ctrl=f[key];el.hidden=!on;ctrl.disabled=!on;ctrl.required=on&&required.has(key);
   });
 };
 f.op.onchange=f.category.onchange=f.guarantor.onchange=refresh;refresh();
 form.onsubmit=async ev=>{
   ev.preventDefault();
   const action={kind:"assets",actor:id,op:f.op.value,evidence:f.evidence.value,attested:f.attested.checked};
   if(action.op==="登记财产"){
      action.category=f.category.value;
      action.owner=action.category==="族产"?"ZHOU":action.category==="商号份额"?f.share_owner.value:id;
      action.description=f.description.value;
      if(action.category==="商号份额"){
          action.business=f.business.value;action.shares_bp=Math.round(Number(f.share_percent.value)*100);
      }else if(f.quantity.value||f.unit.value){
          action.quantity=Number(f.quantity.value);action.unit=f.unit.value;
      }
   }
   if(action.op==="核销财产")action.ref=f.property_ref.value;
   if(action.op==="划入赏款")action.receipt=f.receipt.value;
   if(action.op==="缴入族产"||action.op==="订立借据")action.amount=Number(f.amount.value);
   if(action.op==="订立借据"){
     action.creditor=f.creditor.value;action.debtor=f.debtor.value;action.days=Number(f.days.value);
     action.guarantor=f.guarantor.value;action.guarantee_evidence=f.guarantee_evidence.value;
     action.guarantee_attested=f.guarantee_attested.checked;
   }
   if(action.op==="办理还款")action.ref=f.loan_ref.value;
   await act(action);await profile(id,"宗正资产簿");
 };
}

function profileOverview(id,p,s,x){
 const e=escapeGenealogy;
 const king=id===S.prince;
 const active=p.alive&&p.status!=="失能";
 const rights=x.hierarchy.authority.appointments.flatMap(t=>t.rights).map(k=>
   tag(e(k.action)+(k.state==="生效"?"":" · "+e(k.state)),k.state!=="生效")).join(" ");
 const troop=S.troops.find(t=>t.seat===p.post);
 const force=king?(!active?"西凉铁骑 · 暂停履职":S.king.includes("统领西凉铁骑")?
  "西凉铁骑 · 八千骑，分属河西军与镇羌军":"西凉铁骑 · 朝廷已节制直接统领权"):
  troop?`${e(troop.name)} · 在编 ${num(troop.strength)} 人`:"";
 const roles=x.social.roles.filter(([peer,,,start,stop])=>entry(peer)&&start<=x.day&&(stop==null||stop>x.day));
 const relationGroup=(title,items,elseText)=>{
   const unique=new Map();
   for(const [peer,role] of items)if(!unique.has(peer))unique.set(peer,role);
   return `<div class="folio-relgroup"><h4>${title}</h4><div class="folio-people">${[...unique].slice(0,4).map(([peer,role])=>{
       const who=entry(peer);
       return btn(`${portraitThumbnail(who)}<div><strong>${e(who.name)}</strong><small>${e(role)} · ${e(label(who))}</small></div>`,
         `type="button" data-person="${e(peer)}"`, "folio-person");
     }).join("")||`<p class="muted">${elseText}</p>`}</div></div>`;
 };
 const kinTypes=["宗亲","族人","父","母","子","女","祖","孙","夫","妻"];
 const genealogy=x.genealogy;
 const registeredKin=[...genealogy.relatives.filter(r=>r.stop==null).map(r=>[r.parent===id?r.child:r.parent,
   r.kind+(r.parent===id?"子女":"父母")]),...genealogy.marriages.filter(r=>r.stop==null)
    .map(r=>[r.spouse_a===id?r.spouse_b:r.spouse_a,"配偶"])].filter(([peer])=>entry(peer));
 const kin=[...registeredKin,...roles.filter(([,role])=>kinTypes.includes(role))
   .map(([peer,role])=>[peer,["宗亲","族人"].includes(role)?role:"宗族往来"])];
 const staff=roles.filter(([,role])=>["上官","主将","幕主"].includes(role)).map(([peer,r])=>[peer,({上官:"属官",主将:"部将",幕主:"幕僚"})[r]]);
 const hasClose=new Set([...kin,...staff].map(([peer])=>peer));
 const peers=roles.filter(([peer,role])=>!hasClose.has(peer)&&role!=="同乡").map(([peer,role])=>[peer,
   ({上官:"属官",下属:"上司",部将:"主将",故吏:"旧主",旧主:"故吏",幕僚:"幕主",举主:"被举者",被举者:"举主"})[role]||role]);
 const docket=x.social.events.slice(0,2).map(([d,,a,b,what,note])=>
   `<li><small>第 ${d} 日</small><strong>${e(what)}</strong><span>${link(a)} → ${link(b)}</span>${note?`<p>${e(note)}</p>`:""}</li>`).join("");
 return `<div class="folio-summary">
  <section class="folio-box"><div class="folio-title"><h3>实权与差遣</h3>${profileSection("权责详情","权责")}</div>
   <p class="folio-duty">${e(s?.label||"无现任差遣")}</p>
   ${king?'<small>王爵世袭 · 朝廷保留节制权</small>':""}
   <div class="folio-rights">${rights||'<span class="muted">无可查权项</span>'}</div>
   ${force?`<p class="folio-force">${force}</p>`:""}
   <p class="muted">${e(influence(s))}</p></section>
  <section class="folio-box"><div class="folio-title"><h3>御前所知</h3></div>
   <dl class="folio-record"><dt>对天子态度</dt><dd>${e(id===S.emperor?"本君":p.loyal)}</dd>
   <dt>官资</dt><dd>${e(grade(p))}</dd><dt>年化俸给</dt><dd>${num(p.pay/1000)} 贯 · ${num(p.rice)} 石</dd></dl>
   <small>态度只取已收情报，未探明不等于不忠。</small></section>
  <section class="folio-box folio-wide"><div class="folio-title"><h3>他身边的人</h3>
    <div class="folio-shortcuts">${profileSection("查看家族树","宗谱")}${profileSection("查看政权树","政权树")}${profileSection("查关系","关系")}</div></div>
   <div class="folio-network">
    ${relationGroup("宗亲与家属",kin,"无已知宗亲或家属")}
    ${relationGroup("属官与部将",staff,"无可查直属关系")}
    ${relationGroup("其他往来",peers,"无其他已核往来")}</div></section>
  <section class="folio-box folio-wide"><div class="folio-title"><h3>最近往事</h3>${profileSection("查看往事","恩怨往事")}</div>
   ${docket?`<ol class="folio-events">${docket}</ol>`:'<p class="muted">暂无可核实的往事。</p>'}</section></div>`;
}
function profileInteractions(id,p,s,x){
 const king=id===S.prince;
 return `<div class="folio-summary"><section class="folio-box folio-wide"><h3>任免与节制</h3>
 ${p.alive&&!S.ended&&s&&!s.locked?
  `${btn("调整任职",`data-seat="${s.id}"`,"jade")} ${btn("晋升官资",`data-up="${id}"`)}`:""}
 ${king&&p.alive&&!S.ended&&s?
  `<p>朝廷保留节制权。变更权项会写入当前进度。</p><div class="filters">${s.rights.map(r=>btn((S.king.includes(r)?"节制":"恢复")+r,`data-right="${r}"`,"compact")).join("")}</div>`:
  p.alive&&s&&!s.locked?"":"<p class='muted'>当前无可用的任免或节制操作。</p>"}
 </section><section class="folio-box folio-wide">${socialPanel(id,x,"人际关系",true)}</section></div>`;
}

async function profile(id,section="总览",task=""){
 pause();
 const request=++profileRequest;
 const p=entry(id);
 if(!p)return;
 const s=post(p.post);
 let x;
 try{
   const res=await fetch("/character?"+new URLSearchParams({id,task,debug:debugView?"1":"0"}));
   x=await res.json();
   if(!res.ok)throw Error(x.error);
 }catch(err){notify(err.message);return}
 if(request!==profileRequest)return;
 const page=section==="宗正资产簿"?"宗谱":section==="权责"?"总览":["总览","宗谱","履历","互动"].includes(section)?section:detailSections.includes(section)||section==="详情"?"详情":"关系";
 const view=section==="详情"?"能力":section==="关系"?"社会身份":section;
 const primary=["总览","关系","宗谱","履历","详情","互动"];
 const secondary=page==="关系"?[...relationSections,"政权树"]:page==="详情"?detailSections:[];
 const e=escapeGenealogy;
 let body="";
 section=view;
 if(section==="总览")body=profileOverview(id,p,s,x);
 else if(section==="互动")body=profileInteractions(id,p,s,x);
 else if(section==="宗谱")body=(x.assets.available?`<div class="folio-shortcuts asset-entry">${profileSection("查看宗正资产簿","宗正资产簿")}</div>`:"")+genealogyPanel(id,x.genealogy,x.hierarchy);
 else if(section==="宗正资产簿")body=assetPanel(x.assets,id);
 else if(section==="政权树")body=governmentTree(id,x.hierarchy.government);
 else if(section==="权责")body=authorityPanel(x.hierarchy.authority);
 else if(socialTabs.includes(section))body=socialPanel(id,x,section);
 else if(!debugView&&id!==S.emperor&&["性格","成长","禀赋"].includes(section))body="<p>尚无可靠的个人记录。</p>"+openSocial(id,"已知情报");
 else if(section==="禀赋"){
   body="<h3>先天禀赋</h3>"+meters(x.apt)+"<p>每项技能关联三项禀赋，影响潜力与学习速度。记忆影响遗忘，体质影响恢复，意志影响承压。</p>";
 }else if(section==="能力"){
   const categories=[...new Set(Object.values(x.skills).map(s=>s.group))];
   body=`<div class="filters">${categories.map(g=>btn(g,`data-category="${g}"`,"compact")).join("")}</div><div id="skills"></div>
   <small>有效能力随熟练度、年龄、身体、特质和伤残变化。潜力越接近，进步越慢。</small>`;
 }else if(section==="性格"){
   body=`<h3>${p.trait}　·　${id===S.emperor?"天子":"对天子态度 "+p.loyal}</h3>${meters(x.personality)}
   <small>忠诚倾向是长期性格，实际忠诚受获知事件及记忆衰减影响。以下是偏好接口的输出，尚未接入自主决策。</small>
   <details><summary>行为偏好</summary>${meters(x.preferences)}</details>
   <h3>人物特质</h3>${Object.entries(x.traits).map(([k,t])=>`<p>${tag(e(k))}　${e(t.target)} ${signed(t.delta)}　<small>${e(t.source)} · ${e(t.rule)}${t.expires?" · 剩 "+(t.expires-x.day)+" 日":""}</small></p>`).join("")||"<p>暂无已知特质</p>"}`;
 }else if(section==="健康"){
   let b=x.body;
   body=`<h3>${x.stage} · ${statusName(p)}　岁内第 ${x.birthday} 日生</h3>
   ${meters({健康:b.health,精力:b.energy,疲劳:b.fatigue,压力:b.stress,营养:b.nutrition})}
   <p>心智能力系数 ${round2(x.modifiers[0])}　体力能力系数 ${round2(x.modifiers[1])}</p>
   <h3>伤病记录</h3>${Object.entries(x.conditions).map(([name,c])=>`<p>${name} · ${c.part} · ${c.remaining<0?"长期":c.remaining+" 日后复查"}</p>`).join("")||"<p>当前无伤病</p>"}
   <small>当前身体结算至第 ${x.as_of} 日。天子与伤病者逐日更新，其他人按旬汇总。失能时暂停履职，死亡后交还印信。</small>`;
 }else if(section==="日程"){
   let h=x.schedule;
   body=`<p>驻地　${x.location}　·　日常实务　${x.duty||"待职"}　·　今日已用公务 ${x.spent} 小时</p>
   <form id="schedule"><div class="facts">${Object.entries({sleep:"睡眠",work:"公务 / 经营",study:"研读",training:"武艺训练",private:"起居与休闲"}).map(([k,n])=>`<label>${n}<input name="${k}" type="number" value="${h[k]}" min="${k==="private"?2:k==="work"?x.spent:0}" max="24" required></label>`).join("")}</div>
   <div class="filters"><label>研读 <select name="subject">${choose(Object.keys(x.skills),h.subject)}</select></label>
   <label>操练 <select name="drill">${choose(Object.keys(x.skills).filter(n=>x.skills[n].group==="武艺"),h.drill)}</select></label></div>
   <div class="row"><strong id="total"></strong><button class="jade" type="submit" id="applyPlan">应用日程</button></div></form>
   <p class="muted">每日共 24 小时，起居至少 2 小时。公务不足 8 小时会降低岗位出力。无实务者不获任职经验。长期透支可能失能。</p>
   ${table("截至日 天数 公务 研读 操练 休息",x.activity.slice(-6).reverse().map(row=>"<tr>"+row.map(v=>"<td>"+v+"</td>").join("")+"</tr>").join(""))}`;
 }else if(section==="任务"){
   const a=x.task;
   body=`<div class="row"><select id="taskName">${choose(x.tasks,a.task)}</select>${tag(a.task===x.duty?"本人实务":"能力试算")}</div>
   ${facts([["综合能力",a.score],["任务难度",a.difficulty],["能力余量",a.available?signed(a.margin):"失能"]])}
   ${table("技能 有效值 权重 贡献",Object.entries(a.parts).map(([k,v])=>`<tr><td>${k}</td><td>${v.effective}</td><td>${v.weight}%</td><td>${round2(v.effective*v.weight/100)}</td></tr>`).join(""))}
   <p>${!debugView&&id!==S.emperor?"估算，未计隐藏特质":"特质修正 "+signed(a.bonus)}　协助 ${a.team}　信息损失 ${a.information}　阻力 ${a.resistance}　扰动 ${a.roll}</p>
   <small>试算不授予权限，不发放经验。月结还会按公务时长折算岗位出力。未开放的战争、商贸等任务仅可试算。</small>`;
 }else if(section==="成长"){
   body=`<p>按实际投入结算，保留最近 144 条。调任、改日程时结清此前的实践。</p>`+
   table("日 技能 来源 工时 经验 成长",x.xp_log.slice().reverse().map(([day,k,src,h,xp,d])=>`<tr><td>${day}</td><td>${k}</td><td>${src}</td><td>${h}</td><td>${xp}</td><td>+${d}</td></tr>`).join("")||'<tr><td colspan="6">尚无结算。推进一月至月结。</td></tr>');
 }else{
   body="<h3>官历</h3>"+p.career.slice().reverse().map(c=>"<p>"+c+"</p>").join("")+"<div class='line'></div><h3>生平</h3>"+x.life.slice().reverse().map(([day,text])=>`<p>第 ${day} 日　${text}</p>`).join("");
 }
 const affiliation=x.genealogy.memberships.filter(r=>r.stop==null).map(r=>r.clan).filter((c,i,a)=>a.indexOf(c)===i).join("、");
 show(`<article id="dossier" aria-labelledby="folio-name">
 <div class="folio-header">${profilePortrait(p,id)}<div class="folio-identity">
   <small>景和朝 · 人物档案</small><h2 id="folio-name">${e(p.name)}</h2>
   <div class="folio-rank">${e(label(p))} ${tag(e(statusName(p)),!p.alive||p.status==="失能")}</div>
   <p>${e(p.sex)} · ${e(p.age)} 岁 · ${e(p.home)} · ${e(p.origin)}${affiliation?" · "+e(affiliation):""}</p>
   ${debugView?tag("调试视图 · 人物真值",true):""}
 </div></div>
 <div class="folio-tabs" role="group" aria-label="人物档案主分类">${primary.map(g=>profileSection(g,g,g===page)).join("")}</div>
 ${secondary.length?`<div class="folio-subtabs" role="group" aria-label="人物档案细目">${secondary.map(g=>profileSection(g,g,g===section)).join("")}</div>`:""}
 <div class="folio-page">${body}</div>
 ${returnSeat?btn("返回候选名单",`data-seat="${returnSeat}"`,"compact"):""}</article>`);
 const dossier=$("dossier");
 dossier.querySelectorAll("[data-section]").forEach(b=>b.onclick=()=>profile(id,b.dataset.section));
 dossier.querySelector(".folio-tabs [aria-current]")?.focus({preventScroll:true});
 if($("skills")){
   const display=g=>{
     document.querySelectorAll("[data-category]").forEach(b=>b.classList.toggle("active",b.dataset.category===g));
     $("skills").innerHTML=table("技能 基础 有效 潜力 熟练 累计经验 关联禀赋",Object.entries(x.skills).filter(([k,v])=>v.group===g).map(([k,v])=>`<tr><td>${k}</td><td>${round2(v.base)}</td><td class="good"><b>${v.effective}</b></td><td>${round2(v.potential)}</td><td>${round2(v.proficiency)}</td><td>${!debugView&&id!==S.emperor?"—":round2(v.experience)}</td><td>${v.deps.join(" · ")}</td></tr>`).join(""));
   };
   document.querySelectorAll("[data-category]").forEach(b=>b.onclick=()=>display(b.dataset.category));
   display("行政");
 }
 if($("taskName"))$("taskName").onchange=e=>profile(id,"任务",e.target.value);
 wireAssets(id);
 if($("genealogyTree")){
   const modes=[...dossier.querySelectorAll("[data-gene-tree]")];
   const chooseMode=mode=>{
     genealogyMode=mode;
     modes.forEach(b=>{b.classList.toggle("current",mode===b.dataset.geneTree);b.setAttribute("aria-pressed",String(mode===b.dataset.geneTree))});
     $("genealogyTree").innerHTML=mode==="clans"?clanTree(x.hierarchy.clans,id):lineageTree(id,x.hierarchy.family);
   };
   modes.forEach(b=>b.onclick=()=>chooseMode(b.dataset.geneTree));
   chooseMode(genealogyMode);
 }
 if($("familyForm")){
   const form=$("familyForm"), other=form.elements.other, op=form.elements.op;
   const sync=()=>{
     const birth=op.value==="出生"; $("familyOther").hidden=birth; other.disabled=birth;
     other.innerHTML='<option value="">请选择人物</option>'+roster().filter(q=>q.id!==id&&q.alive&&
       q.age>=(op.value==="收养"?Math.max(25,p.age+18):18)&&
       (op.value!=="婚姻"||q.sex!==p.sex)).map(q=>`<option value="${e(q.id)}">${e(q.name)} · ${e(q.age)}岁 · ${e(q.home)}</option>`).join("");
   };
   op.onchange=sync;sync();
   form.onsubmit=async event=>{
     event.preventDefault();
     await act({kind:"family",op:op.value,actor:id,other:other.disabled?null:other.value,
       evidence:form.elements.evidence.value,attested:form.elements.attested.checked});
     await profile(id,"宗谱");
   };
 }
 if($("schedule")){
   const form=$("schedule");
   form.oninput=()=>{
     let n=sum([...form.querySelectorAll("input")],i=>Number(i.value));
     $("total").textContent="每日 "+n+" / 24 小时";
     $("applyPlan").disabled=n!==24||!p.alive||S.ended;
   };
   form.oninput();
   form.onsubmit=e=>{
     e.preventDefault();
     const plan=Object.fromEntries(new FormData(form));
     form.querySelectorAll("input").forEach(i=>plan[i.name]=Number(i.value));
     act({kind:"schedule",actor:id,plan});
   };
 }
}
async function appoint(id){
 pause();
 const s=post(id);
 returnSeat=null;
 if(s.locked&&!s.actor)return notify("王位暂缺，不能普通任免");
 if(s.locked)return profile(s.actor);
 let fit;
 try{fit=await (await fetch("/candidates?seat="+encodeURIComponent(id))).json()}
 catch(e){notify(e.message);return}
 const candidates=roster().filter(p=>p.alive&&p.status!=="失能"&&!p.post&&p.kind===s.kind).sort((a,b)=>fit[b.id]-fit[a.id]);
 show(`<h2>${s.label}</h2><p>职品 ${S.grades[s.grade]}　·　${s.rights.join("、")}</p>
 <p class="muted">${influence(s)}</p><div class="region pad row">现任　${personName(s.actor)}${s.actor?btn("免职",`data-dismiss="${id}"`,"compact"):""}</div>
 <p>候补按「${s.task}」预计出力排序，已计入身体状态与日程。改授时原任转候补，收到消息后依个人性格与经历反应。</p>
 ${table("候补 官资 出力 组织 财政 统御 廉洁 态度 任命",candidates.map(p=>`<tr><td>${btn(p.name,`data-candidate="${p.id}"`,"link")}</td><td>${grade(p)}</td><td><b class="good">${fit[p.id]}</b></td><td>${p.admin}</td><td>${p.finance}</td><td>${p.war}</td><td>${p.virtue}</td><td>${p.loyal}</td><td>${btn("授职",`data-hire="${id}" data-actor="${p.id}"`,"jade compact")}</td></tr>`).join(""))}`);
}
const isRoster=()=>page==="百官名册";
function searchResults(){
 const match=s=>s.includes(query.trim());
 if(isRoster()){
 const rows=roster().filter(p=>match([p.name,p.home,p.faction,label(p)].join(" "))&&(tab==="全部"||p.kind===tab||tab==="候补"&&p.alive&&p.grade&&!p.post));
 return table("姓名 身份 官资 现任差遣 状态 派系 组织 财政 统御 态度",rows.map(p=>`<tr data-person="${p.id}"><td><span class="roster-identity">${portraitThumbnail(p)}<strong class="good">${escapeGenealogy(p.name)}</strong></span></td><td>${p.kind}</td><td>${grade(p)}</td><td>${label(p)}</td><td>${statusName(p)}</td><td>${p.faction}</td><td>${p.admin}</td><td>${p.finance}</td><td>${p.war}</td><td>${p.loyal}</td></tr>`).join("")||'<tr><td colspan="9">查无此人</td></tr>');
 }
 const seats=Object.values(S.posts).filter(s=>match(s.label+personName(s.actor))&&(tab==="全部"||tab==="空缺"&&!s.actor||tab==="州府"&&S.provinces[s.area]||tab==="中枢"&&s.area==="全国"&&!s.force||tab==="军职"&&s.force));
 return table("差遣 职品 现任 官资 法定权项 操作",seats.map(s=>`<tr><td>${s.label}</td><td>${s.locked?"超品":S.grades[s.grade]}</td><td>${link(s.actor)}</td><td>${s.actor?grade(entry(s.actor)):"—"}</td><td>${s.rights.join("、")}</td><td>${s.locked?tag("专属"):btn("任免",`data-seat="${s.id}"`,"jade compact")}</td></tr>`).join("")||'<tr><td colspan="6">没有符合条件的官职</td></tr>');
}
function personnel(){
 return `<section class="card">${title(isRoster()?"人物档案 · "+roster().length+" 人":"官缺与任命",isRoster()?"点击姓名查阅履历":"调任现职者，先卸任原职")}
 <div class="pad filters"><input id="query" placeholder="搜索姓名或差遣" autocomplete="off">
 ${(isRoster()?["全部","文","武","宗室","世家","商贾","候补"]:["全部","中枢","州府","军职","空缺"]).map(t=>btn(t,`data-tab="${t}"`,t===tab?"active":"")).join("")}</div>
 <div id="results">${searchResults()}</div></section>`;
}
function finance(){
 const b=S.books[0];
 return `<div class="stack"><div class="grid"><section class="card">${title("各库现钱","单位 · 万贯")}<div class="pad">
 ${facts(Object.entries(S.funds).map(([k,v])=>[k,money(v)]).concat([["累计欠付",money(S.arrears)]]))}
 <p>本月售粮收入 ${money(S.sales)} 万贯，奏折净支出 ${money(S.extra)} 万贯。</p>
 ${btn("内库拨补 100 万贯","data-transfer","compact")}
 <p><select id="sellarea">${regions().filter(p=>p.province!=="凉州"&&p.stock>=1000000).map(p=>`<option value="${p.province}">${p.province} · ${money(p.stock)} 万石</option>`).join("")}</select> ${btn("售粮 100 万石","data-sell","compact")}</p>
 <small>每笔收入 90 万贯，民心 −3，每月最多两笔。王府仓粮不参与。</small>
 </div></section><section class="card">${title("赋税与度支",link(post("户部/户部尚书").actor))}<div class="pad">
 <div class="filters">${["轻徭","常赋","加征"].map(t=>btn(t,`data-policy="${t}"`,S.policy===t?"active":"")).join("")}</div><p>轻徭与加征分别使田商税率系数减、增 6 个百分点，季度民心相应增、减 2 点。户部尚书的财政改革出力影响全国征收效率。</p>
 <p>${btn("任免户部尚书",'data-seat="户部/户部尚书"',"jade compact")}</p>
 <small>月结按合并预算摊付，实收含王府留用，俸饷已含在内。内库拨补和王府补贴属内部划拨。国库与地方余额不足时结转欠款。</small>
 </div></section></div>
 <section class="card">${title("月度收支", "万贯 / 万石 · 最近两年")}${!b?'<div class="pad">推进到下月，查看首张月报。</div>':table("月份 税收 王府留用 军费应付 常费应付 实付 额外支出 售粮收入 合并净额 欠付 入粮 出粮",S.books.map(r=>`<tr><td>${r.month}</td>${["income","royal","military","expense","paid","extra","sales","net","arrears","rice","grain"].map(k=>`<td class="${r[k]<0?"bad":""}">${money(r[k])}</td>`).join("")}</tr>`).join(""))}</section></div>`;
}
function army(){
 const troops=S.troops.filter(u=>branch==="全部"||u.branch===branch);
 return `<section class="card">${title("全国军籍", "常备军 "+money(S.army.regular)+" 万人")}<div class="pad">
 ${facts([["军马",money(S.army.mounts)+" 万匹"],["年军费",num(S.army.budget_wan_guan)+" 万贯"],["年军粮",money(S.army.ration_kg/1000)+" 万吨"]])}
 <p>西凉铁骑八千，分属河西军与镇羌军，已计入边军。主将军事能力影响季度士气。</p>
 <div class="filters">${["全部","禁军","中央军","边军","水师"].map(t=>btn(t,`data-branch="${t}"`,t===branch?"active":"")).join("")}</div>
 <small>下列为主要番号，地方兵仅计入驻军总数。此版可任将，尚未开放作战。</small></div>
 ${table("番号 军种 在编 主将 士气 职掌 任命",troops.map(u=>`<tr><td>${u.name}</td><td>${u.branch}</td><td>${num(u.strength)}</td><td>${link(post(u.seat).actor)}</td><td>${u.morale}</td><td>${u.mission}</td><td>${btn("任将",`data-seat="${u.seat}"`,"compact")}</td></tr>`).join(""))}</section>`;
}
function saves(){
 return `<div class="grid"><section class="card">${title("本机存档","每次操作自动保存")}
 ${["auto","1","2","3"].map(k=>`<div class="item row"><div><h3>${k==="auto"?"自动存档":"存档 "+k}</h3><small>${S.slots[k]||"空档"}</small></div><div>${k!=="auto"?btn("保存",`data-save="${k}"`):""} ${S.slots[k]?btn("读取",`data-load="${k}"`,"jade"):""}</div></div>`).join("")}</section>
 <section class="card">${title("新开一朝")}<div class="pad"><p>当今种子　${S.seed}</p>
 <label>世界种子　<input type="number" id="seed" min="0" max="99999999" value="${Math.floor(Math.random()*10000000)}"></label><p>${btn("重新开局","data-new","red")}</p>
 <small>换种子将重新生成人名与禀赋。州级开局基准仍由三套数据库提供。新局会覆盖自动存档，手动档保留。</small>
 <div class="line"></div><h3>开发调试</h3>${btn(debugView?"关闭人物真值":"显示人物真值（含秘密）","data-debug")}<p>仅影响当前页面的人物档案，刷新恢复正常视图。</p><h3>时间与政务</h3><p>自动每步推进一旬，新急奏将暂停。奏折有效期 60 日，逾期影响民心与皇权。任免改变官职与法定权限，晋阶提高官资和待遇。</p><small>本局为独立模拟。固定人口与兵额，财政按月估算，人物、派系及事件为虚构设定。</small></div></section></div>`;
}

function render(){
 $("nav").innerHTML=Object.entries(pages).map(([k,path])=>`<button data-page="${k}" class="${k===page?"active":""}"><svg viewBox="0 0 24 24"><path d="${path}"/></svg>${k}${k==="御前奏折"&&S.pending.length?"<i>"+S.pending.length+"</i>":""}</button>`).join("");
 $("heading").innerHTML="<h1>"+page+"</h1>";
 $("day").textContent=S.date;
 $("me").dataset.person=S.emperor;
 $("me").innerHTML="天子 · "+(S.ended?"已驾崩":S.people[S.emperor].status==="失能"?"失能":S.hours+" 时可用");
 document.querySelectorAll("[data-step],#auto").forEach(b=>b.disabled=S.ended);
 if(S.ended)pause();
 $("metrics").innerHTML=[
 ["国库",money(S.funds.国库),"万贯"],["内库",money(S.funds.内库),"万贯"],
 ["官仓",money(sum(regions(),p=>p.stock)),"万石"],["天下人口",sum(regions(),p=>p.population)/1e8,"亿"],
 ["平均民心",Math.round(sum(regions(),p=>p.mood)/13),"/ 100"],["皇权",S.power,"/ 100"]
 ].map(([k,v,u])=>`<div><small>${k}</small><div class="value">${v}<span>${u}</span></div></div>`).join("");
 const draw={"君臣关系":court,"朝野人脉":court,"恩赏与问责":court,"情报档案":court,"天下舆图":()=>`<div class="cols">${atlas()}<div class="stack">${memorials()}${events(3)}</div></div>`,"御前奏折":()=>`<div class="grid">${memorials()}${events(6)}</div>`,"百官名册":personnel,"官职任免":personnel,"钱粮财政":finance,"军籍将领":army,"起居注":()=>events(),"存档与设置":saves};
 $("page").innerHTML=(S.ended?'<div class="card pad bad">天子驾崩，本局已终。请在存档与设置中读档或另开新局。</div>':"")+draw[page]();
 $("saved").textContent=S.slots.auto?"已保存 · "+S.slots.auto:"新局 · 首次操作后自动保存";
 if($("courtQuery"))$("courtQuery").oninput=e=>{query=e.target.value;const doc=document.createElement("div");doc.innerHTML=court();$("page").querySelector("tbody").innerHTML=doc.querySelector("tbody").innerHTML};
 if($("query")){
   $("query").value=query;
   $("query").oninput=e=>{query=e.target.value;$("results").innerHTML=searchResults()};
 }
}
function pause(){
 clearInterval(timer);timer=null;
 $("auto").textContent="▶ 自动";
}
function toggle(){
 if(timer)return pause();
 $("auto").textContent="Ⅱ 暂停";
 timer=setInterval(()=>{if(!busy)act({kind:"advance",step:"旬"},true)},Number($("speed").value));
}
function notify(text){
 clearTimeout(toastTimer);
 $("toast").textContent=text;
 $("toast").style.display="block";
 toastTimer=setTimeout(()=>$("toast").style.display="none",3300);
}
function show(html){
 pause();$("modal").innerHTML=html;
 if(!$("panel").open)$("panel").showModal();
 $("panel").scrollTop=0;
}
function confirmAction(text,action){
 show(`<h2>请陛下裁定</h2><p>${text}</p><div class="row">${btn("取消","data-close")}${btn("确认","id=confirm","red")}</div>`);
 $("confirm").onclick=()=>act(action);
}
async function act(action,auto=false){
 if(busy)return;
 busy=true;
 if(!auto)pause();
 try{
   const pending=S.pending.map(r=>r.id);
   const response=await fetch("/act",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action,token:S.token,revision:S.revision})});
   const result=await response.json();
   if(!response.ok)throw Error(result.error);
   S=result;
   $("panel").close();
   if(["new","load"].includes(action.kind)){page="天下舆图";area="凉州";tableMode=false;branch="全部"}
   render();
   if(auto&&S.pending.some(r=>r.urgent&&(!pending.includes(r.id)||r.until-S.day<=12))){pause();notify("急奏抵达或即将逾期，已暂停")}
   if(action.kind!=="advance")notify(({save:"已保存",load:"读档成功",new:"新朝开局"})[action.kind]||S.events[0].text);
 }catch(e){
   pause();$("panel").close();notify(e.message);
 }finally{busy=false}
}
$("auto").onclick=toggle;
$("speed").onchange=()=>{if(timer){pause();toggle()}};
document.addEventListener("keydown",e=>{
 if(e.target.hasAttribute("data-area")&&(e.key==="Enter"||e.key===" ")){
   e.preventDefault();e.target.dispatchEvent(new MouseEvent("click",{bubbles:true}));
 }
});
document.addEventListener("click",e=>{
 const el=e.target.closest("button,[data-person],[data-area]");
 if(!el||!S||busy)return;
 const d=el.dataset;
 if("close" in d)$("panel").close();
 else if("debug" in d){debugView=!debugView;render()}
 else if("probe" in d)profile($("subject").value,"已知情报");
 else if(d.social)profile(d.social,d.view);
 else if(d.order){
   const amount=Number($("amount")?.value||0);
   const moneyOp=["赏赐财物","赏金","借款"].includes(d.order);
   const action={kind:"social",op:d.order,actor:d.who,amount,contract:d.contract};
   confirmAction(personName(d.who)+" · "+el.textContent+(moneyOp?" "+num(amount)+" 贯":"")+"，耗时 1 小时。",action);
 }
 else if(d.page){$("panel").close();pause();page=d.page;query="";tab="全部";render();window.scrollTo(0,0)}
 else if(d.area){area=d.area;render()}
 else if("map" in d){tableMode=!tableMode;render()}
 else if(d.region)regionPage(d.region);
 else if(d.step)act({kind:"advance",step:d.step});
 else if(d.paper)paper(+d.paper);
 else if(d.answer)act({kind:"decide",id:+d.answer,choice:+d.choice});
 else if(d.candidate){returnSeat=$("panel").querySelector("[data-hire]").dataset.hire;profile(d.candidate,"任务",post(returnSeat).task)}
 else if(d.person){returnSeat=null;profile(d.person,d.treeView||"总览")}
 else if(d.seat)appoint(d.seat);
 else if(d.tab){tab=d.tab;render()}
 else if(d.branch){branch=d.branch;render()}
 else if(d.hire)confirmAction("授 "+personName(d.actor)+" 为 "+post(d.hire).label+"，原任回候补。",{kind:"staff",seat:d.hire,actor:d.actor});
 else if(d.dismiss)confirmAction("免去 "+personName(post(d.dismiss).actor)+" 的 "+post(d.dismiss).label+" 职务？",{kind:"staff",seat:d.dismiss,actor:null});
 else if(d.up)confirmAction("晋升一阶，差遣不变。每人每年限一次。",{kind:"promote",actor:d.up});
 else if(d.right)act({kind:"restrain",right:d.right,enabled:S.king.includes(d.right)});
 else if(d.policy)act({kind:"policy",value:d.policy});
 else if("sell" in d)confirmAction("出粜"+$("sellarea").value+"仓粮一百万石？",{kind:"sell",area:$("sellarea").value});
 else if("transfer" in d)confirmAction("从内库拨出一百万贯？",{kind:"transfer"});
 else if(d.save)confirmAction("将本局写入存档 "+d.save+"，覆盖该位置原有进度。",{kind:"save",slot:d.save});
 else if(d.load)confirmAction("读取存档并替换当前进度？",{kind:"load",slot:d.load});
 else if("new" in d)confirmAction("确认以新种子开局？请先保存当前进度。",{kind:"new",seed:Number($("seed").value)});
});
fetch("/state").then(r=>r.json()).then(s=>{S=s;render()}).catch(e=>$("page").textContent=e.message);
