from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class LLMProfile:
    profile_id: str
    name: str
    model: str
    base_url: str
    api_key: str
    temperature: float = 0.0
    provider: str = "openai"  # openai, google, etc.


@dataclass
class BrowserProfile:
    profile_id: str
    name: str
    profile_dir: str
    headless: bool = False


@dataclass
class SessionData:
    session_id: str
    title: str
    llm_profile_id: str
    browser_profile_id: str
    chat_logs: list[str] = field(default_factory=list)
    agent_logs: list[str] = field(default_factory=list)


@dataclass
class AppConfig:
    llm_profiles: list[LLMProfile] = field(default_factory=list)
    browser_profiles: list[BrowserProfile] = field(default_factory=list)
    max_steps: int = 80
    max_actions_per_step: int = 3
    max_failures: int = 8
    default_markdown_output_dir: str = "outputs"
    theme: str = "light"

    def to_json(self) -> dict[str, Any]:
        return {
            "llm_profiles": [asdict(profile) for profile in self.llm_profiles],
            "browser_profiles": [asdict(profile) for profile in self.browser_profiles],
            "max_steps": self.max_steps,
            "max_actions_per_step": self.max_actions_per_step,
            "max_failures": self.max_failures,
            "default_markdown_output_dir": self.default_markdown_output_dir,
            "theme": self.theme,
        }

    @staticmethod
    def default() -> "AppConfig":
        return AppConfig(
            llm_profiles=[
                LLMProfile(
                    profile_id="default-llm",
                    name="默认模型",
                    model="qwen3.5-plus",
                    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
                    api_key="",
                    temperature=0.0,
                    provider="openai",
                )
            ],
            browser_profiles=[
                BrowserProfile(
                    profile_id="browser-1",
                    name="默认浏览器",
                    profile_dir=".browser_profile",
                    headless=False,
                )
            ],
            theme="light",
        )

    def ensure_valid(self) -> "AppConfig":
        if not self.llm_profiles:
            self.llm_profiles = AppConfig.default().llm_profiles
        if not self.browser_profiles:
            self.browser_profiles = AppConfig.default().browser_profiles
        self.max_steps = max(1, min(self.max_steps, 2000))
        self.max_actions_per_step = max(1, min(self.max_actions_per_step, 20))
        self.max_failures = max(1, min(self.max_failures, 100))
        self.default_markdown_output_dir = self.default_markdown_output_dir or "outputs"
        return self

    def get_llm_profile(self, profile_id: str) -> LLMProfile:
        for profile in self.llm_profiles:
            if profile.profile_id == profile_id:
                return profile
        return self.llm_profiles[0]

    def get_browser_profile(self, profile_id: str) -> BrowserProfile:
        for profile in self.browser_profiles:
            if profile.profile_id == profile_id:
                return profile
        return self.browser_profiles[0]

    def next_llm_profile_id(self) -> str:
        return _next_id("llm", [profile.profile_id for profile in self.llm_profiles])

    def next_browser_profile_id(self) -> str:
        return _next_id("browser", [profile.profile_id for profile in self.browser_profiles])


def _next_id(prefix: str, existing_ids: list[str]) -> str:
    used = {item.strip() for item in existing_ids if item}
    index = 1
    while True:
        candidate = f"{prefix}-{index}"
        if candidate not in used:
            return candidate
        index += 1


def app_config_from_raw(raw: dict[str, Any]) -> AppConfig:
    """Load config with backward compatibility for legacy single-profile schema."""
    if not raw:
        return AppConfig.default().ensure_valid()

    if "llm_profiles" in raw or "browser_profiles" in raw:
        llm_profiles = []
        for item in raw.get("llm_profiles", []):
            if isinstance(item, dict):
                # Ensure provider exists for migration
                if "provider" not in item:
                    item["provider"] = "openai"
                llm_profiles.append(LLMProfile(**item))
                
        browser_profiles = [
            BrowserProfile(**item)
            for item in raw.get("browser_profiles", [])
            if isinstance(item, dict)
        ]
        config = AppConfig(
            llm_profiles=llm_profiles,
            browser_profiles=browser_profiles,
            max_steps=int(raw.get("max_steps", 80)),
            max_actions_per_step=int(raw.get("max_actions_per_step", 3)),
            max_failures=int(raw.get("max_failures", 8)),
            default_markdown_output_dir=str(raw.get("default_markdown_output_dir", "outputs")),
            theme=str(raw.get("theme", "light")),
        )
        return config.ensure_valid()

    # Legacy schema migration
    legacy_model = str(raw.get("model", "qwen3.5-plus"))
    legacy_base_url = str(raw.get("base_url", "https://dashscope.aliyuncs.com/compatible-mode/v1"))
    legacy_api_key = str(raw.get("api_key", ""))
    legacy_temperature = float(raw.get("temperature", 0.0))
    legacy_profile_dir = str(raw.get("profile_dir", ".browser_profile"))
    legacy_headless = bool(raw.get("headless", False))

    migrated = AppConfig(
        llm_profiles=[
            LLMProfile(
                profile_id="llm-1",
                name="迁移模型",
                model=legacy_model,
                base_url=legacy_base_url,
                api_key=legacy_api_key,
                temperature=legacy_temperature,
                provider="openai",
            )
        ],
        browser_profiles=[
            BrowserProfile(
                profile_id="browser-1",
                name="迁移浏览器",
                profile_dir=legacy_profile_dir,
                headless=legacy_headless,
            )
        ],
        max_steps=int(raw.get("max_steps", 80)),
        max_actions_per_step=int(raw.get("max_actions_per_step", 3)),
        max_failures=int(raw.get("max_failures", 8)),
        default_markdown_output_dir="outputs",
        theme="light",
    )
    return migrated.ensure_valid()


def ensure_output_dir(path_text: str) -> Path:
    output_dir = Path(path_text).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir
