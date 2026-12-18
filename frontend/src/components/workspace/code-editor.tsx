"use client";

import { useEffect, useState } from "react";
import Editor, { loader } from "@monaco-editor/react";

type Language = "typescript" | "python" | "json" | "css" | "sql" | "plaintext";

export function CodeEditor({
  path,
  value,
  language,
  theme,
  onChange,
  onSelectionChange,
}: {
  path: string;
  value: string;
  language: Language;
  theme: "light" | "dark";
  onChange: (value: string) => void;
  onSelectionChange: (range: string | null) => void;
}) {
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let active = true;
    // Turbopack resolves worker URLs relative to this file; bare package specifiers fail.
    globalThis.MonacoEnvironment = {
      getWorker(_workerId, label) {
        if (label === "typescript" || label === "javascript") {
          return new Worker(new URL("../../../node_modules/monaco-editor/esm/vs/language/typescript/ts.worker.js", import.meta.url), { type: "module" });
        }
        if (label === "json") {
          return new Worker(new URL("../../../node_modules/monaco-editor/esm/vs/language/json/json.worker.js", import.meta.url), { type: "module" });
        }
        if (label === "css" || label === "scss" || label === "less") {
          return new Worker(new URL("../../../node_modules/monaco-editor/esm/vs/language/css/css.worker.js", import.meta.url), { type: "module" });
        }
        return new Worker(new URL("../../../node_modules/monaco-editor/esm/vs/editor/editor.worker.js", import.meta.url), { type: "module" });
      },
    };
    import("monaco-editor").then((monaco) => {
      loader.config({ monaco });
      if (active) setReady(true);
    });
    return () => {
      active = false;
    };
  }, []);

  if (!ready) {
    return <div className="p-4 font-mono text-xs leading-4 text-muted">Loading editor…</div>;
  }

  return (
    <Editor
      height="100%"
      path={path}
      language={language}
      value={value}
      theme={theme === "dark" ? "site-studio-dark" : "site-studio-light"}
      beforeMount={(monaco) => {
        monaco.editor.defineTheme("site-studio-light", {
          base: "vs",
          inherit: true,
          rules: [],
          colors: {
            "editor.background": "#FAFAF7",
            "editor.foreground": "#232421",
            "editorLineNumber.foreground": "#6E716A",
            "editor.lineHighlightBackground": "#EFEEE9",
            "editor.selectionBackground": "#E0ECE4",
            "editorCursor.foreground": "#235A46",
          },
        });
        monaco.editor.defineTheme("site-studio-dark", {
          base: "vs-dark",
          inherit: true,
          rules: [],
          colors: {
            "editor.background": "#181E1A",
            "editor.foreground": "#F0F2EB",
            "editorLineNumber.foreground": "#9CAAA0",
            "editor.lineHighlightBackground": "#252E28",
            "editor.selectionBackground": "#304637",
            "editorCursor.foreground": "#9AD7B6",
          },
        });
      }}
      onChange={(next) => onChange(next ?? "")}
      onMount={(editor) => {
        editor.onDidChangeCursorSelection(() => {
          const selection = editor.getSelection();
          if (!selection || selection.isEmpty()) {
            onSelectionChange(null);
            return;
          }
          onSelectionChange(
            `${selection.startLineNumber}–${selection.endLineNumber}`
          );
        });
      }}
      options={{
        fontFamily: "var(--font-jetbrains), ui-monospace, monospace",
        fontSize: 13,
        lineHeight: 20,
        minimap: { enabled: false },
        scrollBeyondLastLine: false,
        automaticLayout: true,
        padding: { top: 12, bottom: 12 },
        tabSize: 2,
      }}
    />
  );
}
