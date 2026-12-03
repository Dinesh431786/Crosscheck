Object.defineProperty(Object.prototype, "squish", { configurable: true, writable: true,
  value: function () { return this.overwrite((s) => s.trim().replace(/\s+/g, " ")); } });
