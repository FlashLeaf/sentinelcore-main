"""TEE enclave context.

Records the attestation result and an in-memory log of operations, and builds
the SHA-256 receipts that deletions return. It is not a security boundary yet:
the TEE is simulated, so nothing runs in hardware isolation, and the encryption
key is used whether or not attestation passed.
"""
import hashlib
import json
import time
from collections.abc import Callable
from functools import wraps

from backend.config import settings
from backend.tee.attestation import TEEAttestationService
from backend.timeutil import utc_iso


class DeletionProof:
    """SHA-256 receipt of a deletion: which memories were deleted, and when."""

    def __init__(self, user_id: str, deleted_ids: list, timestamp: str, attestation_token: str):
        self.user_id = user_id
        self.deleted_ids = deleted_ids
        self.timestamp = timestamp
        self.attestation_token = attestation_token
        self.proof_hash = self._compute_proof()

    def _compute_proof(self) -> str:
        """Compute SHA-256 hash as deletion proof."""
        payload = json.dumps({
            "user_id": self.user_id,
            "deleted_ids": sorted(self.deleted_ids),
            "timestamp": self.timestamp,
            "attestation_token": self.attestation_token
        }, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()

    def to_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "deleted_count": len(self.deleted_ids),
            "deleted_ids": self.deleted_ids,
            "timestamp": self.timestamp,
            "attestation_token": self.attestation_token[:16] + "...",
            "proof_hash": self.proof_hash,
            "verification": "SHA-256(user_id + sorted_ids + timestamp + attestation_token)"
        }


class EnclaveContext:
    """Attestation result and an in-memory log of enclave operations.

    Nothing waits for attestation yet. With a real TEE, the encryption key would
    be released only after attestation passed.
    """

    def __init__(self, attestation_service: TEEAttestationService):
        self.attestation = attestation_service
        self._verified = False
        self._operation_log = []

    def verify_and_enter(self) -> bool:
        """
        Run attestation and record the result. Nothing is gated on it yet.

        Returns:
            True only if a real TEE passed attestation; False in simulated mode.
        """
        report = self.attestation.verify_attestation()
        self._verified = report.is_tee

        self._operation_log.append({
            "operation": "enclave_entry",
            "timestamp": utc_iso(),
            "attestation_verified": self._verified,
            "mode": report.mode
        })

        return self._verified

    @property
    def is_verified(self) -> bool:
        """Check if enclave context has been verified."""
        return self._verified

    def create_deletion_proof(self, user_id: str, deleted_ids: list) -> DeletionProof:
        """
        Create cryptographic proof of data deletion.

        Args:
            user_id: User whose data was deleted
            deleted_ids: List of record IDs that were deleted

        Returns:
            DeletionProof with SHA-256 hash
        """
        report = self.attestation.verify_attestation()
        timestamp = utc_iso()

        proof = DeletionProof(
            user_id=user_id,
            deleted_ids=deleted_ids,
            timestamp=timestamp,
            attestation_token=report.token
        )

        self._operation_log.append({
            "operation": "data_deletion",
            "timestamp": timestamp,
            "user_id": user_id,
            "deleted_count": len(deleted_ids),
            "proof_hash": proof.proof_hash
        })

        return proof

    def get_operation_log(self) -> list:
        """Get log of all operations performed in this enclave context."""
        return self._operation_log.copy()


def execute_in_enclave(func: Callable) -> Callable:
    """Decorator for functions meant to run inside the TEE enclave.

    Adds metadata to a dict result saying whether it really ran in a verified
    TEE; in simulated mode it did not.
    """
    @wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        result = func(*args, **kwargs)
        elapsed = time.time() - start_time

        # If result is a dict, add enclave metadata
        if isinstance(result, dict):
            simulated = settings.tee_mode == "simulated"
            result["_enclave_metadata"] = {
                "executed_in_tee": not simulated and enclave_context.is_verified(),
                "simulated": simulated,
                "function": func.__name__,
                "execution_time_ms": round(elapsed * 1000, 2)
            }

        return result

    return wrapper


# Global enclave context

_attestation_service = TEEAttestationService(mode=settings.tee_mode)
enclave_context = EnclaveContext(_attestation_service)
