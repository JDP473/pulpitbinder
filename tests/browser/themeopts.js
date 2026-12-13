// The expanded slide themes and the added kinds of slide, in a real browser.
// Run from the repository root: node tests/browser/themeopts.js
// (once: cd tests/node && npm install --no-save playwright html2canvas@1.4.1)
const fs = require("fs"), path = require("path");
const ROOT = path.resolve(__dirname, "..", ".."), NM = path.join(ROOT, "tests", "node", "node_modules"), FIX = path.join(ROOT, "tests", "fixtures"), OUT = path.join(ROOT, "tests", "out");
const { chromium } = require(path.join(NM, "playwright"));
let HTML = fs.readFileSync(path.join(ROOT, "pulpit-binder.html"), "utf8");
const HOOK = "setSideTab(sideTab);\n})();";
if (HTML.split(HOOK).length !== 2) throw new Error("hook not found");
HTML = HTML.replace(HOOK, "setSideTab(sideTab); window.__ev = c => eval(c);\n})();");   // the served copy only, so the test can reach the app
const JSZIP = fs.readFileSync(path.join(NM, "jszip", "dist", "jszip.min.js"), "utf8");
const INIT = `window.__saved = null; const smp = async () => ({text:''}); smp.json = async p => { window.__asked = p; await new Promise(r => setTimeout(r, 100));
  if (p.includes('three distinct slide themes')) return { themes: [{ name: 'Lamp on the Path', mood: 'Warm dusk light.', bg: '#1a1510', bg2: '#4a3218', fg: '#f6efe2', accent: '#e8b45a', head: 'Cormorant Garamond', body: 'Lora', tex: 'top', frame: 'line', hcase: 'upper', align: 'left', rule: true, imagery: 'An oil lamp' }, { name: 'Odd one', bg: '#f4efe4', fg: '#222222', accent: '#2f5d8a', head: 'Nope', body: 'Inter', tex: 'constructor', frame: 'toString', align: 'sideways' }] };
  if (p.includes('most deserves explaining')) return { word: 'lamp', say: 'ner, Hebrew', text: 'A small clay light, enough for the next step.' };
  if (p.includes('central contrast')) return { a: 'a floodlight for the whole road', b: 'a lamp for the next step' };
  if (p.includes('other passages of Scripture')) return { title: 'See also', items: [{ ref: 'Proverbs 6:23', note: 'the commandment is a lamp' }, { ref: '2 Peter 1:19', note: 'a lamp in a dark place' }] };
  return {}; };
window.claude = { use: async n => n === 'sample' ? smp : n === 'downloads' ? { save: async o => { const b = o.data; window.__saved = { name: o.filename, size: b.size, b64: await new Promise(r => { const f = new FileReader(); f.onload = () => r(f.result.split(',')[1]); f.readAsDataURL(b); }) }; } } : null };`;
const fails = [];
const ok = (name, cond, extra = "") => { console.log((cond ? "ok   " : "FAIL ") + name + (extra ? "  " + extra : "")); if (!cond) fails.push(name); };

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const b = await chromium.launch();
  for (const [w, scheme] of [[1400, "light"], [390, "dark"]]) {
    const ctx = await b.newContext({ viewport: { width: w, height: 900 }, colorScheme: scheme }); await ctx.addInitScript(INIT);
    const page = await ctx.newPage(), errs = []; page.on("pageerror", e => errs.push(String(e))); page.on("console", m => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errs.push(m.text()); });
    await page.route("**/*", r => { const u = r.request().url();
      if (u.includes("jszip")) return r.fulfill({ body: JSZIP, contentType: "application/javascript" });
      if (u.startsWith("https://x.test/")) return r.fulfill({ body: "<!doctype html><html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'><style>body{margin:0}[hidden]{display:none!important}</style></head><body>" + HTML + "</body></html>", contentType: "text/html" });
      return r.abort(); });
    await page.goto("https://x.test/#materials"); await page.waitForTimeout(1200);
    const ev = c => page.evaluate(c => window.__ev(c), c);
    const T = n => `${w} ${n}`;

    // the library
    await page.click("#th-lib-sum"); await page.waitForTimeout(100);
    const cats = await page.$$eval("#th-cats button", a => a.map(x => x.textContent));
    ok(T("library kinds"), cats.length === 5 && !cats.includes("My themes"), cats.join(" | "));
    const total = await ev("PRESET_THEMES.length"), per = {};
    for (const c of cats) { await page.click(`#th-cats button:text-is("${c}")`); per[c] = await page.$$eval("#th-lib-list .th-card", a => a.length); }
    ok(T("presets in every kind"), total >= 36 && Object.values(per).every(n => n >= 6) && Object.values(per).reduce((a, n) => a + n, 0) === total, JSON.stringify(per));
    ok(T("presets readable"), await ev("PRESET_THEMES.every(t => contrast(stHex(t.fg), stHex(t.bg)) >= 7 && contrast(stHex(t.accent), stHex(t.bg)) >= 3 && FONTS[t.head] && FONTS[t.body])"));
    await page.click('#th-cats button:text-is("Bold and modern")'); await page.click('#th-lib-list .th-card[aria-label="Add the theme Headline"]'); await page.waitForTimeout(150);
    ok(T("preset added and chosen"), await ev("curTheme().name === 'Headline' && curTheme().pre === 'Headline' && curTheme().id !== 'p-Headline'"));
    const n1 = await ev("thM().themes.length"); await page.click('#th-lib-list .th-card[aria-label="Add the theme Headline"]'); await page.waitForTimeout(100);
    ok(T("adding twice finds the copy"), await ev("thM().themes.length") === n1);
    ok(T("preset look on the samples"), await page.$eval("#th-prev .slide.made-title", e => e.classList.contains("th-caps") && e.classList.contains("th-al-left") && !!e.querySelector(".mk-rule")));
    await page.screenshot({ path: path.join(OUT, `themeopts_library_${w}.png`) });

    // every background style: the slide (CSS) and the saved picture (canvas) agree
    const worst = await ev(`(async () => { const out = {}, host = document.createElement('div'); host.className = 'slide'; host.style.cssText = 'position:fixed;left:0;top:0;width:480px;height:270px;z-index:99999;border-radius:0'; document.body.append(host);
      for (const tex of Object.keys(TEXTURES)) { const th = { bg: '#14233f', bg2: '#5b7fb5', fg: '#ffffff', accent: '#e8c15a', tex, pat: 3, frame: 'double' }; host.style.background = themeBg(th); out[tex] = { css: getComputedStyle(host).backgroundImage !== 'none' || tex === 'plain', blob: (await thBackground(th, 'content', 480, 270)).size }; }
      host.remove(); return out; })()`);
    ok(T("every background style draws"), Object.values(worst).every(v => v.css && v.blob > 300), Object.keys(worst).length + " styles");
    if (w === 1400) {
      let maxDiff = 0, worstTex = "";
      for (const tex of Object.keys(worst)) {
        await ev(`(() => { let h = document.getElementById('cmp'); if (!h) { h = document.createElement('div'); h.id = 'cmp'; h.className = 'slide'; h.style.cssText = 'position:fixed;left:0;top:0;width:480px;height:270px;z-index:99999;border-radius:0;aspect-ratio:auto'; document.body.append(h); } h.style.background = themeBg({ bg: '#14233f', bg2: '#5b7fb5', fg: '#ffffff', accent: '#e8c15a', tex: '${tex}', ang: ${tex === "gradient" ? 250 : tex === "split" ? 40 : "undefined"} }); })()`);
        const shot = (await page.locator("#cmp").screenshot()).toString("base64");
        const d = await page.evaluate(async ([tex, shot]) => { const th = { bg: '#14233f', bg2: '#5b7fb5', fg: '#ffffff', accent: '#e8c15a', tex, ang: tex === "gradient" ? 250 : tex === "split" ? 40 : undefined };
          const load = src => new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = src; }), px = im => { const c = document.createElement('canvas'); c.width = 480; c.height = 270; const x = c.getContext('2d'); x.drawImage(im, 0, 0, 480, 270); return x.getImageData(0, 0, 480, 270).data; };
          const A = px(await load('data:image/png;base64,' + shot)), B = px(await load(URL.createObjectURL(await window.__ev('thBackground')(th, 'content', 480, 270))));
          let sum = 0; for (let i = 0; i < A.length; i += 4) sum += Math.abs(A[i] - B[i]) + Math.abs(A[i + 1] - B[i + 1]) + Math.abs(A[i + 2] - B[i + 2]); return sum / (A.length / 4) / 3; }, [tex, shot]);
        if (d > maxDiff) { maxDiff = d; worstTex = tex; }
      }
      await ev("document.getElementById('cmp').remove()");
      ok(T("slide and saved picture agree"), maxDiff < 3, `largest mean difference ${maxDiff.toFixed(2)} of 255 (${worstTex})`);
    }

    // the controls: a choice changes the samples, and a slider is not replaced while it is dragged
    for (const k of ["bg", "type", "layout", "finish"]) await page.click(`#th-sec-${k} > summary`);
    await page.selectOption("#th-tex", "grid"); await page.waitForTimeout(150);
    ok(T("pattern strength shown for a pattern"), await page.$("#th-pat") !== null && await page.$("#th-ang") === null);
    await page.selectOption("#th-tex", "gradient"); await page.waitForTimeout(150);
    ok(T("direction shown for a gradient"), await page.$("#th-ang") !== null && await page.$("#th-pat") === null);
    await page.selectOption("#th-frame", "double"); await page.selectOption("#th-align", "center"); await page.selectOption("#th-valign", "top"); await page.selectOption("#th-shadow", "soft"); await page.selectOption("#th-bullet", "dash");
    await page.selectOption("#th-quoteMark", "off"); await page.selectOption("#th-pad", "wide"); await page.selectOption("#th-label", "head"); await page.selectOption("#th-lh", "open"); await page.waitForTimeout(200);
    const cls = await page.$eval("#th-prev .slide.made-quote", e => ({ c: [...e.classList].join(" "), frame: !!e.querySelector(".mk-frame i"), px: e.style.getPropertyValue("--mk-px"), lh: getComputedStyle(e.querySelector(".mk-text")).lineHeight, fs: getComputedStyle(e.querySelector(".mk-text")).fontSize, q: getComputedStyle(e.querySelector(".mk"), "::before").display }));
    ok(T("choices reach the slide"), /th-al-center/.test(cls.c) && /th-v-top/.test(cls.c) && /th-sh-soft/.test(cls.c) && /th-noq/.test(cls.c) && cls.frame && cls.px === "12cqw" && cls.q === "none" && Math.abs(parseFloat(cls.lh) / parseFloat(cls.fs) - 1.6) < 0.02, JSON.stringify(cls));
    ok(T("points keep their own alignment"), await page.$eval("#th-prev .slide.made-points", e => !e.classList.contains("th-al-center") && e.classList.contains("th-bu-dash")));
    const size0 = await page.$eval("#th-prev .slide.made-title .mk-title", e => parseFloat(getComputedStyle(e).fontSize));
    await page.evaluate(() => { const i = document.querySelector("#th-hs"); i.__same = true; i.value = "1.3"; i.dispatchEvent(new Event("input", { bubbles: true })); }); await page.waitForTimeout(200);
    const size1 = await page.$eval("#th-prev .slide.made-title .mk-title", e => parseFloat(getComputedStyle(e).fontSize));
    ok(T("heading size slider"), Math.abs(size1 / size0 - 1.3) < 0.02 && await page.$eval("#th-hs", e => e.__same === true), `${size0.toFixed(1)} -> ${size1.toFixed(1)}px, slider kept`);
    await page.evaluate(() => { const i = document.querySelector("#th-headC"); i.value = "#ffcc00"; i.dispatchEvent(new Event("input", { bubbles: true })); }); await page.waitForTimeout(200);
    ok(T("heading color"), await page.$eval("#th-prev .slide.made-title .mk-title", e => getComputedStyle(e).color) === "rgb(255, 204, 0)" && await page.$eval("#th-prev .slide.made-quote .mk-text", e => getComputedStyle(e).color) !== "rgb(255, 204, 0)");
    ok(T("contrast is reported"), /to 1/.test(await page.textContent("#th-con")));

    // a background picture, behind every slide and in the saved picture
    const [chooser] = await Promise.all([page.waitForEvent("filechooser"), page.click("#th-bgpic")]); await chooser.setFiles(path.join(FIX, "photo.jpg")); await page.waitForTimeout(700);
    ok(T("background picture on the samples"), await page.$$eval("#th-prev .slide", a => a.every(e => e.querySelector(".mk-bgpic") && e.querySelector(".mk-bgshade"))) && await page.$("#th-bgDim") !== null);
    ok(T("background picture in the saved picture"), await ev("thBackground(curTheme(), 'content', 480, 270).then(b => b.size > 2000)"));
    await page.evaluate(() => document.querySelector("#mat-theme").scrollIntoView()); await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(OUT, `themeopts_panel_${w}.png`) });
    if (w === 390) for (const [n, sel] of [["library", "#th-lib"], ["controls", "#th-sec-bg"], ["lettering", "#th-sec-type"]]) { await page.evaluate(s => document.querySelector(s).scrollIntoView(), sel); await page.waitForTimeout(150); await page.screenshot({ path: path.join(OUT, `themeopts_${n}_390.png`) }); }
    await page.locator("#th-prev").screenshot({ path: path.join(OUT, `themeopts_samples_${w}.png`) });

    // kept for other sermons
    await page.click("#th-mine"); await page.waitForTimeout(200);
    ok(T("saved to my themes"), await ev("settings.myThemes.length === 1 && settings.myThemes[0].name === 'Headline' && settings.myThemes[0].align === 'center' && JSON.parse(localStorage.getItem('pb-settings')).myThemes.length === 1") && (await page.$$eval("#th-cats button", a => a.map(x => x.textContent))).includes("My themes"));
    ok(T("my themes survive a reload of settings"), await ev("normSettings(JSON.parse(localStorage.getItem('pb-settings')), settings).myThemes.length === 1 && myThemes()[0].hs === 1.3"));
    await page.click("#th-dup"); await page.waitForTimeout(150);
    ok(T("duplicate"), await ev("curTheme().name === 'Headline copy' && !curTheme().my && !curTheme().pre"));
    const n2 = await ev("thM().themes.length"); await page.click("#th-del"); await page.waitForTimeout(150);
    ok(T("remove"), await ev("thM().themes.length") === n2 - 1);

    // Claude's themes may use the new choices, and anything unknown is dropped
    await page.fill("#th-want", "navy and gold, classic"); await page.click("#th-ai"); await page.waitForTimeout(500);
    ok(T("the look in mind reaches Claude"), await page.evaluate(() => window.__asked.includes("navy and gold, classic") && window.__asked.includes("corner (corner light)")));
    ok(T("Claude's choices kept or dropped"), await ev("(() => { const a = thM().themes.find(t => t.name === 'Lamp on the Path'), b = thM().themes.find(t => t.name === 'Odd one'); return a.tex === 'top' && a.frame === 'line' && a.hcase === 'upper' && a.align === 'left' && a.rule === 'on' && b.tex === 'gradient' && !b.frame && !b.align && b.head === 'Literata'; })()"));

    // a theme saved before any of this looks as it did
    ok(T("an old theme is unchanged"), await ev(`(() => { const f = document.createElement('div'); f.className = 'slide'; renderMade(f, { made: 'title', title: 'Old', theme: { bg: '#1c2433', fg: '#f3f1ea', accent: '#e2b55e', tex: 'vignette', head: 'Lora', body: 'Lora' } });
      return [...f.classList].join(' ') === 'slide made made-title' && !f.querySelector('.mk-frame,.mk-rule,.mk-bgpic') && !f.style.getPropertyValue('--mk-hs') && /radial-gradient/.test(f.style.background); })()`));

    // the slide maker offers the added kinds, Claude fills in the ones it writes, and each one joins the deck
    const before = await ev("S.slides.length"), madeKinds = [];
    for (const k of ["bigref", "define", "contrast", "outline", "refs", "blank"]) {
      await ev(`(() => { const t = [...ed.children].find(e => !e.classList.contains('pb-slide') && e.textContent.trim().length > 40); openPicker({ kind: 'text', text: t.textContent.trim().slice(0, 200), target: t }); })()`);
      if (k === "bigref" && w === 1400) await page.locator("#mk-modal .mk-card").screenshot({ path: path.join(OUT, "themeopts_picker_1400.png") });
      await ev(`chooseKind('${k}')`); await page.waitForTimeout(450);
      if (k === "bigref") await page.fill("#mk-f-ttl", "Psalm 119:105");
      if (k === "outline") await page.fill("#mk-f-list", "I. The lamp\nII. The path");
      await page.waitForTimeout(100);
      if (k === "define" && w === 1400) await page.locator("#mk-modal .mk-card").screenshot({ path: path.join(OUT, "themeopts_maker_1400.png") });
      madeKinds.push(await page.$eval("#mk-preview .slide", e => [...e.classList].find(c => c.startsWith("made-"))).catch(() => "none")); await page.click("#mk-add"); await page.waitForTimeout(250);
    }
    ok(T("the slide maker makes each added kind"), madeKinds.join() === "made-bigref,made-define,made-contrast,made-outline,made-refs,made-blank" && await ev("S.slides.length") === before + 6 && await ev("S.slides.some(s => s.made === 'define' && s.word === 'lamp') && S.slides.some(s => s.made === 'refs' && s.items.length === 2 && s.items[0].r === 'Proverbs 6:23') && S.slides.some(s => s.made === 'contrast' && /next step/.test(s.b))"), madeKinds.join(" "));
    // the added kinds of slide, on screen and in a saved PowerPoint
    await ev(`(() => { const th = { ...PRESET_THEMES.find(t => t.name === 'Charcoal and gold'), shadow: 'soft', label: 'head' }, base = { theme: th, notes: '', body: [] };
      S.slides = [{ made: 'bigref', kicker: 'Turn with me to', title: 'Psalm 119:105', sub: 'ESV' }, { made: 'define', word: 'grace', say: 'charis, Greek', text: 'Favor that is given and not earned.', ref: 'Ephesians 2:8', title: 'grace' },
        { made: 'contrast', ka: 'Not', kb: 'But', a: 'light for the whole road', b: 'light for the next step', title: 'x' }, { made: 'outline', title: 'Enough Light', items: ['I. The lamp', 'II. The path', 'The oath'], on: 1 },
        { made: 'refs', title: 'See also', items: [{ r: 'Proverbs 6:23', t: 'the commandment is a lamp' }, { r: '2 Peter 1:19', t: '' }] }, { made: 'blank', tone: 'theme', title: 'Blank slide' }, { made: 'blank', tone: 'black', title: 'Blank slide' },
        { made: 'points', title: 'Three steps', points: ['Light', 'Trust', 'Step'] }, { made: 'quote', text: 'Your word is a lamp to my feet.', ref: 'Psalm 119:105', ver: 'ESV' }, { made: 'title', title: 'Enough Light', kicker: 'A sermon on', ref: 'Psalm 119:105-112' }].map(o => ({ ...base, ...o }));
      const host = document.createElement('div'); host.id = 'kinds'; host.style.cssText = 'position:fixed;left:0;top:0;z-index:99999;display:grid;gap:6px;background:#888;padding:6px;width:' + Math.min(innerWidth, 1200) + 'px;grid-template-columns:repeat(' + (innerWidth < 600 ? 1 : 3) + ',1fr);max-height:100vh;overflow:auto'; document.body.append(host);
      S.slides.forEach(s => { const f = document.createElement('div'); f.className = 'slide'; renderMade(f, s); host.append(f); }); })()`);
    await page.waitForTimeout(500);
    const kinds = await page.$$eval("#kinds .slide", a => a.map(e => ({ k: [...e.classList].find(c => c.startsWith("made-")), text: e.textContent.trim().length, over: e.querySelector(".mk") ? e.querySelector(".mk").scrollHeight > e.clientHeight + 1 : false, bg: e.style.background })));
    ok(T("added kinds draw and fit"), kinds.length === 10 && kinds.every(k => !k.over) && kinds.filter(k => k.k === "made-blank").every(k => k.text === 0) && /0, 0, 0|#000/.test(kinds[6].bg), kinds.map(k => k.k.slice(5)).join(" "));
    ok(T("outline marks the point reached"), await page.$$eval("#kinds .made-outline .mk-oi", a => a.map(e => e.classList.contains("off")).join()) === "true,false,true" && await page.$eval("#kinds .made-outline .mk-oi:nth-child(3) b", e => e.textContent) === "3.");
    await page.locator("#kinds").screenshot({ path: path.join(OUT, `themeopts_kinds_${w}.png`) });
    await ev("document.getElementById('kinds').remove()");
    ok(T("each added kind opens again for editing"), await ev("S.slides.slice(0, 7).every(s => { const [k, d] = draftFromSlide(s, {}); return KINDS[k] && d.made === s.made; })"));
    ok(T("every kind is listed"), await ev("Object.keys(KINDS).length") === 20);
    await ev("deckEdited(); document.querySelector('#btn-save-pptx').click()"); await page.waitForFunction(() => window.__saved, null, { timeout: 60000 });
    const saved = await page.evaluate(() => window.__saved);
    if (w === 1400) fs.writeFileSync(path.join(OUT, "themeopts.pptx"), Buffer.from(saved.b64, "base64"));
    const xml = await page.evaluate(async b64 => { const z = await JSZip.loadAsync(b64, { base64: true }); const names = Object.keys(z.files).filter(n => /^ppt\/slides\/slide\d+\.xml$/.test(n)).sort((a, b) => parseInt(a.match(/\d+/)[0]) - parseInt(b.match(/\d+/)[0])); return Promise.all(names.map(n => z.file(n).async("string"))); }, saved.b64);
    ok(T("PowerPoint saved"), xml.length === 10 && saved.size > 5000, `${saved.size} bytes, ${xml.length} slides`);
    ok(T("PowerPoint carries the theme's choices"), /cap="all"/.test(xml[0]) && /Psalm 119:105/.test(xml[0]) && /outerShdw/.test(xml[0]) && /━━━━/.test(xml[0]) && /typeface="Cinzel"/.test(xml[0]) && /charis, Greek/.test(xml[1]) && /light for the next step/.test(xml[2]) && /The path/.test(xml[3]) && /Proverbs 6:23/.test(xml[4]) && !/<a:t>/.test(xml[5]) && /000000/.test(xml[6]) && !/blipFill/.test(xml[6]));
    ok(T("no page errors"), errs.length === 0, errs.slice(0, 3).join(" / "));
    const sw = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]); ok(T("no sideways scroll"), sw[0] <= sw[1], sw.join(" of "));
    await ctx.close();
  }
  await b.close();
  console.log(fails.length ? `\n${fails.length} FAILED: ${fails.join("; ")}` : "\nall passed"); process.exit(fails.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
