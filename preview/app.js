/* Interactive controls for Throwback RYB 85 Stage 1 preview */
(function () {
  "use strict";

  /* 1. Aero Dark / Flat Contrast / Light Apps live desktop simulator */
  const paletteSection = document.getElementById("palette");
  const modeBtns = document.querySelectorAll("[data-mode-btn]");
  const modeNote = document.getElementById("mode-note");
  const simRows = document.querySelectorAll(".sim-row:not(:disabled)");
  const simLink = document.getElementById("sim-link");
  const simApply = document.getElementById("sim-apply");
  const simWallpaper = document.getElementById("sim-wallpaper");

  const MODE_DATA = {
    aero: "Crimson active titlebar, cobalt taskbar, cobalt selection. Click rows to test.",
    contrast: "Flat Contrast pairs crimson titlebar with cobalt selection, amber frames, and cyan links.",
    "light-apps": "Light Apps keeps the crimson titlebar and cobalt taskbar over light Explorer.",
  };

  modeBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.dataset.modeBtn;
      if (!MODE_DATA[mode] || !paletteSection) return;
      paletteSection.dataset.mode = mode;
      modeBtns.forEach((b) => b.setAttribute("aria-selected", String(b === btn)));
      if (modeNote) modeNote.textContent = MODE_DATA[mode];
    });
  });

  simRows.forEach((row) => {
    row.addEventListener("click", () => {
      simRows.forEach((r) => r.setAttribute("aria-selected", String(r === row)));
      if (modeNote) modeNote.textContent = `Selected "${row.textContent.trim()}" in ${paletteSection.dataset.mode} mode.`;
    });
  });

  if (simLink) {
    simLink.addEventListener("click", () => {
      if (modeNote) modeNote.textContent = "Hyperlink sample: #00B0EC on Flat Contrast, #FFD447 on Aero Dark, cobalt on Light.";
    });
  }

  if (simApply) {
    simApply.addEventListener("click", () => {
      if (modeNote) modeNote.textContent = "Preview only. Stage 2 will generate the real Windows installer.";
    });
  }

  /* 2. Wallpaper slideshow switcher (also syncs live desktop simulator) */
  const wpMainImg = document.getElementById("wp-main-img");
  const wpMainTitle = document.getElementById("wp-main-title");
  const wpMainFile = document.getElementById("wp-main-file");
  const wpThumbs = document.querySelectorAll(".wp-thumb");

  wpThumbs.forEach((thumb) => {
    thumb.addEventListener("click", () => {
      wpThumbs.forEach((t) => t.setAttribute("aria-pressed", String(t === thumb)));
      if (wpMainImg) {
        wpMainImg.src = thumb.dataset.wpSrc;
        wpMainImg.alt = thumb.dataset.wpAlt;
      }
      if (simWallpaper) {
        simWallpaper.src = thumb.dataset.wpSrc;
      }
      if (wpMainTitle) wpMainTitle.textContent = thumb.dataset.wpTitle;
      if (wpMainFile) wpMainFile.textContent = thumb.dataset.wpFile;
    });
  });

  /* 3. Interactive cursor pad + animation pause control */
  const cursorPad = document.getElementById("cursor-pad");
  const padRole = document.getElementById("pad-role");
  const padMeta = document.getElementById("pad-meta");
  const cursorCards = document.querySelectorAll(".cursor-card");
  const padBgBtns = document.querySelectorAll("[data-pad-bg]");
  const toggleAnimBtn = document.getElementById("toggle-anim");
  const animImgs = document.querySelectorAll(".cursor-card img[data-anim], .cursor-card[data-anim] img");

  let animPaused = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function applyAnimState() {
    animImgs.forEach((img) => {
      img.src = animPaused ? img.dataset.static : img.dataset.gif;
    });
    if (toggleAnimBtn) {
      toggleAnimBtn.setAttribute("aria-pressed", String(animPaused));
      toggleAnimBtn.textContent = animPaused ? "Play animations" : "Pause animations";
    }
  }

  function applyCursor(card) {
    const name = card.dataset.cursor;
    const role = card.dataset.role;
    const hx = card.dataset.hx;
    const hy = card.dataset.hy;
    cursorCards.forEach((c) => c.setAttribute("aria-pressed", String(c === card)));
    if (cursorPad) {
      cursorPad.style.cursor = `url("./assets/cursors/${name}_32.png") ${hx} ${hy}, auto`;
    }
    if (padRole) padRole.textContent = role;
    if (padMeta) padMeta.textContent = `Move your mouse inside this pad to test ${name} (hotspot ${hx}, ${hy}).`;
  }

  cursorCards.forEach((card) => {
    card.addEventListener("click", () => applyCursor(card));
  });

  padBgBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const bg = btn.dataset.padBg;
      if (cursorPad) cursorPad.dataset.backdrop = bg;
      padBgBtns.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
    });
  });

  if (toggleAnimBtn) {
    toggleAnimBtn.addEventListener("click", () => {
      animPaused = !animPaused;
      applyAnimState();
    });
  }

  applyAnimState();
  const initialCursor = document.querySelector('.cursor-card[aria-pressed="true"]');
  if (initialCursor) applyCursor(initialCursor);

  /* 4. Icon backdrop toggle */
  const iconsSection = document.getElementById("icons");
  const iconBgBtns = document.querySelectorAll("[data-icon-bg]");

  iconBgBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      if (iconsSection) iconsSection.dataset.iconBackdrop = btn.dataset.iconBg;
      iconBgBtns.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
    });
  });

  /* 5. Playable 14-event soundboard */
  const soundStatus = document.getElementById("sound-status");
  const soundBtns = document.querySelectorAll(".sound-btn");
  let currentAudio = null;
  let currentBtn = null;

  function stopCurrent() {
    if (currentAudio) {
      currentAudio.pause();
      currentAudio.currentTime = 0;
      currentAudio = null;
    }
    if (currentBtn) {
      currentBtn.setAttribute("aria-pressed", "false");
      currentBtn.textContent = "Play";
      currentBtn = null;
    }
  }

  soundBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const wasSame = currentBtn === btn;
      stopCurrent();
      if (wasSame) {
        if (soundStatus) soundStatus.textContent = "Playback stopped.";
        return;
      }
      const wav = btn.dataset.wav;
      const ev = btn.dataset.event;
      const audio = new Audio(`./assets/sounds/${wav}`);
      currentAudio = audio;
      currentBtn = btn;
      btn.setAttribute("aria-pressed", "true");
      btn.textContent = "Stop";
      if (soundStatus) soundStatus.textContent = `Playing ${ev} (${wav}).`;
      audio.addEventListener("ended", () => {
        if (currentBtn === btn) {
          stopCurrent();
          if (soundStatus) soundStatus.textContent = `Finished ${ev}.`;
        }
      });
      audio.play().catch(() => {
        stopCurrent();
        if (soundStatus) soundStatus.textContent = `Could not play ${wav} in this browser session.`;
      });
    });
  });
})();
