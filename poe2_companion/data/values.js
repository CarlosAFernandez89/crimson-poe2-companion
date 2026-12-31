// Write what each listing's price is really worth beside it. The site sorts by its own
// currency rates, which can be old, so a dearer listing may show first. This works on the
// prices already on the page, inside the page. It sends nothing and tells the app nothing.
(function () {
  if (window.poe2CompanionValues) return;
  let worth = null; // {currency name: divines}, and how many chaos and exalted make a divine
  let waiting = false;

  function price(row) {
    const place = row.querySelector('[data-field="price"]') || row.querySelector(".price");
    if (!place) return null;
    const copy = place.cloneNode(true);
    copy.querySelectorAll(".poe2-worth").forEach((old) => old.remove());
    const picture = copy.querySelector("img[alt]");
    const text = copy.textContent.replace(/\s+/g, " ").toLowerCase();
    const names = Object.keys(worth.each).filter((name) => text.includes(name));
    const alt = picture ? picture.alt.toLowerCase() : "";
    const name = names.sort((a, b) => b.length - a.length)[0] || (alt in worth.each ? alt : "");
    const amount = text.match(/(\d[\d,]*(?:\.\d+)?)(?:\s*\/\s*(\d+))?\s*[x\u00d7]?/);
    if (!name || !amount) return null;
    const count = parseFloat(amount[1].replace(/,/g, "")) / (amount[2] ? parseFloat(amount[2]) : 1);
    return count > 0 && isFinite(count) ? { place, divines: count * worth.each[name] } : null;
  }

  function say(divines) {
    const [amount, unit] =
      divines >= 1 ? [divines, "divine"]
      : divines * worth.chaos >= 1 ? [divines * worth.chaos, "chaos"]
      : [divines * worth.exalted, "exalted"];
    return `${amount >= 100 ? Math.round(amount) : +amount.toPrecision(3)} ${unit}`;
  }

  function mark() {
    waiting = false;
    const rows = [...document.querySelectorAll(".resultset .row")];
    if (!worth) return document.querySelectorAll(".poe2-worth").forEach((old) => old.remove());
    let cheapest = Infinity; // of the ones further down
    for (const row of rows.reverse()) {
      const found = price(row);
      let note = row.querySelector(".poe2-worth");
      if (!found) {
        if (note) note.remove();
        continue;
      }
      const dearer = found.divines > cheapest * 1.03; // rates move a little all the time
      cheapest = Math.min(cheapest, found.divines);
      const text = `Worth ${say(found.divines)}${dearer ? ". Costs more than one listed below" : ""}`;
      if (!note) {
        note = document.createElement("div");
        note.className = "poe2-worth";
        found.place.appendChild(note);
      }
      if (note.textContent !== text) note.textContent = text;
      note.style.cssText = `margin-top:4px;font-size:14px;color:${dearer ? "#e8b04a" : "#9ccf8a"}`;
    }
  }

  function later() {
    if (waiting) return;
    waiting = true;
    setTimeout(mark, 150);
  }

  window.poe2CompanionValues = function (rates) {
    worth = rates;
    later();
  };
  // More listings arrive as the player scrolls.
  new MutationObserver((changes) => {
    const ours = (node) => node.className === "poe2-worth" || node.parentElement?.className === "poe2-worth";
    if (changes.some((change) => ![...change.addedNodes, ...change.removedNodes].every(ours))) later();
  }).observe(document.documentElement, { childList: true, subtree: true });
})();
