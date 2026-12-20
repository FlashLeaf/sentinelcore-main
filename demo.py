import json
import os
import time

import requests

BASE_URL = os.getenv("SENTINEL_URL", "http://localhost:8000")

def print_step(title, data=None):
    print(f"\n{'='*50}")
    print(f"[*] STEP: {title}")
    print(f"{'='*50}")
    if data:
        print(json.dumps(data, indent=2))

def login(user_id, password):
    token_res = requests.post(f"{BASE_URL}/auth/token", data={
        "username": user_id,
        "password": password
    })
    token = token_res.json().get("access_token")
    print(f"Authenticated as {user_id} and received a JWT token.")
    return {"Authorization": f"Bearer {token}"}


def main():
    print("Starting SentinelCore Demonstration...")
    time.sleep(1)

    # 1. Check Attestation
    print_step("1. Checking TEE Attestation Status")
    try:
        res = requests.get(f"{BASE_URL}/attestation")
        report = res.json()
        print_step("Attestation Report", report)
    except Exception as e:
        print(f"Failed to connect: {e}")
        return
    if not report.get("is_tee"):
        print("The TEE is simulated: nothing below runs in hardware isolation.")

    user_id = f"demo_user_{int(time.time())}"
    password = "demo_password"

    # 1.5 Register and Login
    print_step("1.5 Registering and Authenticating as a User")
    requests.post(f"{BASE_URL}/auth/register", json={
        "user_id": user_id,
        "password": password
    })
    headers = login(user_id, password)

    # 2. Run Inference with PII
    print_step("2. Running Inference on a Prompt with PII")
    prompt = "Hello, my email is demo@company.com and my SSN is 999-12-3456. What can you do for me?"
    print(f"User Prompt: '{prompt}'")

    res = requests.post(f"{BASE_URL}/infer", json={
        "prompt": prompt,
        "policy_tag": "default"
    }, headers=headers)
    print_step("Inference Response", res.json())

    # 3. Check Memory (should see 1 active memory)
    print_step("3. Retrieving Memories (stored encrypted, decrypted by the server)")
    res = requests.get(f"{BASE_URL}/get_memories/{user_id}", headers=headers)
    print_step("Memory Stats", res.json())

    # 4. Trigger Forget Me
    print_step("4. Triggering GDPR 'Forget Me' Request")
    res = requests.delete(f"{BASE_URL}/sanitize_user/{user_id}", headers=headers)
    print_step("Deletion Receipt", res.json())

    # 5. Check Memory Again
    print_step("5. Verifying Memory Deletion")
    res = requests.get(f"{BASE_URL}/get_memories/{user_id}", headers=headers)
    print_step("Memory Stats After Deletion", res.json())

    # 6. Verify Audit Chain (admin only)
    print_step("6. Verifying Audit Log Hash Chain Integrity")
    admin_id = os.getenv("DEMO_ADMIN_USER")
    admin_password = os.getenv("DEMO_ADMIN_PASSWORD")
    if not (admin_id and admin_password):
        print("Skipped: needs an admin. Create one with `python create_admin.py <user_id>`,")
        print("then set DEMO_ADMIN_USER and DEMO_ADMIN_PASSWORD and run the demo again.")
    else:
        res = requests.get(f"{BASE_URL}/audit/verify_chain", headers=login(admin_id, admin_password))
        print_step("Audit Chain Verification", res.json())

    print("\n✅ Demonstration Complete!")

if __name__ == "__main__":
    main()
