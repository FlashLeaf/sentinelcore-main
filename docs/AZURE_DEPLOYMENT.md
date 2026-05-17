# Azure Confidential VM Deployment Guide

## Overview

This guide walks through deploying SentinelCore to an Azure Confidential VM with AMD SEV-SNP for true TEE-based confidential computing.

## Prerequisites

- Azure subscription with access to DCsv3-series VMs
- Azure CLI installed and configured
- Docker installed locally
- Basic knowledge of Azure services

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│  Azure Confidential VM (DCsv3-series, AMD SEV-SNP)      │
│                                                          │
│  ┌────────────────────────────────────────────────────┐ │
│  │  SentinelCore Container                            │ │
│  │  - FastAPI Backend                                 │ │
│  │  - Policy Engine                                   │ │
│  │  - Encrypted Memory Store                          │ │
│  │  - PII Filter                                      │ │
│  │  - LLM Service (vLLM)                              │ │
│  └────────────────────────────────────────────────────┘ │
│                                                          │
│  ┌────────────────────────────────────────────────────┐ │
│  │  Encrypted Disk (AES-256)                          │ │
│  └────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
                         ↓
┌─────────────────────────────────────────────────────────┐
│  Azure Database for PostgreSQL (with encryption)        │
└─────────────────────────────────────────────────────────┘
```

## Step 1: Create Azure Confidential VM

### 1.1 Create Resource Group

```bash
az group create \
  --name sentinelcore-rg \
  --location eastus
```

### 1.2 Create Confidential VM

```bash
az vm create \
  --resource-group sentinelcore-rg \
  --name sentinelcore-vm \
  --size Standard_DC4s_v3 \
  --image Ubuntu2204 \
  --admin-username azureuser \
  --generate-ssh-keys \
  --security-type ConfidentialVM \
  --os-disk-security-encryption-type VMGuestStateOnly \
  --enable-secure-boot true \
  --enable-vtpm true
```

**VM Sizes**:
- `Standard_DC2s_v3`: 2 vCPUs, 8 GB RAM (development)
- `Standard_DC4s_v3`: 4 vCPUs, 16 GB RAM (recommended)
- `Standard_DC8s_v3`: 8 vCPUs, 32 GB RAM (production)

### 1.3 Open Ports

```bash
az vm open-port \
  --resource-group sentinelcore-rg \
  --name sentinelcore-vm \
  --port 8000 \
  --priority 1000
```

## Step 2: Setup Azure Database for PostgreSQL

### 2.1 Create PostgreSQL Server

```bash
az postgres flexible-server create \
  --resource-group sentinelcore-rg \
  --name sentinelcore-db \
  --location eastus \
  --admin-user sentinelcore \
  --admin-password <STRONG_PASSWORD> \
  --sku-name Standard_B2s \
  --tier Burstable \
  --storage-size 32 \
  --version 15
```

### 2.2 Configure Firewall

```bash
# Allow Azure services
az postgres flexible-server firewall-rule create \
  --resource-group sentinelcore-rg \
  --name sentinelcore-db \
  --rule-name AllowAzureServices \
  --start-ip-address 0.0.0.0 \
  --end-ip-address 0.0.0.0

# Allow your VM
VM_IP=$(az vm show -d -g sentinelcore-rg -n sentinelcore-vm --query publicIps -o tsv)
az postgres flexible-server firewall-rule create \
  --resource-group sentinelcore-rg \
  --name sentinelcore-db \
  --rule-name AllowVM \
  --start-ip-address $VM_IP \
  --end-ip-address $VM_IP
```

## Step 3: Deploy SentinelCore to VM

### 3.1 SSH into VM

```bash
ssh azureuser@<VM_PUBLIC_IP>
```

### 3.2 Install Docker

```bash
# Update packages
sudo apt-get update

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER

# Install Docker Compose
sudo apt-get install docker-compose-plugin

# Logout and login again for group changes
exit
ssh azureuser@<VM_PUBLIC_IP>
```

### 3.3 Clone and Configure SentinelCore

```bash
# Clone repository (or upload files)
git clone <your-repo-url> sentinelcore
cd sentinelcore

# Create .env file
cp .env.example .env

# Edit .env with production values
nano .env
```

**Required .env values**:
```bash
DATABASE_URL=postgresql://sentinelcore:<PASSWORD>@sentinelcore-db.postgres.database.azure.com:5432/sentinelcore
DATABASE_ENCRYPTION_KEY=<generate-with-generate_key.py>
SECRET_KEY=<generate-strong-secret>
OPENAI_API_KEY=<your-openai-key>
```

### 3.4 Build and Run

```bash
# Build Docker image
docker build -t sentinelcore:latest .

# Run container
docker run -d \
  --name sentinelcore \
  --restart unless-stopped \
  -p 8000:8000 \
  --env-file .env \
  sentinelcore:latest

# Check logs
docker logs -f sentinelcore
```

## Step 4: Verify TEE Attestation

### 4.1 Install Azure Attestation Tools

```bash
# Install Azure CLI
curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash

# Install attestation tools
sudo apt-get install -y tpm2-tools
```

### 4.2 Generate Attestation Report

```bash
# Get TPM quote
sudo tpm2_quote \
  --key-context 0x81000001 \
  --pcr-list sha256:0,1,2,3,4,5,6,7 \
  --message quote.msg \
  --signature quote.sig \
  --qualification test \
  --hash-algorithm sha256 \
  --pcr pcr.bin
```

### 4.3 Verify Attestation

```bash
# This proves the VM is running in a genuine TEE
az attestation verify \
  --attestation-uri https://<attestation-provider>.attest.azure.net \
  --quote quote.msg \
  --signature quote.sig
```

## Step 5: Deploy vLLM (Optional)

For local model inference inside the TEE:

```bash
# Pull vLLM Docker image
docker pull vllm/vllm-openai:latest

# Run vLLM with a small model
docker run -d \
  --name vllm \
  --gpus all \
  -p 8001:8000 \
  vllm/vllm-openai:latest \
  --model mistralai/Mistral-7B-Instruct-v0.2 \
  --dtype half
```

Update `.env`:
```bash
VLLM_ENDPOINT=http://localhost:8001/v1
```

## Step 6: Security Hardening

### 6.1 Enable HTTPS

```bash
# Install Certbot
sudo apt-get install certbot

# Get SSL certificate
sudo certbot certonly --standalone -d <your-domain.com>

# Configure nginx as reverse proxy
sudo apt-get install nginx
```

**nginx config** (`/etc/nginx/sites-available/sentinelcore`):
```nginx
server {
    listen 443 ssl;
    server_name <your-domain.com>;

    ssl_certificate /etc/letsencrypt/live/<your-domain.com>/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/<your-domain.com>/privkey.pem;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

### 6.2 Configure Firewall

```bash
# Enable UFW
sudo ufw enable

# Allow SSH, HTTP, HTTPS
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp

# Deny direct access to app port
sudo ufw deny 8000/tcp
```

## Step 7: Monitoring & Logging

### 7.1 Azure Monitor

```bash
# Install Azure Monitor agent
wget https://aka.ms/dependencyagentlinux -O InstallDependencyAgent-Linux64.bin
sudo sh InstallDependencyAgent-Linux64.bin -s
```

### 7.2 Application Insights

Add to `.env`:
```bash
APPLICATIONINSIGHTS_CONNECTION_STRING=<your-connection-string>
```

## Step 8: Backup & Disaster Recovery

### 8.1 Database Backups

```bash
# Azure automatically backs up PostgreSQL
# Configure retention period
az postgres flexible-server backup create \
  --resource-group sentinelcore-rg \
  --name sentinelcore-db \
  --backup-name manual-backup-$(date +%Y%m%d)
```

### 8.2 VM Snapshots

```bash
# Create VM snapshot
az snapshot create \
  --resource-group sentinelcore-rg \
  --name sentinelcore-snapshot-$(date +%Y%m%d) \
  --source sentinelcore-vm
```

## Verification Checklist

- [ ] VM is DCsv3-series with AMD SEV-SNP
- [ ] Secure Boot and vTPM enabled
- [ ] Attestation report verifies TEE integrity
- [ ] Database connection encrypted (SSL)
- [ ] All memory entries encrypted at rest
- [ ] PII redaction working
- [ ] Audit logs capturing all requests
- [ ] HTTPS enabled with valid certificate
- [ ] Firewall configured
- [ ] Backups scheduled

## Cost Estimation

**Monthly costs (East US)**:
- DC4s_v3 VM: ~$350/month
- PostgreSQL (Burstable B2s): ~$50/month
- Storage (100 GB): ~$10/month
- **Total**: ~$410/month

**Cost optimization**:
- Use Reserved Instances (save 30-40%)
- Auto-shutdown during non-business hours
- Use spot instances for development

## Troubleshooting

### Container won't start
```bash
docker logs sentinelcore
# Check .env file
# Verify database connectivity
```

### Database connection fails
```bash
# Test connection
psql "host=sentinelcore-db.postgres.database.azure.com port=5432 dbname=sentinelcore user=sentinelcore sslmode=require"
```

### Attestation fails
```bash
# Verify VM is confidential
az vm show -g sentinelcore-rg -n sentinelcore-vm --query securityProfile
```

## Next Steps

1. **Phase 4**: Build visual dashboard
2. **Phase 5**: Comprehensive testing
3. **Research**: Document novel contributions
4. **Patent**: File patent application for policy-memory binding

## Resources

- [Azure Confidential Computing](https://learn.microsoft.com/en-us/azure/confidential-computing/)
- [AMD SEV-SNP](https://www.amd.com/en/processors/amd-secure-encrypted-virtualization)
- [vLLM Documentation](https://docs.vllm.ai/)
