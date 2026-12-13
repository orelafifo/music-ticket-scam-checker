"""Talk to the AI model running on this computer through Ollama.

Ollama is a free app that runs AI models locally, so nothing sent here goes online.
One model, Qwen3.5 4B, does all the AI jobs: reading screenshots, spotting people's names
and answering the Step 2 questions. Thinking is off and temperature is 0, so the same
screenshot always gets the same answer.
"""

from __future__ import annotations

import base64
import io
import os
from typing import Callable

import requests
from PIL import Image

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
LOCAL_MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:4b")
REPLY_TIMEOUT_SECONDS = 180  # the first request also loads the model, which is slow

PostRequest = Callable[..., requests.Response]


CHECKER_NOT_READY = "The checker isn't ready yet. Please try again later."


class LocalAIError(RuntimeError):
    """Raised with a plain-English message the app can show to the user.

    `fix` holds the technical step for whoever runs the checker (e.g. a terminal command).
    Users never see it: the app shows it only in developer mode and in the terminal.
    """

    def __init__(self, message: str, fix: str = ""):
        super().__init__(message)
        self.fix = fix


class OllamaChat:
    def __init__(self, model: str = LOCAL_MODEL, base_url: str = OLLAMA_URL, post: PostRequest = requests.post):
        self.model = model
        self._chat_url = f"{base_url}/api/chat"
        self._post = post

    def ask(self, prompt: str, images: list[Image.Image] | None = None, json_reply: bool = False) -> str:
        message = {"role": "user", "content": prompt}
        if images:
            message["images"] = [image_to_base64(image) for image in images]
        # Temperature 0 means "always the most likely answer": no creative variation.
        request_body = {
            "model": self.model,
            "messages": [message],
            "stream": False,
            "think": False,  # answer straight away, no long reasoning
            "options": {"temperature": 0},
        }
        if json_reply:
            request_body["format"] = "json"  # Ollama then only allows valid JSON as the reply
        return self._send(request_body)

    def _send(self, request_body: dict) -> str:
        try:
            response = self._post(self._chat_url, json=request_body, timeout=REPLY_TIMEOUT_SECONDS)
        except requests.ConnectionError as error:
            raise LocalAIError("Ollama isn't running. Open the Ollama app, then try again.") from error
        if response.status_code == 400 and "think" in response.text.lower() and "think" in request_body:
            request_body.pop("think")  # this model has no thinking switch
            return self._send(request_body)
        if response.status_code == 404:
            raise LocalAIError(
                CHECKER_NOT_READY, fix=f"The AI model isn't downloaded. In the terminal, run: ollama pull {self.model}"
            )
        response.raise_for_status()
        return response.json()["message"]["content"]


def image_to_base64(image: Image.Image) -> str:
    """A brand-new PNG drawn from the pixels only.

    Security and privacy: the uploaded file itself is never sent on, so anything hidden
    inside it (extra data, metadata such as GPS location or phone model) is left behind.
    """
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def ai_status(
    model: str = LOCAL_MODEL, base_url: str = OLLAMA_URL, get: Callable[..., requests.Response] = requests.get
) -> str:
    """A one-line status for the app's sidebar, checked before the user uploads anything."""
    try:
        response = get(f"{base_url}/api/tags", timeout=2)
        response.raise_for_status()
        downloaded = {item.get("name", "") for item in response.json().get("models", [])}
    except (requests.RequestException, ValueError):
        return AI_NOT_RUNNING
    return AI_READY if model in downloaded else AI_MODEL_MISSING


AI_READY = "ready"
AI_NOT_RUNNING = "not running"
AI_MODEL_MISSING = "model missing"
