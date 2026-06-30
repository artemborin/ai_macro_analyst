FRED_SERIES = {
    "DGS2": "treasury_2y",
    "DGS5": "treasury_5y",
    "DGS10": "treasury_10y",
    "DGS30": "treasury_30y",
    "T10Y2Y": "yield_curve_10y2y",
    "T10Y3M": "yield_curve_10y3m",
    "DFF": "fed_funds_rate",
    "BAMLH0A0HYM2": "hy_oas",
    "BAMLC0A0CM": "ig_oas",
    "T5YIE": "breakeven_5y",
    "T10YIE": "breakeven_10y",
    "ICSA": "initial_claims",
    "CCSA": "continued_claims",
    "STLFSI4": "financial_stress_index",
}

YFINANCE_TICKERS = {
    "^VIX": "vix",
    "^GSPC": "sp500",
    "HYG": "hyg",
    "LQD": "lqd",
    "JNK": "jnk",
    "TLT": "tlt_20y_treasury",
    "SHY": "shy_1_3y_treasury",
    "CL=F": "oil_wti",
    "GC=F": "gold",
    "HG=F": "copper",
    "DX-Y.NYB": "dxy",
    "SPY": "spy",
    "XLF": "financials_etf",
    "XLE": "energy_etf",
    "EMB": "em_bonds_etf",
    "BKLN": "senior_loans_etf",
    "TIP": "tips_etf",
}

ECB_CISS_SERIES = {
    "D.U2.Z0Z.4F.EC.SS_CIN.IDX": "ciss_systemic_stress",
    "D.U2.Z0Z.4F.EC.SS_FIN.CON": "ciss_financial_stress",
    "D.U2.Z0Z.4F.EC.SS_BMN.CON": "ciss_bond_stress",
    "D.U2.Z0Z.4F.EC.SS_EMN.CON": "ciss_equity_stress",
    "D.U2.Z0Z.4F.EC.SS_CON.CON": "ciss_cross_correlation",
    "D.IT.Z0Z.4F.EC.SOV_CIN.IDX": "ciss_sovereign_italy",
    "D.DE.Z0Z.4F.EC.SOV_CIN.IDX": "ciss_sovereign_germany",
}

DELTA_WINDOWS = {
    "1d": 1,
    "1w": 5,
    "1m": 21,
}
