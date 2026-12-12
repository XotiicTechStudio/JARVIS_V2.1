// "Guide for Dummies": stocks and this app in plain words. Static text, no data.
"use strict";
(() => {
  const S = (title, body) => `<section><h2>${title}</h2>${body}</section>`;
  const html = `
<header><h1>Stocks for Dummies</h1><p>Everything you need to know to use Stock Market World, in plain words. Read it top to bottom once; it takes about 15 minutes.</p>
<nav>${["The basics", "How prices move", "Reading a chart", "Your bots", "Risk and losing money", "Paper test first", "Going real (Alpaca)", "Taxes and rules", "Words cheat sheet"].map((t, i) => `<a href="#g${i}">${i + 1}. ${t}</a>`).join("")}</nav></header>
<div class="warn-box"><b>Read this first.</b> Trading can lose money, fast. Most people who day-trade lose money over time. Nothing here is financial advice, and nobody (no bot, no app, no person) can promise you'll make money. Only ever use money you can afford to lose completely.</div>

<a id="g0"></a>${S("1. The basics", `
<p><b>A stock</b> is a tiny piece of a company. If you own 1 share of Apple, you own a tiny slice of Apple. When people want it more, the price goes up; when they want it less, it goes down.</p>
<p><b>An ETF</b> is a basket of many stocks you buy as one thing. <b>QQQ</b> (what the bots trade) is an ETF holding the 100 biggest companies on the Nasdaq: Apple, Microsoft, Nvidia, Amazon and so on. One share of QQQ moves when those companies move together.</p>
<p><b>The market</b> is open 9:30 AM to 4:00 PM New York time, Monday to Friday, except holidays. Outside those hours the bots wait.</p>
<p><b>A broker</b> is the company that actually buys and sells for you (here: Alpaca). You put money in your broker account; the broker holds your shares.</p>
<p><b>How you make money:</b> buy at one price, sell higher. Bought QQQ at $500, sold at $505 → you made $5 per share. Sold at $495 → you lost $5 per share.</p>`)}

<a id="g1"></a>${S("2. How prices move", `
<p>Every second, buyers and sellers agree on prices. The <b>last trade</b> is the price you see. Prices wiggle all day, mostly by small random amounts. That's called <b>noise</b>.</p>
<p>Sometimes prices move in one direction for a while: a <b>trend</b>. Going up = <b>bullish</b>, going down = <b>bearish</b>. Sideways back-and-forth is <b>choppy</b>; that's where bots usually lose.</p>
<p>A <b>candle</b> (or <b>bar</b>) sums up one minute: where it opened, the highest and lowest prices, and where it closed. Green = closed higher than it opened, red = lower.</p>
<p><b>Volume</b> is how many shares traded. Big volume means lots of people care about this move.</p>`)}

<a id="g2"></a>${S("3. Reading a chart", `
<p>Open the <b>Charts</b> tab. Each candle is one minute. The lines on it:</p>
<ul><li><b>EMA 50</b>: the average price of roughly the last 50 minutes, weighted to recent ones. Price above it = short-term uptrend; below = downtrend. The QQQ bot buys when price crosses above it.</li>
<li><b>VWAP</b>: the average price everyone paid today, weighted by volume. Big traders watch it. Price above VWAP = buyers are in control today.</li>
<li><b>Opening range</b>: the high and low of the first minutes after 9:30. Breaking out of it often starts the day's move.</li></ul>
<p>Markers on the chart show where a bot bought (▲) and sold (▼).</p>`)}

<a id="g3"></a>${S("4. Your bots", `
<p>A bot is a set of simple rules that runs every minute. It never gets tired or scared, but it's also not smart: it does exactly its rules, even on a bad day.</p>
<ul><li><b>QQQ</b>: buys when price crosses above the 50 EMA, takes a quick small profit, then follows the price up with a trailing stop.</li>
<li><b>QQQ OG</b>: buys when price crosses above VWAP and takes a quick profit.</li>
<li><b>QQQ TREND</b>: waits for a pullback to the 21 EMA in an uptrend and rides it with a trailing stop.</li></ul>
<p>Every bot has:</p>
<ul><li><b>Stop loss</b>: if price goes against it by this much, it sells to stop the loss from growing. Always on.</li>
<li><b>Take profit</b>: sells when it's up by this much.</li>
<li><b>Trailing stop</b>: a stop that moves up as price rises, to lock in profit.</li>
<li><b>Risk profile</b> (low / medium / high): how much of the account one trade risks, and how much the bot may lose per day before it stops itself.</li>
<li><b>Automatic trading</b>: off = it only watches and writes down what it would do. On = it trades (simulated, unless you set up Real Trading).</li></ul>
<p>In the City, each tower is a bot. Click it to go inside and watch it work: its screens show what it's looking for and how close it is.</p>`)}

<a id="g4"></a>${S("5. Risk and losing money", `
<p><b>Losses are normal.</b> Even good strategies lose on 40-60% of trades. What matters is that the wins are bigger than the losses over many trades.</p>
<p><b>The rule of small bets:</b> never risk more than 1-2% of your account on one trade. With $1,000, that's $10-20 per trade. The bots' low profile does this.</p>
<p><b>Slippage:</b> the price you actually get is often a little worse than the price you saw. The paper simulator adds this on purpose so results aren't too rosy.</p>
<p><b>Drawdown:</b> the drop from your best point. A 20% drawdown needs a 25% gain just to get back. That's why the bots stop after a bad day.</p>
<p><b>Past results don't promise future results.</b> A bot that made money last month can lose this month. Markets change.</p>
<p><b>The kill switch</b> (top right) stops every bot from opening new trades and closes open ones. Use it any time you feel unsure.</p>`)}

<a id="g5"></a>${S("6. Paper test first (do this for weeks)", `
<p><b>Paper trading</b> = trading with fake money on real prices. It costs nothing and you learn everything.</p>
<ol><li>Open the <b>Paper Test</b> tab.</li>
<li>Market open? Click <b>Start live paper test</b>. Market closed? Click <b>Start replay test</b> to replay the last real trading days, sped up.</li>
<li>Watch the City and the bots' desks. Check <b>Trades</b> and <b>Performance</b> after.</li>
<li>Do this for at least <b>2-4 weeks</b> of live market days. Write down: how many days were green, what the worst day was, and whether you'd have been OK losing that.</li></ol>
<p>If the bots don't make money on paper for weeks, they won't make money with real money either. Real money is usually <i>worse</i> (slippage, nerves).</p>`)}

<a id="g6"></a>${S("7. Going real (Alpaca)", `
<p>Only after weeks of paper testing. Step by step:</p>
<ol><li>Go to <b>alpaca.markets</b> and make a free account. It's a US broker with no commission on stock trades.</li>
<li>In Alpaca's dashboard, switch to <b>Paper Trading</b> and click <b>Generate API keys</b>. Copy the Key ID and Secret.</li>
<li>Here, open <b>Real Trading</b>, pick <b>Paper keys</b>, paste both, click <b>Save and test</b>. It should say "Connected".</li>
<li>Pick <b>Alpaca paper</b> as where orders go, and on each bot's Setup Card tick <b>Send orders to the broker</b>. Now orders go to a real broker with fake money. Run this for at least a week.</li>
<li>Only then: finish Alpaca's live account application, fund it, make <b>Live</b> API keys, save them as <b>Live keys</b>.</li>
<li>Pick <b>Alpaca LIVE</b>, set small limits (for example $100 per order, $500 total, stop after a $25 loss), type <b>REAL MONEY</b> and click <b>Arm</b>. Arming lasts one trading day.</li></ol>
<p><b>Safety rules built into the code:</b> long stock only (no shorting, options, margin or borrowing), settled cash only, hard dollar limits, stops after your daily loss limit, the kill switch disarms everything, and a sell order to close a position is always sent.</p>
<p><b>Keep your keys secret.</b> Anyone with your live keys can trade your account. They're stored only on this PC. If you think they leaked, delete them in Alpaca's dashboard right away.</p>`)}

<a id="g7"></a>${S("8. Taxes and rules", `
<p><b>Pattern Day Trader rule (US):</b> with less than $25,000 in the account, you can make at most 3 day trades (buy and sell the same stock the same day) in any 5 trading days. The app checks this and skips trades that would break it.</p>
<p><b>Settled cash:</b> after you sell, the cash takes 1 business day to settle. The bots only use settled cash so you never trade on borrowed money.</p>
<p><b>Taxes:</b> in the US, profits from stocks held under a year are taxed as normal income. Alpaca sends you a 1099 form each year. Keep the <b>Trades</b> export. Ask a tax person if you're unsure.</p>
<p><b>Age:</b> you must be 18+ to open a brokerage account.</p>`)}

<a id="g8"></a>${S("9. Words cheat sheet", `<dl class="cheat">${[
    ["Ask / Bid", "The lowest price a seller wants / the highest a buyer pays. The gap is the spread."],
    ["Bull / Bear", "Market going up / going down."],
    ["Breakout", "Price pushes past a level it was stuck under (or over)."],
    ["Day trade", "Buying and selling the same stock on the same day."],
    ["Equity", "What your account is worth right now, including open trades."],
    ["Fill", "When your order actually happens, at a price."],
    ["Long / Short", "Long = you own it and want it to go up. Short = you bet it goes down (the bots never short with real money)."],
    ["Market order", "Buy or sell right now at the current price."],
    ["P/L", "Profit and loss. Green = profit, red = loss."],
    ["Position", "Shares you currently hold."],
    ["Realized / Unrealized", "Realized = locked in after selling. Unrealized = what it'd be if you sold now."],
    ["Slippage", "The difference between the price you expected and the price you got."],
    ["Stop loss", "An automatic sell to stop a loss from growing."],
    ["Ticker", "The short name of a stock, like QQQ or AAPL."],
    ["Volatility", "How much the price jumps around. More volatility = bigger wins and bigger losses."],
  ].map(([t, d]) => `<dt>${t}</dt><dd>${d}</dd>`).join("")}</dl>`)}
<p class="small">Made by XotiicTech for personal use. Not financial advice.</p>`;
  document.getElementById("guide").innerHTML = html;
  document.querySelectorAll("#guide nav a").forEach(a => a.addEventListener("click", e => {
    e.preventDefault(); document.querySelector(a.getAttribute("href").replace("#", "a[id='") + "']").scrollIntoView({ behavior: "smooth" });
  }));
})();
