# Glossary

The number after each entry is the chapter that explains it.

| Term | Meaning |
|---|---|
| **AEAD** | Authenticated encryption with associated data: encryption that also detects tampering, and can bind extra unencrypted data to the ciphertext. AES-GCM is one. (6) |
| **AES-256-GCM** | The cipher (AES with a 32-byte key) and mode (GCM) SentinelCore uses for memories. (6) |
| **Agent** | A language model in a loop that can call tools and act on their results. (9) |
| **Alembic** | The tool that runs database migrations for SQLAlchemy. (4) |
| **Allow, mask, strip, ask** | The four actions the planned egress policy can take at a sink. (11) |
| **Associated data** | Data authenticated with a ciphertext but not encrypted, such as the owner's ID. (6) |
| **ATLAS** | MITRE's catalogue of attack techniques against AI systems, with IDs like AML.T0051. (10) |
| **Atomic write** | Replacing a file so that readers see the old contents or the new, never a mix: write a temporary file, then rename it over the old one. (6) |
| **Attack success rate (ASR)** | The share of attack attempts that achieve the attacker's goal. Lower is better. (14) |
| **Audit log** | A record of every decision the system made: who, what, which rule, when. (8) |
| **Authentication** | Proving who you are. (5) |
| **Authorization** | Deciding what you may do. (5) |
| **bcrypt** | A deliberately slow, salted password hash. (5) |
| **BOLA** | Broken object level authorization: reading or changing another user's object by changing its ID. (3) |
| **CaMeL** | A research design that splits an agent into a privileged and a quarantined model, with a capability-tracking interpreter. (11) |
| **Characterisation test** | A test that records current behaviour before a change, to prove the change kept it. (12) |
| **CI** | Continuous integration: running the checks automatically on every push. (12) |
| **Confidentiality** | Who may see a piece of data. One half of a label. (11) |
| **Context window** | The maximum amount of text a model can take in one request. (9) |
| **Crypto-shredding** | Deleting data by deleting the only key that can decrypt it. (13) |
| **Data key** | A key that encrypts data, itself encrypted by a master key (envelope encryption). (6) |
| **Detection engineering** | Writing, testing and tuning the rules that turn logs into alerts. (13) |
| **Egress** | Data leaving a system. SentinelCore's main control point. (11) |
| **Embedding** | A list of numbers representing meaning, used to find similar text. (9) |
| **Envelope encryption** | Encrypting data with data keys, and the data keys with a master key held in a key service. (6) |
| **Exfiltration** | Getting data out to an attacker. (10) |
| **Fail closed** | When unsure, refuse. For example, an unknown policy name is an error, not "use the default". (1, 7) |
| **FIDES** | A research planner that labels tool results with confidentiality and integrity lattices and checks policies at tool calls. (11) |
| **File permissions** | On Linux and macOS, who may read and write a file: one digit each for the owner, the group and everyone else. `600` lets only the owner read and write it. (6) |
| **fsync** | A system call that waits until a file's recent writes are on the disk itself, not only in memory, so a power cut cannot undo them. (6) |
| **Hash** | A fixed-size fingerprint of data; any change to the data changes it. (8) |
| **Hash chain** | Log entries where each hash covers the previous entry's hash, so edits break the chain. (8) |
| **HMAC** | A hash computed with a secret key; only key holders can make or check it. JWTs here use HMAC-SHA256. (5, 8) |
| **Information flow control (IFC)** | Tracking labels on data as it moves, and enforcing rules on where it may go. (11) |
| **Integrity** | How much a piece of data can be trusted. The other half of a label. (11) |
| **Jailbreak** | Getting a model to break its own safety rules. (10) |
| **Join** | Combining two labels: integrity takes the lower, confidentiality the stricter. (11) |
| **JWT** | JSON Web Token: a signed token carrying claims like the user's ID and expiry. (5) |
| **KMS** | Key management service: holds master keys and lets you use them without copying them. (6, 13) |
| **Label** | The integrity and confidentiality attached to a piece of content. (11) |
| **Lattice** | The mathematical structure labels form, where any two have a join. (11) |
| **Least privilege** | Giving each account or service only the rights it needs. (5, 13) |
| **Lethal trifecta** | Private data, untrusted content and a way to send data out, in one agent. (9) |
| **Lifespan** | FastAPI's startup and shutdown hook. SentinelCore runs migrations and checks there. (3) |
| **Lock file** | A file pinning the exact version of every dependency. (12) |
| **MCP** | Model Context Protocol: a standard way to connect tools to agents. (9) |
| **MCPTox** | A benchmark for tool poisoning on real MCP servers. (14) |
| **Migration** | A script that moves a database schema from one version to the next. (4) |
| **Nonce** | A number used once; GCM needs a fresh one for every encryption under a key. (6) |
| **ORM** | Object-relational mapper: working with database rows as objects. SQLAlchemy here. (4) |
| **Pending key** | A new encryption key saved in `.env` as `DATABASE_ENCRYPTION_KEY_PENDING` during a rotation, before any data needs it. (6) |
| **PII** | Personally identifiable information: data that points to a person. (7) |
| **Policy** | A named set of rules: blocked words, masking and retention today; egress rules in Phase 2. (7, 11) |
| **Prompt injection** | Text that makes a model follow the attacker's instructions. Direct: typed by the user. Indirect: hidden in content the model reads. (10) |
| **RAG** | Retrieval-augmented generation: adding fetched text to the prompt. SentinelCore's version adds the 5 most recent memories. (9) |
| **Rate limit** | A cap on requests per client per time window. (5) |
| **Regression test** | A test that keeps a fixed bug from coming back. (12) |
| **Rug pull** | A tool that changes its definition after it was approved. (10) |
| **Salt** | Random data mixed into a password hash so equal passwords hash differently. (5) |
| **Sigma** | A vendor-neutral format for detection rules. (13) |
| **SIEM** | Security information and event management: the system that collects logs and runs detections (Splunk, Wazuh). (13) |
| **Sink** | A place where data leaves: tool-call arguments, URLs in answers, the model provider. (11) |
| **SQL injection** | Input that changes the meaning of a database query. Prevented with bound parameters. (4) |
| **STRIDE** | A threat checklist: spoofing, tampering, repudiation, information disclosure, denial of service, elevation of privilege. (10) |
| **Taint** | A mark that data came from an untrusted source, carried along as it is used. (11) |
| **TEE** | Trusted execution environment: hardware that protects data while it is processed. SentinelCore's is simulated. (6) |
| **Threat model** | A written answer to: what are we building, what can go wrong, what do we do about it, and did it work? (10) |
| **Token** | Two meanings: a piece of text a model reads (9), or a credential sent with requests (5). |
| **Tool poisoning** | Hiding instructions in a tool's description. (10) |
| **Transaction** | A group of database changes that happen together or not at all. (4) |
| **TTL** | Time to live: how long data is kept before deletion. (7) |
| **Utility** | The share of user tasks an agent completes. Higher is better. (14) |
