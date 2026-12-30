const AUDIO_PACKET = 1;
const HEADER_BYTES = 4;
const USUAL_PC_SAMPLE_RATE = 48000;
const MIN_AUDIO_CUSHION_SECS = 0.15;
const MAX_AUDIO_CUSHION_SECS = 0.5;
const AUDIO_CUSHION_STEP_SECS = 0.05;
const MAX_EXTRA_AUDIO_DELAY_SECS = 0.25;
const AUDIO_REPORT_INTERVAL_MS = 5000;
const RECONNECT_DELAY_MS = 1000;

const LONG_PRESS_MS = 350;
const TWO_FINGER_TAP_MS = 350;
const DRAG_THRESHOLD_PX = 10;
const SCROLL_STEP_PX = 28;
const DIRECTION_DEAD_ZONE_PX = 14;

const STATE_MESSAGES = {
  no_window: "Tap to choose a game",
  background: "The game is behind another window on the PC. Tap to bring it back.",
};

const byId = (id) => document.getElementById(id);
const stage = byId("stage");
const screen = byId("screen");
const overlay = byId("overlay");
const windowDialog = byId("window-dialog");
const textDialog = byId("text-dialog");
const textInput = byId("text-input");
const painter = screen.getContext("2d", { alpha: false });

const session = { started: false, socket: null, gameState: "no_window", audio: null, audioFormat: null, nextAudioTime: 0, audioCushionSecs: MIN_AUDIO_CUSHION_SECS };
const audioReport = { played: 0, late: 0, dropped: 0 };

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

const playAudio = (packet) => {
  const { audio, audioFormat } = session;
  if (audio?.state !== "running" || !audioFormat) return;
  const delay = session.nextAudioTime - audio.currentTime;
  if (delay > session.audioCushionSecs + MAX_EXTRA_AUDIO_DELAY_SECS) {
    audioReport.dropped += 1;
    return;
  }
  audioReport.played += 1;
  const isLate = delay <= 0 && session.nextAudioTime > 0;
  if (isLate) {
    // Each late piece is an audible gap, so wait longer from now on to ride out slow Wi-Fi.
    audioReport.late += 1;
    session.audioCushionSecs = Math.min(MAX_AUDIO_CUSHION_SECS, session.audioCushionSecs + AUDIO_CUSHION_STEP_SECS);
  }

  const samples = new Int16Array(packet, HEADER_BYTES);
  const frameCount = samples.length / audioFormat.channels;
  const buffer = audio.createBuffer(audioFormat.channels, frameCount, audioFormat.rate);
  for (let channel = 0; channel < audioFormat.channels; channel += 1) {
    const output = buffer.getChannelData(channel);
    for (let frame = 0; frame < frameCount; frame += 1) {
      output[frame] = samples[frame * audioFormat.channels + channel] / 32768;
    }
  }
  const source = audio.createBufferSource();
  source.buffer = buffer;
  source.connect(audio.destination);
  const startTime = delay > 0 ? session.nextAudioTime : audio.currentTime + session.audioCushionSecs;
  source.start(startTime);
  session.nextAudioTime = startTime + buffer.duration;
};

const resumeAudio = () => {
  if (session.audio && session.audio.state !== "running") session.audio.resume();
};

// The rates must match: converting each short chunk separately leaves a click at every join.
const openAudio = (sampleRate) => {
  session.audio?.close();
  session.audio = new AudioContext({ latencyHint: "interactive", sampleRate });
  session.nextAudioTime = 0;
  resumeAudio();
};

const useAudioFormat = ({ rate, channels }) => {
  session.audioFormat = { rate, channels };
  if (session.audio.sampleRate !== rate) openAudio(rate);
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

const toRubyNodes = (pieces) => pieces.map(([text, reading]) => {
  if (!reading) return document.createTextNode(text);
  const ruby = document.createElement("ruby");
  const annotation = document.createElement("rt");
  annotation.textContent = reading;
  ruby.append(text, annotation);
  return ruby;
});

const showText = ({ speaker, text, choices }) => {
  document.body.classList.add("has-text");
  byId("speaker").replaceChildren(...toRubyNodes(speaker));
  byId("line").replaceChildren(...toRubyNodes(text));
  byId("choices").replaceChildren(...choices.map((choice) => {
    const item = document.createElement("li");
    item.append(...toRubyNodes(choice));
    return item;
  }));
  byId("text-panel").scrollTop = 0;
};

const messageHandlers = {
  text: showText,
  audio_format: useAudioFormat,
  state: ({ state }) => { session.gameState = state; refreshOverlay(); },
  windows: ({ windows }) => showWindows(windows),
};

const handlePacket = ({ data }) => {
  if (typeof data === "string") {
    const message = JSON.parse(data);
    messageHandlers[message.type](message);
    return;
  }
  const packetType = new Uint8Array(data, 0, 1)[0];
  if (packetType === AUDIO_PACKET) return playAudio(data);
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
  // Without this, the iPhone's silent switch would mute the game.
  if (navigator.audioSession) navigator.audioSession.type = "playback";
  openAudio(USUAL_PC_SAMPLE_RATE);
  connect();
  refreshOverlay();
  setInterval(() => send({
    type: "audio_report",
    ...audioReport,
    rate: session.audio.sampleRate,
    pcRate: session.audioFormat?.rate,
    state: session.audio.state,
    cushionMs: Math.round(session.audioCushionSecs * 1000),
    outputLatencyMs: Math.round((session.audio.outputLatency ?? 0) * 1000),
  }), AUDIO_REPORT_INTERVAL_MS);
};

overlay.addEventListener("click", () => {
  if (!session.started) return start();
  if (session.gameState === "no_window") return send({ type: "list_windows" });
  send({ type: "focus" });
});

// iOS only allows sound to start or resume from inside a touch.
document.addEventListener("touchend", resumeAudio);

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

const pad = byId("pad");
const setPadVisible = (isVisible) => {
  pad.hidden = !isVisible;
  document.body.classList.toggle("has-pad", isVisible);
};
setPadVisible(localStorage.getItem("isPadVisible") === "true");

const pressKey = (key) => send({ type: "key", key, state: "press" });

const toolbarActions = {
  windows: () => send({ type: "list_windows" }),
  menu: () => send({ type: "click", button: "right" }),
  "scroll-up": () => send({ type: "scroll", notches: 1 }),
  auto: () => pressKey("a"),
  text: () => textDialog.showModal(),
  pad: () => {
    setPadVisible(pad.hidden);
    localStorage.setItem("isPadVisible", String(!pad.hidden));
  },
};

byId("toolbar").addEventListener("click", ({ target }) => toolbarActions[target.dataset.action]?.());

const holdKeyWhileTouched = (button, key) => {
  const setHeld = (isHeld) => {
    button.classList.toggle("held", isHeld);
    send({ type: "key", key, state: isHeld ? "down" : "up" });
  };
  button.addEventListener("touchstart", () => setHeld(true));
  button.addEventListener("touchend", () => setHeld(false));
  button.addEventListener("touchcancel", () => setHeld(false));
};
holdKeyWhileTouched(document.querySelector('[data-action="skip"]'), "ctrl");
document.querySelectorAll("[data-hold-key]").forEach((button) => holdKeyWhileTouched(button, button.dataset.holdKey));

const directionPad = byId("direction-pad");

const directionAt = (touch) => {
  const bounds = directionPad.getBoundingClientRect();
  const x = touch.clientX - bounds.left - bounds.width / 2;
  const y = touch.clientY - bounds.top - bounds.height / 2;
  if (Math.hypot(x, y) < DIRECTION_DEAD_ZONE_PX) return "";
  if (Math.abs(x) > Math.abs(y)) return x > 0 ? "right" : "left";
  return y > 0 ? "down" : "up";
};

const setDirection = (direction) => {
  const previous = directionPad.dataset.direction ?? "";
  if (direction === previous) return;
  directionPad.dataset.direction = direction;
  if (previous) send({ type: "key", key: previous, state: "up" });
  if (direction) send({ type: "key", key: direction, state: "down" });
};

const followFinger = (event) => {
  event.preventDefault();
  setDirection(directionAt(event.targetTouches[0]));
};
directionPad.addEventListener("touchstart", followFinger, { passive: false });
directionPad.addEventListener("touchmove", followFinger, { passive: false });
directionPad.addEventListener("touchend", () => setDirection(""));
directionPad.addEventListener("touchcancel", () => setDirection(""));

byId("text-send").addEventListener("click", () => {
  send({ type: "text", text: textInput.value });
  textInput.value = "";
  textDialog.close();
});
byId("text-backspace").addEventListener("click", () => pressKey("backspace"));
byId("text-close").addEventListener("click", () => textDialog.close());
