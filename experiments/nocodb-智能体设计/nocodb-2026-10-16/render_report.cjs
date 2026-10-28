const { chromium } = require('/Users/wanghong/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const path = require('path');
(async () => {
  const browser = await chromium.launch({headless:true, executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
  const page = await browser.newPage({viewport:{width:1440,height:1050}});
  await page.goto('file://' + path.join(__dirname,'NocoDB完整调研.html'));
  await page.evaluate(() => document.fonts.ready);
  console.log(await page.evaluate(() => ({headings:document.querySelectorAll('h2').length,sources:document.querySelectorAll('[id^=source-]').length,citations:document.querySelectorAll('a.cite').length,overflow:document.documentElement.scrollWidth>innerWidth,broken:[...document.querySelectorAll('a.cite')].filter(a => !document.querySelector(a.getAttribute('href'))).length})));
  await page.screenshot({path:path.join(__dirname,'report-preview.png'),fullPage:false});
  await page.pdf({path:path.join(__dirname,'NocoDB完整调研.pdf'),format:'A4',printBackground:true,displayHeaderFooter:true,headerTemplate:'<span></span>',footerTemplate:'<div style="font-size:8px;width:100%;text-align:center;color:#667b8a">NocoDB Research · 2026-10-16 &nbsp; | &nbsp; <span class="pageNumber"></span> / <span class="totalPages"></span></div>',preferCSSPageSize:true});
  await page.setViewportSize({width:390,height:844});
  console.log('Mobile overflow:',await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth));
  await browser.close();
})().catch(e=>{console.error(e);process.exit(1)});
