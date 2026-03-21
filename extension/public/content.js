const MAX_SNIPPET = 320;

function getContainerText(selection) {
  const parent = selection.anchorNode?.parentElement;
  const container = parent?.closest("article, main, section, div") || document.body;
  return (container.innerText || document.body.innerText || "").replace(/\s+/g, " ").trim();
}

function boundedSnippet(fullText, selectedText) {
  if (!fullText) {
    return "";
  }
  const normalized = fullText.toLowerCase();
  const index = normalized.indexOf(selectedText.toLowerCase());
  if (index === -1) {
    return fullText.slice(0, MAX_SNIPPET);
  }
  const start = Math.max(0, index - 110);
  const end = Math.min(fullText.length, index + selectedText.length + 180);
  return fullText.slice(start, end);
}

function captureSelection() {
  const selection = window.getSelection();
  const selectedText = selection?.toString().trim();
  if (!selection || !selectedText || selectedText.length < 2) {
    return;
  }
  chrome.storage.local.set({
    currentSelection: {
      selectedText,
      pageUrl: window.location.href,
      pageTitle: document.title,
      contextSnippet: boundedSnippet(getContainerText(selection), selectedText),
      capturedAt: Date.now()
    }
  });
}

document.addEventListener("mouseup", () => {
  window.setTimeout(captureSelection, 50);
});

document.addEventListener("keyup", () => {
  window.setTimeout(captureSelection, 50);
});
