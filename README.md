Abdulrahman Muhammad BSAI23015

## What this fixes
The naive StudySync backend calls the LLM API synchronously with no timeout or failure handling.
When the LLM goes down, the server thread blocks for up to 60 seconds, freezing the entire app for all users.

This implementation adds a **Circuit Breaker** that:
- Tracks consecutive LLM failures
- Opens the circuit after 3 failures (configurable)
- Returns an instant fallback response instead of hanging
- Automatically retries after a 15-second recovery timeout
- Adds the required `X-Student-ID` header to every response via middleware

## Project structure
```
.
├── main.py            # FastAPI app — middleware + circuit breaker + endpoints
├── test_circuit.py    # Test script proving the before/after behaviour
├── requirements.txt   # Python dependencies
└── README.md
```

## How to run

**1. Install dependencies**
```bash
pip install -r requirements.txt
```

**2. Set your student ID**  
Open `main.py` and replace `YOUR-ID-HERE` on line 14 with your actual student ID.

**3. Start the server**
```bash
uvicorn main:app --reload
```
The API will be live at http://127.0.0.1:8000

**4. Run the tests** (in a second terminal)
```bash
python test_circuit.py
```

## API endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Health check |
| POST | `/generate-broken` | LLM call with NO circuit breaker (hangs on failure) |
| POST | `/generate` | LLM call WITH circuit breaker (instant fallback) |
| GET | `/circuit-status` | Inspect current circuit state |
| POST | `/circuit-reset` | Reset circuit to CLOSED for testing |

## Request body for /generate and /generate-broken
```json
{
  "prompt": "Explain recursion",
  "force_fail": false
}
```
Set `force_fail: true` to simulate the LLM API crashing.
