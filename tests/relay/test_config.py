from pathlib import Path

import pytest

from gitkeeper.relay import engines
from gitkeeper.relay.config import (
    EXAMPLE,
    ConfigError,
    create_config,
    data_dir,
    is_model_id,
    load_config,
    parse_repository_input,
    save_repositories,
    store_path,
    validate_models,
)
from gitkeeper.relay.opencode import OpenCodeEngine

REPO = "SumukhaK/Setu-mobile"
OWNER = "SumukhaK"


def write_config(path, text=EXAMPLE):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_data_paths_follow_the_platform(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    assert data_dir(windows=True) == tmp_path / "local" / "GitKeeper"
    assert data_dir(windows=False) == tmp_path / "home" / ".gitkeeper"
    assert store_path(windows=False) == tmp_path / "home" / ".gitkeeper" / "relay.sqlite3"


def test_load_config_reads_the_pilot_shape(tmp_path):
    config = load_config(write_config(tmp_path / "config.toml"))
    assert config.owner == OWNER
    assert config.repositories == (REPO,)
    assert config.required_checks == {REPO: ("build", "test")}


def test_an_empty_check_list_means_no_required_checks(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(EXAMPLE.replace(' = ["build", "test"]', " = []"), encoding="utf-8")
    assert load_config(path).required_checks == {REPO: ()}
    save_repositories(path, [REPO, "other/repo"], {REPO: (), "other/repo": ()})
    assert load_config(path).required_checks == {REPO: (), "other/repo": ()}
    create_config(tmp_path / "new.toml", OWNER, [REPO], {REPO: ()})
    assert load_config(tmp_path / "new.toml").required_checks == {REPO: ()}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (EXAMPLE.replace("\n[required_checks]", "\nunknown = true\n[required_checks]"), "unknown"),
        ('owner = "SumukhaK"\nrepositories = []\n[required_checks]\n', "repositories"),
        (EXAMPLE.replace('"SumukhaK/Setu-mobile" = ["build", "test"]\n', ""), "required_checks"),
        (EXAMPLE + '\n[required_checks."SumukhaK/other"]\nbuild = ["build"]\n', "required_checks"),
        (EXAMPLE.replace('["build", "test"]', '"build"'), "required_checks"),
        (
            EXAMPLE.replace('owner = "SumukhaK"', 'owner = " SumukhaK "'),
            "owner",
        ),
        (
            EXAMPLE.replace('["build", "test"]', '[" build", "test"]'),
            "required_checks",
        ),
        (EXAMPLE.replace('"SumukhaK/Setu-mobile"', '"not-a-repository"', 1), "repository"),
        (EXAMPLE.replace(REPO, "bad_owner/repo"), "repositories"),
        (EXAMPLE.replace(REPO, "-bad/repo"), "repositories"),
        (EXAMPLE.replace(REPO, "bad-/repo"), "repositories"),
        (EXAMPLE.replace(REPO, "bad--owner/repo"), "repositories"),
        (EXAMPLE.replace(REPO, f"{'a' * 40}/repo"), "repositories"),
        ("not = [valid", "TOML"),
    ],
)
def test_load_config_rejects_invalid_settings(tmp_path, text, message):
    with pytest.raises(ConfigError, match=message):
        load_config(write_config(tmp_path / "config.toml", text))


@pytest.mark.parametrize(
    "owner",
    ["not_a_login", "-SumukhaK", "SumukhaK-", "Sumu--khaK", "a" * 40],
)
def test_load_config_rejects_invalid_github_logins(tmp_path, owner):
    text = EXAMPLE.replace('owner = "SumukhaK"', f'owner = "{owner}"')
    with pytest.raises(ConfigError, match="owner"):
        load_config(write_config(tmp_path / "config.toml", text))


def test_load_config_preserves_valid_login_and_internal_check_spaces(tmp_path):
    text = EXAMPLE.replace('owner = "SumukhaK"', 'owner = "valid-user"').replace(
        '["build", "test"]', '["build debug", "test"]'
    )
    config = load_config(write_config(tmp_path / "config.toml", text))
    assert config.owner == "valid-user"
    assert config.required_checks == {REPO: ("build debug", "test")}


@pytest.mark.parametrize("repository", ["valid-owner/Some_repo", f"{'a' * 39}/.github"])
def test_load_config_accepts_valid_repository_names(tmp_path, repository):
    text = EXAMPLE.replace(REPO, repository)
    config = load_config(write_config(tmp_path / "config.toml", text))
    assert config.repositories == (repository,)
    assert config.required_checks == {repository: ("build", "test")}


def test_missing_config_names_the_path_and_shows_an_example(tmp_path):
    path = tmp_path / "missing" / "config.toml"
    with pytest.raises(ConfigError) as caught:
        load_config(path)
    assert str(path) in str(caught.value)
    assert EXAMPLE in str(caught.value)


def test_autopilot_defaults_when_table_missing(tmp_path):
    text = EXAMPLE.split("\n[autopilot]")[0] + "\n"
    config = load_config(write_config(tmp_path / "config.toml", text))
    assert config.autopilot.enabled is False
    assert config.autopilot.review_models == (
        "opencode-go/kimi-k3.1-pro",
        "opencode-go/deepseek-v4-pro",
    )
    assert config.autopilot.retry_after_minutes == 60
    assert config.autopilot.review_timeout_s == 900
    assert config.autopilot.fix_timeout_s == 1800
    assert config.autopilot.worker_models == (
        "opencode-go/deepseek-v4.1-flash",
        "opencode-go/deepseek-v4-pro",
        "opencode-go/glm-5.3",
        "opencode-go/glm-5.3-flash",
    )
    assert config.autopilot.limit_patterns == (
        "rate limit",
        "quota",
        "429",
        "insufficient",
        "usage limit",
        "model not found",
        "deprecated",
        "410",
        "402",
    )


def test_autopilot_reads_table(tmp_path):
    config = load_config(write_config(tmp_path / "config.toml"))
    assert config.autopilot.enabled is True
    assert "opencode-go/deepseek-v4.1-flash" in config.autopilot.worker_models
    assert config.autopilot.limit_patterns


@pytest.mark.parametrize("value", ['"auto"', '"manual"', '"bogus"'])
def test_retired_merge_key_in_an_older_config_is_ignored(tmp_path, value):
    text = EXAMPLE.replace("enabled = true\n", f"enabled = true\nmerge = {value}\n")
    config = load_config(write_config(tmp_path / "config.toml", text))
    assert config.autopilot.enabled is True
    assert not hasattr(config.autopilot, "merge")


def test_autopilot_reads_nondefault_full_table(tmp_path):
    text = (
        EXAMPLE.replace("enabled = true", "enabled = false")
        .replace(
            'review_models = ["opencode-go/kimi-k3.1-pro", "opencode-go/deepseek-v4-pro"]',
            'review_models = ["opencode/reviewer-x", "opencode/reviewer-y"]',
        )
        .replace("retry_after_minutes = 60", "retry_after_minutes = 120")
        .replace("review_timeout_s = 900", "review_timeout_s = 123")
        .replace("fix_timeout_s = 1800", "fix_timeout_s = 456")
        .replace('"opencode-go/deepseek-v4.1-flash",', '"opencode/custom-worker",')
        .replace('"rate limit",', '"custom pattern",')
    )
    config = load_config(write_config(tmp_path / "config.toml", text))
    assert config.autopilot.enabled is False
    assert config.autopilot.review_models == (
        "opencode/reviewer-x",
        "opencode/reviewer-y",
    )
    assert config.autopilot.retry_after_minutes == 120
    assert config.autopilot.review_timeout_s == 123
    assert config.autopilot.fix_timeout_s == 456
    assert config.autopilot.worker_models[0] == "opencode/custom-worker"
    assert "custom pattern" in config.autopilot.limit_patterns


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (EXAMPLE.replace("enabled = true", "enabled = 1"), "autopilot.enabled"),
        (
            EXAMPLE.replace(
                'review_models = ["opencode-go/kimi-k3.1-pro", "opencode-go/deepseek-v4-pro"]',
                'review_models = ["foo"]',
            ),
            "autopilot.review_models",
        ),
        (
            EXAMPLE.replace(
                'review_models = ["opencode-go/kimi-k3.1-pro", "opencode-go/deepseek-v4-pro"]',
                'review_models = ["opencode/claude-fable-x"]',
            ),
            "autopilot.review_models",
        ),
        (
            EXAMPLE.replace(
                'review_models = ["opencode-go/kimi-k3.1-pro", "opencode-go/deepseek-v4-pro"]',
                "review_models = []",
            ),
            "autopilot.review_models",
        ),
        (
            EXAMPLE.replace(
                '"opencode-go/glm-5.3-flash",\n]',
                '"opencode-go/glm-5.3-flash",\n    "opencode-go/glm-5.3-flash",\n]',
            ),
            "autopilot.worker_models",
        ),
        (
            EXAMPLE.replace("retry_after_minutes = 60", "retry_after_minutes = 0"),
            "autopilot.retry_after_minutes",
        ),
        (
            EXAMPLE.replace("retry_after_minutes = 60", "retry_after_minutes = 1441"),
            "autopilot.retry_after_minutes",
        ),
        (
            EXAMPLE.replace("retry_after_minutes = 60", 'retry_after_minutes = "60"'),
            "autopilot.retry_after_minutes",
        ),
        (EXAMPLE + "\n[autopilot.extra]\nfoo = 1\n", "unknown"),
        (EXAMPLE.replace("[autopilot]", "[autopilot]\nunknown_key = true"), "unknown autopilot"),
        (
            EXAMPLE.replace("review_timeout_s = 900", "review_timeout_s = 0"),
            "autopilot.review_timeout_s",
        ),
        (EXAMPLE.replace("fix_timeout_s = 1800", 'fix_timeout_s = "x"'), "autopilot.fix_timeout_s"),
        (
            EXAMPLE.replace(
                'review_models = ["opencode-go/kimi-k3.1-pro", "opencode-go/deepseek-v4-pro"]',
                'review_models = ["a/"]',
            ),
            "autopilot.review_models",
        ),
        (
            EXAMPLE.replace(
                'review_models = ["opencode-go/kimi-k3.1-pro", "opencode-go/deepseek-v4-pro"]',
                'review_models = ["/b"]',
            ),
            "autopilot.review_models",
        ),
        (
            EXAMPLE.replace(
                'review_models = ["opencode-go/kimi-k3.1-pro", "opencode-go/deepseek-v4-pro"]',
                'review_models = [" leading/space"]',
            ),
            "autopilot.review_models",
        ),
        (
            EXAMPLE.replace(
                'review_models = ["opencode-go/kimi-k3.1-pro", "opencode-go/deepseek-v4-pro"]',
                'review_models = ["opencode/claude-opus-5-5", "opencode/claude-opus-5-5"]',
            ),
            "autopilot.review_models",
        ),
    ],
)
def test_autopilot_rejects_invalid_settings(tmp_path, text, message):
    with pytest.raises(ConfigError, match=message):
        load_config(write_config(tmp_path / "config.toml", text))


@pytest.mark.parametrize(
    "name, valid",
    [
        ("opencode-go/kimi-k3.1-pro", True),
        ("anthropic/claude-sonnet-4-5", True),
        ("openrouter/anthropic/claude-sonnet-4.5", True),
        ("a/b/c", True),
        ("a/", False),
        ("/b", False),
        ("noslash", False),
        ("", False),
        (" leading/space", False),
        ("trailing/space ", False),
        ("ollama/llama3:8b", True),
    ],
)
def test_a_model_id_is_a_provider_and_a_non_empty_rest(name, valid):
    assert is_model_id(name) is valid


@pytest.mark.parametrize(
    "name, valid",
    [
        ("sarvam-code:sarvam-105b", True),
        ("sarvam-code:org/model:latest", True),
        ("opencode:opencode-go/glm-5.3", True),
        ("sarvam-code:", False),
        ("sarvam-code:two words", False),
        ("sarvam-code: sarvam-105b", False),
        (":sarvam-105b", False),
        ("codex:gpt-5-codex", False),
        ("codex:openai/gpt-5-codex", False),
    ],
)
def test_a_prefixed_model_needs_a_registered_engine_and_a_name_without_spaces(
    monkeypatch, name, valid
):
    monkeypatch.setitem(engines.REGISTRY, "sarvam-code", OpenCodeEngine)
    assert is_model_id(name) is valid


def test_claude_fable_stays_refused_behind_an_engine():
    with pytest.raises(ConfigError):
        validate_models("review_models", ["opencode:opencode-go/claude-fable-x"])


def test_autopilot_accepts_multi_slash_model_ids(tmp_path):
    text = EXAMPLE.replace(
        'review_models = ["opencode-go/kimi-k3.1-pro", "opencode-go/deepseek-v4-pro"]',
        'review_models = ["openrouter/anthropic/claude-sonnet-4.5"]',
    )
    config = load_config(write_config(tmp_path / "config.toml", text))
    assert config.autopilot.review_models == ("openrouter/anthropic/claude-sonnet-4.5",)


def test_autopilot_rejects_empty_limit_patterns(tmp_path):
    import re

    text = re.sub(
        r"limit_patterns = \[\n.*?\n\]", "limit_patterns = []", EXAMPLE, count=1, flags=re.S
    )
    with pytest.raises(ConfigError, match="autopilot.limit_patterns"):
        load_config(write_config(tmp_path / "config.toml", text))


def test_autopilot_rejects_empty_worker_models(tmp_path):
    import re

    text = re.sub(
        r"worker_models = \[\n.*?\n\]", "worker_models = []", EXAMPLE, count=1, flags=re.S
    )
    with pytest.raises(ConfigError, match="autopilot.worker_models"):
        load_config(write_config(tmp_path / "config.toml", text))


def test_config_path_is_the_data_directory_file(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    from gitkeeper.relay.config import config_path

    assert config_path(windows=True) == tmp_path / "local" / "GitKeeper" / "config.toml"


@pytest.mark.parametrize(
    ("text", "pr"),
    [
        ("SumukhaK/GitKeeper", None),
        ("https://github.com/SumukhaK/GitKeeper.git/tree/main", None),
        ("https://github.com/SumukhaK/GitKeeper/pull/123/files?diff=split", 123),
        ("https://github.com/SumukhaK/GitKeeper", None),
        ("https://www.github.com/SumukhaK/GitKeeper", None),
        ("https://www.github.com/SumukhaK/GitKeeper/pull/5", 5),
        ("https://GitHub.com/SumukhaK/GitKeeper/pull/5", 5),
        ("github.com/SumukhaK/GitKeeper", None),
        ("github.com/SumukhaK/GitKeeper/pull/5", 5),
        ("github.com/SumukhaK/GitKeeper/pull/7", 7),
        ("www.github.com/SumukhaK/GitKeeper", None),
        ("www.github.com/SumukhaK/GitKeeper/pull/5", 5),
        ("GitHub.com/SumukhaK/GitKeeper", None),
        ("GitHub.com/SumukhaK/GitKeeper/pull/5", 5),
        ("www.GitHub.com/SumukhaK/GitKeeper/pull/5", 5),
    ],
)
def test_parse_repository_input_normalizes(text, pr):
    parsed = parse_repository_input(text)
    assert (parsed.repository, parsed.pr_number) == ("SumukhaK/GitKeeper", pr)


@pytest.mark.parametrize(
    "text",
    [
        "github.com/SumukhaK/GitKeeper",
        "www.github.com/SumukhaK/GitKeeper",
        "github.com/SumukhaK/GitKeeper/pull/5",
        "www.github.com/SumukhaK/GitKeeper/pull/5",
        "GitHub.com/SumukhaK/GitKeeper",
        "GitHub.com/SumukhaK/GitKeeper/pull/5",
    ],
)
def test_scheme_less_address_matches_its_https_equivalent(text):
    assert parse_repository_input(text) == parse_repository_input(f"https://{text}")


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("github.community/repo", "config.invalidRepository"),
        ("github.community/repo/pull/5", "config.enterOwnerRepo"),
        ("www.github.community/repo", "config.invalidRepository"),
        ("GITHUB.COMMUNITY/repo", "config.invalidRepository"),
        ("github.computer/SumukhaK/GitKeeper", "config.enterOwnerRepo"),
    ],
)
def test_lookalike_hosts_keep_owner_repo_handling(text, key):
    with pytest.raises(ConfigError) as caught:
        parse_repository_input(text)
    assert caught.value.key == key


@pytest.mark.parametrize("text", ["github.com", "github.com?tab=repositories", "github.com#readme"])
def test_scheme_less_host_boundaries_match_https(text):
    with pytest.raises(ConfigError) as caught:
        parse_repository_input(text)
    with pytest.raises(ConfigError) as https:
        parse_repository_input(f"https://{text}")
    assert caught.value.key == https.value.key == "config.urlNeedsRepository"


@pytest.mark.parametrize(
    "text",
    ["", "SumukhaK", "https://gitlab.com/o/r", "https://github.com/o/r/issues/1", "bad_owner/repo"],
)
def test_parse_repository_input_rejects(text):
    with pytest.raises(ConfigError):
        parse_repository_input(text)


def test_save_repositories_preserves_comments_and_validates(tmp_path):
    path = write_config(
        tmp_path / "config.toml",
        EXAMPLE.replace('owner = "SumukhaK"', 'owner = "SumukhaK"  # me')
        .replace(
            '"SumukhaK/Setu-mobile" = ["build", "test"]',
            '# inside checks\n"SumukhaK/Setu-mobile" = ["build", "test"]  # keep-checks',
        )
        .replace("\n[autopilot]", "\n# between-tables\n[autopilot]"),
    )
    save_repositories(
        path,
        ["SumukhaK/GitKeeper", "other/repo"],
        {"SumukhaK/GitKeeper": ("unit-tests",), "other/repo": ("build", "test")},
    )
    text = path.read_text(encoding="utf-8")
    for comment in ("# me", "# inside checks", "# keep-checks", "# between-tables"):
        assert comment in text, comment
    assert load_config(path).required_checks["other/repo"] == ("build", "test")
    with pytest.raises(ConfigError, match="required_checks"):
        save_repositories(path, ["SumukhaK/GitKeeper"], {})


def _checks_problem(call):
    with pytest.raises(ConfigError, match="required_checks") as caught:
        call()
    return caught.value.key, caught.value.values, str(caught.value)


def test_a_config_error_names_the_repository_whose_checks_do_not_match(tmp_path):
    line = f'"{REPO}" = ["build", "test"]\n'
    unwatched = write_config(tmp_path / "a.toml", EXAMPLE.replace(line, line + '"o/old" = []\n'))
    missing = write_config(tmp_path / "b.toml", EXAMPLE.replace(line, ""))
    for call in (
        lambda: load_config(unwatched),
        lambda: save_repositories(unwatched, [REPO], {REPO: (), "o/old": ()}),
        lambda: create_config(tmp_path / "c.toml", OWNER, [REPO], {REPO: (), "o/old": ()}),
    ):
        key, values, message = _checks_problem(call)
        assert (key, values) == ("config.checksUnwatched", {"repository": "o/old"})
        assert "o/old" in message and "not watched" in message
    for call in (
        lambda: load_config(missing),
        lambda: save_repositories(missing, [REPO], {}),
        lambda: create_config(tmp_path / "c.toml", OWNER, [REPO], {}),
    ):
        key, values, message = _checks_problem(call)
        assert (key, values) == ("config.checksMissing", {"repository": REPO})
        assert REPO in message and "checks are missing" in message


def test_an_empty_check_name_keeps_its_own_message(tmp_path):
    path = write_config(tmp_path / "config.toml", EXAMPLE.replace('"build", "test"', '""'))
    key, _, message = _checks_problem(lambda: load_config(path))
    assert key == "config.checksPerRepository"
    assert message == "required_checks must contain non-empty names for every repository."


def test_create_config_writes_a_valid_config_with_autopilot_off(tmp_path):
    path = tmp_path / "GitKeeper" / "config.toml"
    create_config(
        path, "SumukhaK", ["SumukhaK/GitKeeper"], {"SumukhaK/GitKeeper": ("build", "test")}
    )
    config = load_config(path)
    assert config.owner == "SumukhaK"
    assert config.repositories == ("SumukhaK/GitKeeper",)
    assert config.required_checks == {"SumukhaK/GitKeeper": ("build", "test")}
    assert config.autopilot.enabled is False
    assert "merge" not in path.read_text(encoding="utf-8")


def test_create_config_rejects_invalid_values_without_leaving_a_file(tmp_path):
    path = tmp_path / "config.toml"
    with pytest.raises(ConfigError):
        create_config(path, "bad_owner", ["a/b"], {"a/b": ("build",)})
    assert not path.exists()


def test_validate_models_returns_the_models_as_a_tuple_in_order():
    assert validate_models("autopilot.review_models", ["a/b", "c/d"]) == ("a/b", "c/d")


@pytest.mark.parametrize(
    "models",
    [
        [],
        ["a/b", "a/b"],
        ["a/"],
        ["/b"],
        [" a/b"],
        ["opencode-go/claude-fable-x"],
        "a/b",
    ],
)
def test_validate_models_rejects_lists_that_break_the_rules(models):
    with pytest.raises(ConfigError, match="non-empty unique provider/model strings"):
        validate_models("autopilot.review_models", models)


def test_review_status_is_off_unless_a_repository_opts_in(tmp_path):
    assert load_config(write_config(tmp_path / "config.toml")).review_status == frozenset()


def test_review_status_lists_the_opted_in_repositories(tmp_path):
    opt_in = f'review_status = ["{REPO}"]\n\n[required_checks]'
    text = EXAMPLE.replace("\n[required_checks]", opt_in)
    assert load_config(write_config(tmp_path / "config.toml", text)).review_status == {REPO}


@pytest.mark.parametrize("value", ['["other/repo"]', f'"{REPO}"', f'["{REPO}", "{REPO}"]'])
def test_review_status_must_name_configured_repositories(tmp_path, value):
    text = EXAMPLE.replace("\n[required_checks]", f"review_status = {value}\n\n[required_checks]")
    with pytest.raises(ConfigError, match="review_status"):
        load_config(write_config(tmp_path / "config.toml", text))


def test_saving_repositories_drops_removed_ones_from_review_status(tmp_path):
    text = EXAMPLE.replace(
        "\n[required_checks]", f'review_status = ["{REPO}", "other/repo"]\n\n[required_checks]'
    ).replace('repositories = ["SumukhaK/Setu-mobile"]', f'repositories = ["{REPO}", "other/repo"]')
    text = text.replace(
        '"SumukhaK/Setu-mobile" = ["build", "test"]',
        '"SumukhaK/Setu-mobile" = ["build", "test"]\n"other/repo" = []',
    )
    path = write_config(tmp_path / "config.toml", text)
    save_repositories(path, ["other/repo"], {"other/repo": ()})
    assert load_config(path).review_status == {"other/repo"}
