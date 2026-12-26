// This file was generated with the assistance of an AI coding tool.
// Hands the sign-in's answer to the app opened as a file that started it (F322 b, ADR 0049).
// Nothing is sent before the person says yes, and the address only to an opener that answers as a file:
// a web page has an origin of its own and is refused. The answer comes with a port, and the address goes through that
// port, so that only the page that answered can read it. The app checks the state and holds the PKCE verifier.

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

function heard(event) {
  const [port] = event.ports;
  if (event.source !== app || event.origin !== "null" || event.data?.id !== id) return;
  if (event.data.type !== "dataregium-file-here" || !port) return;
  window.removeEventListener("message", heard); // the first answer alone
  port.onmessage = (reply) => {
    if (reply.data?.type !== "dataspatium-oauth-ack" || reply.data.id !== id) return;
    finish("done");
    window.close();
  };
  port.postMessage({ type: "dataspatium-oauth-callback", url: answer, id });
}

card.querySelector("[data-answer=yes]").addEventListener("click", () => {
  if (!app || app.closed) {
    finish("lost");
    return;
  }
  show("waiting");
  timer = setTimeout(() => finish("lost"), WAIT_MS);
  window.addEventListener("message", heard);
  // A file has no origin to name as the target, and this carries the random id alone.
  // nosemgrep: javascript.browser.security.wildcard-postmessage-configuration.wildcard-postmessage-configuration
  app.postMessage({ type: "dataregium-file-hello", id }, "*");
});
card.querySelector("[data-answer=no]").addEventListener("click", () => finish("refused"));

show(app ? "ask" : "lost");
