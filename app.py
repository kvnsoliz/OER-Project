# app.py
from flask import Flask, render_template, request, jsonify
import urllib.parse
import re
import time
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager

from scrapers.libretexts_scraper import search_libretexts
from llm_orchestrator import map_course_to_keywords, summarize_result

app = Flask(__name__)

@app.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    return response

# ─────────────────────────────────────────────
#  Configuration & helpers
# ─────────────────────────────────────────────

BASE = "https://oer.galileo.usg.edu"
STOPWORDS = {
    "with", "and", "the", "for", "into", "from", "lab", "laboratory",
    "introduction", "survey", "principles", "special", "topics"
}
NAV_SITES = [
    "network.bepress.com", "creativecommons.org", "facebook.com",
    "twitter.com", "linkedin.com", "instagram.com", "youtube.com",
    "onetrust.com", "elsevier.com", "support.google.com",
    "affordablelearninggeorgia.org", "addtoany.com", "isetl.org",
    "plu.mx", "galileo.usg.edu/", "mailto:"
]


def normalize(text: str) -> str:
    return text.lower().replace(" ", "")


def normalize_code(code: str) -> str:
    return re.sub(r'h$', '', code.strip().lower().replace(" ", ""))


def is_oer_content_link(href: str) -> bool:
    return bool(re.search(r'oer\.galileo\.usg\.edu/[a-z\-]+/\d+', href))


def is_nav_link(href: str) -> bool:
    return any(s in href.lower() for s in NAV_SITES)


def get_ext_links(driver) -> list:
    results = []
    for a in driver.find_elements(By.TAG_NAME, "a"):
        href = a.get_attribute("href") or ""
        if not href or not href.startswith("http"):
            continue
        if is_nav_link(href) or "oer.galileo.usg.edu" in href:
            continue
        results.append(href)
    return results


def get_oer_content_links(driver) -> list:
    seen = set()
    results = []
    for a in driver.find_elements(By.TAG_NAME, "a"):
        href = a.get_attribute("href") or ""
        if href and href not in seen and is_oer_content_link(href):
            seen.add(href)
            results.append((a.text.strip(), href))
    return results


# ─────────────────────────────────────────────
#  Core scraper
# ─────────────────────────────────────────────

def get_top_result(course_name: str) -> str:
    """
    Searches Galileo OER and returns the best external link found.
    course_name should already be enriched with LLM keywords.
    """
    query = urllib.parse.urlencode({"q": course_name})
    search_url = f"{BASE}/do/search/?{query}&start=0&context=8373871"

    options = webdriver.ChromeOptions()
    options.add_argument("--headless")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=options
    )

    try:
        keywords = [
            w.lower() for w in course_name.split()
            if len(w) > 2 and w.lower() not in STOPWORDS
        ]
        driver.get(search_url)
        time.sleep(4)
        l1_links = get_oer_content_links(driver)

        best_score = -1
        best_result = None

        for title, l1_href in l1_links:
            driver.get(l1_href)
            time.sleep(3)
            page_text = driver.find_element(By.TAG_NAME, "body").text.lower()
            l1_score = sum(page_text.count(kw) for kw in keywords)

            l2_links = get_oer_content_links(driver)
            ext_links = get_ext_links(driver)

            for l2_title, l2_href in l2_links:
                driver.get(l2_href)
                time.sleep(3)
                l2_text = driver.find_element(By.TAG_NAME, "body").text.lower()
                l2_score = sum(l2_text.count(kw) for kw in keywords)
                l2_ext = get_ext_links(driver)

                total_score = l1_score + l2_score
                if total_score > best_score and l2_ext:
                    best_score = total_score
                    best_result = l2_ext[0]

                if best_score >= 3:
                    return best_result

                driver.get(l1_href)
                time.sleep(2)

            if l1_score > best_score and ext_links:
                best_score = l1_score
                best_result = ext_links[0]

            if best_score >= 3:
                return best_result

        return best_result or f"No direct link found. Search manually: {search_url}"

    except Exception as e:
        return f"Error during search: {e}"
    finally:
        driver.quit()


# ─────────────────────────────────────────────
#  Load classes.txt
# ─────────────────────────────────────────────

classes = {}
try:
    with open("classes.txt", "r") as file:
        for line in file:
            line = line.replace("•", "").strip()
            if " - " in line:
                short, full = line.split(" - ", 1)
                classes[normalize_code(short)] = full.strip()
    print(f"[app] Loaded {len(classes)} courses from classes.txt")
except FileNotFoundError:
    print("CRITICAL: classes.txt not found!")


# ─────────────────────────────────────────────
#  Flask routes
# ─────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/search', methods=['POST'])
def search():
    user_input = normalize_code(request.json.get("course", ""))
    print(f"\n[app] User searched for: '{user_input}'")

    # ── 1. Look up course name ───────────────────────────────────────────────
    course_to_search = None
    if user_input in classes:
        course_to_search = classes[user_input]
    else:
        for key, value in classes.items():
            if user_input in key or user_input in normalize(value):
                course_to_search = value
                break

    # ── 2. LLM fallback if not in classes.txt ───────────────────────────────
    if not course_to_search:
        llm_keywords = map_course_to_keywords(user_input)
        if llm_keywords:
            course_to_search = " ".join(llm_keywords)
        else:
            return jsonify({"error": "Course not found. Please check the course code and try again."})

    clean_query = re.sub(r'\bhonors\b', '', course_to_search, flags=re.IGNORECASE).strip()

    # ── 3. LLM keyword enrichment ────────────────────────────────────────────
    llm_keywords = map_course_to_keywords(clean_query)
    enriched_query = (clean_query + " " + " ".join(llm_keywords)).strip() if llm_keywords else clean_query

    # ── 4. Run BOTH scrapers in parallel ─────────────────────────────────────
    from concurrent.futures import ThreadPoolExecutor

    def run_galileo():
        print(f"[app] Trying Galileo: '{enriched_query}'")
        link = get_top_result(enriched_query)
        failed = (
            not link
            or link.startswith("No direct")
            or link.startswith("Error")
        )
        if failed:
            return []
        return [{"title": course_to_search, "url": link, "source": "Galileo OER", "license": ""}]

    def run_libretexts():
        print(f"[app] Trying LibreTexts: '{enriched_query}'")
        keywords_to_use = llm_keywords if llm_keywords else clean_query.split()
        results = search_libretexts(keywords_to_use, max_results=5)
        for r in results:
            r["source"] = "LibreTexts"
        return results

    with ThreadPoolExecutor(max_workers=2) as executor:
        future_galileo     = executor.submit(run_galileo)
        future_libretexts  = executor.submit(run_libretexts)
        galileo_results    = future_galileo.result()
        libretexts_results = future_libretexts.result()

    # ── 5. Merge and deduplicate by URL ──────────────────────────────────────
    seen_urls = set()
    all_results = []

    for result in galileo_results + libretexts_results:
        url = result.get("url", "").strip().rstrip("/")
        if not url:
            continue
        if url not in seen_urls:
            seen_urls.add(url)
            all_results.append(result)

    print(f"[app] Total unique results: {len(all_results)}")

    # ── 6. LLM summary based on all results ──────────────────────────────────
    if all_results:
        summary = summarize_result(clean_query, all_results[0]["url"])
    else:
        summary = f"No OER resources were found for {clean_query}. Try searching manually on Galileo OER or LibreTexts."
    
    return jsonify({
        "course":   course_to_search,
        "results":  all_results,        # list of all unique results
        "summary":  summary,
        "keywords": llm_keywords,
    })


if __name__ == '__main__':
    app.run(debug=True)