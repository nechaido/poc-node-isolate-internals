'use strict';

const { received } = require('./boundary.js');

const internal = require('./internal.js');
const userland = require('./userland.js');

const benchmark = (iterations) => userland.benchmark(internal, iterations);
const loadUserland = (filename) => require(filename);
const bindingSet = () => ({
  internal: received['internal.js'],
  userland: received['userland.js'],
});

module.exports = { benchmark, internal, loadUserland, bindingSet };
