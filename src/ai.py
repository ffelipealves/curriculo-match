from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from src.config import Settings, resolve_model_for_effort

T = TypeVar("T", bound=BaseModel)
ProgressCallback = Callable[[str, int], None]


class AIError(RuntimeError):
    """Erro ao executar ou interpretar a resposta da IA."""


def _inline_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Resolve $ref/#/$defs do Pydantic para máxima compatibilidade com --json-schema."""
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


def _extract_result_payload(envelope: dict[str, Any]) -> Any:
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
        try:
            return json.loads(resp.strip())
        except json.JSONDecodeError as exc:
            raise AIError(f"`response` do `agy` não é JSON válido: {resp[:400]}") from exc

    raise AIError(f"Envelope inesperado do `agy`: chaves={list(envelope.keys())}")


def _notify(cb: ProgressCallback | None, message: str, percent: int) -> None:
    if cb is not None:
        try:
            cb(message, percent)
        except Exception:
            pass


def run_structured(
    prompt: str,
    response_model: type[T],
    settings: Settings,
    *,
    effort: str = "low",
    on_progress: ProgressCallback | None = None,
) -> T:
    """
    Executa o `agy` CLI com `--output-format stream-json` e `--json-schema`,
    reportando eventos reais de progresso via `on_progress(mensagem, percentual)`.

    Se um dia você quiser trocar o `agy` pela API do Gemini/OpenAI,
    basta substituir a implementação desta única função.
    """
    schema = _inline_json_schema(response_model.model_json_schema())

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".schema.json", encoding="utf-8", delete=False
    ) as tmp:
        json.dump(schema, tmp, ensure_ascii=False)
        schema_path = Path(tmp.name)

    try:
        cmd = [
            settings.agy_bin,
            "--output-format",
            "stream-json",
            "--disable-slash-commands",
            "--print-timeout",
            f"{settings.agy_timeout}s",
            "--json-schema",
            str(schema_path),
        ]
        resolved_model = resolve_model_for_effort(settings.agy_model, effort)
        if resolved_model:
            cmd.extend(["--model", resolved_model])
        else:
            cmd.extend(["--effort", effort])
        cmd.extend(["-p", prompt])

        # Evita herdar variáveis de sessão/conversa antigas do terminal onde o uvicorn foi aberto
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("ANTIGRAVITY_", "AGY_"))
        }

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
        except FileNotFoundError as exc:
            raise AIError(
                f"Binário '{settings.agy_bin}' não encontrado no PATH."
            ) from exc

        timed_out = False

        def _kill_on_timeout() -> None:
            nonlocal timed_out
            timed_out = True
            try:
                proc.kill()
            except OSError:
                pass

        timer = threading.Timer(settings.agy_timeout + 30, _kill_on_timeout)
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
                    model_name = (event.get("init") or {}).get("model") or settings.agy_model
                    label = f" ({model_name})" if model_name else ""
                    _notify(on_progress, f"Sessão iniciada{label}. Enviando contexto...", 35)
                elif ev_type == "step_update":
                    step = event.get("step_update") or {}
                    step_type = step.get("step_type")
                    if step_type == "user_input":
                        _notify(on_progress, "Prompt recebido — IA analisando informações...", 50)
                    elif step_type == "agent_response":
                        _notify(on_progress, "IA gerando resposta estruturada...", 72)
                    elif step_type == "finish":
                        _notify(on_progress, "Finalizando e validando JSON...", 85)
                elif ev_type == "result" and isinstance(event.get("result"), dict):
                    final_result = event["result"]

            stderr_text = proc.stderr.read() if proc.stderr is not None else ""
            returncode = proc.wait()
        finally:
            timer.cancel()

        if timed_out:
            raise AIError(
                f"Timeout após {settings.agy_timeout}s executando '{settings.agy_bin}'."
            )

        if returncode != 0:
            err = (stderr_text or "\n".join(raw_lines[-3:])).strip()
            raise AIError(f"`agy` falhou (exit {returncode}): {err[:500]}")

        envelope = final_result or last_json
        if not isinstance(envelope, dict):
            raise AIError("`agy` não retornou nenhum JSON válido.")

        payload = _extract_result_payload(envelope)
        try:
            return response_model.model_validate(payload)
        except Exception as exc:
            raise AIError(
                f"Resposta da IA não bate com o schema {response_model.__name__}: {exc}"
            ) from exc
    finally:
        schema_path.unlink(missing_ok=True)


def fetch_usage(settings: Settings) -> dict[str, Any]:
    """Consulta a cota disponível da conta via `agy usage --json`."""
    clean_env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("ANTIGRAVITY_", "AGY_"))
    }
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
            label = "Janela 5h" if window == "5h" else ("Semanal" if window == "weekly" else str(b.get("name") or window))
            buckets_out.append(
                {
                    "id": str(b.get("id") or ""),
                    "window": window,
                    "label": label,
                    "remaining_percent": max(0, min(100, pct)),
                    "reset_time": b.get("reset_time") or "",
                }
            )
        # Mostra primeiro janela 5h (mais imediata), depois semanal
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
