(() => {
  const models = {
    104: { center: "1.04 ct · VS1", body: "12.04 × 8.52 × 3.68 mm", melee: "21 × 1.20 mm" },
    151: { center: "1.51 ct · VVS2", body: "13.96 × 9.58 × 3.96 mm", melee: "21 × 1.40 mm" },
  };
  const views = {
    front: { label: "front", orbit: "0deg 90deg 100%" },
    angle: { label: "three-quarter view", orbit: "45deg 84deg 100%" },
    side: { label: "side", orbit: "90deg 90deg 100%" },
    rear: { label: "back", orbit: "180deg 90deg 100%" },
  };

  const render = document.querySelector("#render");
  const screen = document.querySelector("#view-screen");
  const status = document.querySelector("#view-status");
  const toggle = document.querySelector("#interactive");
  const sizes = [...document.querySelectorAll("[data-size]")];
  const angles = [...document.querySelectorAll("[data-view]")];
  const sizeName = document.querySelector("#selected-center");
  const bodySize = document.querySelector("#selected-body");
  const haloSize = document.querySelector("#selected-halo");
  const blend = document.querySelector("#selected-blend");

  let size = "151";
  let view = "front";
  let viewer;
  let use3D = false;

  function setStatus(message) {
    status.textContent = message;
    status.hidden = !message;
  }

  function file(name) {
    return `assets/pear-${size}${name}`;
  }

  function alt() {
    return `${models[size].center.split(" · ")[0]} pink pear pendant, ${views[view].label}`;
  }

  function update() {
    const spec = models[size];
    sizeName.textContent = spec.center;
    bodySize.textContent = spec.body;
    haloSize.textContent = spec.melee;
    blend.href = `cad/pear-${size}-full.blend`;
    render.src = file(`-${view}.webp`);
    render.alt = alt();
    for (const button of sizes) {
      button.setAttribute("aria-pressed", button.dataset.size === size);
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
    viewer.setAttribute("camera-orbit", views[view].orbit);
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

  for (const button of sizes) {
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

  const form = document.querySelector("#estimate-form");
  const price = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
  const unitSetting = (35.31 - 26.08) / (38 - 28);
  function getInput(name) {
    const input = form.elements.namedItem(name);
    return Math.min(Number(input.max), Math.max(0, input.valueAsNumber || 0));
  }
  function revised(total, earlierCount, newDiameter, grams) {
    const removed = earlierCount - 21;
    const meleeEquivalents = earlierCount - 21 * (newDiameter / 1.3) ** 3;
    return total - unitSetting * removed - getInput("melee") * meleeEquivalents - 66.75 * grams;
  }
  form.addEventListener("input", () => {
    const small = revised(664.49, 28, 1.2, getInput("smallWeight"));
    const large = revised(838.06, 38, 1.4, getInput("largeWeight"));
    document.querySelector("#small-price").value = price.format(small);
    document.querySelector("#large-price").value = price.format(large);
    document.querySelector("#together-price").value = price.format(small + large + 45);
  });
  form.addEventListener("submit", event => event.preventDefault());
  form.hidden = false;
})();
