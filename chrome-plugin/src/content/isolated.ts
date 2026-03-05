// ISOLATED world content script - bridges MAIN world <-> Chrome APIs
export {};
const MAIN_SRC = "BQ_CONTEXT_MAIN";
const ISOLATED_SRC = "BQ_CONTEXT_ISOLATED";

// --- Forward SQL changes from MAIN world to service worker ---

window.addEventListener("message", (event) => {
  if (event.source !== window || event.data?.source !== MAIN_SRC) return;

  if (event.data.type === "SQL_CHANGED") {
    chrome.runtime.sendMessage({
      type: "SQL_CHANGED",
      sql: event.data.sql,
      timestamp: Date.now(),
    });
  }

  if (event.data.type === "INSERT_COMPLETE") {
    chrome.runtime.sendMessage({
      type: "INSERT_COMPLETE",
      success: event.data.success,
    });
  }
});

// --- Handle requests from service worker / side panel ---

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  switch (message.type) {
    case "GET_SQL_FROM_EDITOR":
      requestFromMainWorld("GET_EDITOR_CONTENT").then((sql) => {
        sendResponse({ sql });
      });
      return true; // async response

    case "INSERT_SQL":
      window.postMessage(
        {
          source: ISOLATED_SRC,
          type: "INSERT_SQL",
          text: message.text,
          position: message.position,
        },
        "*"
      );
      sendResponse({ sent: true });
      break;
  }
});

// --- Bridge helper: request -> response via postMessage ---

function requestFromMainWorld(type: string): Promise<string> {
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(
      () => reject(new Error("MAIN world timeout")),
      3000
    );

    const handler = (event: MessageEvent) => {
      if (event.source !== window || event.data?.source !== MAIN_SRC) return;
      if (
        type === "GET_EDITOR_CONTENT" &&
        event.data.type === "EDITOR_CONTENT"
      ) {
        clearTimeout(timeout);
        window.removeEventListener("message", handler);
        resolve(event.data.sql);
      }
    };

    window.addEventListener("message", handler);
    window.postMessage({ source: ISOLATED_SRC, type }, "*");
  });
}
