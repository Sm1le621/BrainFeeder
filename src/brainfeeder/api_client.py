"""HTTP client for the BrainFeeder API server (standard library only).

Methods mirror the service layer and return the same dataclasses, so the Qt bridges keep their
shape. Every failure is raised as ServiceError with a stable code:
- server error codes are passed through (invalid_credentials, not_found, too_large, ...);
- "server_unreachable" when the server can't be reached, "unauthorized" when the token is invalid.
"""

from __future__ import annotations

import json
import mimetypes
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from brainfeeder.services import ServiceError
from brainfeeder.services.agent import AgentConfig
from brainfeeder.services.auth import UserInfo
from brainfeeder.services.chat import ChatInfo, MessageInfo, ProviderUsage
from brainfeeder.services.google_oauth import AuthCode
from brainfeeder.services.materials import MaterialInfo
from brainfeeder.services.skills import SkillInfo
from brainfeeder.services.user_sims import SimulationInfo, VersionInfo

DEFAULT_SERVER_URL = "http://127.0.0.1:8000"
API_PREFIX = "/api/v1"
TIMEOUT = 20          # seconds; uploads get more
UPLOAD_TIMEOUT = 300


def normalize_server_url(text: str) -> str:
    url = text.strip().rstrip("/")
    if url and "://" not in url:
        url = "http://" + url
    return url


def _user(d: dict) -> UserInfo:
    return UserInfo(d["id"], d["nickname"], d["email"], d.get("google_linked", False), d.get("has_password", False))


def _chat(d: dict) -> ChatInfo:
    return ChatInfo(
        d["id"], d["title"], list(d.get("skill_ids", [])), list(d.get("material_ids", [])), d.get("mode"),
        d.get("simulation"), d.get("tokens", 0), d.get("cost_usd"),
    )


def _message(d: dict) -> MessageInfo:
    return MessageInfo(
        d["id"], d["role"], d["content"], d.get("model"), d.get("duration_ms"),
        d.get("input_tokens"), d.get("output_tokens"), d.get("cost_usd"),
        list(d.get("siblings", [])),
    )


def _material(d: dict) -> MaterialInfo:
    return MaterialInfo(d["id"], d["filename"], d["mime"], d["char_count"], d.get("preview", ""))


def _skill(d: dict) -> SkillInfo:
    return SkillInfo(d["id"], d["name"], d.get("description", ""), d["content"])


def _agent(d: dict) -> AgentConfig:
    return AgentConfig(d["provider"], d["model"], d.get("rules_text", ""), d.get("speed", "balanced"))


def _simulation(d: dict) -> SimulationInfo:
    return SimulationInfo(**{**d, "updated_at": datetime.fromisoformat(d["updated_at"])})


def _code(code: AuthCode) -> dict:
    return {"code": code.code, "code_verifier": code.verifier, "redirect_uri": code.redirect_uri}


class ApiClient:
    def __init__(self, base_url: str = DEFAULT_SERVER_URL, token: str | None = None) -> None:
        self._lock = threading.Lock()
        self._base_url = normalize_server_url(base_url) or DEFAULT_SERVER_URL
        self._token = token
        # Called (from any thread) when the server rejects our token
        self.on_unauthorized: Callable[[], None] | None = None

    # --- state -------------------------------------------------------------------------------
    @property
    def base_url(self) -> str:
        return self._base_url

    @base_url.setter
    def base_url(self, url: str) -> None:
        with self._lock:
            self._base_url = normalize_server_url(url) or DEFAULT_SERVER_URL

    @property
    def token(self) -> str | None:
        return self._token

    @token.setter
    def token(self, value: str | None) -> None:
        with self._lock:
            self._token = value

    # --- transport ---------------------------------------------------------------------------
    def _request(
        self,
        method: str,
        path: str,
        body: Any = None,
        *,
        raw: bytes | None = None,
        content_type: str | None = None,
        authorized: bool = True,
        prefix: str = API_PREFIX,
        timeout: float = TIMEOUT,
    ) -> Any:
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(f"{self._base_url}{prefix}{path}", data=data, method=method)
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", content_type or "application/json")
        token = self._token
        if authorized and token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = resp.read()
        except urllib.error.HTTPError as exc:
            raise self._http_error(exc, authorized and bool(token)) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise ServiceError("server_unreachable", f"{self._base_url}: {reason}") from None
        return json.loads(payload) if payload else None

    def _http_error(self, exc: urllib.error.HTTPError, had_token: bool) -> ServiceError:
        try:
            body = json.loads(exc.read() or b"{}")
        except ValueError:
            body = {}
        if exc.code == 422:  # request validation (pydantic)
            details = body.get("detail")
            msg = details[0].get("msg", "") if isinstance(details, list) and details else str(details or "")
            return ServiceError("bad_input", msg)
        code = body.get("error") if isinstance(body, dict) else None
        if not code:
            return ServiceError("server_error", f"HTTP {exc.code}")
        if code == "unauthorized" and had_token and self.on_unauthorized is not None:
            self.on_unauthorized()
        return ServiceError(code, body.get("detail") or "")

    # --- server ------------------------------------------------------------------------------
    def health(self) -> dict:
        return self._request("GET", "/health", authorized=False, prefix="", timeout=5)

    def server_config(self) -> dict:
        return self._request("GET", "/config", authorized=False, timeout=5)

    # --- auth --------------------------------------------------------------------------------
    def _session(self, path: str, body: dict) -> tuple[str, UserInfo]:
        d = self._request("POST", path, body, authorized=False)
        return d["token"], _user(d["user"])

    def register(self, nickname: str, email: str, password: str) -> tuple[str, UserInfo]:
        return self._session("/auth/register", {"nickname": nickname, "email": email, "password": password})

    def login(self, login_name: str, password: str) -> tuple[str, UserInfo]:
        return self._session("/auth/login", {"login": login_name, "password": password})

    def login_google(self, code: AuthCode) -> tuple[str, UserInfo]:
        return self._session("/auth/google", _code(code))

    def logout(self) -> None:
        self._request("POST", "/auth/logout")

    def me(self) -> UserInfo:
        return _user(self._request("GET", "/auth/me"))

    def link_google(self, code: AuthCode) -> UserInfo:
        return _user(self._request("POST", "/auth/google/link", _code(code)))

    def unlink_google(self) -> UserInfo:
        return _user(self._request("POST", "/auth/google/unlink"))

    def delete_account(self, confirm_nickname: str) -> None:
        self._request("POST", "/auth/delete-account", {"confirm_nickname": confirm_nickname})

    # --- agent -------------------------------------------------------------------------------
    def get_agent(self) -> AgentConfig:
        return _agent(self._request("GET", "/agent"))

    def save_agent(self, provider: str, model: str, rules_text: str) -> AgentConfig:
        return _agent(self._request("PUT", "/agent", {"provider": provider, "model": model, "rules_text": rules_text}))

    def set_speed(self, speed: str) -> AgentConfig:
        return _agent(self._request("PUT", "/agent/speed", {"speed": speed}))

    # --- skills ------------------------------------------------------------------------------
    def list_skills(self) -> list[SkillInfo]:
        return [_skill(d) for d in self._request("GET", "/skills")]

    def create_skill(self, name: str, description: str, content: str) -> SkillInfo:
        return _skill(self._request("POST", "/skills", {"name": name, "description": description, "content": content}))

    def import_skill(self, filename: str, content: str, folder: str = "") -> SkillInfo:
        return _skill(self._request("POST", "/skills/import", {"filename": filename, "folder": folder, "content": content}))

    def update_skill(self, skill_id: int, name: str, description: str, content: str) -> SkillInfo:
        body = {"name": name, "description": description, "content": content}
        return _skill(self._request("PUT", f"/skills/{skill_id}", body))

    def delete_skill(self, skill_id: int) -> None:
        self._request("DELETE", f"/skills/{skill_id}")

    # --- materials ---------------------------------------------------------------------------
    def list_materials(self) -> list[MaterialInfo]:
        return [_material(d) for d in self._request("GET", "/materials")]

    def upload_material(self, path: str | Path) -> MaterialInfo:
        path = Path(path)
        boundary = uuid.uuid4().hex
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        # Like browsers: the UTF-8 file name goes straight into filename="..." (quotes escaped);
        # Starlette ignores RFC 2231 filename*= and would keep a percent-encoded name.
        safe_name = path.name.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", "")
        head = (
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"file\"; filename=\"{safe_name}\"\r\n"
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8")
        body = head + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        d = self._request("POST", "/materials", raw=body, content_type=f"multipart/form-data; boundary={boundary}",
                          timeout=UPLOAD_TIMEOUT)
        return _material(d)

    def material_text(self, material_id: int) -> str:
        return self._request("GET", f"/materials/{material_id}/text")["text"]

    def delete_material(self, material_id: int) -> None:
        self._request("DELETE", f"/materials/{material_id}")

    # --- own simulations ---------------------------------------------------------------------
    def list_simulations(self) -> list[SimulationInfo]:
        return [_simulation(d) for d in self._request("GET", "/simulations")]

    def create_simulation(self, files: dict[str, str], checks_passed: int = 0, checks_total: int = 0) -> SimulationInfo:
        body = {"files": files, "checks_passed": checks_passed, "checks_total": checks_total}
        return _simulation(self._request("POST", "/simulations", body))

    def update_simulation(self, sim_id: int, files: dict[str, str], checks_passed: int = 0,
                          checks_total: int = 0) -> SimulationInfo:
        body = {"files": files, "checks_passed": checks_passed, "checks_total": checks_total}
        return _simulation(self._request("PUT", f"/simulations/{sim_id}", body))

    def simulation_package(self, sim_id: int, version: int | None = None) -> dict[str, str]:
        query = f"?version={version}" if version is not None else ""
        return self._request("GET", f"/simulations/{sim_id}/package{query}")["files"]

    def simulation_versions(self, sim_id: int) -> list[VersionInfo]:
        return [VersionInfo(**{**d, "created_at": datetime.fromisoformat(d["created_at"])})
                for d in self._request("GET", f"/simulations/{sim_id}/versions")]

    def restore_simulation(self, sim_id: int, version: int) -> SimulationInfo:
        return _simulation(self._request("POST", f"/simulations/{sim_id}/versions/{version}/restore"))

    def delete_simulation(self, sim_id: int) -> None:
        self._request("DELETE", f"/simulations/{sim_id}")

    # --- chats -------------------------------------------------------------------------------
    def list_chats(self) -> list[ChatInfo]:
        return [_chat(d) for d in self._request("GET", "/chats")]

    def create_chat(self) -> ChatInfo:
        return _chat(self._request("POST", "/chats"))

    def get_chat(self, chat_id: int) -> ChatInfo:
        return _chat(self._request("GET", f"/chats/{chat_id}"))

    def rename_chat(self, chat_id: int, title: str) -> ChatInfo:
        return _chat(self._request("PATCH", f"/chats/{chat_id}", {"title": title}))

    def delete_chat(self, chat_id: int) -> None:
        self._request("DELETE", f"/chats/{chat_id}")

    def get_messages(self, chat_id: int) -> list[MessageInfo]:
        return [_message(d) for d in self._request("GET", f"/chats/{chat_id}/messages")]

    def add_message(
        self, chat_id: int, role: str, content: str,
        provider: str | None = None, model: str | None = None, duration_ms: int | None = None,
        input_tokens: int | None = None, output_tokens: int | None = None, cost_usd: float | None = None,
        parent_id: int | None = None,
    ) -> MessageInfo:
        body = {
            "role": role, "content": content, "provider": provider, "model": model, "duration_ms": duration_ms,
            "input_tokens": input_tokens, "output_tokens": output_tokens, "cost_usd": cost_usd,
            "parent_id": parent_id,
        }
        return _message(self._request("POST", f"/chats/{chat_id}/messages", body))

    def select_branch(self, chat_id: int, message_id: int) -> list[MessageInfo]:
        return [_message(d) for d in self._request("PUT", f"/chats/{chat_id}/active-leaf", {"message_id": message_id})]

    def set_chat_skills(self, chat_id: int, ids: list[int]) -> ChatInfo:
        return _chat(self._request("PUT", f"/chats/{chat_id}/skills", {"ids": list(ids)}))

    def set_chat_materials(self, chat_id: int, ids: list[int]) -> ChatInfo:
        return _chat(self._request("PUT", f"/chats/{chat_id}/materials", {"ids": list(ids)}))

    def set_chat_mode(self, chat_id: int, mode: str | None) -> ChatInfo:
        return _chat(self._request("PUT", f"/chats/{chat_id}/mode", {"mode": mode or None}))

    def set_chat_simulation(self, chat_id: int, sim_id: str | None) -> ChatInfo:
        return _chat(self._request("PUT", f"/chats/{chat_id}/simulation", {"simulation": sim_id or None}))

    def usage_summary(self, since: datetime) -> list[ProviderUsage]:
        query = urllib.parse.urlencode({"since": since.isoformat()})
        return [ProviderUsage(**d) for d in self._request("GET", f"/usage?{query}")]

    def get_context(self, chat_id: int) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        d = self._request("GET", f"/chats/{chat_id}/context")
        return [(s["name"], s["content"]) for s in d["skills"]], [(m["filename"], m["text"]) for m in d["materials"]]
