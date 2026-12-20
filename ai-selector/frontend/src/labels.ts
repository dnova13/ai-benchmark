import type { Access } from "./types";

export const ACCESS_LABEL: Record<Access, string> = { subscription: "구독", api: "API", local: "로컬" };

export const ACCESS_NOTE: Record<Access, string> = {
  subscription: "CLI에 로그인한 구독 계정으로 실행합니다. 연결 테스트는 로그인만 확인하며 사용량을 쓰지 않습니다. 모델명은 첫 질문 때 확인됩니다.",
  api: "API 키는 서버의 환경변수에서 읽습니다. 질문할 때마다 요금이 발생하며, 연결 테스트에는 요금이 들지 않습니다.",
  local: "PC에 받아둔 Ollama 모델만 표시됩니다. 한 번에 하나씩 실행합니다.",
};
