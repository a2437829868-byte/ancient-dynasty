"use strict";

const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {createContext, runInContext} = require("node:vm");
const {test} = require("node:test");
const assert = require("node:assert/strict");

function renderer(){
 const ctx=createContext({
  document:{getElementById:()=>({}),addEventListener(){}},
  fetch:()=>new Promise(()=>{}),
 });
 runInContext(readFileSync(join(__dirname,"../alpha/app.js"),"utf8"),ctx);
 return expression=>runInContext(expression,ctx);
}

test("职司导航每个旧页面仍有一个入口，当前页和待批数正确",()=>{
 const evaluate=renderer();
 const html=evaluate('S={pending:[{}]}; page="御前奏折"; navigationMarkup()');
 const keys=JSON.parse(evaluate('JSON.stringify(Object.keys(pages))'));
 assert.equal(keys.length,12);
 for(const k of keys)assert.equal(html.split('data-page="'+k+'"').length,2);
 assert.equal(html.split('aria-current="page"').length,2);
 assert.match(html,/data-page="御前奏折" class="active" aria-current="page"/);
 assert.match(html,/aria-label="待批 1 件"/);
});

test("急奏先于常奏，同级更早到期优先，筛选不影响首页值房",()=>{
 const evaluate=renderer();
 const initial=`S={day:10, people:{}, pending:[
  {id:1, title:"常奏甲", until:11, urgent:false},
  {id:2, title:"急奏乙", until:15, urgent:true},
  {id:3, title:"急奏丙", until:10, urgent:true},
 ]};`;
 assert.equal(evaluate(initial+'JSON.stringify(prioritizedMemorials().map(r=>r.id))'),"[3,2,1]");
 const queue=evaluate('memorialFilter="常奏"; memorials()');
 assert.match(queue,/常奏甲/);
 assert.doesNotMatch(queue,/急奏乙|急奏丙/);
 const dash=evaluate('memorials({limit:1})');
 assert.match(dash,/急奏丙/);
 assert.match(dash,/今日到期/);
 assert.match(dash,/查看全部 3 件/);
 assert.doesNotMatch(dash,/常奏甲/);
 assert.equal(evaluate('JSON.stringify(S.pending.map(r=>r.id))'),"[1,2,3]");
});

test("地图图层只使用实际州数据，区域选择延续到表格",()=>{
 const evaluate=renderer();
 const init=`const sample={regular:8000,stock:5400000,province:"凉州",seat:"x",
  mood:57,order:72,region:"西北",population:600000,grain_t:40000,works:5,resources:["马"]};
 S={pending:[],people:{},posts:{x:{actor:null}},provinces:{凉州:sample}};`;
 const map=evaluate(init+'atlasLayer="官仓"; atlas()');
 assert.match(map,/aria-label="凉州 · 官仓存粮 540万石" aria-pressed="true"/);
 const opinion=evaluate('atlasLayer="民心"; atlas()');
 assert.match(opinion,/aria-label="凉州 · 州内民心 57 分"/);
 assert.match(evaluate('tableMode=true;atlas()'),/class="atlas-row-current"/);
});
