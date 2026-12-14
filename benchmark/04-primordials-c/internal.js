'use strict';

const {
  Object,
  Error,
  PromiseResolve,
  PromiseReject,
  PromisePrototypeThen,
  ArrayPrototypeReduce,
} = require('./boundary.js').internal;

const sumNumbers = (array) => {
  const map = (sum, number) => sum + number;
  const total = ArrayPrototypeReduce(array, map, 0);
  const result = new Object();
  result.total = total;
  return PromiseResolve(result);
};

const DEFAULT_TIMEOUT = 1000;

const getNumbers = () => PromiseResolve([1, 2, 3]);

const chain = (value) => {
  const step = PromisePrototypeThen(PromiseResolve(value), (a) => a + 1);
  return PromisePrototypeThen(step, (b) => b * 2);
};

const fail = () => {
  const cause = new Error('root cause');
  const error = new Error('internal failure', { cause });
  error.code = 'E_INTERNAL';
  return PromiseReject(error);
};

const readTimeout = (options) => (
  options.timeout === undefined ? DEFAULT_TIMEOUT : options.timeout
);

const readDefaultTimeout = () => readTimeout(new Object());

const inspect = () => ({
  array: 'custom5' in [1, 2, 3],
  promise: 'custom5' in PromiseResolve(0),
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
