"""공개 벤치마크(MMLU-Pro, KMMLU). 문항은 앱에 담지 않고 사용자가 누를 때 Hugging Face에서 받는다.

KMMLU는 변형 배포가 금지된 라이선스(CC BY-ND)라 저장소에 문항을 넣으면 안 된다.
늘 같은 위치의 문항을 뽑아, 다른 날 다른 PC에서 받아도 같은 문항으로 비교한다.
"""

import asyncio
import csv
import io
import json
import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx

from .schemas import Question, Suite
from .suite import FIRST_ID

ROWS_URL = "https://datasets-server.huggingface.co/rows"
KMMLU_URL = "https://huggingface.co/datasets/HAERAE-HUB/KMMLU/resolve/d61b3f19e552c576bf5960dd24289763edc36a88/data/{}-test.csv"
LETTERS = "ABCDEFGHIJ"
RETRY_WAITS = (1, 3, 8)

# 분야별로 그 분야의 문항이 모여 있는 시작 위치 (2026-12-20 확인)
MMLU_PRO = {
    "business": ("경영", 0), "law": ("법", 1200), "psychology": ("심리", 2400), "biology": ("생물", 3000),
    "chemistry": ("화학", 3600), "history": ("역사", 4800), "other": ("기타", 5400), "health": ("보건", 6000),
    "economics": ("경제", 7200), "math": ("수학", 7800), "physics": ("물리", 9000), "computer science": ("컴퓨터", 10200),
    "philosophy": ("철학", 10800), "engineering": ("공학", 11400),
}
PER_CATEGORY = 3

# 과목이 45개라 결과는 네 분야로 묶어 보여준다. 값은 원본 파일 이름이다.
KMMLU = {
    "인문·사회": {
        "회계": "Accounting", "형법": "Criminal-Law", "경제": "Economics", "교육": "Education", "법": "Law", "경영": "Management",
        "정치·사회": "Political-Science-and-Sociology", "심리": "Psychology", "사회복지": "Social-Welfare", "세무": "Taxation",
        "한국사": "korean-history", "특허": "Patent", "부동산": "Real-Estate", "마케팅": "Marketing",
    },
    "이공계": {
        "생물": "Biology", "화학공학": "Chemical-Engineering", "화학": "Chemistry", "토목": "Civil-Engineering", "컴퓨터": "Computer-Science",
        "생태": "Ecology", "전기": "Electrical-Engineering", "정보기술": "Information-Technology", "재료": "Materials-Engineering",
        "수학": "math", "기계": "Mechanical-Engineering",
    },
    "기술·산업": {
        "항공 정비": "Aviation-Engineering-and-Maintenance", "전자": "Electronics-Engineering", "에너지 관리": "Energy-Management",
        "환경": "Environmental-Science", "가스": "Gas-Technology-and-Engineering", "측량": "Geomatics", "산업공학": "Industrial-Engineer",
        "기계 설계": "Machine-Design-and-Manufacturing", "해양": "Maritime-Engineering", "비파괴 검사": "Nondestructive-Testing",
        "안전": "Public-Safety", "철도·자동차": "Railway-and-Automotive-Engineering", "냉동": "Refrigerating-Machinery",
        "통신": "Telecommunications-and-Wireless-Technology",
    },
    "생활·기타": {
        "농업": "Agricultural-Sciences", "건축": "Construction", "패션": "Fashion", "식품": "Food-Processing", "보건": "Health",
        "실내 건축": "Interior-Architecture-and-Design",
    },
}

SUITES = {
    "mmlu_pro": Suite(
        key="mmlu_pro", label="MMLU-Pro", count=len(MMLU_PRO) * PER_CATEGORY, questions=[],
        description="영어로 된 전문 지식 객관식입니다. 14개 분야에서 3문항씩 풉니다.",
        source="https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro", license="MIT",
    ),
    "kmmlu": Suite(
        key="kmmlu", label="KMMLU", count=sum(map(len, KMMLU.values())), questions=[],
        description="한국어 시험 문제입니다. 45개 과목에서 1문항씩 풉니다.",
        source="https://huggingface.co/datasets/HAERAE-HUB/KMMLU", license="CC BY-ND 4.0",
    ),
}
FIRST_IDS = {"mmlu_pro": FIRST_ID + 2_000, "kmmlu": FIRST_ID + 3_000}


class DownloadError(Exception):
    pass


def _choices(options: list[str]) -> str:
    return "\n".join(f"{letter}. {option}" for letter, option in zip(LETTERS, options))


async def _get(client: httpx.AsyncClient, url: str, **params: Any) -> httpx.Response:
    for wait in (*RETRY_WAITS, None):
        try:
            response = await client.get(url, params=params or None)
            response.raise_for_status()
            return response
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status != 429 and status < 500:
                raise DownloadError(f"문항을 받지 못했습니다. (HTTP {status})")
            reason = "Hugging Face 사용 제한에 걸렸습니다. 몇 분 뒤 다시 시도하세요." if status == 429 else f"Hugging Face 서버 오류입니다. (HTTP {status})"
        except httpx.HTTPError as exc:
            reason = f"Hugging Face에 연결할 수 없습니다. 인터넷 연결을 확인하세요. ({type(exc).__name__})"
        if wait is None:
            raise DownloadError(reason)
        await asyncio.sleep(wait)
    raise AssertionError


async def _mmlu_pro(client: httpx.AsyncClient) -> list[dict[str, str]]:
    async def one(category: str, label: str, offset: int) -> list[dict[str, str]]:
        response = await _get(client, ROWS_URL, dataset="TIGER-Lab/MMLU-Pro", config="default", split="test", offset=offset, length=100)
        data = response.json()["rows"]
        rows = [r["row"] for r in data if r["row"]["category"] == category and not r.get("truncated_cells")]
        picked = [rows[len(rows) * i // PER_CATEGORY] for i in range(PER_CATEGORY)]
        return [
            {
                "title": f"{label} {i}", "category": label, "expected": LETTERS[row["answer_index"]],
                "prompt": f"{row['question']}\n\n{_choices(row['options'])}\n\n"
                          "Reason briefly if needed. On the last line, write 'Answer: ' followed by only the letter of the correct option.",
            }
            for i, row in enumerate(picked, 1)
        ]

    parts = await asyncio.gather(*[one(category, *value) for category, value in MMLU_PRO.items()])
    return [item for part in parts for item in part]


async def _kmmlu(client: httpx.AsyncClient) -> list[dict[str, str]]:
    async def one(group: str, subject: str, file: str) -> dict[str, str]:
        rows = list(csv.DictReader(io.StringIO((await _get(client, KMMLU_URL.format(file))).text)))
        row = rows[len(rows) // 2]
        return {
            "title": subject, "category": group, "expected": LETTERS[int(row["answer"]) - 1],
            "prompt": f"{row['question']}\n\n{_choices([row[x] for x in 'ABCD'])}\n\n"
                      "필요하면 풀이를 짧게 쓰고, 마지막 줄에는 '정답: ' 뒤에 보기의 알파벳 하나만 쓰세요.",
        }

    return list(await asyncio.gather(*[one(g, s, f) for g, subjects in KMMLU.items() for s, f in subjects.items()]))


LOADERS: dict[str, Callable[[httpx.AsyncClient], Awaitable[list[dict[str, str]]]]] = {"mmlu_pro": _mmlu_pro, "kmmlu": _kmmlu}


class PublicSuites:
    def __init__(self, folder: Path, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._folder = folder
        self._transport = transport
        self._lock = asyncio.Lock()

    def get(self, key: str) -> Suite:
        """받아 둔 문항이 없거나 파일이 깨졌으면 questions가 비어 있다."""
        try:
            items = json.loads((self._folder / f"{key}.json").read_text("utf-8"))
            questions = [Question(id=FIRST_IDS[key] + i, scoring="choice", **item) for i, item in enumerate(items)]
        except (OSError, ValueError, TypeError):
            questions = []
        return SUITES[key].model_copy(update={"questions": questions})

    def all(self) -> list[Suite]:
        return [self.get(key) for key in SUITES]

    async def download(self, key: str) -> Suite:
        async with self._lock:
            if self.get(key).questions:
                return self.get(key)
            try:
                async with httpx.AsyncClient(
                    timeout=30, follow_redirects=True, limits=httpx.Limits(max_connections=6), transport=self._transport
                ) as client:
                    items = await LOADERS[key](client)
            except (ValueError, KeyError, IndexError, TypeError):
                raise DownloadError("받은 문항의 형식이 예상과 다릅니다. 데이터셋이 바뀌었을 수 있습니다.")
            # 받다가 끊겨도 반쪽 파일이 남지 않게, 다 받은 뒤 이름을 바꾼다.
            self._folder.mkdir(parents=True, exist_ok=True)
            temp = self._folder / f"{key}.json.tmp"
            temp.write_text(json.dumps(items, ensure_ascii=False, indent=1), "utf-8")
            os.replace(temp, self._folder / f"{key}.json")
            return self.get(key)
