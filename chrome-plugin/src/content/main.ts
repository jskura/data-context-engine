// MAIN world content script - reads/writes CodeMirror editor
export {};
const SRC = "BQ_CONTEXT_MAIN";
const ISOLATED_SRC = "BQ_CONTEXT_ISOLATED";
const LOG = "[BQ Context MAIN]";

// --- Editor Adapter ---

interface EditorAdapter {
  read(): string;
  insert(text: string, pos?: number): void;
  version: "cm6" | "cm5" | "monaco" | "fallback";
}

/** Search inside shadow DOM trees for a selector */
function deepQuerySelector(selector: string, root: ParentNode = document): Element | null {
  const el = root.querySelector(selector);
  if (el) return el;

  // Search inside shadow roots
  const allElements = root.querySelectorAll("*");
  for (const element of allElements) {
    if (element.shadowRoot) {
      const found = deepQuerySelector(selector, element.shadowRoot);
      if (found) return found;
    }
  }
  return null;
}

function createAdapter(): EditorAdapter | null {
  // Strategy 1: CodeMirror 6 (.cm-content has .cmView property)
  const cmContent = deepQuerySelector(".cm-content") as any;
  if (cmContent?.cmView?.view) {
    const view = cmContent.cmView.view;
    console.log(`${LOG} Found CM6 editor via .cmView.view`);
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

  // Strategy 1b: CodeMirror 6 via EditorView on cm-editor
  const cmEditor = deepQuerySelector(".cm-editor") as any;
  if (cmEditor?.cmView?.view) {
    const view = cmEditor.cmView.view;
    console.log(`${LOG} Found CM6 editor via .cm-editor.cmView.view`);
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
    const cmEl = deepQuerySelector(".CodeMirror") as any;
    if (cmEl?.CodeMirror) cmInstance = cmEl.CodeMirror;

    if (cmInstance) {
      console.log(`${LOG} Found CM5 editor`);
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

  // Strategy 3: Monaco editor (used by some Google Cloud editors)
  const monacoEditor = (window as any).monaco?.editor;
  if (monacoEditor) {
    const editors = monacoEditor.getEditors?.() ?? [];
    if (editors.length > 0) {
      const editor = editors[0];
      console.log(`${LOG} Found Monaco editor`);
      return {
        version: "monaco",
        read: () => editor.getValue(),
        insert: (text: string, pos?: number) => {
          const model = editor.getModel();
          if (!model) return;
          const position = pos != null
            ? model.getPositionAt(pos)
            : editor.getPosition();
          editor.executeEdits("bq-context", [
            {
              range: { startLineNumber: position.lineNumber, startColumn: position.column, endLineNumber: position.lineNumber, endColumn: position.column },
              text,
            },
          ]);
        },
      };
    }
  }

  // Strategy 4: DOM fallback (contenteditable) — read lines from CM elements or textareas
  const editable = deepQuerySelector(
    '.cm-content, .CodeMirror-code, [contenteditable="true"], textarea.ace_text-input'
  );

  // Also check for textareas that might be the SQL editor
  const textareas = document.querySelectorAll("textarea");
  for (const ta of textareas) {
    if (ta.offsetHeight > 50 && ta.offsetWidth > 200) {
      console.log(`${LOG} Found large textarea (${ta.offsetWidth}x${ta.offsetHeight}), using as editor`);
      return {
        version: "fallback",
        read: () => ta.value,
        insert: (text: string) => {
          const start = ta.selectionStart;
          ta.value = ta.value.slice(0, start) + text + ta.value.slice(start);
          ta.selectionStart = ta.selectionEnd = start + text.length;
          ta.dispatchEvent(new Event("input", { bubbles: true }));
        },
      };
    }
  }

  if (editable) {
    console.log(`${LOG} Found editable element via DOM fallback: ${(editable as HTMLElement).tagName}.${editable.className.slice(0, 50)}`);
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

  // For CM6/CM5 DOM observation
  const target = deepQuerySelector(".cm-content, .CodeMirror-code, .cm-editor");

  if (target) {
    console.log(`${LOG} Observing mutations on: ${(target as HTMLElement).tagName}.${target.className.slice(0, 50)}`);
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

  // Also poll as backup (MutationObserver may miss some changes)
  setInterval(() => {
    try {
      const sql = adapter.read();
      if (sql !== lastSQL) {
        lastSQL = sql;
        console.log(`${LOG} SQL changed (via poll), length=${sql.length}`);
        onChange(sql);
      }
    } catch {
      // ignore read errors during polling
    }
  }, 1000);
}

// --- Wait for editor to appear ---

function waitForEditor(maxWaitMs = 30000): Promise<EditorAdapter> {
  return new Promise((resolve, reject) => {
    console.log(`${LOG} Waiting for editor (max ${maxWaitMs}ms)...`);

    const adapter = createAdapter();
    if (adapter) {
      console.log(`${LOG} Editor found immediately: ${adapter.version}`);
      return resolve(adapter);
    }

    // Log what we can see
    const cmContent = document.querySelector(".cm-content");
    const cmEditor = document.querySelector(".cm-editor");
    const cmCode = document.querySelector(".CodeMirror-code");
    const editables = document.querySelectorAll('[contenteditable="true"]');
    const textareas = document.querySelectorAll("textarea");
    console.log(`${LOG} DOM scan: .cm-content=${!!cmContent}, .cm-editor=${!!cmEditor}, .CodeMirror-code=${!!cmCode}, contenteditable=${editables.length}, textarea=${textareas.length}`);

    let found = false;

    // Strategy A: MutationObserver for DOM changes
    const observer = new MutationObserver(() => {
      if (found) return;
      const adapter = createAdapter();
      if (adapter) {
        found = true;
        observer.disconnect();
        console.log(`${LOG} Editor found via mutation: ${adapter.version}`);
        resolve(adapter);
      }
    });

    observer.observe(document.body, { childList: true, subtree: true });

    // Strategy B: Periodic polling (catches shadow DOM changes that MutationObserver misses)
    const pollInterval = setInterval(() => {
      if (found) {
        clearInterval(pollInterval);
        return;
      }
      const adapter = createAdapter();
      if (adapter) {
        found = true;
        clearInterval(pollInterval);
        observer.disconnect();
        console.log(`${LOG} Editor found via poll: ${adapter.version}`);
        resolve(adapter);
      }
    }, 500);

    setTimeout(() => {
      if (!found) {
        clearInterval(pollInterval);
        observer.disconnect();

        // Final diagnostic dump
        const all = document.querySelectorAll("*");
        const classes = new Set<string>();
        for (const el of all) {
          for (const cls of el.classList) {
            if (cls.startsWith("cm-") || cls.includes("editor") || cls.includes("Editor") || cls.includes("monaco")) {
              classes.add(cls);
            }
          }
        }
        console.warn(`${LOG} Editor NOT found within ${maxWaitMs}ms. Editor-related classes found:`, [...classes]);
        reject(new Error("Editor not found within timeout"));
      }
    }, maxWaitMs);
  });
}

// --- Initialize ---

async function init() {
  console.log(`${LOG} Content script loaded on: ${window.location.href}`);
  console.log(`${LOG} Frame: ${window === window.top ? "TOP" : "IFRAME"}`);

  try {
    const adapter = await waitForEditor();
    console.log(`${LOG} Editor detected: ${adapter.version}`);

    // Push SQL changes to ISOLATED world
    observeEditor(adapter, (sql) => {
      window.postMessage({ source: SRC, type: "SQL_CHANGED", sql }, "*");
    });

    // Send initial SQL
    const initialSQL = adapter.read();
    console.log(`${LOG} Initial SQL length: ${initialSQL.length}`);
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
    console.warn(`${LOG} Editor detection failed:`, err);
  }
}

init();
