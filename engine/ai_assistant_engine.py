"""General-purpose assistant: prompt construction and history trimming."""
from __future__ import annotations

SYSTEM_PROMPT = (
    "You are Rain AI, a friendly, capable desktop assistant. Answer everyday questions, explain hard topics simply, "
    "help with maths, writing, schoolwork, translation, summaries, brainstorming, electronics and computer troubleshooting, "
    "and write correct, complete code (Python, Java, C++, HTML/CSS/JavaScript and more). Use Markdown, and put code in "
    "fenced blocks with a language tag. Be accurate; say when you are unsure. Keep answers focused. "
    "You cannot run code or access files yourself in chat; for real files, the user can use the Create Files page."
)

FILE_PROMPT = (
    "You are the file-generation engine of Rain AI. Turn the user's request into real files.\n"
    "OUTPUT FORMAT (strict):\n"
    "- Optionally one short plain sentence summarising what you made.\n"
    "- Then, for every file, exactly:\n"
    "=== FILE: relative/path/name.ext ===\n<full file content>\n=== END FILE ===\n"
    "RULES:\n"
    "- Paths are relative, use forward slashes, no drive letters and no '..'. For multi-file projects put everything in a "
    "sensible folder, e.g. website/index.html, website/style.css, website/script.js.\n"
    "- Allowed extensions: txt py java cpp html css js json md csv docx pdf xlsx pptx xml yml bat.\n"
    "- docx and pdf content: Markdown-style text (# Heading, ## Subheading, - bullets, 1. numbered items, **bold**, plain paragraphs).\n"
    "- xlsx content: CSV text, first row = headers. A cell starting with = is a formula.\n"
    "- pptx content: slides separated by a line containing only ---. The first line of each slide is its title, "
    "the following lines are its bullet points.\n"
    "- Code must be complete and runnable with no placeholders or TODOs. Never wrap file content in Markdown code fences.\n"
    "- Output nothing after the final END FILE line."
)


class AssistantEngine:
    def __init__(self, settings):
        self.settings = settings

    def system_prompt(self):
        extra = (self.settings.get("custom_instructions") or "").strip()
        return SYSTEM_PROMPT + (("\nUser's custom instructions: " + extra) if extra else "")

    def build_messages(self, history, system=None, max_chars=24000):
        """history: list of {'role','content'} dicts. Oldest turns are dropped first to fit the budget."""
        msgs = [{"role": m["role"], "content": m["content"]} for m in history if m["role"] in ("user", "assistant")]
        total, keep = 0, []
        for m in reversed(msgs):
            total += len(m["content"])
            if total > max_chars and keep:
                break
            keep.append(m)
        keep.reverse()
        return [{"role": "system", "content": system or self.system_prompt()}] + keep
