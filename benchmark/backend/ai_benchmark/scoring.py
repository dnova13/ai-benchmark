"""채점과 집계. 저장이나 화면을 모르는 순수 함수만 둔다."""

import unicodedata

from .schemas import ModelSummary, Result


def normalize(text: str) -> str:
    """한글 자모 표현, 대소문자, 공백 차이는 같은 답으로 본다."""
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def auto_score(scoring: str, expected: str, answer: str) -> float:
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
