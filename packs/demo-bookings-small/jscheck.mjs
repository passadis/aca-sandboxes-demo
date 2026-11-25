// Runtime check for the demo page script: node jscheck.mjs <baseUrl> <app.js>
// `node --check` only proves the syntax. This runs the script's top level and its startup (init) in Node against
// the live server (real /api data), with a permissive stand-in for the browser DOM. Any load-time error, such as a
// ReferenceError or "Cannot access 'x' before initialization", fails the smoke test. Not a browser: layout and
// event handlers aren't exercised.
import fs from "node:fs";
import vm from "node:vm";

const [base, file] = process.argv.slice(2);
const errors = [];

// A value that tolerates any use: property reads, calls, `new`, string conversion, iteration.
function stub() {
  const fn = function () {};
  return new Proxy(fn, {
    get(_t, prop) {
      if (prop === "then") return undefined;                       // not a promise
      if (prop === Symbol.toPrimitive) return () => "";
      if (prop === Symbol.iterator) return function* () {};
      if (prop === "length") return 0;
      if (prop === "value") return "";
      if (prop === "dataset") return {};
      if (prop === "classList") return { add() {}, remove() {}, toggle() {}, contains: () => false };
      return stub();
    },
    set: () => true,
    apply: () => stub(),
    construct: () => stub(),
  });
}

const document = stub();
const navigator = { language: "en-US", languages: ["en-US"] };
const window = { navigator, location: { href: base + "/", origin: base, search: "", hash: "" },
                 SpeechRecognition: undefined, webkitSpeechRecognition: undefined,
                 addEventListener() {}, matchMedia: () => ({ matches: false, addEventListener() {} }) };
const realFetch = globalThis.fetch;
const fetch = (url, opts) => realFetch(String(url).startsWith("http") ? url : base + url, opts);

const ctx = vm.createContext({
  window, document, navigator, fetch, console, setTimeout, clearTimeout, setInterval, clearInterval,
  URLSearchParams, URL, Date, Math, JSON, Promise, Intl, localStorage: stub(), sessionStorage: stub(),
  requestAnimationFrame: (f) => setTimeout(f, 0), alert() {}, getComputedStyle: () => stub(),
});
ctx.globalThis = ctx;
window.document = document;

process.on("unhandledRejection", (e) => errors.push(e));
try {
  vm.runInContext(fs.readFileSync(file, "utf8"), ctx, { filename: file, timeout: 5000 });
} catch (e) {
  errors.push(e);
}
await new Promise((r) => setTimeout(r, 2500));                    // let init() finish its fetches
if (errors.length) {
  for (const e of errors) console.error(`JS runtime error: ${e && e.stack ? e.stack.split("\n").slice(0, 3).join(" | ") : e}`);
  process.exit(1);
}
console.log(`js runtime ok: ${file} loads and initializes`);
