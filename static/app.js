const HEADER_BYTES = 4;
const RECONNECT_DELAY_MS = 1000;

const STATE_MESSAGES = {
  no_window: "Tap to choose a game",
  background: "The game is behind another window on the PC. Tap to bring it back.",
};

const byId = (id) => document.getElementById(id);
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

const toolbarActions = {
  windows: () => send({ type: "list_windows" }),
};

byId("toolbar").addEventListener("click", ({ target }) => toolbarActions[target.dataset.action]?.());

