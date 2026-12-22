"""SentinelCore FastAPI Application."""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from backend.api import audit, auth, crypto, gateway, infer, memory, policy
from backend.config import settings
from backend.database import init_db
from backend.limiter import limiter
from backend.timeutil import utc_iso


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup
    print("🚀 Starting SentinelCore...")
    init_db()
    print("✅ Database initialized")

    # Refuse to run with a key that cannot read this database.
    from backend.database import SessionLocal
    from backend.memory.key_check import settle_pending_key, verify_key_matches_database
    from backend.memory.store import memory_store
    db = SessionLocal()
    try:
        pending = settings.database_encryption_key_pending
        if pending:
            # A key rotation stopped part-way: keep whichever key the data uses.
            before = settings.database_encryption_key
            memory_store.use_key(settle_pending_key(db, settings.env_file_path, before, pending))
            settings.database_encryption_key_pending = None
            print("🔑 Finished an interrupted key rotation" if settings.database_encryption_key != before
                  else "🔑 Dropped the new key of a key rotation that never committed")
        verify_key_matches_database(db, memory_store.crypto)
    finally:
        db.close()
    print("🔑 Encryption key verified against the database")

    # Expired memories: delete now, then every few minutes.
    import asyncio

    from backend.memory.cleanup import delete_expired_now, run_periodically
    print(f"🧹 Deleted {delete_expired_now()} expired memories")
    cleanup_task = asyncio.create_task(
        run_periodically(settings.memory_cleanup_interval_minutes * 60))

    # TEE attestation check
    from backend.tee.enclave import enclave_context
    verified = enclave_context.verify_and_enter()
    if settings.tee_mode == "simulated":
        print("🔒 TEE: simulated. No hardware isolation; attestation reports are not real.")
    else:
        print(f"🔒 TEE Mode: {settings.tee_mode} | Verified: {verified}")

    yield

    # Shutdown
    cleanup_task.cancel()
    print("👋 Shutting down SentinelCore...")


# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    description="A FastAPI gateway in front of an LLM: encrypted stored context, per-policy "
                "retention and PII rules, and a tamper-evident audit log.",
    version="1.0.0",
    lifespan=lifespan
)

# Register slowapi exception handler
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers

app.include_router(auth.router)
app.include_router(infer.router)
app.include_router(memory.router)
app.include_router(audit.router)
app.include_router(crypto.router)
app.include_router(policy.router)
app.include_router(gateway.router)

# Mount dashboard static files (fallback HTML dashboard)

dashboard_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "dashboard")
if os.path.exists(dashboard_path):
    app.mount("/dashboard", StaticFiles(directory=dashboard_path, html=True), name="dashboard")


@app.get("/")
async def root():
    """Root endpoint - redirect to dashboard."""
    return RedirectResponse(url="/dashboard/index.html")


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": utc_iso(),
        "tee_mode": settings.tee_mode
    }


@app.get("/attestation")
async def get_attestation():
    """Get TEE attestation report."""
    from backend.tee.enclave import enclave_context
    report = enclave_context.attestation.verify_attestation()
    return report.to_dict()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
