#!/usr/bin/env python3
"""곡소리샘 데이터 수집기.

한국 주요 종목의 시세(Yahoo Finance)와 네이버 증권 종목토론방 최신 글(공개 목록)을
1종목씩 순차적으로 조회해 data/goksori.json 을 만든다.

원칙
- 외부 요청은 종목 단위로 순차 처리하고 사이에 딜레이를 둔다.
- 어떤 요청이 실패해도 스크립트는 죽지 않는다. 실패한 종목은 이전 값(있다면)을 유지하고,
  글을 못 읽은 종목은 시세만으로 점수를 낸다.
- 표준 라이브러리만 사용한다(설치 없이 GitHub Actions 에서 바로 실행).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUT_PATH = DATA_DIR / "goksori.json"
KEYWORDS_PATH = DATA_DIR / "keywords.json"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

NAVER_POSTS = "https://stock.naver.com/api/community/discussion/posts"
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"

# (종목코드, 표시 이름, 야후 심볼)
STOCKS = [
    ("005930", "삼성전자", "005930.KS"),
    ("000660", "SK하이닉스", "000660.KS"),
    ("373220", "LG에너지솔루션", "373220.KS"),
    ("207940", "삼성바이오로직스", "207940.KS"),
    ("005380", "현대차", "005380.KS"),
    ("000270", "기아", "000270.KS"),
    ("035420", "NAVER", "035420.KS"),
    ("035720", "카카오", "035720.KS"),
    ("012450", "한화에어로스페이스", "012450.KS"),
    ("034020", "두산에너빌리티", "034020.KS"),
    ("068270", "셀트리온", "068270.KS"),
    ("005490", "POSCO홀딩스", "005490.KS"),
    ("006400", "삼성SDI", "006400.KS"),
    ("051910", "LG화학", "051910.KS"),
    ("105560", "KB금융", "105560.KS"),
    ("055550", "신한지주", "055550.KS"),
    ("012330", "현대모비스", "012330.KS"),
    ("352820", "하이브", "352820.KS"),
    ("259960", "크래프톤", "259960.KS"),
    ("086520", "에코프로", "086520.KQ"),
]

INDICES = [("^KS11", "코스피"), ("^KQ11", "코스닥")]

BANDS = [
    (25, "평온", "calm"),
    (45, "술렁", "restless"),
    (65, "비명", "scream"),
    (85, "패닉", "panic"),
    (101, "바닥 시그널", "bottom"),
]


# ---------------------------------------------------------------- utils


def now_kst() -> datetime:
    return datetime.now(KST)


def fetch(url: str, timeout: int = 15) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "application/json,text/html;q=0.9,*/*;q=0.8",
            "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.6",
            "Referer": "https://stock.naver.com/",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_json(url: str, timeout: int = 15):
    return json.loads(fetch(url, timeout=timeout).decode("utf-8", "replace"))


def band_of(score: int):
    for limit, label, key in BANDS:
        if score < limit:
            return label, key
    return BANDS[-1][1], BANDS[-1][2]


def clean(text: str, limit: int = 200) -> str:
    text = re.sub(r"<br\s*/?>", " ", text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


# ---------------------------------------------------------------- price


def read_price(symbol: str):
    """Yahoo Finance chart 의 일봉 종가 배열로 현재가/전일 종가/등락률을 읽는다.

    chartPreviousClose 는 조회 구간 시작 직전 종가라서 5일 전 값이 온다. 그래서 쓰지 않고
    일봉 종가를 직접 읽어 '오늘 봉의 직전 봉 종가'를 전일 종가로 삼는다.
    """
    url = YAHOO_CHART.format(symbol=urllib.parse.quote(symbol)) + "?range=1mo&interval=1d"
    data = fetch_json(url)
    result = (data.get("chart") or {}).get("result") or []
    if not result:
        return None
    meta = result[0].get("meta") or {}
    stamps = result[0].get("timestamp") or []
    closes = ((result[0].get("indicators") or {}).get("quote") or [{}])[0].get("close") or []

    bars = []
    for ts, close in zip(stamps, closes):
        if close is None:
            continue
        bars.append((datetime.fromtimestamp(ts, KST).date(), float(close)))
    if not bars:
        return None

    today = now_kst().date()
    price = meta.get("regularMarketPrice")
    price = float(price) if price is not None else bars[-1][1]

    prev = None
    if bars[-1][0] == today:
        # 장중: 오늘 봉이 이미 있으면 그 직전 봉이 전일 종가
        if len(bars) >= 2:
            prev = bars[-2][1]
    else:
        # 장 마감 뒤이거나 휴장일: 마지막 봉이 최근 종가
        price = bars[-1][1]
        if len(bars) >= 2:
            prev = bars[-2][1]

    change = (price - prev) / prev * 100.0 if prev else 0.0
    return {
        "price": price,
        "prev_close": prev,
        "change_pct": round(change, 2),
        "market_time": meta.get("regularMarketTime"),
        "day_high": meta.get("regularMarketDayHigh"),
        "day_low": meta.get("regularMarketDayLow"),
    }


def market_state(meta_times):
    """가장 최근 체결 시각으로 장중/마감 여부를 추정한다."""
    latest = max([t for t in meta_times if t] or [0])
    if not latest:
        return "unknown"
    dt = datetime.fromtimestamp(latest, KST)
    today = now_kst().date()
    if dt.date() != today:
        return "closed"
    minutes = dt.hour * 60 + dt.minute
    if 9 * 60 <= minutes <= 15 * 60 + 35:
        return "open"
    return "closed"


# ---------------------------------------------------------------- board


def read_posts(code: str, page_size: int = 30):
    """네이버 증권 종목토론방 최신 글(공개 목록)을 읽는다."""
    query = urllib.parse.urlencode(
        {
            "itemCode": code,
            "discussionType": "domesticStock",
            "isHolderOnly": "false",
            "excludesItemNews": "true",
            "isItemNewsOnly": "false",
            "pageSize": str(page_size),
        }
    )
    data = fetch_json(f"{NAVER_POSTS}?{query}")
    posts = data.get("posts") or []
    out = []
    for post in posts:
        title = clean(post.get("title") or "", 120)
        if not title:
            continue
        body = clean(post.get("contentSwReplaced") or post.get("contentSwReplacedButImg") or "")
        out.append(
            {
                "id": str(post.get("id") or ""),
                "title": title,
                "body": body[:160],
                "written_at": post.get("writtenAt") or "",
                "nickname": clean((post.get("writer") or {}).get("nickname") or "", 24),
            }
        )
    return out


# ---------------------------------------------------------------- scoring


def load_keywords():
    with KEYWORDS_PATH.open(encoding="utf-8") as fh:
        raw = json.load(fh)
    return {
        "fear": raw.get("fear", {}),
        "hope": raw.get("hope", {}),
        "resign": raw.get("resign", {}),
        "display_stop": set(raw.get("display_stop", [])),
    }


def count_family(text: str, table: dict) -> float:
    total = 0.0
    for word, weight in table.items():
        if word in text:
            total += float(weight) * max(1, text.count(word))
    return total


def pick_keywords(hits: dict, lex: dict, limit: int = 3):
    """보여 줄 대표 키워드. 무게가 큰 단어를 먼저, 화면에 의미 없는 말은 뺀다."""
    scores = []
    for family in ("fear", "hope", "resign"):
        table = lex.get(family, {})
        for word, count in hits[family].items():
            if word in lex.get("display_stop", set()):
                continue
            if len(word) < 2 or all(ch in "ㅋㅎ" for ch in word):
                continue
            scores.append((float(table.get(word, 1.0)) * count, count, word))
    scores.sort(key=lambda row: (-row[0], -row[1], row[2]))
    return [word for _, _, word in scores[:limit]]


def score_text(posts, lex):
    """종토방 글 묶음 -> 곡소리 점수 + 공포/희망/해탈 비율 + 대표 키워드."""
    fear = hope = resign = 0.0
    hits = {"fear": {}, "hope": {}, "resign": {}}
    for post in posts:
        text = f"{post['title']} {post.get('body','')}"
        for family in ("fear", "hope", "resign"):
            table = lex[family]
            for word, weight in table.items():
                if word in text:
                    hits[family][word] = hits[family].get(word, 0) + 1
        fear += count_family(text, lex["fear"])
        hope += count_family(text, lex["hope"])
        resign += count_family(text, lex["resign"])

    weighted_fear = fear + 0.6 * resign
    denom = weighted_fear + hope
    if denom <= 0:
        text_score = 50.0
    else:
        # 표본이 적을 때 중립(50)으로 당겨 주는 사전확률 k
        k = 4.0
        text_score = (100.0 * weighted_fear + 50.0 * k) / (denom + k)

    share_denom = fear + hope + resign
    if share_denom > 0:
        fear_pct = round(fear / share_denom * 100)
        resign_pct = round(resign / share_denom * 100)
        hope_pct = max(0, 100 - fear_pct - resign_pct)
    else:
        fear_pct, hope_pct, resign_pct = 0, 0, 0

    words = []
    for family in ("fear", "hope", "resign"):
        words.extend(hits[family].keys())
    keywords = pick_keywords(hits, lex)
    return {
        "text_score": round(text_score, 1),
        "fear_pct": fear_pct,
        "hope_pct": hope_pct,
        "resign_pct": resign_pct,
        "keywords": keywords,
        "hits": len(posts),
    }


def score_stock(change_pct: float, text: dict | None):
    clamped = max(-6.0, min(6.0, change_pct or 0.0))
    price_score = 50.0 - 8.0 * clamped
    if text is None:
        return int(round(max(0, min(100, price_score)))), price_score
    score = 0.45 * price_score + 0.55 * text["text_score"]
    return int(round(max(0, min(100, score)))), price_score


# ---------------------------------------------------------------- main


def load_previous():
    if not OUT_PATH.exists():
        return {}
    try:
        with OUT_PATH.open(encoding="utf-8") as fh:
            prev = json.load(fh)
        return {s["code"]: s for s in prev.get("stocks", []) if s.get("code")}
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] 이전 데이터를 읽지 못했습니다: {exc}", file=sys.stderr)
        return {}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(OUT_PATH))
    parser.add_argument("--delay", type=float, default=0.8, help="종목 간 대기(초)")
    parser.add_argument("--posts", type=int, default=30, help="종목당 읽을 글 수")
    parser.add_argument("--only-price", action="store_true", help="종토방은 건너뛰고 시세만")
    args = parser.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    lex = load_keywords()
    prev = load_previous()
    started = now_kst()

    index_quotes = {}
    for symbol, name in INDICES:
        try:
            quote = read_price(symbol)
            if quote:
                index_quotes[name] = {
                    "value": round(quote["price"], 2),
                    "change_pct": quote["change_pct"],
                }
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] 지수 {name} 조회 실패: {exc}", file=sys.stderr)
        time.sleep(random.uniform(0.3, 0.6))

    stocks = []
    times = []
    board_ok = 0
    for code, name, symbol in STOCKS:
        row = {"code": code, "name": name, "ticker": symbol}
        quote = None
        try:
            quote = read_price(symbol)
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] {name} 시세 실패: {exc}", file=sys.stderr)

        old = prev.get(code)
        if quote:
            row.update(
                {
                    "price": quote["price"],
                    "change_pct": quote["change_pct"],
                    "prev_close": quote["prev_close"],
                }
            )
            if quote.get("market_time"):
                times.append(quote["market_time"])
        elif old and old.get("price"):
            row.update(
                {
                    "price": old.get("price"),
                    "change_pct": old.get("change_pct"),
                    "prev_close": old.get("prev_close"),
                }
            )
            row["stale"] = True
        else:
            row.update({"price": None, "change_pct": 0.0, "prev_close": None})

        time.sleep(random.uniform(args.delay * 0.7, args.delay * 1.3))

        posts = []
        if not args.only_price:
            try:
                posts = read_posts(code, page_size=args.posts)
                board_ok += 1
            except Exception as exc:  # noqa: BLE001
                print(f"[warn] {name} 종토방 실패: {exc}", file=sys.stderr)
            time.sleep(random.uniform(args.delay * 0.7, args.delay * 1.3))

        if posts:
            text = score_text(posts, lex)
            if not text["keywords"] and old:
                text["keywords"] = old.get("keywords", [])
        elif old and old.get("fear_pct") is not None:
            text = None
            row["board_stale"] = True
        else:
            text = None

        score, price_score = score_stock(row.get("change_pct") or 0.0, text)
        row["goksori"] = score
        if text:
            row.update({k: text[k] for k in ("fear_pct", "hope_pct", "resign_pct", "keywords", "hits")})
        elif old:
            for key in ("fear_pct", "hope_pct", "resign_pct", "keywords", "hits"):
                if key in old:
                    row[key] = old[key]

        samples = posts[:3]
        if samples:
            row["samples"] = [
                {
                    "title": p["title"][:80],
                    "time": (p.get("written_at") or "")[11:16],
                    "url": f"https://stock.naver.com/domestic/stock/{code}/discussion/{p['id']}",
                }
                for p in samples
            ]
        elif old and old.get("samples"):
            row["samples"] = old["samples"]

        label, key = band_of(score)
        row["band"] = label
        row["band_key"] = key
        stocks.append(row)
        print(
            f"[ok] {name:14s} {row.get('change_pct'):>6}%  곡소리 {score:3d}  글 {row.get('hits', 0)}건"
        )

    scored = [s["goksori"] for s in stocks]
    market_index = int(round(sum(scored) / len(scored))) if scored else 0
    label, key = band_of(market_index)

    top = sorted(stocks, key=lambda s: -s["goksori"])[:3]
    downs = len([s for s in stocks if (s.get("change_pct") or 0) < 0])

    payload = {
        "generated_at": started.isoformat(timespec="seconds"),
        "updated_at": now_kst().isoformat(timespec="seconds"),
        "market_state": market_state(times),
        "market_index": market_index,
        "band": label,
        "band_key": key,
        "avg_change_pct": round(sum((s.get("change_pct") or 0) for s in stocks) / max(1, len(stocks)), 2),
        "down_count": downs,
        "total_count": len(stocks),
        "indices": index_quotes,
        "top": [{"code": s["code"], "name": s["name"], "goksori": s["goksori"], "change_pct": s.get("change_pct")} for s in top],
        "board_ok": board_ok,
        "stocks": stocks,
        "disclaimer": "커뮤니티 심리 참고용 지표입니다. 투자 권유가 아니며, 투자 판단과 책임은 본인에게 있습니다.",
    }

    with out_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)

    print(
        f"\n시장 곡소리 지수 {market_index} ({label}) · 하락 {downs}/{len(stocks)} · "
        f"종토방 수집 {board_ok}/{len(STOCKS)} · 저장 {out_path}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
