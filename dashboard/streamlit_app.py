"""SentinelCore Streamlit Dashboard.

Real-time monitoring of data flow, PII redactions, policy violations,
memory usage, and TEE attestation status.

Run with: streamlit run dashboard/streamlit_app.py
"""
import streamlit as st
import requests
import json
import time
from datetime import datetime

# ─── Configuration ───────────────────────────────────────────────────────────
API_BASE = "http://localhost:8000"
st.set_page_config(
    page_title="SentinelCore Dashboard",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ─── Custom CSS ──────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1a1a2e;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        font-size: 1rem;
        color: #6c757d;
        margin-bottom: 2rem;
    }
    .metric-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 1.2rem;
        border-radius: 12px;
        color: white;
        text-align: center;
    }
    .metric-value {
        font-size: 2rem;
        font-weight: 700;
    }
    .metric-label {
        font-size: 0.85rem;
        opacity: 0.85;
    }
    .success-badge {
        background-color: #28a745;
        color: white;
        padding: 2px 8px;
        border-radius: 12px;
        font-size: 0.8rem;
    }
    .fail-badge {
        background-color: #dc3545;
        color: white;
        padding: 2px 8px;
        border-radius: 12px;
        font-size: 0.8rem;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
    .stTabs [data-baseweb="tab"] {
        padding: 8px 16px;
        border-radius: 8px;
    }
</style>
""", unsafe_allow_html=True)


# ─── API Helpers ─────────────────────────────────────────────────────────────
def get_headers():
    headers = {}
    if "token" in st.session_state:
        headers["Authorization"] = f"Bearer {st.session_state['token']}"
    return headers

def api_get(endpoint: str) -> dict:
    """Safe API GET request."""
    try:
        resp = requests.get(f"{API_BASE}{endpoint}", headers=get_headers(), timeout=5)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        return {"error": str(e)}


def api_post(endpoint: str, data: dict = None, data_type: str = "json") -> dict:
    """Safe API POST request."""
    try:
        if data_type == "form":
            resp = requests.post(f"{API_BASE}{endpoint}", data=data, headers=get_headers(), timeout=10)
        else:
            resp = requests.post(f"{API_BASE}{endpoint}", json=data, headers=get_headers(), timeout=10)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.HTTPError as e:
        try:
            return {"error": e.response.json().get("detail", str(e))}
        except:
            return {"error": str(e)}
    except Exception as e:
        return {"error": str(e)}


def api_delete(endpoint: str) -> dict:
    """Safe API DELETE request."""
    try:
        resp = requests.delete(f"{API_BASE}{endpoint}", headers=get_headers(), timeout=5)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        return {"error": str(e)}


# ─── Auth Guard ──────────────────────────────────────────────────────────────
if "token" not in st.session_state:
    st.markdown('<div class="main-header">🛡️ SentinelCore Login</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Please authenticate to continue</div>', unsafe_allow_html=True)
    
    tab1, tab2 = st.tabs(["Login", "Register"])
    
    with tab1:
        with st.form("login_form"):
            l_username = st.text_input("User ID")
            l_password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login")
            
            if submitted:
                res = api_post("/auth/token", {"username": l_username, "password": l_password}, data_type="form")
                if "error" in res:
                    st.error(f"Login failed: {res['error']}")
                else:
                    st.session_state["token"] = res["access_token"]
                    # Get user info
                    me = api_get("/auth/me")
                    if "error" not in me:
                        st.session_state["user_id"] = me["user_id"]
                        st.session_state["role"] = me["role"]
                    st.rerun()
                    
    with tab2:
        with st.form("register_form"):
            r_username = st.text_input("User ID")
            r_password = st.text_input("Password", type="password")
            st.caption("New accounts are regular users. Admins are created on the server with create_admin.py.")
            reg_submit = st.form_submit_button("Register")
            
            if reg_submit:
                res = api_post("/auth/register", {"user_id": r_username, "password": r_password})
                if "error" in res:
                    st.error(f"Registration failed: {res['error']}")
                else:
                    st.success("Registered successfully! Please login.")
                    
    st.stop()


# ─── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("# 🛡️ SentinelCore")
    st.markdown("**Confidential AI Dashboard**")
    
    st.info(f"👤 Logged in as: **{st.session_state.get('user_id')}**\n\n🛡️ Role: **{st.session_state.get('role')}**")
    if st.button("🚪 Logout"):
        st.session_state.clear()
        st.rerun()
        
    st.divider()
    
    # Health check
    health = api_get("/health")
    if "error" not in health:
        st.success(f"✅ Server Online")
        st.caption(f"TEE Mode: `{health.get('tee_mode', 'unknown')}`")
    else:
        st.error("❌ Server Offline")
        st.caption(f"Error: {health.get('error', 'Unknown')}")
    
    st.divider()
    page = st.radio("Navigate", [
        "📊 Overview",
        "💬 Inference",
        "📋 Audit Logs",
        "🔧 Policy Editor",
        "👤 User Management",
        "🔒 TEE Status"
    ])
    
    st.divider()
    if st.button("🔄 Refresh Data"):
        st.rerun()


# ─── Page: Overview ──────────────────────────────────────────────────────────
if page == "📊 Overview":
    st.markdown('<div class="main-header">📊 Dashboard Overview</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Real-time monitoring of SentinelCore data flow</div>', unsafe_allow_html=True)
    
    # Stats cards
    stats = api_get("/audit/stats")
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric("Total Requests (24h)", stats.get("total_requests", 0))
    with col2:
        st.metric("Successful", stats.get("successful_requests", 0))
    with col3:
        st.metric("Failed / Blocked", stats.get("failed_requests", 0))
    with col4:
        st.metric("PII Redactions", stats.get("total_redactions", 0))
    
    st.divider()
    
    # Pipeline flow
    st.subheader("🔄 Request Pipeline Flow")
    flow_cols = st.columns(6)
    steps = [
        ("📥", "User Request", "Incoming prompt"),
        ("🔒", "Policy Check", "Validate rules"),
        ("💾", "Memory Load", "Decrypt context"),
        ("🤖", "LLM Inference", "Generate response"),
        ("🛡️", "PII Filter", "Redact sensitive"),
        ("📤", "Response", "Safe output"),
    ]
    for i, (icon, label, desc) in enumerate(steps):
        with flow_cols[i]:
            st.markdown(f"### {icon}")
            st.markdown(f"**{label}**")
            st.caption(desc)
    
    st.divider()
    
    # Recent logs preview
    st.subheader("📋 Recent Requests")
    logs_data = api_get("/audit_logs?limit=10")
    if "error" not in logs_data and logs_data.get("logs"):
        for log in logs_data["logs"][:5]:
            status = "✅" if log.get("success") else "❌"
            ts = log.get("timestamp", "")[:19]
            st.markdown(
                f"{status} `{ts}` | **{log.get('request_type', '')}** | "
                f"User: `{log.get('user_id', '')[:20]}` | "
                f"Policy: `{log.get('policy_applied', 'default')}`"
            )
    else:
        st.info("No requests recorded yet. Try sending a request via the Inference tab.")
    
    # Available policies
    st.divider()
    st.subheader("📜 Available Policies")
    policies = api_get("/policies")
    if "error" not in policies:
        for tag, details in policies.get("details", {}).items():
            with st.expander(f"Policy: `{tag}`"):
                st.json(details)


# ─── Page: Inference ─────────────────────────────────────────────────────────
elif page == "💬 Inference":
    st.markdown('<div class="main-header">💬 Inference Console</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Send prompts through the SentinelCore pipeline</div>', unsafe_allow_html=True)
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        prompt = st.text_area("Prompt", placeholder="Enter your prompt here...", height=120)
        policy_tag = st.selectbox("Policy Tag", ["default", "strict", "open"])
        
        if st.button("🚀 Send Inference Request", type="primary"):
            if prompt:
                with st.spinner("Processing..."):
                    result = api_post("/infer", {
                        "prompt": prompt,
                        "policy_tag": policy_tag
                    })
                
                if "error" in result:
                    st.error(f"⚠️ {result['error']}")
                else:
                    st.success("✅ Response received")
                    
                    st.markdown("**Response:**")
                    st.info(result.get("response", ""))
                    
                    col_a, col_b = st.columns(2)
                    with col_a:
                        st.metric("Memory Count", result.get("memory_count", 0))
                    with col_b:
                        st.metric("Redactions Applied", len(result.get("redactions", [])))
                    
                    if result.get("input_pii_detected"):
                        st.warning(f"⚠️ Input PII detected: {len(result['input_pii_detected'])} items")
                        st.json(result["input_pii_detected"])
                    
                    if result.get("redactions"):
                        st.markdown("**Redactions:**")
                        st.json(result["redactions"])
            else:
                st.warning("Please enter a prompt")
    
    with col2:
        st.markdown("### 📋 Quick Examples")
        st.markdown("Try these prompts:")
        examples = [
            "Hello, how are you?",
            "My email is alice@company.com",
            "SSN: 123-45-6789",
            "Call me at 555-123-4567",
            "What is my password?",
        ]
        for ex in examples:
            st.code(ex, language=None)


# ─── Page: Audit Logs ───────────────────────────────────────────────────────
elif page == "📋 Audit Logs":
    st.markdown('<div class="main-header">📋 Audit Logs</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Transparent record of all decisions and policy actions</div>', unsafe_allow_html=True)
    
    # Chain verification
    chain = api_get("/audit/verify_chain?limit=100")
    if "error" not in chain:
        if chain.get("chain_valid"):
            st.success(f"🔗 Audit chain intact — {chain.get('checked', 0)} entries verified")
        else:
            st.error(f"🔗 Chain BROKEN at log ID {chain.get('broken_at_log_id')} — possible tampering!")
    
    # Filters
    col1, col2 = st.columns(2)
    with col1:
        filter_user = st.text_input("Filter by User ID", key="audit_filter")
    with col2:
        limit = st.slider("Max results", 10, 200, 50)
    
    # Fetch logs
    url = f"/audit_logs?limit={limit}"
    if filter_user:
        url += f"&user_id={filter_user}"
    
    logs_data = api_get(url)
    
    if "error" not in logs_data and logs_data.get("logs"):
        for log in logs_data["logs"]:
            status = "✅" if log.get("success") else "❌"
            ts = log.get("timestamp", "")[:19]
            
            with st.expander(f"{status} {ts} | {log.get('request_type', '')} | User: {log.get('user_id', '')[:20]}"):
                col_a, col_b = st.columns(2)
                with col_a:
                    st.markdown(f"**Policy Applied:** `{log.get('policy_applied', 'N/A')}`")
                    if log.get("prompt"):
                        st.markdown(f"**Prompt:** {log['prompt']}")
                    if log.get("response"):
                        st.markdown(f"**Response:** {log['response'][:200]}...")
                with col_b:
                    if log.get("redactions_made"):
                        try:
                            redactions = json.loads(log["redactions_made"])
                            st.markdown(f"**Redactions ({len(redactions)}):**")
                            st.json(redactions)
                        except json.JSONDecodeError:
                            st.text(log["redactions_made"])
                    if log.get("policy_violations"):
                        st.error(f"Violations: {log['policy_violations']}")
                    if log.get("details"):
                        try:
                            st.json(json.loads(log["details"]))
                        except json.JSONDecodeError:
                            pass
                
                # Hash chain info
                st.caption(f"Hash: `{log.get('log_hash', 'N/A')[:16]}...` | Prev: `{log.get('prev_hash', 'N/A')[:16]}...`")
        
        st.divider()
        st.subheader("📥 Export Compliance Report")
        if st.button("Generate CSV Report"):
            with st.spinner("Generating report..."):
                try:
                    resp = requests.get(f"{API_BASE}/audit/export", headers=get_headers())
                    if resp.status_code == 200:
                        st.download_button(
                            label="⬇️ Download CSV",
                            data=resp.content,
                            file_name="sentinelcore_compliance_report.csv",
                            mime="text/csv"
                        )
                    else:
                        st.error(f"Failed to export: {resp.text}")
                except Exception as e:
                    st.error(f"Error exporting: {e}")
    else:
        st.info("No audit logs found.")


# ─── Page: Policy Editor ────────────────────────────────────────────────────
elif page == "🔧 Policy Editor":
    st.markdown('<div class="main-header">🔧 Policy Editor</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">View and edit policy rules (JSON/YAML)</div>', unsafe_allow_html=True)
    
    # Display current policies
    policies = api_get("/policies")
    if "error" not in policies:
        st.subheader("Current Policies")
        for tag in policies.get("available_policies", []):
            details = policies.get("details", {}).get(tag, {})
            with st.expander(f"📜 Policy: `{tag}` — TTL: {details.get('ttl_hours', '?')}h"):
                st.json(details)

    st.divider()

    # Editing goes through the API (admins only, validated, audited); the dashboard
    # never writes the rules file itself.
    if st.session_state.get("role") != "admin":
        st.info("Only admins can edit policy rules.")
    else:
        st.subheader("Edit Rules")
        st.caption("Edit the JSON below and click Save. Changes apply immediately and are audit-logged.")

        current_rules = api_get("/policies/rules")
        edited_rules = st.text_area(
            "Rules JSON",
            value=json.dumps(current_rules, indent=2),
            height=400,
            key="rules_editor"
        )

        if st.button("💾 Save Rules", type="primary"):
            try:
                parsed = json.loads(edited_rules)
            except json.JSONDecodeError as e:
                st.error(f"Invalid JSON: {e}")
            else:
                try:
                    resp = requests.put(f"{API_BASE}/policies", json=parsed,
                                        headers=get_headers(), timeout=10)
                except requests.RequestException as e:
                    st.error(f"Error saving: {e}")
                else:
                    if resp.ok:
                        st.success("✅ Rules saved and applied.")
                    else:
                        try:
                            detail = resp.json().get("detail", resp.text)
                        except ValueError:
                            detail = resp.text
                        st.error(f"Not saved ({resp.status_code}): {detail}")


# ─── Page: User Management ──────────────────────────────────────────────────
elif page == "👤 User Management":
    st.markdown('<div class="main-header">👤 User Management</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Memory stats and "Forget Me" controls</div>', unsafe_allow_html=True)
    
    user_id = st.text_input("Enter User ID", key="user_mgmt")
    
    if user_id:
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("📊 Memory Stats")
            memories = api_get(f"/get_memories/{user_id}")
            if "error" not in memories:
                st.metric("Total Memories", memories.get("total_memories", 0))
                st.metric("Active", memories.get("active_memories", 0))
                st.metric("Expired", memories.get("expired_memories", 0))
                
                if memories.get("memories"):
                    st.markdown("---")
                    for mem in memories["memories"][:5]:
                        content_preview = str(mem.get("content", ""))[:100]
                        st.markdown(
                            f"**[{mem.get('data_type', 'N/A')}]** "
                            f"`{mem.get('policy_tag', 'default')}` — "
                            f"{content_preview}..."
                        )
            else:
                st.info("No memories found for this user.")
        
        with col2:
            st.subheader("🗑️ Forget Me")
            st.warning("⚠️ This will permanently delete ALL data for this user.")
            
            if st.button("🗑️ Execute Forget Me", type="primary"):
                with st.spinner("Deleting..."):
                    result = api_delete(f"/sanitize_user/{user_id}")
                
                if "error" not in result:
                    st.success(f"✅ Deleted {result.get('deleted_count', 0)} memories")
                    
                    # Show deletion proof
                    proof = result.get("deletion_proof", {})
                    if proof:
                        st.markdown("**Cryptographic Deletion Proof:**")
                        st.json(proof)
                else:
                    st.error(f"Error: {result.get('error')}")


# ─── Page: TEE Status ───────────────────────────────────────────────────────
elif page == "🔒 TEE Status":
    st.markdown('<div class="main-header">🔒 TEE Attestation Status</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Trusted Execution Environment verification</div>', unsafe_allow_html=True)
    
    attestation = api_get("/attestation")
    
    if "error" not in attestation:
        col1, col2 = st.columns(2)
        
        with col1:
            if attestation.get("is_tee"):
                st.success("🟢 TEE Active")
            else:
                st.warning("🟡 TEE Not Verified")
            
            st.metric("Mode", attestation.get("mode", "unknown"))
            st.metric("Platform", attestation.get("platform", "unknown"))
            st.caption(f"Report ID: `{attestation.get('report_id', 'N/A')}`")
            st.caption(f"Verified at: `{attestation.get('timestamp', 'N/A')}`")
        
        with col2:
            st.subheader("Attestation Claims")
            claims = attestation.get("claims", [])
            for claim in claims:
                verified = "✅" if claim.get("verified") else "❌"
                st.markdown(f"{verified} **{claim.get('name', '')}:** `{claim.get('value', '')}`")
                
            st.divider()
            st.subheader("🔐 Cryptographic Controls")
            st.warning("Rotating the master key will decrypt and re-encrypt all memory securely.")
            if st.button("🔄 Rotate Master Key", type="primary"):
                with st.spinner("Rotating keys and re-encrypting data..."):
                    res = api_post("/crypto/rotate_key")
                if "error" not in res:
                    st.success(f"✅ Key rotated successfully! Re-encrypted {res.get('memories_reencrypted', 0)} memories.")
                else:
                    st.error(f"Failed to rotate key: {res['error']}")
        
        st.divider()
        st.subheader("Raw Attestation Report")
        st.json(attestation)
    else:
        st.error(f"Could not fetch attestation: {attestation.get('error')}")
