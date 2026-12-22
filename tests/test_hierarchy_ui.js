"use strict";

const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {createContext, runInContext} = require("node:vm");
const {test} = require("node:test");
const assert = require("node:assert/strict");

// Load the production renderer in a minimal browser shim; no save or server mutation.
const ctx = createContext({
  document: {getElementById: () => ({}), addEventListener() {}},
  fetch: () => new Promise(() => {}),
});
runInContext(readFileSync(join(__dirname, "../alpha/app.js"), "utf8"), ctx);

const state = {
  people: {
    crown: {name: "周承钧", post: "throne", alive: true},
    king: {name: "周定边", post: "fief", alive: true},
    official: {name: "陈令羽", post: "transfer", alive: true},
    commander: {name: "韩玄安", post: "army", alive: true},
  },
  posts: {
    throne: {label: "天子"},
    fief: {label: "凉州 · 西凉王"},
    transfer: {label: "凉州 · 转运使"},
    army: {label: "河西军 · 军都指挥使"},
  },
};
const base = {empire: {ruler: "crown", name: "中华帝国"}, territories: [], central: [], note: ""};
function tree(id, edges) {
  Object.assign(ctx, {state, government: {...base, superiors: [], reports: [], ...edges}, id});
  return runInContext("S = state; governmentTree(id, government)", ctx);
}

test("政权树显示上级本人的头衔，把下级的差遣另标为关系依据", () => {
  const html = tree("king", {superiors: [{person: "crown", role: "上司", basis: "凉州 · 西凉王"}]});
  assert.match(html, /aria-label="周承钧 · 上司 · 天子"/);
  assert.doesNotMatch(html, /aria-label="周承钧 · 上司 · 凉州 · 西凉王"/);
  assert.match(html, /title="统属依据：凉州 · 西凉王"/);
});

test("政权树仍把属官和部将标为本人实际统属差遣", () => {
  const html = tree("king", {reports: [
    {person: "official", role: "属官", basis: "凉州 · 转运使"},
    {person: "commander", role: "部将", basis: "河西军 · 军都指挥使"},
  ]});
  assert.match(html, /aria-label="陈令羽 · 属官 · 凉州 · 转运使"/);
  assert.match(html, /aria-label="韩玄安 · 部将 · 河西军 · 军都指挥使"/);
});

test("部将查看主将时不把自己的军职安到主将身上", () => {
  const html = tree("commander", {superiors: [{person: "king", role: "主将", basis: "河西军 · 军都指挥使"}]});
  assert.match(html, /aria-label="周定边 · 主将 · 凉州 · 西凉王"/);
  assert.doesNotMatch(html, /aria-label="周定边 · 主将 · 河西军/);
});
