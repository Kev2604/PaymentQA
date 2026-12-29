const fs = require('node:fs');

const baseUrl = process.env.BASE_URL || 'http://127.0.0.1:5182';
const cases = [
  { id: 'TC-01', name: 'Health', method: 'GET', path: '/health', status: 200, assert: async (response, body) => {
    if (body.status !== 'ready') throw new Error('Unexpected health status');
    if (response.headers.get('x-content-type-options') !== 'nosniff') throw new Error('Missing X-Content-Type-Options');
  }},
  { id: 'TC-02', name: 'Create DOP payment', method: 'POST', path: '/payments', body: { amount: 150.25, currency: 'DOP' }, status: 201, assert: async (response, body) => {
    if (body.amount !== 150.25 || body.currency !== 'DOP') throw new Error('Unexpected created payment');
    if (!/^[a-f0-9-]{36}$/i.test(body.id)) throw new Error('Invalid payment ID');
  }},
  { id: 'TC-03', name: 'Read created payment', method: 'GET', path: null, status: 200, assert: async (response, body) => {
    if (body.amount !== 150.25 || body.currency !== 'DOP') throw new Error('Unexpected payment lookup');
  }},
  { id: 'TC-04', name: 'Negative amount', method: 'POST', path: '/payments', body: { amount: -1, currency: 'DOP' }, status: 422, code: 'INVALID_AMOUNT' },
  { id: 'TC-05', name: 'Zero amount', method: 'POST', path: '/payments', body: { amount: 0, currency: 'USD' }, status: 422, code: 'INVALID_AMOUNT' },
  { id: 'TC-06', name: 'Unsupported currency', method: 'POST', path: '/payments', body: { amount: 10, currency: 'EUR' }, status: 422, code: 'INVALID_CURRENCY' },
  { id: 'TC-07', name: 'Sub-cent amount', method: 'POST', path: '/payments', body: { amount: 0.001, currency: 'USD' }, status: 422, code: 'INVALID_AMOUNT_PRECISION' },
  { id: 'TC-08', name: 'Amount above limit', method: 'POST', path: '/payments', body: { amount: 1000001, currency: 'DOP' }, status: 422, code: 'INVALID_AMOUNT' },
  { id: 'TC-09', name: 'Lowercase currency', method: 'POST', path: '/payments', body: { amount: 10, currency: 'usd' }, status: 422, code: 'INVALID_CURRENCY' },
  { id: 'TC-10', name: 'Unknown payment', method: 'GET', path: '/payments/00000000-0000-0000-0000-000000000000', status: 404, code: 'NOT_FOUND' },
  { id: 'TC-11', name: 'One US cent', method: 'POST', path: '/payments', body: { amount: 0.01, currency: 'USD' }, status: 201, assert: async (response, body) => {
    if (body.amount !== 0.01 || body.currency !== 'USD') throw new Error('Unexpected one-cent payment');
  }}
];

let paymentId = null;
const results = [];

async function execute(testCase) {
  let path = testCase.path;
  if (testCase.id === 'TC-03') path = `/payments/${paymentId}`;

  const options = { method: testCase.method, headers: {}, signal: AbortSignal.timeout(3000) };
  if (testCase.id !== 'TC-01') options.headers['X-API-Key'] = 'ci-api-key';
  if (testCase.method === 'POST') options.headers['Idempotency-Key'] = `${testCase.id}-${Date.now()}`;
  if (testCase.body) {
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(testCase.body);
  }

  const response = await fetch(`${baseUrl}${path}`, options);
  const body = await response.json();

  if (response.status !== testCase.status) throw new Error(`Expected HTTP ${testCase.status}, received ${response.status}`);
  if (testCase.code && body.code !== testCase.code) throw new Error(`Expected code ${testCase.code}, received ${body.code}`);
  if (testCase.id === 'TC-02' || testCase.id === 'TC-11') paymentId = body.id;
  if (testCase.assert) await testCase.assert(response, body);
  return body;
}

async function run() {
  fs.mkdirSync('reports', { recursive: true });
  for (const testCase of cases) {
    const started = Date.now();
    try {
      await execute(testCase);
      results.push({ id: testCase.id, name: testCase.name, status: 'passed', durationMs: Date.now() - started });
      console.log(`PASS ${testCase.id} ${testCase.name}`);
    } catch (error) {
      results.push({ id: testCase.id, name: testCase.name, status: 'failed', durationMs: Date.now() - started, error: error.message });
      console.error(`FAIL ${testCase.id} ${testCase.name}: ${error.message}`);
    }
  }

  const failed = results.filter(result => result.status === 'failed').length;
  fs.writeFileSync('reports/results.json', JSON.stringify({
    suite: 'Payment API regression',
    executedAt: new Date().toISOString(),
    baseUrl,
    summary: { executed: results.length, passed: results.length - failed, failed },
    results
  }, null, 2));

  const escapeXml = value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
  const tests = results.map(result => {
    const failure = result.error ? `<failure message="${escapeXml(result.error)}">${escapeXml(result.error)}</failure>` : '';
    return `<testcase classname="PaymentQA" name="${escapeXml(result.id + ' ' + result.name)}" time="${(result.durationMs / 1000).toFixed(3)}">${failure}</testcase>`;
  }).join('');
  fs.writeFileSync('reports/results.xml', `<?xml version="1.0" encoding="UTF-8"?><testsuite name="Payment API regression" tests="${results.length}" failures="${failed}" errors="0">${tests}</testsuite>`);

  if (failed > 0) process.exitCode = 1;
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
