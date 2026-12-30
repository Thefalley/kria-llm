"""OpenAI-compatible text subset for the isolated OpenCode profile."""
import hmac
import json
import re
import time
import uuid
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import chain
from pathlib import Path

CONFIG = Path(__file__).with_name("opencode.json")
PROFILE = json.loads(CONFIG.read_text(encoding="utf-8"))
MODELS = PROFILE["provider"]["kria"]["models"]
SYSTEM = PROFILE["agent"]["kria"]["prompt"]


def parse(request):
    if not isinstance(request, dict):
        raise ValueError("Expected a JSON object")
    model = request.get("model")
    if not isinstance(model, str) or model not in MODELS:
        raise ValueError("Unknown Kria model")
    if request.get("tools") or request.get("functions") or request.get("n", 1) != 1:
        raise ValueError("Single text response only. Use the Kria chat agent.")
    messages = request.get("messages")
    if not isinstance(messages, list) or not all(isinstance(m, dict) for m in messages):
        raise ValueError("Expected a messages array")
    prefix = ""
    if messages and messages[0].get("role") == "system":
        system = messages[0].get("content")
        if not isinstance(system, str):
            raise ValueError("Expected a text system prompt")
        # Only the profile's known system prompt and OpenCode 1.19.6 metadata.
        # Never silently discard user instructions or project-specific rules.
        metadata = (
            re.escape(SYSTEM) + r"\nYou are powered by the model named " + re.escape(model)
            + r"\. The exact model ID is kria/" + re.escape(model)
            + r"\nHere is some useful information about the environment you are running in:"
            + r"\n<env>\n(?:  [^\n]*\n)+</env>"
        )
        if re.fullmatch(metadata, system):
            system = SYSTEM
        # Gemma joins the system instruction with the first user turn.
        prefix = system + ("\n\n" if model.startswith("gemma-") else "\n") if system else ""
        messages = messages[1:]
    if model == "qwen3-0.6b-1k":
        # The board adds the first user prefix and last assistant generation
        # prompt. Replay intervening turns with the Qwen3 non-thinking template.
        if not len(messages) % 2:
            raise ValueError("Expected a user question after the conversation")
        turns = []
        for i, message in enumerate(messages):
            role = "assistant" if i % 2 else "user"
            body = message.get("content")
            if (message.get("role") != role or not isinstance(body, str) or not body.strip()
                    or message.get("tool_calls") or message.get("function_call")):
                raise ValueError("Only alternating user and assistant text is supported")
            if any(marker in body for marker in ("<|im_start|>", "<|im_end|>", "<|endoftext|>")):
                raise ValueError("Chat control tokens are reserved")
            if i:
                turns.append(f"<|im_end|>\n<|im_start|>{role}\n")
            turns.append(body)
        text = "".join(turns)
    elif len(messages) != 1 or messages[0].get("role") != "user":
        raise ValueError("One turn only. Start a new chat with /new.")
    else:
        text = messages[0].get("content")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Expected one text prompt without attachments")
    limit = request.get("max_tokens", request.get("max_completion_tokens", 96))
    if type(limit) is not int or not 1 <= limit <= MODELS[model]["limit"]["output"]:
        raise ValueError("max_tokens must be in 1..96")
    return model, prefix + (text.strip() if model.startswith("gemma-") else text), limit


class API(ThreadingHTTPServer):
    def __init__(self, backends, key, port=8260):
        if not key:
            raise ValueError("A local session key is required")
        self.backends, self.key = backends, key
        super().__init__(("127.0.0.1", port), Handler)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # The interactive terminal belongs to OpenCode.

    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def authorized(self):
        auth = self.headers.get("Authorization", "").encode()
        if hmac.compare_digest(auth, ("Bearer " + self.server.key).encode()):
            return True
        self.reply(401, {"error": {"message": "Invalid session key"}})
        return False

    def do_GET(self):
        if not self.authorized():
            return
        if self.path != "/v1/models":
            return self.reply(404, {"error": {"message": "Unknown endpoint"}})
        self.reply(200, {"object": "list", "data": [
            {"id": m, "object": "model", "owned_by": "kria", "configured": m in self.server.backends}
            for m in MODELS]})

    def event(self, obj):
        data = json.dumps(obj) if obj is not None else "[DONE]"
        self.wfile.write(("data: " + data + "\n\n").encode())
        self.wfile.flush()

    def do_POST(self):
        if not self.authorized():
            return
        if self.path != "/v1/chat/completions":
            return self.reply(404, {"error": {"message": "Unknown endpoint"}})
        started = False
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 65536:
                raise ValueError("Expected 1..65536 bytes")
            req = json.loads(self.rfile.read(n))
            model, prompt, limit = parse(req)
            backend = self.server.backends.get(model)
            if backend is None:
                mode = {"llama2-7b": "Llama bare-metal + UART K1",
                        "bitnet-2b-4t": "Ubuntu + kv260-bitnet"}.get(model, "Ubuntu + openTARS")
                # OpenCode retries 409 and 5xx. A missing transport needs a
                # different deployment, not a resubmitted prompt.
                return self.reply(422, {"error": {
                    "message": f"{model} unavailable. Requires {mode}. No fallback."}})
            base = dict(id="chatcmpl-" + uuid.uuid4().hex, created=int(time.time()), model=model)
            with closing(backend.generate(model, prompt, limit)) as chunks:
                if not req.get("stream"):
                    msg = dict(role="assistant", content="".join(chunks))
                    return self.reply(200, dict(base, object="chat.completion", choices=[
                        dict(index=0, message=msg, finish_reason="stop")]))
                first = next(chunks, None)  # return HTTP errors before starting SSE
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                started = True

                def send(delta, finish=None):
                    self.event(dict(base, object="chat.completion.chunk", choices=[
                        dict(index=0, delta=delta, finish_reason=finish)]))

                send({"role": "assistant"})
                for part in chain([first], chunks):
                    if part:
                        send({"content": part})
                send({}, "stop")
                self.event(None)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as exc:
            error = {"error": {"message": str(exc) or type(exc).__name__}}
            if started:
                self.event(error)
                self.event(None)
            else:
                # Board/serial faults require operator attention. Do not have
                # OpenCode re-submit a prompt to a potentially busy device.
                self.reply(400 if isinstance(exc, ValueError) else 422, error)
