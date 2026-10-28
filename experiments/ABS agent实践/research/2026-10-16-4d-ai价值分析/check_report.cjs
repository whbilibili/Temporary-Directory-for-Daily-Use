const fs=require('fs');
const path=require('path');
const {pathToFileURL}=require('url');
const runtime=process.env.CODEX_REPORT_NODE_MODULES||'/Users/wanghong/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules';
const {chromium}=require(path.join(runtime,'playwright'));
(async()=>{
const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
try{
 const page=await browser.newPage({viewport:{width:1440,height:1100},acceptDownloads:true});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(pathToFileURL(path.join(__dirname,'4D-AI价值分析报告.html')).href);await page.evaluate(()=>document.fonts.ready);
 const facts=await page.evaluate(()=>({sections:document.querySelectorAll('section').length,inputs:document.querySelectorAll('input[type=number]').length,initialFilled:[...document.querySelectorAll('input')].filter(i=>i.value).length,initialPoints:document.querySelectorAll('.point').length,unresolvedLinks:[...document.querySelectorAll('a[href^="#"]')].filter(a=>!document.getElementById(a.hash.slice(1))).length,desktopOverflow:document.documentElement.scrollWidth>innerWidth,officialAgentMentions:document.body.innerText.includes('原生 NocoAI'),codex:document.body.innerText.includes('企业自行开发基于 Codex'),baseline:document.body.innerText.includes('1064')}));
 await page.screenshot({path:path.join(__dirname,'report-preview.png')});
 await page.locator('#section-6 .architecture').screenshot({path:path.join(__dirname,'architecture-preview.png')});
 await page.locator('#section-4 .flow-panel').screenshot({path:path.join(__dirname,'friction-preview.png')});
 await page.locator('#section-5 .plotwrap').screenshot({path:path.join(__dirname,'assets-preview.png')});
 await page.locator('#section-7 .plotwrap').screenshot({path:path.join(__dirname,'priority-preview.png')});
 async function setRow(kind,key,values){const row=page.locator('.scorebox[data-kind="'+kind+'"] tr[data-key="'+key+'"]');for(let i=0;i<values.length;i++)await row.locator('input[type=number]').nth(i).fill(String(values[i]));return await row.locator('output').innerText()}
 const calc={friction:await setRow('friction','F1',[4,3,2]),asset:await setRow('assets','A1',[4,1,5,4]),negativeAsset:await setRow('assets','A2',[4,5,1,4]),priority:await setRow('priority','S1',[8,3])};
 if(!calc.friction.startsWith('3.3 / 中')||!calc.asset.includes('指数 16.0')||!calc.negativeAsset.includes('指数 -16.0')||!calc.priority.includes('快速收益'))throw new Error('Formula check failed '+JSON.stringify(calc));
 const downloadPromise=page.waitForEvent('download');await page.locator('#export-button').click();const dl=await downloadPromise;const snapshot=path.join('/private/tmp','4d-report-validation-snapshot.html');await dl.saveAs(snapshot);await page.goto(pathToFileURL(snapshot).href);const persisted=await page.locator('.scorebox[data-kind="priority"] tr[data-key="S1"] output').innerText();if(!persisted.includes('快速收益'))throw new Error('Export did not preserve scores');
 await page.goto(pathToFileURL(path.join(__dirname,'4D-AI价值分析报告.html')).href);await page.setViewportSize({width:390,height:844});const mobileOverflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth);await page.screenshot({path:path.join(__dirname,'mobile-preview.png')});
 await page.emulateMedia({media:'print'});const printStyles=await page.evaluate(()=>({toolbarHidden:getComputedStyle(document.querySelector('.toolbar')).display==='none',scoreHidden:getComputedStyle(document.querySelector('.scorebox')).display==='none',coverPageBreak:getComputedStyle(document.querySelector('.cover')).breakBefore}));
 const result={facts,calc,snapshotPreservesInputs:true,mobileOverflow,printStyles,errors};fs.writeFileSync(path.join(__dirname,'validation.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result,null,2));
 if(errors.length||facts.initialFilled||facts.initialPoints||facts.desktopOverflow||mobileOverflow||facts.unresolvedLinks)throw new Error('Report validation failed');
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
