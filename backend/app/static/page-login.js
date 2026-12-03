/* Login: Token setzen (HttpOnly-Cookie über die API). */
(function () {
  "use strict";
  const S = window.Smemo;
  const form = document.getElementById("login-form");
  const errorLine = document.getElementById("login-error");

  const params = new URLSearchParams(window.location.search);
  const next = params.get("next") || "/";

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    const token = document.getElementById("token-input").value.trim();
    if (!token) return;
    errorLine.classList.add("hidden");
    try {
      await S.api("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: token }),
      });
      window.location.href = next.startsWith("/") ? next : "/";
    } catch (error) {
      errorLine.textContent = error.message;
      errorLine.classList.remove("hidden");
    }
  });
})();
