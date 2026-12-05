// Builds presentation/Gnomon.pptx, the 12-05 talk.
// Run:  NODE_PATH=<folder with pptxgenjs + sharp>/node_modules node presentation/build_deck.js presentation/Gnomon.pptx
// The look is Gnomon's own overlay (gnomon/src/gnomon/stage/overlay.qml): zinc-dark surfaces,
// ink #F4F4F5, the blue ring #5B8CFF, green #34D399 for done, amber #FFA62B for trouble.
// Motif: on every slide, the one thing to look at gets a ring, the way Gnomon rings a control.

const path = require("path");
const pptxgen = require("pptxgenjs");
const sharp = require("sharp");
const SKILL = process.env.PPTX_SKILL;
const { applyTheme } = require(path.join(SKILL, "scripts", "apply_theme.js"));

const OUT = process.argv[2] || "Gnomon.pptx";

const THEME = {
  name: "Gnomon",
  headFontFace: "Segoe UI Light",
  bodyFontFace: "Segoe UI",
  colors: {
    dk1: "0E0E10", lt1: "F4F4F5", dk2: "18181B", lt2: "A1A1AA",
    accent1: "5B8CFF", accent2: "34D399", accent3: "FFA62B",
    accent4: "3F3F46", accent5: "71717A", accent6: "27272A",
    hlink: "5B8CFF", folHlink: "A1A1AA",
  },
};
const H = THEME.colors; // hex, only where an option takes hex alone (shadows)

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Gnomon";
pres.author = "Mokhtar Nasser";
pres.subject = "EECE 503P presentation, 5 Dec 2026";

const C = pres.SchemeColor;
const K = {
  bg: C.text1, ink: C.background1, surf: C.text2, dim: C.background2,
  ring: C.accent1, good: C.accent2, amber: C.accent3,
  line: C.accent4, mute: C.accent5, surf2: C.accent6,
};
const F = { light: "Segoe UI Light", body: "Segoe UI", semi: "Segoe UI Semibold", mono: "Cascadia Mono" };

// ---------- backgrounds: near-black with one soft glow, like the overlay's halo ----------
async function bg(alpha, alpha2) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080">
    <defs>
      <radialGradient id="a" cx="0.92" cy="-0.05" r="0.8">
        <stop offset="0" stop-color="#5B8CFF" stop-opacity="${alpha}"/>
        <stop offset="0.55" stop-color="#5B8CFF" stop-opacity="${alpha * 0.25}"/>
        <stop offset="1" stop-color="#5B8CFF" stop-opacity="0"/>
      </radialGradient>
      <radialGradient id="b" cx="0.0" cy="1.1" r="0.6">
        <stop offset="0" stop-color="#34D399" stop-opacity="${alpha2}"/>
        <stop offset="1" stop-color="#34D399" stop-opacity="0"/>
      </radialGradient>
    </defs>
    <rect width="1920" height="1080" fill="#0E0E10"/>
    <rect width="1920" height="1080" fill="url(#a)"/>
    <rect width="1920" height="1080" fill="url(#b)"/>
  </svg>`;
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

// ---------- helpers ----------
const nb = (t) => t.replace(/(\d) (ms|s|¢)(?![a-z])/g, "$1 $2");
function T(slide, text, o) {
  text = typeof text === "string" ? nb(text) : text.map((r) => Object.assign({}, r, { text: nb(r.text) }));
  slide.addText(text, Object.assign(
    { isTextBox: true, margin: 0, fontFace: F.body, fontSize: 14, color: K.ink, valign: "top" }, o));
}
function box(slide, x, y, w, h, o) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, Object.assign(
    { x, y, w, h, rectRadius: 0.1, fill: { color: K.surf }, line: { color: K.surf2, width: 1 } }, o));
}
// The Gnomon ring: a crisp outline, a faint tint, a glow, and a thin halo outside it.
function ring(slide, x, y, w, h, hex, name, r) {
  r = r === undefined ? 0.1 : r;
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: x - 0.09, y: y - 0.09, w: w + 0.18, h: h + 0.18, rectRadius: r + 0.09,
    fill: { color: hex, transparency: 100 }, line: { color: hex, width: 1, transparency: 75 },
    objectName: name + " halo",
  });
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: r,
    fill: { color: hex, transparency: 91 }, line: { color: hex, width: 2.25 },
    shadow: { type: "outer", color: hex, blur: 14, offset: 0, angle: 0, opacity: 0.6 },
    objectName: name,
  });
}
function kickerLabel(slide, text, x, y, w, color) {
  T(slide, text, { x, y, w, h: 0.25, fontFace: F.mono, fontSize: 10, color: color || K.mute, charSpacing: 1.5 });
}
function dot(slide, x, y, d, color, name) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color }, line: { type: "none" }, objectName: name });
}
// Progress: the card's own step dots. Done = grey, current = blue pill, ahead = dark.
const MAIN = 16;
function progress(slide, i) {
  let x = 0.6;
  for (let k = 0; k < MAIN; k++) {
    const cur = k === i, w = cur ? 0.3 : 0.09;
    slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y: 6.98, w, h: 0.09, rectRadius: 0.045,
      fill: { color: cur ? K.ring : k < i ? K.mute : K.line }, line: { type: "none" },
      objectName: `progress ${k + 1}`,
    });
    x += w + 0.08;
  }
}
async function logo(name) {
  const React = require("react"), RDS = require("react-dom/server"), sharp = require("sharp");
  const si = require("react-icons/si");
  if (!si[name]) throw new Error("no icon " + name);
  const svg = RDS.renderToStaticMarkup(React.createElement(si[name], { color: "#F4F4F5", size: 256 }));
  return "image/png;base64," + (await sharp(Buffer.from(svg)).png().toBuffer()).toString("base64");
}
function arrow(slide, x1, y1, x2, y2, color, name) {
  slide.addShape(pres.shapes.LINE, {
    x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    flipH: x2 < x1, flipV: y2 < y1,
    line: { color: color || K.mute, width: 1.25, endArrowType: "triangle" }, objectName: name,
  });
}
function rule(slide, x1, y1, x2, y2, color, width, name, dash) {
  slide.addShape(pres.shapes.LINE, {
    x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    line: { color: color || K.line, width: width || 1, dashType: dash || "solid" }, objectName: name,
  });
}

async function main() {
  const BG = await bg(0.10, 0.0);
  const BG_HERO = await bg(0.24, 0.05);

  // ---------- layouts ----------
  pres.defineSlideMaster({
    title: "Gnomon Hero",
    background: { data: BG_HERO },
    objects: [],
  });
  pres.defineSlideMaster({
    title: "Gnomon Content",
    background: { data: BG },
    objects: [
      { placeholder: { options: { name: "kicker", type: "body", x: 0.6, y: 0.5, w: 10, h: 0.28,
          fontFace: F.mono, fontSize: 11, color: K.ring, charSpacing: 2, margin: 0, valign: "top" },
          text: "" } },
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.82, w: 12.1, h: 0.8,
          fontFace: F.light, fontSize: 36, color: K.ink, margin: 0, valign: "top", align: "left" }, text: "" } },
      { text: { text: "Gnomon  ·  EECE 503P Agentic Systems  ·  5 Dec 2026",
          options: { x: 7.2, y: 6.93, w: 5.5, h: 0.2, fontFace: F.body, fontSize: 10, color: K.mute,
                     align: "right", margin: 0, isTextBox: true } } },
    ],
  });
  const content = (section) => pres.addSlide({ masterName: "Gnomon Content", sectionTitle: section });
  const hero = (section) => pres.addSlide({ masterName: "Gnomon Hero", sectionTitle: section });

  // =====================================================================
  // 1. Title
  // =====================================================================
  pres.addSection({ title: "Opening" });
  {
    const s = hero("Opening");
    T(s, "EECE 503P  ·  AGENTIC SYSTEMS  ·  5 DEC 2026", { x: 0.8, y: 1.15, w: 6, h: 0.3, fontFace: F.mono, fontSize: 11, color: K.ring, charSpacing: 2 });
    T(s, "Gnomon", { x: 0.8, y: 1.45, w: 6, h: 1.3, fontFace: F.light, fontSize: 72 });
    T(s, "A guide that sits on top of pro apps, rings the next control, and moves on the moment you’ve done it. You make every click.",
      { x: 0.8, y: 3.0, w: 5.95, h: 1.6, fontFace: F.light, fontSize: 24, color: K.dim, lineSpacingMultiple: 1.1 });
    T(s, "Mokhtar Nasser", { x: 0.8, y: 5.95, w: 5, h: 0.3, fontFace: F.semi, fontSize: 14 });
    T(s, "Application path  ·  solo", { x: 0.8, y: 6.27, w: 5, h: 0.3, fontSize: 12, color: K.mute });

    // A mock Channel Rack with Gnomon's ring on "+" and its card beside it.
    box(s, 7.2, 1.15, 5.5, 4.6, { rectRadius: 0.14, objectName: "mock rack",
      shadow: { type: "outer", color: "000000", blur: 24, offset: 8, angle: 90, opacity: 0.55 } });
    T(s, "Channel rack", { x: 7.45, y: 1.33, w: 3, h: 0.25, fontSize: 11, color: K.dim });
    const rows = [["808 Kick", [0, 4, 8, 12]], ["808 Clap", [4, 12]], ["808 HiHat", [2, 6, 10, 14]], ["808 Snare", []]];
    rows.forEach(([name, lit], r) => {
      const y = 1.85 + r * 0.55;
      box(s, 7.45, y, 1.3, 0.36, { rectRadius: 0.06, fill: { color: K.surf2 }, line: { type: "none" }, objectName: "channel " + name });
      T(s, name, { x: 7.57, y, w: 1.15, h: 0.36, fontSize: 11, valign: "middle" });
      let x = 8.95;
      for (let k = 0; k < 16; k++) {
        const on = lit.includes(k), grp = Math.floor(k / 4) % 2;
        s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
          x, y: y + 0.03, w: 0.17, h: 0.3, rectRadius: 0.03,
          fill: on ? { color: K.ink, transparency: 12 } : { color: grp ? K.line : K.surf2 },
          line: { type: "none" }, objectName: `step ${name} ${k + 1}`,
        });
        x += 0.17 + 0.05 + (k % 4 === 3 ? 0.05 : 0);
      }
    });
    ring(s, 7.39, 4.09, 1.42, 0.48, H.accent1, "ring on plus", 0.09);
    box(s, 7.45, 4.15, 1.3, 0.36, { rectRadius: 0.06, fill: { color: K.surf2 }, line: { type: "none" }, objectName: "plus button" });
    T(s, "+", { x: 7.45, y: 4.15, w: 1.3, h: 0.36, fontSize: 16, align: "center", valign: "middle" });

    box(s, 9.15, 4.2, 3.3, 1.3, { rectRadius: 0.12, line: { color: K.line, width: 1 }, objectName: "gnomon card",
      shadow: { type: "outer", color: "000000", blur: 18, offset: 6, angle: 90, opacity: 0.6 } });
    dot(s, 9.35, 4.4, 0.08, K.good, "card dot 1");
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 9.49, y: 4.4, w: 0.24, h: 0.08, rectRadius: 0.04, fill: { color: K.ring }, line: { type: "none" }, objectName: "card dot 2" });
    dot(s, 9.79, 4.4, 0.08, K.line, "card dot 3");
    dot(s, 9.93, 4.4, 0.08, K.line, "card dot 4");
    T(s, "Step 2 of 6", { x: 10.15, y: 4.33, w: 2, h: 0.22, fontSize: 10, color: K.mute });
    T(s, "Click + to add a channel", { x: 9.35, y: 4.6, w: 3.0, h: 0.32, fontFace: F.semi, fontSize: 14 });
    T(s, "A channel is one instrument row.", { x: 9.35, y: 4.98, w: 3.0, h: 0.3, fontSize: 11, color: K.dim });

    s.addNotes(
`TIMING (10 min): title 0:00 · problem 0:15 · demo 0:50–4:00 · architecture 4:00 · inside a step 4:50 · side questions 5:30 · decision 6:00 · evidence 6:45 · failure 7:20 · recovery 8:20 · limits 9:00 · close 9:35. If running long, skip side questions (the demo showed it) and say limits in one breath.
0:00–0:15. Name, one line.
"I'm Mokhtar. This is Gnomon: a guide that sits on top of pro apps like FL Studio, rings the next control, and moves on the moment you've done it. You make every click."
What's on the slide is what the product looks like: the ring on '+' and the card beside it.`);
  }

  // =====================================================================
  // 2. Who needs this
  // =====================================================================
  {
    const s = content("Opening");
    s.addText("01  ·  WHO NEEDS THIS", { placeholder: "kicker" });
    s.addText("A beginner in a pro app has no one to show them", { placeholder: "title" });
    T(s, "FL Studio, Excel, Word: deep apps. Their built-in AI answers questions or does the work for you; finding your way is still on you.",
      { x: 0.6, y: 1.6, w: 12.1, h: 0.35, fontSize: 15, color: K.dim });

    const lanes = [
      ["Tutorial", "repeats every step", ["Pause the video", "Switch to FL", "Hunt for the button", "Lose your place", "Rewind  ↺"], false],
      ["Chatbot", "repeats every step", ["Take a screenshot", "Paste and explain", "It guesses from pixels", "Do the step", "Screenshot again  ↺"], false],
      ["Gnomon", "ask questions any time", ["Ask once", "Ring on the control", "You click", "It reads the change", "Next ring, ~60 ms"], true],
    ];
    lanes.forEach(([name, sub, chips, ours], li) => {
      const y = 2.3 + li * 1.0;
      T(s, name, { x: 0.6, y: y + 0.05, w: 1.7, h: 0.3, fontFace: F.semi, fontSize: 16, color: ours ? K.ink : K.dim });
      T(s, sub, { x: 0.6, y: y + 0.38, w: 1.75, h: 0.25, fontSize: 11, color: K.mute });
      if (ours) ring(s, 2.45 + 4 * 2.09, y, 1.86, 0.66, H.accent1, "ring on next ring", 0.1);
      chips.forEach((c, k) => {
        const x = 2.45 + k * 2.09;
        box(s, x, y, 1.86, 0.66, {
          fill: ours ? { color: K.ring, transparency: 86 } : { color: K.surf },
          line: { color: ours ? K.ring : K.surf2, width: 1, transparency: ours ? 40 : 0 },
          objectName: `${name} ${k + 1}`,
        });
        T(s, c, { x: x + 0.1, y, w: 1.66, h: 0.66, fontSize: 13, color: ours ? K.ink : K.dim, align: "center", valign: "middle" });
        if (k < 4) T(s, "›", { x: x + 1.86, y, w: 0.23, h: 0.66, fontSize: 16, color: K.mute, align: "center", valign: "middle" });
      });
    });

    T(s, [
      { text: "The decision this informs: ", options: { fontFace: F.semi, color: K.ink } },
      { text: "does a pro app need its own built-in AI, or can a small adapter give it a guide from the outside?", options: { color: K.dim } },
    ], { x: 0.6, y: 5.5, w: 12.1, h: 0.5, fontSize: 15, valign: "middle" });

    progress(s, 1);
    s.addNotes(
`0:15–0:50. The problem.
"Picture a beginner in FL Studio. Its own assistant, Gopher, answers from the manual, and in FL 2026 it can make the change for you, but nobody shows them where things are. So they pause a YouTube tutorial, alt-tab, hunt for the button, lose their place, rewind. Or they screenshot into a chatbot that guesses from pixels and has no idea whether they did the step."
"Both loops repeat on every single step. Gnomon is asked once, then follows you, and you can ask it anything along the way."
The decision it informs: whether an app needs its own AI, or whether a small adapter from outside is enough.
If asked about a baseline: "I haven't timed the tutorial way against Gnomon on the same task yet."`);
  }

  // =====================================================================
  // 2b. The app, as a beginner sees it: full-bleed FL screenshot
  // =====================================================================
  {
    const s = content("Opening");
    // 1280x670 capture; cover the 13.333 x 7.5 slide, cropping the sides.
    s.addImage({ path: path.join(__dirname, "assets", "fl-busy.jpg"), x: 0, y: 0, w: 7.5 * 1280 / 670, h: 7.5,
      sizing: { type: "cover", w: 13.333, h: 7.5 }, altText: "FL Studio: browser, mixer with 16 inserts, playlist, toolbar",
      objectName: "fl screenshot" });
    box(s, 0.6, 6.35, 3.95, 0.62, { rectRadius: 0.31, fill: { color: K.bg, transparency: 8 },
      line: { color: K.ring, width: 1.25 }, objectName: "caption pill",
      shadow: { type: "outer", color: "000000", blur: 20, offset: 4, angle: 90, opacity: 0.6 } });
    T(s, "Where would you click first?", { x: 0.85, y: 6.35, w: 3.6, h: 0.62, fontSize: 18, valign: "middle" });
    s.addNotes(
`0:50. Let it land. Say nothing for two or three seconds.
"This is FL Studio. One project, one view. You want to make something. Where do you click first?"
Pause. "That's the problem. Let me show you Gnomon doing it."`);
  }

  // =====================================================================
  // 3. Demo
  // =====================================================================
  pres.addSection({ title: "Demo" });
  {
    const s = content("Demo");
    s.addText("02  ·  LIVE", { placeholder: "kicker" });
    s.addText("Live, on this laptop: FL Studio, then Excel", { placeholder: "title" });

    kickerLabel(s, "HOW I ASK", 0.6, 1.8, 5.4);
    const keys = [["Ctrl", 1.1], ["Alt", 1.0], ["G", 0.75]];
    let kx = 0.6;
    keys.forEach(([k, w], i) => {
      box(s, kx, 2.15, w, 0.7, { rectRadius: 0.12, fill: { color: K.surf2 }, line: { color: K.line, width: 1 }, objectName: "key " + k,
        shadow: { type: "outer", color: "000000", blur: 4, offset: 3, angle: 90, opacity: 0.6 } });
      T(s, k, { x: kx, y: 2.15, w, h: 0.7, fontFace: F.semi, fontSize: 17, align: "center", valign: "middle" });
      kx += w;
      if (i < 2) { T(s, "+", { x: kx, y: 2.15, w: 0.4, h: 0.7, fontSize: 18, color: K.mute, align: "center", valign: "middle" }); kx += 0.4; }
    });
    T(s, "then I type what I want, in my own words.", { x: 0.6, y: 3.0, w: 5.4, h: 0.6, fontSize: 14, color: K.dim });

    kickerLabel(s, "TWO APPS", 0.6, 3.85, 5.4);
    [["FL Studio", "a blank project", "music"], ["Excel", "a sheet of 150 orders", "data"]].forEach(([a, b, c], i) => {
      const x = 0.6 + i * 2.8;
      box(s, x, 4.15, 2.6, 1.3, { rectRadius: 0.12, objectName: "app tile " + a });
      T(s, c.toUpperCase(), { x: x + 0.22, y: 4.3, w: 2.2, h: 0.22, fontFace: F.mono, fontSize: 9.5, color: K.ring, charSpacing: 1.5 });
      T(s, a, { x: x + 0.22, y: 4.55, w: 2.2, h: 0.4, fontFace: F.semi, fontSize: 18 });
      T(s, b, { x: x + 0.22, y: 4.97, w: 2.2, h: 0.3, fontSize: 12.5, color: K.dim });
    });

    kickerLabel(s, "WHAT TO WATCH FOR", 6.6, 1.8, 5);
    const steps = [
      ["Ask", "it may ask one question first"],
      ["Ring", "on the next control to click"],
      ["I click", "it moves on by itself: no Next button"],
      ["Look", "where the app can’t say, vision finds it"],
      ["Ask anything", "a side question mid-task, then Show me"],
      ["Done", "I confirm; it never clicks for me"],
    ];
    rule(s, 6.79, 2.35, 6.79, 5.45, K.line, 1, "step line");
    ring(s, 6.52, 2.72, 6.18, 0.52, H.accent1, "ring on step 2", 0.1);
    steps.forEach(([a, b], i) => {
      const y = 2.15 + i * 0.62;
      dot(s, 6.71, y + 0.12, 0.16, i === 1 ? K.ring : i === 0 ? K.good : K.line, "step dot " + (i + 1));
      T(s, [
        { text: a + "   ", options: { fontFace: F.semi, fontSize: 15, color: K.ink } },
        { text: b, options: { fontSize: 13, color: K.dim } },
      ], { x: 7.05, y, w: 5.6, h: 0.4, valign: "middle" });
    });
    const watch = ["Moves on by itself", "Never clicks for you", "Ask anything mid-task"];
    watch.forEach((w, i) => {
      const x = 6.6 + i * 2.06;
      box(s, x, 5.85, 1.96, 0.5, { rectRadius: 0.25, fill: { color: K.surf }, line: { color: K.line, width: 1 }, objectName: "watch " + (i + 1) });
      T(s, w, { x, y: 5.85, w: 1.96, h: 0.5, fontFace: F.semi, fontSize: 12, align: "center", valign: "middle" });
    });

    progress(s, 3);
    s.addNotes(
`0:50–4:00. Switch to the live screen. Gnomon is already running.
Staged beforehand: loopMIDI, then FL with an empty project and the Gnomon script reloaded; Excel with presentation/demo/Orders.xlsx open. One warm-up request done. No game running, notifications off.
FL: Ctrl+Alt+G, type the request. Answer its question if it asks one. Click the ringed control. SAY ALOUD: "I didn't press next. It read the app." When a ring comes from vision, point that out. If there's a sound choice, use Hear it and pick by ear. Ask one side question mid-task and press Show me. Press Done.
Excel (about 45 s): switch to Orders.xlsx, Ctrl+Alt+G, type the request. Prove the result in the sheet afterwards.
Three points to land: it moves on by itself · it never clicks for you · you can ask it anything mid-task.
If anything breaks: say what broke, then replay a logged run or the backup video. A failure handled calmly is evidence too.`);
  }

  // =====================================================================
  // 3b. Alternatives: what else a beginner can use, and where Gnomon differs
  // =====================================================================
  pres.addSection({ title: "Alternatives" });
  {
    const s = content("Alternatives");
    s.addText("03  ·  ALTERNATIVES", { placeholder: "kicker" });
    s.addText("What a beginner can use today", { placeholder: "title" });

    const hdr = ["", "Points on your screen", "Knows you did the step", "You make the clicks", "Each step costs", "Works in"];
    const data = [
      ["Tutorial video", "in the video, not yours", "no", "yes", "nothing", "any app"],
      ["Chatbot + screenshot", "describes it in words", "no: screenshot again", "yes", "a screenshot + a model call", "any app"],
      ["Gopher, in FL Studio", "no: answers in its panel", "—", "2026: it does it", "—", "FL Studio only"],
      ["HeyClicky", "yes: its cursor flies there", "no: only when you ask", "yes", "a screenshot + a model call", "any app · voice"],
      ["Copilot Vision", "yes: highlights the control", "usually not: ask again", "yes", "a model call on the screen", "any window · voice · M365"],
      ["Computer-use agent", "no: it acts itself", "yes", "no: it clicks", "a screenshot + a model call", "any app"],
      ["Gnomon", "yes: a ring on it", "yes: from the app", "yes", "nothing: a fact check", "any app; instant with an adapter"],
    ];
    const bottom = (c) => [{ type: "none" }, { type: "none" }, { pt: 0.75, color: c }, { type: "none" }];
    const rowsT = [hdr.map((h) => ({ text: h, options: { color: K.mute, fontSize: 10.5, border: bottom(H.accent4) } }))];
    data.forEach((r, i) => {
      const last = i === data.length - 1;
      rowsT.push(r.map((v, j) => ({ text: v, options: {
        color: last ? K.ink : j === 0 ? K.ink : K.dim, fontFace: last || j === 0 ? F.semi : F.body, fontSize: 11.5,
        border: bottom(last ? H.dk1 : H.accent6) } })));
    });
    const ty = 1.7, hh = 0.4, rh = 0.46;
    ring(s, 0.5, ty + hh + 6 * rh + 0.02, 12.3, rh - 0.04, H.accent1, "ring on gnomon row", 0.08);
    s.addTable(rowsT, { x: 0.6, y: ty, w: 12.1, colW: [1.95, 2.05, 1.9, 1.45, 2.2, 2.55], rowH: [hh, rh, rh, rh, rh, rh, rh, rh],
      margin: [0, 0.08, 0, 0.08], valign: "middle", fontFace: F.body, fill: { color: H.dk1, transparency: 100 }, objectName: "alternatives table" });

    const cards = [
      ["WHERE IT WINS", K.good, "HeyClicky and Copilot point too, but look only when asked. Gnomon reads the app: it knows a step is done in ~60 ms, catches a wrong click, and steps cost nothing (synth task: ~10¢)."],
      ["WHERE IT LOSES", K.amber, "Without an adapter it falls back to accessibility and vision: slower, less sure. One app per task (its own dialogs, like Save As, are fine); the others can span apps."],
    ];
    cards.forEach(([k, c, t], i) => {
      const x = 0.6 + i * 6.15;
      box(s, x, 5.55, 5.95, 1.25, { rectRadius: 0.1, objectName: "alt card " + (i + 1) });
      kickerLabel(s, k, x + 0.22, 5.66, 4, c);
      T(s, t, { x: x + 0.22, y: 5.92, w: 5.55, h: 0.8, fontSize: 12.5, color: K.dim });
    });

    progress(s, 4);
    s.addNotes(
`Alternatives. "You've just seen it. Here's what else a beginner has."
Tutorial video: shows the click in someone else's FL, then you hunt for it in yours.
Chatbot with a screenshot: describes where to click in words; to go on, you screenshot again.
Gopher: FL Studio's own assistant since FL Studio 2025, trained on the manual, in its own panel. In FL Studio 2026 it became agentic: it changes your project (levels, plugin parameters, routing) after you press Approve. It answers or does it; nothing published says it points at the control and waits for you.
HeyClicky: hold a key and talk; your words and a screenshot go to Claude, its cursor flies to the control and it answers out loud. It looks only while you hold the key, so after each step you ask again. (The user tried it: it pointed correctly, decently fast but not instant.)
Copilot Vision with Highlights: the closest big one. Microsoft's support page: vision runs only during a voice chat (microphone needed), you share a window, it "might highlight parts of the screen, but it won't click, type, or scroll", it analyses "the visual content", and it needs Microsoft 365 Personal, Family or Premium or a Copilot licence. A hands-on review (Windows Central, mid-2025) found it "usually doesn't understand if you completed the task": it guides like phone tech support, so you ask again after each step.
So the difference: they point, but look only when asked. Gnomon reads the app, so it knows the moment you did the step, moves on in about 60 ms, and catches a wrong click. The price is an adapter per app; that's the decision on the next slides.
Computer-use agents (Claude computer use, ChatGPT agent): they do the task, so you don't learn it.
Gnomon's spot: points, knows from the app that you did it, and moves on, while you make every click. Where it loses: an adapter per app.
Sources (checked 2026-12-04/05): Microsoft support, "Get started with vision in Microsoft Copilot"; Windows Central, "I've tried Copilot Vision"; github.com/farzaa/clicky (HeyClicky's open-source origin); Windows blog 2025-06-12 (Copilot Vision Highlights); MusicRadar on FL Studio 2025's Gopher and on the 2026 agentic Gopher; Image-Line's manual, "Gopher control".`);
  }

  // =====================================================================
  // 4. How it works
  // =====================================================================
  pres.addSection({ title: "How it works" });
  {
    const s = content("How it works");
    s.addText("04  ·  HOW IT WORKS", { placeholder: "kicker" });
    s.addText("A model plans once. Facts move it forward", { placeholder: "title" });

    const boxes = [
      ["The app", "FL Studio, Excel, Word, or any Windows app"],
      ["Adapters", "read live state as facts: Office COM, an FL MIDI script, UI Automation"],
      ["Planner", "Opus 5.5 fast writes the plan once: steps, each with a check on facts"],
      ["Local engine", "re-checks facts on every change; next step in ~60 ms, no model call"],
      ["Overlay", "a ring on the control and a card with what and why"],
    ];
    const bw = 2.1, gap = 0.4, by = 1.95, bh = 1.45;
    ring(s, 0.6 + 3 * (bw + gap), by, bw, bh, H.accent1, "ring on engine", 0.12);
    boxes.forEach(([a, b], i) => {
      const x = 0.6 + i * (bw + gap);
      box(s, x, by, bw, bh, {
        rectRadius: 0.12,
        fill: i === 3 ? { color: K.ring, transparency: 88 } : { color: K.surf },
        line: { color: i === 3 ? K.ring : K.surf2, width: 1, transparency: i === 3 ? 100 : 0 },
        objectName: "box " + a,
      });
      T(s, a, { x: x + 0.18, y: by + 0.17, w: bw - 0.36, h: 0.3, fontFace: F.semi, fontSize: 15 });
      T(s, b, { x: x + 0.18, y: by + 0.55, w: bw - 0.32, h: 0.85, fontSize: 11.5, color: K.dim, lineSpacingMultiple: 1.05 });
      if (i < 4) arrow(s, x + bw + 0.07, by + bh / 2, x + bw + gap - 0.07, by + bh / 2, K.mute, "arrow " + (i + 1));
    });
    // the loop back: you act in the app
    const ly = 3.72;
    rule(s, 0.6 + 4 * (bw + gap) + bw / 2, by + bh + 0.07, 0.6 + 4 * (bw + gap) + bw / 2, ly, K.mute, 1.25, "loop down");
    rule(s, 0.6 + bw / 2, ly, 0.6 + 4 * (bw + gap) + bw / 2, ly, K.mute, 1.25, "loop across");
    arrow(s, 0.6 + bw / 2, ly, 0.6 + bw / 2, by + bh + 0.07, K.mute, "loop up");
    box(s, 4.35, ly - 0.17, 4.6, 0.34, { rectRadius: 0.17, fill: { color: K.bg }, line: { color: K.surf2, width: 1 }, objectName: "loop label" });
    T(s, "You do the action. The app changes. The adapters see it.", { x: 4.35, y: ly - 0.17, w: 4.6, h: 0.34, fontSize: 11, color: K.dim, align: "center", valign: "middle" });

    kickerLabel(s, "CALLED ONLY WHEN A FACT CAN’T ANSWER", 0.6, 4.2, 6);
    const helpers = [
      ["Step check  ·  Sonnet 5.5", "when no fact can tell if a step is done; ~2.1 s, 0.5¢"],
      ["Vision  ·  Haiku, then Sonnet", "finds a control no adapter can name; median 1.3 s"],
      ["Side questions", "ask what or why mid-task; Show me points at it"],
    ];
    helpers.forEach(([a, b], i) => {
      const x = 0.6 + i * 4.1;
      box(s, x, 4.5, 3.9, 0.82, { rectRadius: 0.1, fill: { color: K.surf, transparency: 100 }, line: { color: K.line, width: 1, dashType: "dash" }, objectName: "helper " + (i + 1) });
      T(s, a, { x: x + 0.18, y: 4.6, w: 3.6, h: 0.28, fontFace: F.semi, fontSize: 13 });
      T(s, b, { x: x + 0.18, y: 4.9, w: 3.6, h: 0.35, fontSize: 11.5, color: K.dim });
    });

    kickerLabel(s, "WHO DECIDES", 0.6, 5.55, 4);
    const who = [
      ["The agent", "the plan, the targets, the options", K.ring],
      ["The rules", "plan schema, one repair round, checks only on known facts, no silent re-plans", K.mute],
      ["You", "every action, every Reroute, every Done", K.good],
    ];
    who.forEach(([a, b, c], i) => {
      const x = 0.6 + i * 4.1;
      dot(s, x, 5.93, 0.13, c, "who dot " + (i + 1));
      T(s, a, { x: x + 0.25, y: 5.83, w: 3.6, h: 0.3, fontFace: F.semi, fontSize: 14 });
      T(s, b, { x: x + 0.25, y: 6.15, w: 3.6, h: 0.5, fontSize: 12, color: K.dim });
    });

    progress(s, 5);
    s.addNotes(
`Architecture.
"Adapters turn the app into facts: Excel and Word through COM, FL through a MIDI script, anything else through UI Automation."
"Opus 5.5 fast plans once. Each step carries a check written on those facts. From then on a local engine re-checks the facts on every change and moves on in about 60 milliseconds (median 56 ms), with no model call."
"Models come back only where a fact can't answer: Sonnet checks a step from a screenshot, vision finds a control no adapter can name, and side questions."
Who decides: the agent picks the plan, targets and options. The rules enforce the schema, one repair round, checks on known facts only, no silent re-plans. You approve every action, every Reroute, every Done.`);
  }

  // =====================================================================
  // 4b. The planner and the adapters: what goes in, what comes out
  // =====================================================================
  {
    const s = content("How it works");
    s.addText("05  ·  THE PLANNER AND THE ADAPTERS", { placeholder: "kicker" });
    s.addText("What the planner gets, and what it decides", { placeholder: "title" });

    const cols = [
      ["AN ADAPTER", "One small class per app, the only app-specific code. Word 411 lines, Excel 605, FL ~990.", [
        ["Facts", "what it reads and means; every change, live"],
        ["Pointing", "an exact box, or the panel it’s in"],
        ["Content", "what’s installed: FL’s presets, packs, plugins"],
        ["Know-how", "a short primer on how the app works"],
      ], K.good],
      ["THE PLANNER GETS", "Gathered while you type; the stable parts are cached.", [
        ["Your request", "and this window’s last few requests"],
        ["A screenshot", "of the app window"],
        ["The facts now", "and the list of facts it may use"],
        ["Controls and content", "named controls on screen, matching presets"],
      ], K.ring],
      ["IT DECIDES", "Opus 5.5 fast, once, streamed: step 1 shows in ~1.9 s.", [
        ["Plan, ask or recipe", "one question with choices when it must"],
        ["Each step", "what to click, why, and where (the target)"],
        ["When it’s done", "a condition on facts the engine checks"],
        ["Mistakes to catch", "and where the user should choose by ear"],
      ], K.amber],
    ];
    const cw = 3.85, cg = 0.28, cy = 1.75, ch = 4.0;
    cols.forEach(([k, sub, items, c], i) => {
      const x = 0.6 + i * (cw + cg);
      box(s, x, cy, cw, ch, { rectRadius: 0.12, objectName: "col " + k });
      kickerLabel(s, k, x + 0.25, cy + 0.22, cw - 0.5, c);
      T(s, sub, { x: x + 0.25, y: cy + 0.52, w: cw - 0.5, h: 0.62, fontSize: 11.5, color: K.mute });
      items.forEach(([a, b], j) => {
        const y = cy + 1.25 + j * 0.68;
        dot(s, x + 0.25, y + 0.1, 0.1, c, `${k} dot ${j + 1}`);
        T(s, a, { x: x + 0.47, y, w: cw - 0.7, h: 0.28, fontFace: F.semi, fontSize: 13.5 });
        T(s, b, { x: x + 0.47, y: y + 0.28, w: cw - 0.7, h: 0.3, fontSize: 11.5, color: K.dim });
      });
      if (i < 2) arrow(s, x + cw + 0.03, cy + ch / 2, x + cw + cg - 0.03, cy + ch / 2, K.mute, "arrow col " + (i + 1));
    });

    box(s, 0.6, 5.98, 12.1, 0.68, { rectRadius: 0.1, fill: { color: K.bg }, line: { color: K.surf2, width: 1 }, objectName: "checks strip" });
    T(s, [
      { text: "From today’s run:  ", options: { fontFace: F.semi, color: K.ink } },
      { text: "FL’s script reports ", options: { color: K.dim } },
      { text: "plugin.focused", options: { fontFace: F.mono, color: K.ink, fontSize: 12 } },
      { text: "; the plan’s step waited for ", options: { color: K.dim } },
      { text: "plugin.focused == \"FLEX\"", options: { fontFace: F.mono, color: K.ring, fontSize: 12 } },
      { text: " and moved on 0.35 s after the click, with no model call.", options: { color: K.dim } },
    ], { x: 0.85, y: 5.98, w: 11.7, h: 0.68, fontSize: 12.5, valign: "middle" });

    progress(s, 6);
    s.addNotes(
`The planner and the adapters.
An adapter is the only app-specific code: one small Python class per app. It says which facts it can read and what each means, publishes every change live, finds a control (an exact box in Office, the right panel in FL), and for FL also lists what's installed (presets, packs, plugins) plus a short primer. Word 411 lines, Excel 605, FL about 990.
The planner gets: the request and this window's last few requests; a screenshot of the app window; the facts now and the catalogue of facts it may use in conditions; the named controls on screen; and the installed content matching the request. The catalogue and primer are the same on every request, so they're a cached block.
It decides, once and streamed so step 1 shows in about 1.9 s: plan, ask one question with choices, or use a hand-verified recipe. Each step: caption, why, target (label, where, hover names), done_when as a condition on facts, mistakes to catch, and explore steps where the user picks by ear.
Then local checks: every condition must use known facts, every target must be pointable; one repair round if not. After that the engine runs the plan without the model.
Example from today: done_when 'plugin.focused == "FLEX"' — FL's script reports that, so the step moved on 0.35 s after the click.`);
  }

  // =====================================================================
  // 5. Inside a step (the real FLEX step from run 20261205-024531)
  // =====================================================================
  {
    const s = content("How it works");
    s.addText("06  ·  INSIDE A STEP  ·  FROM THE PLAN IN RUN 20261205-024531", { placeholder: "kicker" });
    s.addText("Each step carries its own proof that it’s done", { placeholder: "title" });

    box(s, 0.6, 1.9, 6.0, 3.55, { rectRadius: 0.12, fill: { color: K.bg }, line: { color: K.surf2, width: 1 }, objectName: "code panel" });
    const LH = 0.39, cy = 2.12;
    ring(s, 0.78, cy + 0.215 + 5 * LH - 0.18, 5.64, 0.36, H.accent1, "ring on done_when", 0.06);
    const code = [
      [["  \"caption\":   ", K.dim], ["\"Choose FLEX\",", K.ink]],
      [["  \"target\":    ", K.dim], ["{ \"label\": \"FLEX\",", K.ink]],
      [["                 ", K.dim], ["\"within\": \"menu\",", K.ink]],
      [["                 ", K.dim], ["\"hover\": [\"FLEX\"] },", K.ink]],
      [["  \"needs\":     ", K.dim], ["\"menu.open == True\",", K.ink]],
      [["  \"done_when\": ", K.dim], ["\"grows(channel.names)\",", K.ring]],
      [["  \"explore\":   ", K.dim], ["false", K.ink]],
    ];
    const runs = [];
    code.forEach((line, li) => line.forEach(([t, c], ti) =>
      runs.push({ text: t, options: { color: c, breakLine: ti === line.length - 1 && li < code.length - 1 } })));
    T(s, runs, { x: 0.9, y: cy, w: 5.6, h: code.length * LH, fontFace: F.mono, fontSize: 13, lineSpacing: 28 });

    const notes = [
      ["target", K.dim, "Where the ring goes. Adapters find it by name first; vision only when they can’t."],
      ["needs", K.dim, "Must stay true while you’re on the step. If the menu closes early, it steps back."],
      ["done_when", K.ring, "A condition on live facts, parsed but never executed. It turned true 7 ms after the click, and the next ring was up. No model call."],
      ["explore", K.dim, "For matters of taste. The next step offered SYN Hasti, SYN Mona, SYN Sarina; Hear it played each; you press Use this one."],
    ];
    notes.forEach(([k, c, t], i) => {
      const y = 1.95 + i * 0.9;
      T(s, k, { x: 7.0, y, w: 5.7, h: 0.25, fontFace: F.mono, fontSize: 12, color: c });
      T(s, t, { x: 7.0, y: y + 0.28, w: 5.7, h: 0.6, fontSize: 13, color: K.dim });
    });

    kickerLabel(s, "BEFORE A STEP REACHES THE SCREEN", 0.6, 5.65, 6);
    const flow = ["Streamed: step 1 shows at 1.9 s", "Local checks: unknown fact, bad condition, already true", "Any error: one repair round", "The engine takes it from there"];
    flow.forEach((t, k) => {
      const x = 0.6 + k * 3.09;
      box(s, x, 5.95, 2.86, 0.6, { rectRadius: 0.1, objectName: "check " + (k + 1) });
      T(s, t, { x: x + 0.12, y: 5.95, w: 2.62, h: 0.6, fontSize: 12, color: K.dim, align: "center", valign: "middle" });
      if (k < 3) T(s, "›", { x: x + 2.86, y: 5.95, w: 0.23, h: 0.6, fontSize: 16, color: K.mute, align: "center", valign: "middle" });
    });

    progress(s, 7);
    s.addNotes(
`[NEW, DRAFT: keep or cut] The engineering core in one step.
This is the real FLEX step Opus wrote in the friend's run (plan cost $0.064; step 1 on screen at 1.91 s).
- target: label, area and hover text. The pointing ladder tries adapters by name first; vision only if they can't name it. Here vision found FLEX in 0.79 s.
- needs: must hold while you're on the step; the menu closing early steps back.
- done_when: grows(channel.names). A Python-subset condition parsed with ast and never executed; a missing fact is just false. The click added a channel, the condition turned true, and the next ring was on screen 7.1 ms later.
- explore: the step after this one was an explore step with four presets; Hear it plays each, and only Use this one finishes it.
Before a step shows: it's streamed (step 1 shows while the rest is written), checked locally, and any error goes back to the planner once.`);
  }

  // =====================================================================
  // 6. Side questions
  // =====================================================================
  {
    const s = content("How it works");
    s.addText("07  ·  ASK IT ANYTHING, MID-TASK", { placeholder: "kicker" });
    s.addText("A side question never derails the task", { placeholder: "title" });

    // mock question popup
    box(s, 0.6, 1.9, 5.7, 4.65, { rectRadius: 0.14, line: { color: K.line, width: 1 }, objectName: "popup",
      shadow: { type: "outer", color: "000000", blur: 18, offset: 6, angle: 90, opacity: 0.5 } });
    T(s, "Ask Gnomon", { x: 0.85, y: 2.1, w: 3, h: 0.3, fontFace: F.semi, fontSize: 13 });
    box(s, 4.75, 2.08, 1.3, 0.32, { rectRadius: 0.06, fill: { color: K.surf2 }, line: { color: K.line, width: 1 }, objectName: "popup keycap" });
    T(s, "Ctrl+Alt+W", { x: 4.75, y: 2.08, w: 1.3, h: 0.32, fontFace: F.mono, fontSize: 10, align: "center", valign: "middle" });
    box(s, 2.0, 2.65, 4.05, 0.62, { rectRadius: 0.14, fill: { color: K.ring, transparency: 82 }, line: { type: "none" }, objectName: "question bubble" });
    T(s, "i dont know what a c e are help me out", { x: 2.15, y: 2.65, w: 3.8, h: 0.62, fontSize: 13, valign: "middle" });
    [4.6, 4.1, 4.4, 2.6].forEach((w, i) => s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: 0.85, y: 3.55 + i * 0.3, w: w * 0.98, h: 0.13, rectRadius: 0.06, fill: { color: K.line }, line: { type: "none" }, objectName: "answer line " + (i + 1) }));
    T(s, "Answer streams in: first words at 1.75 s, 2.5¢", { x: 0.85, y: 4.8, w: 5.2, h: 0.28, fontSize: 11, color: K.mute });
    ring(s, 0.85, 5.3, 1.4, 0.44, H.accent1, "ring on show me", 0.08);
    box(s, 0.85, 5.3, 1.4, 0.44, { rectRadius: 0.08, fill: { color: K.surf2 }, line: { type: "none" }, objectName: "show me" });
    T(s, "Show me", { x: 0.85, y: 5.3, w: 1.4, h: 0.44, fontFace: F.semi, fontSize: 12, align: "center", valign: "middle" });
    box(s, 2.45, 5.3, 1.4, 0.44, { rectRadius: 0.08, fill: { color: K.surf2 }, line: { type: "none" }, objectName: "guide me" });
    T(s, "Guide me", { x: 2.45, y: 5.3, w: 1.4, h: 0.44, fontSize: 12, color: K.dim, align: "center", valign: "middle" });
    T(s, "→ rang the Piano roll, found by vision", { x: 0.85, y: 5.95, w: 5.2, h: 0.28, fontSize: 11, color: K.mute });

    kickerLabel(s, "WHAT GOES WITH THE QUESTION", 6.8, 1.95, 5);
    const sent = [
      ["A screenshot of the app window", "on by default, one click to turn off"],
      ["Live facts, the plan, the step you’re on", "the context, for free"],
      ["What you did earlier this session", "the last few requests in this window"],
    ];
    sent.forEach(([a, b], i) => {
      const y = 2.3 + i * 0.62;
      dot(s, 6.8, y + 0.1, 0.11, K.ring, "sent dot " + (i + 1));
      T(s, [
        { text: a + "   ", options: { fontFace: F.semi, fontSize: 14, color: K.ink } },
        { text: b, options: { fontSize: 12, color: K.dim } },
      ], { x: 7.05, y, w: 5.65, h: 0.5 });
    });
    T(s, "So “why can’t I do that?” needs no backstory.", { x: 6.8, y: 4.2, w: 5.9, h: 0.35, fontSize: 15, color: K.ink });

    kickerLabel(s, "WHAT COMES BACK", 6.8, 4.8, 5);
    T(s, [
      { text: "Plain text from Sonnet 5.5, streamed. ", options: { color: K.ink } },
      { text: "Show me rings the control it named, through the same pointing ladder. Guide me turns the answer into a plan.", options: { color: K.dim } },
    ], { x: 6.8, y: 5.1, w: 5.9, h: 0.7, fontSize: 13 });
    T(s, "It never touches the engine, so the running task can’t break.", { x: 6.8, y: 5.95, w: 5.9, h: 0.3, fontFace: F.semi, fontSize: 13, color: K.good });

    progress(s, 8);
    s.addNotes(
`[NEW, DRAFT: keep or cut] Side questions.
Two real questions from the friend's run 20261205-024531:
- "where do i find smigen boom sfx": first words in 1.4 s, 2.4 cents, Show me pointed at the Browser.
- "i dont know what a c e are help me out": first words in 1.75 s, 2.5 cents, Show me rang the Piano roll (found by vision).
How it works: the popup (Ctrl+Alt+W, or ? on the card) sends the question to Sonnet 5.5 with a fresh screenshot of the app window, the live facts, the plan and the step you're on, and what you did earlier this session. It streams plain text. Two optional hidden lines, SHOW: and GUIDE:, become the Show me and Guide me buttons.
It never touches the engine: the task you're in keeps running, and you go straight back to it.
This is what screenshot-and-chat can't do: you never have to explain what you're doing.`);
  }

  // =====================================================================
  // 7. The decision
  // =====================================================================
  {
    const s = content("How it works");
    s.addText("08  ·  THE DECISION I DEFEND", { placeholder: "kicker" });
    s.addText("Check each step with facts, not screenshots", { placeholder: "title" });

    ring(s, 0.6, 1.95, 5.85, 2.75, H.accent1, "ring on fact check", 0.16);
    kickerLabel(s, "WHAT GNOMON DOES", 0.9, 2.2, 5, K.ring);
    T(s, "Read a fact", { x: 0.9, y: 2.5, w: 5, h: 0.4, fontFace: F.semi, fontSize: 18 });
    T(s, "56 ms", { x: 0.9, y: 2.9, w: 5.3, h: 1.0, fontFace: F.light, fontSize: 60 });
    T(s, "median, click to next ring  ·  $0  ·  no model call", { x: 0.9, y: 3.92, w: 5.3, h: 0.3, fontSize: 14, color: K.dim });
    T(s, "n = 100 advances, every logged run; 90% under 153 ms", { x: 0.9, y: 4.27, w: 5.3, h: 0.3, fontFace: F.mono, fontSize: 11, color: K.mute });

    box(s, 6.85, 1.95, 5.85, 2.75, { rectRadius: 0.16, fill: { color: K.surf }, line: { color: K.surf2, width: 1 }, objectName: "screenshot panel" });
    kickerLabel(s, "WHAT A SCREENSHOT AGENT DOES", 7.15, 2.2, 5);
    T(s, "Ask a model about pixels", { x: 7.15, y: 2.5, w: 5, h: 0.4, fontFace: F.semi, fontSize: 18, color: K.dim });
    T(s, "2.1 s", { x: 7.15, y: 2.9, w: 5.3, h: 1.0, fontFace: F.light, fontSize: 60, color: K.dim });
    T(s, "median per step  ·  0.5¢  ·  a judgment, not a reading", { x: 7.15, y: 3.92, w: 5.3, h: 0.3, fontSize: 14, color: K.dim });
    T(s, "Gnomon’s own Sonnet step checks, n = 23", { x: 7.15, y: 4.27, w: 5.3, h: 0.3, fontFace: F.mono, fontSize: 11, color: K.mute });

    T(s, [
      { text: "About 40× faster, and free, ", options: { color: K.ink } },
      { text: "and exact wherever the app exposes the fact.", options: { color: K.dim } },
    ], { x: 0.6, y: 4.95, w: 12.1, h: 0.4, fontSize: 18 });

    kickerLabel(s, "IT WOULD CHANGE IF", 0.6, 5.6, 4, K.amber);
    T(s, [
      { text: "The app exposes no readable state.  ", options: { fontFace: F.semi, color: K.ink } },
      { text: "Then there are no facts to read, and Gnomon falls back to UI Automation and vision: already built, but slower and less certain.", options: { color: K.dim } },
    ], { x: 0.6, y: 5.9, w: 12.1, h: 0.5, fontSize: 14 });

    progress(s, 9);
    s.addNotes(
`The one decision I defend: facts over pixels.
Numbers, all from the friend's run 20261205-024531:
- Fact check: from the user's click to the next ring on screen, median 56 ms over all 100 logged advances (every run, Excel, Word and FL); 90% under 153 ms. FL is fastest: 7.1, 11.2 and 28.7 ms in the friend's run. Excel and Word are slower because Gnomon polls them every 60-120 ms after an action. No model, no cost.
- Screenshot check: Gnomon's own Sonnet step checks, median 2.1 s and 0.5 cents, n = 23.
2,106 / 56 ≈ 38×, so "about 40×", and free.
Recompute: the script in the evidence notes reads every runs/*/events.jsonl (timing events with reason "advance"; step_check events).
What would change my mind: an app with no readable state. Then there's nothing to read, and Gnomon falls back to UI Automation and vision, which is built but slower.
Backup decision if asked: the model choice. Codex scored six models blind; Opus fast had the best quality and the fastest first step. It would change if a cheaper model matched it on plan quality.`);
  }

  // =====================================================================
  // 6. Evidence
  // =====================================================================
  pres.addSection({ title: "Evidence" });
  {
    const s = content("Evidence");
    s.addText("09  ·  EVIDENCE", { placeholder: "kicker" });
    s.addText("What’s measured", { placeholder: "title" });

    const tiles = [
      ["1.9 s", "to the first step, live", "1.86 s median offline, n = 10"],
      ["36 / 42", "precise rings from vision", "35 right  ·  1 wrong (2%)  ·  1.3 s"],
      ["~10¢", "for the whole synth task", "one plan; most steps free"],
      ["174", "automated tests pass", "uv run pytest"],
    ];
    tiles.forEach(([n, a, b], i) => {
      const x = 0.6 + i * 3.1;
      box(s, x, 1.85, 2.8, 1.6, { rectRadius: 0.12, objectName: "tile " + (i + 1) });
      T(s, n, { x: x + 0.22, y: 1.97, w: 2.4, h: 0.72, fontFace: F.light, fontSize: 38 });
      T(s, a, { x: x + 0.22, y: 2.72, w: 2.45, h: 0.3, fontFace: F.semi, fontSize: 13 });
      T(s, b, { x: x + 0.22, y: 3.02, w: 2.45, h: 0.3, fontSize: 11, color: K.dim });
    });

    kickerLabel(s, "PICKING THE PLANNER  ·  12 UNSEEN REQUESTS, SCORED BLIND BY CODEX", 0.6, 3.75, 7.6);
    const hdr = ["Model", "Quality /100", "Bad plans /12", "Step 1", "Cost / plan"];
    const data = [
      ["Haiku 5.5", "90.1", "6", "2.28 s", "$0.0007"],
      ["Haiku + thinking", "90.5", "6", "2.95 s", "$0.0007"],
      ["Sonnet 5.5", "94.3", "4", "3.37 s", "$0.013"],
      ["Sonnet + thinking", "92.0", "6", "2.88 s", "$0.013"],
      ["Opus 5.5", "94.9", "4", "3.56 s", "$0.025"],
      ["Opus 5.5 fast", "96.1", "2", "1.86 s", "$0.048"],
    ];
    const bottom = (c) => [{ type: "none" }, { type: "none" }, { pt: 0.75, color: c }, { type: "none" }];
    const rowsT = [hdr.map((h, j) => ({ text: h, options: { color: K.mute, fontSize: 10.5, align: j ? "right" : "left", border: bottom(H.accent4) } }))];
    data.forEach((r, i) => {
      const last = i === data.length - 1;
      rowsT.push(r.map((v, j) => ({ text: v, options: {
        color: last ? K.ink : K.dim, fontFace: last ? F.semi : F.body, fontSize: 12,
        align: j ? "right" : "left", border: bottom(last ? H.dk1 : H.accent6) } })));
    });
    const ty = 4.05, rh = 0.33;
    ring(s, 0.5, ty + 6 * rh + 0.01, 7.6, rh - 0.02, H.accent1, "ring on opus fast", 0.08);
    s.addTable(rowsT, { x: 0.6, y: ty, w: 7.4, colW: [2.4, 1.3, 1.3, 1.1, 1.3], rowH: rh, margin: [0, 0.08, 0, 0.08], valign: "middle", fontFace: F.body, fill: { color: H.dk1, transparency: 100 }, objectName: "planner table" });

    kickerLabel(s, "WHY OPUS 5.5 FAST", 8.6, 3.75, 4);
    T(s, [
      { text: "Fewest bad plans and the fastest first step.", options: { fontFace: F.semi, color: K.ink, breakLine: true } },
      { text: "It costs the most per plan. That’s the trade I made, because the wait before step 1 is the one wait a user feels.", options: { color: K.dim } },
    ], { x: 8.6, y: 4.1, w: 4.1, h: 1.5, fontSize: 14, paraSpaceAfter: 8 });
    T(s, "research/codex-eval/report.md", { x: 8.6, y: 5.75, w: 4.1, h: 0.3, fontFace: F.mono, fontSize: 11, color: K.mute });

    progress(s, 10);
    s.addNotes(
`Evidence.
- Time to step 1: 1.86 s median offline (n = 10, the blind eval), 1.9–3.7 s live in the friend's run.
- Vision: on 42 labelled targets it put a precise ring on 36: 35 right, 1 wrong (2%). The other 6 it wasn't sure of, so Gnomon showed a soft region instead of a ring. Median 1.3 s.
- The synth task cost about 10 cents in total. 174 tests.
- Planner: Codex wrote 12 new requests and scored all 72 plans blind before unblinding (research/codex-eval/report.md). Opus fast: best quality, fewest bad plans, fastest first step. It's also the most expensive per plan, which is the trade-off I accepted for speed.
If asked about gaps: there's no tutorial baseline on the same task yet, one real user, and prompt injection isn't tested. "The design limits the damage: Gnomon can't click or type. Its only action is the Hear it preview."`);
  }

  // =====================================================================
  // 7. Where it fails
  // =====================================================================
  {
    const s = content("Evidence");
    s.addText("10  ·  WHERE IT FAILS  ·  RUN 20261205-024531", { placeholder: "kicker" });
    s.addText("A sample Gnomon couldn’t see", { placeholder: "title" });

    const x0 = 0.9, x1 = 12.4, t0 = 420, t1 = 518, ly = 2.95;
    const X = (t) => x0 + (t - t0) / (t1 - t0) * (x1 - x0);
    rule(s, x0, ly, x1, ly, K.line, 1.5, "timeline");
    ring(s, X(433.8), ly - 0.13, X(482) - X(433.8), 0.26, H.accent3, "ring on stuck gap", 0.13);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: X(433.8), y: ly - 0.13, w: X(482) - X(433.8), h: 0.26, rectRadius: 0.13, fill: { color: K.amber, transparency: 78 }, line: { type: "none" }, objectName: "stuck span" });
    T(s, "48 s with no ring: the user is stuck", { x: X(433.8), y: ly + 0.22, w: X(482) - X(433.8), h: 0.3, fontFace: F.semi, fontSize: 13, color: K.amber, align: "center" });

    const marks = [[422.8, K.ring, 0.16], [426.8, K.amber, 0.12], [431.6, K.amber, 0.12], [433.8, K.amber, 0.12], [482.0, K.ring, 0.16], [484.8, K.ring, 0.12], [509.2, K.dim, 0.12], [514.1, K.ink, 0.12], [515.2, K.good, 0.16]];
    marks.forEach(([t, c, d], i) => dot(s, X(t) - d / 2, ly - d / 2, d, c, "event " + (i + 1)));

    const lab = (t, up, x, w, head, body, name) => {
      rule(s, X(t), up ? ly - 0.55 : ly + 0.12, X(t), up ? ly - 0.12 : ly + 0.6, K.line, 1, "leader " + name);
      const y = up ? 1.75 : ly + 0.65;
      T(s, [
        { text: head, options: { fontFace: F.semi, color: K.ink, fontSize: 12, breakLine: true } },
        { text: body, options: { color: K.dim, fontSize: 11 } },
      ], { x, y, w, h: 0.65, valign: up ? "bottom" : "top" });
    };
    lab(422.8, true, X(422.8) - 0.05, 3.2, "423 s  ·  step shown", "Drag Smigen Boom SFX onto the Channel Rack", "a");
    lab(482.0, true, X(482.0) - 0.05, 2.75, "482 s  ·  the user asks", "“where do i find smigen boom sfx” → answer, Show me → Browser", "b");
    lab(515.2, true, 10.95, 1.75, "514–515 s", "dragged it; next step 29 ms after", "c");
    lab(426.8, false, X(426.8) - 0.05, 2.7, "427–434 s  ·  vision ×3", "found: false each time. No ring faked.", "d");
    lab(509.2, false, 9.55, 3.0, "505–513 s  ·  scrolls the SFX folder", "the sample sat below the fold", "e");

    const cols = [
      ["Went right", K.good, ["Never faked a ring: three looks, each honestly found: false.", "A side question got the user moving again."]],
      ["Went wrong", K.amber, ["Nothing said to scroll; the sample was below the fold.", "A false “That’s another sound” showed for 0.1 s: FL names a loading sample “Sampler”."]],
      ["Recovery  ·  decision 112", K.ring, ["Steps now go folder by folder: Packs › Drums › SFX.", "After a miss, it looks again each time the user scrolls and pauses. It still never scrolls for you.", "Still open: the 0.1 s false alarm."]],
    ];
    cols.forEach(([h, c, items], i) => {
      const x = 0.6 + i * 4.1;
      dot(s, x, 4.6, 0.13, c, "col dot " + (i + 1));
      T(s, h, { x: x + 0.25, y: 4.5, w: 3.6, h: 0.32, fontFace: F.semi, fontSize: 15 });
      T(s, items.map((t, k) => ({ text: t, options: { breakLine: k < items.length - 1, paraSpaceAfter: 6 } })),
        { x: x + 0.25, y: 4.92, w: 3.6, h: 1.75, fontSize: 12.5, color: K.dim, lineSpacingMultiple: 1.05 });
    });

    progress(s, 11);
    s.addNotes(
`The failure, from the trace: gnomon/runs/20261205-024531/events.jsonl, 422–515 s.
- 422.8 s: step shown, "Drag Smigen Boom SFX onto the Channel Rack".
- 426.8 / 431.6 / 433.8 s: vision looked three times (3.6 s, 4.7 s, 2.2 s), found: false each time. It did NOT fake a ring.
- 48 seconds with nothing on screen. The sample was below the fold of a long Browser list.
- 482.0 s: the user asked "where do i find smigen boom sfx". The answer started in 1.4 s and finished in 2.7 s; Show me pointed at the Browser.
- 505–513 s: the user scrolled the SFX folder; 514 s: dragged it.
- 515.1 s: for 0.1 s FL named the new channel "Sampler" while loading, so a false "That's another sound" flashed. Known, not fixed yet.
- 515.2 s: the name became "Smigen Boom SFX" and Gnomon moved on, 29 ms after the drop.
Recovery (decision 112): the planner now leads folder by folder, and after a miss vision looks again each time the user scrolls and pauses 0.6 s. Gnomon still never scrolls the app.
Second case if there's time: "Total" vs "total" failed a step check, so text checks now ignore case and edge spaces.
Protected action: Gnomon can't click or type. Its only action is the Hear it preview.`);
  }

  // =====================================================================
  // 10. Recovery: the failure matrix
  // =====================================================================
  {
    const s = content("Evidence");
    s.addText("11  ·  RECOVERY", { placeholder: "kicker" });
    s.addText("What breaks, how Gnomon notices, what you see", { placeholder: "title" });

    const head = ["What breaks", "How Gnomon notices", "What it does", "What you see"];
    const rows = [
      ["Excel freezes inside a call", "its adapter’s heartbeat stops for 5 s", "starts a fresh adapter, swaps it in; the task keeps going", "the guide carries on"],
      ["A plan breaks a rule", "local checks on each streamed step", "sends the errors back for one repair round", "a corrected step"],
      ["Fast mode is rate-limited", "the API refuses the call", "sends the same call at standard speed", "a slower first step"],
      ["You go off-script", "a watched fact changes that no step explains", "stops and asks; never re-plans quietly", "an amber card: Resume or Reroute"],
      ["Vision can’t find the control", "Haiku unsure, then Sonnet; at most 3 looks", "no ring rather than a wrong one; looks again after you scroll", "“Scroll if it’s further down; I’ll look again.”"],
    ];
    const bdr = (c) => [{ type: "none" }, { type: "none" }, { pt: 0.75, color: c }, { type: "none" }];
    const tb = [head.map((h) => ({ text: h, options: { color: K.mute, fontSize: 11, border: bdr(H.accent4) } }))];
    rows.forEach((r) => tb.push(r.map((v, j) => ({ text: v, options: {
      color: j === 0 ? K.ink : j === 3 ? K.ink : K.dim, fontFace: j === 0 ? F.semi : F.body, fontSize: 13, border: bdr(H.accent6) } }))));
    const ty = 1.9, rh0 = 0.42, rh = 0.74;
    ring(s, 0.5, ty + rh0 + 0.02, 12.3, rh - 0.04, H.accent1, "ring on freeze row", 0.1);
    s.addTable(tb, { x: 0.6, y: ty, w: 12.1, colW: [2.75, 3.05, 3.35, 2.95], rowH: [rh0, rh, rh, rh, rh, rh],
      margin: [0, 0.12, 0, 0.12], valign: "middle", fontFace: F.body, objectName: "failure matrix" });

    T(s, [
      { text: "Never on the list: a click Gnomon made. ", options: { fontFace: F.semi, color: K.ink } },
      { text: "It can’t click or type. Plan reads are checked to be read-only paths, and conditions are parsed, never run. Its one action is the Hear it preview.", options: { color: K.dim } },
    ], { x: 0.6, y: 6.25, w: 12.1, h: 0.5, fontSize: 13 });

    progress(s, 12);
    s.addNotes(
`[NEW, DRAFT: keep or cut] The failure matrix, short version. Every row is built and logged in events.jsonl.
- The highlighted row is the timeout case the rubric asks about: an Office adapter stuck inside a COM call. Its reading loop beats a heartbeat; once a second the app checks it; 5 s without a beat means stuck. A fresh adapter is started on the same app and swapped in only once it's up, with the plan's reads and a fresh snapshot. The task keeps running. At most one try per 20 s. Tested in test_watchdog.py (decision 96).
- Plan errors: unknown fact, a condition that doesn't compile, a step already true before you act. One repair round (decision 65).
- Rate limit in fast mode: retried at standard speed (brain/planner.py).
- Off-script: amber, Resume or Reroute; no quiet re-plans (decision 77).
- Vision: ring only on a sure answer; otherwise the soft area or nothing; one more look after each scroll pause (decisions 89, 112).
Safety: Gnomon can't click or type. Plan-declared reads must be read-only property paths; acting names like Delete or Save are rejected. Conditions are parsed with ast, never executed.`);
  }

  // =====================================================================
  // 11. Limits
  // =====================================================================
  pres.addSection({ title: "Close" });
  {
    const s = content("Close");
    s.addText("12  ·  LIMITS", { placeholder: "kicker" });
    s.addText("What it can’t do yet", { placeholder: "title" });

    const lim = [
      ["One app at a time", "a task can’t span FL and Excel; the app’s own dialogs (Save As) are fine"],
      ["Speed needs app state", "fast steps and step checks both read it; without it, vision and a ~2 s model check"],
      ["5–20¢ a task", "Opus fast planning; cheaper models planned worse"],
      ["Windows only", "COM, UI Automation, a Windows overlay"],
      ["FL needs a setup", "loopMIDI and Gnomon’s script loaded in FL"],
      ["It guides, it never does", "by design: for learning an app, not for automating it"],
    ];
    lim.forEach(([a, b], i) => {
      const x = 0.6 + (i % 3) * 4.1, y = 1.95 + Math.floor(i / 3) * 1.3;
      box(s, x, y, 3.9, 1.1, { rectRadius: 0.1, objectName: "limit " + (i + 1) });
      T(s, a, { x: x + 0.22, y: y + 0.18, w: 3.5, h: 0.32, fontFace: F.semi, fontSize: 16 });
      T(s, b, { x: x + 0.22, y: y + 0.55, w: 3.5, h: 0.45, fontSize: 12.5, color: K.dim });
    });

    ring(s, 0.6, 4.6, 12.1, 0.95, H.accent3, "ring on privacy", 0.12);
    T(s, "Privacy", { x: 0.85, y: 4.6, w: 1.6, h: 0.95, fontFace: F.semi, fontSize: 16, color: K.amber, valign: "middle" });
    T(s, "Every plan sends a screenshot of the app window and its contents (cells, the document outline) to Anthropic’s API. Gnomon keeps no screenshots, and questions can go without one; planning can’t, and nothing is redacted. Run logs keep what you typed, on this PC only.",
      { x: 2.45, y: 4.6, w: 10.05, h: 0.95, fontSize: 13, color: K.dim, valign: "middle" });

    kickerLabel(s, "NEXT", 0.6, 5.8, 3);
    const next = ["A timed tutorial baseline", "Adapters for CAD and 3D apps  ›", "A cheaper planner", "“Why does my piano sound robotic?”"];
    next.forEach((t, k) => {
      const x = 0.6 + k * 3.09;
      box(s, x, 6.08, 2.86, 0.55, { rectRadius: 0.27, fill: { color: K.surf }, line: { color: K.line, width: 1 }, objectName: "next " + (k + 1) });
      T(s, t, { x: x + 0.1, y: 6.08, w: 2.66, h: 0.55, fontSize: 12.5, color: K.dim, align: "center", valign: "middle" });
    });

    progress(s, 13);
    s.addNotes(
`Limits: one app at a time; speed and step checks depend on the app exposing its state (where it exposes nothing, vision finds the control and a model checks the step, about 2 s instead of about 60 ms); 5–20 cents a task on Opus fast; Windows only; FL needs loopMIDI and the script; and it guides rather than does, on purpose.
Privacy, said plainly: every plan sends a screenshot of the app window plus its contents (a sheet's cells, a document's outline) to Anthropic's API. Gnomon doesn't save screenshots (only the lab recorder does), and the question popup can go without one (Screen off), but planning always sends one, and nothing is redacted. The run logs keep typed requests, questions and file paths, locally and git-ignored. A fix would be a redaction pass and a local-only mode, which needs a local model.
Next: a timed tutorial baseline, adapters for CAD and 3D apps (next slide), a cheaper planner, and diagnosis ("why does my piano sound robotic?").
If asked who built what: Claude Code wrote much of the code; I made the product calls (docs/DECISIONS.md), designed the blind evaluation and ran the live tests.`);
  }

  // =====================================================================
  // 10b. Next apps: what each exposes, and the way in
  // =====================================================================
  {
    const s = content("Close");
    s.addText("13  ·  NEXT APPS", { placeholder: "kicker" });
    s.addText("Any app that exposes its state can get an adapter", { placeholder: "title" });

    kickerLabel(s, "BUILT", 0.6, 1.98, 2);
    const built = [["Word", "COM"], ["Excel", "COM"], ["FL Studio", "MIDI script, through loopMIDI"]];
    let bx = 1.55;
    built.forEach(([a, b], k) => {
      const w = k === 2 ? 4.2 : 2.1;
      box(s, bx, 1.82, w, 0.5, { rectRadius: 0.25, fill: { color: K.good, transparency: 88 }, line: { color: K.good, width: 1, transparency: 40 }, objectName: "built " + a });
      T(s, [{ text: a + "  ", options: { fontFace: F.semi, color: K.ink } }, { text: b, options: { fontFace: F.mono, color: K.dim, fontSize: 11 } }],
        { x: bx, y: 1.82, w, h: 0.5, fontSize: 13.5, align: "center", valign: "middle" });
      bx += w + 0.18;
    });

    kickerLabel(s, "NEXT  ·  THE WAY IN  ·  WHAT IT CAN READ", 0.6, 2.62, 8);
    const apps = [
      ["SiAutocad", "AutoCAD", "COM, like Excel", "drawing, layers, the active command"],
      ["SiAutodeskrevit", "Revit", ".NET add-in", "model, open view, change events"],
      ["SiSketchup", "SketchUp", "Ruby extension", "active tool, selection, observers"],
      ["SiRhinoceros", "Rhino", "RhinoCommon plug-in", "selection, the running command"],
      ["SiBlender", "Blender", "Python add-on, like FL’s", "mode, selection, the scene"],
      ["SiAutodeskmaya", "Maya", "commandPort socket", "scene, selection, scriptJob events"],
      ["SiBitwig", "Bitwig Studio", "controller script, FL’s route", "tracks, devices, transport"],
      ["SiDavinciresolve", "DaVinci Resolve", "Python scripting API", "page, timeline; no events, so poll"],
    ];
    for (let i = 0; i < apps.length; i++) {
      const [icon, name, route, reads] = apps[i];
      const x = 0.6 + (i % 4) * 3.07, y = 2.92 + Math.floor(i / 4) * 1.43;
      box(s, x, y, 2.88, 1.28, { rectRadius: 0.1, objectName: "app " + name });
      s.addImage({ data: await logo(icon), x: x + 0.2, y: y + 0.2, w: 0.36, h: 0.36, altText: name + " logo", objectName: "logo " + name });
      T(s, name, { x: x + 0.68, y: y + 0.2, w: 2.1, h: 0.36, fontFace: F.semi, fontSize: 15, valign: "middle" });
      T(s, route, { x: x + 0.2, y: y + 0.66, w: 2.6, h: 0.26, fontFace: F.mono, fontSize: 10.5, color: K.ring });
      T(s, reads, { x: x + 0.2, y: y + 0.93, w: 2.6, h: 0.3, fontSize: 11.5, color: K.dim });
    }

    ring(s, 0.6, 5.88, 12.1, 0.72, H.accent3, "ring on pixels only", 0.12);
    T(s, "Pixels only", { x: 0.85, y: 5.88, w: 1.8, h: 0.72, fontFace: F.semi, fontSize: 15, color: K.amber, valign: "middle" });
    T(s, "Third-party plugin windows (VSTs) and remote desktops expose nothing: vision finds the control and a model checks the step, about 2 s each instead of about 60 ms.",
      { x: 2.6, y: 5.88, w: 9.9, h: 0.72, fontSize: 13, color: K.dim, valign: "middle" });

    progress(s, 14);
    s.addNotes(
`Next apps. "Gnomon's speed comes from reading the app, so the question for any new app is what it exposes."
Built: Word and Excel through COM; FL Studio through its MIDI controller scripting, over loopMIDI. That's the pattern: if FL had no scripting, there'd be no FL adapter.
CAD: AutoCAD has COM like Excel, with BeginCommand/EndCommand events, so 'which command are you in' is a fact. Revit is a .NET add-in with a DocumentChanged event. SketchUp's Ruby API has observers, including the active tool. Rhino's RhinoCommon plug-ins see selection and commands.
3D and media: Blender and Maya have full Python access (Maya's commandPort lets another process ask). Bitwig's controller scripts are the same route as FL's. DaVinci Resolve scripts can read the page and timeline but don't push events, so Gnomon would poll.
Where nothing is exposed (a VST plugin's own window, a remote desktop) Gnomon falls back to vision and model checks: it still works, but each step takes about 2 seconds and is less certain.
Logos are the makers' trademarks, shown only to name the apps.`);
  }

  // =====================================================================
  // 9. Close
  // =====================================================================
  {
    const s = hero("Close");
    T(s, "THE DECISION IT CHANGES", { x: 0.8, y: 1.3, w: 6, h: 0.3, fontFace: F.mono, fontSize: 11, color: K.ring, charSpacing: 2 });
    T(s, "A pro app doesn’t need its own AI to get a guide. 400 to 1,000 lines of adapter per app make one instant and certain.",
      { x: 0.8, y: 1.7, w: 11.2, h: 1.3, fontFace: F.light, fontSize: 30, lineSpacingMultiple: 1.1 });
    T(s, "Word 411 lines  ·  Excel 605  ·  FL Studio ~990", { x: 0.8, y: 3.2, w: 8, h: 0.3, fontFace: F.mono, fontSize: 11, color: K.mute });
    ring(s, 0.62, 4.6, 3.6, 0.95, H.accent1, "ring on questions", 0.14);
    T(s, "Questions", { x: 0.62, y: 4.6, w: 3.6, h: 0.95, fontFace: F.light, fontSize: 40, align: "center", valign: "middle" });

    s.addNotes(
`Close.
"The decision this changes: a pro app doesn't need its own AI to get a guide. A few hundred lines of adapter, 400 to 1,000 per app, make one instant and certain."
Then: "Questions?"
Q&A: for a fresh case, steer to Excel (presentation/demo/Orders.xlsx) and let him type it.
If asked about Copilot Vision with Highlights: the closest competitor. It also points while you click and never clicks for you. But it works from screenshots of a shared window, is voice-led, needs Microsoft 365 Personal, Family or Premium or a Copilot licence, and nothing published says it notices that you finished a step and moves on by itself.
If asked how Gnomon finds a control: cheapest first. Accessibility names and Office cells, then FL's panels, then boxes kept from earlier looks, then vision (Haiku, Sonnet only if unsure, at most 3 looks, a ring only when sure), and look-ahead finds the next step's control while you do this one.`);
  }

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote " + OUT);
}

main().catch((e) => { console.error(e); process.exit(1); });
