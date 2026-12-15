import json

from generate_config import build_config, main


def test_default_routes_both_aliases_to_ollama():
    config = build_config({})
    names = {model["model_name"]: model for model in config["model_list"]}
    assert set(names) == {"cheap", "strong"}
    assert names["cheap"]["litellm_params"]["model"].startswith("ollama/")
    assert names["cheap"]["litellm_params"]["api_base"] == "http://ollama:11434"
    assert names["cheap"]["rpm"] > names["strong"]["rpm"]
    assert config["litellm_settings"]["cache"] is True
    assert config["litellm_settings"]["cache_params"]["type"] == "redis"
    assert "mode" not in config["litellm_settings"]["cache_params"]


def test_openai_targets_do_not_pin_the_ollama_base():
    config = build_config(
        {
            "CHEAP_MODEL_TARGET": "gpt-4o-mini",
            "STRONG_MODEL_TARGET": "gpt-4o",
            "OPENAI_API_KEY": "sk-test",
        }
    )
    params = {model["model_name"]: model["litellm_params"] for model in config["model_list"]}
    assert params["cheap"] == {"model": "gpt-4o-mini"}
    assert params["strong"] == {"model": "gpt-4o"}


def test_semantic_cache_and_langfuse_and_spend_db():
    config = build_config(
        {
            "LITELLM_CACHE_MODE": "semantic",
            "LANGFUSE_PUBLIC_KEY": "pk",
            "LANGFUSE_SECRET_KEY": "sk",
            "LITELLM_DATABASE_URL": "postgresql://postgres:postgres@postgres:5432/finsight",
            "LITELLM_MAX_BUDGET": "25",
            "LITELLM_MASTER_KEY": "sk-custom",
        }
    )
    cache = config["litellm_settings"]["cache_params"]
    assert cache["mode"] == "semantic"
    assert "redis_semantic_cache_embedding_model" in cache
    assert config["litellm_settings"]["success_callback"] == ["langfuse"]
    assert config["general_settings"]["database_url"].startswith("postgresql://")
    assert config["general_settings"]["max_budget"] == 25
    assert config["general_settings"]["master_key"] == "sk-custom"


def test_main_writes_json(tmp_path):
    target = tmp_path / "litellm.json"
    main([str(target)])
    loaded = json.loads(target.read_text())
    assert loaded["model_list"][0]["litellm_params"]["api_base"].startswith("http")


def test_anthropic_target_is_passed_through():
    config = build_config({"STRONG_MODEL_TARGET": "anthropic/claude-sonnet-4-5"})
    strong = next(model for model in config["model_list"] if model["model_name"] == "strong")
    assert strong["litellm_params"]["model"] == "anthropic/claude-sonnet-4-5"
    assert "api_base" not in strong["litellm_params"]
