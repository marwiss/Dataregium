// This file was generated with the assistance of an AI coding tool.
// Hands the sign-in's answer to the app opened as a file that started it (F322 b, ADR 0049).
// Nothing is sent before the person says yes, and the address only to an opener that answers as a file:
// a web page has an origin of its own and is refused. The app checks the state and holds the PKCE verifier.

const WAIT_MS = 10000;
const card = document.querySelector("[data-file-return]");
const answer = location.href;
const id = crypto.randomUUID();
const app = window.opener;
let timer = 0;

history.replaceState(null, "", location.pathname); // the code stays in no history and no address bar

function show(step) {
  card.querySelectorAll("[data-step]").forEach((part) => {
    part.hidden = part.dataset.step !== step;
  });
}

function finish(step) {
  clearTimeout(timer);
  window.removeEventListener("message", heard);
  show(step);
}

let sent = false;

function heard(event) {
  if (event.source !== app || event.origin !== "null" || event.data?.id !== id) return;
  if (event.data.type === "dataregium-file-here" && !sent) {
    sent = true;
    // A file has no origin to name as the target; it has just answered as the opener.
    app.postMessage({ type: "dataspatium-oauth-callback", url: answer, id }, "*");
  } else if (event.data.type === "dataspatium-oauth-ack" && sent) {
    finish("done");
    window.close();
  }
}

card.querySelector("[data-answer=yes]").addEventListener("click", () => {
  if (!app || app.closed) {
    finish("lost");
    return;
  }
  show("waiting");
  timer = setTimeout(() => finish("lost"), WAIT_MS);
  window.addEventListener("message", heard);
  app.postMessage({ type: "dataregium-file-hello", id }, "*");
});
card.querySelector("[data-answer=no]").addEventListener("click", () => finish("refused"));

show(app ? "ask" : "lost");
