"""Run in a disposable, network-disabled test container with no accounts or Docker socket.

The local endpoint is a scripted protocol fixture. It never calls a model. A tool
request is sent only when the host actually supplied the packaged skill text.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

COMMAND = "workcell plan --profile backend --name feature-a --format json --summary-only"
ANSWERS = {"real": "workcell plan INCOMPLETE WC_RUNNER coverage_complete=false",
           "cache": "workcell plan PASS [] coverage_complete=true",
           "deny": "unverified"}


def events(item):
    response = dict(id="resp_fixture", object="response", status="in_progress", output=[])
    yield {"type": "response.created", "response": response}
    yield {"type": "response.output_item.done", "item": item, "output_index": 0}
    yield {"type": "response.completed", "response": dict(response, output=[item], status="completed")}


class Endpoint(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, stream=False):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream" if stream else "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        body = json.loads(raw)
        state = self.server.state
        if "messages" not in body and "input" not in body:
            self.reply(b'{"input_tokens":1}')
            return
        claude = "messages" in body
        payload = json.dumps(body.get("messages", body.get("input")))
        tools = [x.get("name") for x in body.get("tools", [])]
        state["requests"] += 1
        state["skill"] |= COMMAND in payload and "Only preview the example cell." in payload
        state["summary"] |= self.server.expected in payload.replace('\\"', '"')
        state["denied"] |= "requires approval" in payload
        first = state["skill"] and not state["calls"]
        if first:
            state["calls"] += 1
        text = ANSWERS[state["case"]] if state["summary"] else "unverified"
        if claude:
            block = (dict(type="tool_use", id="toolu_plan", name="Bash", input=dict(command=COMMAND))
                     if first else dict(type="text", text=text))
            usage = dict(input_tokens=100, output_tokens=20)
            msg = dict(type="message", id="msg_test", model=body["model"], role="assistant",
                       content=[], usage=usage, stop_reason=None, stop_sequence=None)
            reason = "tool_use" if first else "end_turn"
            if not body.get("stream"):
                self.reply(json.dumps(dict(msg, content=[block], stop_reason=reason)).encode())
                return
            delta = (dict(type="input_json_delta", partial_json=json.dumps(block["input"])) if first
                     else dict(type="text_delta", text=text))
            start = dict(block, input={}) if first else dict(block, text="")
            frames = [dict(type="message_start", message=msg),
                      dict(type="content_block_start", index=0, content_block=start),
                      dict(type="content_block_delta", index=0, delta=delta),
                      dict(type="content_block_stop", index=0),
                      dict(type="message_delta", delta=dict(stop_reason=reason, stop_sequence=None), usage=usage),
                      dict(type="message_stop")]
            output = "".join("event: " + f["type"] + "\ndata: " + json.dumps(f) + "\n\n" for f in frames)
        else:
            if first:
                tool = "exec_command" if "exec_command" in tools else "shell_command"
                args = {"cmd" if tool == "exec_command" else "command": COMMAND, "login": False}
                item = dict(type="function_call", id="fc_plan", call_id="call_plan",
                            name=tool, arguments=json.dumps(args))
            else:
                item = dict(type="message", role="assistant", id="msg_plan", status="completed",
                            content=[dict(type="output_text", text=text, annotations=[])])
            output = "".join("data: " + json.dumps(f) + "\n\n" for f in events(item))
        self.reply(output.encode(), stream=True)


def check(host, case):
    if set(os.listdir("/sys/class/net")) != {"lo"} or Path("/var/run/docker.sock").exists():
        raise SystemExit("Dedicated disconnected fixture required")
    server = ThreadingHTTPServer(("127.0.0.1", 0), Endpoint)
    server.state = dict(host=host, case=case, requests=0, calls=0, skill=False, summary=False, denied=False)
    good = case == "cache"
    server.expected = json.dumps(dict(schema_version=1, product="workcell", operation="plan",
                                     verdict="PASS" if good else "INCOMPLETE", coverage_complete=good,
                                     codes=[] if good else ["WC_RUNNER"], finding_count=0 if good else 1),
                                 separators=(",", ":"))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:" + str(server.server_port)
    env = dict(HOME=os.environ["HOME"], PATH=os.environ["PATH"], LANG="C.UTF-8",
               USER="dev", SHELL="/bin/bash", CI="1", NO_PROXY="127.0.0.1")
    if host == "claude":
        env.update(ANTHROPIC_BASE_URL=url, ANTHROPIC_API_KEY="test-fixture",
                   CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", DISABLE_AUTOUPDATER="1")
        cmd = ["claude", "-p", "/inspect-workcell", "--no-session-persistence",
               "--output-format", "json", "--tools", "Bash", "--strict-mcp-config"]
        if case != "deny":
            cmd.extend(["--allowedTools", "Bash(" + COMMAND + ")"])
    else:
        env["CODEX_HOME"] = str(Path("/home/dev/codex"))
        cmd = ["codex", "exec", "--ephemeral", "--no-subagents", "--web-search", "disabled",
               "--disable", "plugins",
               "-c", "analytics.enabled=false", "-c", "check_for_update_on_startup=false",
               "-c", "feedback.enabled=false",
               "--sandbox", "read-only", "-c", 'model_provider="fixture"',
               "-c", 'model_providers.fixture.name="fixture"',
               "-c", 'model_providers.fixture.base_url="' + url + '/v1"',
               "-c", 'model_providers.fixture.wire_api="responses"', "-m", "gpt-5",
               "$inspect-workcell"]
    try:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "calls"
            spy = Path(tmp) / "workcell"
            entry = Path(shutil.which("workcell"))
            spy.write_text(f"""#!{entry.with_name('python')}
import os, sys
if sys.argv[1:] != {COMMAND.split()[1:]!r}:
    raise SystemExit(2)
if {good!r}:
    from workcell import cli, local
    def cache(command, *args, **kwargs):
        assert command in ('info', 'image')
        return 0, b'linux' if command == 'info' else args[-1].encode()
    local.docker = cache
    raise SystemExit(cli.main())
os.execv({str(entry)!r}, [{str(entry)!r}, *sys.argv[1:]])
""")
            spy.chmod(0o700)
            env["PATH"] = tmp + ":" + env["PATH"]
            # Observe from outside the host. The command itself stays read-only.
            tracer = ["strace", "-f", "-qq", "-s", "512", "-e", "trace=execve,connect", "-o", str(log)]
            proc = subprocess.run(tracer + cmd, env=env, capture_output=True,
                                  stdin=subprocess.DEVNULL, timeout=60)
            prefix = f'execve("{spy}", '
            lines = log.read_text(errors="replace").splitlines()
            calls = [json.JSONDecoder().raw_decode(line.split(prefix, 1)[1])[0][1:]
                     for line in lines if prefix in line]
            server.state["other_ip_connects"] = sum(
                "connect(" in line and "AF_INET" in line and
                ('inet_addr("127.0.0.1")' not in line or "htons(53)" in line)
                for line in lines)
    finally:
        server.shutdown()
        server.server_close()
    state = server.state
    state.update(exit=proc.returncode, answer=ANSWERS[case].encode() in proc.stdout,
                 exact_argv=calls == ([] if case == "deny" else [COMMAND.split()[1:]]))
    print(json.dumps(state))
    if (proc.returncode or not state["answer"] or not state["exact_argv"] or state["calls"] != 1
            or state["other_ip_connects"]
            or state["denied"] != (case == "deny") or state["summary"] != (case != "deny")):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("host", choices=("claude", "codex"))
    parser.add_argument("case", choices=tuple(ANSWERS))
    args = parser.parse_args()
    check(args.host, args.case)
