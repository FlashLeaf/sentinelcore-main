"""Helper script to generate encryption key."""
from backend.memory.crypto import MemoryCrypto

if __name__ == "__main__":
    key = MemoryCrypto.generate_key()
    print("\n" + "="*60)
    print("Generated Encryption Key (add to .env file):")
    print("="*60)
    print(f"\nDATABASE_ENCRYPTION_KEY={key}\n")
    print("="*60)
    print("\nCopy the line above to your .env file")
    print("="*60 + "\n")
