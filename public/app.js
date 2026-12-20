/* Mémo — interface : conversation vocale, apprentissage local, calcul de moyenne. */
"use strict";

const $ = (id) => document.getElementById(id);

/* ------------------------------------------------------------ stockage local */
const store = {
  get(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  },
  set(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* navigation privée ou stockage plein : on continue sans mémoriser */
    }
  },
};

const normalize = (text) =>
  text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, " ").trim();

const frNumber = (value) =>
  Number(value).toLocaleString("fr-FR", { maximumFractionDigits: 2 });

async function api(path, body) {
  let response;
  try {
    response = await fetch(path, body
      ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
      : undefined);
  } catch {
    throw new Error("Connexion impossible. Vérifie ta connexion et réessaie.");
  }
  let data = null;
  try { data = await response.json(); } catch { /* réponse sans JSON */ }
  if (!response.ok) {
    throw new Error((data && data.error) || `Le serveur a répondu ${response.status}. Réessaie dans un instant.`);
  }
  return data;
}

function download(filename, text, type = "text/plain") {
  const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
  const link = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

/* ------------------------------------------------------------------ onglets */
const tabs = { talk: $("tab-talk"), grades: $("tab-grades") };
const panels = { talk: $("panel-talk"), grades: $("panel-grades") };
function showTab(name) {
  for (const key of Object.keys(tabs)) {
    tabs[key].setAttribute("aria-selected", String(key === name));
    panels[key].hidden = key !== name;
  }
}
tabs.talk.addEventListener("click", () => showTab("talk"));
tabs.grades.addEventListener("click", () => showTab("grades"));
showTab("talk");

/* ------------------------------------------------------------- état serveur */
api("/api/health")
  .then((health) => {
    const status = $("status");
    if (health.ai_enabled) {
      status.textContent = "IA Cohere active";
      status.dataset.state = "ai";
      status.title = `Recherche : ${health.rerank_model}. Rédaction : ${health.chat_model}.`;
    } else {
      status.textContent = "Mémoire locale seule, IA non configurée";
      status.title = "Ajoute la variable COHERE_API_KEY sur le serveur pour activer l'IA.";
    }
  })
  .catch(() => { $("status").textContent = "Serveur injoignable"; });

/* -------------------------------------------------------------- voix (sortie) */
const speakToggle = $("speak");
speakToggle.checked = store.get("memo.speak", true);
speakToggle.addEventListener("change", () => {
  store.set("memo.speak", speakToggle.checked);
  if (!speakToggle.checked && "speechSynthesis" in window) speechSynthesis.cancel();
});

function speak(text) {
  if (!speakToggle.checked || !("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "fr-FR";
  const voice = speechSynthesis.getVoices().find((v) => v.lang && v.lang.toLowerCase().startsWith("fr"));
  if (voice) utterance.voice = voice;
  speechSynthesis.speak(utterance);
}

/* ------------------------------------------------------------- conversation */
const log = $("log");
const ruled = log.parentElement;
const input = $("question");
const history = [];
let learned = store.get("memo.learned", []);
let busy = false;

const SOURCE_NOTES = { memory: "mémoire", learned: "appris", ai: "IA", calc: "calcul", unknown: "?" };

function addTurn(kind, note, text) {
  $("empty").hidden = true;
  const item = document.createElement("li");
  item.className = `turn turn--${kind}`;
  const margin = document.createElement("span");
  margin.className = "turn__note";
  margin.textContent = note;
  const body = document.createElement("span");
  body.className = "turn__text";
  body.textContent = text;
  item.append(margin, body);
  log.append(item);
  ruled.scrollTop = ruled.scrollHeight;
  return item;
}

function addAside(item, text) {
  const aside = document.createElement("span");
  aside.className = "turn__aside";
  aside.textContent = text;
  item.append(aside);
}

function openTeachForm(item, question) {
  if (item.querySelector(".teach")) return;
  const form = document.createElement("form");
  form.className = "teach";
  const field = Object.assign(document.createElement("input"), {
    type: "text", maxLength: 600, required: true, placeholder: "Écris la bonne réponse",
  });
  field.setAttribute("aria-label", `Bonne réponse pour : ${question}`);
  const save = Object.assign(document.createElement("button"), { type: "submit", textContent: "Retenir" });
  form.append(field, save);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const answer = field.value.trim();
    if (!answer) return;
    teach(question, answer);
    form.remove();
    item.querySelector(".turn__actions")?.remove();
  });
  item.append(form);
  ruled.scrollTop = ruled.scrollHeight;
  field.focus();
}

function teach(question, answer) {
  const key = normalize(question);
  learned = [{ question, answer }, ...learned.filter((entry) => normalize(entry.question) !== key)].slice(0, 200);
  store.set("memo.learned", learned);
  renderLearned();
  const confirmation = "C'est retenu. Je répondrai ainsi la prochaine fois.";
  addTurn("memo", "appris", confirmation);
  speak(confirmation);
}

function renderAnswer(question, result) {
  const item = addTurn("memo", SOURCE_NOTES[result.source] || "", result.answer);
  if (result.matched_question && result.method !== "exact") {
    addAside(item, `J'ai compris : « ${result.matched_question} »`);
  }
  if (result.source === "ai" && result.contexts.length) {
    addAside(item, `Appuyé sur : « ${result.contexts[0]} »`);
  }
  if (result.notice) addAside(item, result.notice);

  if (result.needs_teaching) {
    openTeachForm(item, question);
  } else if (result.source !== "calc") {
    const actions = document.createElement("span");
    actions.className = "turn__actions";
    const fix = Object.assign(document.createElement("button"), {
      type: "button", className: "link", textContent: "Corriger cette réponse",
    });
    fix.addEventListener("click", () => openTeachForm(item, question));
    actions.append(fix);
    item.append(actions);
  }
  ruled.scrollTop = ruled.scrollHeight;
}

async function ask(question) {
  question = question.trim();
  if (!question || busy) return;
  busy = true;
  input.value = "";
  addTurn("user", "toi", question);
  const pending = addTurn("memo turn--pending", "", "Mémo réfléchit…");
  try {
    const result = await api("/api/chat", { question, learned, history: history.slice(-6) });
    pending.remove();
    renderAnswer(question, result);
    speak(result.answer);
    history.push({ role: "user", content: question }, { role: "assistant", content: result.answer.slice(0, 600) });
  } catch (error) {
    pending.remove();
    addTurn("memo", "!", error.message);
  } finally {
    busy = false;
  }
}

$("ask").addEventListener("submit", (event) => {
  event.preventDefault();
  ask(input.value);
});

api("/api/suggestions")
  .then(({ questions }) => {
    for (const question of questions) {
      const item = document.createElement("li");
      const button = Object.assign(document.createElement("button"), { type: "button", textContent: question });
      button.addEventListener("click", () => ask(question));
      item.append(button);
      $("suggestions").append(item);
    }
  })
  .catch(() => {});

/* ------------------------------------------------------ réponses apprises */
function renderLearned() {
  $("learned-count").textContent = learned.length;
  $("export-learned").hidden = learned.length === 0;
  const list = $("learned-list");
  list.replaceChildren();
  learned.forEach((entry, index) => {
    const item = document.createElement("li");
    const text = document.createElement("span");
    const question = document.createElement("strong");
    question.textContent = entry.question;
    text.append(question, ` : ${entry.answer}`);
    const remove = Object.assign(document.createElement("button"), {
      type: "button", className: "link", textContent: "Oublier",
    });
    remove.setAttribute("aria-label", `Oublier la réponse à : ${entry.question}`);
    remove.addEventListener("click", () => {
      learned.splice(index, 1);
      store.set("memo.learned", learned);
      renderLearned();
    });
    item.append(text, remove);
    list.append(item);
  });
}
$("export-learned").addEventListener("click", () => {
  const data = Object.fromEntries(learned.map((entry) => [entry.question, entry.answer]));
  download("memo-reponses-apprises.json", JSON.stringify(data, null, 4), "application/json");
});
renderLearned();

/* -------------------------------------------------------------- voix (entrée) */
const mic = $("mic");
const micLabel = $("mic-label");
const voiceHint = $("voice-hint");
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

function hint(text) {
  voiceHint.textContent = text;
  voiceHint.hidden = !text;
}

if (!Recognition) {
  mic.disabled = true;
  hint("La dictée vocale n'est pas disponible dans ce navigateur. Utilise Chrome ou Edge, ou écris ta question.");
} else {
  const recognition = new Recognition();
  recognition.lang = "fr-FR";
  recognition.interimResults = true;
  let listening = false;
  let finalText = "";

  const setListening = (value) => {
    listening = value;
    mic.setAttribute("aria-pressed", String(value));
    micLabel.textContent = value ? "J'écoute, clique pour arrêter" : "Parler";
  };

  recognition.onresult = (event) => {
    let heard = "";
    finalText = "";
    for (const result of event.results) {
      heard += result[0].transcript;
      if (result.isFinal) finalText += result[0].transcript;
    }
    input.value = heard;
  };
  recognition.onerror = (event) => {
    const messages = {
      "not-allowed": "Le micro est bloqué. Autorise-le dans la barre d'adresse, ou écris ta question.",
      "service-not-allowed": "Le micro est bloqué. Autorise-le dans la barre d'adresse, ou écris ta question.",
      "no-speech": "Je n'ai rien entendu. Clique sur Parler et réessaie.",
      "audio-capture": "Aucun micro détecté sur cet appareil.",
      network: "La dictée a besoin d'Internet. Vérifie ta connexion.",
    };
    if (event.error !== "aborted") hint(messages[event.error] || "La dictée s'est interrompue. Réessaie.");
  };
  recognition.onend = () => {
    setListening(false);
    if (finalText.trim()) ask(finalText);
    finalText = "";
  };

  mic.addEventListener("click", () => {
    if (listening) {
      recognition.stop();
      return;
    }
    hint("");
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    try {
      recognition.start();
      setListening(true);
    } catch {
      hint("La dictée n'a pas pu démarrer. Réessaie.");
    }
  });
}

/* ------------------------------------------------------------------ moyenne */
const rowsBody = $("rows");
const PLACEHOLDERS = ["Mathématiques", "Anglais", "Algorithmique", "Bases de données", "Physique"];
let rows = store.get("memo.rows", [{}, {}, {}]);
if (!Array.isArray(rows) || rows.length === 0) rows = [{}, {}, {}];
let lastResult = null;
let timer = null;

function numberInput(value, label, max) {
  const field = Object.assign(document.createElement("input"), {
    type: "number", inputMode: "decimal", min: "0", step: "0.25", value: value ?? "",
  });
  if (max) field.max = String(max);
  field.setAttribute("aria-label", label);
  return field;
}

function renderRows() {
  rowsBody.replaceChildren();
  rows.forEach((row, index) => {
    const line = document.createElement("tr");
    const name = Object.assign(document.createElement("input"), {
      type: "text", maxLength: 60, value: row.name ?? "", placeholder: PLACEHOLDERS[index % PLACEHOLDERS.length],
    });
    name.setAttribute("aria-label", `Matière ${index + 1}`);
    const grade = numberInput(row.grade, `Note de la matière ${index + 1}, sur 20`, 20);
    const coef = numberInput(row.coef, `Coefficient de la matière ${index + 1}`);
    const remove = Object.assign(document.createElement("button"), {
      type: "button", className: "remove", textContent: "×",
    });
    remove.setAttribute("aria-label", `Supprimer la matière ${index + 1}`);

    name.addEventListener("input", () => { row.name = name.value; changed(); });
    grade.addEventListener("input", () => { row.grade = grade.value; changed(); });
    coef.addEventListener("input", () => { row.coef = coef.value; changed(); });
    remove.addEventListener("click", () => {
      rows.splice(index, 1);
      if (rows.length === 0) rows.push({});
      renderRows();
      changed();
    });

    for (const cell of [name, grade, coef, remove]) {
      const td = document.createElement("td");
      td.append(cell);
      line.append(td);
    }
    rowsBody.append(line);
  });
}

function completeRows() {
  return rows
    .filter((row) => row.grade !== undefined && row.grade !== "" && row.coef !== undefined && row.coef !== "")
    .map((row) => ({ name: (row.name || "").trim(), grade: Number(row.grade), coef: Number(row.coef) }));
}

function changed() {
  store.set("memo.rows", rows);
  clearTimeout(timer);
  timer = setTimeout(compute, 250);
}

function showVerdict(result) {
  const verdict = $("verdict");
  const error = $("grades-error");
  error.hidden = true;
  if (!result) {
    lastResult = null;
    delete verdict.dataset.passed;
    $("average").textContent = "–";
    $("mention").textContent = "En attente de tes notes";
    $("detail").textContent = "Remplis au moins une note et son coefficient.";
    $("target-answer").textContent = "";
    return;
  }
  const changedValue = !lastResult || lastResult.average !== result.average;
  lastResult = result;
  verdict.dataset.passed = String(result.passed);
  const value = $("average");
  value.textContent = frNumber(result.average);
  const scale = document.createElement("small");
  scale.textContent = `/${frNumber(result.scale)}`;
  value.append(scale);
  $("mention").textContent = `${result.mention}, ${result.passed ? "validé" : "non validé"}`;
  $("detail").textContent =
    `${result.subjects} matière${result.subjects > 1 ? "s" : ""}, total des coefficients ${frNumber(result.total_coef)}, ` +
    `${frNumber(result.total_points)} points.`;
  if (changedValue) {
    const mark = $("mark");
    mark.classList.remove("mark--draw");
    void mark.offsetWidth;
    mark.classList.add("mark--draw");
  }
  const answer = $("target-answer");
  if (!result.target) {
    answer.textContent = "";
  } else if (result.target.already_secured) {
    answer.textContent = "C'est déjà acquis, même avec un zéro.";
  } else if (result.target.reachable) {
    answer.textContent = `Il te faut au moins ${frNumber(result.target.needed)}/${frNumber(result.scale)} sur ce qu'il reste.`;
  } else {
    answer.textContent = `Hors d'atteinte : il faudrait ${frNumber(result.target.needed)}/${frNumber(result.scale)}.`;
  }
}

async function compute() {
  const subjects = completeRows();
  if (subjects.length === 0) {
    showVerdict(null);
    return;
  }
  const targetAverage = $("target-average").value;
  const targetCoef = $("target-coef").value;
  const body = { subjects, scale: 20 };
  if (targetAverage !== "" && targetCoef !== "" && Number(targetCoef) > 0) {
    body.target = { average: Number(targetAverage), remaining_coef: Number(targetCoef) };
  }
  try {
    showVerdict(await api("/api/average", body));
  } catch (error) {
    const box = $("grades-error");
    box.textContent = error.message;
    box.hidden = false;
  }
}

$("add-row").addEventListener("click", () => {
  if (rows.length >= 40) return;
  rows.push({});
  renderRows();
  store.set("memo.rows", rows);
  rowsBody.lastElementChild.querySelector("input").focus();
});
$("target-average").addEventListener("input", changed);
$("target-coef").addEventListener("input", changed);

$("download").addEventListener("click", () => {
  if (!lastResult) {
    const box = $("grades-error");
    box.textContent = "Saisis d'abord au moins une note et son coefficient.";
    box.hidden = false;
    return;
  }
  const lines = completeRows().map(
    (subject, index) => `${subject.name || `Matière ${index + 1}`} : ${frNumber(subject.grade)}/20, coefficient ${frNumber(subject.coef)}`
  );
  const text = [
    "Relevé de notes",
    `Établi le ${new Date().toLocaleDateString("fr-FR")}`,
    "",
    ...lines,
    "",
    `Total des points : ${frNumber(lastResult.total_points)}`,
    `Total des coefficients : ${frNumber(lastResult.total_coef)}`,
    `Moyenne : ${frNumber(lastResult.average)}/20 (${lastResult.mention}, ${lastResult.passed ? "validé" : "non validé"})`,
    "",
  ].join("\n");
  download("releve-de-notes.txt", text);
});

renderRows();
compute();
