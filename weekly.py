"""음성공판장 한우 1++ No.9·8·7과 1+ 경락가격, 주간(월~금) 평균을 다봄에서 받아 data/weekly.json에 저장한다.

- 농협음성, 거세·암, '결함·도태권고우 제외' 기준(다봄 화면 기본값), 원/kg(두수).
- 다봄 '육질 등급별 조회' 값(육량 A·B·C 합산). No.는 근내지방도.
- 주간 평균: 다봄에서 월~금 기간으로 조회한 값 그대로(두수 가중평균).
"""
import datetime as dt
import json
import re
import time
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

OUT = Path(__file__).resolve().parent / "data" / "weekly.json"
BASE = "https://www.ekapepia.com/v3/price/auction/period/cow/auctionPrice.do?searchStartDate={s}&searchEndDate={e}"
COW = "&searchCondition=1&searchCondition1={sex}&searchCondition2=2&searchGubn=2"
SEX = {"steer": "3", "cow": "1"}
WEEKS, DAYS = 8, 10  # 보관할 주 수, 경매일 수


def tables(url):
    """화면의 표들을 [행][칸] 글자로 돌려준다."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            html = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(10)
    out = [[[re.sub(r"<[^>]+>|\s|&nbsp;", "", c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S)] for t in re.findall(r"<table.*?</table>", html, re.S)]
    if len(out) < 2:
        raise OSError("다봄 화면에서 표를 찾지 못함")
    return out


def cell(s):
    m = re.match(r"([\d,]+)\(([\d,]+)\)", s)
    return [int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))] if m else None


def cow(s, e, sex):
    """{'no9': [가격, 두수], 'no8': ..., 'no7': ..., '1+': ...}. 음성공판장 경매가 없으면 {}"""
    grade, fat = tables(BASE.format(s=s, e=e) + COW.format(sex=SEX[sex]))[:2]
    # 둘째 머리줄은 '품목'·'전국'(지방도 표는 '근내지방도'까지) 칸이 없다
    g, f = grade[1].index("농협음성") + 2, fat[1].index("농협음성") + 3
    out = {"no" + r[1]: cell(r[f]) for r in fat[2:] if len(r) > f and r[0] == "1++" and r[1] in ("9", "8", "7")}
    out.update({"1+": cell(r[g]) for r in grade[2:] if len(r) > g and r[0] == "1+"})
    return {k: v for k, v in out.items() if v}


def hanwoo(s, e):
    return {k: v for k in SEX if (v := cow(s, e, k))}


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
        h = hanwoo(key, e.isoformat())
        if h:
            weeks[key] = h
        time.sleep(1)

    new = {"days": dict(sorted(days.items())[-DAYS:]), "weeks": dict(sorted(weeks.items())[-WEEKS:])}
    if new != old:
        OUT.write_text(json.dumps(new, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
                       encoding="utf-8", newline="\n")
    print(f"주간·한우: 한우 마지막 {max(new['days'], default='-')}, 주 {len(new['weeks'])}개", flush=True)


if __name__ == "__main__":
    update()
