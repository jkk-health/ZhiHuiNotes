"""外部模型客户端：只依赖 requests，OpenAI 兼容协议。

- EmbeddingClient：/v1/embeddings，失败返回 None（调用方自动降级关键词检索）；
- ChatClient：/chat/completions，支持 tools，失败返回 None（调用方返回原文摘录）。
"""
import logging

import requests

logger = logging.getLogger(__name__)


class EmbeddingClient:
    def __init__(self, api_key: str, base_url: str, model: str, timeout: int = 20, batch_size: int = 16):
        self.api_key = api_key or ""
        self.base_url = (base_url or "").rstrip("/")
        self.model = model or ""
        self.timeout = timeout
        self.batch_size = max(1, batch_size)
        self.last_error = ""
        self._cache: dict[str, list[float]] = {}

    @property
    def enabled(self) -> bool:
        return bool(self.api_key and self.base_url and self.model)

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        if not texts:
            return []
        if not self.enabled:
            self.last_error = "未配置 EMBEDDING_API_KEY"
            return None

        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            data = self._post(
                {
                    "model": self.model,
                    "input": batch,
                    "encoding_format": "float",
                }
            )
            if data is None:
                return None
            items = sorted(data.get("data") or [], key=lambda item: item.get("index", 0))
            if len(items) != len(batch):
                self.last_error = f"向量条数不匹配：期望 {len(batch)}，实际 {len(items)}"
                return None
            try:
                vectors.extend([list(map(float, item["embedding"])) for item in items])
            except (KeyError, TypeError, ValueError) as exc:
                self.last_error = f"响应格式异常：{exc}"
                return None

        self.last_error = ""
        return vectors

    def embed_query(self, text: str) -> list[float] | None:
        text = (text or "").strip()
        if not text:
            return None
        if text in self._cache:
            return self._cache[text]
        vectors = self.embed([text])
        if not vectors:
            return None
        if len(self._cache) >= 256:
            for key in list(self._cache)[:128]:
                self._cache.pop(key, None)
        self._cache[text] = vectors[0]
        return vectors[0]

    def _post(self, payload: dict):
        url = f"{self.base_url}/embeddings"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        last = ""
        for attempt in range(2):
            try:
                response = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
                if response.status_code == 200:
                    return response.json()
                last = f"HTTP {response.status_code}: {response.text[:160]}"
                if response.status_code not in (429, 500, 502, 503, 504):
                    break
            except requests.RequestException as exc:
                last = f"{type(exc).__name__}: {exc}"
            logger.warning("embedding 调用失败（第 %s 次）：%s", attempt + 1, last)
        self.last_error = last or "未知错误"
        return None


class ChatClient:
    def __init__(self, api_key: str, base_url: str, model: str, timeout: int = 30):
        self.api_key = api_key or ""
        self.base_url = (base_url or "").rstrip("/")
        self.model = model or ""
        self.timeout = timeout
        self.last_error = ""

    @property
    def enabled(self) -> bool:
        return bool(self.api_key and self.base_url and self.model)

    def chat(
        self,
        messages: list[dict],
        *,
        tools: list[dict] | None = None,
        temperature: float = 0.2,
        max_tokens: int = 900,
    ) -> dict | None:
        if not self.enabled:
            self.last_error = "未配置 DEEPSEEK_API_KEY"
            return None

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        try:
            response = requests.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("LLM 调用失败：%s", self.last_error)
            return None

        if response.status_code != 200:
            self.last_error = f"HTTP {response.status_code}: {response.text[:160]}"
            logger.warning("LLM 调用失败：%s", self.last_error)
            return None

        try:
            message = response.json()["choices"][0]["message"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            self.last_error = f"响应格式异常：{exc}"
            return None
        self.last_error = ""
        return message
