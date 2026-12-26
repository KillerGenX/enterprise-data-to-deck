const fs = require('fs');
const path = "C:/Users/DELL/.gemini/antigravity/scratch/enterprise-data-to-deck/frontend/src/lib/api.ts";
let code = fs.readFileSync(path, 'utf8');

// 1. Patch intakeDeck payload interface and FormData append
code = code.replace(
  /intakeDeck: \(\s*payload: {([^}]*)},\s*token\?: string \| null,\s*\) => {/s,
  function(match, p1) {
    return "intakeDeck: (\n" +
      "      payload: { " + p1 + "  story_strategy?: string;\n" +
      "        customer_name?: string;\n" +
      "      },\n" +
      "      token?: string | null,\n" +
      "    ) => {";
  }
);
code = code.replace(
  /(\(payload\.files \|\| \[\]\)\.forEach\(\(f\) => fd\.append\("files", f\)\);)/,
  "$1\n      if (payload.story_strategy) fd.append(\"story_strategy\", payload.story_strategy);\n      if (payload.customer_name) fd.append(\"customer_name\", payload.customer_name);"
);

// 2. Patch saveVault payload interface
code = code.replace(
  /saveVault: \(\s*payload: {([^}]*)},\s*token\?: string \| null,\s*\) =>/s,
  function(match, p1) {
    return "saveVault: (\n" +
      "    payload: { " + p1 + "  routing_mode?: string;\n" +
      "      fast_model?: string;\n" +
      "    },\n" +
      "    token?: string | null,\n" +
      "  ) =>";
  }
);

// 3. Patch addDeckSources to the new signature
const oldAddDeckSources = /addDeckSources: \([\s\S]*?token\?: string \| null,\s*\) => {[\s\S]*?return req<DeckProjectRecord>\([^,]+, \{ method: "POST", body: fd \}, token\);\n  },/;

const newAddDeckSources = "addDeckSources: (deckId: string, files: File[], note?: string, url?: string, token?: string | null) => {\n" +
  "    const fd = new FormData();\n" +
  "    files.forEach((f) => fd.append(\"files\", f));\n" +
  "    if (note) fd.append(\"note\", note);\n" +
  "    if (url) fd.append(\"url\", url);\n" +
  "    return req<DeckProjectRecord>(`/api/v1/decks/${deckId}/sources`, { method: \"POST\", body: fd }, token);\n" +
  "  },";
code = code.replace(oldAddDeckSources, newAddDeckSources);


// 4. Append new methods to the end of the api object
const newMethods = "\n" +
  "  exportDeckUrl: (deckId: string, format: \"pptx\" | \"html\" | \"pdf\", mode: string = \"client\") => `/api/v1/decks/${deckId}/export/${format}?mode=${mode}`,\n" +
  "  pinMemory: (memoryId: string, pinned: boolean, token?: string | null) =>\n" +
  "    req<{ updated: boolean }>(`/api/v1/memory/${memoryId}/pin`, { method: \"POST\", body: JSON.stringify({ pinned }) }, token),\n" +
  "  createManualSop: (payload: { summary: string; category?: string; pinned?: boolean }, token?: string | null) =>\n" +
  "    req<{ id: string }>(`/api/v1/memory/sop`, { method: \"POST\", body: JSON.stringify(payload) }, token),\n" +
  "  askCompanyKb: (payload: { question: string; category?: string; execution_mode?: ExecutionMode }, token?: string | null) =>\n" +
  "    req<{ answer: string; sources: string[] }>(`/api/v1/company/kb/ask`, { method: \"POST\", body: JSON.stringify(payload) }, token),\n" +
  "  uploadCompanyTemplate: (file: File, token?: string | null) => {\n" +
  "    const fd = new FormData();\n" +
  "    fd.append(\"file\", file);\n" +
  "    return req<{ uploaded: boolean }>(`/api/v1/company/template`, { method: \"POST\", body: fd }, token);\n" +
  "  },\n" +
  "  uploadKbDocument: (file: File, category?: string, token?: string | null) => {\n" +
  "    const fd = new FormData();\n" +
  "    fd.append(\"file\", file);\n" +
  "    if (category) fd.append(\"category\", category);\n" +
  "    return req<{ id: string }>(`/api/v1/company/kb/document`, { method: \"POST\", body: fd }, token);\n" +
  "  },\n" +
  "  addSlide: (deckId: string, payload: { layout: string; action_title: string; insert_after?: number }, token?: string | null) =>\n" +
  "    req<{ slide: DeckSlide }>(`/api/v1/decks/${deckId}/slides`, { method: \"POST\", body: JSON.stringify(payload) }, token),\n" +
  "  reorderSlides: (deckId: string, slideNumbers: number[], token?: string | null) =>\n" +
  "    req<{ reordered: boolean }>(`/api/v1/decks/${deckId}/slides/reorder`, { method: \"POST\", body: JSON.stringify({ slide_numbers: slideNumbers }) }, token),\n" +
  "};";

code = code.replace(/};[\s\n]*$/, newMethods);

fs.writeFileSync(path, code);
