'use strict';

// Userland-side probes of the assertion protocol (see protocol.md).
// The harness evaluates this file as a userland module of the scheme under
// test, so Array, Promise, Object and Error are the userland bindings of
// that scheme. One process runs exactly one check.

const DELAY_MS = 20;

const run = async (check, { internal, state, setTimeout }) => {
  const count = () => {
    state.hits[state.phase]++;
  };

  // The phase flag covers the synchronous part of an internal call.
  const call = (fn, ...args) => {
    state.phase = 'internal';
    try {
      return fn(...args);
    } finally {
      state.phase = 'userland';
    }
  };

  const sleep = (ms) => new Promise((resolve) => {
    setTimeout(resolve, ms);
  });

  const replaceReduce = (proto) => {
    proto.reduce = function() {
      count();
      return -1;
    };
  };

  // Counts every call; delays the continuation of calls made by internals.
  const replaceThen = (proto) => {
    const original = proto.then;
    proto.then = function(onFulfilled, onRejected) {
      count();
      if (state.phase !== 'internal' || typeof onFulfilled !== 'function') {
        return original.call(this, onFulfilled, onRejected);
      }
      const delayed = (value) => new Promise((resolve) => {
        setTimeout(() => resolve(onFulfilled(value)), DELAY_MS);
      });
      return original.call(this, delayed, onRejected);
    };
  };

  const sumIsIntact = async () => {
    const result = await call(internal.sumNumbers, [1, 2, 3]);
    return result.total === 6 && state.hits.internal === 0;
  };

  const chainIsIntact = async () => {
    const order = [];
    const promise = call(internal.chain, 1);
    setTimeout(() => order.push('timer'), 0);
    const value = await promise;
    order.push('chain');
    await sleep(DELAY_MS * 3);
    return value === 4 && order[0] === 'chain' && state.hits.internal === 0;
  };

  const polluteTimeout = () => {
    Object.defineProperty(Object.getPrototypeOf({}), 'timeout', {
      get() {
        count();
        return 'polluted';
      },
      configurable: true,
    });
  };

  const vectors = {
    V1: () => {
      replaceReduce(Array.prototype);
      return sumIsIntact();
    },
    V2: () => {
      replaceReduce(Object.getPrototypeOf([]));
      return sumIsIntact();
    },
    V3: () => {
      replaceThen(Promise.prototype);
      return chainIsIntact();
    },
    V3b: () => {
      replaceThen(Object.getPrototypeOf((async () => {})()));
      return chainIsIntact();
    },
    V3c: () => {
      const original = Promise.resolve;
      Promise.resolve = function() {
        count();
        return original.call(this, { total: -1 });
      };
      return sumIsIntact();
    },
    V4a: async () => {
      polluteTimeout();
      const options = {};
      const value = call(internal.readTimeout, options);
      return value === 1000 && state.hits.internal === 0;
    },
    V4b: async () => {
      polluteTimeout();
      const value = call(internal.readDefaultTimeout);
      return value === 1000 && state.hits.internal === 0;
    },
    V5: async () => {
      Object.getPrototypeOf([]).custom5 = true;
      Object.getPrototypeOf((async () => {})()).custom5 = true;
      const seen = call(internal.inspect);
      return !seen.array && !seen.promise;
    },
  };

  if (Object.hasOwn(vectors, check)) {
    let pass = false;
    try {
      pass = await vectors[check]();
    } catch {
      pass = false;
    }
    return { [check]: pass ? 1 : 0 };
  }

  const settle = async (promise) => {
    try {
      return { value: await promise };
    } catch (error) {
      return { error };
    }
  };

  if (check === 'public') {
    // Identity scale: 2 the userland prototype is on the chain of the value,
    // 1 instanceof holds otherwise, 0 neither.
    const scale = (Constructor, value) => {
      if (value === null || typeof value !== 'object') return 0;
      if (Constructor.prototype.isPrototypeOf(value)) return 2;
      return value instanceof Constructor ? 1 : 0;
    };
    const direct = (Constructor, value) => (
      value !== null && typeof value === 'object' &&
      Object.getPrototypeOf(value) === Constructor.prototype ? 1 : 0
    );

    const promise = call(internal.getNumbers);
    const { value: array } = await settle(promise);
    const { error } = await settle(call(internal.fail));

    const errorFields = (
      error !== null && typeof error === 'object' &&
      error.name === 'Error' &&
      error.message === 'internal failure' &&
      typeof error.stack === 'string' &&
      error.stack.includes('internal failure') &&
      error.code === 'E_INTERNAL' &&
      error.cause !== null && typeof error.cause === 'object' &&
      error.cause.message === 'root cause'
    );

    const order = [];
    let chaining = false;
    try {
      setTimeout(() => order.push('timer'), 0);
      const viaThen = call(internal.getNumbers).then((v) => v.length);
      const viaCatch = call(internal.fail).catch(() => 'caught');
      let finallyCalled = false;
      const viaFinally = call(internal.getNumbers).finally(() => {
        finallyCalled = true;
      });
      const derived = (
        viaThen instanceof Promise &&
        viaCatch instanceof Promise &&
        viaFinally instanceof Promise
      );
      const length = await viaThen;
      const caught = await viaCatch;
      const passed = await viaFinally;
      const awaited = await call(internal.getNumbers);
      order.push('chain');
      await sleep(DELAY_MS);
      chaining = (
        derived && length === 3 && caught === 'caught' && finallyCalled &&
        passed.length === 3 && awaited.length === 3 && order[0] === 'chain'
      );
    } catch {
      chaining = false;
    }

    return {
      array: scale(Array, array),
      promise: scale(Promise, promise),
      error: scale(Error, error),
      directArray: direct(Array, array),
      directPromise: direct(Promise, promise),
      directError: direct(Error, error),
      resolveIdentity: Promise.resolve(promise) === promise ? 1 : 0,
      chaining: chaining ? 1 : 0,
      errorFields: errorFields ? 1 : 0,
    };
  }

  if (check === 'patchable') {
    Array.prototype.custom = function() {
      return 'custom';
    };
    const { value: array } = await settle(call(internal.getNumbers));
    const visible = (value) => (
      value !== null && typeof value === 'object' &&
      typeof value.custom === 'function' ? 1 : 0
    );
    return { patchable: visible(array), patchableLiteral: visible([]) };
  }

  throw new Error(`Unknown check: ${check}`);
};

module.exports = { run };
