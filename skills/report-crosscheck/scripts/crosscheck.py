#!/usr/bin/env python3
"""보고서 교차검수기 (report-crosscheck)

입력: 보고서 본문(.hwpx 또는 PDF에서 뽑은 .txt), 선택으로 그래프 원천 xlsx
출력: 지적 목록 CSV(등급·검사·위치·본문값·근거값·수정안)와 요약

검사 항목(SKILL.md §3과 같은 번호)
  C1 차이 산술    「X%로 …(Y%)보다 Z%p 높/낮」의 Z와 방향           차단
  C2 순위 서술    「A가 X%로 가장 높…, B Y%, C Z% 순」의 내림차순     차단
  C3 본문↔표      본문 글머리의 소수 값이 같은 소절 표에 있는가      차단
  C4 그림↔표      그래프 xlsx '그림n' 값이 같은 소절 표·본문에 있는가 차단
  C5 참고치 해석  표본수 30 미만(*) 집단을 본문이 해석했는가         경고
  C6 번호 연속    표·그림 번호의 빠짐·중복                          차단
  C7 목차 형식    점선 앞뒤 공백 등 목차 줄 형식                    경고
  C8 유의성 표현  검정 근거 없는 「유의하게·뚜렷이·크게」 등        경고
  C9 극값 주장    「G에서 N점으로 가장 크게 증가」를 표 행 차이로 검산 차단
  (C1은 비율 차이를 %로 적은 단위 오류도 잡는다)
사용: python3 crosscheck.py 보고서.hwpx|.txt [--graph 그래프.xlsx] [--out 결과.csv]
"""
import argparse, csv, re, sys, zipfile
from collections import defaultdict
from xml.etree import ElementTree as ET

HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"
BLOCK, WARN = "차단", "경고"
ORIG = []  # 분리 뒤 줄 → 원 줄번호


# ---------- 입력 ----------
def _cell_text(el):
    return "".join(t.text or "" for t in el.iter(HP + "t")).strip()


def _walk(el, out):
    for ch in el:
        if ch.tag == HP + "tbl":
            for tr in ch.iter(HP + "tr"):
                out.append("\t".join(_cell_text(tc) for tc in tr.findall(HP + "tc")))
        elif ch.tag == HP + "p":
            own = []
            for run in ch:
                for sub in run:
                    if sub.tag == HP + "t":
                        own.append(sub.text or "")
            if own:
                out.append("".join(own))
            _walk(ch, out)
        else:
            _walk(ch, out)


def read_hwpx(path):
    z = zipfile.ZipFile(path)
    secs = sorted(n for n in z.namelist() if re.match(r"Contents/section\d+\.xml$", n))
    lines = []
    for n in secs:
        _walk(ET.fromstring(z.read(n)), lines)
    return lines


def read_text(path):
    if path.lower().endswith(".hwpx"):
        lines = read_hwpx(path)
    else:
        lines = open(path, encoding="utf-8").read().split("\n")
    # PDF 추출문의 마크다운 이스케이프 제거(2\) → 2), \~ → ~)
    lines = [re.sub(r"\\([^\w\s])", r"\1", l).rstrip() for l in lines]
    # 줄 중간에 붙은 캡션(「…나타남그림 3-1-19 …」)을 새 줄로 나눈다. 원 줄번호는 ORIG에 남긴다.
    out, ORIG[:] = [], []
    for i, l in enumerate(lines):
        parts = [l] if "···" in l else re.split(r"(?<=[^\s(\n])\s*(?=(?:표|그림)\s?\d+-\d+-\d+\s+[가-힣])", l)
        for part in parts:
            out.append(part)
            ORIG.append(i)
    return out


# ---------- 구조 ----------
CAP = re.compile(r"^(표|그림)\s*(\d+(?:-\d+){1,3})\s*(.*)")
SUBHEAD = re.compile(r"^(\d+\)|[가-하]\.|\d+\.)\s+\S")
NUM = re.compile(r"(?<![\d.])-?\d{1,3}(?:,\d{3})*(?:\.\d+)?(?![\d])")


def page_of(lines):
    """줄마다 쪽 번호를 붙인다(PDF 추출문의 단독 숫자 줄 기준, 없으면 None)."""
    pages, cur = [], None
    for l in lines:
        s = l.strip()
        pages.append(cur)
        if re.fullmatch(r"\d{1,3}", s):
            cur = int(s) + 1
    return pages


def units(lines):
    """소제목 단위로 나눈다: [(시작줄, 끝줄)]"""
    starts = [i for i, l in enumerate(lines) if SUBHEAD.match(l.strip()) and "·····" not in l]
    starts = [0] + starts + [len(lines)]
    return [(a, b) for a, b in zip(starts, starts[1:]) if b > a]


def nums_in(text):
    return [n.replace(",", "") for n in NUM.findall(text)]


def loc(i, pages):
    p = pages[i]
    return f"줄 {(ORIG[i] if i < len(ORIG) else i)+1}" + (f" · {p}쪽" if p else "")


# ---------- 검사 ----------
def c1_diff(lines, pages, F):
    pat = re.compile(r"(?<![\d.~])(-?\d+(?:\.\d+)?)%[로가이는은][^()%]{0,30}?\(\s*(-?\d+(?:\.\d+)?)%\s*\)\s*보다\s*(\d+(?:\.\d+)?)%p\s*(높|낮|많|적|크|작)")
    for i, l in enumerate(lines):
        for m in pat.finditer(l):
            x, y, z, d = float(m.group(1)), float(m.group(2)), float(m.group(3)), m.group(4)
            up = d in "높많크"
            diff = round(x - y, 1)
            if abs(abs(diff) - z) > 0.11 or (diff > 0) != up and diff != 0:
                F.append((BLOCK, "C1 차이 산술", loc(i, pages), m.group(0),
                          f"{x}-{y}={diff:+.1f}", f"{abs(diff):.1f}%p {'높' if diff > 0 else '낮'}…로 고침"))
    unit = re.compile(r"(?<![\d.~])(\d+(?:\.\d+)?)%[로가이는은][^()%]{0,40}?\(\s*(\d+(?:\.\d+)?)%\s*\)\s*보다\s*(\d+(?:\.\d+)?)%(?!p)\s*(높|낮|많|적|크|작|증가|감소)")
    for i, l in enumerate(lines):
        for m in unit.finditer(l):
            x, y = float(m.group(1)), float(m.group(2))
            F.append((BLOCK, "C1 차이 산술", loc(i, pages), m.group(0),
                      f"비율끼리의 차이는 %p (계산 {abs(x-y):.1f}%p)", f"{abs(x-y):.1f}%p로 고침"))


def c2_rank(lines, pages, F):
    head = re.compile(r"‘([^’]+)’[가-힣]{0,2}\s*(\d+(?:\.\d+)?)%로\s*가장\s*(높|많|낮|적)")
    item = re.compile(r"‘([^’]+)’\s*(\d+(?:\.\d+)?)%")
    for i, l in enumerate(lines):
        m = head.search(l)
        if not m or "순" not in l[m.end():]:
            continue
        seq = [(m.group(1), float(m.group(2)))]
        seq += [(a, float(b)) for a, b in item.findall(l[m.end():l.rfind("순")])]
        vals = [v for _, v in seq]
        desc = m.group(3) in "높많"
        ok = all(a >= b for a, b in zip(vals, vals[1:])) if desc else all(a <= b for a, b in zip(vals, vals[1:]))
        if not ok:
            F.append((BLOCK, "C2 순위 서술", loc(i, pages), " > ".join(f"{a} {v}" for a, v in seq),
                      "순서 어긋남", "값 순서대로 다시 나열"))


def c9_extreme_change(lines, pages, F):
    """「‘G’에서 … N점으로 가장 크게 증가/감소」를 같은 소절 표의 (두 시점) 행 차이로 검산한다."""
    claim = re.compile(r"‘([^’]+)’에서[^▪]{0,40}?(-?\d+\.\d+)(점|%p)으로\s*가장\s*크게\s*(증가|감소|늘|줄)")
    row = re.compile(r"([가-힣A-Za-z·]+)\s*\(\s*[\d,]+\s*\)\s*\*?\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)(?!\s+-?\d+\.\d)")
    for a, b in units(lines):
        seg = lines[a:b]
        rows = {}
        for l in seg:
            if not l.lstrip().startswith("▪"):
                for g, v1, v2 in row.findall(l):
                    rows.setdefault(g, round(float(v2) - float(v1), 2))
        if len(rows) < 3:
            continue
        for k, l in enumerate(seg):
            for m in claim.finditer(l):
                g, v, up = m.group(1), float(m.group(2)), m.group(4) in ("증가", "늘")
                cand = {kk: vv for kk, vv in rows.items() if kk != "전체"}
                best = max(cand, key=cand.get) if up else min(cand, key=cand.get)
                if best != g or abs(cand.get(g, 1e9) - v) > 0.011:
                    F.append((BLOCK, "C9 극값 주장", loc(a + k, pages), m.group(0)[:70],
                              f"표 차이: {g} {cand.get(g)} · 최대 {best} {cand[best]}", "극값 집단·값을 표대로 고침"))


def _row_sums(line):
    v = [float(x) for x in nums_in(line) if "." in x]
    out = set()
    for k in (2, 3, 4):
        for j in range(len(v) - k + 1):
            out.add(f"{round(sum(v[j:j+k]), 1):.1f}")
    return out


def c3_body_table(lines, pages, F, G=None):
    for a, b in units(lines):
        seg = lines[a:b]
        tstart = [k for k, l in enumerate(seg) if CAP.match(l.strip()) and l.strip().startswith("표")]
        if not tstart:
            continue
        table_nums = set()
        for l in seg:
            if l.lstrip().startswith("▪"):
                continue
            table_nums.update(nums_in(l))
            table_nums.update(_row_sums(l))
        for l in seg:
            m = CAP.match(l.strip())
            if G and m and m.group(1) == "그림" and m.group(2) in G:
                table_nums.update(G[m.group(2)][1])
        for k, l in enumerate(seg):
            if not l.lstrip().startswith("▪") or re.search(r"\((?:그림|표)\s?\d", l):
                continue                                     # 다른 그림·표를 인용한 글머리는 그 근거를 따른다
            body = re.sub(r"\d+(?:\.\d+)?%p", "", l)          # 차이값은 C1이 맡는다
            body = re.sub(r"보다\s*\d+(?:\.\d+)?%", "보다", body)
            body = re.sub(r"\(그림[^)]*\)|\(표[^)]*\)", "", body)
            body = re.sub(r"평균\s*", "평균", body)
            for n in re.findall(r"(?<![\d.])(\d+\.\d)(?=\s*(?:%|점|~))", body):
                if n not in table_nums:
                    F.append((BLOCK, "C3 본문↔표", loc(a + k, pages), f"{n} ← {l.strip()[:60]}",
                              f"같은 소절 표({seg[tstart[0]].strip()[:30]})에 없음", "표 값으로 고치거나 근거 표 표기"))


def _num(c):
    if isinstance(c, bool):
        return None
    if isinstance(c, (int, float)):
        return abs(float(c))
    if isinstance(c, str) and re.fullmatch(r"-?\d+(?:\.\d+)?", c.strip()):
        return abs(float(c))
    return None


def _graph_values(path):
    """그래프 xlsx의 '그림n' 시트 → {번호: (값 집합, 값+열 연속합 집합)}.
    나비형 그래프의 음수는 절댓값으로, 문자열 숫자도 값으로 읽는다. '라벨' 열은 보조 열이라 뺀다."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    G = {}
    for name in wb.sheetnames:
        m = re.match(r"그림\s*(\d+(?:-\d+){1,3})", name)
        if not m:
            continue
        rows = [list(r) for r in wb[name].iter_rows(values_only=True)]
        skip = set()
        for r in rows:
            for j, c in enumerate(r):
                if isinstance(c, str) and "라벨" in c:
                    skip.add(j)
        hrow = next((r for r in rows if r and isinstance(r[0], str) and r[0].strip() == "구분"), None)
        if hrow:
            width = max((j for j, c in enumerate(hrow) if c not in (None, "")), default=0)
            skip |= {j for j in range(width + 1, 64)}
        cols = defaultdict(list)
        vals = set()
        for r in rows:
            for j, c in enumerate(r):
                v = _num(c)
                if v is None or j in skip:
                    continue
                vals.add(f"{round(v, 1):.1f}")
                cols[j].append(v)
        # 7점 척도 분포 시트는 보고서 표 구간(1~3점·4점·5~7점)으로 묶어 대조한다
        hdr = next((r for r in rows if r and any(isinstance(c, str) and c.strip() == "1점" for c in r)
                    and any(isinstance(c, str) and c.strip() == "7점" for c in r)), None)
        if hdr:
            pos = {c.strip(): j for j, c in enumerate(hdr) if isinstance(c, str)}
            vals = set()
            for r in rows:
                pts = [_num(r[pos[f"{k}점"]]) if pos.get(f"{k}점", 99) < len(r) else None for k in range(1, 8)]
                if all(v is not None for v in pts):
                    for v in (sum(pts[0:3]), pts[3], sum(pts[4:7])):
                        vals.add(f"{round(v, 1):.1f}")
        ext = set(vals)
        for col in cols.values():
            for k in (2, 3, 4):
                for j in range(len(col) - k + 1):
                    ext.add(f"{round(sum(col[j:j+k]), 1):.1f}")
        G[m.group(1)] = (vals, ext)
    return G


def c4_graph_table(lines, pages, F, G):
    """그림 원천값(그래프 xlsx)이 같은 소절의 표·본문에 있는가 — 그래프와 표가 서로 다른 판에서 나온 경우를 잡는다."""
    for a, b in units(lines):
        seg = lines[a:b]
        unit_nums = set()
        for l in seg:
            unit_nums.update(nums_in(l))
            unit_nums.update(_row_sums(l))
        unit_nums |= {f"{float(x):.1f}" for x in unit_nums if re.fullmatch(r"\d+(?:\.\d+)?", x)}
        for k, l in enumerate(seg):
            m = CAP.match(l.strip())
            if not (m and m.group(1) == "그림") or "···" in l:
                continue
            n = m.group(2)
            if n not in G:
                F.append((WARN, "C4 그림↔표", loc(a + k, pages), f"그림 {n}", "그래프 xlsx에 시트 없음", "시트 이름 확인"))
                continue
            has_table = any(CAP.match(x.strip()) and x.strip().startswith("표") for x in seg)
            if not has_table:
                continue
            miss = sorted(v for v in G[n][0] if v not in unit_nums and float(v) not in (0.0, 100.0))
            units_t = []
            for t, x in enumerate(seg):
                mm = CAP.match(x.strip())
                if mm and mm.group(1) == "표":
                    u = " ".join(seg[t + 1:t + 3])
                    units_t.append("pct" if re.search(r"단위\s*:\s*%", u) else "other")
            scale_only = bool(units_t) and "pct" not in units_t   # 표가 모두 평균·점수 → 그림의 % 구간은 표에 없다
            if miss and len(miss) <= max(3, len(G[n][0]) // 2) and not scale_only:
                F.append((BLOCK, "C4 그림↔표", loc(a + k, pages), f"그림 {n} 값 {', '.join(miss[:6])}",
                          "같은 소절 표·본문에 없음", "그래프 원천과 표를 같은 판으로 맞춤"))
            elif miss:
                F.append((WARN, "C4 그림↔표", loc(a + k, pages), f"그림 {n} 값 {len(miss)}개 불일치",
                          "그래프가 표와 다른 지표(평균·분포)를 쓰는지 확인", "육안 확인"))


def c5_small_n(lines, pages, F):
    for a, b in units(lines):
        seg = lines[a:b]
        small = set(re.findall(r"([가-힣A-Za-z·]+)\s*\(\s*\d{1,2}\s*\)\s*\*", "\n".join(seg)))
        if not small:
            continue
        for k, l in enumerate(seg):
            if l.lstrip().startswith("▪"):
                for g in small:
                    if f"‘{g}’" in l or f"{g}에서" in l or f"{g}이 " in l or f"{g}은 " in l:
                        F.append((WARN, "C5 참고치 해석", loc(a + k, pages), f"{g} ← {l.strip()[:60]}",
                                  "표본수 30 미만(*) 집단", "해석 삭제 또는 「참고치」 단서"))


def c6_numbering(lines, pages, F):
    seen = defaultdict(list)
    for i, l in enumerate(lines):
        m = CAP.match(l.strip())
        if m and "···" not in l:
            seen[m.group(1)].append((tuple(int(x) for x in m.group(2).split("-")), i))
    for kind, items in seen.items():
        firsts = {}
        for key, i in items:
            firsts.setdefault(key, i)
        keys = sorted(firsts)
        groups = defaultdict(list)
        for k in keys:
            groups[k[:-1]].append(k[-1])
        for g, ns in groups.items():
            exp = list(range(min(ns), max(ns) + 1))
            for miss in sorted(set(exp) - set(ns)):
                F.append((BLOCK, "C6 번호 연속", f"{kind} {'-'.join(map(str, g))}-*",
                          f"{kind} {'-'.join(map(str, g + (miss,)))} 없음", f"있는 번호 {ns[:3]}…{ns[-1]}", "번호 다시 매김"))
        # 같은 번호가 서로 다른 제목으로 두 번 → 중복
        titles = defaultdict(set)
        for i, l in enumerate(lines):
            m = CAP.match(l.strip())
            if m and m.group(1) == kind and "···" not in l and m.group(3):
                titles[m.group(2)].add(re.sub(r"\s+", "", m.group(3))[:20])
        for n, ts in titles.items():
            if len(ts) > 1:
                F.append((BLOCK, "C6 번호 연속", f"{kind} {n}", " / ".join(sorted(ts)), "같은 번호에 다른 제목", "번호 다시 매김"))


def c7_toc(lines, pages, F):
    """목차 줄 형식. ① 점선과 쪽 번호 사이 공백 ② 제목과 점선 사이 공백의 유무가 목차 안에서
    섞여 있으면 소수 쪽을 지적한다(일관되면 PDF 렌더 차이일 수 있어 지적하지 않는다)."""
    entries = []
    for i, l in enumerate(lines):
        if "·····" not in l:
            continue
        for m in re.finditer(r"([^\s·])(\s*)(·{3,})(\s*)(\d+)", l):
            entries.append((i, m, bool(m.group(2)), bool(m.group(4))))
    def minority(idx, label, fix):
        yes = [e for e in entries if e[idx]]
        no = [e for e in entries if not e[idx]]
        if not (yes and no):
            return
        for i, m, *_ in (yes if len(yes) < len(no) else no):
            frag = lines[i][max(0, m.start() - 10): m.end()]
            has = (yes if len(yes) < len(no) else no) is yes
            F.append((WARN, "C7 목차 형식", loc(i, pages), frag.strip(),
                      f"{label} 공백 {'있음' if has else '없음'}(목차 다수와 다름)", fix))

    minority(3, "점선-쪽 번호 사이", "다수 형식으로 통일(쪽 번호 정렬)")
    minority(2, "제목-점선 사이", "다수 형식으로 통일")


def c8_claims(lines, pages, F):
    words = r"(유의하게|통계적으로\s*유의|유의미하게|뚜렷하게|뚜렷이|현저히|현저하게|압도적|크게\s*(높|낮|많|적))"
    basis = r"(p\s*[<=]|χ|카이제곱|t\s*=|F\s*=|유의수준|신뢰구간|검정)"
    for i, l in enumerate(lines):
        if re.search(words, l) and not re.search(basis, " ".join(lines[max(0, i - 3): i + 4])):
            if "해석 시 유의" in l:
                continue
            F.append((WARN, "C8 유의성 표현", loc(i, pages), l.strip()[:80], "검정 근거 없음",
                      "검정 결과를 붙이거나 「…로 나타남」으로 낮춤(stat-claim-guard)"))


def run(path, graph=None):
    lines = read_text(path)
    pages = page_of(lines)
    F = []
    c1_diff(lines, pages, F)
    c2_rank(lines, pages, F)
    G = _graph_values(graph) if graph else None
    c3_body_table(lines, pages, F, G)
    if G:
        c4_graph_table(lines, pages, F, G)
    c5_small_n(lines, pages, F)
    c9_extreme_change(lines, pages, F)
    c6_numbering(lines, pages, F)
    c7_toc(lines, pages, F)
    c8_claims(lines, pages, F)
    return lines, F


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("report")
    ap.add_argument("--graph")
    ap.add_argument("--out")
    a = ap.parse_args()
    lines, F = run(a.report, a.graph)
    nb = sum(f[0] == BLOCK for f in F)
    if a.out:
        with open(a.out, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["등급", "검사", "위치", "본문", "근거", "수정안"])
            w.writerows(F)
    by = defaultdict(int)
    for f in F:
        by[(f[0], f[1])] += 1
    print(f"검사 대상 {len(lines)}줄 · 차단 {nb} · 경고 {len(F)-nb}")
    for k in sorted(by):
        print(f"  {k[0]} {k[1]}: {by[k]}")
    print("판정:", "통과" if nb == 0 else "차단 있음 — 수정 후 재검사")
    sys.exit(1 if nb else 0)


if __name__ == "__main__":
    main()
