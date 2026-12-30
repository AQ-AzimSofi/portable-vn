const HEADER_BYTES = 4;
const RECONNECT_DELAY_MS = 1000;

const LONG_PRESS_MS = 350;
const TWO_FINGER_TAP_MS = 350;
const DRAG_THRESHOLD_PX = 10;
const SCROLL_STEP_PX = 28;

const STATE_MESSAGES = {
  no_window: "Tap to choose a game",
  background: "The game is behind another window on the PC. Tap to bring it back.",
};

const byId = (id) => document.getElementById(id);
const stage = byId("stage");
const screen = byId("screen");
const overlay = byId("overlay");
const windowDialog = byId("window-dialog");
const painter = screen.getContext("2d", { alpha: false });

const session = { started: false, socket: null, gameState: "no_window" };

const isConnected = () => session.socket?.readyState === WebSocket.OPEN;

const send = (message) => {
  if (isConnected()) session.socket.send(JSON.stringify(message));
};

const showOverlay = (text) => {
  byId("overlay-text").textContent = text;
  overlay.hidden = false;
};

const refreshOverlay = () => {
  if (!session.started) return showOverlay("Tap to start");
  if (!isConnected()) return showOverlay("Connecting to the PC...");
  const message = STATE_MESSAGES[session.gameState];
  if (message) return showOverlay(message);
  overlay.hidden = true;
};

const drawFrame = async (jpegBytes) => {
  try {
    const image = await createImageBitmap(new Blob([jpegBytes], { type: "image/jpeg" }));
    if (screen.width !== image.width || screen.height !== image.height) {
      screen.width = image.width;
      screen.height = image.height;
    }
    painter.drawImage(image, 0, 0);
    image.close();
  } finally {
    send({ type: "ack" });
  }
};

const showWindows = (windows) => {
  const buttons = windows.map(({ hwnd, title }) => {
    const button = document.createElement("button");
    button.textContent = title;
    button.addEventListener("click", () => {
      send({ type: "select", hwnd });
      windowDialog.close();
    });
    return button;
  });
  byId("window-list").replaceChildren(...buttons);
  if (!windowDialog.open) windowDialog.showModal();
};

const messageHandlers = {
  state: ({ state }) => { session.gameState = state; refreshOverlay(); },
  windows: ({ windows }) => showWindows(windows),
};

const handlePacket = ({ data }) => {
  if (typeof data === "string") {
    const message = JSON.parse(data);
    messageHandlers[message.type](message);
    return;
  }
  drawFrame(new Uint8Array(data, HEADER_BYTES));
};

const connect = () => {
  const socket = new WebSocket(`ws://${location.host}/socket${location.search}`);
  socket.binaryType = "arraybuffer";
  socket.addEventListener("open", refreshOverlay);
  socket.addEventListener("message", handlePacket);
  socket.addEventListener("close", () => {
    refreshOverlay();
    setTimeout(connect, RECONNECT_DELAY_MS);
  });
  session.socket = socket;
};

const start = () => {
  session.started = true;
  connect();
  refreshOverlay();
};

overlay.addEventListener("click", () => {
  if (!session.started) return start();
  if (session.gameState === "no_window") return send({ type: "list_windows" });
  send({ type: "focus" });
});

const positionInGame = (touch) => {
  const bounds = screen.getBoundingClientRect();
  return {
    x: (touch.clientX - bounds.left) / bounds.width,
    y: (touch.clientY - bounds.top) / bounds.height,
  };
};

const isInsideGame = ({ x, y }) => x >= 0 && x <= 1 && y >= 0 && y <= 1;

/*
 * One finger: tap = click, drag = drag, press and hold = move the pointer without clicking.
 * Two fingers: tap = right click, slide = mouse wheel.
 */
const gesture = { mode: "idle", startX: 0, startY: 0, startedAt: 0, longPressTimer: 0, lastScrollY: 0, position: null };

const averageY = (touches) => (touches[0].clientY + touches[1].clientY) / 2;

const beginTwoFingers = (touches) => {
  clearTimeout(gesture.longPressTimer);
  if (gesture.mode === "drag") send({ type: "button", button: "left", state: "up" });
  gesture.mode = "two-finger-tap";
  gesture.startedAt = performance.now();
  gesture.lastScrollY = averageY(touches);
};

const beginOneFinger = (touch) => {
  const position = positionInGame(touch);
  if (!isInsideGame(position)) return;
  gesture.mode = "tap";
  gesture.startX = touch.clientX;
  gesture.startY = touch.clientY;
  gesture.position = position;
  gesture.longPressTimer = setTimeout(() => {
    gesture.mode = "hover";
    send({ type: "move", ...gesture.position });
  }, LONG_PRESS_MS);
};

const moveTwoFingers = (touches) => {
  const y = averageY(touches);
  const steps = Math.trunc((y - gesture.lastScrollY) / SCROLL_STEP_PX);
  if (steps === 0) return;
  gesture.mode = "scroll";
  gesture.lastScrollY += steps * SCROLL_STEP_PX;
  send({ type: "scroll", notches: steps });
};

const moveOneFinger = (touch) => {
  const distance = Math.hypot(touch.clientX - gesture.startX, touch.clientY - gesture.startY);
  if (gesture.mode === "tap" && distance > DRAG_THRESHOLD_PX) {
    clearTimeout(gesture.longPressTimer);
    gesture.mode = "drag";
    send({ type: "move", ...gesture.position });
    send({ type: "button", button: "left", state: "down" });
  }
  gesture.position = positionInGame(touch);
  if (gesture.mode === "drag" || gesture.mode === "hover") send({ type: "move", ...gesture.position });
};

const isTwoFingerMode = () => gesture.mode === "two-finger-tap" || gesture.mode === "scroll";

stage.addEventListener("touchstart", (event) => {
  event.preventDefault();
  if (event.targetTouches.length === 2) return beginTwoFingers(event.targetTouches);
  if (event.targetTouches.length === 1) beginOneFinger(event.targetTouches[0]);
}, { passive: false });

stage.addEventListener("touchmove", (event) => {
  event.preventDefault();
  if (isTwoFingerMode()) {
    if (event.targetTouches.length === 2) moveTwoFingers(event.targetTouches);
    return;
  }
  if (gesture.mode !== "idle") moveOneFinger(event.targetTouches[0]);
}, { passive: false });

stage.addEventListener("touchend", (event) => {
  event.preventDefault();
  if (event.targetTouches.length > 0) return;
  clearTimeout(gesture.longPressTimer);
  const isQuick = performance.now() - gesture.startedAt < TWO_FINGER_TAP_MS;
  if (gesture.mode === "tap") send({ type: "click", button: "left", ...gesture.position });
  if (gesture.mode === "drag") send({ type: "button", button: "left", state: "up" });
  if (gesture.mode === "two-finger-tap" && isQuick) send({ type: "click", button: "right" });
  gesture.mode = "idle";
}, { passive: false });

stage.addEventListener("touchcancel", () => {
  clearTimeout(gesture.longPressTimer);
  if (gesture.mode === "drag") send({ type: "button", button: "left", state: "up" });
  gesture.mode = "idle";
});

const toolbarActions = {
  windows: () => send({ type: "list_windows" }),
  menu: () => send({ type: "click", button: "right" }),
  "scroll-up": () => send({ type: "scroll", notches: 1 }),
};

byId("toolbar").addEventListener("click", ({ target }) => toolbarActions[target.dataset.action]?.());

