import re


NAV_PATTERNS = [
    r"首页\s*[>/]\s*",
    r"上一页",
    r"下一页",
    r"返回顶部",
]

BUTTON_PATTERNS = [
    r"\b(点击|提交|取消|下载|展开|收起|复制代码|立即体验)\b",
]


def _normalize_punctuation(value: str) -> str:
    mapping = {
        ",": "，",
        ";": "；",
        ":": "：",
    }
    for src, dst in mapping.items():
        value = value.replace(src, dst)
    return value


def _normalize_error_text(value: str) -> str:
    # Normalize common error writing styles to "报错: <message>"
    value = re.sub(r"(error|Error|ERROR)\s*[:：]", "报错：", value)
    value = re.sub(r"(异常|报错信息)\s*[:：]", "报错：", value)
    return value


def _normalize_code_blocks(value: str) -> str:
    # Keep fenced code blocks consistent for downstream extraction.
    value = re.sub(r"```[ \t]*\n", "```\n", value)
    value = re.sub(r"\n{2,}```", "\n```", value)
    return value


def clean_text(text: str) -> str:
    """Normalize noisy educational text for KG extraction."""
    value = text or ""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    for pattern in NAV_PATTERNS:
        value = re.sub(pattern, "", value)
    for pattern in BUTTON_PATTERNS:
        value = re.sub(pattern, "", value)
    value = re.sub(r"[◆◇■□▲△★☆※→←↗↘]+", " ", value)
    value = re.sub(r"[\t\f\v]+", " ", value)
    value = _normalize_punctuation(value)
    value = _normalize_error_text(value)
    value = _normalize_code_blocks(value)
    # Remove repeated adjacent headings, e.g. "数组 数组"
    value = re.sub(r"(?m)^([^\n]{2,40})\n\1$", r"\1", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    value = re.sub(r" {2,}", " ", value)
    return value.strip()
