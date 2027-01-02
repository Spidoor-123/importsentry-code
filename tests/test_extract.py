from importsentry.data.extract import extract


def names(answer, kind=None):
    return {m.name for m in extract(answer) if kind is None or m.kind == kind}


def test_pip_install_with_extras_and_versions():
    a = "First run:\n```bash\npip install camelot-py[cv] pandas==2.1 -U requests>=2\n```"
    assert names(a, "install") == {"camelot-py", "pandas", "requests"}


def test_install_variants_and_skips():
    a = (
        "`python -m pip install --user Py_YAML` then `uv add httpx` "
        "and `pip install -r requirements.txt`"
    )
    assert names(a, "install") == {"py-yaml", "httpx"}


def test_imports_skip_stdlib_and_map_names():
    a = (
        "```python\nimport os, json\nimport cv2\n"
        "from sklearn.model_selection import train_test_split\nimport fastjsonx\n```"
    )
    found = {m.name: m for m in extract(a)}
    assert set(found) == {"opencv-python", "scikit-learn", "fastjsonx"}
    assert found["opencv-python"].mapped and not found["fastjsonx"].mapped


def test_install_wins_over_import():
    a = "pip install tabula-py\n```python\nimport tabula\n```"
    found = {m.name: m for m in extract(a)}
    assert found["tabula-py"].kind == "install"


def test_relative_imports_and_broken_code():
    a = "```python\nfrom .utils import helper\nimport numpy as np\nprint(\n```"
    assert names(a) == {"numpy"}


def test_requirements_block():
    a = "requirements.txt:\n```\nflask==3.0\nsuper-fake-lib>=1.2\n```"
    assert names(a, "install") == {"flask", "super-fake-lib"}


def test_prose_install_stops_at_ordinary_words():
    a = "You can pip install requests for HTTP and pip install Java is not needed."
    assert names(a, "install") == {"requests"}


def test_stdlib_and_tools_after_install_are_ignored():
    a = "```bash\npip install json os threading git\n```\nThen `pip install python flask`."
    assert names(a, "install") == {"flask"}


def test_imports_in_non_python_blocks_are_ignored():
    a = "```java\nimport java.util.List;\n```\n```python\nimport cStringIO\nimport wx\n```"
    assert names(a) == {"wxpython"}


def test_inline_code_install():
    a = "Install it with `pip install fastapi uvicorn[standard]` and run the app."
    assert names(a, "install") == {"fastapi", "uvicorn"}


def test_filler_words_after_install_are_ignored():
    a = "```bash\npip install needed\npip install all required dependencies\npip install httpx\n```"
    assert names(a, "install") == {"httpx"}
