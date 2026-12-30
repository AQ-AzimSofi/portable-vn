/*:
 * @plugindesc Sends the current message to Portable VN so the phone can show it with ruby.
 * @help Added by install_text_plugin.py. Works with RPG Maker MV and MZ.
 */
(() => {
  const SERVER_PORT = 47810;

  const readToken = () => {
    const path = require("path");
    const tokenPath = path.join(process.env.LOCALAPPDATA, "portable-vn", "token.txt");
    return require("fs").readFileSync(tokenPath, "utf8").trim();
  };

  const post = (message) => {
    if (typeof require !== "function") return;
    try {
      const body = JSON.stringify(Object.assign({ sentAt: Date.now() }, message));
      const request = require("http").request({
        host: "127.0.0.1",
        port: SERVER_PORT,
        path: "/text?token=" + encodeURIComponent(readToken()),
        method: "POST",
        headers: { "Content-Type": "application/json", "Content-Length": Buffer.byteLength(body) },
      });
      // The game must keep running normally when Portable VN is not started.
      request.on("error", () => {});
      request.on("response", (response) => response.resume());
      request.end(body);
    } catch (error) {
      console.warn("Portable VN text was not sent:", error);
    }
  };

  const removeControlCodes = (text) =>
    String(text || "")
      .replace(/[\x1b\\][A-Za-z]+(\[[^\]]*\]|<[^>]*>)?/g, "")
      .replace(/[\x1b\\][^A-Za-z]/g, "")
      .replace(/[\x00-\x09\x0b-\x1f]/g, "");

  const speakerOf = (messageWindow) => {
    const yanflyNameWindow = messageWindow._nameWindow;
    if (yanflyNameWindow && yanflyNameWindow.active) return removeControlCodes(yanflyNameWindow._text);
    if ($gameMessage.speakerName) return removeControlCodes(messageWindow.convertEscapeCharacters($gameMessage.speakerName()));
    return "";
  };

  const startMessage = Window_Message.prototype.startMessage;
  Window_Message.prototype.startMessage = function () {
    startMessage.apply(this, arguments);
    if (!this._textState) return;
    post({ kind: "message", speaker: speakerOf(this), text: removeControlCodes(this._textState.text) });
  };

  const startScrollingText = Window_ScrollText.prototype.startMessage;
  Window_ScrollText.prototype.startMessage = function () {
    startScrollingText.apply(this, arguments);
    post({ kind: "message", speaker: "", text: removeControlCodes(this._text) });
  };

  const startChoices = Window_ChoiceList.prototype.start;
  Window_ChoiceList.prototype.start = function () {
    startChoices.apply(this, arguments);
    const choices = $gameMessage.choices().map((choice) => removeControlCodes(this.convertEscapeCharacters(choice)));
    post({ kind: "choices", choices });
  };
})();
