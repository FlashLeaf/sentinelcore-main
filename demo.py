import requests
import json
import time

BASE_URL = "http://localhost:8000"

def print_step(title, data=None):
    print(f"\n{'='*50}")
    print(f"[*] STEP: {title}")
    print(f"{'='*50}")
    if data:
        print(json.dumps(data, indent=2))
        
def main():
    print("Starting SentinelCore Demonstration...")
    time.sleep(1)
    
    # 1. Check Attestation
    print_step("1. Checking TEE Attestation Status")
    try:
        res = requests.get(f"{BASE_URL}/attestation")
        print_step("Attestation Report", res.json())
    except Exception as e:
        print(f"Failed to connect: {e}")
        return

    user_id = f"demo_admin_{int(time.time())}"
    password = "demo_password"
    
    # 1.5 Register and Login
    print_step("1.5 Authenticating as Admin")
    requests.post(f"{BASE_URL}/auth/register", json={
        "user_id": user_id,
        "password": password,
        "role": "admin"
    })
    token_res = requests.post(f"{BASE_URL}/auth/token", data={
        "username": user_id,
        "password": password
    })
    token = token_res.json().get("access_token")
    headers = {"Authorization": f"Bearer {token}"}
    print("Successfully authenticated and received JWT token.")
    
    # 2. Run Inference with PII
    print_step("2. Running Confidential Inference with PII")
    prompt = "Hello, my email is demo@company.com and my SSN is 999-12-3456. What can you do for me?"
    print(f"User Prompt: '{prompt}'")
    
    res = requests.post(f"{BASE_URL}/infer", json={
        "prompt": prompt,
        "policy_tag": "default"
    }, headers=headers)
    print_step("Inference Response", res.json())
    
    # 3. Check Memory (should see 1 active memory)
    print_step("3. Retrieving Encrypted Memories (inside TEE)")
    res = requests.get(f"{BASE_URL}/get_memories/{user_id}", headers=headers)
    print_step("Memory Stats", res.json())
    
    # 4. Trigger Forget Me
    print_step("4. Triggering GDPR 'Forget Me' Request")
    res = requests.delete(f"{BASE_URL}/sanitize_user/{user_id}", headers=headers)
    print_step("Deletion Proof", res.json())
    
    # 5. Check Memory Again
    print_step("5. Verifying Memory Deletion")
    res = requests.get(f"{BASE_URL}/get_memories/{user_id}", headers=headers)
    print_step("Memory Stats After Deletion", res.json())
    
    # 6. Verify Audit Chain
    print_step("6. Verifying Audit Log Hash Chain Integrity")
    res = requests.get(f"{BASE_URL}/audit/verify_chain", headers=headers)
    print_step("Audit Chain Verification", res.json())
    
    print("\n✅ Demonstration Complete!")

if __name__ == "__main__":
    main()
