"""Client minimal pour l'API Cohere v2 (Rerank et Chat).

On parle directement à l'API en HTTP plutôt que d'embarquer le SDK complet :
la fonction serverless reste légère et les échanges sont faciles à simuler
dans les tests (httpx.MockTransport).
"""

from __future__ import annotations

import httpx

BASE_URL = "https://api.cohere.com"


class CohereError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status

    @property
    def quota_reached(self) -> bool:
        return self.status == 429


class CohereClient:
    def __init__(
        self,
        api_key: str,
        chat_model: str,
        rerank_model: str,
        timeout: float = 12.0,
        transport: httpx.BaseTransport | None = None,
    ):
        self.chat_model = chat_model
        self.rerank_model = rerank_model
        self._http = httpx.Client(
            base_url=BASE_URL,
            timeout=timeout,
            transport=transport,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "X-Client-Name": "memo-assistant-etudiant",
            },
        )

    def _post(self, path: str, payload: dict) -> dict:
        try:
            response = self._http.post(path, json=payload)
        except httpx.HTTPError as exc:
            raise CohereError(f"Cohere injoignable : {exc.__class__.__name__}") from exc
        if response.status_code >= 400:
            try:
                detail = response.json().get("message", "")
            except ValueError:
                detail = ""
            raise CohereError(
                f"Cohere a répondu {response.status_code} {detail}".strip(),
                status=response.status_code,
            )
        try:
            return response.json()
        except ValueError as exc:
            raise CohereError("Réponse Cohere illisible") from exc

    def rerank(self, query: str, documents: list[str], top_n: int = 5) -> list[tuple[int, float]]:
        """Classe les documents par pertinence. Retourne (index, score entre 0 et 1)."""
        if not documents:
            return []
        data = self._post(
            "/v2/rerank",
            {
                "model": self.rerank_model,
                "query": query,
                "documents": documents,
                "top_n": min(top_n, len(documents)),
            },
        )
        results = []
        for item in data.get("results", []):
            index, score = item.get("index"), item.get("relevance_score")
            if isinstance(index, int) and isinstance(score, (int, float)) and 0 <= index < len(documents):
                results.append((index, float(score)))
        return results

    def chat(self, messages: list[dict], max_tokens: int = 220, temperature: float = 0.3) -> str:
        """Génère une réponse. Ne garde que les blocs de texte (pas le raisonnement)."""
        data = self._post(
            "/v2/chat",
            {
                "model": self.chat_model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            },
        )
        content = (data.get("message") or {}).get("content") or []
        if isinstance(content, str):
            text = content
        else:
            text = " ".join(
                block.get("text", "")
                for block in content
                if isinstance(block, dict) and block.get("type") == "text"
            )
        text = text.strip()
        if not text:
            raise CohereError("Cohere a renvoyé une réponse vide")
        return text
