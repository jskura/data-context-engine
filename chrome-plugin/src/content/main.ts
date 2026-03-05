// MAIN world content script - reads/writes CodeMirror editor
export {};
const SRC = "BQ_CONTEXT_MAIN";
const ISOLATED_SRC = "BQ_CONTEXT_ISOLATED";

// --- Editor Adapter ---

interface EditorAdapter {
  read(): string;
  insert(text: string, pos?: number): void;
  version: "cm6" | "cm5" | "fallback";
}

function createAdapter(): EditorAdapter | null {
  // Strategy 1: CodeMirror 6 (.cm-content has .cmView property)
  const cmContent = document.querySelector(".cm-content") as any;
  if (cmContent?.cmView?.view) {
    const view = cmContent.cmView.view;
    return {
      version: "cm6",
      read: () => view.state.doc.toString(),
      insert: (text: string, pos?: number) => {
        const insertPos = pos ?? view.state.selection.main.head;
        view.dispatch({ changes: { from: insertPos, insert: text } });
        view.dispatch({
          selection: { anchor: insertPos + text.length },
        });
      },
    };
  }

  // Strategy 2: CodeMirror 5 (global CodeMirror object)
  const CM = (window as any).CodeMirror;
  if (CM) {
    let cmInstance: any = null;
    const cmEl = document.querySelector(".CodeMirror") as any;
    if (cmEl?.CodeMirror) cmInstance = cmEl.CodeMirror;

    if (cmInstance) {
      return {
        version: "cm5",
        read: () => cmInstance.getValue(),
        insert: (text: string) => {
          const cursor = cmInstance.getCursor();
          cmInstance.replaceRange(text, cursor);
        },
      };
    }
  }

  // Strategy 3: DOM fallback (contenteditable)
  const editable = document.querySelector(
    '.cm-content, .CodeMirror-code, [contenteditable="true"]'
  );
  if (editable) {
    return {
      version: "fallback",
      read: () => {
        const lines = document.querySelectorAll(".cm-line, .CodeMirror-line");
        if (lines.length > 0) {
          return Array.from(lines)
            .map((el) => el.textContent ?? "")
            .join("\n");
        }
        return editable.textContent ?? "";
      },
      insert: (text: string) => {
        (editable as HTMLElement).focus();
        document.execCommand("insertText", false, text);
      },
    };
  }

  return null;
}

// --- Observe editor changes ---

function observeEditor(
  adapter: EditorAdapter,
  onChange: (sql: string) => void
): void {
  let lastSQL = "";
  const target = document.querySelector(".cm-content, .CodeMirror-code");
  if (!target) return;

  const observer = new MutationObserver(() => {
    const sql = adapter.read();
    if (sql !== lastSQL) {
      lastSQL = sql;
      onChange(sql);
    }
  });

  observer.observe(target, {
    childList: true,
    subtree: true,
    characterData: true,
  });
}

// --- Wait for editor to appear ---

function waitForEditor(maxWaitMs = 15000): Promise<EditorAdapter> {
  return new Promise((resolve, reject) => {
    const adapter = createAdapter();
    if (adapter) return resolve(adapter);

    const observer = new MutationObserver(() => {
      const adapter = createAdapter();
      if (adapter) {
        observer.disconnect();
        resolve(adapter);
      }
    });

    observer.observe(document.body, { childList: true, subtree: true });
    setTimeout(() => {
      observer.disconnect();
      reject(new Error("Editor not found within timeout"));
    }, maxWaitMs);
  });
}

// --- Initialize ---

async function init() {
  try {
    const adapter = await waitForEditor();
    console.log(`[BQ Context] Editor detected: ${adapter.version}`);

    // Push SQL changes to ISOLATED world
    observeEditor(adapter, (sql) => {
      window.postMessage({ source: SRC, type: "SQL_CHANGED", sql }, "*");
    });

    // Send initial SQL
    const initialSQL = adapter.read();
    if (initialSQL) {
      window.postMessage(
        { source: SRC, type: "SQL_CHANGED", sql: initialSQL },
        "*"
      );
    }

    // Handle requests from ISOLATED world
    window.addEventListener("message", (event) => {
      if (event.source !== window || event.data?.source !== ISOLATED_SRC)
        return;

      switch (event.data.type) {
        case "GET_EDITOR_CONTENT":
          window.postMessage(
            { source: SRC, type: "EDITOR_CONTENT", sql: adapter.read() },
            "*"
          );
          break;

        case "INSERT_SQL":
          adapter.insert(event.data.text, event.data.position);
          window.postMessage(
            { source: SRC, type: "INSERT_COMPLETE", success: true },
            "*"
          );
          break;
      }
    });
  } catch (err) {
    console.warn("[BQ Context] Editor detection failed:", err);
  }
}

init();
