// DeepFakeShield Node.js example (Node 22+). No npm packages required.
const { stat, readFile } = require('node:fs/promises');
const { extname } = require('node:path');
const { randomUUID } = require('node:crypto');
const { setTimeout: sleep } = require('node:timers/promises');

const model = 'liveness';
const base = 'https://api.deepfakeshield.online/v1/';
const video = model === 'video';
const types = video
  ? { '.mp4': 'video/mp4', '.mov': 'video/quicktime' }
  : { '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp' };

async function request(route, body) {
  const headers = { Authorization: 'Bearer ' + process.env.DEEPFAKESHIELD_API_KEY.trim() };
  if (body) {
    headers['Idempotency-Key'] = randomUUID();
    console.log('Request ID:', headers['Idempotency-Key']);
  }
  const res = await fetch(base + route, {
    method: body ? 'POST' : 'GET', headers, body,
    redirect: 'error', signal: AbortSignal.timeout(120000)
  });
  if (!res.ok) {
    const delay = res.headers.get('retry-after');
    throw new Error('HTTP ' + res.status + (delay ? ' Retry-After: ' + delay : '') + ' (see README)');
  }
  return res.json();
}

async function main() {
  const args = process.argv.slice(2);
  const resume = args[0] === '--job';
  if (args.length !== (resume ? 2 : 1) || args[0] === '--help') {
    console.log('Usage: node check.js FILE | node check.js --job JOB_ID');
    if (args[0] !== '--help') process.exitCode = 1;
    return;
  }
  const key = process.env.DEEPFAKESHIELD_API_KEY?.trim();
  if (!key || key === 'YOUR_API_KEY') throw new Error('Set DEEPFAKESHIELD_API_KEY first.');
  let id = args[1];
  if (!resume) {
    const file = args[0];
    const ext = extname(file).toLowerCase();
    if (!types[ext]) throw new Error('Supported files: ' + Object.keys(types).join(', '));
    const info = await stat(file);
    const limit = video ? 50 : 20;
    if (!info.isFile() || !info.size || info.size > limit * 1024 ** 2) {
      throw new Error('Choose a nonempty file up to ' + limit + ' MiB.');
    }
    const form = new FormData();
    form.append('media', new Blob([await readFile(file)], { type: types[ext] }), 'sample' + ext);
    id = (await request(model + '/check', form)).job_id;
  }
  if (!id) throw new Error('Missing job ID. Check your dashboard before retrying.');
  console.log('Resume with: node check.js --job', id);
  for (let i = 0; i < 60; i++) {
    await sleep(Math.min(2000 + i * 1000, 5000));
    const job = await request('jobs/' + encodeURIComponent(id));
    if (['pending', 'processing'].includes(job.status)) continue;
    console.log(JSON.stringify(job, null, 2));
    if (job.status !== 'completed') process.exitCode = 1;
    return;
  }
  throw new Error('Polling stopped. Resume with the job ID above.');
}

main().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
