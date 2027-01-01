import json

import httpx
import respx

from importsentry.data.generate import run

CFG = {
    "ollama_url": "http://localhost:11434",
    "system_prompt": "s",
    "system_prompt_packages": "list packages",
    "num_predict_packages": 20,
    "temperature": 0.7,
    "num_predict": 50,
    "num_ctx": 2048,
    "max_prompt_chars": 4000,
    "sample_seed": 1,
}


def _fixture_prompts(folder):
    for name in ["SO_AT", "SO_LY", "LLM_AT", "LLM_LY"]:
        (folder / f"{name}.json").write_text("\n".join(json.dumps(f"prompt {i}") for i in range(5)))


@respx.mock
def test_run_saves_answers_and_resumes(tmp_path):
    _fixture_prompts(tmp_path)
    route = respx.post("http://localhost:11434/api/generate").mock(
        return_value=httpx.Response(
            200, json={"response": "pip install x", "done_reason": "stop", "eval_count": 3}
        )
    )
    out = run(
        "t",
        2,
        1,
        ["m1"],
        CFG,
        client=httpx.Client(),
        out_dir=tmp_path / "o",
        prompt_folder=tmp_path,
    )
    assert route.call_count == 8
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert len(rows) == 8 and rows[0]["response"] == "pip install x"
    run(
        "t",
        2,
        1,
        ["m1"],
        CFG,
        client=httpx.Client(),
        out_dir=tmp_path / "o",
        prompt_folder=tmp_path,
    )
    assert route.call_count == 8  # nothing asked twice


@respx.mock
def test_failed_answers_are_not_saved(tmp_path):
    _fixture_prompts(tmp_path)
    respx.post("http://localhost:11434/api/generate").mock(side_effect=httpx.ConnectError("down"))
    out = run(
        "t",
        1,
        1,
        ["m1"],
        CFG,
        client=httpx.Client(),
        out_dir=tmp_path / "o",
        prompt_folder=tmp_path,
    )
    assert out.read_text() == ""


@respx.mock
def test_packages_mode_and_source_filter(tmp_path):
    _fixture_prompts(tmp_path)
    route = respx.post("http://localhost:11434/api/generate").mock(
        return_value=httpx.Response(200, json={"response": "pip install a"})
    )
    out = run(
        "t",
        2,
        1,
        ["m1"],
        CFG,
        client=httpx.Client(),
        out_dir=tmp_path / "o",
        prompt_folder=tmp_path,
        mode="packages",
        sources=["LLM_LY"],
    )
    assert route.call_count == 2
    sent = json.loads(route.calls[0].request.content)
    assert sent["system"] == "list packages" and sent["options"]["num_predict"] == 20
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert {r["prompt_source"] for r in rows} == {"LLM_LY"} and rows[0]["mode"] == "packages"
