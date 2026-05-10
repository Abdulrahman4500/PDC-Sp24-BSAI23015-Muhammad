import httpx
import time
import asyncio

BASE = "http://127.0.0.1:8000"


def print_header(text: str):
    print("\n" + "=" * 55)
    print(f"  {text}")
    print("=" * 55)


def print_response(label: str, r: httpx.Response):
    data = r.json()
    state = data.get("circuit_state", "N/A")
    result = data.get("result", "")
    fallback = data.get("fallback", False)
    failures = data.get("failures_so_far", "")
    tag = "[FALLBACK]" if fallback else "[  OK   ]"
    extra = f"  failures={failures}" if failures else ""
    print(f"  {tag}  state={state:<10}{extra}")
    print(f"           {result[:60]}")


# TEST 1: Without circuit breaker — server hangs on every failure
async def test_broken_endpoint():
    print_header("TEST 1 — Broken endpoint (no circuit breaker)")
    print("  Sending ONE failing request to /generate-broken")
    print("  Watch how the server hangs for the full timeout...\n")

    start = time.time()
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            r = await client.post(f"{BASE}/generate-broken",
                                  json={"prompt": "Explain recursion", "force_fail": True})
            print(f"  Response: {r.status_code} in {time.time()-start:.1f}s")
        except Exception as e:
            print(f"  Server hung for {time.time()-start:.1f}s then errored: {e}")

    print("\n Server was BLOCKED for the entire duration.")
    print(" All other users would be waiting too.")


# TEST 2: With circuit breaker — trips after 3 failures, then fast fallback
async def test_circuit_breaker():
    async with httpx.AsyncClient(timeout=30) as client:

        # Reset circuit to clean state
        await client.post(f"{BASE}/circuit-reset")

        print_header("TEST 2 — Fixed endpoint (circuit breaker ON)")
        print("  Step A: Sending 3 failing requests to trip the circuit...\n")

        for i in range(1, 4):
            start = time.time()
            r = await client.post(f"{BASE}/generate",
                                  json={"prompt": "Explain recursion", "force_fail": True})
            elapsed = time.time() - start
            print(f"  Request {i} ({elapsed:.1f}s): ", end="")
            print_response(f"request {i}", r)

        # Check circuit is now OPEN
        status = (await client.get(f"{BASE}/circuit-status")).json()
        print(f"\n  Circuit is now: {status['state']}")

        print("\n  Step B: Sending more requests — circuit is OPEN, instant fallback...\n")

        for i in range(1, 4):
            start = time.time()
            r = await client.post(f"{BASE}/generate",
                                  json={"prompt": "Explain recursion", "force_fail": False})
            elapsed = time.time() - start
            print(f"  Request {i} ({elapsed:.3f}s — instant): ", end="")
            print_response(f"request {i}", r)

        print("\n Server stayed responsive the entire time.")
        print("      Fallback responses returned in milliseconds, not seconds.")

        print("\n  Step C: Waiting 15s for recovery timeout, then retrying...\n")
        for remaining in range(15, 0, -1):
            print(f"\r  Waiting... {remaining}s ", end="", flush=True)
            await asyncio.sleep(1)

        r = await client.post(f"{BASE}/generate",
                               json={"prompt": "Explain recursion", "force_fail": False})
        print(f"\n\n  After recovery — circuit state: {r.json().get('circuit_state')}")
        print(f"  Result: {r.json().get('result')}")
        print("\n Circuit closed automatically after recovery timeout.")


# TEST 3: Verify the X-Student-ID header is present
async def test_student_id_header():
    print_header("TEST 3 — X-Student-ID header check")
    async with httpx.AsyncClient() as client:
        r = await client.get(f"{BASE}/")
        header = r.headers.get("x-student-id", "MISSING")
        if header == "MISSING":
            print(" X-Student-ID header is MISSING — fix this before submitting!")
        else:
            print(f" X-Student-ID: {header}")


# ─────────────────────────────────────────────────────────────
async def main():
    print("\nStudySync — Circuit Breaker Test Suite")
    print("Make sure uvicorn is running before starting this.\n")

    await test_broken_endpoint()
    await test_circuit_breaker()
    await test_student_id_header()

    print("\n" + "=" * 55)
    print("  All tests complete.")
    print("=" * 55 + "\n")


asyncio.run(main())
