import pytest

from crew_v2.reviewer.config import ConfigError, ReviewerConfig, RuleFile, matches, parse_config


def test_empty_file_gives_defaults() -> None:
    assert parse_config("") == ReviewerConfig()


def test_full_config() -> None:
    config = parse_config(
        """
instructions = ["AGENTS.md"]
must_fix = "Anything that breaks the build."
protected = [".github/workflows/**"]
excluded = ["**/*.lock"]
max_diff_lines = 500
read_budget = 20
max_turns = 10

[[rules]]
path = "docs/rules/python.md"
applies_to = ["**/*.py"]
"""
    )
    assert config.instructions == ("AGENTS.md",)
    assert config.rules == (RuleFile("docs/rules/python.md", ("**/*.py",)),)
    assert config.protected == (".github/workflows/**",)
    assert (config.max_diff_lines, config.read_budget, config.max_turns) == (500, 20, 10)


@pytest.mark.parametrize(
    "text",
    [
        "unknown = 1",
        "protected = 'one string'",
        "protected = [1]",
        "max_turns = 0",
        "max_turns = true",
        "must_fix = ''",
        "[[rules]]\napplies_to = ['**']",
        "[[rules]]\npath = 'x'\nextra = 1",
        "not toml = = =",
    ],
)
def test_bad_config_is_refused(text: str) -> None:
    with pytest.raises(ConfigError):
        parse_config(text)


def test_globs() -> None:
    assert matches(".github/workflows/ci.yml", [".github/workflows/**"])
    assert matches("src/a/b.py", ["**/*.py"])
    assert matches("b.py", ["**/*.py"])
    assert not matches("src/uv.lock", ["*.lock"])
    assert matches("uv.lock", ["*.lock"])
