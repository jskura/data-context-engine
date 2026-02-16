"""
Base LLM client interface and factory.

This module defines the abstract interface that all LLM provider clients
must implement, plus a factory for creating clients.
"""

from abc import ABC, abstractmethod
from typing import Any, AsyncIterator, Dict, Optional, Type

from .models import (
    SQLGenerationRequest,
    SQLGenerationResponse,
    LLMProvider,
    LLMModel,
)


class BaseLLMClient(ABC):
    """Abstract base class for LLM clients.

    All provider implementations must inherit from this class and
    implement all abstract methods.
    """

    provider: LLMProvider

    @abstractmethod
    async def generate_sql(
        self,
        request: SQLGenerationRequest
    ) -> SQLGenerationResponse:
        """Generate SQL from the request.

        Args:
            request: The SQL generation request containing question
                     and context package.

        Returns:
            SQLGenerationResponse with generated SQL and metadata.

        Raises:
            Exception: If generation fails.
        """
        pass

    @abstractmethod
    async def generate_sql_stream(
        self,
        request: SQLGenerationRequest
    ) -> AsyncIterator[str]:
        """Generate SQL with streaming response.

        Args:
            request: The SQL generation request.

        Yields:
            String chunks of the generated response.
        """
        pass

    @abstractmethod
    def get_cost_per_token(self, model: LLMModel) -> tuple[float, float]:
        """Return cost per 1K tokens.

        Args:
            model: The model to get costs for.

        Returns:
            Tuple of (input_cost_per_1k, output_cost_per_1k) in USD.
        """
        pass

    @abstractmethod
    def get_default_model(self) -> LLMModel:
        """Return the default model for this provider.

        Returns:
            The default LLMModel for this provider.
        """
        pass

    def calculate_cost(
        self,
        model: LLMModel,
        input_tokens: int,
        output_tokens: int
    ) -> float:
        """Calculate the cost for a request.

        Args:
            model: The model used.
            input_tokens: Number of input tokens.
            output_tokens: Number of output tokens.

        Returns:
            Cost in USD.
        """
        input_cost, output_cost = self.get_cost_per_token(model)
        return (input_tokens * input_cost / 1000) + (output_tokens * output_cost / 1000)

    async def generate_text(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ) -> str:
        """
        Generate free-form text from a prompt.

        Default implementation wraps generate_sql() by passing the prompt
        as the 'question' and extracting the raw response text.
        Providers can override for cleaner implementations.

        Args:
            prompt: The user prompt
            system_prompt: Optional system prompt
            max_tokens: Maximum output tokens
            temperature: Sampling temperature

        Returns:
            Generated text string
        """
        full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
        request = SQLGenerationRequest(
            question=full_prompt,
            context_package={},
            provider=self.provider,
            model=self.get_default_model(),
            max_tokens=max_tokens,
            temperature=temperature,
        )
        response = await self.generate_sql(request)
        return response.sql  # Raw response text

    async def extract_concepts(
        self,
        question: str,
        vocabulary_prompt: str,
        system_prompt: str,
    ) -> Dict[str, Any]:
        """
        Extract structured concepts from a question using the LLM.

        Default implementation builds a prompt and calls generate_sql
        with a modified request. Providers can override for native
        structured output support.

        Args:
            question: Natural language question
            vocabulary_prompt: Graph vocabulary text for grounding
            system_prompt: Extraction system prompt

        Returns:
            Parsed JSON dict with concepts, intents, ambiguities
        """
        import json
        import re as _re

        full_prompt = f"{system_prompt}\n\n{vocabulary_prompt}\n\n## QUESTION\n{question}"

        request = SQLGenerationRequest(
            question=full_prompt,
            context_package={},
            provider=self.provider,
            model=self.get_default_model(),
            max_tokens=1024,
            temperature=0.1,
        )

        response = await self.generate_sql(request)

        # Parse JSON from response
        try:
            return json.loads(response.sql)
        except json.JSONDecodeError:
            # Try to extract JSON from markdown code block
            json_match = _re.search(r"```(?:json)?\s*(\{.*?\})\s*```", response.sql, _re.DOTALL)
            if json_match:
                return json.loads(json_match.group(1))
            raise ValueError(f"LLM did not return valid JSON: {response.sql[:200]}")


class LLMClientFactory:
    """Factory for creating LLM clients.

    Use the @register decorator to register new client implementations,
    then call create() to instantiate clients.
    """

    _clients: Dict[LLMProvider, Type[BaseLLMClient]] = {}

    @classmethod
    def register(cls, provider: LLMProvider):
        """Decorator to register a client class for a provider.

        Usage:
            @LLMClientFactory.register(LLMProvider.OPENAI)
            class OpenAIClient(BaseLLMClient):
                ...

        Args:
            provider: The provider this client handles.

        Returns:
            Decorator function.
        """
        def wrapper(client_class: Type[BaseLLMClient]) -> Type[BaseLLMClient]:
            cls._clients[provider] = client_class
            return client_class
        return wrapper

    @classmethod
    def create(cls, provider: LLMProvider, **kwargs) -> BaseLLMClient:
        """Create a client for the given provider.

        Args:
            provider: The LLM provider to create a client for.
            **kwargs: Additional arguments passed to the client constructor.

        Returns:
            An instance of the appropriate client.

        Raises:
            ValueError: If provider is unknown or client creation fails.
        """
        if provider == LLMProvider.DEMO:
            from .providers.demo import DemoLLMClient
            return DemoLLMClient(**kwargs)

        if provider not in cls._clients:
            # Try lazy loading providers
            try:
                if provider == LLMProvider.ANTHROPIC:
                    from .providers.anthropic import AnthropicClient
                elif provider == LLMProvider.OPENAI:
                    from .providers.openai import OpenAIClient
                elif provider == LLMProvider.GOOGLE:
                    from .providers.google import GoogleClient
            except ImportError as e:
                raise ValueError(
                    f"Provider {provider} requires additional dependencies: {e}"
                )

        if provider not in cls._clients:
            raise ValueError(f"Unknown provider: {provider}")

        return cls._clients[provider](**kwargs)

    @classmethod
    def available_providers(cls) -> list[LLMProvider]:
        """Return list of available providers.

        Returns:
            List of LLMProvider values that have registered clients.
        """
        # Demo is always available
        providers = [LLMProvider.DEMO]

        # Check which providers are registered
        for provider in [LLMProvider.ANTHROPIC, LLMProvider.OPENAI, LLMProvider.GOOGLE]:
            try:
                if provider == LLMProvider.ANTHROPIC:
                    from .providers.anthropic import AnthropicClient
                    providers.append(provider)
                elif provider == LLMProvider.OPENAI:
                    from .providers.openai import OpenAIClient
                    providers.append(provider)
                elif provider == LLMProvider.GOOGLE:
                    from .providers.google import GoogleClient
                    providers.append(provider)
            except (ImportError, ValueError):
                pass

        return providers

    @classmethod
    def is_available(cls, provider: LLMProvider) -> bool:
        """Check if a provider is available.

        Args:
            provider: The provider to check.

        Returns:
            True if the provider can be instantiated.
        """
        return provider in cls.available_providers()
