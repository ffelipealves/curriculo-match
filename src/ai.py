from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel

from src.config import (
    DEFAULT_OPENAI_BASE_URL,
    ResolvedAIConfig,
    Settings,
    resolve_active_ai_config,
)

T = TypeVar("T", bound=BaseModel)
ProgressCallback = Callable[[str, int], None]

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*\n?(.*?)\n?```$", re.DOTALL | re.IGNORECASE)
_OPENAI_REASONING_PREFIXES: tuple[str, ...] = ("o1", "o3", "o4", "gpt-5")
_ORIG_HTTPX_POST = httpx.post
_http_client_lock = threading.Lock()
_http_client: httpx.Client | None = None


def _lower_process_priority(pid: int | None, nice_value: int = 10) -> None:
    """Reduz a prioridade de CPU de CLIs locais no Unix para não competir com jogos/apps."""
    if not isinstance(pid, int) or pid <= 0 or not hasattr(os, "setpriority"):
        return
    try:
        os.setpriority(os.PRIO_PROCESS, pid, nice_value)
    except (OSError, PermissionError):
        pass


def _http_post(
    url: str,
    *,
    headers: dict[str, str],
    json: dict[str, Any],
    timeout: float,
) -> httpx.Response:
    """Usa pool keep-alive compartilhado (httpx.Client) preservando compatibilidade com monkeypatch."""
    global _http_client
    if httpx.post is not _ORIG_HTTPX_POST:
        return httpx.post(url, headers=headers, json=json, timeout=timeout)
    with _http_client_lock:
        if _http_client is None or _http_client.is_closed:
            _http_client = httpx.Client(
                limits=httpx.Limits(max_keepalive_connections=4, max_connections=8),
            )
        client = _http_client
    return client.post(url, headers=headers, json=json, timeout=timeout)


class AIError(RuntimeError):
    """Erro ao executar ou interpretar a resposta da IA."""


def _inline_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Resolve $ref/#/$defs do Pydantic para máxima compatibilidade com CLIs e APIs."""
    defs = schema.get("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, list):
            return [resolve(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            ref = node["$ref"]
            if isinstance(ref, str) and ref.startswith("#/$defs/"):
                key = ref.split("/")[-1]
                if key in defs:
                    merged = dict(defs[key])
                    for k, v in node.items():
                        if k != "$ref":
                            merged[k] = v
                    return resolve(merged)
        return {k: resolve(v) for k, v in node.items() if k not in ("$defs", "title")}

    return resolve(schema)


def _strict_openai_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """
    Adapta o JSON Schema para o modo estrito da OpenAI / Codex CLI:
    - Todo objeto tem `additionalProperties: false`
    - Toda propriedade de um objeto entra em `required`
    - Remove chaves não suportadas no modo estrito (como `default`)
    """
    inlined = _inline_json_schema(schema)

    def harden(node: Any) -> Any:
        if isinstance(node, list):
            return [harden(item) for item in node]
        if not isinstance(node, dict):
            return node

        cleaned: dict[str, Any] = {}
        for k, v in node.items():
            if k in ("default", "$defs", "title"):
                continue
            cleaned[k] = harden(v)

        if cleaned.get("type") == "object" and isinstance(cleaned.get("properties"), dict):
            cleaned["additionalProperties"] = False
            cleaned["required"] = list(cleaned["properties"].keys())
        return cleaned

    return harden(inlined)


def _parse_json_text(raw: str, *, source: str) -> Any:
    """Interpreta texto JSON, tolerando blocos ```json ... ``` ou ruído ao redor."""
    text = (raw or "").strip()
    if not text:
        raise AIError(f"{source} retornou uma resposta vazia.")

    fence_match = _CODE_FENCE_RE.match(text)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                pass
        raise AIError(f"Resposta de {source} não é JSON válido: {text[:400]}")


def _extract_agy_payload(envelope: dict[str, Any]) -> Any:
    """Extrai o JSON estruturado do objeto final `result` retornado pelo `agy`."""
    status = envelope.get("status")
    if status and status != "SUCCESS":
        raise AIError(f"`agy` retornou status={status}: {envelope.get('error') or envelope}")

    if envelope.get("structured_output") is not None:
        return envelope["structured_output"]

    resp = envelope.get("response")
    if isinstance(resp, dict):
        return resp
    if isinstance(resp, str):
        return _parse_json_text(resp, source="`agy`")

    raise AIError(f"Envelope inesperado do `agy`: chaves={list(envelope.keys())}")


def _extract_claude_payload(envelope: dict[str, Any]) -> Any:
    """Extrai o JSON estruturado do envelope retornado por `claude -p --output-format json`."""
    if envelope.get("is_error"):
        err = envelope.get("result") or envelope.get("error") or envelope
        raise AIError(f"`claude` retornou erro: {str(err)[:400]}")

    if envelope.get("structured_output") is not None:
        return envelope["structured_output"]

    result = envelope.get("result")
    if isinstance(result, dict):
        return result
    if isinstance(result, str) and result.strip():
        return _parse_json_text(result, source="`claude`")

    raise AIError(f"Envelope inesperado do `claude`: chaves={list(envelope.keys())}")


def _extract_http_error(resp: httpx.Response, provider_label: str) -> str:
    detail = ""
    try:
        body = resp.json()
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict):
                detail = str(err.get("message") or err.get("status") or err)
            elif err:
                detail = str(err)
            elif body.get("message"):
                detail = str(body["message"])
    except Exception:
        detail = (resp.text or "").strip()
    detail = detail[:400] if detail else resp.reason_phrase
    return f"{provider_label} retornou HTTP {resp.status_code}: {detail}"


def _notify(cb: ProgressCallback | None, message: str, percent: int) -> None:
    if cb is not None:
        try:
            cb(message, percent)
        except Exception:
            pass


def _clean_env_excluding(*prefixes_or_keys: str) -> dict[str, str]:
    """Copia os.environ removendo chaves exatas ou prefixos terminados em '_'."""
    out: dict[str, str] = {}
    for k, v in os.environ.items():
        skip = False
        for rule in prefixes_or_keys:
            if rule.endswith("_"):
                if k.startswith(rule):
                    skip = True
                    break
            elif k == rule:
                skip = True
                break
        if not skip:
            out[k] = v
    return out


# =============================================================================
# 1. CLIs Locais (usam créditos da assinatura/conta autenticada localmente)
# =============================================================================


def _run_agy_cli(
    prompt: str,
    schema: dict[str, Any],
    config: ResolvedAIConfig,
    settings: Settings,
    on_progress: ProgressCallback | None,
) -> Any:
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".schema.json", encoding="utf-8", delete=False
    ) as tmp:
        json.dump(schema, tmp, ensure_ascii=False)
        schema_path = Path(tmp.name)

    try:
        cmd = [
            config.binary,
            "--output-format",
            "stream-json",
            "--disable-slash-commands",
            "--print-timeout",
            f"{config.timeout}s",
            "--json-schema",
            str(schema_path),
        ]
        if config.model:
            cmd.extend(["--model", config.model])
        else:
            cmd.extend(["--effort", config.effort])
        cmd.extend(["-p", prompt])

        clean_env = _clean_env_excluding("ANTIGRAVITY_", "AGY_")
        _notify(on_progress, "Iniciando sessão do agy...", 20)

        try:
            proc = subprocess.Popen(
                cmd,
                cwd=settings.project_dir,
                env=clean_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            _lower_process_priority(getattr(proc, "pid", None))
        except FileNotFoundError as exc:
            raise AIError(
                f"Binário '{config.binary}' não encontrado no PATH. Instale o `agy` ou troque o provider nas Configurações."
            ) from exc

        timed_out = False

        def _kill_on_timeout() -> None:
            nonlocal timed_out
            timed_out = True
            try:
                proc.kill()
            except OSError:
                pass

        timer = threading.Timer(config.timeout + 30, _kill_on_timeout)
        timer.daemon = True
        timer.start()

        final_result: dict[str, Any] | None = None
        last_json: dict[str, Any] | None = None
        raw_lines: list[str] = []

        try:
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue
                raw_lines.append(line)
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue

                if not isinstance(event, dict):
                    continue
                last_json = event
                ev_type = event.get("event")

                if ev_type == "init":
                    model_name = (event.get("init") or {}).get("model") or config.model
                    label = f" ({model_name})" if model_name else ""
                    _notify(on_progress, f"Sessão agy iniciada{label}. Enviando contexto...", 35)
                elif ev_type == "step_update":
                    step = event.get("step_update") or {}
                    step_type = step.get("step_type")
                    if step_type == "user_input":
                        _notify(on_progress, "Prompt recebido — agy analisando informações...", 50)
                    elif step_type == "agent_response":
                        _notify(on_progress, "agy gerando resposta estruturada...", 72)
                    elif step_type == "finish":
                        _notify(on_progress, "Finalizando e validando JSON...", 85)
                elif ev_type == "result" and isinstance(event.get("result"), dict):
                    final_result = event["result"]

            stderr_text = proc.stderr.read() if proc.stderr is not None else ""
            returncode = proc.wait()
        finally:
            timer.cancel()

        if timed_out:
            raise AIError(f"Timeout após {config.timeout}s executando '{config.binary}'.")

        if returncode != 0:
            err = (stderr_text or "\n".join(raw_lines[-3:])).strip()
            raise AIError(f"`agy` falhou (exit {returncode}): {err[:500]}")

        envelope = final_result or last_json
        if not isinstance(envelope, dict):
            raise AIError("`agy` não retornou nenhum JSON válido.")

        return _extract_agy_payload(envelope)
    finally:
        schema_path.unlink(missing_ok=True)


def _run_codex_cli(
    prompt: str,
    schema: dict[str, Any],
    config: ResolvedAIConfig,
    settings: Settings,
    on_progress: ProgressCallback | None,
) -> Any:
    strict_schema = _strict_openai_schema(schema)

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".schema.json", encoding="utf-8", delete=False
    ) as schema_tmp:
        json.dump(strict_schema, schema_tmp, ensure_ascii=False)
        schema_path = Path(schema_tmp.name)

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".last.json", encoding="utf-8", delete=False
    ) as out_tmp:
        out_path = Path(out_tmp.name)

    try:
        cmd = [
            config.binary,
            "exec",
            "--sandbox",
            "read-only",
            "--skip-git-repo-check",
            "--json",
            "--output-schema",
            str(schema_path),
            "--output-last-message",
            str(out_path),
        ]
        if config.model:
            cmd.extend(["--model", config.model])
        if config.effort:
            cmd.extend(["-c", f'model_reasoning_effort="{config.effort}"'])
        cmd.append("-")  # lê o prompt via stdin

        # Remove OPENAI_API_KEY/BASE_URL para garantir uso dos créditos da conta local do Codex CLI
        clean_env = _clean_env_excluding("OPENAI_API_KEY", "OPENAI_BASE_URL")
        label = f" ({config.model})" if config.model else ""
        _notify(on_progress, f"Iniciando Codex CLI{label}...", 22)

        try:
            proc = subprocess.Popen(
                cmd,
                cwd=settings.project_dir,
                env=clean_env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            _lower_process_priority(getattr(proc, "pid", None))
        except FileNotFoundError as exc:
            raise AIError(
                f"Binário '{config.binary}' não encontrado no PATH. Instale o OpenAI Codex CLI (`codex`) ou troque o provider nas Configurações."
            ) from exc

        timed_out = False

        def _kill_on_timeout() -> None:
            nonlocal timed_out
            timed_out = True
            try:
                proc.kill()
            except OSError:
                pass

        timer = threading.Timer(config.timeout, _kill_on_timeout)
        timer.daemon = True
        timer.start()

        last_agent_text = ""
        raw_lines: list[str] = []

        try:
            assert proc.stdin is not None
            proc.stdin.write(prompt)
            proc.stdin.close()

            assert proc.stdout is not None
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue
                raw_lines.append(line)
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(event, dict):
                    continue

                ev_type = str(event.get("type") or "")
                if ev_type == "thread.started":
                    _notify(on_progress, "Sessão Codex iniciada. Enviando contexto...", 35)
                elif ev_type == "turn.started":
                    _notify(on_progress, "Codex analisando informações...", 55)
                elif ev_type in ("item.completed", "item.updated"):
                    item = event.get("item") or {}
                    if isinstance(item, dict) and item.get("type") == "agent_message":
                        txt = item.get("text")
                        if isinstance(txt, str) and txt.strip():
                            last_agent_text = txt.strip()
                            _notify(on_progress, "Codex gerando resposta estruturada...", 76)
                elif ev_type == "turn.completed":
                    _notify(on_progress, "Finalizando e validando JSON...", 88)

            stderr_text = proc.stderr.read() if proc.stderr is not None else ""
            returncode = proc.wait()
        finally:
            timer.cancel()

        if timed_out:
            raise AIError(f"Timeout após {config.timeout}s executando '{config.binary}'.")

        if returncode != 0:
            err = (stderr_text or "\n".join(raw_lines[-3:])).strip()
            raise AIError(f"`codex` falhou (exit {returncode}): {err[:500]}")

        file_text = out_path.read_text(encoding="utf-8").strip() if out_path.exists() else ""
        final_text = file_text or last_agent_text
        if not final_text:
            raise AIError("`codex` concluiu sem retornar resposta JSON.")

        return _parse_json_text(final_text, source="`codex`")
    finally:
        schema_path.unlink(missing_ok=True)
        out_path.unlink(missing_ok=True)


def _run_claude_cli(
    prompt: str,
    schema: dict[str, Any],
    config: ResolvedAIConfig,
    settings: Settings,
    on_progress: ProgressCallback | None,
) -> Any:
    schema_json = json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
    cmd = [
        config.binary,
        "-p",
        "--output-format",
        "json",
        "--no-session-persistence",
        "--json-schema",
        schema_json,
    ]
    if config.model:
        cmd.extend(["--model", config.model])
    if config.effort:
        cmd.extend(["--effort", config.effort])

    # Remove ANTHROPIC_API_KEY para usar os créditos da assinatura local do Claude Code (OAuth)
    clean_env = _clean_env_excluding("ANTHROPIC_API_KEY", "CLAUDECODE")
    label = f" ({config.model})" if config.model else ""
    _notify(on_progress, f"Executando Claude Code CLI{label}...", 30)

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=settings.project_dir,
            env=clean_env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        _lower_process_priority(getattr(proc, "pid", None))
    except FileNotFoundError as exc:
        raise AIError(
            f"Binário '{config.binary}' não encontrado no PATH. Instale o Claude Code CLI (`claude`) ou troque o provider nas Configurações."
        ) from exc

    try:
        _notify(on_progress, "Claude Code analisando e estruturando JSON...", 60)
        stdout_text, stderr_text = proc.communicate(input=prompt, timeout=config.timeout)
    except subprocess.TimeoutExpired as exc:
        proc.kill()
        proc.communicate()
        raise AIError(f"Timeout após {config.timeout}s executando '{config.binary}'.") from exc

    if proc.returncode != 0:
        err = (stderr_text or stdout_text or "").strip()
        raise AIError(f"`claude` falhou (exit {proc.returncode}): {err[:500]}")

    _notify(on_progress, "Validando JSON retornado pelo Claude Code...", 88)
    raw = (stdout_text or "").strip()
    parsed = _parse_json_text(raw, source="`claude`")
    if isinstance(parsed, dict) and (
        "structured_output" in parsed or "result" in parsed or "is_error" in parsed
    ):
        return _extract_claude_payload(parsed)
    return parsed


# =============================================================================
# 2. APIs Diretas (HTTP via httpx com chave de API do usuário)
# =============================================================================


def _run_gemini_api(
    prompt: str,
    schema: dict[str, Any],
    config: ResolvedAIConfig,
    settings: Settings,
    on_progress: ProgressCallback | None,
) -> Any:
    if not config.api_key:
        raise AIError(
            "Chave da Google Gemini API não configurada. Informe `GEMINI_API_KEY` nas Configurações ou no `.env`."
        )

    model = config.model or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
        },
    }

    _notify(on_progress, f"Consultando Google Gemini API ({model})...", 40)
    try:
        resp = _http_post(
            url,
            headers={
                "x-goog-api-key": config.api_key,
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=float(config.timeout),
        )
    except httpx.TimeoutException as exc:
        raise AIError(f"Timeout após {config.timeout}s chamando Google Gemini API.") from exc
    except httpx.HTTPError as exc:
        raise AIError(f"Erro de conexão com Google Gemini API: {exc}") from exc

    if resp.status_code >= 400:
        raise AIError(_extract_http_error(resp, "Google Gemini API"))

    _notify(on_progress, "Validando resposta estruturada da Gemini API...", 85)
    body = resp.json()
    candidates = body.get("candidates") or []
    if not candidates:
        raise AIError(f"Google Gemini API não retornou candidatos: {str(body)[:300]}")

    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    text = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()
    return _parse_json_text(text, source="Google Gemini API")


def _run_openai_api(
    prompt: str,
    schema: dict[str, Any],
    config: ResolvedAIConfig,
    settings: Settings,
    on_progress: ProgressCallback | None,
    *,
    schema_name: str = "StructuredOutput",
) -> Any:
    base_url = (config.base_url or DEFAULT_OPENAI_BASE_URL).rstrip("/")
    is_official = base_url.startswith("https://api.openai.com")
    if is_official and not config.api_key:
        raise AIError(
            "Chave da OpenAI API não configurada. Informe `OPENAI_API_KEY` nas Configurações ou no `.env`."
        )

    model = config.model or "gpt-4.1-mini"
    strict_schema = _strict_openai_schema(schema)
    url = f"{base_url}/chat/completions"

    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": schema_name,
                "strict": True,
                "schema": strict_schema,
            },
        },
    }
    if any(model.lower().startswith(prefix) for prefix in _OPENAI_REASONING_PREFIXES):
        payload["reasoning_effort"] = config.effort

    headers = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"

    _notify(on_progress, f"Consultando OpenAI API ({model})...", 40)
    try:
        resp = _http_post(
            url,
            headers=headers,
            json=payload,
            timeout=float(config.timeout),
        )
    except httpx.TimeoutException as exc:
        raise AIError(f"Timeout após {config.timeout}s chamando OpenAI API.") from exc
    except httpx.HTTPError as exc:
        raise AIError(f"Erro de conexão com OpenAI API ({base_url}): {exc}") from exc

    if resp.status_code >= 400:
        raise AIError(_extract_http_error(resp, "OpenAI API"))

    _notify(on_progress, "Validando resposta estruturada da OpenAI API...", 85)
    body = resp.json()
    choices = body.get("choices") or []
    if not choices:
        raise AIError(f"OpenAI API não retornou escolhas: {str(body)[:300]}")

    message = choices[0].get("message") or {}
    if message.get("refusal"):
        raise AIError(f"OpenAI API recusou a resposta: {message['refusal']}")

    content = message.get("content")
    if isinstance(content, list):
        content = "".join(
            str(part.get("text") or "") for part in content if isinstance(part, dict)
        )
    return _parse_json_text(str(content or ""), source="OpenAI API")


def _run_anthropic_api(
    prompt: str,
    schema: dict[str, Any],
    config: ResolvedAIConfig,
    settings: Settings,
    on_progress: ProgressCallback | None,
) -> Any:
    if not config.api_key:
        raise AIError(
            "Chave da Anthropic API não configurada. Informe `ANTHROPIC_API_KEY` nas Configurações ou no `.env`."
        )

    model = config.model or "claude-sonnet-4-5"
    url = "https://api.anthropic.com/v1/messages"
    payload: dict[str, Any] = {
        "model": model,
        "max_tokens": 4096,
        "messages": [{"role": "user", "content": prompt}],
        "tools": [
            {
                "name": "emit_structured_output",
                "description": "Retorna o resultado final estruturado seguindo rigorosamente o schema.",
                "input_schema": schema,
            }
        ],
        "tool_choice": {"type": "tool", "name": "emit_structured_output"},
    }

    _notify(on_progress, f"Consultando Anthropic API ({model})...", 40)
    try:
        resp = _http_post(
            url,
            headers={
                "x-api-key": config.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=float(config.timeout),
        )
    except httpx.TimeoutException as exc:
        raise AIError(f"Timeout após {config.timeout}s chamando Anthropic API.") from exc
    except httpx.HTTPError as exc:
        raise AIError(f"Erro de conexão com Anthropic API: {exc}") from exc

    if resp.status_code >= 400:
        raise AIError(_extract_http_error(resp, "Anthropic API"))

    _notify(on_progress, "Validando resposta estruturada da Anthropic API...", 85)
    body = resp.json()
    for block in body.get("content") or []:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            tool_input = block.get("input")
            if isinstance(tool_input, dict):
                return tool_input
    # Fallback se algum modelo devolver JSON puro em bloco text
    text_parts = [
        str(b.get("text") or "")
        for b in (body.get("content") or [])
        if isinstance(b, dict) and b.get("type") == "text"
    ]
    combined = "".join(text_parts).strip()
    if combined:
        return _parse_json_text(combined, source="Anthropic API")
    raise AIError("Anthropic API não retornou bloco estruturado válido.")


# =============================================================================
# Ponto único de entrada usado pela fila de jobs
# =============================================================================


def run_structured(
    prompt: str,
    response_model: type[T],
    settings: Settings,
    *,
    effort: str = "low",
    provider: str | None = None,
    on_progress: ProgressCallback | None = None,
) -> T:
    """
    Executa a IA usando o provider configurado (CLIs locais `agy`/`codex`/`claude`
    ou APIs diretas Gemini/OpenAI/Anthropic), valida contra `response_model`
    e reporta progresso via `on_progress(mensagem, percentual)`.
    """
    config = resolve_active_ai_config(
        settings, effort=effort, provider_override=provider
    )
    schema = _inline_json_schema(response_model.model_json_schema())

    if config.provider == "agy":
        payload = _run_agy_cli(prompt, schema, config, settings, on_progress)
    elif config.provider == "codex":
        payload = _run_codex_cli(prompt, schema, config, settings, on_progress)
    elif config.provider == "claude":
        payload = _run_claude_cli(prompt, schema, config, settings, on_progress)
    elif config.provider == "gemini_api":
        payload = _run_gemini_api(prompt, schema, config, settings, on_progress)
    elif config.provider == "openai_api":
        payload = _run_openai_api(
            prompt,
            schema,
            config,
            settings,
            on_progress,
            schema_name=response_model.__name__,
        )
    elif config.provider == "anthropic_api":
        payload = _run_anthropic_api(prompt, schema, config, settings, on_progress)
    else:
        raise AIError(f"Provider de IA desconhecido: '{config.provider}'.")

    try:
        return response_model.model_validate(payload)
    except Exception as exc:
        raise AIError(
            f"Resposta de {config.provider_label} não bate com o schema {response_model.__name__}: {exc}"
        ) from exc


def fetch_usage(settings: Settings) -> dict[str, Any]:
    """Consulta a cota disponível da conta via `agy usage --json`."""
    clean_env = _clean_env_excluding("ANTIGRAVITY_", "AGY_")
    try:
        proc = subprocess.run(
            [settings.agy_bin, "usage", "--json"],
            cwd=settings.project_dir,
            env=clean_env,
            capture_output=True,
            text=True,
            timeout=25,
            check=False,
        )
    except FileNotFoundError as exc:
        raise AIError(f"Binário '{settings.agy_bin}' não encontrado no PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise AIError("Timeout ao consultar `agy usage`.") from exc

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise AIError(f"`agy usage` falhou (exit {proc.returncode}): {err[:300]}")

    raw_text = proc.stdout.strip()
    envelope: dict[str, Any] | None = None
    try:
        envelope = json.loads(raw_text)
    except json.JSONDecodeError:
        for line in reversed(raw_text.splitlines()):
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                try:
                    envelope = json.loads(line)
                    break
                except json.JSONDecodeError:
                    continue

    if not isinstance(envelope, dict):
        raise AIError("Resposta inválida de `agy usage --json`.")

    groups_raw = ((envelope.get("command") or {}).get("data") or {}).get("groups") or []
    groups: list[dict[str, Any]] = []
    for grp in groups_raw:
        if not isinstance(grp, dict):
            continue
        buckets_out: list[dict[str, Any]] = []
        for b in grp.get("buckets") or []:
            if not isinstance(b, dict):
                continue
            frac = b.get("remaining_fraction")
            pct = round(float(frac) * 100) if isinstance(frac, (int, float)) else 0
            window = str(b.get("window") or "")
            label = (
                "Janela 5h"
                if window == "5h"
                else ("Semanal" if window == "weekly" else str(b.get("name") or window))
            )
            buckets_out.append(
                {
                    "id": str(b.get("id") or ""),
                    "window": window,
                    "label": label,
                    "remaining_percent": max(0, min(100, pct)),
                    "reset_time": b.get("reset_time") or "",
                }
            )
        buckets_out.sort(key=lambda x: 0 if x["window"] == "5h" else 1)
        groups.append(
            {
                "name": str(grp.get("name") or ""),
                "description": str(grp.get("description") or ""),
                "buckets": buckets_out,
            }
        )

    return {
        "fetched_at": time.time(),
        "groups": groups,
    }
