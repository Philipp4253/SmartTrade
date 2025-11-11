import os
import random
import time
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, Tuple, List

from fastapi import FastAPI, HTTPException, Response, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

# --- App metadata ---
VERSION = "1.0.0"

def get_env_list(name: str, default: str) -> List[str]:
    raw = os.getenv(name, default)
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    return parts

# --- App setup ---
ALLOWED_ORIGINS = get_env_list(
    "CORS_ORIGINS",
    "http://127.0.0.1:8000,http://localhost:8000"
)

app = FastAPI(title="AI Trading Assistant", version=VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

# Serve static files
STATIC_DIR = os.path.join(os.path.dirname(__file__), "..", "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/")
def root():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))

# Optional favicon handler (prevents 404 noise)
@app.get("/favicon.ico")
def favicon():
    path = os.path.join(STATIC_DIR, "favicon.ico")
    if os.path.exists(path):
        return FileResponse(path)
    return Response(status_code=204)

# --- Models ---
class AnalyzeRequest(BaseModel):
    query: str
    symbol: Optional[str] = None

class AnalyzeResponse(BaseModel):
    advice: str
    sentiment: str
    score: float
    ts: str
    chart: Dict[str, Any]

# --- Symbol normalization ---
def normalize_symbol(sym: Optional[str]) -> Optional[str]:
    if not sym:
        return None
    s = sym.strip().upper()
    # Remove spaces and non-alnum except slash
    s = s.replace(" ", "")
    # Common formats: EUR/USD -> EURUSD, keep slash optionally
    s = s.replace("-", "")
    # If contains '/', also provide noslash form for comparisons
    if "/" in s:
        s_noslash = s.replace("/", "")
        return s_noslash  # canonical: no slash
    return s

# --- LLM Adapter ---
def call_llm(prompt: str) -> str:
    """
    Uses environment:
      LLM_PROVIDER=openai|mock
      OPENAI_API_KEY
      OPENAI_MODEL (default: gpt-4o-mini)
      OPENAI_BASE_URL (optional)
      OPENAI_TIMEOUT (seconds, default 15)
    Falls back to mock on any error.
    """
    provider = os.getenv("LLM_PROVIDER", "mock").lower()
    if provider != "openai":
        return (
            "High-level overview: The market shows mixed signals. "
            "Key focus on USD strength, watch for volatility around macro data. "
            "Consider tight risk management and confirm entries with momentum."
        )

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
    base_url = os.getenv("OPENAI_BASE_URL", "").strip() or "https://api.openai.com/v1"
    timeout = float(os.getenv("OPENAI_TIMEOUT", "15"))

    if not api_key:
        # No key -> fallback
        return (
            "LLM key not configured; providing generic, risk-aware guidance. "
            "Focus on key levels and event risk while avoiding overexposure."
        )

    # Minimal dependency approach: use requests to avoid SDK drift
    import requests

    url = f"{base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a cautious market assistant. Be concise and avoid promises."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 220,
    }

    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
        if resp.status_code != 200:
            raise RuntimeError(f"LLM HTTP {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        txt = data["choices"][0]["message"]["content"].strip()
        return txt
    except Exception as e:
        # Fallback safe text
        return (
            "Unable to retrieve live AI commentary at the moment. "
            "Use conservative positioning, monitor liquidity and news catalysts, "
            "and confirm entries with momentum and risk controls."
        )

# --- Basic sentiment & score from text (very simple heuristic) ---
POS_WORDS = {"bullish", "buy", "strength", "uptrend", "support", "breakout", "momentum", "rally"}
NEG_WORDS = {"bearish", "sell", "weakness", "downtrend", "resistance", "pullback", "selloff", "risk"}

def simple_sentiment(text: str) -> Tuple[str, float]:
    low = text.lower()
    pos = sum(w in low for w in POS_WORDS)
    neg = sum(w in low for w in NEG_WORDS)
    score = 0.5
    if pos + neg:
        score = max(0.0, min(1.0, 0.5 + (pos - neg) / (2 * (pos + neg) + 0.01)))
    sentiment = "Neutral"
    if score > 0.58:
        sentiment = "Bullish"
    elif score < 0.42:
        sentiment = "Bearish"
    return sentiment, round(score, 2)

# --- Simulate chart data ---
def generate_chart_points(days: int = 30, base: float = 1.10) -> Dict[str, Any]:
    labels = []
    data = []
    price = base
    start = datetime.utcnow() - timedelta(days=days)
    for _ in range(days):
        start += timedelta(days=1)
        drift = random.uniform(-0.004, 0.004)
        price = round(max(0.1, price + drift), 5)
        labels.append(start.strftime("%b %d"))
        data.append(price)
    return {"labels": labels, "data": data}

# --- Advice template ---
def build_advice(query: str, llm_text: str, sentiment: str, score: float) -> str:
    return (
        f"Query: {query}\n\n"
        f"AI View: {llm_text}\n\n"
        f"Sentiment: {sentiment} ({int(score*100)}%)\n"
        f"Suggested Approach:\n"
        f"- Bias: {sentiment}; confirm with intraday momentum and key S/R.\n"
        f"- Risk: Use tight stops below/above last swing. Risk 0.25–0.5% per trade.\n"
        f"- Triggers: Breakout and retest; avoid low-liquidity periods.\n"
        f"- Always validate with your strategy and news calendar."
    )

# --- Metrics ---
START_TS = time.time()
METRICS = {
    "requests_total": 0,
    "analyze_total": 0,
    "errors_total": 0,
    "last_analyze_ms": 0.0,
}

@app.middleware("http")
async def count_requests(request: Request, call_next):
    METRICS["requests_total"] += 1
    try:
        return await call_next(request)
    except Exception:
        METRICS["errors_total"] += 1
        raise

# --- Routes ---
@app.get("/api/health")
def health():
    return {"status": "ok", "ts": datetime.utcnow().isoformat()}

@app.get("/api/version")
def version():
    uptime_s = int(time.time() - START_TS)
    return {"version": VERSION, "uptime_seconds": uptime_s}

@app.get("/api/metrics")
def metrics():
    # Simple JSON metrics for now
    out = dict(METRICS)
    out["uptime_seconds"] = int(time.time() - START_TS)
    out["version"] = VERSION
    return out

@app.post("/api/analyze", response_model=AnalyzeResponse)
def analyze(req: AnalyzeRequest):
    if not req.query or len(req.query.strip()) < 3:
        raise HTTPException(status_code=400, detail="Query too short")

    norm_symbol = normalize_symbol(req.symbol)
    prompt = (
        "You are an assistant for short market commentary. "
        "Be concise (3-4 sentences), avoid guarantees, focus on risk management. "
        f"User query: {req.query}\n"
        f"Symbol (normalized, optional): {norm_symbol or 'N/A'}"
    )
    t0 = time.time()
    llm_text = call_llm(prompt)
    METRICS["last_analyze_ms"] = round((time.time() - t0) * 1000.0, 2)
    METRICS["analyze_total"] += 1

    sentiment, score = simple_sentiment(llm_text + " " + req.query)
    base_price = 1.10 if (norm_symbol or "") in ("EURUSD",) else 100.0
    chart = generate_chart_points(days=30, base=base_price)
    advice = build_advice(req.query, llm_text, sentiment, score)
    return AnalyzeResponse(
        advice=advice,
        sentiment=sentiment,
        score=score,
        ts=datetime.utcnow().isoformat(),
        chart=chart,
    )

# Run with: uvicorn backend.main:app --reload --port 8000