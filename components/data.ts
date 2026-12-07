import universe from '../public/universe.json';

export type Stock = (typeof universe)[number] & {rank:number; score:number; price:number; change:number; cap:number|null; rating:string; source:string; asOf?:string; stale?:boolean; capEstimated?:boolean; coverage?:number; ratingProvisional?:boolean; estimated?:string[]; factors?:Record<string,number>; metrics?:Record<string,number|null>};
const featured = [
  [142.87,2.34,3480,98], [428.76,1.12,3190,96], [238.41,-0.38,3590,94],
  [196.32,1.86,914,93], [583.17,0.94,1470,92], [212.54,1.43,2210,91],
  [178.49,-0.26,2190,90], [824.81,0.62,784,89], [312.51,0.83,628,88],
  [908.12,0.64,402,88], [247.73,0.54,700,87], [99.72,1.42,420,86],
];
export const sample: Stock[] = universe.map((stock,i) => {
  const [price, change, cap, score] = featured[i] || [+(34+(i*71.314)%638).toFixed(2), +((i*0.723)%6-3).toFixed(2), +(12+(i*15.487)%260).toFixed(1), Math.max(28, 85-Math.floor((i-12)/5))];
  return {...stock,price,change,cap,score,rank:i+1,rating:score>=80?'Buy':score>=55?'Hold':'Sell',source:'Sample'};
});
export const sectors = [...new Set(sample.map(x=>x.sector))].sort();
export const sectorNames: Record<string,string> = {'Information Technology':'Technology','Communication Services':'Communication','Consumer Discretionary':'Consumer Disc.','Consumer Staples':'Consumer Staples','Health Care':'Healthcare'};
export const indices = [
  {name:'S&P 500', symbol:'SPX', value:5974.21, change:0.84, points:[16,14,17,13,16,11,13,9,11,6,7,2]},
  {name:'Nasdaq Composite', symbol:'IXIC', value:19342.86, change:1.26, points:[18,13,15,16,11,12,9,12,7,8,4,2]},
  {name:'Dow Jones', symbol:'DJI', value:43728.62, change:0.32, points:[16,15,17,14,12,9,12,13,8,9,5,3]},
  {name:'CBOE Volatility', symbol:'VIX', value:15.42, change:-2.15, points:[3,6,4,9,8,11,10,14,13,16,14,19]},
];
export const profiles = ['Conservative','Moderate','Aggressive'];
export const colors = ['#6254ed','#1da787','#47a4e8','#ed9b50','#b47ce5','#e56a87','#8b9bb5'];
export const money = (n:number) => n.toLocaleString('en-US',{style:'currency',currency:'USD'});
export const num = (n:number) => n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
export const signed = (n:number) => `${n>=0?'+':''}${n.toFixed(2)}%`;
export const capText = (n:number|null) => n===null?'Unavailable':n>=1000?`$${(n/1000).toFixed(2)}T`:`$${n.toFixed(1)}B`;
export const names:Record<string,string> = {NVDA:'NVIDIA Corporation',MSFT:'Microsoft Corporation',AAPL:'Apple Inc.',AVGO:'Broadcom Inc.',META:'Meta Platforms',AMZN:'Amazon.com, Inc.',GOOGL:'Alphabet Inc.',LLY:'Eli Lilly and Company'};
export const heatTiles = [
 ['NVDA','AAPL','MSFT','AVGO'],['AMZN','TSLA'],['GOOGL','META'],['JPM','V','MA'],['LLY','UNH'],['XOM','CVX'],['WMT','COST'],
];
export const heatChanges:Record<string,number> = {NVDA:2.34,AAPL:-.38,MSFT:1.12,AVGO:1.86,AMZN:1.43,TSLA:-1.18,GOOGL:-.26,META:.94,JPM:.75,V:.83,MA:.48,LLY:.62,UNH:-.54,XOM:-.71,CVX:-.32,WMT:.42,COST:.64};
export const equity = [10000,10030,9974,10180,10204,10105,10260,10228,10363,10245,10330,10427,10310,10506,10488,10590,10525,10694,10850,10720,10858,10790,10965,11026,10890,11122,11048,11218,11148,11297,11256,11368,11322,11538,11442,11620,11668,11605,11839,11792,11990,11850,12144,12066,12203,12110,12390,12485];
