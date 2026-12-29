const baseUrl = process.env.BASE_URL || 'http://127.0.0.1:5182';
const requestCount = Number(process.env.LOAD_REQUESTS || 100);
const concurrency = Number(process.env.LOAD_CONCURRENCY || 20);

async function runWorker(workerId) {
  for (let index = 0; index < requestCount; index += concurrency) {
    const batch = Array.from(
      { length: Math.min(concurrency, requestCount - index) },
      async (_, offset) => {
        const response = await fetch(`${baseUrl}/health`, {
          signal: AbortSignal.timeout(3000),
          headers: { 'X-Correlation-ID': `load-${workerId}-${index + offset}` }
        });
        if (!response.ok) throw new Error(`Health returned ${response.status}`);
      }
    );
    await Promise.all(batch);
  }
}

async function main() {
  const started = Date.now();
  await Promise.all(Array.from({ length: 1 }, (_, index) => runWorker(index)));
  console.log(`PASS load health requests=${requestCount} durationMs=${Date.now() - started}`);
}

main().catch(error => {
  console.error(`FAIL load test: ${error.message}`);
  process.exitCode = 1;
});
