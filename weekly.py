"""음성공판장 한우 경락가격과 주간(월~금) 평균을 다봄에서 받아 data/weekly.json에 저장한다.

- 한우: 농협음성, 거세·암, '결함·도태권고우 제외' 기준(다봄 화면 기본값), 원/kg(두수).
- 주간 평균: 다봄에서 월~금 기간으로 조회한 값 그대로(두수 가중평균). 제주돼지도 같은 방식.
"""
import datetime as dt
import json
import re
import time
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

OUT = Path(__file__).resolve().parent / "data" / "weekly.json"
BASE = "https://www.ekapepia.com/v3/price/auction/period/{kind}/auctionPrice.do?searchStartDate={s}&searchEndDate={e}"
COW = "&searchCondition=1&searchCondition1={sex}&searchCondition2=1&searchGubn=2"
PIG = "&searchCondition=2&searchCondition1=&searchCondition2=4"
SEX = {"steer": "3", "cow": "1"}
WEEKS, DAYS = 8, 10  # 보관할 주 수, 경매일 수


def rows(url):
    """첫 번째 표의 행들을 글자만 뽑아 돌려준다."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            html = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(10)
    table = re.search(r"<table.*?</table>", html, re.S)
    if not table:
        raise OSError("다봄 화면에서 표를 찾지 못함")
    return [[re.sub(r"<[^>]+>|\s|&nbsp;", "", c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", table.group(0), re.S)]


def cell(s):
    m = re.match(r"([\d,]+)\(([\d,]+)\)", s)
    return [int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))] if m else None


def cow(s, e, sex):
    """{'등외제외': [가격, 두수], '1++A': [...], ...}. 음성공판장 경매가 없으면 None"""
    t = rows(BASE.format(kind="cow", s=s, e=e) + COW.format(sex=SEX[sex]))
    col = t[1].index("농협음성") + 2  # 둘째 머리줄은 '품목'·'전국' 두 칸이 없다
    out = {r[0]: cell(r[col]) for r in t[2:] if len(r) > col and r[0] != "평균" and cell(r[col])}
    return out if "등외제외" in out else None


def hanwoo(s, e):
    got = {k: v for k in SEX if (v := cow(s, e, k))}
    return got or None


def pig(s, e):
    for c in rows(BASE.format(kind="pig", s=s, e=e) + PIG):
        if len(c) >= 13 and c[0] == "등외제외":
            out = {k: cell(c[i]) for k, i in (("black", 9), ("white", 5), ("total", 1))}
            return out if out["total"] else None
    return None


def update():
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"days": {}, "weeks": {}}
    days, weeks = dict(old["days"]), dict(old["weeks"])
    today = dt.datetime.now(ZoneInfo("Asia/Seoul")).date()

    # 최근 7일은 다시 받는다(다음 날 10시까지 값이 바뀜). 처음 실행이면 3주를 채운다.
    for i in range(6 if days else 20, -1, -1):
        d = today - dt.timedelta(days=i)
        if d.weekday() < 6:
            v = hanwoo(d.isoformat(), d.isoformat())
            if v:
                days[d.isoformat()] = v
            time.sleep(1)

    monday = today - dt.timedelta(days=today.weekday())
    for i in range(WEEKS):
        s = monday - dt.timedelta(weeks=i)
        key = s.isoformat()
        if i > 2 and key in weeks:  # 지난 지 오래된 주는 그대로 둔다
            continue
        e = min(s + dt.timedelta(days=4), today)
        if e < s:
            continue
        h, p = hanwoo(key, e.isoformat()), pig(key, e.isoformat())
        if h or p:
            weeks[key] = {"hanwoo": h, "pig": p}
        time.sleep(1)

    new = {"days": dict(sorted(days.items())[-DAYS:]), "weeks": dict(sorted(weeks.items())[-WEEKS:])}
    if new != old:
        OUT.write_text(json.dumps(new, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
                       encoding="utf-8", newline="\n")
    print(f"주간·한우: 한우 마지막 {max(new['days'], default='-')}, 주 {len(new['weeks'])}개", flush=True)


if __name__ == "__main__":
    update()
