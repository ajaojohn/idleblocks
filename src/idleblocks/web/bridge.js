/* Idleblocks bridge: pause/play from the daemon, endless start. */
'use strict';

window.__idleblocks = {
  agentPaused: false,
  userPaused: false,
  play: function () {
    this.agentPaused = false;
    if (!this.userPaused && typeof unpause === 'function' && paused) {
      unpause();
    }
  },
  pause: function () {
    this.agentPaused = true;
    if (!paused) {
      paused = true;
      startPauseTime = Date.now();
    }
  },
  startEndless: function () {
    this._loadSettings();
    if (typeof menu === 'function') {
      menu();
    }
    if (typeof init === 'function') {
      init(4);
    }
  },
  _loadSettings: function () {
    var api = window.pywebview && window.pywebview.api;
    if (!api || !api.load_settings) {
      return;
    }
    var raw = api.load_settings();
    if (raw && typeof raw.then === 'function') {
      raw.then(this._applySaved.bind(this));
      return;
    }
    this._applySaved(raw);
  },
  _applySaved: function (raw) {
    if (!raw) {
      return;
    }
    var saved = JSON.parse(raw);
    var src = saved.settings || saved;
    Object.keys(src).forEach(function (key) {
      if (Object.prototype.hasOwnProperty.call(settings, key)) {
        settings[key] = src[key];
      }
    });
    if (saved.binds) {
      Object.keys(saved.binds).forEach(function (key) {
        if (Object.prototype.hasOwnProperty.call(binds, key)) {
          binds[key] = saved.binds[key];
        }
      });
    }
    // ARR 0 is tetr.js wall-snap; idleblocks walks instead.
    if (settings.ARR === 0) {
      settings.ARR = 1;
    }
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
    window.pywebview.api.save_settings(JSON.stringify({settings: settings, binds: binds}));
  }
});
