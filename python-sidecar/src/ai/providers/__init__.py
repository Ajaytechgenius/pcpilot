"""
AI Providers Module
Unified interface for all AI providers (OpenAI, NVIDIA, Ollama, OpenRouter, Groq, Together, llama.cpp)
"""

import asyncio
import base64
import json
import os
from abc import ABC, abstractmethod
from typing import Any, AsyncGenerator, Dict, List, Optional, Union

import httpx
from pydantic import BaseModel

from loguru import logger


class Message(BaseModel):
    role: str
    content: Union[str, List[Dict[str, Any]]]
    name: Optional[str] = None


class ChatRequest(BaseModel):
    model: str
    messages: List[Message]
    temperature: float = 0.7
    max_tokens: int = 4096
    stream: bool = False
    tools: Optional[List[Dict[str, Any]]] = None
    tool_choice: Optional[Union[str, Dict[str, Any]]] = None


class ChatResponse(BaseModel):
    content: str
    model: str
    usage: Dict[str, int]
    finish_reason: str
    tool_calls: Optional[List[Dict[str, Any]]] = None


class ModelInfo(BaseModel):
    id: str
    name: str
    provider: str
    capabilities: List[str]
    context_window: int
    pricing: Optional[Dict[str, float]] = None


class ProviderConfig(BaseModel):
    api_key: Optional[str] = None
    base_url: str
    organization: Optional[str] = None
    timeout: float = 60.0
    max_retries: int = 3
    extra_headers: Dict[str, str] = {}


class AIProvider(ABC):
    """Base class for AI providers"""
    
    def __init__(self, config: ProviderConfig):
        self.config = config
        self.client = httpx.AsyncClient(
            base_url=config.base_url,
            timeout=config.timeout,
            headers={
                **config.extra_headers,
                "Content-Type": "application/json",
            }
        )
        if config.api_key:
            self.client.headers["Authorization"] = f"Bearer {config.api_key}"
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        pass
    
    @abstractmethod
    async def chat(self, request: ChatRequest) -> ChatResponse:
        pass
    
    @abstractmethod
    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[Dict[str, Any], None]:
        pass
    
    @abstractmethod
    async def list_models(self) -> List[ModelInfo]:
        pass
    
    @abstractmethod
    async def health_check(self) -> bool:
        pass
    
    async def close(self):
        await self.client.aclose()


class OpenAIProvider(AIProvider):
    """OpenAI and OpenAI-compatible providers"""
    
    @property
    def provider_name(self) -> str:
        return "openai"
    
    async def chat(self, request: ChatRequest) -> ChatResponse:
        payload = request.model_dump(exclude_none=True)
        
        for attempt in range(self.config.max_retries):
            try:
                response = await self.client.post("/chat/completions", json=payload)
                response.raise_for_status()
                data = response.json()
                
                choice = data["choices"][0]
                return ChatResponse(
                    content=choice["message"].get("content", ""),
                    model=data["model"],
                    usage=data.get("usage", {}),
                    finish_reason=choice.get("finish_reason", "stop"),
                    tool_calls=choice["message"].get("tool_calls")
                )
            except httpx.HTTPStatusError as e:
                if e.response.status_code >= 500 and attempt < self.config.max_retries - 1:
                    await asyncio.sleep(2 ** attempt)
                    continue
                raise
    
    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[Dict[str, Any], None]:
        payload = request.model_dump(exclude_none=True)
        payload["stream"] = True
        
        async with self.client.stream("POST", "/chat/completions", json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                        yield chunk
                    except json.JSONDecodeError:
                        continue
    
    async def list_models(self) -> List[ModelInfo]:
        try:
            response = await self.client.get("/models")
            response.raise_for_status()
            data = response.json()
            
            models = []
            for m in data.get("data", []):
                models.append(ModelInfo(
                    id=m["id"],
                    name=m["id"],
                    provider=self.provider_name,
                    capabilities=["chat", "completion"],
                    context_window=128000,  # Default, would need model-specific mapping
                ))
            return models
        except Exception as e:
            logger.warning(f"Failed to list models for {self.provider_name}: {e}")
            return []
    
    async def health_check(self) -> bool:
        try:
            response = await self.client.get("/models")
            return response.status_code == 200
        except Exception:
            return False


class NVIDIAProvider(OpenAIProvider):
    """NVIDIA NIM API provider"""
    
    @property
    def provider_name(self) -> str:
        return "nvidia"
    
    async def list_models(self) -> List[ModelInfo]:
        # NVIDIA has specific models
        return [
            ModelInfo(id="nvidia/nemotron-3-ultra", name="Nemotron 3 Ultra", provider="nvidia", capabilities=["chat", "reasoning"], context_window=16384),
            ModelInfo(id="nvidia/llama-3.1-nemotron-70b-instruct", name="Llama 3.1 Nemotron 70B", provider="nvidia", capabilities=["chat"], context_window=128000),
            ModelInfo(id="meta/llama-3.1-405b-instruct", name="Llama 3.1 405B", provider="nvidia", capabilities=["chat"], context_window=128000),
            ModelInfo(id="mistralai/mixtral-8x22b-instruct", name="Mixtral 8x22B", provider="nvidia", capabilities=["chat"], context_window=65536),
        ]


class OllamaProvider(AIProvider):
    """Ollama local/remote provider"""
    
    @property
    def provider_name(self) -> str:
        return "ollama"
    
    async def chat(self, request: ChatRequest) -> ChatResponse:
        payload = {
            "model": request.model,
            "messages": [m.model_dump() for m in request.messages],
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
            },
            "stream": False,
        }
        
        for attempt in range(self.config.max_retries):
            try:
                response = await self.client.post("/api/chat", json=payload)
                response.raise_for_status()
                data = response.json()
                
                return ChatResponse(
                    content=data["message"]["content"],
                    model=data["model"],
                    usage={
                        "prompt_tokens": data.get("prompt_eval_count", 0),
                        "completion_tokens": data.get("eval_count", 0),
                        "total_tokens": data.get("prompt_eval_count", 0) + data.get("eval_count", 0),
                    },
                    finish_reason="stop" if data.get("done") else "length",
                )
            except httpx.HTTPStatusError as e:
                if e.response.status_code >= 500 and attempt < self.config.max_retries - 1:
                    await asyncio.sleep(2 ** attempt)
                    continue
                raise
    
    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[Dict[str, Any], None]:
        payload = {
            "model": request.model,
            "messages": [m.model_dump() for m in request.messages],
            "options": {"temperature": request.temperature, "num_predict": request.max_tokens},
            "stream": True,
        }
        
        async with self.client.stream("POST", "/api/chat", json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line:
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError:
                        continue
    
    async def list_models(self) -> List[ModelInfo]:
        try:
            response = await self.client.get("/api/tags")
            response.raise_for_status()
            data = response.json()
            
            models = []
            for m in data.get("models", []):
                models.append(ModelInfo(
                    id=m["name"],
                    name=m["name"],
                    provider=self.provider_name,
                    capabilities=["chat"],
                    context_window=8192,  # Default, varies by model
                ))
            return models
        except Exception as e:
            logger.warning(f"Failed to list Ollama models: {e}")
            return []
    
    async def health_check(self) -> bool:
        try:
            response = await self.client.get("/api/tags")
            return response.status_code == 200
        except Exception:
            return False
    
    async def pull_model(self, model: str) -> AsyncGenerator[Dict[str, Any], None]:
        """Pull a model"""
        async with self.client.stream("POST", "/api/pull", json={"name": model, "stream": True}) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line:
                    yield json.loads(line)


class LlamaCppProvider(AIProvider):
    """llama.cpp server provider (compatible with llama-cpp-python server)"""
    
    @property
    def provider_name(self) -> str:
        return "llamacpp"
    
    async def chat(self, request: ChatRequest) -> ChatResponse:
        payload = request.model_dump(exclude_none=True)
        
        for attempt in range(self.config.max_retries):
            try:
                response = await self.client.post("/v1/chat/completions", json=payload)
                response.raise_for_status()
                data = response.json()
                
                choice = data["choices"][0]
                return ChatResponse(
                    content=choice["message"].get("content", ""),
                    model=data["model"],
                    usage=data.get("usage", {}),
                    finish_reason=choice.get("finish_reason", "stop"),
                    tool_calls=choice["message"].get("tool_calls"),
                )
            except httpx.HTTPStatusError as e:
                if e.response.status_code >= 500 and attempt < self.config.max_retries - 1:
                    await asyncio.sleep(2 ** attempt)
                    continue
                raise
    
    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[Dict[str, Any], None]:
        payload = request.model_dump(exclude_none=True)
        payload["stream"] = True
        
        async with self.client.stream("POST", "/v1/chat/completions", json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]
                    if data == "[DONE]":
                        break
                    try:
                        yield json.loads(data)
                    except json.JSONDecodeError:
                        continue
    
    async def list_models(self) -> List[ModelInfo]:
        try:
            response = await self.client.get("/v1/models")
            response.raise_for_status()
            data = response.json()
            
            models = []
            for m in data.get("data", []):
                models.append(ModelInfo(
                    id=m["id"],
                    name=m["id"],
                    provider=self.provider_name,
                    capabilities=["chat", "completion"],
                    context_window=8192,
                ))
            return models
        except Exception as e:
            logger.warning(f"Failed to list llama.cpp models: {e}")
            return []
    
    async def health_check(self) -> bool:
        try:
            response = await self.client.get("/health")
            return response.status_code == 200
        except Exception:
            try:
                response = await self.client.get("/v1/models")
                return response.status_code == 200
            except Exception:
                return False


class ProviderRegistry:
    """Registry for all AI providers"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.providers: Dict[str, AIProvider] = {}
        self._default_provider: Optional[str] = None
    
    async def initialize(self):
        """Initialize all configured providers"""
        provider_configs = self.config.get("providers", {})
        
        # OpenAI
        if provider_configs.get("openai", {}).get("enabled", True):
            openai_config = provider_configs["openai"]
            api_key = openai_config.get("api_key") or os.getenv("OPENAI_API_KEY")
            if api_key:
                self.providers["openai"] = OpenAIProvider(ProviderConfig(
                    api_key=api_key,
                    base_url=openai_config.get("base_url", "https://api.openai.com/v1"),
                    organization=openai_config.get("organization"),
                ))
                logger.info("OpenAI provider initialized")
        
        # NVIDIA
        if provider_configs.get("nvidia", {}).get("enabled", True):
            nvidia_config = provider_configs["nvidia"]
            api_key = nvidia_config.get("api_key") or os.getenv("NVIDIA_API_KEY")
            if api_key:
                self.providers["nvidia"] = NVIDIAProvider(ProviderConfig(
                    api_key=api_key,
                    base_url=nvidia_config.get("base_url", "https://integrate.api.nvidia.com/v1"),
                ))
                logger.info("NVIDIA provider initialized")
        
        # Ollama
        if provider_configs.get("ollama", {}).get("enabled", True):
            ollama_config = provider_configs["ollama"]
            self.providers["ollama"] = OllamaProvider(ProviderConfig(
                base_url=ollama_config.get("base_url", "http://localhost:11434"),
                timeout=ollama_config.get("timeout_seconds", 300),
            ))
            logger.info("Ollama provider initialized")
        
        # OpenRouter
        if provider_configs.get("openrouter", {}).get("enabled", True):
            or_config = provider_configs["openrouter"]
            api_key = or_config.get("api_key") or os.getenv("OPENROUTER_API_KEY")
            if api_key:
                self.providers["openrouter"] = OpenAIProvider(ProviderConfig(
                    api_key=api_key,
                    base_url=or_config.get("base_url", "https://openrouter.ai/api/v1"),
                    extra_headers={
                        "HTTP-Referer": or_config.get("referer", "https://pcpilot.app"),
                        "X-Title": or_config.get("title", "PC Pilot"),
                    }
                ))
                logger.info("OpenRouter provider initialized")
        
        # Groq
        if provider_configs.get("groq", {}).get("enabled", True):
            groq_config = provider_configs["groq"]
            api_key = groq_config.get("api_key") or os.getenv("GROQ_API_KEY")
            if api_key:
                self.providers["groq"] = OpenAIProvider(ProviderConfig(
                    api_key=api_key,
                    base_url=groq_config.get("base_url", "https://api.groq.com/openai/v1"),
                ))
                logger.info("Groq provider initialized")
        
        # Together AI
        if provider_configs.get("together", {}).get("enabled", True):
            together_config = provider_configs["together"]
            api_key = together_config.get("api_key") or os.getenv("TOGETHER_API_KEY")
            if api_key:
                self.providers["together"] = OpenAIProvider(ProviderConfig(
                    api_key=api_key,
                    base_url=together_config.get("base_url", "https://api.together.xyz/v1"),
                ))
                logger.info("Together AI provider initialized")
        
        # llama.cpp
        if provider_configs.get("llamacpp", {}).get("enabled", True):
            llamacpp_config = provider_configs["llamacpp"]
            base_url = llamacpp_config.get("base_url", "http://localhost:8080")
            self.providers["llamacpp"] = LlamaCppProvider(ProviderConfig(
                base_url=base_url,
            ))
            logger.info("llama.cpp provider initialized")
        
        # Set default provider
        self._default_provider = self.config.get("default_provider", "auto")
        if self._default_provider == "auto":
            # Prefer local providers for privacy
            for pref in ["ollama", "llamacpp", "openrouter", "openai", "groq", "nvidia", "together"]:
                if pref in self.providers:
                    self._default_provider = pref
                    break
        
        logger.info(f"Default provider: {self._default_provider}")
    
    def get_provider(self, name: str) -> Optional[AIProvider]:
        return self.providers.get(name)
    
    def get_default_provider(self) -> Optional[AIProvider]:
        if self._default_provider:
            return self.providers.get(self._default_provider)
        return next(iter(self.providers.values())) if self.providers else None
    
    def list_providers(self) -> Dict[str, Any]:
        return {
            name: {
                "name": provider.provider_name,
                "available": True,
            }
            for name, provider in self.providers.items()
        }
    
    async def route_request(self, task_type: str, request: ChatRequest) -> ChatResponse:
        """Route request to best provider based on task type"""
        router_config = self.config.get("router", {})
        strategy = router_config.get("strategy", "task_aware")
        
        if strategy == "task_aware":
            task_rules = router_config.get("task_rules", {})
            preferred = task_rules.get(task_type, [])
            
            for provider_model in preferred:
                if ":" in provider_model:
                    provider_name, model = provider_model.split(":", 1)
                    if provider_name in self.providers:
                        request.model = model
                        return await self.providers[provider_name].chat(request)
        
        # Fallback to default
        provider = self.get_default_provider()
        if not provider:
            raise RuntimeError("No providers available")
        
        return await provider.chat(request)
    
    async def shutdown(self):
        for provider in self.providers.values():
            await provider.close()
        self.providers.clear()


# Factory function
def create_provider(provider_type: str, config: ProviderConfig) -> AIProvider:
    """Create provider instance"""
    providers = {
        "openai": OpenAIProvider,
        "nvidia": NVIDIAProvider,
        "ollama": OllamaProvider,
        "openrouter": OpenAIProvider,
        "groq": OpenAIProvider,
        "together": OpenAIProvider,
        "llamacpp": LlamaCppProvider,
    }
    
    if provider_type not in providers:
        raise ValueError(f"Unknown provider type: {provider_type}")
    
    return providers[provider_type](config)