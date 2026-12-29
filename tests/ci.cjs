const { spawn, spawnSync } = require('node:child_process');
const fs = require('node:fs');
fs.mkdirSync('reports', { recursive: true });
fs.rmSync('reports/results.xml',{force:true});
fs.rmSync('reports/results.json',{force:true});
fs.rmSync('payments-ci.db',{force:true});
const loopbackUrl = 'http://127.0.0.1:5182';
const apiEnvironment = {
  ...process.env,
  ASPNETCORE_ENVIRONMENT: 'Development',
  PAYMENT_API_KEY: 'ci-api-key',
  PAYMENT_DB_PATH: 'payments-ci.db'
};
const api = spawn('dotnet',['bin/Release/net10.0/PaymentQA.dll','--urls',`${loopbackUrl}`],{
  stdio:'inherit',
  env: apiEnvironment
});
async function run(){
  try {
    for(let attempt=0;attempt<60;attempt++){
      await new Promise(resolve=>setTimeout(resolve,500));
      if(api.exitCode!==null) throw Error('API exited before readiness');
      const response=await fetch(`${loopbackUrl}/health`,{signal:AbortSignal.timeout(1000)}).catch(()=>null);
      if(response?.ok){
        const testResult = spawnSync(process.execPath,['tests/run.cjs'],{stdio:'inherit'});
        if(testResult.error) throw testResult.error;
        if((testResult.status??1)!==0){
          process.exitCode=testResult.status??1;
          return;
        }
        const loadResult=spawnSync(process.execPath,['tests/load.cjs'],{stdio:'inherit'});
        if(loadResult.error) throw loadResult.error;
        process.exitCode=loadResult.status??1;
        return;
      }
    }
    throw Error('API readiness timeout');
  } finally {
    api.kill();
  }
}
run().catch(error=>{console.error(error);process.exitCode=1});
