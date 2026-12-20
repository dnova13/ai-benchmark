import type { Access } from "./types";

export const ACCESS_LABEL: Record<Access, string> = { subscription: "구독", api: "API", local: "로컬" };

export const ACCESS_NOTE: Record<Access, string> = {
  subscription: "CLI에 로그인한 구독 계정으로 실행합니다. 연결 테스트는 로그인만 확인하며 사용량을 쓰지 않습니다. 모델명은 첫 질문 때 확인됩니다.",
  api: "API 키는 서버의 환경변수에서 읽습니다. 질문할 때마다 요금이 발생하며, 연결 테스트에는 요금이 들지 않습니다.",
  local: "내 PC나 같은 네트워크에 있는 AI 서버에 연결합니다. 질문은 아래 주소로 전송되며, 한 번에 하나씩 실행합니다.",
};

/** `claude-opus-5-5`를 `Claude Opus 5.5`처럼 버전이 잘 보이는 이름으로 바꾼다. 모르는 형식은 그대로 둔다. */
export function modelLabel(id: string): string {
  const title = (text: string) => text.split("-").map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");
  const claude = /^claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-(\d{8}))?$/.exec(id);
  if (claude) return `Claude ${title(claude[1])} ${claude[2]}${claude[3] ? `.${claude[3]}` : ""}`;
  const gpt = /^gpt-(\d+(?:\.\d+)?)(?:-([a-z-]+))?$/.exec(id);
  if (gpt) return `GPT-${gpt[1]}${gpt[2] ? ` ${title(gpt[2])}` : ""}`;
  const gemini = /^gemini-([a-z0-9.-]+)$/.exec(id);
  if (gemini) return `Gemini ${title(gemini[1])}`;
  return id;
}

export const modelOption = (id: string) => (modelLabel(id) === id ? id : `${modelLabel(id)} · ${id}`);
