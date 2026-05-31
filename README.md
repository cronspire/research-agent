# Research Agent

A small Python script that uses Claude to answer research questions with web search grounding, returning a structured three-paragraph answer and saving a markdown report.

## What it does

`research_agent.py` takes a question, calls Claude Sonnet 4.6 with the `web_search` and `web_fetch` tools, lets it iterate (resuming automatically on `pause_turn`), and returns a JSON-validated answer with three paragraphs:

1. **Overview** — a one-paragraph summary of the answer
2. **Key findings** — the most important supporting facts from the sources
3. **Conclusion** — a synthesis / bottom-line takeaway
4. **Sources** — each source the agent actually fetched and read, with URL, publication date (if known, otherwise `"unknown"`), and a one-line note on which claim it supports

The structured shape is enforced server-side via `output_config.format` with a JSON schema, so the response is always valid JSON matching that shape. The system prompt instructs the model to prefer recent, credible sources and to only cite sources it genuinely fetched (not snippet-only matches). The agent uses Claude's adaptive thinking for reasoning depth.

## Setup

Requires Python 3.10+.

1. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   ```

2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. Create a `.env` file in the project root with your Anthropic API key:

   ```
   ANTHROPIC_API_KEY=sk-ant-...
   ```

## Running it

Pass the question as a CLI argument (quoted):

```powershell
python research_agent.py "How is AI changing digital marketing agencies in 2026?"
```

Or run without args to be prompted:

```powershell
python research_agent.py
Question: How is AI changing digital marketing agencies in 2026?
```

## Output

- **stdout** — the three paragraphs under `OVERVIEW`, `KEY FINDINGS`, and `CONCLUSION` headings, followed by a `SOURCES` list (one bullet per source: URL, date, one-line support note). UTF-8.
- **`reports/<slug>-<YYYYMMDD-HHMMSS>.md`** — a markdown report with the question as the title and four sections: Overview, Key Findings, Conclusion, and Sources (rendered as a bulleted list of `[url](url) (date) — supports` items). The script prints its absolute path to stderr.
- **stderr** — per-call token usage and an estimated dollar cost for the run.

Example stderr lines:

```
[usage] in=22375 out=1263 cache_read=0 cache_write=0
[total] in=22375 out=1263 cache_read=0 cache_write=0 est_cost=$0.0861 (excludes web_search per-query fees)
[saved] C:\Users\raykh\agentic-ai\reports\how-is-ai-changing-...-20260531-201428.md
```

Pipe `stdout` to a file (`> answer.txt`) and the usage/save lines stay on your terminal.

## Rough cost per run

Cost depends heavily on the citation rule. With the strict "only cite sources you actually fetched" rule in the current system prompt, the model fetches more pages to verify what it cites, which is the dominant cost driver. Observed in testing on a single question:

| Run | Input tokens | Output tokens | Cost     | Notes                                            |
|-----|--------------|---------------|----------|--------------------------------------------------|
| 1   | 40,258       | 1,250         | $0.1395  | Earlier version — no `Sources` section          |
| 2   | 22,375       | 1,263         | $0.0861  | Earlier version — no `Sources` section          |
| 3   | 212,357      | 3,474         | $0.6892  | Current version — strict citation rule, 3 sources cited |

Rough planning numbers:

- **Without the citation rule:** ~$0.08–$0.20 per run.
- **With the strict citation rule (current default):** ~$0.40–$0.80 per run.

Web search per-query fees are billed separately and not included in the printed estimate (typically a few cents more per run).

Cost controls already in the script:

- `web_search` is capped at 5 queries per run via `max_uses: 5`.
- `web_fetch` is capped at 4 pages per run via `max_uses: 4`.
- `MAX_CONTINUATIONS = 5` limits how many times the loop resumes after a `pause_turn`.
- `max_tokens=16000` caps the per-call output ceiling.

To go cheaper, switch `MODEL` to `claude-haiku-4-5` (~3× cheaper input and output, at lower quality), tighten the `web_fetch` cap, or loosen the citation rule in `SYSTEM_PROMPT` to allow snippet-level citations. To go higher-quality, switch `MODEL` to `claude-opus-4-7` (~1.7× more expensive).

## Customization

- **Different paragraph structure** — edit `RESPONSE_SCHEMA` to add or rename sections.
- **Different research style or citation rule** — edit `SYSTEM_PROMPT`. The current prompt requires that only fetched sources be cited; drop that line to allow snippet-level citations (cheaper, lower veracity).
- **No saved file** — remove the `save_report(...)` call in `main()`.
- **Adjust the search/fetch budget** — `max_uses` is set to 5 on `web_search` and 4 on `web_fetch`; tighten or loosen these to trade cost against thoroughness.
