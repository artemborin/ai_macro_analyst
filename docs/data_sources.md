# Data Sources for Credit-Focused Macro/Market Narrative System

This document evaluates data sources for a system that generates credit signals by tracking: rates narratives, central bank expectations, inflation/growth outlook, oil/commodity shocks, geopolitical shocks, credit market regime, liquidity/refinancing environment, and sector-level implications.

The goal is practical: what data do we actually need, what can we get for free, and what is worth paying for.

---

## 1. Free Sources Currently Used

### FRED (Federal Reserve Economic Data)

**What it provides:**
- Treasury yields across the curve (DGS2, DGS5, DGS10, DGS30)
- Credit spreads — ICE BofA US High Yield OAS (BAMLH0A0HYM2), Investment Grade OAS (BAMLC0A0CM)
- Breakeven inflation rates (T5YIE, T10YIE)
- Labor market data — Initial Jobless Claims (ICSA), Continued Claims (CCSA), NFP
- Fed Funds rate (DFF), SOFR, repo rates
- Money supply (M2SL), bank reserves
- Consumer and producer price indices (CPIAUCSL, PPIACO)
- ISM manufacturing/services, industrial production
- Financial stress indices (STLFSI2)
- Yield curve slope (T10Y2Y, T10Y3M)

**Access method:** Free API via `fredapi` Python library. Requires a free API key from the FRED website (registration takes 2 minutes).

**Rate limits:** 120 requests per minute. This is generous for daily/weekly data pulls. Batch requests reduce call count — fetching multiple series in a loop is fine if you stay under the limit.

**Reliability:** Excellent. FRED is maintained by the St. Louis Fed and has near-perfect uptime. Data updates follow published schedules. The only real limitation is that some series are delayed (credit spreads by 1 day, macro releases follow official publication dates). Historical data goes back decades for most series.

**Gaps for our use case:** No intraday data. No granular credit market data (individual bonds, CDS curves). No real-time news or sentiment. Some useful series (like the OFR Financial Stress Index) are available but updated with a lag.

---

### yfinance (Yahoo Finance Python Library)

**What it provides:**
- **Volatility:** VIX (^VIX), MOVE index via proxy
- **Equities:** S&P 500 (^GSPC, SPY), sector ETFs (XLF, XLE, XLK, etc.)
- **Credit ETFs:** HYG (iShares iBoxx High Yield), LQD (Investment Grade), JNK (SPDR High Yield), BKLN (Senior Loans), EMB (EM bonds)
- **Commodities:** Oil (CL=F or USO), Gold (GC=F or GLD), Copper (HG=F or COPX), Natural Gas (NG=F)
- **FX/Dollar:** DXY (DX-Y.NYB), major currency pairs
- **Rate proxies:** TLT (20+ year Treasuries), SHY (1-3 year), IEF (7-10 year), TIP (TIPS)

**Access method:** `yfinance` Python library. No API key required. Wraps Yahoo Finance's undocumented endpoints.

**Rate limits:** Unofficial — Yahoo can throttle or block aggressive scraping. In practice, pulling daily OHLCV for 30-50 tickers a few times per day works fine. Avoid hammering it with thousands of intraday requests.

**Reliability:** Medium. This is the biggest risk in our current stack. Yahoo Finance is not an official API — it is a scraping wrapper around a consumer website. Yahoo has broken it multiple times in the past (changed endpoints, added CAPTCHAs, required cookies). The `yfinance` maintainers usually patch within days, but there are periodic outages. Data quality is generally good for liquid US-listed instruments but can have quirks (adjusted close calculations, missing data points for less liquid tickers).

**Gaps for our use case:** No real credit spread data (ETF prices are a proxy, not actual OAS). No bond-level data. Intraday data is limited to the last 60 days at 1-minute granularity. No fundamental data beyond basic summaries. Cannot get CDS spreads, new issue volumes, or flow data.

**Mitigation:** Always cross-check critical signals against FRED. Keep a fallback data path (e.g., direct download from Yahoo Finance CSV endpoints). Do not rely on yfinance for anything where data integrity is mission-critical without a secondary source.

---

## 2. Paid and Alternative Sources — Detailed Evaluation

### Market Data Providers

#### Bloomberg Terminal / B-PIPE

**What it provides:** Everything. Real-time and historical pricing for every asset class. Credit-specific: individual bond prices (TRACE-sourced, real-time), CDS curves, new issue calendars, dealer runs, credit indices (CDX.NA.HY, CDX.NA.IG), CLO data, leveraged loan pricing. Bloomberg also provides news (Bloomberg News), proprietary analytics (FLDS, SRCH, RATD), and the Bloomberg Messaging network used by most credit desks.

**Cost:** Terminal: ~$24,000-$27,000/year per seat. B-PIPE (data feed for programmatic access): starts around $2,000/month for limited data, scales to $10,000+/month for broad coverage. Enterprise Data License (BSDL) for historical data: negotiated, typically $50,000+/year.

**Value for credit macro analysis:** Bloomberg is the gold standard for credit markets specifically. The credit-relevant data (TRACE, CDS, new issue, loan data) is extremely hard to replicate from other sources. If you are running a credit fund or credit desk, a Terminal is table stakes. For a research/signal-generation system, the B-PIPE or Data License is more relevant but the cost is prohibitive for a small operation.

**Recommendation:** Skip for now unless you are at a firm that already has Bloomberg access. The free FRED + yfinance stack covers 70-80% of the macro signals. The credit-specific gap is real, but there are cheaper ways to partially fill it (see FINRA TRACE and ICE Data below).

---

#### Refinitiv Eikon / Workspace (now LSEG)

**What it provides:** Similar breadth to Bloomberg but historically stronger in FX, rates, and commodities. Provides Refinitiv Datastream (long historical time series), real-time pricing, news (Reuters News), economic data, and a Python API (Eikon Data API / Refinitiv Data Library). Credit coverage is decent but weaker than Bloomberg for US high yield specifically.

**Cost:** Eikon desktop: ~$12,000-$22,000/year per seat depending on package. API access often included with desktop subscription. Datastream: typically bundled or ~$10,000-$15,000/year standalone. Refinitiv Data Platform (cloud API): tiered pricing, starts lower but scales with usage.

**Value for credit macro analysis:** The Python API integration is better than Bloomberg's (BLPAPI is clunky). Datastream is excellent for long-run macro backtesting. Reuters News feed is valuable for real-time narrative tracking. But for credit-specific data (bonds, CDS, loans), Bloomberg still wins.

**Recommendation:** Nice-to-have if budget allows. The Eikon Data API with a mid-tier subscription ($15,000/year range) gives you a solid programmatic data backbone. But at this price, evaluate whether the specific data gaps you have justify the cost vs. assembling from cheaper sources.

---

#### FactSet

**What it provides:** Strong in fundamental/equity data, increasingly competitive in fixed income. FactSet's fixed income analytics cover bond pricing, portfolio analytics, and some credit data. Good API (FactSet SDK for Python). Economic data coverage is solid. FactSet Concordance (entity mapping) is useful for linking macro data to sector-level credit implications.

**Cost:** ~$12,000-$20,000/year per seat. API access is typically add-on pricing.

**Value for credit macro analysis:** FactSet is better positioned for equity/multi-asset work than pure credit analysis. Their fixed income module is improving but still trails Bloomberg for credit-specific workflows (no real substitute for Bloomberg SRCH or TRACE access through Bloomberg).

**Recommendation:** Skip for now. FactSet's strengths (equity screening, fundamental data) are not the primary gap in a credit macro signal system.

---

#### S&P Capital IQ / Capital IQ Pro

**What it provides:** Company fundamentals, credit ratings and rating actions (S&P ratings directly), debt structure data, new issue data, and financial statements. The credit ratings angle is unique — direct access to S&P rating actions, outlooks, and research. Also provides economic data and market data, though less real-time than Bloomberg/Refinitiv.

**Cost:** ~$15,000-$25,000/year per seat. API (Xpressfeed / Capital IQ Pro API): typically enterprise pricing.

**Value for credit macro analysis:** The direct access to S&P rating actions and credit research is genuinely valuable for credit signal generation. Rating migration data, fallen angel risk screening, and sector-level credit quality trends are hard to get elsewhere. However, this is more bottom-up credit analysis than top-down macro narrative.

**Recommendation:** Nice-to-have for sector-level credit implications. Skip for now if the focus is macro narrative rather than issuer-level credit selection.

---

### Structured Macro Data

#### Quandl / Nasdaq Data Link

**What it provides:** Aggregator of datasets from multiple providers. Free tier includes some economic data, futures data (Wiki Continuous Futures is popular), and community datasets. Paid datasets include Zacks fundamentals, various alternative data feeds, and some commodity data.

**Cost:** Free tier available. Premium datasets: ranges from $30/month to $500+/month per dataset. Some datasets are enterprise-priced.

**Value for credit macro analysis:** The free tier overlaps significantly with what FRED and yfinance already provide. The paid datasets that would add value (e.g., detailed commodity supply data, shipping/freight rates) are individually priced and can add up quickly. The continuous futures data is useful for commodity shock signals.

**Recommendation:** Use the free tier for supplemental data (especially continuous futures series if not getting them elsewhere). Evaluate individual paid datasets only when you identify a specific signal gap. Cost: free to <$100/month for selective use.

---

#### Macrobond

**What it provides:** Macro/financial data platform with strong time series analytics, charting, and a well-designed API. Covers global macro data (GDP, inflation, employment, central bank policy), financial market data, and sector-level indicators. Data from 2,000+ sources, pre-cleaned and aligned. Good for cross-country macro analysis.

**Cost:** ~$15,000-$25,000/year per seat. API access included. Academic/small-team pricing may be available at lower tiers.

**Value for credit macro analysis:** Macrobond is excellent for the macro narrative layer — tracking global growth/inflation dynamics, central bank policy divergences, and building composite indicators. The data cleaning and alignment saves significant development time vs. pulling raw data from 20 different government statistical offices. However, it is weak on credit-specific market data.

**Recommendation:** Nice-to-have for the macro layer, but the cost is hard to justify when FRED covers US macro data well and the system's primary focus is credit signals rather than comprehensive global macro research. Consider if/when expanding to global credit markets.

---

#### Haver Analytics

**What it provides:** The institutional standard for macro/economic time series. Extremely comprehensive coverage of global economic data, well-organized databases (USECON, EMERGEPR, G10, etc.), and reliable historical revisions tracking. Used by most central banks, large asset managers, and economics research teams.

**Cost:** Enterprise pricing, typically $20,000-$50,000+/year depending on database coverage. Not available to individuals.

**Value for credit macro analysis:** Haver is overkill for this system at the current stage. It adds value primarily for historical backtesting with vintage data (what did the data look like at the time, before revisions) and for emerging market economic data. For US-focused credit macro work, FRED covers most of the same ground.

**Recommendation:** Skip unless operating within an institutional setting that already has a Haver license.

---

#### CEIC

**What it provides:** Global economic data with particular strength in Asia-Pacific and emerging markets. Covers macro indicators, sectoral data, and some financial market data. Good API.

**Cost:** ~$10,000-$30,000/year depending on coverage.

**Value for credit macro analysis:** Minimal for a US/DM credit-focused system. Would become relevant only if expanding to EM credit analysis.

**Recommendation:** Skip.

---

### News and Sentiment

This is the most important gap in the current free-data stack. Credit markets are narrative-driven — a Fed speech, a geopolitical event, or a shift in inflation expectations can move spreads before any economic data confirms it. Real-time narrative tracking is where the system can generate the most alpha relative to a simple quantitative model.

#### Reuters / Refinitiv News Feeds (Machine Readable News)

**What it provides:** Full Reuters News wire, structured for machine consumption. Each article tagged with topic codes, entity codes, sentiment scores (from Refinitiv's NLP), and urgency indicators. Covers macro, markets, politics, commodities, and corporate news globally. Real-time streaming via API.

**Cost:** Typically bundled with Refinitiv Eikon/Workspace subscription ($12,000-$22,000/year). Standalone Machine Readable News feed: enterprise pricing, usually $5,000-$15,000/year. Historical news archive: additional cost.

**Value for credit macro analysis:** High. Pre-tagged news with sentiment scores directly feeds into narrative classification (rates narrative, geopolitical shock, commodity shock, etc.). The tagging quality is good enough to build automated classifiers on top of. Real-time delivery means the system can react to narrative shifts as they happen.

**Recommendation:** Nice-to-have. The pre-processed tagging is valuable but the cost is significant. Consider the LLM-over-RSS alternative (below) first.

---

#### Dow Jones Newswires / Factiva

**What it provides:** Dow Jones Newswires (DJNS) is the primary news wire for financial markets (alongside Reuters). Factiva provides a searchable archive of global news from thousands of sources. DJ also offers Machine Readable News with NLP tagging similar to Refinitiv.

**Cost:** Factiva: ~$5,000-$15,000/year depending on seats and usage. DJ Newswires (real-time feed): enterprise pricing, typically $10,000+/year. Machine Readable News: enterprise pricing.

**Value for credit macro analysis:** Similar to Reuters — a professional news feed with structured data. DJ tends to be slightly faster on US corporate/market news, Reuters slightly faster on international/geopolitical news. Having both is standard at large funds but redundant for this system.

**Recommendation:** Skip if already considering Reuters/Refinitiv. One professional news feed is sufficient.

---

#### RavenPack

**What it provides:** NLP-processed news and social media data, specifically designed for quantitative finance. Provides sentiment scores, novelty scores, relevance scores, and event classifications for news articles. Covers thousands of sources. The data is structured in a way that drops directly into quantitative models — no NLP pipeline needed on your end.

**Cost:** Entry-level: ~$2,000-$5,000/month. Full coverage: $5,000-$15,000/month. Academic/startup pricing may be lower.

**Value for credit macro analysis:** RavenPack is purpose-built for what we need. Their event taxonomy includes central bank events, geopolitical events, commodity shocks, and corporate credit events. The pre-computed scores save significant development time. However, the cost is substantial, and the NLP quality — while good — is not dramatically better than what a well-prompted LLM can achieve on raw text.

**Recommendation:** Skip for now. The cost is too high relative to the LLM-over-RSS alternative. Revisit if the system scales to the point where processing speed and coverage breadth justify the expense.

---

#### GDELT (Global Database of Events, Language, and Tone)

**What it provides:** Free, open dataset that monitors news media worldwide in 100+ languages. Tracks events (protests, military actions, diplomatic meetings), sentiment/tone, and themes. Updates every 15 minutes. Massive historical archive. Provides pre-computed indicators including geopolitical stability scores and media attention metrics.

**Cost:** Free. Hosted on Google BigQuery (free tier available, paid for heavy queries).

**Value for credit macro analysis:** Useful specifically for the geopolitical shock layer. GDELT's event coding can detect escalations in geopolitical tensions (military mobilizations, sanctions, protests) before they fully register in financial markets. The tone/sentiment scores provide a rough proxy for global risk appetite. However, the data is noisy — GDELT processes everything, and the signal-to-noise ratio for financial market-relevant events is low without significant filtering.

**Practical approach:** Query GDELT BigQuery for country-level instability scores and event counts filtered to relevant event categories (military, sanctions, trade disputes). Use as an input feature, not a primary signal. The geopolitical shock detection from GDELT combined with commodity price moves from yfinance creates a useful composite signal.

**Recommendation:** Use selectively. Worth integrating for the geopolitical shock layer. Budget 1-2 days of development time for filtering and signal extraction. Cost: free.

---

#### Google News RSS

**What it provides:** RSS feeds for any search query on Google News. Returns headlines, snippets, source attribution, and publication timestamps. Can set up topic-specific feeds (e.g., "Federal Reserve policy", "high yield credit", "oil supply disruption").

**Cost:** Free. No API key needed. Standard RSS parsing.

**Value for credit macro analysis:** This is the practical foundation for the LLM-based narrative extraction approach (see below). Set up 10-15 curated RSS feeds covering key narrative categories (Fed policy, inflation data, oil/energy, China economy, European credit, geopolitical risk) and process through an LLM for structured extraction.

**Limitations:** Google can change RSS feed behavior without notice. No guaranteed coverage — Google's news aggregation algorithm decides what appears. No historical archive. Headlines/snippets only (not full article text — you get a link, but scraping full articles at scale is legally and technically problematic).

**Recommendation:** Use as a primary free news input. Set up curated feeds and build the LLM extraction pipeline around them. Cost: free.

---

#### Financial Times API

**What it provides:** FT content (articles, headlines, metadata) via API. The FT is particularly strong on credit markets, central bank policy, and macro narrative — arguably the single best publication for the topics this system tracks.

**Cost:** FT developer API access has been intermittently available. An FT subscription (~$400-$600/year for individual) does not include API access. Programmatic/bulk access requires enterprise licensing (pricing not publicly listed, likely $10,000+/year).

**Value for credit macro analysis:** The editorial quality is high, but the access constraints make it impractical for automated systems. You cannot legally scrape FT articles at scale.

**Recommendation:** Skip for automated ingestion. A personal FT subscription is valuable for the human analyst writing the system, but not as a data feed.

---

#### NewsAPI.org

**What it provides:** Aggregated news from 150,000+ sources. Search by keyword, source, language, date range. Returns headlines, descriptions, source metadata, and article URLs. Free tier: 100 requests/day, articles up to 1 month old, no commercial use. Paid tiers: more requests, historical access, commercial license.

**Cost:** Free tier (development only). Developer: $449/month. Business: $849/month.

**Value for credit macro analysis:** Broad coverage at a reasonable price point (for the Developer tier). The keyword search capability is useful for building topic-specific news feeds that are more comprehensive than Google News RSS. However, the free tier is too restrictive for production use, and the paid tier is a real cost.

**Practical approach:** The Developer tier at $449/month is competitive if the alternative is building and maintaining a complex RSS scraping infrastructure. But the LLM-over-RSS approach using Google News is cheaper and may be sufficient.

**Recommendation:** Consider as a step-up from Google News RSS if coverage gaps become apparent. Cost tier: $100-500/month.

---

#### Benzinga and Other Event-Driven Feeds

**What it provides:** Benzinga Pro offers real-time news, analyst ratings, earnings data, and economic calendar events via API. Other similar services include Tiingo News, Polygon.io news, and Alpha Vantage news. These tend to be equity/earnings-focused rather than macro/credit-focused.

**Cost:** Benzinga API: from $99/month (basic) to $499/month (full). Tiingo: free tier available, paid from $10-$30/month. Polygon.io: from $29/month (includes news with market data).

**Value for credit macro analysis:** Low to moderate. These feeds are optimized for equity trading signals (earnings surprises, analyst upgrades) rather than macro narrative tracking. The economic calendar data is useful but available for free elsewhere.

**Recommendation:** Skip. Not well-suited to the credit macro use case. The exception is if you need economic calendar event times for scheduling data pulls — but the FRED release calendar and Investing.com's free calendar handle this.

---

#### Twitter/X Firehose vs. Free Scraping

**What it provides:** Real-time social media commentary from market participants, Fed watchers, economists, and journalists. Twitter/X has historically been the fastest public channel for market-moving information (Fed policy leaks, geopolitical developments, market color from credit desks).

**Cost:** X (Twitter) API pricing as of current: Free tier allows ~1,500 tweets/month read (essentially useless). Basic: $100/month for 10,000 tweets/month read. Pro: $5,000/month for 1M tweets/month. Enterprise: $42,000+/month for firehose access. Free scraping is against ToS and increasingly difficult (rate limiting, login walls, anti-bot measures).

**Value for credit macro analysis:** The value of Twitter/X for credit markets has declined as many market participants have reduced activity or moved to other platforms (LinkedIn, Bluesky, private Slack/Discord). The accounts that matter (Fed watchers like Nick Timiraos at WSJ, market commentators) still post there, but the signal-to-noise ratio has worsened. At $5,000/month for meaningful API access, this is poor value.

**Practical approach:** Manually follow 20-30 key accounts for qualitative context. Do not build automated ingestion — the API cost structure is hostile and the data quality for credit signals is marginal.

**Recommendation:** Skip automated ingestion. Maintain a human-curated Twitter list for qualitative awareness.

---

#### Fed/ECB Speech RSS Feeds (Direct from Central Bank Websites)

**What it provides:**
- **Federal Reserve:** RSS feeds for speeches, press releases, FOMC statements, meeting minutes, and Beige Book. Available at `federalreserve.gov/feeds/`. Structured, reliable, and timely.
- **ECB:** RSS feeds for press conferences, monetary policy decisions, working papers, and speeches. Available at `ecb.europa.eu/rss/`.
- **Other central banks:** Most major central banks (BoE, BoJ, BoC, RBA) publish RSS feeds or have scrapeable press release pages.

**Cost:** Free. No API key. Standard RSS parsing.

**Value for credit macro analysis:** High. Central bank communication is the single most important driver of rates narratives and, by extension, credit market regime shifts. Direct feeds from the source eliminate the delay and filtering of news intermediaries. The text of Fed speeches is the primary input for "central bank expectations" tracking.

**Practical approach:** Parse Fed/ECB RSS feeds in real-time. Run speech text through an LLM to extract hawkish/dovish signals, forward guidance changes, and financial stability commentary. Compare extracted stance against market pricing (Fed funds futures, OIS curves). This is one of the highest-value pipelines in the entire system.

**Recommendation:** Must-have. Already free, already structured, and directly relevant. If not yet integrated, prioritize this immediately.

---

#### LLM-Based Narrative Extraction from Free RSS Feeds

**What it provides:** Instead of paying for pre-processed news sentiment (RavenPack, Refinitiv Machine Readable News), use a large language model to process raw text from free RSS feeds (Google News, central bank websites, GDELT) into structured narrative signals.

**How it works:**
1. Aggregate headlines and snippets from 10-15 curated Google News RSS feeds covering key macro/credit topics.
2. Ingest full text from central bank speeches via Fed/ECB RSS feeds.
3. Prompt an LLM (GPT-4, Claude, or an open-source model) to classify each item into narrative categories (rates, inflation, geopolitical, commodity, credit) and extract sentiment/direction.
4. Aggregate classified items into a daily or intra-day narrative state vector.

**Cost:** Depends on LLM choice and volume. Using a cloud API (OpenAI, Anthropic): processing 200-500 articles/day with structured extraction costs roughly $5-$30/month in API fees. Running a local open-source model (Llama 3, Mistral): hardware cost only, no per-query fee.

**Value for credit macro analysis:** This is the best value proposition in the entire data source landscape. For $5-$30/month in LLM API costs, you get narrative extraction quality that approaches (and in some cases exceeds) what RavenPack charges $5,000+/month for. The LLM approach is more flexible — you can customize the extraction schema, add context about credit markets, and iterate on prompts without waiting for a vendor to update their taxonomy.

**Limitations:** Latency is higher than a dedicated feed (minutes vs. seconds). Coverage depends on what Google News surfaces. Not suitable for low-latency trading signals — but credit macro signals operate on daily/weekly timeframes where this latency is irrelevant.

**Recommendation:** Must-have. This should be the primary approach for narrative/sentiment extraction. Build this pipeline before considering any paid news/sentiment service.

---

### Credit-Specific Data

#### FINRA TRACE (Trade Reporting and Compliance Engine)

**What it provides:** Transaction-level data for US corporate bonds and agency securities. Every trade in the US corporate bond market is reported to TRACE. Provides price, yield, volume, and trade type (dealer-to-dealer, dealer-to-customer) for individual bonds. This is the source data that underlies Bloomberg's bond pricing and ICE's spread calculations.

**Cost:** Free from FINRA. Historical data available via FINRA's website. Academic access through WRDS (Wharton Research Data Services). Real-time TRACE feed available from FINRA for a fee (modest by market data standards — hundreds to low thousands per month).

**Access method:** Delayed data (end-of-day or 15-minute delay) available for free via FINRA's Market Data Center or through FINRA's bond search tool. Historical bulk downloads available. Python access via `finra-api` or direct HTTP requests to FINRA's TRACE data endpoints.

**Value for credit macro analysis:** Moderate to high. TRACE data allows you to build your own credit spread indices, monitor trading volume and liquidity in the corporate bond market, and detect stress in specific sectors or maturity segments before it shows up in aggregate indices. The volume data is particularly valuable — spikes in trading volume in HY bonds often precede spread moves.

**Practical approach:** Download daily TRACE data (free, delayed). Aggregate into sector-level spread and volume metrics. Use as a complement to the ICE BofA OAS from FRED — TRACE gives you granularity that aggregate indices hide.

**Recommendation:** Must-have. Free (delayed) data that directly fills the credit-specific gap in the current stack. Budget 2-3 days of development time for data processing and aggregation.

---

#### ICE Data Services

**What it provides:** ICE produces the standard credit spread indices used by the market (ICE BofA OAS indices, including HY, IG, and sub-indices by rating and sector). Also provides end-of-day bond pricing, evaluated prices for illiquid bonds, CDS data, and reference data.

**Cost:** ICE BofA OAS indices are freely available through FRED (with 1-day delay). Full ICE Data Services subscription for granular bond-level pricing, CDS curves, and real-time index values: enterprise pricing, typically $10,000-$50,000+/year depending on data scope.

**Value for credit macro analysis:** We already get the headline indices for free via FRED. The paid service adds granularity (sub-indices by sector, rating, maturity) and real-time values. For daily/weekly credit macro signals, the free FRED data is likely sufficient. The paid service becomes valuable only if you need intraday spread movements or very granular sector decomposition.

**Recommendation:** Skip the paid service for now. The free ICE BofA indices via FRED, supplemented by TRACE-derived metrics, cover the credit spread monitoring needs adequately.

---

#### Markit / IHS Markit (now S&P Global) — CDS Data

**What it provides:** The standard source for CDS (Credit Default Swap) pricing. Markit composites are the reference prices used by dealers and risk systems. Provides single-name CDS, CDS index (CDX, iTraxx) levels, and CDS-implied credit curves. Also provides loan-level CLO data and leveraged finance analytics.

**Cost:** Enterprise pricing only. Typically $20,000-$100,000+/year depending on data scope. CDS data specifically: ~$15,000-$30,000/year for basic coverage.

**Value for credit macro analysis:** CDS spreads are a cleaner measure of credit risk than bond spreads (no funding/liquidity noise). CDX.NA.HY and CDX.NA.IG indices are the most actively traded credit instruments and the best real-time gauge of credit market sentiment. However, CDX index levels are partially available through other channels — Bloomberg provides them, and rough proxies can be derived from credit ETF prices.

**Practical workaround:** Use CDX-tracking ETFs (like the infrequently traded but available credit index ETFs) or derive implied CDS from HYG/LQD price movements. This is imprecise but free.

**Recommendation:** Skip unless operating at institutional scale. The cost is high and the incremental value over bond spread indices + ETF proxies is moderate for a macro-level signal system.

---

#### LCD / PitchBook Leveraged Commentary & Data

**What it provides:** Comprehensive data on the leveraged finance market — leveraged loans, high yield bonds, CLOs. Covers new issue volumes, pricing, terms (covenants, leverage multiples), and market technicals (fund flows, CLO issuance). LCD's weekly/monthly reports are the standard reference for leveraged credit market conditions.

**Cost:** Bundled with PitchBook. PitchBook subscription: ~$20,000-$40,000+/year per seat. Some LCD data available through S&P Capital IQ.

**Value for credit macro analysis:** High for the "liquidity/refinancing environment" and "credit market regime" tracking. New issue volumes, covenant quality trends, and CLO formation rates are leading indicators of credit cycle positioning. This data is very hard to replicate from free sources.

**Practical workaround:** Monitor new issue volumes qualitatively through free sources (trade press like Leveraged Loan Insights, Reuters LPC articles). Use FRED's HY OAS + ETF flows as proxy indicators for credit market appetite.

**Recommendation:** Nice-to-have, but expensive. The qualitative workaround (monitoring trade press + using spread/flow proxies) is adequate for macro-level signals. Consider only if the system specifically needs to track leveraged loan market dynamics.

---

### Alternative Data

#### Satellite and Shipping Data (for Commodity Signals)

**What it provides:** Satellite imagery of oil storage (tank farm fill levels), shipping data (tanker tracking via AIS), port congestion metrics, and industrial activity indicators. Providers include Orbital Insight, Kayrros, Kpler (shipping/commodities), and Spire (maritime AIS data).

**Cost:** Typically $5,000-$50,000+/month for institutional feeds. Some limited free/cheap sources exist (MarineTraffic for basic vessel tracking, free satellite imagery from Sentinel/Landsat).

**Value for credit macro analysis:** Niche but potentially high-value for commodity shock detection. Oil storage levels and tanker movements can signal supply disruptions before they hit official data. However, this is only relevant for the commodity/oil shock layer of the signal system, and the cost is very high relative to simply monitoring oil futures prices and EIA inventory reports (available free from EIA's website).

**Recommendation:** Skip. Oil futures prices, EIA inventories (free), and Baker Hughes rig counts (free) provide adequate commodity shock signals for a macro-level system. Satellite data is for commodity-specialist funds.

---

#### Google Trends

**What it provides:** Search interest over time for any query. Normalized 0-100 scale, available at weekly or daily granularity. Can compare multiple terms and filter by geography.

**Cost:** Free. Accessible via `pytrends` Python library (unofficial, can break) or manual download.

**Value for credit macro analysis:** Limited but worth monitoring a few key terms as sentiment/attention proxies. Useful queries: "recession" (consumer anxiety), "layoffs" (labor market sentiment), "inflation" (public awareness of price pressures), "bank run" (financial stress tail risk). Spikes in these terms have historically preceded or coincided with credit spread widening.

**Practical approach:** Track 5-10 macro-relevant search terms weekly. Use as a secondary/confirming indicator, not a primary signal. The data is noisy and subject to seasonal patterns and news-cycle effects.

**Recommendation:** Use selectively. Free and easy to integrate. Worth the small development effort as an ambient sentiment indicator. Do not over-weight — the signal is weak and lagging for most credit-relevant events.

---

#### Reddit and Social Sentiment

**What it provides:** Reddit API provides access to posts and comments from financial subreddits (r/wallstreetbets, r/investing, r/economics, r/bonds). Can track discussion volume and sentiment around macro/credit topics. Other platforms (StockTwits, Seeking Alpha comments) offer similar retail sentiment data.

**Cost:** Reddit API: free tier available (100 requests/minute for OAuth). Structured social sentiment feeds from aggregators (e.g., Quiver Quantitative, SwaggyStocks): free to $50/month.

**Value for credit macro analysis:** Very low. Reddit/retail social sentiment is equity-focused and largely irrelevant for credit markets. Credit spreads are driven by institutional flows and macro fundamentals, not retail sentiment. The exceptions (March 2020 panic, regional bank stress in March 2023) are events where the information was already fully reflected in market prices and professional news feeds.

**Recommendation:** Skip. Not worth the development time for a credit-focused system.

---

## Recommended Upgrade Path

Ordered by value/cost ratio for credit-focused macro signal generation. Implement in this sequence as the system matures:

### Phase 1 — Immediate (Free, 1-2 weeks of development)

These should be integrated now. All are free.

| Source | Purpose | Development effort |
|--------|---------|-------------------|
| Fed/ECB RSS feeds | Central bank narrative tracking | 2-3 days |
| LLM extraction pipeline | Structured sentiment from free news | 3-5 days |
| FINRA TRACE (delayed) | Granular credit market data | 2-3 days |
| GDELT (filtered) | Geopolitical shock detection | 1-2 days |
| Google Trends (5-10 terms) | Ambient sentiment monitoring | 0.5 days |

**Monthly cost:** $5-$30 (LLM API fees only)

### Phase 2 — Early Growth ($100-500/month)

Add when the system is generating consistent signals and you want to improve coverage and reduce fragility.

| Source | Purpose | Approximate cost |
|--------|---------|-----------------|
| NewsAPI.org Developer | Broader news coverage for LLM pipeline | $449/month |
| Quandl premium datasets (selective) | Continuous futures, supplemental macro | $30-$100/month |
| Polygon.io or Tiingo | Backup market data (reduce yfinance dependency) | $29-$99/month |

**Monthly cost:** $500-$650

### Phase 3 — Institutional Growth ($2,000-$5,000/month)

Add when operating in an institutional context or managing meaningful capital against credit signals.

| Source | Purpose | Approximate cost |
|--------|---------|-----------------|
| Refinitiv Eikon (mid-tier) | Professional market data + Reuters News API | ~$1,200-$1,800/month |
| ICE Data Services (sub-indices) | Granular credit spread decomposition | ~$800-$1,500/month |
| FINRA TRACE (real-time) | Real-time bond market monitoring | ~$200-$500/month |

**Monthly cost:** $2,200-$3,800

### Phase 4 — Full Institutional ($10,000+/month)

Only relevant if running a credit fund or institutional credit desk.

| Source | Purpose | Approximate cost |
|--------|---------|-----------------|
| Bloomberg Terminal or B-PIPE | Comprehensive credit market data | $2,000-$10,000/month |
| Markit CDS data | CDS curves and credit derivatives | $1,500-$3,000/month |
| PitchBook/LCD | Leveraged loan and CLO market data | $2,000-$3,500/month |
| RavenPack | Institutional-grade sentiment data | $2,000-$5,000/month |

**Monthly cost:** $7,500-$21,500

---

### Key Takeaway

The free stack (FRED + yfinance + central bank RSS + LLM narrative extraction + FINRA TRACE delayed + GDELT) covers roughly 75-80% of what a credit macro signal system needs. The single biggest gap is not data availability — it is structured narrative extraction from news, and the LLM approach closes that gap at near-zero cost. The first dollar spent on paid data should go toward reducing yfinance dependency (a reliability risk, not a coverage risk) and broadening news input for the LLM pipeline. Bloomberg and other institutional platforms are worth the cost only at institutional scale.

---

## Signal Quality Assessment

Not all available data series carry useful information for macro-credit analysis. This section documents which commonly referenced signals are noise, lagging, or misleading — to avoid wasting pipeline complexity on them.

### Fund Flows (EPFR, ICI Weekly)

**Verdict: Do not use.** Fund flow data is lagged momentum. By the time weekly flow reports are published, the price move that caused the flows has already happened. Outflows follow spread widening; inflows follow tightening. The academic literature (Goldstein et al.) treats flows as a predictor, but in practice the signal is coincident or lagging. For a system producing forward-looking analysis, flows tell you what already happened.

### ETF NAV Premium/Discount

**Verdict: Do not use for macro signals.** In normal markets, the ETF-NAV basis is driven by authorized participant mechanics, creation/redemption basket dynamics, and intraday supply/demand — none of which are macro signals. The March 2020 discounts exceeding 5% were genuinely informative (BIS Bulletin 6 confirmed ETF prices led bond NAVs), but that's a once-in-a-decade event. In the other 99.9% of trading days, this is microstructure noise.

### SOFR vs Fed Funds Spread

**Verdict: Do not add to daily pipeline.** SOFR tracks the effective fed funds rate within a few basis points in normal conditions. The spread is informative only during repo market stress episodes (September 2019: 700bp intraday range), which are rare and immediately obvious from VIX and news. Adding SOFR to the daily snapshot adds a data series that is flat almost every day. Note: SOFR is the benchmark for floating-rate leveraged loans, so it matters for all-in borrowing cost calculations — but fed funds is an adequate proxy for the regime classifier.

### General Principle

Before adding a data series to the pipeline, ask: **does this tell me something I don't already know from the existing snapshot?** Many series that appear in academic papers and reference documents are diagnostic in hindsight (useful for post-mortem analysis of episodes) but not useful for real-time regime classification or narrative detection. The snapshot already covers rates, credit spreads, volatility, equities, commodities, FX, and labor — adding more series should be justified by genuine marginal information, not theoretical completeness.
