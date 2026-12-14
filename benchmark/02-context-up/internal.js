'use strict';

const { userland } = require('boundary');

// 02-context returning a promise of the userland realm.
const sumNumbers = (array) => {
  const total = array.reduce((sum, number) => sum + number, 0);
  return userland.Promise.resolve({ total });
};

module.exports = { sumNumbers };
