document.addEventListener("DOMContentLoaded", () => {
  const year = new Date().getFullYear();
  const footerText = document.querySelector(".site-footer p:first-child");
  if (footerText && !footerText.textContent.includes(year)) {
    footerText.textContent = `TickTalk · ${year}`;
  }

  setupTabs();

  const form = document.getElementById("symptom-form");
  const resultBox = document.getElementById("quiz-result");
  const resultContent = document.getElementById("quiz-result-content");
  if (!form || !resultBox || !resultContent) return;

  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const symptoms = Array.from(
      form.querySelectorAll('input[name="symptoms"]:checked')
    ).map((el) => el.value);

    const submitButton = form.querySelector('button[type="submit"]');
    const originalLabel = submitButton.textContent;
    submitButton.disabled = true;
    submitButton.textContent = "Checking…";

    try {
      const response = await fetch("/api/quiz/submit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ symptoms }),
      });
      const data = await response.json();

      if (!response.ok) {
        resultContent.innerHTML = `<p class="quiz-error">${
          data.error || "Something went wrong. Please try again."
        }</p>`;
      } else if (!data.matches || data.matches.length === 0) {
        resultContent.innerHTML =
          "<p>Not enough symptom overlap to suggest a likely condition. If you feel unwell after a tick bite, please see a healthcare provider.</p>";
      } else {
        resultContent.innerHTML = data.matches
          .map(
            (match) => `
              <div class="result-card">
                <h4>${match.label} — ${match.match_percent}% symptom match</h4>
                <div class="result-bar-track">
                  <div class="result-bar-fill" style="width:${match.match_percent}%"></div>
                </div>
                <a class="source-link" href="${match.source_url}" target="_blank" rel="noopener">${match.source_label}</a>
              </div>
            `
          )
          .join("");
      }

      resultBox.hidden = false;
      resultBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (err) {
      resultContent.innerHTML =
        '<p class="quiz-error">Could not reach the server. Please try again.</p>';
      resultBox.hidden = false;
    } finally {
      submitButton.disabled = false;
      submitButton.textContent = originalLabel;
    }
  });
});

function setupTabs() {
  const panels = Array.from(document.querySelectorAll(".tab-panel"));
  const navLinks = Array.from(document.querySelectorAll(".main-nav a[href^='#']"));
  if (!panels.length) return;

  function activate(tabId, { scroll = false } = {}) {
    const exists = panels.some((panel) => panel.id === tabId);
    const target = exists ? tabId : panels[0].id;

    navLinks.forEach((link) => {
      const isActive = link.getAttribute("href") === `#${target}`;
      link.classList.toggle("active", isActive);
    });

    panels.forEach((panel) => {
      panel.hidden = panel.id !== target;
    });

    if (scroll) {
      panels
        .find((panel) => panel.id === target)
        ?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  document.querySelectorAll('a[href^="#"]').forEach((link) => {
    const id = link.getAttribute("href").slice(1);
    if (!panels.some((panel) => panel.id === id)) return;
    link.addEventListener("click", (event) => {
      event.preventDefault();
      activate(id, { scroll: true });
      history.replaceState(null, "", `#${id}`);
    });
  });

  const initial = window.location.hash.replace("#", "");
  activate(initial);
}
