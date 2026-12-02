document.querySelectorAll(".toggle-password").forEach((button) => {
    button.addEventListener("click", () => {
        const input = document.getElementById(button.dataset.target);
        const showing = input.type === "text";
        input.type = showing ? "password" : "text";
        button.textContent = showing ? "إظهار" : "إخفاء";
    });
});

// إخفاء رسائل التنبيه تلقائياً بعد عدة ثوانٍ
document.querySelectorAll(".alert").forEach((alert) => {
    window.setTimeout(() => {
        alert.style.opacity = "0";
        alert.style.transition = "opacity .4s";
        window.setTimeout(() => alert.remove(), 450);
    }, 4500);
});
