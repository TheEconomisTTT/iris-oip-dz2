import json
import math
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError
from starlette.exceptions import HTTPException

from model import INPUT, NAME, OUTPUT, VERSION, predict

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
MODEL_ROUTE = f"/v2/models/{NAME}"
VERSION_PATH = f"{MODEL_ROUTE}/versions/{VERSION}"

features = Redis(
    host="features",
    password=os.environ["REDIS_PASSWORD"],
    socket_connect_timeout=2,
    socket_timeout=2,
    decode_responses=True,
)


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


@app.get("/v2")
async def server_metadata():
    return {"name": NAME, "version": VERSION, "extensions": []}


@app.get("/v2/health/live")
async def live():
    return {"live": True}


@app.get("/v2/health/ready")
async def ready():
    # Импорт model завершается только после загрузки графа с PVC.
    return {"ready": True, "live": True}


@app.get(MODEL_ROUTE + "/ready")
@app.get(VERSION_PATH + "/ready")
async def model_ready():
    return {"name": NAME, "ready": True}


@app.get(MODEL_ROUTE)
@app.get(VERSION_PATH)
async def model_metadata():
    return {
        "name": NAME,
        "versions": [VERSION],
        "platform": "onnx_onnxv1",
        "inputs": [INPUT],
        "outputs": [OUTPUT],
    }


def check_parameters(obj: dict):
    params = obj.get("parameters", {})
    if not isinstance(params, dict):
        raise HTTPException(400, "parameters must be an object")
    for value in params.values():
        if not isinstance(value, (str, bool, int, float)):
            raise HTTPException(400, "Invalid parameter value")
        if isinstance(value, float) and not math.isfinite(value):
            raise HTTPException(400, "Invalid numeric parameter")


def get_tensor(items, name: str) -> dict:
    if not isinstance(items, list) or len(items) != 1:
        raise HTTPException(400, f"Expected one tensor named {name}")
    tensor = items[0]
    if not isinstance(tensor, dict) or tensor.get("name") != name:
        raise HTTPException(400, f"Expected tensor named {name}")
    check_parameters(tensor)
    return tensor


def parse_input(body) -> list:
    if not isinstance(body, dict) or not isinstance(body.get("id", ""), str):
        raise HTTPException(400, "Expected an object with an optional string id")
    check_parameters(body)
    if "outputs" in body:
        get_tensor(body["outputs"], OUTPUT["name"])

    tensor = get_tensor(body.get("inputs"), INPUT["name"])
    shape = tensor.get("shape")
    if shape != INPUT["shape"] or any(type(n) is not int for n in shape):
        raise HTTPException(400, "Expected shape [1, 4]")
    if tensor.get("datatype") != INPUT["datatype"]:
        raise HTTPException(400, "Expected datatype FP32")

    data = tensor.get("data")
    if isinstance(data, list) and len(data) == 1:
        data = data[0]
    if not isinstance(data, list) or len(data) != 4:
        raise HTTPException(400, "Expected four input values")
    for value in data:
        if type(value) not in (int, float) or not -3.4028235e38 <= value <= 3.4028235e38:
            raise HTTPException(400, "Expected finite FP32 numbers")
    return data


async def get_petals(feature_id: str) -> list[float]:
    if not isinstance(feature_id, str) or not feature_id:
        raise HTTPException(400, "Expected a non-empty feature_id")
    try:
        values = await features.hmget(f"iris:{feature_id}", "length", "width")
    except RedisError:
        raise HTTPException(503, "Feature database unavailable") from None
    if None in values:
        raise HTTPException(404, "Features not found")
    try:
        petals = [float(value) for value in values]
        if not all(-3.4028235e38 <= value <= 3.4028235e38 for value in petals):
            raise ValueError
        return petals
    except ValueError:
        raise HTTPException(503, "Invalid stored features") from None


@app.post(MODEL_ROUTE + "/infer")
@app.post(VERSION_PATH + "/infer")
async def infer(request: Request):
    try:
        body = json.loads(await request.body())
        if isinstance(body, dict) and isinstance(body.get("id"), str):
            body["id"].encode("utf-8")
    except (ValueError, RecursionError):
        raise HTTPException(400, "Invalid JSON or request id") from None

    values = parse_input(body)
    parameters = body.get("parameters", {})
    if "feature_id" in parameters:
        # Два измерения чашелистика поступают от клиента, два измерения лепестка — из Redis.
        values[2:] = await get_petals(parameters["feature_id"])
    result = {
        "model_name": NAME,
        "model_version": VERSION,
        "outputs": [{**OUTPUT, "data": predict(values)}],
    }
    if "id" in body:
        result["id"] = body["id"]
    return result
