"""FastAPI 라우터. 원하는 경로에 붙여 쓴다."""

from fastapi import APIRouter, HTTPException, Response

from .adapters import AdapterError
from .registry import DuplicateModel
from .schemas import AdapterInfo, AskRequest, AskResponse, ErrorCode, ModelCreate, ModelInfo, ModelListRequest, ModelStatus, ModelUpdate
from .service import AISelectorService, InvalidModel, ModelNotRegistered

NOT_FOUND = HTTPException(404, "등록되지 않은 AI입니다.")
DUPLICATE = HTTPException(409, "같은 이름이나 ID가 이미 있습니다. 다른 이름을 입력하세요.")


def create_router(service: AISelectorService) -> APIRouter:
    router = APIRouter(tags=["ai-selector"])

    @router.get("/adapters")
    def list_adapters() -> list[AdapterInfo]:
        return service.adapters()

    # 입력한 주소로 요청을 보내므로, 다른 사이트가 부를 수 없도록 Origin을 검사하는 POST로 받는다.
    @router.post("/adapters/{adapter}/models")
    async def list_adapter_models(adapter: str, data: ModelListRequest) -> dict:
        """실패해도 200으로 돌려주고 error에 이유를 담는다. API 키가 없으면 주요 모델을 대신 보여준다."""
        try:
            return {"models": await service.list_adapter_models(adapter, data.base_url, data.api_key), "error": None}
        except InvalidModel as exc:
            raise HTTPException(404, str(exc))
        except AdapterError as exc:
            known = service.known_models(adapter) if exc.code == ErrorCode.NO_API_KEY else []
            return {"models": known, "error": {"code": exc.code, "message": exc.message}}

    @router.get("/models")
    def list_models() -> list[ModelInfo]:
        return service.models()

    @router.post("/models", status_code=201)
    def add_model(data: ModelCreate) -> ModelInfo:
        try:
            return service.add_model(data)
        except InvalidModel as exc:
            raise HTTPException(422, str(exc))
        except DuplicateModel:
            raise DUPLICATE

    @router.patch("/models/{model_id}")
    def update_model(model_id: str, data: ModelUpdate) -> ModelInfo:
        try:
            return service.update_model(model_id, data)
        except ModelNotRegistered:
            raise NOT_FOUND
        except InvalidModel as exc:
            raise HTTPException(422, str(exc))
        except DuplicateModel:
            raise DUPLICATE

    @router.delete("/models/{model_id}", status_code=204)
    def delete_model(model_id: str) -> Response:
        try:
            service.delete_model(model_id)
        except ModelNotRegistered:
            raise NOT_FOUND
        return Response(status_code=204)

    @router.post("/models/{model_id}/test")
    async def test_model(model_id: str) -> ModelStatus:
        try:
            return await service.check(model_id)
        except ModelNotRegistered:
            raise NOT_FOUND

    @router.post("/ask")
    async def ask(request: AskRequest) -> AskResponse:
        try:
            return await service.ask(request)
        except ModelNotRegistered:
            raise NOT_FOUND
        except InvalidModel as exc:
            raise HTTPException(422, str(exc))

    return router
