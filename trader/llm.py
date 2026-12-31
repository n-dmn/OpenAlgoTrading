"""Optional LLM review of a signal. It can only veto: it never picks, sizes or sells.

LLM_PROVIDER is "none" (default), "anthropic" or "ollama". LLM_MODEL names the model.
Any error or unclear answer counts as a veto.
"""
import json
import urllib.request

SYSTEM = (
    "You review one swing-trade signal for an NSE cash equity. Code has already sized it and "
    "set the stop and target. Veto it only for a concrete problem visible in the data given, "
    "such as a blow-off move, heavy selling volume or a stop inside ordinary daily noise. "
    'Answer with JSON only: {"approve": true or false, "reason": "one sentence"}.'
)


def prompt(symbol, sector, setup, price, candles):
    return json.dumps({
        "symbol": symbol, "sector": sector, "setup": setup.kind, "note": setup.note,
        "price": price, "trigger": round(setup.entry, 2), "stop": round(setup.stop, 2),
        "target": round(setup.target, 2),
        "daily_candles_date_o_h_l_c_v": [list(c) for c in candles[-40:]],
    })


def verdict(text):
    """(approve, reason) from the model's text."""
    try:
        found = json.loads(text[text.index("{"):text.rindex("}") + 1])
        return found["approve"] is True, str(found.get("reason", ""))[:300]
    except (ValueError, KeyError, TypeError, AttributeError):
        return False, "unreadable answer from the model"


def _post(url, body, headers):
    req = urllib.request.Request(url, json.dumps(body).encode(),
                                 {"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)


def review(env, user_text):
    provider = env.get("LLM_PROVIDER", "none").lower()
    if provider == "none":
        return True, "no model review configured"
    try:
        if provider == "anthropic":
            answer = _post(
                "https://api.anthropic.com/v1/messages",
                {"model": env["LLM_MODEL"], "max_tokens": 4000, "system": SYSTEM,
                 "messages": [{"role": "user", "content": user_text}]},
                {"x-api-key": env["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
            return verdict("".join(b["text"] for b in answer["content"] if b["type"] == "text"))
        if provider == "ollama":
            answer = _post(
                env.get("OLLAMA_URL", "http://host.docker.internal:11434") + "/api/chat",
                {"model": env["LLM_MODEL"], "stream": False, "format": "json",
                 "messages": [{"role": "system", "content": SYSTEM},
                              {"role": "user", "content": user_text}]}, {})
            return verdict(answer["message"]["content"])
        return False, f"unknown LLM_PROVIDER {provider}"
    except Exception as e:  # any failure here must block the buy, not stop the runner
        return False, f"model review failed: {type(e).__name__}"
