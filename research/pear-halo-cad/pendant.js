(() => {
  // variants.js is written by make_plates.py and lists every built pendant.
  const data = window.PEAR_VARIANTS || { stones: {}, variants: [] };
  const views = {
    front: { label: "front", orbit: "0deg 90deg 100%" },
    angle: { label: "three-quarter view", orbit: "45deg 84deg 100%" },
    side: { label: "side", orbit: "90deg 90deg 100%" },
    rear: { label: "back", orbit: "180deg 90deg 100%" },
  };

  const $ = selector => document.querySelector(selector);
  const render = $("#render");
  const screen = $("#view-screen");
  const status = $("#view-status");
  const toggle = $("#interactive");
  const sizes = [...document.querySelectorAll("[data-size]")];
  const angles = [...document.querySelectorAll("[data-view]")];
  const haloButtons = $("#halo-buttons");
  const fixed = (value, places = 2) => Number(value).toFixed(places);
  const exact = value => Number(value).toFixed(3).replace(/0$/, "");   // a third decimal only where it is needed
  const signed = value => (value > 0 ? "+" : value < 0 ? "−" : "") + fixed(Math.abs(value));

  let size = "151";
  let pick = "21";      // label of the halo option: its count, unless pendant.json gives the variant an id of its own
  let view = "front";
  let viewer;
  let use3D = false;

  const built = stone => data.variants.filter(v => v.stone === stone);
  const find = (stone, label) => data.variants.find(v => v.stone === stone && v.label === label);
  const melee = v => `${v.count} × ${fixed(v.diameter)} mm`;
  const named = v => v.label === String(v.count) ? "" : ` (${v.label})`;
  // The halo the quote section talks about for one stone: the picked one where it was built.
  const quoted = stone => find(stone, pick) || built(stone)[0] || { count: 21, diameter: stone === "106" ? 1.2 : 1.35 };

  function setStatus(message) {
    status.textContent = message;
    status.hidden = !message;
  }

  function file(name) {
    return `assets/pear-${find(size, pick).id}${name}`;
  }

  function alt() {
    const chosen = find(size, pick);
    return `${data.stones[size].carats} ct pink pear pendant with a ${chosen.count}-stone halo${named(chosen)}, ${views[view].label}`;
  }

  // What each cell of the specification tables shows for one pendant.
  const cells = {
    melee,
    carats: v => `${fixed(v.halo_carats)} ct`,
    gaps: v => `${fixed(v.margin)} / ${fixed(v.spacing)} mm`,
    rim: v => `${fixed(v.rim)} mm`,
    lean: v => v.bow ? `${v.lean}° · ${fixed(v.bow)} mm` : `${v.lean}° · level`,
    step: v => `${v.step.map(signed).join(" / ")} mm`,
    beads: v => `${v.beads} × ${exact(v.bead)} mm`,
    claws: v => `${v.claws} × ${fixed(v.claw)} mm wide`,
    body: v => `${v.body.map(n => fixed(n)).join(" × ")} mm`,
    band: v => v.band[1] ? `${fixed(v.band[0])} – ${fixed(v.band[1])} mm` : "No band",
    seat: v => `${exact(v.seat_wall)} mm`,
    back: v => `${fixed(v.back)} · ${fixed(v.back_gap)} mm`,
    inset: v => `${fixed(v.inset[0])} · ${fixed(v.inset[1])} mm`,
    culet: v => `${fixed(v.culet)} mm`,
    eyes: v => `${fixed(v.eye_span)} mm`,
    volume: v => `${fixed(v.volume)} mm³`,
    grams: v => `${fixed(v.grams)} g`,
  };

  function showSelection() {
    const chosen = find(size, pick);
    const stone = data.stones[size];
    $("#selected-center").textContent = `${stone.carats} ct · ${stone.clarity}`;
    $("#selected-halo").textContent = `${melee(chosen)} · ${fixed(chosen.halo_carats)} ct`;
    $("#selected-body").textContent = cells.body(chosen);
    $("#selected-metal").textContent = cells.grams(chosen);
    $("#selected-blend").href = `cad/pear-${chosen.id}-full.blend`;
    $("#selected-stl").href = `cad/pear-${chosen.id}-metal-mm.stl`;

    $("#spec-halo").textContent = `With a halo of ${chosen.count}${named(chosen)}`;
    for (const cell of document.querySelectorAll("[data-spec]")) {
      const other = find(cell.dataset.stone, pick);
      cell.textContent = other ? cells[cell.dataset.spec](other) : "Not built";
    }

    $("#options-title").textContent = `Halo options for the ${stone.carats} ct`;
    const rows = $("#options-rows");
    rows.replaceChildren(...built(size).map(v => {
      const row = document.createElement("tr");
      if (v === chosen) row.className = "decision";
      const choose = document.createElement("button");
      choose.type = "button";
      choose.textContent = `${v.count} stones${named(v)}`;
      choose.setAttribute("aria-pressed", v === chosen);
      choose.addEventListener("click", () => {
        pick = v.label;
        update();
      });
      const head = document.createElement("th");
      head.scope = "row";
      head.append(choose);
      row.append(head);
      for (const text of [`${fixed(v.diameter)} mm`, cells.carats(v), cells.gaps(v), cells.body(v), cells.grams(v)]) {
        const cell = document.createElement("td");
        cell.textContent = text;
        row.append(cell);
      }
      return row;
    }));
    $("#options").hidden = false;

    const sheet = `assets/pink-pear-${size}-halo-options`;
    const image = $("#options-image");
    $("#options-link").href = `${sheet}.png`;
    [image.width, image.height] = stone.sheet;
    image.src = `${sheet}.webp`;
    image.alt = `The ${stone.carats} ct pendant with halos of ${built(size).map(v => v.count).join(", ")} ` +
      "diamonds, each from the front, the side and the back at the same scale";
    $("#construction-image").src = file("-side.webp");
    $("#construction-caption").textContent = `${stone.carats} ct · ${melee(chosen)} · Side`;
    $("#files-title").textContent = `${stone.carats} ct · ${melee(chosen)} files`;
    for (const link of document.querySelectorAll("[data-file]")) {
      link.href = link.dataset.file.replace("ID", chosen.id).replace("STONE", size);
    }

    if (data.stones[106] && data.stones[151]) {
      const small = quoted("106");
      const large = quoted("151");
      const reports = [data.stones[106].report, data.stones[151].report];
      $("#rfq-halo").textContent = small.count === large.count
        ? `Please quote ${small.count} halo diamonds per pendant: ${fixed(small.diameter)} mm melee for IGI ${reports[0]} ` +
          `and ${fixed(large.diameter)} mm melee for IGI ${reports[1]}.`
        : `Please quote ${small.count} halo diamonds of ${fixed(small.diameter)} mm for IGI ${reports[0]} ` +
          `and ${large.count} halo diamonds of ${fixed(large.diameter)} mm for IGI ${reports[1]}.`;
      const note = $("#estimate-halo");
      note.textContent = `The calculator follows the halo picked above: ${melee(small)} on the 1.06 ct and ${melee(large)} on the 1.51 ct.`;
      note.hidden = false;
    }
    estimate();
  }

  function update() {
    if (!find(size, pick)) pick = built(size)[0].label;
    showSelection();
    render.src = file(`-${view}.webp`);
    render.alt = alt();
    for (const button of sizes) {
      button.setAttribute("aria-pressed", button.dataset.size === size);
    }
    for (const button of haloButtons.children) {
      button.setAttribute("aria-pressed", button.dataset.pick === pick);
      button.disabled = !find(size, button.dataset.pick);
    }
    for (const button of angles) {
      button.setAttribute("aria-pressed", button.dataset.view === view);
    }
    toggle.setAttribute("aria-pressed", use3D);
    toggle.textContent = use3D ? "Show render" : "Interactive 3D";
    render.hidden = !!viewer && use3D;
    if (!viewer) return;
    viewer.hidden = !use3D;
    if (!use3D) return;
    viewer.setAttribute("alt", alt());
    viewer.setAttribute("poster", file(`-${view}.webp`));
    // Every view starts centred and at its own zoom, whatever panning or zooming came before.
    viewer.setAttribute("camera-orbit", views[view].orbit);
    viewer.setAttribute("camera-target", "auto auto auto");
    viewer.setAttribute("field-of-view", "29deg");
    const source = file(".glb");
    if (viewer.getAttribute("src") !== source) {
      setStatus("Loading 3D model…");
      viewer.setAttribute("src", source);
    } else if (viewer.loaded) {
      setStatus("Drag to rotate or scroll to zoom.");
    }
  }

  function fallback() {
    use3D = false;
    update();
    setStatus("3D is unavailable on this device. The rendered views are available.");
  }

  async function switchViewer() {
    use3D = !use3D;
    setStatus(use3D ? "Loading 3D model…" : "");
    update();
    if (!use3D || viewer) return;
    try {
      await import("../../vendor/model-viewer/model-viewer.min.js");
      if (viewer) return;
      viewer = document.createElement("model-viewer");
      viewer.setAttribute("camera-controls", "");
      viewer.setAttribute("disable-tap", "");   // a click would re-centre on that spot and push the pendant off screen
      viewer.setAttribute("interaction-prompt", "none");
      viewer.setAttribute("touch-action", "pan-y");
      viewer.setAttribute("shadow-intensity", "0");
      viewer.setAttribute("field-of-view", "29deg");
      viewer.setAttribute("max-camera-orbit", "auto 180deg 230%");
      viewer.setAttribute("min-camera-orbit", "auto 0deg 35%");
      viewer.addEventListener("load", () => {
        if (!use3D) return;
        viewer.jumpCameraToGoal();
        setStatus("Drag to rotate or scroll to zoom.");
      });
      viewer.addEventListener("error", () => {
        if (use3D) fallback();
      });
      screen.append(viewer);
      update();
    } catch {
      if (use3D) fallback();
    }
  }

  // Re-quote estimate: the original quote less the setting and melee it no longer needs.
  const form = $("#estimate-form");
  const price = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
  const unitSetting = (35.31 - 26.08) / (38 - 28);
  function getInput(name) {
    const input = form.elements.namedItem(name);
    return Math.min(Number(input.max), Math.max(0, input.valueAsNumber || 0));
  }
  function revised(total, earlierCount, halo, grams) {
    const removed = earlierCount - halo.count;
    const meleeEquivalents = earlierCount - halo.count * (halo.diameter / 1.3) ** 3;
    return total - unitSetting * removed - getInput("melee") * meleeEquivalents - 66.75 * grams;
  }
  function estimate() {
    // 664.49 and 28 melee are the Dec 1 quote for the 1.04 ct stone that the 1.06 ct replaces.
    const small = revised(664.49, 28, quoted("106"), getInput("smallWeight"));
    const large = revised(838.06, 38, quoted("151"), getInput("largeWeight"));
    $("#small-price").value = price.format(small);
    $("#large-price").value = price.format(large);
    $("#together-price").value = price.format(small + large + 45);
  }
  form.addEventListener("input", estimate);
  form.addEventListener("submit", event => event.preventDefault());
  form.hidden = false;

  if (!data.variants.length) return;   // nothing built: the page keeps the figures written into it
  if (!built(size).length) size = data.variants[0].stone;

  const ordered = [...data.variants].sort((a, b) => a.count - b.count || a.label.localeCompare(b.label));
  for (const halo of new Map(ordered.map(v => [v.label, v])).values()) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.pick = halo.label;
    button.textContent = halo.label;
    button.setAttribute("aria-label", `${halo.count} halo diamonds${named(halo)}`);
    button.addEventListener("click", () => {
      pick = halo.label;
      update();
    });
    haloButtons.append(button);
  }
  for (const button of sizes) {
    button.hidden = !built(button.dataset.size).length;
    button.addEventListener("click", () => {
      size = button.dataset.size;
      update();
    });
  }
  for (const button of angles) {
    button.addEventListener("click", () => {
      view = button.dataset.view;
      update();
    });
  }
  toggle.addEventListener("click", switchViewer);
  for (const id of ["controls", "view-buttons", "interactive"]) {
    document.getElementById(id).hidden = false;
  }
  update();
})();
