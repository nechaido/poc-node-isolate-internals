'use strict';

const boundary = require('../05-extends/boundary.js');

const { Array } = boundary.internal;
const { Promise } = boundary.userland;

// 05-extends returning a native promise instead of a subclass instance.
const sumNumbers = (array) => {
  const map = (sum, number) => sum + number;
  const total = Array.prototype.reduce.call(array, map, 0);
  return Promise.resolve({ total });
};

module.exports = { sumNumbers };
