from flask import Flask, render_template, request, jsonify
import urllib.parse
import re
import time
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager

app = Flask(__name__)

# --- CONFIGURATION & HELPERS FROM CLASSTEST.PY ---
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

def normalize(text):
    return text.lower().replace(" ", "")

def normalize_code(code):
    return re.sub(r'h$', '', code.strip().lower().replace(" ", ""))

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

# --- THE ACTUAL SCRAPER LOGIC ---
def get_top_result(course_name):
    query = urllib.parse.urlencode({"q": course_name})
    search_url = f"{BASE}/do/search/?{query}&start=0&context=8373871"

    options = webdriver.ChromeOptions()
    options.add_argument("--headless") # Essential for web servers
    options.add_argument("--disable-gpu")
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

# --- LOAD DATA ---
classes = {}
try:
    with open("classes.txt", "r") as file:
        for line in file:
            line = line.replace("•", "").strip()
            if " - " in line:
                short, full = line.split(" - ", 1)
                classes[normalize_code(short)] = full.strip()
except FileNotFoundError:
    print("CRITICAL: classes.txt not found!")

# --- FLASK ROUTES ---
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/search', methods=['POST'])
def search():
    user_input = normalize_code(request.json.get("course", ""))
    print(f"User searched for: {user_input}")
    
    course_to_search = None
    if user_input in classes:
        course_to_search = classes[user_input]
    else:
        for key, value in classes.items():
            if user_input in key or user_input in normalize(value):
                course_to_search = value
                break
    
    if not course_to_search:
        return jsonify({"error": "Class not found in classes.txt."})
    # 1. Clean the name specifically for the Galileo search bar
    # This removes the word "honors" so the scraper finds the base textbook
    clean_query = re.sub(r'\bhonors\b', '', course_to_search, flags=re.IGNORECASE).strip()

    print(f"Scraping Galileo for: {clean_query}") 
    
    # 2. Pass the CLEAN query to the scraper, not the original name
    result_link = get_top_result(clean_query) 
    
    print(f"Found link: {result_link}")
    
    # 3. Return the original name to the UI so the user sees what they typed
    return jsonify({"course": course_to_search, "link": result_link})

if __name__ == '__main__':
    app.run(debug=True)