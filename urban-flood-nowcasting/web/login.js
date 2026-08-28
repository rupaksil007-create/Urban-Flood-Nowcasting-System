/**
 * FLOOD PULSE — Login Page Logic
 *
 * DEMO login only.  No real authentication backend exists yet.
 * "Sign In" shows a demo notice; "Continue with Demo Access" redirects
 * directly to the dashboard.
 */

(function () {
    "use strict";

    const form    = document.getElementById("login-form");
    const msg     = document.getElementById("login-message");
    const demoBtn = document.getElementById("btn-demo");

    // Sign In — demo behavior
    form.addEventListener("submit", function (e) {
        e.preventDefault();
        const email = document.getElementById("email").value.trim();
        const pass  = document.getElementById("password").value;

        if (!email || !pass) {
            msg.textContent = "Please enter email and password.";
            return;
        }

        msg.textContent = "Demo mode — redirecting to dashboard…";
        setTimeout(function () {
            window.location.href = "/dashboard";
        }, 900);
    });

    // Demo Access — direct redirect
    demoBtn.addEventListener("click", function () {
        msg.textContent = "Launching demo dashboard…";
        setTimeout(function () {
            window.location.href = "/dashboard";
        }, 500);
    });
})();
