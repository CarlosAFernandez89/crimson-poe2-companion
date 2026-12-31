// Show only the listings of a trade results page, exactly as the site draws them.
// This changes what is visible and nothing else. It sends nothing, and the only
// thing the app asks it is whether the search found any listings.
(function () {
  if (window.poe2CompanionState) return;
  window.poe2CompanionState = function () {
    if (document.querySelector(".resultset .row")) return "results";
    return /no results found/i.test(document.body.innerText) ? "none" : "";
  };
  function compact() {
    const list = document.querySelector(".resultset .row")?.closest(".resultset");
    if (!list) return false; // sign-in, human check, error or no results: show it all
    for (let node = list.parentElement; node && node !== document.body; node = node.parentElement) {
      for (const other of node.parentElement.children) {
        const text = (other.textContent || "").slice(0, 300);
        if (other !== node && !/matched/i.test(text)) other.style.display = "none";
      }
    }
    window.scrollTo(0, 0);
    return true;
  }
  if (compact()) return;
  const observer = new MutationObserver(() => compact() && observer.disconnect());
  observer.observe(document.documentElement, { childList: true, subtree: true });
})();
