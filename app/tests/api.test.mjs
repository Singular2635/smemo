import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { after, before, test } from 'node:test';
import { createApi, normalizeUrl } from '../src/lib/api.ts';

let server;
let baseUrl;
const calls = [];
before(async () => {
  server = createServer(async (request, response) => {
    let body = '';
    for await (const chunk of request) body += chunk;
    calls.push({ method: request.method, path: request.url, token: request.headers['x-api-token'], body });
    response.setHeader('Content-Type', 'application/json');
    if (request.headers['x-api-token'] !== 'local-test-token') {
      response.writeHead(401).end(JSON.stringify({ detail: 'Unauthorized' }));
    } else if (request.url === '/api/sessions') {
      response.end(JSON.stringify({ sessions: [{ id: 'meeting-1', title: 'Test' }] }));
    } else if (request.url === '/api/sessions/meeting-1/analyses') {
      response.writeHead(202).end(JSON.stringify({ id: 'analysis-1', status: 'running' }));
    } else {
      response.writeHead(404).end(JSON.stringify({ detail: 'Session nicht gefunden.' }));
    }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  baseUrl = `http://127.0.0.1:${server.address().port}`;
});
after(() => new Promise(resolve => server.close(resolve)));

test('the connection check calls an authenticated endpoint and sends the token as a header', async () => {
  const result = await createApi({ url: baseUrl, token: 'local-test-token' }).verify();
  assert.equal(result.sessions[0].id, 'meeting-1');
  const call = calls.at(-1);
  assert.equal(call.path, '/api/sessions');
  assert.equal(call.token, 'local-test-token');
  assert.equal(call.method, 'GET');
});

test('invalid credentials reject the connection', async () => {
  await assert.rejects(createApi({ url: baseUrl, token: 'wrong' }).verify(), /API-Token ist ungültig/);
});

test('native connection failures show a useful message without Java transport details', async t => {
  t.mock.method(globalThis, 'fetch', async () => {
    throw new Error('fetch failed: java.net.ConnectException: Failed to connect');
  });
  await assert.rejects(createApi({ url: baseUrl, token: 'local-test-token' }).verify(), {
    message: 'Server nicht erreichbar. Adresse und Netzwerkverbindung prüfen.',
  });
});

test('analysis creation uses the existing backend contract', async () => {
  await createApi({ url: baseUrl, token: 'local-test-token' }).analyze('meeting-1', 'summary');
  const call = calls.at(-1);
  assert.equal(call.method, 'POST');
  assert.equal(call.path, '/api/sessions/meeting-1/analyses');
  assert.deepEqual(JSON.parse(call.body), { template_key: 'summary' });
});

test('server errors remain visible and path segments are encoded', async () => {
  await assert.rejects(createApi({ url: baseUrl, token: 'local-test-token' }).detail('../wrong'), /Session nicht gefunden/);
  assert.equal(calls.at(-1).path, '/api/sessions/..%2Fwrong');
});

test('connection URLs reject credentials, paths, query tokens and unsupported schemes', () => {
  assert.equal(normalizeUrl('  http://127.0.0.1:8080/ '), 'http://127.0.0.1:8080');
  for (const url of ['file:///tmp/private', 'https://user:password@example.org', 'https://example.org/api', 'https://example.org?token=secret', 'invalid']) {
    assert.throws(() => normalizeUrl(url));
  }
});
