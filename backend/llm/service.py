"""LLM service layer for model inference."""
from typing import List, Dict, Optional
from abc import ABC, abstractmethod
import os


class BaseLLMService(ABC):
    """Abstract base class for LLM services."""
    
    @abstractmethod
    def generate(self, prompt: str, context: str = "", max_tokens: int = 500) -> str:
        """Generate response from LLM."""
        pass
    
    @abstractmethod
    def is_available(self) -> bool:
        """Check if LLM service is available."""
        pass


class OpenAIService(BaseLLMService):
    """OpenAI API integration."""
    
    def __init__(self, api_key: Optional[str] = None, model: str = "gpt-3.5-turbo"):
        """
        Initialize OpenAI service.
        
        Args:
            api_key: OpenAI API key (or from environment)
            model: Model name to use
        """
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.model = model
        self.client = None
        
        if self.api_key:
            try:
                from openai import OpenAI
                self.client = OpenAI(api_key=self.api_key)
            except ImportError:
                print("Warning: openai package not installed")
    
    def generate(self, prompt: str, context: str = "", max_tokens: int = 500) -> str:
        """Generate response using OpenAI API."""
        if not self.is_available():
            return self._fallback_response(prompt)
        
        try:
            # Build messages with context
            messages = []
            if context:
                messages.append({
                    "role": "system",
                    "content": f"Previous conversation context:\n{context}"
                })
            messages.append({
                "role": "user",
                "content": prompt
            })
            
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=0.7
            )
            
            return response.choices[0].message.content
        
        except Exception as e:
            print(f"OpenAI API error: {e}")
            return self._fallback_response(prompt)
    
    def is_available(self) -> bool:
        """Check if OpenAI service is available."""
        return self.client is not None and self.api_key is not None
    
    def _fallback_response(self, prompt: str) -> str:
        """Fallback response when API is unavailable."""
        return f"[OpenAI API unavailable] Echo: {prompt}"


class LocalLLMService(BaseLLMService):
    """Local LLM service (for vLLM or similar)."""
    
    def __init__(self, endpoint: str = "http://localhost:8000/v1"):
        """
        Initialize local LLM service.
        
        Args:
            endpoint: vLLM or local model endpoint
        """
        self.endpoint = endpoint
        self.available = self._check_availability()
    
    def generate(self, prompt: str, context: str = "", max_tokens: int = 500) -> str:
        """Generate response using local LLM."""
        if not self.is_available():
            return self._fallback_response(prompt)
        
        try:
            import httpx
            
            # Build full prompt with context
            full_prompt = f"{context}\n\nUser: {prompt}\nAssistant:" if context else f"User: {prompt}\nAssistant:"
            
            response = httpx.post(
                f"{self.endpoint}/completions",
                json={
                    "prompt": full_prompt,
                    "max_tokens": max_tokens,
                    "temperature": 0.7
                },
                timeout=30.0
            )
            
            if response.status_code == 200:
                return response.json()["choices"][0]["text"]
            else:
                return self._fallback_response(prompt)
        
        except Exception as e:
            print(f"Local LLM error: {e}")
            return self._fallback_response(prompt)
    
    def is_available(self) -> bool:
        """Check if local LLM service is available."""
        return self.available
    
    def _check_availability(self) -> bool:
        """Check if local LLM endpoint is reachable."""
        try:
            import httpx
            response = httpx.get(f"{self.endpoint}/health", timeout=2.0)
            return response.status_code == 200
        except:
            return False
    
    def _fallback_response(self, prompt: str) -> str:
        """Fallback response when local LLM is unavailable."""
        return f"[Local LLM unavailable] Echo: {prompt}"


class MockLLMService(BaseLLMService):
    """Mock LLM service for testing."""
    
    def generate(self, prompt: str, context: str = "", max_tokens: int = 500) -> str:
        """Generate mock response."""
        response = f"This is a simulated response to: '{prompt}'"
        
        if context:
            response += f"\n\nI see we have {len(context.split())} words of conversation history."
        
        # Add some variety
        if "?" in prompt:
            response += "\n\nThat's an interesting question! In a real deployment, I would provide a detailed answer based on my training data."
        
        return response
    
    def is_available(self) -> bool:
        """Mock service is always available."""
        return True


def get_llm_service(
    service_type: str = "mock",
    api_key: Optional[str] = None,
    endpoint: Optional[str] = None
) -> BaseLLMService:
    """
    Factory function to get LLM service.
    
    Args:
        service_type: Type of service ('openai', 'local', 'mock')
        api_key: API key for OpenAI
        endpoint: Endpoint for local LLM
        
    Returns:
        LLM service instance
    """
    if service_type == "openai":
        return OpenAIService(api_key=api_key)
    elif service_type == "local":
        return LocalLLMService(endpoint=endpoint or "http://localhost:8000/v1")
    else:
        return MockLLMService()


# Global instance (can be configured via environment)
from backend.config import settings

# Determine which service to use
if settings.openai_api_key:
    llm_service = get_llm_service("openai", api_key=settings.openai_api_key)
else:
    # Use mock service for development
    llm_service = get_llm_service("mock")
