/**
 * Flannigan Lab — Progressive UI Enhancements
 * 1. Accessible mobile navigation menu toggle (ARIA + Escape + link close)
 * 2. Accessible collapsible alumni roster accordion
 * 3. Accessible looping scientific video controls & prefers-reduced-motion pause
 */
(function () {
  "use strict";

  // 1. Mobile Navigation Menu
  var navToggle = document.getElementById("nav-toggle");
  var navList = document.getElementById("primary-nav-list");

  function setNavOpen(isOpen) {
    if (!navToggle || !navList) {
      return;
    }
    navToggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
    navList.classList.toggle("is-open", isOpen);
  }

  if (navToggle && navList) {
    navToggle.addEventListener("click", function () {
      var expanded = navToggle.getAttribute("aria-expanded") === "true";
      setNavOpen(!expanded);
    });

    navList.addEventListener("click", function (event) {
      if (event.target && event.target.tagName === "A") {
        setNavOpen(false);
      }
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && navToggle.getAttribute("aria-expanded") === "true") {
        setNavOpen(false);
        navToggle.focus();
      }
    });
  }

  // 2. Collapsible Alumni Accordion (progressive enhancement: open if JS disabled)
  var alumniToggle = document.getElementById("alumni-toggle");
  var alumniPanel = document.getElementById("alumni-panel");

  function setAlumniExpanded(isExpanded) {
    if (!alumniToggle || !alumniPanel) {
      return;
    }
    alumniToggle.setAttribute("aria-expanded", isExpanded ? "true" : "false");
    alumniPanel.hidden = !isExpanded;

    var labelSpan = alumniToggle.querySelector(".alumni-toggle-text");
    if (labelSpan) {
      var nextText = isExpanded
        ? labelSpan.getAttribute("data-hide-label")
        : labelSpan.getAttribute("data-show-label");
      if (nextText) {
        labelSpan.textContent = nextText;
      }
    }
  }

  if (alumniToggle && alumniPanel) {
    // Collapse initially when JS is active
    setAlumniExpanded(false);

    alumniToggle.addEventListener("click", function () {
      var expanded = alumniToggle.getAttribute("aria-expanded") === "true";
      setAlumniExpanded(!expanded);
    });
  }

  // 3. Looping Scientific Video Controls & Reduced-Motion Support (WCAG 2.2.2)
  var videoWrappers = document.querySelectorAll(".video-wrapper");
  var motionQuery = window.matchMedia
    ? window.matchMedia("(prefers-reduced-motion: reduce)")
    : null;

  function syncVideoButton(video, button) {
    var isPaused = video.paused;
    button.setAttribute("data-paused", isPaused ? "true" : "false");
    button.setAttribute("aria-label", isPaused ? "Play animation" : "Pause animation");
    var labelEl = button.querySelector(".video-toggle-label");
    if (labelEl) {
      labelEl.textContent = isPaused ? "Play" : "Pause";
    }
  }

  function pauseAllVideosForReducedMotion() {
    for (var i = 0; i < videoWrappers.length; i++) {
      var vid = videoWrappers[i].querySelector("video");
      var btn = videoWrappers[i].querySelector(".video-toggle");
      if (vid) {
        vid.removeAttribute("autoplay");
        vid.pause();
        if (btn) {
          syncVideoButton(vid, btn);
        }
      }
    }
  }

  for (var j = 0; j < videoWrappers.length; j++) {
    (function (wrapper) {
      var video = wrapper.querySelector("video");
      var toggleBtn = wrapper.querySelector(".video-toggle");
      if (!video || !toggleBtn) {
        return;
      }

      if (motionQuery && motionQuery.matches) {
        video.removeAttribute("autoplay");
        video.pause();
      }

      syncVideoButton(video, toggleBtn);

      video.addEventListener("play", function () {
        syncVideoButton(video, toggleBtn);
      });

      video.addEventListener("pause", function () {
        syncVideoButton(video, toggleBtn);
      });

      toggleBtn.addEventListener("click", function () {
        if (video.paused) {
          var playPromise = video.play();
          if (playPromise && typeof playPromise.catch === "function") {
            playPromise.catch(function () {
              syncVideoButton(video, toggleBtn);
            });
          }
        } else {
          video.pause();
        }
        syncVideoButton(video, toggleBtn);
      });
    })(videoWrappers[j]);
  }

  if (motionQuery) {
    var onMotionChange = function (event) {
      if (event.matches) {
        pauseAllVideosForReducedMotion();
      }
    };
    if (typeof motionQuery.addEventListener === "function") {
      motionQuery.addEventListener("change", onMotionChange);
    } else if (typeof motionQuery.addListener === "function") {
      motionQuery.addListener(onMotionChange);
    }
  }
})();
