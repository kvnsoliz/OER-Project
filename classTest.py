import urllib.parse
import re
import time
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager

with open("classes.txt", "r") as file:
    line_list = [line.strip() for line in file]

def normalize(text):
    return text.lower().replace(" ", "")

def normalize_code(code):
    """Strip trailing H so honors variants (e.g. ITEC1001H) match base course."""
    return re.sub(r'h$', '', code.strip().lower().replace(" ", ""))

classes = {}

for line in line_list:
    line = line.replace("•", "").strip()

    if " - " in line:
        short, full = line.split(" - ", 1)
        key = normalize_code(short)
        if key not in classes:  # first entry wins, so honors variant never overwrites base
            classes[key] = full.strip()

user_input = normalize_code(input("Enter a class: ").strip())

BASE = "https://oer.galileo.usg.edu"

STOPWORDS = {"with", "and", "the", "for", "into", "from", "lab", "laboratory",
             "introduction", "survey", "principles", "special", "topics"}

NAV_SITES = [
    "network.bepress.com", "creativecommons.org", "facebook.com",
    "twitter.com", "linkedin.com", "instagram.com", "youtube.com",
    "onetrust.com", "elsevier.com", "support.google.com",
    "affordablelearninggeorgia.org", "addtoany.com", "isetl.org",
    "plu.mx", "galileo.usg.edu/", "mailto:"
]

def is_oer_content_link(href):
    return bool(re.search(r'oer\.galileo\.usg\.edu/[a-z\-]+/\d+', href))

def is_nav_link(href):
    return any(s in href.lower() for s in NAV_SITES)

def get_ext_links(driver):
    results = []
    for a in driver.find_elements(By.TAG_NAME, "a"):
        href = a.get_attribute("href") or ""
        if not href or not href.startswith("http"):
            continue
        if is_nav_link(href) or "oer.galileo.usg.edu" in href:
            continue
        results.append(href)
    return results

def get_oer_content_links(driver):
    seen = set()
    results = []
    for a in driver.find_elements(By.TAG_NAME, "a"):
        href = a.get_attribute("href") or ""
        if href and href not in seen and is_oer_content_link(href):
            seen.add(href)
            results.append((a.text.strip(), href))
    return results

def get_top_result(course_name):
    query = urllib.parse.urlencode({"q": course_name})
    search_url = f"{BASE}/do/search/?{query}&start=0&context=8373871"

    options = webdriver.ChromeOptions()
    options.add_argument("--headless")
    options.add_argument("--disable-gpu")
    options.add_argument("--log-level=3")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)

    try:
        keywords = [w.lower() for w in course_name.split() if len(w) > 2 and w.lower() not in STOPWORDS]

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

            # Follow one level deeper if available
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

                # Early exit if we found a strong match
                if best_score >= 3:
                    return best_result

                driver.get(l1_href)
                time.sleep(2)

            if l1_score > best_score and ext_links:
                best_score = l1_score
                best_result = ext_links[0]

            # Early exit if we found a strong match at l1
            if best_score >= 3:
                return best_result

        if best_result:
            return best_result
        return f"No result found. Try manually: {search_url}"

    except Exception as e:
        return f"Error: {e}"

    finally:
        driver.quit()

def print_result(course_name):
    print(f"  Official course name: {course_name}")
    print(f"  Top result: {get_top_result(course_name)}")

# Case 1: exact match
if user_input in classes:
    print_result(classes[user_input])

# Case 2: partial match
else:
    matches = []
    for key, value in classes.items():
        if user_input in key or user_input in normalize(value):
            matches.append(value)

    # Deduplicate while preserving order
    seen = set()
    unique_matches = []
    for m in matches:
        if m not in seen:
            seen.add(m)
            unique_matches.append(m)

    if unique_matches:
        for m in unique_matches:
            print_result(m)
            print()
    else:
        print("Class not found.")