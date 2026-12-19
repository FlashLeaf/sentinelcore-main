# 13. Cloud and detection

> **Planned work.** This chapter previews Phases 3 and 4 of the
> [roadmap](../ROADMAP.md). Only the Dockerfile and the audit export exist today.

## Why it matters here

A security tool that runs only on a laptop protects nobody, and a decision that
nobody sees helps nobody respond. Phase 3 runs SentinelCore on AWS the way a company
would, with its keys in a key service. Phase 4 sends its decisions to a SIEM, where
detection rules turn them into alerts. These are the skills cloud security and
detection engineering jobs ask for.

## The idea

### Infrastructure as code

Clicking through a cloud console is not repeatable or reviewable. **Infrastructure
as code** describes the servers, networks and permissions in files.
[Terraform](https://developer.hashicorp.com/terraform) is the common tool:

| Command | Does |
|---|---|
| `terraform plan` | Shows what would change, without changing anything |
| `terraform apply` | Makes the change |
| `terraform destroy` | Removes everything it created |

Because the files are code, they get the same treatment: pull requests, reviews, and
scanners (**tfsec**, **checkov**) that fail the build on a public bucket, an
unencrypted database or a firewall rule open to the internet. `destroy` matters for a
student budget too: forgotten resources keep billing.

### The planned AWS layout

```mermaid
flowchart LR
    I[Internet] -->|HTTPS| ALB[Load balancer, TLS]
    subgraph VPC
      subgraph pub [Public subnets]
        ALB
      end
      subgraph priv [Private subnets]
        ECS[SentinelCore on ECS Fargate] --> RDS[(PostgreSQL on RDS)]
      end
    end
    ECS --> KMS[KMS: master key]
    ECS --> SM[Secrets Manager: SECRET_KEY]
    ECS --> CW[CloudWatch logs]
    CW --> SIEM[Splunk or Wazuh]
    ECS --> S3[S3 with Object Lock: audit anchors]
```

- **Private subnets**: the database cannot be reached from the internet at all.
- **Fargate** runs the container without servers to patch.
- **The shared responsibility model**: AWS secures the hardware and its services;
  you secure your configuration, identities, code and data. Most cloud breaches are
  on your side of that line, through misconfiguration.

### Identity and least privilege

On AWS, the container gets a **role**, not a password. The role's **policy** lists
exactly what it may do. SentinelCore's should look like this, and no wider:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {"Effect": "Allow",
     "Action": ["kms:GenerateDataKey", "kms:Decrypt"],
     "Resource": "arn:aws:kms:ap-south-1:111122223333:key/EXAMPLE-KEY-ID"},
    {"Effect": "Allow",
     "Action": "secretsmanager:GetSecretValue",
     "Resource": "arn:aws:secretsmanager:ap-south-1:111122223333:secret:sentinelcore/secret-key-EXAMPLE"}
  ]
}
```

No `*` in actions or resources. If the container is compromised, the attacker gets
these two abilities, on these two things, and every use shows up in CloudTrail.

### Keys in KMS, and crypto-shredding

Chapter 6 introduced envelope encryption. Phase 3 gives **each user their own data
key**, wrapped by the KMS master key. That enables **crypto-shredding**: to forget a
user, delete their data key. Their data becomes unreadable everywhere at once,
including database backups you cannot edit.

### Detection engineering

The pipeline:

1. **Events.** The gateway writes one structured JSON event per decision, with fixed
   field names (`event`, `user`, `sink`, `action`, `labels`), never free text to parse.
2. **Collection.** CloudWatch ships them to a **SIEM** (Security Information and Event
   Management): Splunk or the open-source Wazuh.
3. **Detections.** Rules that match suspicious patterns and raise alerts.
4. **Response.** A person, or automation, acts on the alert.

Write detections in [Sigma](https://sigmahq.io/), a vendor-neutral format that tools
convert into each SIEM's query language. Every rule names the attack it detects (here,
a MITRE ATLAS technique) and its known false positives.

Treat detections as code: each rule gets a test with an event that **must** fire it
and one that **must not**. Phase 4 replays the attacks from the benchmarks and checks
the expected alerts appear.

### Anchoring the audit log

Chapter 8 showed the hash chain cannot detect a full rewrite or deleted newest
entries. Phase 4 copies the chain's latest hash on a schedule to S3 with **Object
Lock**, which makes objects impossible to change or delete until a set date, even for
the account owner in compliance mode.

## In the code

- `Dockerfile` builds the image (Python 3.11, one Uvicorn worker, a health check).
- `GET /audit/export` (admin only) exports the audit log: today's way to get events out.
- `docs/THREAT_MODEL.md` already maps each threat to ATLAS techniques, which become
  the detection list.

## Try it

Write and convert a Sigma rule for a decision the gateway will make in Phase 2, with
no SIEM needed:

```bash
pip install sigma-cli
sigma plugin install splunk
```

Save as `egress_block_external.yml`:

```yaml
title: Agent tried to send untrusted-influenced data to an outside address
id: 5b0f7c1e-2d7a-4c1b-9a51-3f6f1a2b9c01
status: experimental
description: The gateway blocked or held a send_email call made after the agent read untrusted content.
references:
    - https://atlas.mitre.org/techniques/AML.T0086
author: SentinelCore learning guide
date: 2026-12-19
logsource:
    product: sentinelcore
    service: gateway
detection:
    selection:
        event: egress_decision
        sink: 'tool:send_email'
        influenced_by: untrusted
        action:
            - block
            - ask
    condition: selection
falsepositives:
    - A user asking the agent to reply to someone they have not emailed before
level: high
```

Then:

```bash
sigma check egress_block_external.yml
sigma convert -t splunk --without-pipeline egress_block_external.yml
```

The second command prints the Splunk search:
`event="egress_decision" sink="tool:send_email" influenced_by="untrusted" (action IN ("block", "ask"))`.

Note that ATLAS IDs go in `references`: Sigma's `tags` accept only known namespaces
such as `attack.`, and `sigma check` flags anything else.

## Known gaps

1. **The container runs as root.** The `Dockerfile` has no `USER` line. A bug that
   lets an attacker run code would give them root inside the container. Phase 3
   should add a non-root user.
2. **Keys live in `.env` on the same host** as the data (chapter 6).
3. **No structured security events yet.** The audit log is in the database, and
   leaves only by manual export.

## Build it yourself

1. Write two more Sigma rules from the threat model: many failed logins for one
   account (chapter 5), and a policy file change (`request_type` `policy_update`).
   Give each a test event that should fire and one that should not.
2. Write the Terraform for one piece only: a KMS key with rotation on, and an S3
   bucket with Object Lock and public access blocked. Run `terraform plan` (a plan
   needs AWS credentials but creates nothing) and a scanner such as
   `checkov -d .`, and fix what it reports.
3. If you do apply anything: set an AWS Budgets alarm first, and run
   `terraform destroy` when you finish.

## Check yourself

1. Why is a private subnet a stronger control than a database password?
2. What can an attacker do with the role above if they take over the container? What
   can they not do?
3. How does crypto-shredding delete data that is in a backup you cannot change?
4. Why do detection rules need a test that must **not** fire?
5. What does S3 Object Lock add that the hash chain cannot give on its own?

## Go deeper

- [Terraform: get started on AWS](https://developer.hashicorp.com/terraform/tutorials/aws-get-started)
- [AWS shared responsibility model](https://aws.amazon.com/compliance/shared-responsibility-model/)
- [AWS IAM: security best practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html)
- [Amazon S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html)
- [Sigma rules specification](https://sigmahq.io/docs/basics/rules.html) and the
  [SigmaHQ rule repository](https://github.com/SigmaHQ/sigma)
- [Wazuh documentation](https://documentation.wazuh.com/current/index.html)

Next: [14. Measuring security](14-measuring-security.md)
