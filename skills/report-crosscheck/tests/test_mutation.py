#!/usr/bin/env python3
"""오류 주입 회귀검사.

합성 보고서(실제 보고서 수치가 아닌 가상 값)에 오류 유형을 하나씩 넣어
검사기가 모두 잡는지(재현율 100%), 깨끗한 원본에서는 차단 0건인지 확인한다.
새 오류 유형을 찾으면 MUTATIONS에 한 줄을 더한다(ACTIVE_RULES 16번).
사용: python3 tests/test_mutation.py
"""
import os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import crosscheck as cc  # noqa: E402

CLEAN = """목차
1. 조사 개요··········································3 가. 이용 현황··········································5 나. 만족도··········································7

2) 이용 방식

▪ 보증부대출은 80.0%가 ‘대면’ 방식으로 이용한 것으로 나타났으며, 20.0%는 ‘비대면’ 방식으로 이용한 것으로 나타남

그림 9-1-1 이용 방식

(전체 응답, 단위 : %)

▪ 기업 규모별로는 ‘소기업’에서 ‘대면’이 70.0%로 전체(80.0%)보다 10.0%p 낮게 나타남

▪ ‘대면’은 업종별로 75.0~85.0% 사이로 나타남

표 9-1-1 이용 방식

(전체 응답, 단위 : %) 구분 표본수 대면 비대면

전체 (1,000) 80.0 20.0

소상공인 (900) 81.1 18.9

소기업 (100) 70.0 30.0

도소매업 (500) 85.0 15.0

제조업 (25)* 60.0 40.0

서비스업 (475) 75.0 25.0

3) 이용 장점(복수응답)

▪ 이용 장점으로는 ‘상담’이 60.0%로 가장 높게 나타났으며, ‘안내’ 40.0%, ‘신뢰’ 30.0% 순으로 나타남

그림 9-1-2 이용 장점(복수응답)

(이용자, 단위 : %(응답자 기준))

표 9-1-2 이용 장점(복수응답)

(이용자, 단위 : %(응답자 기준)) 구분 표본수 상담 안내 신뢰

전체 (800) 60.0 40.0 30.0

4) 자금 운용 상황

▪ 업종별로는 ‘도소매업’에서 보증 이용 후 자금 운용 상황이 1.00점으로 가장 크게 증가함

그림 9-1-3 자금 운용 상황(7점 척도)

(전체 응답, 단위 : 점(7점 만점, 평균))

표 9-1-3 자금 운용 상황(7점 척도)

(전체 응답, 단위 : 점(7점 만점, 평균)) 구분 표본수 보증 당시 보증 이용 후

전체 (1,000) 4.00 4.80

도소매업 (500) 3.90 4.90

서비스업 (475) 4.10 4.70

기타업 (25) 4.00 4.60
"""

GRAPH = {  # 시트 이름 → 행
    "그림9-1-1": [["구분", "전체"], ["대면", 80.0], ["비대면", 20.0]],
    "그림9-1-2": [["구분", "전체"], ["상담", 60.0], ["안내", 40.0], ["신뢰", 30.0]],
    "그림9-1-3": [["구분", "보증 당시", "보증 이용 후"], ["전체", 4.0, 4.8], ["도소매업", 3.9, 4.9]],
}

# (이름, 기대 검사, 바꿀 문자열, 바꿀 값, 그래프 변경)
MUTATIONS = [
    ("차이 산술 오류", "C1", "10.0%p 낮게", "8.0%p 낮게", None),
    ("차이 방향 오류", "C1", "10.0%p 낮게", "10.0%p 높게", None),
    ("%p를 %로 표기", "C1", "10.0%p 낮게", "10.0% 낮게", None),
    ("순위 나열 순서 오류", "C2", "‘안내’ 40.0%, ‘신뢰’ 30.0%", "‘신뢰’ 30.0%, ‘안내’ 40.0%", None),
    ("본문 값이 표와 다름", "C3", "‘소기업’에서 ‘대면’이 70.0%로", "‘소기업’에서 ‘대면’이 72.0%로", None),
    ("범위 끝값이 표와 다름", "C3", "75.0~85.0%", "75.0~86.0%", None),
    ("그래프 원천이 표와 다름", "C4", None, None, ("그림9-1-1", 1, 1, 78.0)),
    ("참고치 집단 해석", "C5", "▪ ‘대면’은 업종별로", "▪ 업종별로는 ‘제조업’에서 ‘대면’이 60.0%로 가장 낮음\n\n▪ ‘대면’은 업종별로", None),
    ("표 번호 빠짐", "C6", "표 9-1-2 이용 장점", "표 9-1-4 이용 장점", None),
    ("목차 쪽 번호 앞 공백", "C7", "·····7", "····· 7", None),
    ("검정 근거 없는 유의 표현", "C8", "10.0%p 낮게 나타남", "10.0%p 유의하게 낮게 나타남", None),
    ("극값 집단 오류", "C9", "‘도소매업’에서 보증 이용 후 자금 운용 상황이 1.00점", "‘서비스업’에서 보증 이용 후 자금 운용 상황이 0.60점", None),
]


def write_graph(path, graph):
    import openpyxl
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in graph.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    wb.save(path)


def run(text, graph):
    with tempfile.TemporaryDirectory() as d:
        t, g = os.path.join(d, "r.txt"), os.path.join(d, "g.xlsx")
        open(t, "w", encoding="utf-8").write(text)
        write_graph(g, graph)
        _, F = cc.run(t, g)
    return F


def main():
    fails = 0
    F = run(CLEAN, GRAPH)
    blocks = [f for f in F if f[0] == cc.BLOCK]
    print(f"[원본] 차단 {len(blocks)} · 경고 {len(F) - len(blocks)}", "통과" if not blocks else "실패")
    for f in F:
        print("   ", f[:4])
    fails += bool(blocks)
    for name, chk, old, new, gchg in MUTATIONS:
        text, graph = CLEAN, {k: [list(r) for r in v] for k, v in GRAPH.items()}
        if old:
            assert old in text, f"주입 위치 없음: {name}"
            text = text.replace(old, new, 1)
        if gchg:
            s, r, c, v = gchg
            graph[s][r][c] = v
        hit = [f for f in run(text, graph) if f[1].startswith(chk)]
        ok = bool(hit)
        fails += not ok
        print(f"[{'잡음' if ok else '놓침'}] {chk} {name}" + (f" → {hit[0][2]} {hit[0][3][:40]}" if ok else ""))
    n = len(MUTATIONS)
    print(f"\n주입 {n}건 중 {n - (fails - bool(blocks))}건 잡음 · 원본 차단 {len(blocks)}건")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
