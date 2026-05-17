from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import os
import base64


class MemoryCrypto:
    """Cryptographic utilities for memory encryption/decryption."""
    
    def __init__(self, master_key: str):
        """
        Initialize crypto with master key.
        
        Args:
            master_key: Base64-encoded 32-byte key
        """
        self.master_key = base64.b64decode(master_key)
        if len(self.master_key) != 32:
            raise ValueError("Master key must be 32 bytes")
    
    def encrypt(self, plaintext: str) -> tuple[bytes, bytes]:
        """
        Encrypt plaintext using AES-256-GCM.
        
        Args:
            plaintext: Text to encrypt
            
        Returns:
            Tuple of (ciphertext, nonce)
        """
        nonce = os.urandom(12)  # 96-bit nonce for GCM
        aesgcm = AESGCM(self.master_key)
        ciphertext = aesgcm.encrypt(nonce, plaintext.encode('utf-8'), None)
        
        # Combine nonce + ciphertext for storage
        combined = nonce + ciphertext
        return combined, nonce
    
    def decrypt(self, combined: bytes) -> str:
        """
        Decrypt ciphertext using AES-256-GCM.
        
        Args:
            combined: Nonce + ciphertext bytes
            
        Returns:
            Decrypted plaintext
        """
        nonce = combined[:12]
        ciphertext = combined[12:]
        
        aesgcm = AESGCM(self.master_key)
        plaintext_bytes = aesgcm.decrypt(nonce, ciphertext, None)
        return plaintext_bytes.decode('utf-8')
    
    @staticmethod
    def generate_key() -> str:
        """Generate a new random 32-byte key (base64-encoded)."""
        key = os.urandom(32)
        return base64.b64encode(key).decode('utf-8')
