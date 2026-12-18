const labels = JSON.parse(document.currentScript.dataset.labels);
const tr = (key) => labels[key];
const countLabel = (n, singular, plural) => (n === 1 ? singular : plural);
document.addEventListener("click", (event) => {
    const languageButton = event.target.closest(".language");
    if (!languageButton) return;
    document.cookie =
        "chatatlas_language=" +
        languageButton.lang +
        "; Path=/; Max-Age=31536000; SameSite=Strict";
    location.reload();
});
