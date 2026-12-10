// Opt-in visual experiment. No requests, queue changes, or changes to the original rotation.
(() => {
  // ?visual=personalizado (o antigo ?visual=teste continua funcionando).
  if (!["personalizado", "teste"].includes(new URLSearchParams(location.search).get("visual"))) return;
  const css = document.createElement("link");
  css.rel = "stylesheet";
  css.href = "/static/experimental.css";
  document.head.append(css);
  document.body.classList.add("visual-test");
  // The original image stays underneath and is also available with &fundo=imagem.
  if (new URLSearchParams(location.search).get("fundo") !== "imagem") {
    const video = document.createElement("video");
    video.className = "projection-background-video";
    video.muted = true;
    video.defaultMuted = true;
    video.autoplay = true;
    video.loop = true;
    video.playsInline = true;
    video.preload = "auto";
    video.setAttribute("aria-hidden", "true");
    video.src = "/static/background-coisas-quentes.mp4";
    const retry = document.createElement("button");
    retry.className = "background-video-retry";
    retry.textContent = "Iniciar vídeo de fundo";
    retry.hidden = true;
    retry.onclick = () =>
      video.play().catch(() => {
        retry.hidden = false;
      });
    video.addEventListener("playing", () => {
      retry.hidden = true;
    });
    video.addEventListener("error", () => {
      video.hidden = true;
      retry.hidden = true;
      console.warn(
        "O vídeo de fundo não carregou. Mantendo o fundo com imagem.",
      );
    });
    document.body.prepend(video);
    document.body.append(retry);
    video.play().catch(() => {
      if (!video.error) retry.hidden = false;
    });
  }
  const stage = document.getElementById("stage");
  let zones = [],
    previous = -1;
  function nextZone() {
    if (!zones.length) {
      zones = Array.from({ length: 9 }, (_, i) => i);
      for (let i = zones.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [zones[i], zones[j]] = [zones[j], zones[i]];
      }
      if (zones[zones.length - 1] === previous)
        [zones[0], zones[8]] = [zones[8], zones[0]];
    }
    return (previous = zones.pop());
  }
  function place(randomize = true) {
    const margin = 16;
    const top = Math.min(128, innerHeight * 0.18);
    const bottom = Math.min(80, innerHeight * 0.12);
    const maxX = Math.max(margin, innerWidth - stage.offsetWidth - margin);
    const maxY = Math.max(top, innerHeight - stage.offsetHeight - bottom);
    let x = parseFloat(stage.style.left) || margin,
      y = parseFloat(stage.style.top) || top;
    if (randomize) {
      const zone = nextZone();
      x = margin + (maxX - margin) * (((zone % 3) + Math.random()) / 3);
      y = top + (maxY - top) * ((Math.floor(zone / 3) + Math.random()) / 3);
    }
    stage.style.left = Math.max(margin, Math.min(x, maxX)) + "px";
    stage.style.top = Math.max(top, Math.min(y, maxY)) + "px";
  }
  function update() {
    const active = !stage.querySelector(".empty");
    const started = active && !stage.classList.contains("flash-active");
    stage.classList.toggle("flash-active", active);
    requestAnimationFrame(() => place(started));
  }
  stage.addEventListener("animationiteration", (event) => {
    if (event.animationName === "experimental-flash") place();
  });
  new MutationObserver(update).observe(stage, { childList: true });
  new ResizeObserver(() => place(false)).observe(stage);
  window.addEventListener("resize", () => place(false));
  css.onload = () => {
    const brand = document.querySelector("header .brand");
    if (brand) {
      const bounds = brand.getBoundingClientRect();
      brand.style.width = bounds.width + "px";
      brand.style.height = bounds.height + "px";
      const logo = document.createElement("img");
      logo.src = "/static/logo-lakraya-1ano.webp";
      logo.alt = "Lakraya 1 ano";
      logo.style.cssText =
        "display:block;width:100%;height:100%;object-fit:contain;";
      brand.replaceChildren(logo);
    }
    update();
  };
  update();
})();
