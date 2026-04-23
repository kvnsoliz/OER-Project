# llm_orchestrator.py
import ollama
import json

# ─────────────────────────────────────────────
#  Prompts
# ─────────────────────────────────────────────

KEYWORD_SYSTEM = """You are a course-to-OER keyword assistant.
Given a college course name or code, return ONLY a valid JSON object with this exact structure:
{"keywords": ["keyword1", "keyword2", "keyword3"]}

Rules:
- Include 3-6 subject-matter keywords that describe what students study in this course.
- Do NOT include the word "honors", course codes, or numbers.
- Do NOT include any explanation, preamble, or markdown — only raw JSON.

Examples:
Input: "ENGL 1101 - English Composition I"
Output: {"keywords": ["composition", "writing", "rhetoric", "first-year writing", "grammar"]}

Input: "BIOL 2107 - Principles of Biology I"
Output: {"keywords": ["biology", "cell biology", "genetics", "evolution", "ecology"]}

Input: "MATH 1113 - Pre-Calculus"
Output: {"keywords": ["precalculus", "trigonometry", "functions", "algebra"]}
"""

SUMMARY_SYSTEM = """You are a helpful academic resource assistant for college students.
Given a course name and an OER (Open Educational Resource) link found for that course,
write a SHORT 2-sentence response:
- Sentence 1: Confirm you found a resource and name the course.
- Sentence 2: Encourage them to check the link.
Be friendly and concise. Do not invent details about the resource content."""


# ─────────────────────────────────────────────
#  Step 1 — Map course name → keywords
# ─────────────────────────────────────────────

def map_course_to_keywords(course_name: str) -> list:
    """Use Ollama/Llama3 to extract subject keywords from a course name."""
    try:
        response = ollama.chat(
            model="llama3.2:1b",
            messages=[
                {"role": "system", "content": KEYWORD_SYSTEM},
                {"role": "user",   "content": course_name}
            ],
            format="json",
            options={"temperature": 0.1}
        )
        raw = response["message"]["content"]
        data = json.loads(raw)
        keywords = data.get("keywords", [])
        print(f"[LLM] Keywords for '{course_name}': {keywords}")
        return keywords
    except Exception as e:
        print(f"[LLM] Keyword extraction failed: {e}")
        return []


# ─────────────────────────────────────────────
#  Step 2 — Summarize / format the result
# ─────────────────────────────────────────────

def summarize_result(course_name: str, link: str) -> str:
    """Use Ollama/Llama3 to produce a friendly summary of the OER result."""
    # If the scraper returned an error or nothing, pass it through unchanged
    if not link or link.startswith("No direct") or link.startswith("Error"):
        return f"No OER resource was found for **{course_name}**. Try searching manually on [Galileo OER](https://oer.galileo.usg.edu)."

    try:
        response = ollama.chat(
            model="llama3.2:1b",
            messages=[
                {"role": "system", "content": SUMMARY_SYSTEM},
                {
                    "role": "user",
                    "content": f"Course: {course_name}\nOER link found: {link}"
                }
            ],
            options={"temperature": 0.4, "num_predict": 120}
        )
        summary = response["message"]["content"].strip()
        print(f"[LLM] Summary: {summary}")
        return summary
    except Exception as e:
        print(f"[LLM] Summarization failed: {e}")
        return f"Found a resource for {course_name}: {link}"