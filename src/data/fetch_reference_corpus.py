"""
Fetch raw source documents for the reference corpus.

Downloads freely-available papers, speeches, and reports from central banks,
BIS, and other institutional sources. Saves raw extracted text to
docs/reference/raw/{id}.txt for later distillation into structured YAML.

Usage:
    # Fetch from web sources
    conda run -n macro-analyst python src/data/fetch_reference_corpus.py
    conda run -n macro-analyst python src/data/fetch_reference_corpus.py --ids fed_monetary_transmission bis_credit_gap
    conda run -n macro-analyst python src/data/fetch_reference_corpus.py --category frameworks

    # Convert PDFs to text (drop PDFs into docs/reference/pdfs/)
    conda run -n macro-analyst python src/data/fetch_reference_corpus.py --from-pdf
    conda run -n macro-analyst python src/data/fetch_reference_corpus.py --from-pdf --pdf-dir /path/to/pdfs
"""

import argparse
import json
import time
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
RAW_DIR = PROJECT_ROOT / "docs" / "reference" / "raw"
PDF_DIR = RAW_DIR / "pdfs"
HTML_DIR = RAW_DIR / "htmls"
MANIFEST_PATH = RAW_DIR / "manifest.json"

FILENAME_TO_SOURCE_ID = {
    "adrian_shin_liquidity_and_leverage_sr328_2010": "adrian_shin_liquidity",
    "adrian_boyarchenko_giannone_vulnerable_growth_sr794_2017": "vulnerable_growth",
    "gilchrist_zakrajsek_credit_spreads_business_cycle_fluctuations_2011_nber": "gilchrist_zakrajsek_credit_spreads",
    "brave_butters_monitoring_financial_stability_fci_approach_2011": "fed_financial_conditions_index",
    "aramonte_avalos_recent_distress_corporate_bond_markets_bis_bulletin_6_2020": "covid_bis_leverage_spirals",
    "chen_muir_haddad_moreira_crises_corporate_bond_market_government_response_2020": "fed_corporate_bond_market_2020",
    "ajello_et_al_new_index_us_financial_conditions_2023": "ajello_financial_conditions_index",
    "sarisoy_elevated_option_implied_interest_rate_volatility_downside_risks_2023": "sarisoy_rates_vol_downside_risk",
    "kimble_seay_bank_leverage_interest_rate_risk_runnable_funding_2024": "kimble_seay_bank_leverage_svb",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

TIMEOUT = 30


@dataclass
class Source:
    id: str
    title: str
    category: str
    url: str
    source_org: str
    pdf: bool = False
    notes: str = ""
    extra_urls: list[str] = field(default_factory=list)


SOURCES = [
    # ── Frameworks ──────────────────────────────────────────────────────
    Source(
        id="fed_monetary_transmission",
        title="The Federal Reserve's Framework for Monetary Policy Transmission",
        category="frameworks",
        url="https://www.federalreserve.gov/monetarypolicy/2020-02-mpr-summary.htm",
        source_org="Federal Reserve",
        extra_urls=["https://www.federalreserve.gov/monetarypolicy/2020-02-mpr-part2.htm"],
    ),
    Source(
        id="bis_credit_gap",
        title="The credit-to-GDP gap and countercyclical capital buffers",
        category="frameworks",
        url="https://www.bis.org/publ/qtrpdf/r_qt1009h.htm",
        source_org="BIS",
    ),
    Source(
        id="bis_dollar_funding",
        title="Dollar funding and global dollar credit (Shin speech)",
        category="frameworks",
        url="https://www.bis.org/speeches/sp191105a.htm",
        source_org="BIS",
        notes="Shin Nov 2019 speech on dollar and global capital flows. Original sp190606 was 404.",
        extra_urls=["https://www.bis.org/publ/work483.htm"],
    ),
    Source(
        id="gilchrist_zakrajsek_credit_spreads",
        title="Credit Spreads and Business Cycle Fluctuations (Fed WP version)",
        category="frameworks",
        url="https://www.federalreserve.gov/pubs/feds/2012/201201/201201pap.pdf",
        source_org="Federal Reserve / Gilchrist & Zakrajšek",
        pdf=True,
        notes="Fed working paper version of the AER 2012 paper",
    ),
    Source(
        id="adrian_shin_liquidity",
        title="Liquidity and Leverage (NY Fed Staff Report)",
        category="frameworks",
        url="https://www.newyorkfed.org/research/staff_reports/sr328",
        source_org="NY Fed / Adrian & Shin",
        notes="Staff report version of the JFI 2010 paper",
    ),
    Source(
        id="fed_financial_conditions_index",
        title="Financial Conditions Indexes: A Fresh Look after the Financial Crisis",
        category="frameworks",
        url="https://www.chicagofed.org/publications/working-papers/2011/2011-22",
        source_org="Chicago Fed",
        notes="Brave & Butters. Site blocks automated access (403). Manual PDF download needed.",
    ),
    Source(
        id="vulnerable_growth",
        title="Vulnerable Growth (Adrian, Boyarchenko, Giannone)",
        category="frameworks",
        url="https://www.newyorkfed.org/research/staff_reports/sr794",
        source_org="NY Fed",
        notes="Staff report version of AER 2019 paper. Financial conditions predict GDP left tail.",
    ),

    # ── Episodes ────────────────────────────────────────────────────────
    Source(
        id="covid_fed_emergency_actions",
        title="Federal Reserve COVID-19 Emergency Lending Facilities",
        category="episodes",
        url="https://www.federalreserve.gov/funding-credit-liquidity-and-loan-facilities.htm",
        source_org="Federal Reserve",
    ),
    Source(
        id="covid_bis_leverage_spirals",
        title="BIS Bulletin No. 6: Leverage and margin spirals in fixed income",
        category="episodes",
        url="https://www.bis.org/publ/bisbull06.htm",
        source_org="BIS",
    ),
    Source(
        id="covid_bis_usd_funding_stress",
        title="BIS Bulletin No. 12: US dollar funding markets during the Covid-19 crisis",
        category="episodes",
        url="https://www.bis.org/publ/bisbull12.htm",
        source_org="BIS",
    ),
    Source(
        id="fed_financial_stability_2022_nov",
        title="Fed Financial Stability Report, November 2022",
        category="episodes",
        url="https://www.federalreserve.gov/publications/2022-november-financial-stability-report-overview.htm",
        source_org="Federal Reserve",
    ),
    Source(
        id="fed_financial_stability_2023_may",
        title="Fed Financial Stability Report, May 2023 (SVB aftermath)",
        category="episodes",
        url="https://www.federalreserve.gov/publications/2023-may-financial-stability-report-overview.htm",
        source_org="Federal Reserve",
    ),
    Source(
        id="bis_quarterly_2016_march",
        title="BIS Quarterly Review, March 2016: Uneasy calm gives way to turbulence",
        category="episodes",
        url="https://www.bis.org/publ/qtrpdf/r_qt1603.htm",
        source_org="BIS",
        notes="Covers 2015-16 energy/China scare",
    ),
    Source(
        id="taper_tantrum_liberty_street",
        title="Taper Tantrum or Taper Truths? (Liberty Street Economics)",
        category="episodes",
        url="https://libertystreeteconomics.newyorkfed.org/2014/03/the-sensitivity-of-long-term-interest-rates-a-tale-of-two-frequencies/",
        source_org="NY Fed",
        notes="Alternative Liberty Street post on rates sensitivity during taper episode",
    ),
    Source(
        id="bis_annual_2014_ch3",
        title="BIS 84th Annual Report, Chapter III: Financial markets buoyant",
        category="episodes",
        url="https://www.bis.org/publ/arpdf/ar2014e3.htm",
        source_org="BIS",
        notes="Covers 2013 taper tantrum context",
    ),
    Source(
        id="bis_repo_crisis_2019",
        title="BIS Quarterly Review Dec 2019: September stress in dollar repo markets",
        category="episodes",
        url="https://www.bis.org/publ/qtrpdf/r_qt1912v.htm",
        source_org="BIS",
    ),
    Source(
        id="fed_svb_report",
        title="Review of the Federal Reserve's Supervision of Silicon Valley Bank",
        category="episodes",
        url="https://www.federalreserve.gov/publications/review-of-the-federal-reserves-supervision-and-regulation-of-silicon-valley-bank.htm",
        source_org="Federal Reserve",
    ),

    # ── Central Banks ───────────────────────────────────────────────────
    Source(
        id="clarida_new_framework_2020",
        title="The Federal Reserve's New Framework: Context and Consequences",
        category="central_banks",
        url="https://www.federalreserve.gov/newsevents/speech/clarida20201116a.htm",
        source_org="Federal Reserve",
        notes="Clarida speech explaining FAIT (Flexible Average Inflation Targeting)",
    ),
    Source(
        id="fed_qt_plans_2022",
        title="Plans for Reducing the Size of the Federal Reserve's Balance Sheet",
        category="central_banks",
        url="https://www.federalreserve.gov/newsevents/pressreleases/monetary20220504b.htm",
        source_org="Federal Reserve",
    ),
    Source(
        id="fed_qt_plans_2024_slowdown",
        title="Plans for Slowing the Pace of Balance Sheet Runoff",
        category="central_banks",
        url="https://www.federalreserve.gov/newsevents/pressreleases/monetary20240501a.htm",
        source_org="Federal Reserve",
    ),
    Source(
        id="ecb_tpi_2022",
        title="ECB Transmission Protection Instrument (TPI) announcement",
        category="central_banks",
        url="https://www.ecb.europa.eu/press/pr/date/2022/html/ecb.pr220721~973e6e7273.en.html",
        source_org="ECB",
    ),
    Source(
        id="fomc_longer_run_goals",
        title="FOMC Statement on Longer-Run Goals and Monetary Policy Strategy",
        category="central_banks",
        url="https://www.federalreserve.gov/monetarypolicy/review-of-monetary-policy-strategy-tools-and-communications-statement-on-longer-run-goals-monetary-policy-strategy.htm",
        source_org="Federal Reserve",
        notes="The Fed's official mandate interpretation. Updated periodically.",
    ),
    Source(
        id="fomc_statement_latest_2025",
        title="FOMC Statement (most recent as of early 2025)",
        category="central_banks",
        url="https://www.federalreserve.gov/newsevents/pressreleases/monetary20250319a.htm",
        source_org="Federal Reserve",
        notes="Latest FOMC statement for phrase-matching against the decoder",
    ),
    Source(
        id="fed_beige_book_latest",
        title="Federal Reserve Beige Book (latest available)",
        category="central_banks",
        url="https://www.federalreserve.gov/monetarypolicy/beige-book-default.htm",
        source_org="Federal Reserve",
    ),

    # ── Market Mechanics ────────────────────────────────────────────────
    Source(
        id="sifma_us_corporate_bond_stats",
        title="SIFMA US Corporate Bond Market Statistics",
        category="market_mechanics",
        url="https://www.sifma.org/resources/research/us-corporate-bonds-statistics/",
        source_org="SIFMA",
        notes="Market size, issuance, and trading volume data",
    ),
    Source(
        id="bao_ohara_volcker_rule",
        title="The Volcker Rule and Corporate Bond Market Making (Fed WP version)",
        category="market_mechanics",
        url="https://www.federalreserve.gov/econres/feds/files/2016102pap.pdf",
        source_org="Federal Reserve / Bao, O'Hara, Zhou",
        pdf=True,
        notes="How post-GFC regulation reduced dealer inventory and market liquidity",
    ),
    Source(
        id="fed_corporate_bond_market_2020",
        title="FEDS Notes: Corporate Bond Market Functioning During COVID-19",
        category="market_mechanics",
        url="https://www.federalreserve.gov/econres/notes/feds-notes/corporate-bond-market-developments-and-the-federal-reserves-covid-19-response-20250328.htm",
        source_org="Federal Reserve",
        notes="May need URL adjustment — FEDS Notes on COVID credit market dysfunction",
        extra_urls=[
            "https://www.federalreserve.gov/econres/notes/feds-notes/corporate-bond-market-developments-and-outlook-20210628.htm",
        ],
    ),
    Source(
        id="bis_etf_bond_markets",
        title="BIS: The implications of passive investing for securities markets",
        category="market_mechanics",
        url="https://www.bis.org/publ/qtrpdf/r_qt1803j.htm",
        source_org="BIS",
        notes="BIS QR March 2018: passive investing, ETF dynamics, bond market implications",
    ),
    Source(
        id="ajello_financial_conditions_index",
        title="A New Index to Measure U.S. Financial Conditions",
        category="frameworks",
        url="https://www.federalreserve.gov/econres/notes/feds-notes/a-new-index-to-measure-us-financial-conditions-20230623.htm",
        source_org="Federal Reserve / Ajello et al.",
        notes="FEDS Notes 2023. Newer FCI methodology than Brave-Butters. Directly relevant for STLFSI2 interpretation.",
    ),
    Source(
        id="sarisoy_rates_vol_downside_risk",
        title="Elevated Option-Implied Interest Rate Volatility and Downside Risks",
        category="frameworks",
        url="https://www.federalreserve.gov/econres/notes/feds-notes/elevated-option-implied-interest-rate-volatility-and-downside-risks-to-economic-activity-20230825.htm",
        source_org="Federal Reserve / Sarisoy et al.",
        notes="FEDS Notes 2023. MOVE index as predictor of economic downside risk. Complements Vulnerable Growth.",
    ),
    Source(
        id="kimble_seay_bank_leverage_svb",
        title="Bank Leverage, Interest Rate Risk, and Runnable Funding",
        category="market_mechanics",
        url="https://www.federalreserve.gov/econres/notes/feds-notes/the-interaction-of-bank-leverage-interest-rate-risk-and-runnable-funding-20240305.htm",
        source_org="Federal Reserve / Kimble & Seay",
        notes="FEDS Notes 2024. SVB-relevant: how bank leverage + rate risk + uninsured deposits interact.",
    ),
    Source(
        id="fed_clo_primer",
        title="FEDS Notes: CLOs and financial stability",
        category="market_mechanics",
        url="https://www.federalreserve.gov/econres/notes/feds-notes/what-happened-to-clos-and-what-could-happen-20240524.htm",
        source_org="Federal Reserve",
        notes="Fed analysis of CLO market structure and risks. URL approximate.",
        extra_urls=[
            "https://www.federalreserve.gov/econres/notes/feds-notes/the-clo-market-and-financial-stability-20221220.htm",
        ],
    ),
]


def fetch_page(url: str, timeout: int = TIMEOUT) -> requests.Response | None:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        resp.raise_for_status()
        return resp
    except requests.RequestException as e:
        print(f"    FAILED: {e}")
        return None


def extract_text_from_html(html: str, url: str) -> str:
    soup = BeautifulSoup(html, "html.parser")

    # Find the narrowest content container. Order matters:
    # 1. Try #content > .col-md-8 (Fed FEDS Notes: article body inside page shell)
    # 2. Standard semantic elements (main, article)
    # 3. Bootstrap column layout (col-md-8)
    # 4. Generic content div
    content_div = soup.find("div", {"id": re.compile(r"^(content|main|article)$", re.I)})
    nested_col = content_div.find("div", {"class": re.compile(r"col-md-8|col-lg-8")}) if content_div else None

    target = (
        nested_col
        or soup.find("main")
        or soup.find("article")
        or soup.find("div", {"class": re.compile(r"col-md-8|col-lg-8")})
        or content_div
        or soup.find("div", {"class": re.compile(r"feds-note")})
    )

    if not target:
        target = soup.body if soup.body else soup

    for tag in target(["script", "style", "nav", "noscript"]):
        tag.decompose()

    lines = []
    for element in target.descendants:
        if isinstance(element, str):
            text = element.strip()
            if text:
                lines.append(text)
        elif isinstance(element, Tag) and element.name in ("p", "h1", "h2", "h3", "h4", "li", "br", "tr"):
            lines.append("")

    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def try_fetch_source(source: Source) -> tuple[str, str | None]:
    """Try primary URL, then extra_urls. Returns (text, successful_url) or ("", None)."""
    urls_to_try = [source.url] + source.extra_urls

    for url in urls_to_try:
        print(f"  Trying: {url}")

        if source.pdf:
            print(f"    PDF — saving URL reference only (manual download needed)")
            return f"[PDF source — download manually]\nURL: {url}\nTitle: {source.title}\nSource: {source.source_org}", url

        resp = fetch_page(url)
        if resp is None:
            continue

        content_type = resp.headers.get("Content-Type", "")
        if "pdf" in content_type.lower():
            print(f"    Got PDF response — saving URL reference")
            return f"[PDF source — download manually]\nURL: {url}\nTitle: {source.title}\nSource: {source.source_org}", url

        text = extract_text_from_html(resp.text, url)

        if len(text) < 200:
            print(f"    Extracted only {len(text)} chars — may be a stub or redirect")
            continue

        return text, url

    return "", None


def load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        return json.loads(MANIFEST_PATH.read_text())
    return {}


def save_manifest(manifest: dict):
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2))


def run(ids: list[str] | None = None, category: str | None = None, force: bool = False):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()

    sources_to_fetch = SOURCES
    if ids:
        sources_to_fetch = [s for s in SOURCES if s.id in ids]
    if category:
        sources_to_fetch = [s for s in sources_to_fetch if s.category == category]

    succeeded = []
    failed = []

    for source in sources_to_fetch:
        out_path = RAW_DIR / f"{source.id}.txt"

        if out_path.exists() and not force:
            print(f"[SKIP] {source.id} — already fetched (use --force to re-fetch)")
            succeeded.append(source.id)
            continue

        print(f"[FETCH] {source.id}: {source.title}")
        text, successful_url = try_fetch_source(source)

        if not text:
            print(f"  FAILED — all URLs exhausted for {source.id}")
            failed.append(source.id)
            continue

        out_path.write_text(text, encoding="utf-8")
        char_count = len(text)
        print(f"  OK — {char_count:,} chars → {out_path.relative_to(PROJECT_ROOT)}")

        manifest[source.id] = {
            "title": source.title,
            "category": source.category,
            "source_org": source.source_org,
            "url": successful_url,
            "chars": char_count,
            "file": str(out_path.relative_to(PROJECT_ROOT)),
            "pdf_only": source.pdf,
        }
        succeeded.append(source.id)

        time.sleep(1.5)

    save_manifest(manifest)

    print("\n" + "=" * 60)
    print(f"RESULTS: {len(succeeded)} succeeded, {len(failed)} failed")
    if failed:
        print(f"FAILED IDs: {', '.join(failed)}")
    print(f"Manifest saved to {MANIFEST_PATH.relative_to(PROJECT_ROOT)}")


def resolve_source_id(file_stem: str) -> str:
    """Map a descriptive filename to a catalog source ID, or use as-is."""
    return FILENAME_TO_SOURCE_ID.get(file_stem, file_stem)


def extract_text_from_pdf(pdf_path: Path) -> str:
    """Extract text from a PDF using pymupdf. Returns cleaned text."""
    import fitz

    doc = fitz.open(pdf_path)
    pages = []

    for page_num, page in enumerate(doc):
        text = page.get_text("text")
        if text.strip():
            pages.append(f"--- Page {page_num + 1} ---\n{text.strip()}")

    doc.close()

    full_text = "\n\n".join(pages)
    full_text = re.sub(r"\n{3,}", "\n\n", full_text)
    return full_text


def extract_text_from_html_file(html_path: Path) -> str:
    """Extract text from a saved HTML file. Same logic as web-fetched HTML."""
    html = html_path.read_text(encoding="utf-8", errors="replace")
    return extract_text_from_html(html, str(html_path))


def run_local_conversion(
    source_dir: Path,
    file_glob: str,
    extract_fn,
    label: str,
    force: bool = False,
):
    """Shared logic for converting local files (PDF or HTML) to text."""
    if not source_dir.exists():
        source_dir.mkdir(parents=True, exist_ok=True)
        print(f"Created {label} directory: {source_dir}")
        print(f"Drop {label} files there and re-run with --from-{label}")
        return

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()
    files = sorted(source_dir.glob(file_glob))

    if not files:
        print(f"No {file_glob} files found in {source_dir}")
        return

    succeeded = []
    failed = []

    for file_path in files:
        source_id = resolve_source_id(file_path.stem)
        out_path = RAW_DIR / f"{source_id}.txt"

        if out_path.exists() and not force:
            existing_text = out_path.read_text(encoding="utf-8")
            if not existing_text.startswith("[PDF source") and not existing_text.startswith("Source: MANUAL"):
                print(f"[SKIP] {source_id} — already has content (use --force to overwrite)")
                succeeded.append(source_id)
                continue

        print(f"[{label.upper()}] {source_id} ← {file_path.name}")

        try:
            text = extract_fn(file_path)
        except Exception as e:
            print(f"  FAILED: {e}")
            failed.append(source_id)
            continue

        if len(text) < 100:
            print(f"  WARNING: only {len(text)} chars extracted — may be empty or malformed")
            failed.append(source_id)
            continue

        known_source = next((s for s in SOURCES if s.id == source_id), None)
        header_lines = [
            f"Source: {known_source.title if known_source else file_path.stem}",
            f"Organization: {known_source.source_org if known_source else 'Unknown'}",
            f"Extracted from: {file_path.name}",
            f"Characters: {len(text):,}",
            "",
        ]
        if label == "pdf":
            header_lines.insert(3, f"Pages: {text.count('--- Page ')}")

        full_output = "\n".join(header_lines) + "\n" + text

        out_path.write_text(full_output, encoding="utf-8")
        char_count = len(full_output)
        page_info = f", {text.count('--- Page ')} pages" if label == "pdf" else ""
        print(f"  OK — {char_count:,} chars{page_info} → {out_path.relative_to(PROJECT_ROOT)}")

        manifest[source_id] = {
            "title": known_source.title if known_source else file_path.stem,
            "category": known_source.category if known_source else "unknown",
            "source_org": known_source.source_org if known_source else "unknown",
            "url": known_source.url if known_source else "",
            "chars": char_count,
            "file": str(out_path.relative_to(PROJECT_ROOT)),
            "pdf_only": False,
            f"extracted_from_{label}": str(file_path.name),
        }
        succeeded.append(source_id)

    save_manifest(manifest)

    print("\n" + "=" * 60)
    print(f"{label.upper()} CONVERSION: {len(succeeded)} succeeded, {len(failed)} failed")
    if failed:
        print(f"FAILED: {', '.join(failed)}")
    print(f"Manifest updated at {MANIFEST_PATH.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch reference corpus source documents")
    parser.add_argument("--ids", nargs="+", help="Fetch only these source IDs")
    parser.add_argument("--category", help="Fetch only this category (frameworks, episodes, central_banks, market_mechanics)")
    parser.add_argument("--force", action="store_true", help="Re-fetch even if file exists")
    parser.add_argument("--list", action="store_true", help="List all available sources and exit")
    parser.add_argument("--from-pdf", action="store_true", help="Convert PDFs in raw/pdfs/ to text")
    parser.add_argument("--from-html", action="store_true", help="Convert HTML files in raw/htmls/ to text")
    parser.add_argument("--pdf-dir", type=Path, help="Custom PDF directory")
    parser.add_argument("--html-dir", type=Path, help="Custom HTML directory")
    args = parser.parse_args()

    if args.list:
        for s in SOURCES:
            source_id = s.id
            status = "EXISTS" if (RAW_DIR / f"{source_id}.txt").exists() else "MISSING"
            print(f"  [{status}] {s.category}/{source_id}: {s.title}")
        raise SystemExit(0)

    if args.from_pdf:
        run_local_conversion(
            source_dir=args.pdf_dir or PDF_DIR,
            file_glob="*.pdf",
            extract_fn=extract_text_from_pdf,
            label="pdf",
            force=args.force,
        )
    elif args.from_html:
        run_local_conversion(
            source_dir=args.html_dir or HTML_DIR,
            file_glob="*.html",
            extract_fn=extract_text_from_html_file,
            label="html",
            force=args.force,
        )
    else:
        run(ids=args.ids, category=args.category, force=args.force)
