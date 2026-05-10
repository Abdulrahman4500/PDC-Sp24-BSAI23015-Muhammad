import time
import asyncio
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


# Custom middleware

YOUR_STUDENT_ID = "BSAI23015"   # <-- replace

class StudentIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Student-ID"] = YOUR_STUDENT_ID
        return response


# CIRCUIT BREAKER
# States:
#   CLOSED   = everything works, requests go through normally
#   OPEN     = too many failures, requests are blocked instantly (fallback returned)
#   HALF-OPEN = cooling-down period over, one test request allowed through

class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, recovery_timeout: int = 15):
        self.failure_threshold = failure_threshold   # how many failures before opening
        self.recovery_timeout = recovery_timeout     # seconds to wait before trying again
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "CLOSED"

    def get_state(self) -> str:
        # If circuit is OPEN, check whether the recovery timeout has elapsed
        if self.state == "OPEN":
            elapsed = time.time() - self.last_failure_time
            if elapsed >= self.recovery_timeout:
                self.state = "HALF-OPEN"
        return self.state

    def record_success(self):
        self.failure_count = 0
        self.state = "CLOSED"

    def record_failure(self):
        self.failure_count += 1
        self.last_failure_time = time.time()
        if self.failure_count >= self.failure_threshold:
            self.state = "OPEN"


# One shared circuit breaker instance for the LLM calls
llm_breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=15)


# MOCK LLM
async def call_llm_api(prompt: str, force_fail: bool = False) -> str:

    if force_fail:
        await asyncio.sleep(10)
        raise TimeoutError("LLM API timed out after 10 seconds")

    await asyncio.sleep(0.3)
    return f"AI response to: '{prompt}'"


# FASTAPI APP
app = FastAPI(title="StudySync — Circuit Breaker Demo")
app.add_middleware(StudentIDMiddleware)


@app.get("/")
async def root():
    return {"message": "StudySync API running", "student_id": YOUR_STUDENT_ID}


# ENDPOINT WITHOUT circuit breaker (the broken version)
@app.post("/generate-broken")
async def generate_broken(request: Request):

    body = await request.json()
    prompt = body.get("prompt", "Hello")
    force_fail = body.get("force_fail", False)

    # No protection — if LLM dies, we die with it
    result = await call_llm_api(prompt, force_fail=force_fail)
    return {"result": result, "circuit_breaker": "disabled"}


# ENDPOINT WITH circuit breaker
@app.post("/generate")
async def generate(request: Request):

    body = await request.json()
    prompt = body.get("prompt", "Hello")
    force_fail = body.get("force_fail", False)

    state = llm_breaker.get_state()

    # If circuit is OPEN, return fallback immediately — don't even try the LLM
    if state == "OPEN":
        return JSONResponse(
            status_code=503,
            content={
                "result": "AI is temporarily unavailable. Please try again shortly.",
                "circuit_state": "OPEN",
                "fallback": True
            }
        )

    # Otherwise, try the LLM call
    try:
        result = await asyncio.wait_for(
            call_llm_api(prompt, force_fail=force_fail),
            timeout=5.0   # hard timeout
        )
        llm_breaker.record_success()
        return {
            "result": result,
            "circuit_state": llm_breaker.state,
            "fallback": False
        }

    except Exception as e:
        llm_breaker.record_failure()
        new_state = llm_breaker.get_state()
        return JSONResponse(
            status_code=503,
            content={
                "result": "AI is temporarily unavailable. Please try again shortly.",
                "circuit_state": new_state,
                "error": str(e),
                "fallback": True,
                "failures_so_far": llm_breaker.failure_count
            }
        )


# STATUS
@app.get("/circuit-status")
async def circuit_status():
    return {
        "state": llm_breaker.get_state(),
        "failure_count": llm_breaker.failure_count,
        "failure_threshold": llm_breaker.failure_threshold,
        "recovery_timeout_seconds": llm_breaker.recovery_timeout
    }


# RESET endpoint
@app.post("/circuit-reset")
async def circuit_reset():
    llm_breaker.record_success()
    return {"message": "Circuit breaker reset to CLOSED", "state": llm_breaker.state}
