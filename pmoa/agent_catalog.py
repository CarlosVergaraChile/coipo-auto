"""Single source of truth for COIPO/JARVIS agent and executor names."""

COORDINATION_AGENTS = (
    "JARVIS", "Dot", "ChatGPT", "Codex", "Gemini CLI", "Gemini", "Claude",
    "Harvest", "DeepSeek", "Grok", "Manus", "Perplexity Computer CLI", "Ollama", "OpenHands", "Playwright", "GitHub Actions",
)
AGENT_NAMES = {name.lower().replace(" ", "-"): name for name in COORDINATION_AGENTS}

LOCAL_EXECUTORS_BASE = ("auto", "system_info", "repo_readonly", "mission_ops")
LOCAL_EXECUTORS_OPTIONAL = ("ollama", "codex", "gemini", "claude", "perplexity_cli")
LOCAL_EXECUTORS = LOCAL_EXECUTORS_BASE + LOCAL_EXECUTORS_OPTIONAL

MCP_DISPATCH_AGENTS = ("auto", "system_info", "ollama", "codex", "gemini", "claude", "repo_readonly", "mission_ops", "perplexity_cli")
TELEGRAM_AGENTS = ("auto", "system_info", "ollama", "codex", "gemini", "claude", "repo_readonly")

BACKEND_PROVIDERS = ("gemini", "claude", "openai", "deepseek", "perplexity")

PAPERCLIP_AGENTS = ("github-actions", "gemini", "codex", "playwright")


CAPATAZ_REGISTERABLE_AGENTS = (
    "antigravity", "gemini", "claude", "codex", "ollama_local",
    "deepseek", "meta_ai", "work", "perplexity",
)
AUTO_EXECUTOR_PREFERENCE = ("ollama", "claude", "codex", "gemini")
AGY_AGENTS = ("gemini", "claude")
