// Actual Edge browser smoke test via CDP; local-only server and temporary profile.
const fs=require('fs'),path=require('path'),http=require('http'),os=require('os'),{spawn}=require('child_process'),assert=require('assert');
const web=path.resolve(__dirname,'../web'); const edge=process.env.EDGE_PATH||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const profile=fs.mkdtempSync(path.join(os.tmpdir(),'atlas-b4-'));const port=9339;
const mime={'.html':'text/html','.js':'application/javascript','.css':'text/css','.json':'application/json','.geojson':'application/json','.png':'image/png'};
const server=http.createServer((req,res)=>{const p=path.resolve(web,'.'+new URL(req.url,'http://localhost').pathname);if(!p.startsWith(web+path.sep)||!fs.existsSync(p)||!fs.statSync(p).isFile()){res.writeHead(404);res.end();return;}res.setHeader('Content-Type',mime[path.extname(p)]||'application/octet-stream');fs.createReadStream(p).pipe(res)});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));let browser,ws;
async function main(){await new Promise(r=>server.listen(0,'127.0.0.1',r));let base=`http://127.0.0.1:${server.address().port}`;
 browser=spawn(edge,['--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check',`--user-data-dir=${profile}`,`--remote-debugging-port=${port}`,'about:blank'],{stdio:'ignore',windowsHide:true});
 let tabs;for(let i=0;i<60;i++){try{tabs=await(await fetch(`http://127.0.0.1:${port}/json/list`)).json();if(tabs.length)break}catch{}await sleep(250)}assert(tabs?.length,'Edge CDP unavailable');ws=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});let id=0,pending=new Map(),errors=[];ws.onmessage=e=>{let m=JSON.parse(e.data);if(m.id){let q=pending.get(m.id);pending.delete(m.id);m.error?q.reject(m.error):q.resolve(m.result)}else if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text)};
 const send=(method,params={})=>new Promise((resolve,reject)=>{pending.set(++id,{resolve,reject});ws.send(JSON.stringify({id,method,params}))});
 const ev=async expression=>(await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true})).result.value;
 const wait=async expression=>{for(let i=0;i<100;i++){if(await ev(expression))return;await sleep(200)}throw Error('Timed out: '+expression+'; errors '+JSON.stringify(errors)+'; real text '+await ev('document.querySelector("#real-text")?.innerText'))};
 await send('Runtime.enable');await send('Network.enable');await send('Network.setBlockedURLs',{urls:['https://*']});await send('Page.enable');
 await send('Page.navigate',{url:base+'/panel.html?city=barcelona_ciutat_vella&case=registry&budget=5&threshold=5#sicak'});await wait('!!document.querySelector("#reg-kpis .card")');
 assert((await ev('document.querySelector("#reg-kpis").innerText')).includes('1.976'));assert(await ev('!!document.querySelector("#reg-after .leaflet-container, #reg-after.leaflet-container, #reg-after svg")'));
 const select=(id,value)=>ev(`(()=>{const e=document.querySelector(${JSON.stringify(id)});e.value=${JSON.stringify(value)};e.dispatchEvent(new Event('change'));return true})()`);
 await select('#reg-weight','heat_weighted');assert((await ev('document.querySelector("#reg-kpis").innerText')).includes('1.952'));
 await select('#reg-threshold','15');await select('#reg-budget','1');assert((await ev('document.querySelector("#reg-kpis").innerText')).includes('83.836'));
 for(const layer of ['lst_c','ndvi','population','heat_weight','access']){await select('#reg-layer',layer);assert(await ev('!!document.querySelector("#reg-after svg, #reg-after canvas")'))}
 await select('#reg-basis','osm_proxy');assert((await ev('document.querySelector("#reg-kpis").innerText')).includes('83.376'));
 await send('Page.navigate',{url:base+'/sehirler.html'});await wait('Array.from(document.querySelectorAll("#real-cities button")).some(b=>b.textContent.includes("Barcelona"))');await ev('Array.from(document.querySelectorAll("#real-cities button")).find(b=>b.textContent.includes("Barcelona")).click()');await wait('document.querySelector("#real-text")?.innerText.includes("resmî merkeze")');assert((await ev('document.querySelector("#real-text").innerText')).includes('senaryo birimi'));
 assert.equal(errors.length,0,errors.join(';'));console.log('Edge browser: official, weight, budget, thresholds, 5 layers, proxy, real cities all passed; 0 JS exceptions.');
}
main().then(()=>{server.close();ws?.close();browser?.kill();}).catch(e=>{console.error(e);server.close();ws?.close();browser?.kill();process.exitCode=1;});
