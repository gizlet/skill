const screen = document.querySelector("#canvas");
const buttons = new Map([...document.querySelectorAll("[data-button]")].map(button => [button.dataset.button, button]));
const shell = screen.closest(".handheld");
const keyLabels = document.querySelector("#key-labels");
const labelTitle = document.querySelector("#key-labels-title");
if (navigator.language.toLowerCase().startsWith("zh")) labelTitle.textContent = "键盘映射";
const shortcuts = {
  up: ["ArrowUp"], down: ["ArrowDown"], left: ["ArrowLeft"], right: ["ArrowRight"],
  a: ["Digit1", "Enter"], b: ["Digit2", "Escape"], x: ["Digit3"], y: ["Digit4"],
  select: ["Digit5"], start: ["Digit6"], l: ["BracketLeft"], r: ["BracketRight"],
};
const keyNames = { BracketLeft: "[", BracketRight: "]" };
const keyCaps = { ArrowUp: "↑", ArrowDown: "↓", ArrowLeft: "←", ArrowRight: "→", Enter: "↵", Escape: "Esc" };
const keyboard = Object.fromEntries(Object.entries(shortcuts).flatMap(([action, codes]) => codes.map(code => [code, action])));
for (const [action, button] of buttons) {
  const keys = shortcuts[action].map(code => keyNames[code] ?? code.replace(/^Digit/, ""));
  const label = document.createElement("kbd");
  label.textContent = keys.map(key => keyCaps[key] ?? key).join(" ");
  label.setAttribute("aria-hidden", "true");
  button.setAttribute("aria-keyshortcuts", keys.join(" "));
  button.append(label);
}
keyLabels.addEventListener("click", event => {
  const shown = shell.classList.toggle("show-keys");
  keyLabels.setAttribute("aria-pressed", String(shown));
  if (event.detail) screen.focus({ preventScroll: true });
});
function publishViewport() {
  const { width, height } = screen.getBoundingClientRect();
  if (!width || !height) return;
  const pixelRatio = window.devicePixelRatio || 1;
  const previous = window.gizletViewport;
  if (previous && previous.width === width && previous.height === height && previous.pixelRatio === pixelRatio) return;
  const viewport = { width, height, aspectRatio: width / height, pixelRatio, pixelWidth: Math.max(1, Math.round(width * pixelRatio)), pixelHeight: Math.max(1, Math.round(height * pixelRatio)) };
  window.gizletViewport = viewport;
  window.dispatchEvent(new CustomEvent("gizlet:resize", { detail: viewport }));
}
function fitConsole() {
  const body = document.body;
  const style = getComputedStyle(body);
  const width = body.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
  const height = body.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
  const scale = Math.min(width / shell.offsetWidth, height / shell.offsetHeight);
  shell.style.setProperty("--console-scale", String(scale));
  publishViewport();
}
function watchScale() {
  matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`).addEventListener("change", () => {
    publishViewport();
    watchScale();
  }, { once: true });
}
new ResizeObserver(fitConsole).observe(document.body);
window.addEventListener("resize", fitConsole);
fitConsole();
watchScale();
const bindings = {
  up: ["ArrowUp", "ArrowUp", 38], down: ["ArrowDown", "ArrowDown", 40],
  left: ["ArrowLeft", "ArrowLeft", 37], right: ["ArrowRight", "ArrowRight", 39],
  a: ["Enter", "Enter", 13], b: ["KeyJ", "j", 74], x: ["KeyI", "i", 73], y: ["KeyU", "u", 85],
  l: ["KeyQ", "q", 81], r: ["KeyE", "e", 69], start: ["KeyP", "p", 80], select: ["Tab", "Tab", 9],
};
const held = new Map();
const active = new Map();
const generated = new WeakSet();
function send(action, pressed) {
  const [code, key, keyCode] = bindings[action];
  const event = new KeyboardEvent(pressed ? "keydown" : "keyup", { key, code, keyCode, which: keyCode, bubbles: true, cancelable: true });
  generated.add(event);
  screen.dispatchEvent(event);
  buttons.get(action)?.classList.toggle("pressed", pressed);
}
function press(source, action) {
  if (held.has(source)) return;
  held.set(source, action);
  const previous = active.get(action);
  if (previous) clearTimeout(previous.timer);
  else send(action, true);
  active.set(action, { started: performance.now(), timer: 0 });
}
function release(source) {
  const action = held.get(source);
  if (!action) return;
  held.delete(source);
  if ([...held.values()].includes(action)) return;
  const state = active.get(action);
  state.timer = setTimeout(() => { active.delete(action); send(action, false); }, Math.max(0, 90 - (performance.now() - state.started)));
}
function clear() {
  held.clear();
  for (const [action, state] of active) {
    clearTimeout(state.timer);
    send(action, false);
  }
  active.clear();
}
for (const type of ["keydown", "keyup"]) {
  window.addEventListener(type, event => {
    if (generated.has(event)) return;
    if (type === "keyup" && held.has(event.code)) {
      event.preventDefault();
      event.stopImmediatePropagation();
      release(event.code);
      return;
    }
    if (event.code === "Tab") { event.stopImmediatePropagation(); return; }
    if (event.metaKey || event.altKey || event.ctrlKey || event.isComposing) return;
    if (event.target.closest?.("#key-labels") && ["Space", "Enter"].includes(event.code)) {
      event.stopImmediatePropagation();
      return;
    }
    if (event.target.closest?.("input,textarea,select,[contenteditable=true]")) return;
    const focused = event.target.closest?.("button[data-button]");
    const action = focused && ["Space", "Enter"].includes(event.code) ? focused.dataset.button : keyboard[event.code];
    if (!action) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (type === "keydown") press(event.code, action);
    else release(event.code);
  }, true);
}
function pressPointer(event, action, button) {
  if (event.button !== 0) return;
  event.preventDefault();
  screen.focus({ preventScroll: true });
  button.setPointerCapture(event.pointerId);
  press(event.pointerId, action);
}
document.addEventListener("pointerdown", event => {
  if (event.pointerType !== "touch" || event.target.closest?.("button,canvas")) return;
  let nearest;
  let bestDistance = Infinity;
  for (const [action, button] of buttons) {
    const rect = button.getBoundingClientRect();
    const dx = event.clientX - (rect.left + rect.width / 2);
    const dy = event.clientY - (rect.top + rect.height / 2);
    const distance = dx * dx + dy * dy;
    if (Math.abs(dx) <= Math.max(22, rect.width / 2) && Math.abs(dy) <= Math.max(22, rect.height / 2) && distance < bestDistance) {
      nearest = [action, button];
      bestDistance = distance;
    }
  }
  if (nearest) pressPointer(event, ...nearest);
}, { passive: false });
for (const [action, button] of buttons) {
  button.addEventListener("pointerdown", event => pressPointer(event, action, button));
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    button.addEventListener(type, event => release(event.pointerId));
  }
  button.addEventListener("click", event => {
    if (event.detail !== 0) return;
    const source = `activate-${action}`;
    press(source, action);
    release(source);
  });
}
window.addEventListener("blur", clear);
document.addEventListener("visibilitychange", () => { if (document.hidden) clear(); });
