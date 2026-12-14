'use strict';

const { Promise, Array } = require('./boundary.js').internal;

const sumNumbers = (array) => {
  const map = (sum, number) => sum + number;
  const total = Array.prototype.reduce.call(array, map, 0);
  return Promise.resolve({ total });
};

const DEFAULT_TIMEOUT = 1000;

const getNumbers = () => Promise.resolve([1, 2, 3]);

const chain = (value) => (
  Promise.resolve(value)
    .then((a) => a + 1)
    .then((b) => b * 2)
);

const fail = () => {
  const cause = new Error('root cause');
  const error = new Error('internal failure', { cause });
  error.code = 'E_INTERNAL';
  return Promise.reject(error);
};

const readTimeout = (options) => (
  options.timeout === undefined ? DEFAULT_TIMEOUT : options.timeout
);

const readDefaultTimeout = () => readTimeout({});

const inspect = () => ({
  array: 'custom5' in [1, 2, 3],
  promise: 'custom5' in Promise.resolve(0),
});

module.exports = {
  sumNumbers,
  getNumbers,
  chain,
  fail,
  readTimeout,
  readDefaultTimeout,
  inspect,
};
