"""다봄(ekapepia.com)에서 제주돼지 탕박 경락가격을 받아 data/auction.csv에 병합한다.

GitHub Actions가 경매일 저녁·다음 날 오전에 실행한다. 표준 라이브러리만 쓴다.
기준: 제주돼지 등급별 조회, 탕박, '등외제외' 행의 가격(두수). 열 1 전체, 5 일반돼지(백), 9 흑돼지.
최근 7일(한국 시각)과, CSV 마지막 날짜 이후 빠진 날을 모두 다시 받아 같은 날짜는 덮어쓴다.
정산가는 다루지 않는다.
"""
import csv
import datetime as dt
import re
import sys
import time
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

CSV = Path(__file__).resolve().parent / "data" / "auction.csv"
HEADER = ["date", "black_price", "black_heads", "total_price", "total_heads", "white_price", "white_heads"]
URL = ("https://www.ekapepia.com/v3/price/auction/period/pig/auctionPrice.do?searchStartDate={d}"
       "&searchEndDate={d}&searchCondition=2&searchCondition1=&searchCondition2=4")


def fetch(date):
    req = urllib.request.Request(URL.format(d=date), headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(10)
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        c = [re.sub(r"<[^>]+>|\s|&nbsp;", "", x) for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        if len(c) >= 13 and c[0] == "등외제외":
            def ph(s):
                m = re.match(r"([\d,]+)\(([\d,]+)\)", s)
                return (int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))) if m else (0, 0)
            b, a, w = ph(c[9]), ph(c[1]), ph(c[5])
            return None if not b[0] else [b[0], b[1], a[0], a[1], w[0], w[1]]
    return None


def main():
    rows = {}
    with CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows[r["date"]] = [r[k] for k in HEADER[1:]]
    today = dt.datetime.now(ZoneInfo("Asia/Seoul")).date()
    last = dt.date.fromisoformat(max(rows))
    start = min(today - dt.timedelta(days=6), last + dt.timedelta(days=1))
    got, failed = 0, []
    d = start
    while d <= today:
        try:
            v = fetch(d.isoformat())
            if v:
                rows[d.isoformat()] = [str(x) for x in v]
                got += 1
                print(d, *v)
        except OSError as e:
            failed.append(f"{d}: {e}")
        d += dt.timedelta(days=1)
        time.sleep(1)
    with CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEADER)
        for k in sorted(rows):
            w.writerow([k] + rows[k])
    print(f"받은 경매일 {got}, 마지막 {max(rows)}, 실패 {failed}")
    if failed and not got:
        sys.exit(1)


if __name__ == "__main__":
    main()
