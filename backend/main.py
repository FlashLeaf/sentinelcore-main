"""SentinelCore FastAPI Application."""
from datetime import datetime
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from contextlib import asynccontextmanager

from backend.config import settings
from backend.database import init_db

from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from backend.limiter import limiter


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup
    print("🚀 Starting SentinelCore...")
    init_db()
    print("✅ Database initialized")
    
    # TEE attestation check
    from backend.tee.enclave import enclave_context
    verified = enclave_context.verify_and_enter()
    print(f"🔒 TEE Mode: {settings.tee_mode} | Verified: {verified}")
    
    yield
    
    # Shutdown
    print("👋 Shutting down SentinelCore...")


# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    description="Confidential AI Framework with Policy-Aware Memory and Transparent Audit",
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

# Security headers middleware
from backend.middleware.security import SecurityHeadersMiddleware
app.add_middleware(SecurityHeadersMiddleware)

# Include routers
from fastapi import APIRouter
from backend.api import infer, memory, audit, auth, crypto

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(auth.router)
api_v1.include_router(infer.router)
api_v1.include_router(memory.router)
api_v1.include_router(audit.router)
api_v1.include_router(crypto.router)

app.include_router(api_v1)

# Mount dashboard static files (fallback HTML dashboard)
import os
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
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "tee_mode": settings.tee_mode
    }


@app.get("/attestation")
async def get_attestation():
    """Get TEE attestation report."""
    from backend.tee.enclave import enclave_context
    report = enclave_context.attestation.verify_attestation()
    return report.to_dict()


@app.get("/policies")
async def get_policies():
    """Get available policy configurations."""
    from backend.policy.engine import policy_engine
    policies = policy_engine.get_available_policies()
    return {
        "available_policies": policies,
        "details": {
            tag: policy_engine.get_policy_summary(tag)
            for tag in policies
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
