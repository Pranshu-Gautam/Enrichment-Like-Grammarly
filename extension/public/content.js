(() => {
  if (globalThis.__prospectReadSelection) return;
  const read = () => {
    const selection = window.getSelection();
    const selectedText = selection?.toString().replace(/\s+/g, " ").trim();
    if (!selectedText || selectedText.length < 2 || selectedText.length > 160 || selectedText.split(" ").length > 8) return null;
    const parent = selection.anchorNode?.parentElement;
    if (parent?.closest('input, textarea, [contenteditable="true"]')) return null;
    const text = (parent?.closest("article, main, section, div")?.innerText || parent?.innerText || "").replace(/\s+/g, " ");
    const start = Math.max(0, text.indexOf(selectedText) - 100);
    return { selectedText, pageUrl: location.href, pageTitle: document.title.slice(0, 500), contextSnippet: text.slice(start, start + 320), capturedAt: Date.now() };
  };
  globalThis.__prospectReadSelection = read;
  let snapshot = null;
  const host = document.createElement("div");
  host.style.cssText = "position:fixed;z-index:2147483647;display:none";
  const root = host.attachShadow({ mode: "closed" });
  root.innerHTML = '<style>button{font:600 13px system-ui;background:#0f766e;color:white;border:1px solid #fff;border-radius:20px;padding:9px 14px;box-shadow:0 3px 14px #0003;cursor:pointer}button:focus-visible{outline:3px solid #14b8a6;outline-offset:3px}</style><button type="button" aria-label="Research selected prospect">Research prospect ↗</button>';
  const button = root.querySelector("button");
  button.addEventListener("mousedown", event => event.preventDefault());
  button.addEventListener("click", () => {
    if (snapshot) void chrome.runtime.sendMessage({ type: "OPEN_SELECTION", selection: snapshot });
    host.style.display = "none";
  });
  void chrome.runtime.sendMessage({ type: "POLICY" }).then(response => {
    if (response.error) return;
    document.documentElement.append(host);
    const update = () => {
      snapshot = read();
      if (!snapshot) { host.style.display = "none"; return; }
      const rect = window.getSelection().getRangeAt(0).getBoundingClientRect();
      host.style.left = `${Math.max(8, Math.min(rect.left, innerWidth - 180))}px`;
      host.style.top = `${Math.max(8, Math.min(rect.bottom + 8, innerHeight - 48))}px`;
      host.style.display = "block";
      void chrome.runtime.sendMessage({ type: "STORE_SELECTION", selection: snapshot });
    };
    document.addEventListener("mouseup", () => setTimeout(update, 0));
    document.addEventListener("keyup", event => { if (event.key === "Escape") host.style.display = "none"; else if (event.shiftKey) update(); });
    window.addEventListener("scroll", () => { host.style.display = "none"; }, { passive: true });
  }).catch(() => {});
})();
