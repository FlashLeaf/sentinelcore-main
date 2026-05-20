# SentinelCore Technical Roadmap & Known Issues

This document tracks pending tasks, known issues, and future architectural improvements for the SentinelCore project.

## 1. Security & Infrastructure

- **Secrets Management**: Transition from `.env` files to a secure secrets manager (e.g., HashiCorp Vault, AWS Secrets Manager, or Azure Key Vault) for cryptographic keys and MFA secrets.
- **Advanced Rate Limiting**: Implement distributed rate limiting using Redis instead of in-memory stores, to support multi-instance deployments.
- **Input Sanitization**: Implement a comprehensive input validation middleware beyond the current regex-based PII detection to protect against adversarial prompt injections.
- **Monitoring Integration**: Expose a `/metrics` endpoint using Prometheus and set up Grafana dashboards to visualize audit stats, rate limiting drops, and TEE attestation failures.

## 2. Azure Confidential VM (CVM) Integration

- **Hardware Attestation Verification**: The current IMDS integration decodes the JWT but skips signature verification. We need to implement fetching Azure's public JWKS to verify the token signature cryptographically.
- **Secure Boot & vTPM**: Document and enforce Secure Boot and virtual TPM requirements for the Azure CVM deployment pipeline.

## 3. Testing & CI/CD

- **Automated Coverage**: Integrate `pytest-cov` into a GitHub Actions CI pipeline to ensure code coverage doesn't regress below 80%.
- **MFA Flow Testing**: Add end-to-end frontend and backend tests for the new Multi-factor Authentication (TOTP) flows.

## 4. Frontend & User Experience

- **MFA UI Integration**: Update the frontend application to properly handle intermediate MFA tokens, prompting the user for their TOTP code before granting full access.
- **Dashboard Enhancements**: Reflect real-time logging and audit integrity chain status in the admin dashboard.
