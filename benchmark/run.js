'use strict';

// Registered runs of the revision (see protocol.md).
//
//   node benchmark/run.js pilot           assertions for the control and 04-c
//   node benchmark/run.js run [N] [dir]   N independent runs -> dir/runNN.json
//
// Every timing and every check runs in its own process.

const childProcess = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const ITERATIONS = 1000;
const SAMPLES = 1000;
const WARMUP = 100;
const DEFAULT_RUNS = 10;
const PAUSE_MS = 10000;
const TIMING_TIMEOUT_MS = 120000;
const CHECK_TIMEOUT_MS = 15000;

// Ten numbers 1..10 summed ITERATIONS times.
const CHECKSUM = 55 * ITERATIONS;

const CONTROL = '01-baseline';

const REGISTERED = [
  '01-baseline',
  '07-prototype',
  '02-context',
  '03-context-fixed-c',
  '04-primordials-c',
  '05-extends',
  '06-forward',
  '08-module-c',
  '09-proto-c',
];

// Timing only; never part of selection or of the comparison family.
const HISTORICAL = ['03-context-fixed', '04-primordials', '09-proto'];
const ABLATIONS = [
  '08-module-copy',
  '08-module-c-ng',
  '08-module-copy-ng',
  '05-extends-np',
  '02-context-up',
];

const VECTORS = ['V1', 'V2', 'V3', 'V3b', 'V3c', 'V4a', 'V4b', 'V5'];
const CHECKS = [...VECTORS, 'public', 'patchable'];

const toMilliseconds = (start, end) => Number(end - start) / 1e6;

const timingWorker = async (name) => {
  const loadStart = process.hrtime.bigint();
  const solution = require(path.join(__dirname, name));
  const loadMs = toMilliseconds(loadStart, process.hrtime.bigint());

  for (let index = 0; index < WARMUP; index++) {
    await solution.benchmark(ITERATIONS);
  }

  const sampleTimesMs = [];
  let checksum = 0;
  for (let index = 0; index < SAMPLES; index++) {
    const start = process.hrtime.bigint();
    checksum = await solution.benchmark(ITERATIONS);
    const end = process.hrtime.bigint();
    sampleTimesMs.push(toMilliseconds(start, end));
    if (checksum !== CHECKSUM) {
      throw new Error(`checksum ${checksum} in sample ${index}`);
    }
  }

  const result = { clean: { sampleTimesMs }, loadMs, checksum };
  if (solution.bindingSet) result.bindingSet = solution.bindingSet();
  return result;
};

const checkWorker = async (name, check) => {
  const solution = require(path.join(__dirname, name));
  const probes = solution.loadUserland(path.join(__dirname, 'probes.js'));
  const state = { phase: 'userland', hits: { internal: 0, userland: 0 } };
  const { internal } = solution;
  const values = await probes.run(check, { internal, state, setTimeout });
  return { values, hits: state.hits };
};

const runWorker = (args, timeoutMs) => new Promise((resolve, reject) => {
  const forkOptions = { stdio: ['inherit', 'pipe', 'pipe', 'ipc'] };
  const child = childProcess.fork(__filename, args, forkOptions);
  let stderr = '';
  let settled = false;

  const settle = (fn, value) => {
    if (settled) return;
    settled = true;
    clearTimeout(timer);
    fn(value);
  };

  const timer = setTimeout(() => {
    child.kill('SIGKILL');
    settle(reject, new Error(`timeout after ${timeoutMs} ms`));
  }, timeoutMs);

  child.stderr.on('data', (chunk) => {
    stderr += chunk.toString();
  });
  let message = null;
  child.on('message', (received) => {
    message = received;
  });
  child.on('error', (error) => settle(reject, error));
  child.on('exit', (code, signal) => {
    if (code === 0 && message && message.ok) {
      settle(resolve, message.result);
      return;
    }
    const error = message && message.error;
    const reason = `exit code=${code} signal=${signal} ${stderr.trim()}`;
    settle(reject, new Error(error || reason));
  });
});

const collectAssertions = async (name) => {
  const assertions = { hits: {} };
  const crashed = [];
  for (const check of CHECKS) {
    try {
      const args = ['--check', name, check];
      const { values, hits } = await runWorker(args, CHECK_TIMEOUT_MS);
      Object.assign(assertions, values);
      if (VECTORS.includes(check)) assertions.hits[check] = hits;
    } catch (error) {
      // A check whose process crashed or timed out stays missing
      // (= not satisfied); it is never recorded as an observed failure.
      console.error(`${name} ${check}: ${error.message}`);
      crashed.push(check);
    }
  }
  if (crashed.length > 0) assertions.crashed = crashed;
  return assertions;
};

// Every vector must have completed and observed the failure.
const controlFails = (assertions) => (
  !assertions.crashed && VECTORS.every((vector) => assertions[vector] === 0)
);

const shell = (command, args) => {
  try {
    const options = { cwd: __dirname, encoding: 'utf8' };
    return childProcess.execFileSync(command, args, options).trim();
  } catch {
    return 'unknown';
  }
};

const getRevision = () => {
  const head = shell('git', ['rev-parse', 'HEAD']);
  const status = shell('git', ['status', '--porcelain', '-uno']);
  return status === '' ? head : `${head}-dirty`;
};

const getPower = () => {
  if (process.platform !== 'darwin') return 'unknown';
  return shell('pmset', ['-g', 'batt']).split('\n')[0];
};

const shuffle = (items) => {
  const result = [...items];
  for (let index = result.length - 1; index > 0; index--) {
    const other = Math.floor(Math.random() * (index + 1));
    [result[index], result[other]] = [result[other], result[index]];
  }
  return result;
};

const sleep = (ms) => new Promise((resolve) => {
  setTimeout(resolve, ms);
});

const singleRun = async (runIndex, expected) => {
  const order = shuffle([...REGISTERED, ...HISTORICAL, ...ABLATIONS]);
  const config = {
    run: runIndex,
    iterations: ITERATIONS,
    samples: SAMPLES,
    warmup: WARMUP,
    node: process.version,
    v8: process.versions.v8,
    os: `${os.type()} ${os.release()} ${os.arch()}`,
    cpu: os.cpus()[0].model,
    cores: os.cpus().length,
    power: getPower(),
    loadavg: os.loadavg(),
    command: process.argv.join(' '),
    timestamp: new Date().toISOString(),
    revision: getRevision(),
    order,
  };

  const benchmarks = {};
  for (const name of order) {
    try {
      benchmarks[name] = await runWorker(['--timing', name], TIMING_TIMEOUT_MS);
    } catch (error) {
      benchmarks[name] = { error: error.message };
    }
  }

  const problems = [];
  for (const name of REGISTERED) {
    if (benchmarks[name].error) continue;
    const assertions = await collectAssertions(name);
    benchmarks[name].assertions = assertions;
    // The assertion record must be identical in every run.
    const record = JSON.stringify(assertions);
    if (!expected.has(name)) expected.set(name, record);
    else if (expected.get(name) !== record) {
      problems.push(`${name}: assertions differ from run 1`);
    }
  }

  const checksums = new Set();
  for (const name of order) {
    const { error, checksum } = benchmarks[name];
    if (error) problems.push(`${name}: ${error}`);
    else checksums.add(checksum);
  }
  if (checksums.size > 1) problems.push('checksum mismatch across schemes');
  for (const name of REGISTERED) {
    const { assertions } = benchmarks[name];
    if (assertions && assertions.crashed) {
      problems.push(`${name}: checks did not complete: ${assertions.crashed}`);
    }
  }
  const control = benchmarks[CONTROL].assertions;
  if (!control || !controlFails(control)) {
    problems.push('the control passed a vector');
  }
  if (config.revision.endsWith('-dirty')) {
    problems.push('tracked files differ from the recorded revision');
  }

  return { config, benchmarks, problems };
};

const pilot = async () => {
  const control = await collectAssertions(CONTROL);
  const completed = await collectAssertions('04-primordials-c');
  console.log(CONTROL, JSON.stringify(control));
  console.log('04-primordials-c', JSON.stringify(completed));
  if (!controlFails(control)) {
    throw new Error('Pilot failed: the control passed a vector');
  }
  console.log('Pilot passed: the control fails every vector');
};

const main = async () => {
  const [mode, ...args] = process.argv.slice(2);

  if (mode === '--timing' || mode === '--check') {
    const worker = mode === '--timing' ? timingWorker : checkWorker;
    try {
      const result = await worker(...args);
      process.send({ ok: true, result });
    } catch (error) {
      process.send({ ok: false, error: String(error.stack || error) });
    }
    // Checks may leave timers pending.
    process.disconnect();
    return;
  }

  if (mode === 'pilot') {
    await pilot();
    return;
  }

  if (mode === 'run') {
    const runs = Number(args[0] || DEFAULT_RUNS);
    const directory = path.join(__dirname, args[1] || 'runs');
    fs.mkdirSync(directory, { recursive: true });
    // A campaign never overwrites or extends an earlier one.
    if (fs.readdirSync(directory).length > 0) {
      throw new Error(`${directory} is not empty: use a new directory`);
    }
    const expected = new Map();
    for (let index = 1; index <= runs; index++) {
      if (index > 1) await sleep(PAUSE_MS);
      const run = await singleRun(index, expected);
      const { config, benchmarks, problems } = run;
      const valid = problems.length === 0;
      const number = String(index).padStart(2, '0');
      const file = valid ? `run${number}.json` : `run${number}.invalid.json`;
      const payload = JSON.stringify({ config, benchmarks, problems });
      fs.writeFileSync(path.join(directory, file), payload, { flag: 'wx' });
      console.log(`${file}: ${problems.join('; ') || 'ok'}`);
      // An invalid run ends the campaign; the whole campaign is repeated.
      if (!valid) throw new Error('Campaign aborted: invalid run');
    }
    return;
  }

  throw new Error('Usage: run.js pilot | run [N] [directory]');
};

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
