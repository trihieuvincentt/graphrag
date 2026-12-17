/* Chat UI backed by the existing search and document-ingestion APIs. */
(() => {
  "use strict";

  const STORAGE_KEY = "hybrid-chat-conversations-v1";
  const SETTINGS_KEY = "hybrid-chat-settings-v1";
  const $ = (selector) => document.querySelector(selector);
  const app = $("#app");
  const historyList = $("#history-list");
  const messageList = $("#message-list");
  const conversationView = $("#conversation");
  const input = $("#message-input");
  const sendButton = $("#send-button");
  const stopButton = $("#stop-button");
  const toast = $("#toast");
  let toastTimer;
  let generation = null;
  let chats = loadChats();
  let activeChatId = chats[0]?.id || createChat().id;
  let settings = loadSettings();

  const icons = {
    copy: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/></svg>',
    copied: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12 4 4L19 6"/></svg>',
    regenerate: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.5 9A7 7 0 0 1 17 6.5L20 12M4 12l3 5.5A7 7 0 0 0 18.5 15"/></svg>',
    trash: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6m4-6v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg>',
    sun: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42"/></svg>',
    moon: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5 8.5 8.5 0 1 0 20.5 14.2Z"/></svg>',
  };

  function makeId() {
    return globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  }

  function loadChats() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
      if (!Array.isArray(saved)) return [];
      return saved.filter((chat) => (
        chat && typeof chat.id === "string" &&
        Array.isArray(chat.messages) &&
        chat.messages.every((message) => (
          message && typeof message.id === "string" &&
          ["user", "assistant"].includes(message.role) &&
          typeof message.content === "string"
        ))
      )).map((chat) => ({
        id: chat.id,
        title: typeof chat.title === "string" ? chat.title : "New chat",
        createdAt: Number.isFinite(chat.createdAt) ? chat.createdAt : Date.now(),
        updatedAt: Number.isFinite(chat.updatedAt) ? chat.updatedAt : Date.now(),
        messages: chat.messages,
      }));
    } catch (error) {
      console.warn("Could not restore saved conversations.", error);
      return [];
    }
  }

  function loadSettings() {
    try {
      const saved = JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}");
      return {
        theme: saved.theme === "dark" ? "dark" : "light",
        mode: saved.mode === "search" ? "search" : "auto",
        strategy: ["A", "B", "C", "D", "E", "F"].includes(saved.strategy) ? saved.strategy : "C",
        collapsed: saved.collapsed === true,
      };
    } catch (error) {
      console.warn("Could not restore saved preferences.", error);
      return { theme: "light", mode: "auto", strategy: "C", collapsed: false };
    }
  }

  function saveChats() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(chats));
    } catch (error) {
      console.error("Could not save conversations.", error);
      showToast("Your browser could not save this conversation.");
    }
  }

  function saveSettings() {
    try {
      localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
    } catch (error) {
      console.error("Could not save preferences.", error);
      showToast("Your browser could not save this preference.");
    }
  }

  function createChat() {
    const chat = { id: makeId(), title: "New chat", createdAt: Date.now(), updatedAt: Date.now(), messages: [] };
    chats.unshift(chat);
    saveChats();
    return chat;
  }

  function currentChat() {
    return chats.find((chat) => chat.id === activeChatId);
  }

  function getChat(id) {
    return chats.find((chat) => chat.id === id);
  }

  function showToast(message) {
    toast.textContent = message;
    toast.hidden = false;
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => { toast.hidden = true; }, 3600);
  }

  function updateTheme() {
    app.dataset.theme = settings.theme;
    $("#theme-icon").innerHTML = settings.theme === "dark" ? icons.sun : icons.moon;
    $("#theme-toggle").setAttribute(
      "aria-label",
      settings.theme === "dark" ? "Switch to light theme" : "Switch to dark theme",
    );
    document.querySelector('meta[name="theme-color"]').content = settings.theme === "dark" ? "#212121" : "#ffffff";
  }

  function historyGroup(timestamp) {
    const now = new Date();
    const date = new Date(timestamp);
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
    const yesterday = today - 86400000;
    const chatDate = new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
    if (chatDate === today) return "Today";
    if (chatDate === yesterday) return "Yesterday";
    if (chatDate >= today - 6 * 86400000) return "Previous 7 Days";
    return "Older";
  }

  function renderHistory() {
    historyList.replaceChildren();
    const query = $("#chat-search").value.trim().toLocaleLowerCase();
    const filtered = [...chats]
      .sort((a, b) => b.updatedAt - a.updatedAt)
      .filter((chat) => (
        !query ||
        chat.title.toLocaleLowerCase().includes(query) ||
        chat.messages.some((message) => message.content.toLocaleLowerCase().includes(query))
      ));
    const groups = new Map();
    for (const chat of filtered) {
      const label = historyGroup(chat.updatedAt);
      if (!groups.has(label)) groups.set(label, []);
      groups.get(label).push(chat);
    }

    for (const label of ["Today", "Yesterday", "Previous 7 Days", "Older"]) {
      const items = groups.get(label);
      if (!items?.length) continue;
      const group = document.createElement("section");
      group.className = "history-group";
      const heading = document.createElement("h2");
      heading.className = "history-group-title";
      heading.textContent = label;
      group.appendChild(heading);
      for (const chat of items) {
        const row = document.createElement("div");
        row.className = `history-item${chat.id === activeChatId ? " active" : ""}`;
        row.dataset.chatId = chat.id;
        const select = document.createElement("button");
        select.className = "history-select";
        select.type = "button";
        select.dataset.action = "select";
        select.textContent = chat.title || "New chat";
        select.title = chat.title || "New chat";
        const remove = document.createElement("button");
        remove.className = "delete-chat";
        remove.type = "button";
        remove.dataset.action = "delete";
        remove.setAttribute("aria-label", `Delete ${chat.title || "New chat"}`);
        remove.title = "Delete chat";
        remove.innerHTML = icons.trash;
        row.append(select, remove);
        group.appendChild(row);
      }
      historyList.appendChild(group);
    }
    $("#empty-history").hidden = filtered.length !== 0;
  }

  function renderMarkdown(element, text) {
    if (window.marked?.parse && window.DOMPurify?.sanitize) {
      element.innerHTML = window.DOMPurify.sanitize(window.marked.parse(text));
    } else {
      element.textContent = text;
    }
  }

  function addSourceChips(container, sources) {
    if (!Array.isArray(sources) || sources.length === 0) return;
    const list = document.createElement("div");
    list.className = "source-list";
    for (const source of sources) {
      const chip = document.createElement("span");
      chip.className = "source-chip";
      chip.textContent = source.id
        ? `[${source.id}] ${source.breadcrumb || "Nguồn trong kho tri thức"}`
        : "Nguồn trong kho tri thức";
      list.appendChild(chip);
    }
    container.appendChild(list);
  }

  function createMessageRow(message, index, chat) {
    const row = document.createElement("article");
    row.className = `message-row ${message.role}`;
    row.dataset.messageId = message.id;
    const content = document.createElement("div");
    content.className = "message-content";
    const bubble = document.createElement("div");
    bubble.className = `message-bubble${message.error ? " error-message" : ""}`;
    renderMarkdown(bubble, message.content);
    content.appendChild(bubble);
    if (message.role === "assistant") {
      addSourceChips(content, message.sources);
      if (!message.error && !message.stopped) {
        const tools = document.createElement("div");
        tools.className = "message-tools";
        const copy = document.createElement("button");
        copy.className = "message-tool";
        copy.type = "button";
        copy.dataset.action = "copy";
        copy.dataset.messageId = message.id;
        copy.setAttribute("aria-label", "Copy response");
        copy.title = "Copy";
        copy.innerHTML = icons.copy;
        const regenerate = document.createElement("button");
        regenerate.className = "message-tool";
        regenerate.type = "button";
        regenerate.dataset.action = "regenerate";
        regenerate.dataset.chatId = chat.id;
        regenerate.dataset.messageIndex = String(index);
        regenerate.setAttribute("aria-label", "Regenerate response");
        regenerate.title = "Regenerate response";
        regenerate.innerHTML = icons.regenerate;
        tools.append(copy, regenerate);
        content.appendChild(tools);
      }
    }
    row.appendChild(content);
    return row;
  }

  function renderConversation(shouldScroll = false) {
    const chat = currentChat();
    const messages = chat?.messages || [];
    $("#welcome-screen").hidden = messages.length > 0;
    messageList.replaceChildren();
    if (chat) {
      messages.forEach((message, index) => {
        messageList.appendChild(createMessageRow(message, index, chat));
      });
    }
    if (generation?.chatId === activeChatId) {
      const row = document.createElement("article");
      row.className = "message-row assistant";
      const content = document.createElement("div");
      content.className = "message-content";
      const indicator = document.createElement("div");
      indicator.className = "typing-indicator";
      indicator.setAttribute("aria-label", "Thinking");
      indicator.innerHTML = "<span></span><span></span><span></span>";
      content.appendChild(indicator);
      row.appendChild(content);
      messageList.appendChild(row);
    }
    stopButton.hidden = !generation;
    sendButton.hidden = Boolean(generation);
    if (shouldScroll) requestAnimationFrame(() => { conversationView.scrollTop = conversationView.scrollHeight; });
  }

  function render() {
    app.classList.toggle("sidebar-collapsed", settings.collapsed && window.innerWidth > 760);
    $("#collapse-sidebar").setAttribute(
      "aria-label",
      settings.collapsed && window.innerWidth > 760 ? "Expand sidebar" : "Collapse sidebar",
    );
    $("#collapse-sidebar").title = settings.collapsed && window.innerWidth > 760 ? "Expand sidebar" : "Collapse sidebar";
    updateTheme();
    renderHistory();
    renderConversation();
    $("#response-mode").value = settings.mode;
    $("#retrieval-strategy").value = settings.strategy;
    resizeInput();
  }

  function resizeInput() {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 220)}px`;
    input.style.overflowY = input.scrollHeight > 220 ? "auto" : "hidden";
  }

  function updateTitle(chat, firstMessage) {
    if (chat.messages.some((message) => message.role === "user")) return;
    const title = firstMessage.replace(/\s+/g, " ").trim();
    chat.title = title.length > 38 ? `${title.slice(0, 38).trimEnd()}…` : title || "New chat";
  }

  function addMessage(chat, role, content, extra = {}) {
    const message = { id: makeId(), role, content, ...extra };
    chat.messages.push(message);
    chat.updatedAt = Date.now();
    return message;
  }

  async function readJson(response) {
    let data;
    try {
      data = await response.json();
    } catch (error) {
      throw new Error("The server returned an unreadable response.");
    }
    if (!response.ok) {
      const reason = typeof data.detail === "string" ? data.detail : `Request failed (${response.status}).`;
      throw new Error(reason);
    }
    return data;
  }

  // Calls the project's retrieval and grounded-answer API.
  async function requestAnswer(chat, query) {
    if (generation) stopGeneration("Stopped because a new request was started.");
    const request = { chatId: chat.id, controller: new AbortController() };
    generation = request;
    renderConversation(true);
    renderHistory();
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: query, mode: settings.mode, strategy: settings.strategy }),
        signal: request.controller.signal,
      });
      const data = await readJson(response);
      if (generation !== request) return;
      if (typeof data.reply !== "string" || !data.reply.trim()) {
        throw new Error("Máy chủ không trả về câu trả lời hợp lệ.");
      }
      const target = getChat(chat.id);
      if (!target) return;
      addMessage(target, "assistant", data.reply, {
        sources: Array.isArray(data.sources) ? data.sources : [],
      });
      target.updatedAt = Date.now();
      saveChats();
    } catch (error) {
      if (error.name !== "AbortError" && generation === request) {
        const target = getChat(chat.id);
        if (target) {
          addMessage(target, "assistant", `I couldn't complete that request: ${error.message}`, { error: true });
          saveChats();
        }
      }
    } finally {
      if (generation === request) {
        generation = null;
        renderHistory();
        if (activeChatId === chat.id) renderConversation(true);
        else renderConversation();
      }
    }
  }

  function stopGeneration(reason = "Generation stopped.") {
    if (!generation) return;
    const request = generation;
    generation = null;
    request.controller.abort();
    const chat = getChat(request.chatId);
    if (chat) {
      addMessage(chat, "assistant", reason, { stopped: true });
      saveChats();
    }
    renderHistory();
    renderConversation(true);
  }

  async function submitMessage(text) {
    const query = text.trim();
    if (!query) return;
    const chat = currentChat() || createChat();
    activeChatId = chat.id;
    updateTitle(chat, query);
    addMessage(chat, "user", query);
    saveChats();
    input.value = "";
    resizeInput();
    renderHistory();
    renderConversation(true);
    await requestAnswer(chat, query);
  }

  async function regenerate(chatId, messageIndex) {
    const chat = getChat(chatId);
    if (!chat) return;
    let userIndex = messageIndex - 1;
    while (userIndex >= 0 && chat.messages[userIndex].role !== "user") userIndex -= 1;
    if (userIndex < 0) return;
    const query = chat.messages[userIndex].content;
    chat.messages.splice(userIndex + 1);
    activeChatId = chat.id;
    saveChats();
    render();
    await requestAnswer(chat, query);
  }

  async function refreshHealth() {
    const health = $("#health");
    const label = health.querySelector(".health-text");
    try {
      const response = await fetch("/api/health");
      const data = await readJson(response);
      if (data.status !== "ok") throw new Error(data.detail || "RAG pipeline chưa sẵn sàng.");
      health.dataset.state = "ok";
      label.textContent = `RAG sẵn sàng · ${data.collection}`;
      $("#topbar-status").textContent = `Kho tri thức: ${data.collection}`;
    } catch (error) {
      health.dataset.state = "error";
      label.textContent = "RAG chưa kết nối";
      health.title = error.message;
      $("#topbar-status").textContent = "RAG chưa kết nối";
    }
  }

  async function copyMessage(messageId) {
    const chat = currentChat();
    const message = chat?.messages.find((item) => item.id === messageId);
    if (!message) return;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(message.content);
      } else {
        const helper = document.createElement("textarea");
        helper.value = message.content;
        helper.style.position = "fixed";
        helper.style.opacity = "0";
        document.body.appendChild(helper);
        helper.select();
        const copied = document.execCommand("copy");
        helper.remove();
        if (!copied) throw new Error("Clipboard access is unavailable.");
      }
      showToast("Response copied.");
    } catch (error) {
      showToast(`Couldn't copy response: ${error.message}`);
    }
  }

  function closeMobileSidebar() {
    app.classList.remove("mobile-sidebar-open");
  }

  $("#new-chat").addEventListener("click", () => {
    activeChatId = createChat().id;
    closeMobileSidebar();
    render();
    input.focus();
  });

  $("#toggle-search").addEventListener("click", () => {
    if (settings.collapsed && window.innerWidth > 760) {
      settings.collapsed = false;
      saveSettings();
      render();
    }
    const wrap = $("#chat-search-wrap");
    wrap.hidden = !wrap.hidden;
    if (wrap.hidden) {
      $("#chat-search").value = "";
      renderHistory();
    } else {
      $("#chat-search").focus();
    }
  });
  $("#chat-search").addEventListener("input", renderHistory);

  historyList.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    const row = event.target.closest(".history-item");
    if (!button || !row) return;
    const chat = getChat(row.dataset.chatId);
    if (!chat) return;
    if (button.dataset.action === "delete") {
      if (!window.confirm(`Delete "${chat.title || "New chat"}"?`)) return;
      chats = chats.filter((item) => item.id !== chat.id);
      if (activeChatId === chat.id) activeChatId = (chats[0] || createChat()).id;
      saveChats();
      render();
      return;
    }
    activeChatId = chat.id;
    closeMobileSidebar();
    render();
  });

  $("#collapse-sidebar").addEventListener("click", () => {
    if (window.innerWidth <= 760) {
      closeMobileSidebar();
      return;
    }
    settings.collapsed = !settings.collapsed;
    saveSettings();
    render();
    $("#collapse-sidebar").setAttribute(
      "aria-label",
      settings.collapsed ? "Expand sidebar" : "Collapse sidebar",
    );
    $("#collapse-sidebar").title = settings.collapsed ? "Expand sidebar" : "Collapse sidebar";
  });
  $("#mobile-menu").addEventListener("click", () => app.classList.add("mobile-sidebar-open"));
  $("#sidebar-backdrop").addEventListener("click", closeMobileSidebar);
  $("#theme-toggle").addEventListener("click", () => {
    settings.theme = settings.theme === "dark" ? "light" : "dark";
    saveSettings();
    updateTheme();
  });
  $("#response-mode").addEventListener("change", (event) => {
    settings.mode = event.target.value === "search" ? "search" : "auto";
    saveSettings();
  });
  $("#retrieval-strategy").addEventListener("change", (event) => {
    settings.strategy = ["A", "B", "C", "D", "E", "F"].includes(event.target.value)
      ? event.target.value
      : "C";
    saveSettings();
  });

  $("#message-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    await submitMessage(input.value);
  });
  input.addEventListener("input", resizeInput);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      $("#message-form").requestSubmit();
    }
  });
  stopButton.addEventListener("click", () => stopGeneration());

  document.querySelector(".suggestion-grid").addEventListener("click", (event) => {
    const suggestion = event.target.closest("[data-prompt]");
    if (suggestion) void submitMessage(suggestion.dataset.prompt);
  });

  messageList.addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button) return;
    if (button.dataset.action === "copy") await copyMessage(button.dataset.messageId);
    if (button.dataset.action === "regenerate") {
      await regenerate(button.dataset.chatId, Number(button.dataset.messageIndex));
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeMobileSidebar();
  });
  window.addEventListener("resize", () => {
    const collapsed = settings.collapsed && window.innerWidth > 760;
    app.classList.toggle("sidebar-collapsed", collapsed);
    $("#collapse-sidebar").setAttribute("aria-label", collapsed ? "Expand sidebar" : "Collapse sidebar");
    $("#collapse-sidebar").title = collapsed ? "Expand sidebar" : "Collapse sidebar";
  });

  render();
  void refreshHealth();
})();
