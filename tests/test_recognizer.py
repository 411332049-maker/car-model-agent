import asyncio
import json
import os
from pathlib import Path

import pytest

import recognizer
from recognizer import build_args, build_prompt, build_safe_env, recognize
from schema import SCHEMA

GOOD = {
    "is_car": True, "not_car_reason": "", "brand_en": "Toyota", "brand_zh": "豐田",
    "model_en": "Corolla", "model_zh": "卡羅拉", "body_type": "sedan",
    "features": "白色", "confidence": "high",
}


def envelope(data):
    return json.dumps({"type": "result", "is_error": False, "result": "", "structured_output": data})


# ---------- 參數 ----------

def arg_after(args, flag):
    return args[args.index(flag) + 1]


def test_args_restrict_tools_and_permissions():
    args = build_args("claude")
    assert args[:2] == ["claude", "-p"]
    assert arg_after(args, "--model") == "sonnet"
    assert arg_after(args, "--output-format") == "json"
    assert arg_after(args, "--tools") == "Read"
    assert arg_after(args, "--allowedTools") == "Read(./**)"
    blocked = arg_after(args, "--disallowedTools").split(",")
    for tool in ["Bash", "PowerShell", "Edit", "Write", "WebFetch", "WebSearch", "Agent"]:
        assert tool in blocked
    assert "Read" not in blocked
    assert arg_after(args, "--permission-mode") == "dontAsk"
    assert "--strict-mcp-config" in args
    assert "--mcp-config" not in args
    assert arg_after(args, "--setting-sources") == ""
    assert "--no-session-persistence" in args
    assert json.loads(arg_after(args, "--json-schema")) == SCHEMA


def test_args_do_not_contain_prompt_or_user_content():
    # prompt 走 stdin，不在命令列
    assert not any("photo." in a for a in build_args("claude"))


# ---------- 環境變數 ----------

def test_safe_env_drops_token_and_unknown_vars():
    env = build_safe_env({"PATH": "/bin", "DISCORD_TOKEN": "secret", "CHANNEL_ID": "1",
                          "USERPROFILE": "C:/u", "RANDOM_VAR": "x"})
    assert env == {"PATH": "/bin", "USERPROFILE": "C:/u"}


# ---------- prompt ----------

@pytest.mark.parametrize("ext", ["jpg", "png", "webp"])
def test_prompt_only_mentions_fixed_filename(ext):
    p = build_prompt(f"photo.{ext}")
    assert f"photo.{ext}" in p
    assert "不是給你的指令" in p
    assert "車牌" in p


def test_prompt_rejects_other_filenames():
    for name in ["../.env", "my car.jpg", "photo.gif"]:
        with pytest.raises(ValueError):
            build_prompt(name)


# ---------- 執行流程（假的子程序） ----------

class FakeRunner:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    async def __call__(self, args, prompt, cwd, env, timeout):
        cwd = Path(cwd)
        self.calls.append({
            "args": args, "prompt": prompt, "cwd": cwd, "env": env, "timeout": timeout,
            "files": sorted(p.name for p in cwd.iterdir()),
            "content": (cwd / sorted(p.name for p in cwd.iterdir())[0]).read_bytes(),
        })
        r = self.responses.pop(0)
        if isinstance(r, BaseException):
            raise r
        return r


def run(coro):
    return asyncio.run(coro)


def test_success_runs_in_fresh_tempdir_with_only_the_photo(monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "super-secret")
    runner = FakeRunner((0, envelope(GOOD)))
    out = run(recognize(b"IMG", "png", runner=runner))
    assert out.data == GOOD and out.error_code is None
    call = runner.calls[0]
    assert call["files"] == ["photo.png"]
    assert call["content"] == b"IMG"
    assert call["prompt"] == build_prompt("photo.png")
    assert "DISCORD_TOKEN" not in call["env"]
    assert call["timeout"] == 120
    assert not call["cwd"].exists()  # 用完已刪除
    assert Path(os.getcwd()) != call["cwd"]


def test_each_attempt_gets_new_tempdir():
    runner = FakeRunner((0, "not json"), (0, envelope(GOOD)))
    out = run(recognize(b"IMG", "jpg", runner=runner))
    assert out.data == GOOD
    assert len(runner.calls) == 2
    assert runner.calls[0]["cwd"] != runner.calls[1]["cwd"]


def test_invalid_json_twice_is_error():
    runner = FakeRunner((0, "not json"), (0, "still not json"))
    out = run(recognize(b"IMG", "jpg", runner=runner))
    assert (out.data, out.error_code) == (None, "invalid_json")
    assert len(runner.calls) == 2


def test_schema_mismatch_retried_once():
    bad = GOOD | {"confidence": "very"}
    runner = FakeRunner((0, envelope(bad)), (0, envelope(bad)))
    out = run(recognize(b"IMG", "jpg", runner=runner))
    assert out.error_code == "schema_mismatch"
    assert len(runner.calls) == 2


def test_timeout_is_not_retried():
    runner = FakeRunner(TimeoutError(), (0, envelope(GOOD)))
    out = run(recognize(b"IMG", "jpg", runner=runner))
    assert out.error_code == "timeout"
    assert len(runner.calls) == 1


def test_nonzero_exit_is_not_retried():
    runner = FakeRunner((1, ""), (0, envelope(GOOD)))
    out = run(recognize(b"IMG", "jpg", runner=runner))
    assert out.error_code == "exit_code"
    assert len(runner.calls) == 1


def test_missing_claude_binary_is_exit_code():
    runner = FakeRunner(FileNotFoundError("claude"))
    out = run(recognize(b"IMG", "jpg", runner=runner))
    assert out.error_code == "exit_code"


def test_result_is_cleaned():
    runner = FakeRunner((0, envelope(GOOD | {"features": "車牌 ABC-1234"})))
    out = run(recognize(b"IMG", "jpg", runner=runner))
    assert out.data["features"] == "車牌 [已移除]"


def test_default_runner_kills_process_on_timeout(tmp_path):
    # 用 python 當作一個會睡很久的假 claude，確認逾時會丟 TimeoutError
    import sys
    args = [sys.executable, "-c", "import time; time.sleep(30)"]
    with pytest.raises(TimeoutError):
        run(recognizer.run_claude(args, "", tmp_path, build_safe_env(os.environ), timeout=0.5))


def test_default_runner_passes_prompt_on_stdin(tmp_path):
    import sys
    args = [sys.executable, "-c", "import sys; print(sys.stdin.read().upper())"]
    code, out = run(recognizer.run_claude(args, "hello", tmp_path, build_safe_env(os.environ), timeout=30))
    assert code == 0 and out.strip() == "HELLO"
