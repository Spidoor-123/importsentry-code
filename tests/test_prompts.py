import json

from importsentry.data.prompts import clean_text, sample


def test_clean_stack_overflow_html():
    raw = "Title: Use &quot;yield&quot;?\nBody: <p>What is <code>yield</code>?</p>"
    assert clean_text(raw, "SO_AT", 4000) == 'Title: Use "yield"?\nBody: What is yield?'


def test_merged_llm_prompts_keep_first():
    raw = 'Generate code for a web server."\n2. "Write a program that copies files.'
    assert clean_text(raw, "LLM_AT", 4000) == "Generate code for a web server."


def test_sample_is_repeatable(tmp_path):
    for name in ["SO_AT", "SO_LY", "LLM_AT", "LLM_LY"]:  # small fixture files
        rows = [
            {"0": f"Title: q{i}\nBody: <p>b</p>"} if name.startswith("SO") else f"p{i}"
            for i in range(50)
        ]
        (tmp_path / f"{name}.json").write_text("\n".join(json.dumps(r) for r in rows))
    a = sample(5, seed=42, folder=tmp_path)
    b = sample(5, seed=42, folder=tmp_path)
    assert [p.prompt_id for p in a] == [p.prompt_id for p in b]
    assert len(a) == 20
