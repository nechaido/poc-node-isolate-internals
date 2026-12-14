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

const boundary = {
  userland: vm.runInContext('({ Promise })', userlandContext),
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
