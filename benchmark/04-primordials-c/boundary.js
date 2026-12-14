'use strict';

const ObjectConstructor = Object;
const PromiseConstructor = Promise;
const ErrorConstructor = Error;

const { resolve: PromiseResolve, reject: PromiseReject } = Promise;
const { then: PromisePrototypeThen } = Promise.prototype;
const { reduce: ArrayPrototypeReduce } = Array.prototype;

module.exports = {
  internal: {
    Object: ObjectConstructor,
    Error: ErrorConstructor,
    PromiseResolve: (value) => PromiseResolve.call(PromiseConstructor, value),
    PromiseReject: (reason) => PromiseReject.call(PromiseConstructor, reason),
    PromisePrototypeThen: (promise, onFulfilled, onRejected) => (
      PromisePrototypeThen.call(promise, onFulfilled, onRejected)
    ),
    ArrayPrototypeReduce: (array, callback, initialValue) => (
      ArrayPrototypeReduce.call(array, callback, initialValue)
    ),
  },
};
