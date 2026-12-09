"use strict";

const el = id => document.getElementById(id);
const maxChars = 60000;
const initialSummary = el("summary").textContent;
const initialChatHelp = el("chatHelp").textContent;
let version = 0;
let originalFile = null;
let reviewed = null;
let proposal = null;
let approved = null;
let history = [];
let conversationId = null;
let workspaceToken = null;

function status(message, error = false) {
  el("status").textContent = message;
  el("status").classList.toggle("error", error);
}

function node(tag, text, className) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

function resetReview() {
  version++;
  reviewed = proposal = approved = null;
  history = [];
  conversationId = null;
  el("saveConversation").disabled = el("deleteConversation").disabled = true;
  el("agentRuns").replaceChildren();
  el("review").disabled = false;
  el("preview").disabled = false;
  el("preview").hidden = el("diffBox").hidden = el("download").hidden = true;
  el("question").disabled = el("send").disabled = true;
  el("question").value = "";
  el("chatStatus").textContent = el("count").textContent = "";
  el("summary").textContent = initialSummary;
  el("findings").replaceChildren();
  el("diagnostics").replaceChildren();
  el("diagnosticPanel").hidden = true;
  el("diff").replaceChildren();
  el("messages").replaceChildren(node("p", initialChatHelp));
  return version;
}

function source() {
  return {
    code: originalFile?.text ?? el("code").value,
    filename: el("name").value.trim() || "pasted_code"
  };
}

async function post(path, data) {
  const response = await fetch(path, {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)
  });
  const body = await response.json();
  if (!response.ok) {
    const detail = Array.isArray(body.detail) ? body.detail.map(e => e.msg).join(". ") : body.detail;
    throw new Error(detail || "The request failed. Please try again.");
  }
  return body;
}

el("code").oninput = () => {
  // Textareas normalize line endings. Retain an uploaded file's originals until the first edit.
  originalFile = null;
  el("example").hidden = !!el("code").value;
  resetReview();
  status("Review this version to see findings.");
};
el("name").oninput = () => { resetReview(); status("Review this file to see findings."); };
fetch("/health").then(response => response.ok ? response.json() : null).then(health => {
  if (!health?.provider) return;
  el("provider").textContent = health.mode === "multi" ? "Multi-agent review" : health.provider === "mock" ? "Offline demo" : "Provider · " + health.provider;
  if (health.history_enabled) initHistory();
  el("provider").hidden = false;
}).catch(() => {});

el("example").onclick = () => {
  if (el("code").value) return;
  resetReview();
  originalFile = null;
  el("code").value = 'public class Role {\n    public boolean isAdmin(String role) {\n        return role == "admin";\n    }\n}\n';
  el("name").value = "Role.java";
  el("example").hidden = true;
  status("Example loaded. Select Review code to check the comparison.");
};
el("openFile").onclick = () => el("file").click();
el("file").onchange = async () => {
  const file = el("file").files[0];
  el("file").value = "";
  if (!file) return;
  const current = resetReview();
  try {
    if (file.size > maxChars * 4 + 3) throw new Error("Choose a text file with up to 60,000 characters.");
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (current !== version) return;
    const text = new TextDecoder("utf-8", {fatal:true}).decode(bytes);
    if (text.includes("\0") || !text.trim()) throw new Error("Choose a nonempty UTF-8 text file.");
    if (Array.from(text).length > maxChars) throw new Error("Choose a text file with up to 60,000 characters.");
    originalFile = {text, bom: bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf};
    el("code").value = text;
    el("example").hidden = true;
    el("name").value = file.name;
    status("File opened. Select Review code to send it for review.");
  } catch (err) {
    if (current === version) status(err instanceof TypeError ? "Choose a UTF-8 text file." : err.message, true);
  }
};

el("review").onclick = async () => {
  const current = resetReview();
  const input = source();
  if (!input.code.trim() || Array.from(input.code).length > maxChars) {
    status("Enter 1 to 60,000 characters of source code.", true);
    return;
  }
  el("review").disabled = true;
  status("Reviewing the source…");
  try {
    const {review} = await post("/check", input);
    if (version !== current) return;
    reviewed = Object.freeze({...input, review, bom: originalFile?.bom ?? false});
    renderReview(review);
    status("Review complete. Your source is unchanged.");
  } catch (err) { if (version === current) status(err.message, true); }
  finally { if (version === current) el("review").disabled = false; }
};

el("preview").onclick = async () => {
  if (!reviewed) return;
  const current = version;
  el("preview").disabled = true;
  status("Preparing the proposed changes…");
  try {
    const result = await post("/preview", reviewed);
    if (current !== version) return;
    if (!result.diff || result.fixed_code === reviewed.code) {
      status(result.fix_notes || "The provider returned no changes.");
      return;
    }
    proposal = Object.freeze({...reviewed, fixed: result.fixed_code});
    el("diff").replaceChildren();
    for (const line of result.diff.split("\n")) {
      const kind = line.startsWith("+") && !line.startsWith("+++") ? "add" :
        line.startsWith("-") && !line.startsWith("---") ? "remove" : "";
      el("diff").append(node("span", line, kind));
    }
    el("notes").textContent = result.fix_notes;
    if (result.fix_agent) el("agentRuns").append(node("p", "CODE FIX · " + result.fix_agent.provider + " · " + result.fix_agent.seconds + "s", "status"));
    el("diffBox").hidden = false;
    el("preview").hidden = true;
    status("Review the diff. Apply these changes to the editor?");
    el("approve").focus();
  } catch (err) { if (current === version) status(err.message, true); }
  finally { if (current === version) el("preview").disabled = false; }
};

el("decline").onclick = () => {
  recordDecision("declined", proposal, conversationId);
  proposal = null;
  el("diffBox").hidden = true;
  el("preview").hidden = false;
  status("Changes declined. Your source is unchanged.");
};
el("approve").onclick = () => {
  const input = source();
  if (!proposal || input.code !== proposal.code || input.filename !== proposal.filename) {
    resetReview();
    status("The source changed. Review the current version before applying a fix.", true);
    return;
  }
  approved = proposal;
  recordDecision("approved", proposal, conversationId);
  version++;
  proposal = reviewed = null;
  el("question").disabled = el("send").disabled = true;
  originalFile = {text: approved.fixed, bom: approved.bom};
  el("code").value = approved.fixed;
  el("diffBox").hidden = true;
  el("download").hidden = false;
  el("chatStatus").textContent = "Review the fixed file to start a new discussion.";
  status("Changes applied to the editor. Download the fixed file or review it again.");
};
el("download").onclick = () => {
  if (!approved) return;
  const contents = approved.bom ? ["\uFEFF", approved.fixed] : [approved.fixed];
  const url = URL.createObjectURL(new Blob(contents, {type:"text/plain;charset=utf-8"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = approved.filename.split(/[\\/]/).pop() || "fixed_code.txt";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

function addTurn(role, text) {
  if (!history.length) el("messages").replaceChildren();
  const turn = node("div", "", "turn");
  turn.append(node("strong", role === "user" ? "You" : "DevPilot"), document.createTextNode(text));
  el("messages").append(turn);
  el("messages").scrollTop = el("messages").scrollHeight;
  history.push({role, text: text.slice(0, 4000)});
}
el("chatForm").onsubmit = async event => {
  event.preventDefault();
  const question = el("question").value.trim();
  if (!reviewed || !question || el("send").disabled) return;
  const current = version;
  el("send").disabled = true;
  el("chatStatus").textContent = "Thinking…";
  try {
    const response = conversationId ? await historyRequest("/history/" + conversationId + "/chat", "POST", {question}) : await post("/chat", {...reviewed, question, history: history.slice(-8)});
    if (current !== version) return;
    addTurn("user", question);
    addTurn("assistant", response.answer);
    if (el("question").value.trim() === question) el("question").value = "";
    el("chatStatus").textContent = "";
  } catch (err) { if (current === version) el("chatStatus").textContent = err.message; }
  finally { if (current === version) el("send").disabled = false; }
};

function renderReview(review) {
  el("summary").textContent = review.summary;
  el("count").textContent = review.comments.length + (review.comments.length === 1 ? " finding" : " findings");
  for (const finding of review.comments) {
    const row = node("article", "", "finding");
    row.append(node("small", finding.severity.toUpperCase() + " · " + finding.category + " · line " + finding.line));
    row.append(node("p", finding.body));
    if (finding.suggestion) row.append(node("p", finding.suggestion, "suggestion"));
    el("findings").append(row);
  }
  const diagnostics = el("diagnostics");
  diagnostics.replaceChildren();
  const dropped = review.dropped || [];
  const reports = review.specialist_reports || [];
  el("diagnosticPanel").hidden = !(dropped.length || reports.length || (review.warnings || []).length);
  el("diagnosticSummary").textContent = "REVIEW DIAGNOSTICS · " + dropped.length + " filtered/disputed";
  for (const warning of review.warnings || []) diagnostics.append(node("p", warning, "status"));
  if (review.verification_status) diagnostics.append(node("p", "Verification: " + review.verification_status, "status"));
  for (const item of dropped) {
    const c = item.comment;
    const row = node("article", "", "finding");
    row.append(node("small", item.reason + " · " + c.path + ":" + c.line));
    row.append(node("p", c.body));
    diagnostics.append(row);
  }
  for (const report of reports) {
    const details = node("details", "");
    details.append(node("summary", report.role.toUpperCase() + " · " + report.comments.length + " candidates, " + report.dropped.length + " filtered"));
    details.append(node("p", report.summary));
    for (const c of report.comments) details.append(node("p", c.path + ":" + c.line + " · " + c.body));
    diagnostics.append(details);
  }
  el("preview").hidden = !review.comments.length;
  el("send").disabled = el("question").disabled = false;
  el("messages").replaceChildren(node("p", "What would you like to know about this review?"));
  el("saveConversation").disabled = !workspaceToken;
  for (const run of review.agent_runs || []) {
    el("agentRuns").append(node("p", run.role.toUpperCase() + " · " + run.provider + " · " + run.seconds + "s · " + (run.input_tokens + run.output_tokens) + " tokens" + ((run.attempts || []).length ? " · " + run.attempts.join(", ") : ""), "status"));
  }
}

async function historyRequest(path, method="GET", data) {
  const response = await fetch(path, {method, headers: {"Content-Type":"application/json", "X-DevPilot-Workspace":workspaceToken}, ...(data ? {body:JSON.stringify(data)} : {})});
  const body = await response.json();
  if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "History request failed.");
  return body;
}
async function refreshHistory() {
  if (!workspaceToken) return;
  const query = encodeURIComponent(el("historySearch").value);
  try {
    const rows = await historyRequest("/history?q=" + query);
    el("historyList").replaceChildren();
    for (const row of rows) {
      const button = node("button", row.filename + " · " + new Date(row.updated_at).toLocaleDateString(), "secondary");
      button.onclick = async () => {
        const current = resetReview();
        try {
          const saved = await historyRequest("/history/" + row.id);
          if (current !== version) return;
          originalFile = {text:saved.code, bom:false};
          el("code").value = saved.code;
          el("name").value = saved.filename;
          el("example").hidden = true;
          conversationId = saved.id;
          reviewed = Object.freeze({code:saved.code, filename:saved.filename, review:saved.review, bom:false});
          renderReview(saved.review);
          for (const turn of saved.history) addTurn(turn.role, turn.text);
          el("saveConversation").disabled = true;
          el("deleteConversation").disabled = false;
          status("Saved conversation reopened.");
        } catch(err) { el("historyStatus").textContent = err.message; }
      };
      el("historyList").append(button);
    }
    el("historyStatus").textContent = rows.length ? rows.length + " saved conversation(s)." : "No saved conversations.";
  } catch(err) { el("historyStatus").textContent = err.message; }
}
function initHistory() {
  try {
    workspaceToken = localStorage.getItem("devpilot-workspace-v2");
    if (!/^[a-f0-9]{64}$/.test(workspaceToken || "")) {
      workspaceToken = Array.from(crypto.getRandomValues(new Uint8Array(32)), b=>b.toString(16).padStart(2,"0")).join("");
      localStorage.setItem("devpilot-workspace-v2",workspaceToken);
    }
  } catch(err) { return; }
  el("historyPanel").hidden = false;
  el("saveConversation").disabled = !reviewed;
  el("historySearch").onchange = refreshHistory;
  el("newChat").onclick = () => {
    resetReview(); originalFile = null; el("code").value = ""; el("name").value = "";
    el("example").hidden = false; status("New conversation. Paste source to review.");
  };
  el("saveConversation").onclick = async () => {
    if (!reviewed || conversationId) return;
    const current = version;
    el("saveConversation").disabled = true;
    try {
      const saved = await historyRequest("/history","POST",{...reviewed,history:history.slice(-100)});
      if (current === version) {
        conversationId = saved.id; el("deleteConversation").disabled = false;
        el("historyStatus").textContent = "Conversation saved.";
      }
      await refreshHistory();
    } catch(err) { if (current === version) { el("saveConversation").disabled = false; el("historyStatus").textContent=err.message; } }
  };
  el("deleteConversation").onclick = async () => {
    if (!conversationId || !confirm("Delete this saved conversation and source code?")) return;
    const id = conversationId;
    try {
      await historyRequest("/history/" + id,"DELETE");
      if (conversationId === id) {
        conversationId = null; el("deleteConversation").disabled = true;
        el("saveConversation").disabled = !reviewed;
      }
      await refreshHistory();
    } catch(err) { el("historyStatus").textContent=err.message; }
  };
  refreshHistory();
}

async function recordDecision(decision, proposed, id) {
  if (!proposed || !id || !workspaceToken) return;
  try {
    const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(proposed.code));
    const original_sha256 = Array.from(new Uint8Array(bytes), b=>b.toString(16).padStart(2,"0")).join("");
    await historyRequest("/history/" + id + "/approval", "POST", {decision,original_sha256,fixed_code:proposed.fixed});
    el("historyStatus").textContent = "Decision recorded in saved history.";
  } catch(err) { el("historyStatus").textContent = "Decision not saved: " + err.message; }
}
