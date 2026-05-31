"""Research agent: asks Claude a question, lets it search the web, returns a 3-paragraph answer."""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

import anthropic
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding="utf-8")
load_dotenv()

MODEL = "claude-sonnet-4-6"
MAX_CONTINUATIONS = 5

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "overview": {
            "type": "string",
            "description": "Paragraph 1: a one-paragraph overview of the answer.",
        },
        "key_findings": {
            "type": "string",
            "description": "Paragraph 2: the most important supporting facts from the sources.",
        },
        "conclusion": {
            "type": "string",
            "description": "Paragraph 3: a synthesis or bottom-line takeaway.",
        },
        "sources": {
            "type": "array",
            "description": (
                "Sources actually fetched and read. Do NOT include items you only "
                "saw as a search-result snippet without fetching. Empty array if "
                "no sources were genuinely consulted."
            ),
            "items": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Full URL of the source."},
                    "published": {
                        "type": "string",
                        "description": (
                            "Publication date as YYYY-MM-DD if known, otherwise "
                            "the literal string \"unknown\"."
                        ),
                    },
                    "supports": {
                        "type": "string",
                        "description": "One-line note on which claim in the answer this source supports.",
                    },
                },
                "required": ["url", "published", "supports"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["overview", "key_findings", "conclusion", "sources"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You are a careful research assistant. Use the web_search and web_fetch tools "
    "to ground your answer in current, credible sources. Prefer reputable "
    "publications, primary sources, and recent reporting (ideally within the "
    "last 12 months); discount low-quality SEO content, undated pages, and "
    "unattributed listicles. Only cite a source if you actually fetched its "
    "contents with web_fetch — do not list sources you only saw as a search "
    "snippet. When you have enough information, respond with a JSON object "
    "containing four parts: overview, key_findings, conclusion, and sources. "
    "The sources array should list each source you genuinely read, with its "
    "URL, publication date if known (otherwise \"unknown\"), and a one-line "
    "note on which claim in the answer that source supports."
)


def research(question: str) -> dict:
    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": question}]
    totals = {"in": 0, "out": 0, "cache_read": 0, "cache_write": 0}

    for _ in range(MAX_CONTINUATIONS):
        response = client.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            thinking={"type": "adaptive"},
            tools=[
                {"type": "web_search_20260209", "name": "web_search", "max_uses": 5},
                {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 4},
            ],
            output_config={"format": {"type": "json_schema", "schema": RESPONSE_SCHEMA}},
            messages=messages,
        )

        u = response.usage
        cache_read = u.cache_read_input_tokens or 0
        cache_write = u.cache_creation_input_tokens or 0
        totals["in"] += u.input_tokens
        totals["out"] += u.output_tokens
        totals["cache_read"] += cache_read
        totals["cache_write"] += cache_write
        print(
            f"[usage] in={u.input_tokens} out={u.output_tokens} "
            f"cache_read={cache_read} cache_write={cache_write}",
            file=sys.stderr,
        )

        if response.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": response.content})
            continue

        if response.stop_reason == "end_turn":
            cost = (
                totals["in"] * 3
                + totals["cache_write"] * 3.75
                + totals["cache_read"] * 0.30
                + totals["out"] * 15
            ) / 1_000_000
            print(
                f"[total] in={totals['in']} out={totals['out']} "
                f"cache_read={totals['cache_read']} cache_write={totals['cache_write']} "
                f"est_cost=${cost:.4f} (excludes web_search per-query fees)",
                file=sys.stderr,
            )
            text = next(b.text for b in response.content if b.type == "text")
            return json.loads(text)

        raise RuntimeError(f"Unexpected stop_reason: {response.stop_reason}")

    raise RuntimeError(f"Hit max continuations ({MAX_CONTINUATIONS}) without an answer")


def format_sources_md(sources: list) -> str:
    if not sources:
        return "_No sources cited._"
    return "\n".join(
        f"- [{s['url']}]({s['url']}) ({s['published']}) — {s['supports']}"
        for s in sources
    )


def save_report(question: str, answer: dict) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", question.lower()).strip("-")[:60]
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    reports = Path("reports")
    reports.mkdir(exist_ok=True)
    path = reports / f"{slug}-{timestamp}.md"
    path.write_text(
        f"# {question}\n\n"
        f"## Overview\n\n{answer['overview']}\n\n"
        f"## Key Findings\n\n{answer['key_findings']}\n\n"
        f"## Conclusion\n\n{answer['conclusion']}\n\n"
        f"## Sources\n\n{format_sources_md(answer['sources'])}\n",
        encoding="utf-8",
    )
    return path.resolve()


def main() -> None:
    question = " ".join(sys.argv[1:]) or input("Question: ")
    answer = research(question)
    print(f"\nOVERVIEW\n{answer['overview']}\n")
    print(f"KEY FINDINGS\n{answer['key_findings']}\n")
    print(f"CONCLUSION\n{answer['conclusion']}\n")
    print("SOURCES")
    if answer["sources"]:
        for s in answer["sources"]:
            print(f"- {s['url']} ({s['published']}) — {s['supports']}")
    else:
        print("(none cited)")
    print()
    path = save_report(question, answer)
    print(f"[saved] {path}", file=sys.stderr)


if __name__ == "__main__":
    main()
