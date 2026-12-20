"""채점과 집계. 저장이나 화면을 모르는 순수 함수만 둔다."""

import re
import unicodedata

from .schemas import ModelSummary, Result


def normalize(text: str) -> str:
    """한글 자모 표현, 대소문자, 공백 차이는 같은 답으로 본다."""
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def final_answer(text: str) -> str:
    """마지막 '정답:'이나 'Answer:' 뒤의 답을 꺼낸다. 없으면 마지막 줄을 답으로 본다."""
    lines = [line.strip() for line in re.sub(r"[*`]", "", text).splitlines() if line.strip()]
    for i in range(len(lines) - 1, -1, -1):
        found = re.search(r"(?:정답\s*(?:은|는)?|answer(?:\s+is)?)\s*[:：]\s*(.*)$", lines[i], re.IGNORECASE)
        if found:
            # '정답:' 다음 줄에 답을 쓴 경우도 받아준다.
            return found[1].strip() or (lines[i + 1] if i + 1 < len(lines) else "")
    return lines[-1] if lines else ""


def _compact(text: str) -> str:
    """띄어쓰기, 쉼표, 앞뒤 따옴표와 마침표 차이를 없앤다."""
    return re.sub(r"[\s,]", "", normalize(text)).strip("\"'“”‘’.。$")


def matches_answer(expected: str, answer: str) -> bool:
    given = _compact(final_answer(answer))
    for option in map(_compact, expected.split("|")):
        if given == option:
            return True
        # 숫자 답에는 '32,400원'처럼 단위가 붙을 수 있다. 숫자가 하나일 때만 값을 비교한다.
        numbers = re.findall(r"-?\d+(?:\.\d+)?", given)
        if re.fullmatch(r"-?\d+(?:\.\d+)?", option) and len(numbers) == 1 and float(numbers[0]) == float(option):
            return True
    return False


def matches_choice(expected: str, answer: str) -> bool:
    """'C', '(C)', 'C. 설명', '$\\boxed{C}$'를 받아준다. 'A 또는 B'처럼 여러 개를 고르면 틀린 것으로 본다."""
    found = re.match(r"[\s$(\[]*(?:\\(?:boxed|text)\{)*\(?([A-Ja-j])(?![A-Za-z])(.*)", final_answer(answer))
    if not found or found[1].upper() != expected.strip().upper():
        return False
    rest = found[2].strip()
    if re.match(r"(?:[,/&]|or\b|and\b|또는|이나|나|와|과|및)\s*\(?[A-J](?![A-Za-z])", rest, re.IGNORECASE):
        return False
    # 'A company'처럼 글자가 낱말로 쓰인 경우를 거른다.
    return not re.match(r"[A-Za-z]", rest)


def auto_score(scoring: str, expected: str, answer: str) -> float:
    if scoring == "answer":
        return 100.0 if matches_answer(expected, answer) else 0.0
    if scoring == "choice":
        return 100.0 if matches_choice(expected, answer) else 0.0
    expected, answer = normalize(expected), normalize(answer)
    matched = answer == expected if scoring == "exact" else expected in answer
    return 100.0 if matched else 0.0


def points_to_score(points: int) -> float:
    return (points - 1) * 25.0


def score_to_points(score: float) -> int:
    return round(score / 25) + 1


def _average(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


def summarize(results: list[tuple[str, Result]], hidden: set[int]) -> list[ModelSummary]:
    """AI별로 집계한다. hidden은 아직 이름을 공개하지 않은 결과의 id다.

    results는 (model_id, 결과) 목록이며 이때의 결과에는 AI 정보가 들어 있다.
    """
    groups: dict[str, list[Result]] = {}
    for model_id, result in results:
        groups.setdefault(model_id, []).append(result)

    categories = list(dict.fromkeys(r.question.category for _, r in results))
    summaries = []
    for items in groups.values():
        done = [r for r in items if r.status == "done"]
        failed = [r for r in items if r.status == "failed"]
        scored = [r for r in done if r.score is not None and r.id not in hidden]
        tried = len(done) + len(failed)
        speeds = [r.tokens_per_sec for r in done if r.tokens_per_sec is not None]
        summaries.append(ModelSummary(
            model=items[0].model,
            rank=None,
            score=_average([r.score for r in scored]),
            auto_score=_average([r.score for r in scored if r.question.scoring != "manual"]),
            manual_score=_average([r.score for r in scored if r.question.scoring == "manual"]),
            category_scores={c: _average([r.score for r in scored if r.question.category == c]) for c in categories},
            scored=len(scored),
            total=len(items),
            failed=len(failed),
            failure_rate=round(len(failed) / tried * 100, 1) if tried else None,
            avg_latency_ms=_average([r.latency_ms for r in done if r.latency_ms is not None]),
            avg_tokens_per_sec=_average(speeds),
            provisional=len(scored) < len(items),
        ))

    summaries.sort(key=lambda s: (s.score is None, -(s.score or 0)))
    for s in summaries:
        if s.score is not None:
            # 점수가 같으면 같은 순위다.
            s.rank = 1 + sum(1 for other in summaries if other.score is not None and other.score > s.score)
    return summaries
