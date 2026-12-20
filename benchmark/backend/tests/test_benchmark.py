import time

import pytest
from fastapi.testclient import TestClient

from ai_benchmark.app import create_app
from ai_benchmark.scoring import auto_score
from ai_benchmark.store import Store
from ai_selector import AISelectorService
from ai_selector.adapters import Adapter, AdapterError, AdapterReply
from ai_selector.schemas import AdapterInfo, ErrorCode, ModelCreate

API = "/api/benchmark"


class Fake(Adapter):
    model_required = False

    def __init__(self, name, access, delay=0.0):
        self.info = AdapterInfo(adapter=name, provider=name, label=name, access=access, billable=access == "api", can_list_models=False)
        self.delay = delay
        self.order = []

    async def check(self, model):
        pass

    async def ask(self, model, request):
        import asyncio
        self.order.append(model.id)
        await asyncio.sleep(self.delay)
        if model.model == "broken":
            raise AdapterError(ErrorCode.NOT_RUNNING, "꺼짐")
        return AdapterReply("정답은 서울입니다" if model.model != "wrong" else "부산")


@pytest.fixture
def env(tmp_path):
    adapters = {"sub": Fake("sub", "subscription"), "api": Fake("api", "api"), "local": Fake("local", "local"), "slow": Fake("slow", "subscription", 30)}
    selector = AISelectorService(tmp_path / "s.db", adapters.values())
    for id, adapter, model in [("good", "sub", None), ("wrong", "sub", "wrong"), ("broken", "sub", "broken"), ("paid", "api", None), ("l1", "local", None), ("l2", "local", None), ("slow", "slow", None)]:
        selector.add_model(ModelCreate(id=id, name=id, adapter=adapter, model=model))
    with TestClient(create_app(tmp_path, selector), base_url="http://127.0.0.1") as client:
        client.adapters, client.selector, client.dir = adapters, selector, tmp_path
        yield client


def question(client, scoring="contains", category="기본", **extra):
    body = {"title": "수도", "prompt": "한국의 수도는?", "scoring": scoring, "category": category, "expected": "서울" if scoring != "manual" else "", **extra}
    response = client.post(f"{API}/questions", json=body)
    assert response.status_code == 201
    return response.json()["id"]


def wait(client, run_id, until=lambda d: d["status"] != "running"):
    for _ in range(200):
        detail = client.get(f"{API}/runs/{run_id}").json()
        if until(detail):
            return detail
        time.sleep(0.02)
    raise AssertionError("끝나지 않음")


def start(client, questions, models, **extra):
    return client.post(f"{API}/runs", json={"question_ids": questions, "model_ids": models, **extra})


def test_auto_score():
    assert auto_score("exact", "서울", " 서울\n") == 100
    assert auto_score("exact", "서울", "서울입니다") == 0
    assert auto_score("contains", "Seoul", "it is SEOUL") == 100
    assert auto_score("exact", "서울", "\u1109\u1165\u110b\u116e\u11af") == 100


def test_question_validation(env):
    assert env.post(f"{API}/questions", json={"title": "a", "prompt": "b", "scoring": "exact"}).status_code == 422
    qid = question(env)
    body = {"title": "새", "prompt": "b", "scoring": "manual"}
    assert env.put(f"{API}/questions/{qid}", json=body).json()["title"] == "새"
    assert env.put(f"{API}/questions/999", json=body).status_code == 404


def test_failure_does_not_stop_others_and_is_not_zero(env):
    run = start(env, [question(env), question(env, "exact")], ["good", "wrong", "broken"]).json()["id"]
    detail = wait(env, run)
    assert detail["status"] == "done" and detail["finished"] == 6 and detail["failed"] == 2
    summary = {s["model"]["id"]: s for s in detail["summary"]}
    assert (summary["good"]["score"], summary["good"]["rank"], summary["good"]["provisional"]) == (50, 1, False)
    assert (summary["wrong"]["score"], summary["wrong"]["rank"]) == (0, 2)
    broken = summary["broken"]
    assert broken["score"] is None and broken["rank"] is None and broken["failure_rate"] == 100 and broken["provisional"]


def test_api_needs_exact_confirmation(env):
    q = question(env)
    body = {"question_ids": [q], "model_ids": ["paid", "good"]}
    assert env.post(f"{API}/runs/preview", json=body).json() == {"total_calls": 2, "api_calls": 1, "subscription_calls": 1, "local_calls": 0}
    assert start(env, [q], ["paid", "good"]).status_code == 409
    assert env.adapters["api"].order == []
    run = start(env, [q], ["paid", "good"], confirmed_api_calls=1)
    assert run.status_code == 201
    wait(env, run.json()["id"])


def test_local_models_run_grouped(env):
    run = start(env, [question(env), question(env)], ["l1", "l2"]).json()["id"]
    wait(env, run)
    assert env.adapters["local"].order == ["l1", "l1", "l2", "l2"]


def test_cancel_keeps_finished(env):
    q = question(env)
    run = start(env, [q], ["good", "slow"]).json()["id"]
    wait(env, run, lambda d: d["finished"] == 1)
    assert start(env, [q], ["good"]).status_code == 409
    assert env.delete(f"{API}/runs/{run}").status_code == 409
    assert env.post(f"{API}/runs/{run}/cancel").status_code == 204
    detail = env.get(f"{API}/runs/{run}").json()
    assert detail["status"] == "cancelled"
    assert {r["model"]["id"]: r["status"] for r in detail["results"]} == {"good": "done", "slow": "cancelled"}
    assert env.post(f"{API}/runs/{run}/cancel").status_code == 409


def test_blind_grading_hides_until_all_scored(env):
    run = start(env, [question(env, "manual")], ["good", "wrong", "broken"]).json()["id"]
    detail = wait(env, run)
    assert detail["to_grade"] == 2
    hidden = [r for r in detail["results"] if r["text_hidden"]]
    assert len(hidden) == 2 and all(r["text"] is None and r["latency_ms"] is None for r in hidden)
    raw = env.get(f"{API}/runs/{run}/grading")
    assert not any(name in raw.text for name in ("good", "wrong", "latency"))
    items = raw.json()[0]["items"]
    points = {i["result_id"]: (5 if "서울" in i["text"] else 2) for i in items}
    first, second = points
    assert env.put(f"{API}/results/{first}/score", json={"points": points[first]}).status_code == 204
    partial = env.get(f"{API}/runs/{run}").json()
    assert all(s["scored"] == 0 for s in partial["summary"]) and all(r["score"] is None for r in partial["results"])
    assert env.put(f"{API}/results/{second}/score", json={"points": 6}).status_code == 422
    env.put(f"{API}/results/{second}/score", json={"points": points[second]})
    done = env.get(f"{API}/runs/{run}").json()
    scores = {s["model"]["id"]: s["manual_score"] for s in done["summary"]}
    assert scores == {"good": 100, "wrong": 25, "broken": None}
    assert env.get(f"{API}/runs/{run}/grading").json() == []
    assert env.put(f"{API}/results/{first}/score", json={"points": 1}).status_code == 409


def test_history_survives_changes(env):
    q = question(env)
    run = start(env, [q], ["good"]).json()["id"]
    before = wait(env, run)
    env.delete(f"{API}/questions/{q}")
    env.selector.delete_model("good")
    assert env.get(f"{API}/runs/{run}").json() == before
    assert start(env, [q], ["good"]).status_code == 404


def test_category_filter(env):
    run = start(env, [question(env, category="가"), question(env, category="나")], ["good"]).json()["id"]
    wait(env, run)
    detail = env.get(f"{API}/runs/{run}", params={"category": "가"}).json()
    assert len(detail["results"]) == 1 and detail["categories"] == ["가", "나"] and detail["summary"][0]["total"] == 1


def test_restart_marks_interrupted(env):
    run = start(env, [question(env)], ["slow"]).json()["id"]
    other = Store(env.dir / "benchmark.db")
    other.mark_interrupted()
    assert other.run(run)["status"] == "interrupted"


# --- 자동 벤치마크 ---

@pytest.mark.parametrize("expected,answer,ok", [
    ("439", "17×23=391\n391+48=439\n\n**정답: 439**", True),
    ("32400", "정답: 32,400원입니다.", True),
    ("439", "정답: 1439", False),
    ("8", "정답: 10m 우물에서 8일째", False),
    ("8", "정답: 8일째", True),
    ("민수", "수진 다음은 민수\n정답: 수진", False),
    ("화요일|화", "정답:\n화요일", True),
    ("세종|세종대왕", "정답은: 세종대왕.", True),
    ("딸기, 바나나, 사과, 포도", "정답: 딸기,바나나,사과,포도", True),
    ("6-12", "정답: `\"6-12\"`", True),
    ("6-12", "정답: 6", False),
    ("A|상자 A", "정답: A", True),
    ("404", "404", True),
    ("404", "", False),
])
def test_final_answer(expected, answer, ok):
    assert (auto_score("answer", expected, answer) == 100) is ok


def test_suite_answers_are_right():
    from datetime import date

    from ai_benchmark.suite import QUESTIONS, SUITES

    answers = {q.title: q.expected for q in QUESTIONS}
    assert int(answers["곱셈과 덧셈"]) == 17 * 23 + 48
    assert int(answers["연속 할인"]) == 48000 * 75 * 90 // 10000
    assert int(answers["거듭제곱"]) == 2**15 - 3**7
    assert int(answers["배수 세기"]) == sum(n % 3 == 0 or n % 5 == 0 for n in range(1, 201))
    assert date(2026, 3, 1).weekday() == 6 and "월화수목금토일"[date(2026, 5, 5).weekday()] in answers["요일 계산"]
    height = day = 0
    while height < 10:
        day += 1
        height += 3
        height -= 2 if height < 10 else 0
    assert int(answers["우물과 달팽이"]) == day
    assert int(answers["어절 세기"]) == len("나는 어제 친구와 함께 도서관에 갔다.".split())
    assert answers["가나다순 정렬"].split(", ") == sorted(["포도", "사과", "바나나", "딸기"])
    assert answers["거꾸로 쓰기"] == "벤치마크"[::-1]
    assert int(answers["파이썬 합계"]) == sum(x * x for x in range(1, 6) if x % 2)
    assert int(answers["이진 탐색"]) == (1000).bit_length()
    assert len(SUITES["quick"].questions) == 6 and len(SUITES["full"].questions) == 24
    assert len({q.id for q in QUESTIONS}) == 24


def test_auto_run_needs_no_questions(env):
    run = env.post(f"{API}/runs", json={"suite": "quick", "model_ids": ["good"]})
    assert run.status_code == 201
    detail = wait(env, run.json()["id"])
    assert detail["suite"] == "quick" and detail["finished"] == 6 and detail["to_grade"] == 0
    assert len(detail["summary"][0]["category_scores"]) == 6
    assert env.get(f"{API}/questions").json() == []
    assert start(env, [question(env)], ["good"], suite="quick").status_code == 422
    assert start(env, [], ["good"]).status_code == 422


def test_old_run_database_is_upgraded(tmp_path):
    import sqlite3

    db = sqlite3.connect(tmp_path / "b.db")
    db.execute("CREATE TABLE runs (id INTEGER PRIMARY KEY AUTOINCREMENT, status TEXT NOT NULL, created_at TEXT NOT NULL, finished_at TEXT)")
    db.execute("INSERT INTO runs (status, created_at) VALUES ('done', '2026-01-01T00:00:00+00:00')")
    db.commit()
    db.close()
    assert Store(tmp_path / "b.db").run(1)["suite"] is None


def test_hard_answers_are_right():
    import contextlib
    import io
    from itertools import permutations, product
    from math import comb

    from ai_benchmark.suite import HARD_QUESTIONS, QUESTIONS

    answer = {q.title: q.expected for q in HARD_QUESTIONS}
    prompt = {q.title: q.prompt for q in HARD_QUESTIONS}
    assert int(answer["큰 수 곱셈"]) == 47839 * 86273
    assert int(answer["자릿수의 합"]) == sum(sum(map(int, str(n))) == 13 for n in range(1, 2001))
    assert int(answer["나머지"]) == 3**2026 % 1009
    assert int(answer["발표 순서 경우의 수"]) == sum(
        abs(a - b) == 3 and c < d and abs(d - e) == 1 and f not in (1, 7) and f < g for a, b, c, d, e, f, g in permutations(range(1, 8))
    )
    names = ["지호", "서연", "도윤", "하은", "민재", "유나"]
    solutions = []
    for v in product([False, True], repeat=6):
        a, b, c, d, e, f = v
        if v == (b != d, sum(v) == 3, not b and f, c == e, a != c, sum(v) % 2 == 0):
            solutions.append(", ".join(n for n, ok in zip(names, v) if ok))
    assert solutions == [answer["참말쟁이와 거짓말쟁이"]]

    # 막힌 칸을 처음 지나는 경로를 빼는 방식으로 센다.
    def ways(p, q):
        dx, dy = q[0] - p[0], q[1] - p[1]
        return comb(dx + dy, dx) if dx >= 0 and dy >= 0 else 0

    blocked = sorted([(2, 1), (4, 3), (1, 4), (5, 2), (7, 6)])
    first = {}
    for p in blocked:
        first[p] = ways((0, 0), p) - sum(first[q] * ways(q, p) for q in first)
    assert int(answer["막힌 길"]) == first[7, 6]

    assert int(answer["조선 왕의 대수"]) == 2 + 5 + 8 + 12 + 20
    assert int(answer["원자 번호의 합"]) == 74 + 44 + 72 + 73
    assert int(answer["연도 계산"]) == 1592 + 1905 - 1446

    quoted = {title: text.split("'")[1] for title, text in prompt.items() if text.startswith("'")}
    codes = lambda text: [ord(c) - 0xAC00 for c in text if "가" <= c <= "힣"]
    assert int(answer["받침 세기"]) == sum(c % 28 > 0 for c in codes(quoted["받침 세기"]))
    assert answer["초성 뽑기"] == "".join("ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"[c // 588] for c in codes(quoted["초성 뽑기"]))
    assert answer["긴 문장 거꾸로"] == quoted["긴 문장 거꾸로"][::-1]
    words = sorted(quoted["낱말 규칙"].split(", "))
    assert answer["낱말 규칙"] == ", ".join(w[::-1] for i, w in enumerate(words, 1) if i not in (3, 6))
    numbers = list(range(12, 0, -1))
    numbers = [n * 2 if n % 3 == 0 else n for n in numbers[4:] + numbers[:4]]
    assert answer["숫자 목록 규칙"] == ", ".join(str(n) for i, n in enumerate(numbers, 1) if i % 4)
    changed = "".join(str(int(c) * 3 % 10) if c.isdigit() else c for c in quoted["문자열 변환"] if not c.isupper())
    assert answer["문자열 변환"] == changed[::-1]

    for title in ("늦은 바인딩과 기본값", "반복문 추적"):
        code = prompt[title].split("\n\n", 1)[1].rsplit("\n\n", 1)[0]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            exec(code, {})
        assert answer[title] == out.getvalue().strip()
    # 자바스크립트의 기본 정렬은 문자열 순서다.
    assert int(answer["자바스크립트 정렬"]) == sum(i * v for i, v in enumerate(sorted([10, 9, 8, 1, 100], key=str)))

    ids = [q.id for q in QUESTIONS + HARD_QUESTIONS]
    assert len(HARD_QUESTIONS) == 18 and len(set(ids)) == len(ids)
