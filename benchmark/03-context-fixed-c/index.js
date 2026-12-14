'use strict';

const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const evaluateCommonJs = ({ context, filename, dependencies = {} }) => {
  const source = fs.readFileSync(filename, 'utf8');
  const signature = '((require, module, __filename, __dirname) => {';
  const code = `${signature}\n${source}\n})`;
  const wrapper = context
    ? vm.runInContext(code, context, { filename })
    : vm.runInThisContext(code, { filename });
  const module = { exports: {} };

  const localRequire = (specifier) => {
    if (Object.hasOwn(dependencies, specifier)) {
      return dependencies[specifier];
    }
    throw new Error(`Unknown module: ${specifier}`);
  };

  const dirname = path.dirname(filename);
  wrapper(localRequire, module, filename, dirname);
  return module.exports;
};

const userlandContext = vm.createContext({ console });

const src = '({ Promise, Array, Object, Error })';
const intrinsics = vm.runInContext(src, userlandContext);

// Captured at context creation, before any userland code runs: later
// replacement of the userland statics cannot reach the boundary.
const UserlandError = intrinsics.Error;
const promiseResolve = intrinsics.Promise.resolve.bind(intrinsics.Promise);
const arrayFrom = intrinsics.Array.from.bind(intrinsics.Array);

const toUserlandError = (error) => {
  if (!(error instanceof Error)) return error;
  const { cause } = error;
  const adapted = cause === undefined
    ? new UserlandError(error.message)
    : new UserlandError(error.message, { cause: toUserlandError(cause) });
  for (const key of Object.keys(error)) adapted[key] = error[key];
  if (error.name !== 'Error') adapted.name = error.name;
  adapted.stack = error.stack;
  return adapted;
};

const rethrowAdapted = (error) => {
  throw toUserlandError(error);
};

// Adaptation of the last link only: internal chains stay on main-realm
// promises, the value that leaves is a userland-realm promise.
const toUserlandPromise = (promise) => (
  promiseResolve(promise.then(undefined, rethrowAdapted))
);

const boundary = {
  internal: null,
  userland: {
    Object: intrinsics.Object,
    promiseResolve,
    arrayFrom,
    toUserlandPromise,
  },
};

const internal = evaluateCommonJs({
  filename: path.join(__dirname, 'internal.js'),
  dependencies: { boundary },
});

const userland = evaluateCommonJs({
  context: userlandContext,
  filename: path.join(__dirname, 'userland.js'),
});

const benchmark = (iterations) => userland.benchmark(internal, iterations);
const loadUserland = (filename) => (
  evaluateCommonJs({ context: userlandContext, filename })
);

module.exports = { benchmark, internal, loadUserland };
