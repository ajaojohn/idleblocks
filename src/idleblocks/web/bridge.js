/* Idleblocks bridge: pause/play from the daemon, endless start. */
'use strict';

window.__idleblocks = {
  agentPaused: false,
  play: function () {
    this.agentPaused = false;
    if (typeof unpause === 'function' && paused) {
      unpause();
    }
  },
  pause: function () {
    this.agentPaused = true;
    if (typeof pause === 'function' && !paused) {
      pause();
    }
  },
  startEndless: function () {
    if (typeof init === 'function') {
      init(4);
    }
    this._loadSettings();
  },
  _loadSettings: function () {
    var api = window.pywebview && window.pywebview.api;
    if (!api || !api.load_settings) {
      return;
    }
    Promise.resolve(api.load_settings()).then(function (raw) {
      if (!raw) {
        return;
      }
      var saved = JSON.parse(raw);
      Object.keys(saved).forEach(function (key) {
        if (Object.prototype.hasOwnProperty.call(settings, key)) {
          settings[key] = saved[key];
        }
      });
    });
  },
};

window.addEventListener('blur', function () {
  if (window.pywebview && window.pywebview.api && window.pywebview.api.on_blur) {
    window.pywebview.api.on_blur();
  }
});

window.addEventListener('focus', function () {
  if (window.pywebview && window.pywebview.api && window.pywebview.api.on_focus) {
    window.pywebview.api.on_focus();
  }
});

window.addEventListener('beforeunload', function () {
  if (window.pywebview && window.pywebview.api && window.pywebview.api.save_settings) {
    window.pywebview.api.save_settings(JSON.stringify(settings));
  }
});
