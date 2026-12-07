const paths={
  logo:'M12 2.8 21 7.6v8.8l-9 4.8-9-4.8V7.6L12 2.8Z M3.2 7.8 12 12.5l8.8-4.7 M12 12.5v8.5 M7.5 5.2l9 4.8',
  plus:'M12 5v14M5 12h14',chevron:'m9 18 6-6-6-6',down:'m6 9 6 6 6-6',double:'m8 10 4-4 4 4m-8 4 4 4 4-4',more:'M5 12h.01M12 12h.01M19 12h.01',
  chat:'M20.5 11.5a7.5 7.5 0 0 1-7.5 7.5H4l1.5-3.2A7.5 7.5 0 1 1 20.5 11.5Z',history:'M3 12a9 9 0 1 1 2.6 6.4M3 5v7h7m2-5v5l3 2',
  app:'M4 4h6v6H4zm10 0h6v6h-6zM4 14h6v6H4zm10 0h6v6h-6z',panel:'M4 4h16v16H4zm10 0v16',expand:'M8 4H4v4m12-4h4v4m-4 12h4v-4M4 16v4h4',close:'m6 6 12 12M18 6 6 18',
  spark:'M12 2.5 14.5 9.5 21.5 12 14.5 14.5 12 21.5 9.5 14.5 2.5 12 9.5 9.5 12 2.5Z M19 3v4m-2-2h4',
  settings:'M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7ZM10 3h4l.6 2.1 1.9.9 2-.7 2 3.5-1.5 1.6v2.3l1.5 1.6-2 3.5-2-.7-1.9.9L14 21h-4l-.6-2.1-1.9-.9-2 .7-2-3.5L5 13.6v-2.3L3.5 9.7l2-3.5 2 .7 1.9-.9L10 3Z',
  plug:'m9 3v4m6-4v4m-8 0h10v4a5 5 0 0 1-10 0zm5 9v5',arrow:'M12 19V5M6 11l6-6 6 6',arrowRight:'M4 12h15m-6-6 6 6-6 6',external:'M13 5h6v6m0-6-9 9m7 0v5H5V7h5',
  users:'M16 20v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2m19 0v-2a4 4 0 0 0-3-3.9M13.5 7.5a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0Zm3-3.4a3.5 3.5 0 0 1 0 6.8',
  layers:'m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5m-18 4 9 5 9-5',briefcase:'M8 7V4h8v3m-13 0h18v13H3zm0 5a24 24 0 0 0 18 0m-9 0v3',
  boxes:'m12 3 5 2.5v5L12 13l-5-2.5v-5zm-5 7.5L2 13v5l5 2.5 5-2.5v-5m5-2.5 5 2.5v5l-5 2.5-5-2.5m0-10.5v5m-5-7.5L12 8l5-2.5',
  tasks:'M9 5h11M9 12h11M9 19h11M3 5l1 1 2-2m-3 8 1 1 2-2m-3 8 1 1 2-2',
  table:'M3 5h18v14H3zm0 5h18m-18 4h18M9 10v9m6-9v9',fields:'M5 6h14m-7 0v13m-4 0h8M5 6v3m14-3v3',link:'M10 13a4 4 0 0 0 6 .4l3-3a4 4 0 0 0-5.7-5.7l-1.7 1.7m2.5 4.6a4 4 0 0 0-6-.4l-3 3a4 4 0 0 0 5.7 5.7l1.7-1.7',chart:'M4 4v16h16M8 16v-3m4 3V8m4 8V5',
  trend:'m3 17 6-6 4 4 7-9m-6 0h6v6',calendar:'M4 6h16v14H4zm0 5h16M8 4v4m8-4v4',check:'m5 12 4 4L19 6',clock:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 4v5l3 2',warning:'M12 3 2 20h20Zm0 6v4m0 3v.1',stop:'M6 6h12v12H6z',refresh:'M4 12a8 8 0 1 1 2 5.3M4 5v7h7',database:'M4 6c0-2 3.6-3 8-3s8 1 8 3-3.6 3-8 3-8-1-8-3Zm0 0v6c0 2 3.6 3 8 3s8-1 8-3V6M4 12v6c0 2 3.6 3 8 3s8-1 8-3v-6',code:'m8 6-6 6 6 6m8-12 6 6-6 6m-3-15-2 18',
  checkCircle:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm-4 9 3 3 5-6',menu:'M4 6h16M4 12h16M4 18h16',bolt:'m13 2-8 12h6l-1 8 9-12h-6l1-8Z',help:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm-3 6a3 3 0 1 1 4 3c-1 .5-1 1-1 2m0 3h.01',
  search:'M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13Zm5-2 4.5 5',
  pencil:'m4 16-1 5 5-1L20 8l-4-4L4 16zm10-10 4 4',trash:'M4 7h16M9 7V4h6v3m-9 0 1 13h10l1-13m-8 4v5m4-5v5',
};
export function Icon({name,size=17, ...props}) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={name==='more'?3:1.65} strokeLinecap="round" strokeLinejoin="round" {...props}><path d={paths[name]??paths.app}/></svg>;
}
