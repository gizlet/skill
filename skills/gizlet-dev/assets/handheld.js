const screen = document.querySelector("#canvas");
const buttons = new Map([...document.querySelectorAll("[data-button]")].map(button => [button.dataset.button, button]));
const bindings = {
  up: ["ArrowUp", "ArrowUp", 38], down: ["ArrowDown", "ArrowDown", 40],
  left: ["ArrowLeft", "ArrowLeft", 37], right: ["ArrowRight", "ArrowRight", 39],
  a: ["Enter", "Enter", 13], b: ["KeyJ", "j", 74], x: ["KeyI", "i", 73], y: ["KeyU", "u", 85],
  l: ["KeyQ", "q", 81], r: ["KeyE", "e", 69], start: ["KeyP", "p", 80], select: ["Tab", "Tab", 9],
};
const keyboard = {
  ArrowUp: "up", KeyW: "up", ArrowDown: "down", KeyS: "down", ArrowLeft: "left", KeyA: "left", ArrowRight: "right", KeyD: "right",
  Enter: "a", Space: "a", KeyK: "a", Backspace: "b", KeyJ: "b", KeyI: "x", KeyU: "y", KeyQ: "l", KeyE: "r", KeyP: "start", Escape: "start", KeyM: "select",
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
    if (event.code === "Tab") { event.stopImmediatePropagation(); return; }
    if (!held.has(event.code) && (event.metaKey || event.altKey || event.ctrlKey || event.isComposing)) return;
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
for (const [action, button] of buttons) {
  button.addEventListener("pointerdown", event => {
    if (event.button !== 0) return;
    event.preventDefault();
    screen.focus({ preventScroll: true });
    button.setPointerCapture(event.pointerId);
    press(event.pointerId, action);
  });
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
