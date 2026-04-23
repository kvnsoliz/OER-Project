# scrapers/libretexts_scraper.py
import requests
from bs4 import BeautifulSoup
import urllib.parse

SEARCH_URL = "https://commons.libretexts.org/"

LIBRETEXTS_SUBDOMAINS = [
    "bio.", "math.", "chem.", "phys.", "eng.", "geo.",
    "human.", "med.", "social.", "stats.", "workforce.",
    "biz.", "espanol.", "k12.", "query.", "commons."
]

def _is_libretexts_content(href: str) -> bool:
    """Accept any libretexts.org link that isn't pure navigation."""
    if "libretexts.org" not in href:
        return False
    skip = ["commons.libretexts.org/?", "libretexts.org/login",
            "libretexts.org/signup", "libretexts.org/#",
            "libretexts.org/donate"]
    return not any(s in href for s in skip)


def _search_libretexts_requests(keywords: list, max_results: int = 3) -> list:
    query = " ".join(keywords)
    results = []

    try:
        response = requests.get(
            SEARCH_URL,
            params={"search": query},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10
        )
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        # Debug — print all hrefs found so we can see what the page returns
        all_links = [a.get("href", "") for a in soup.find_all("a", href=True)]
        print(f"[LibreTexts] Total links on page: {len(all_links)}")
        libretexts_links = [l for l in all_links if "libretexts.org" in l]
        print(f"[LibreTexts] LibreTexts links found: {libretexts_links[:10]}")

        for a in soup.find_all("a", href=True):
            href  = a.get("href", "").strip()
            title = a.get_text(strip=True)

            if not href or not title or len(title) < 5:
                continue
            if not href.startswith("http"):
                href = "https://commons.libretexts.org" + href

            if not _is_libretexts_content(href):
                continue

            url = href.rstrip("/")
            if url not in [r["url"] for r in results]:
                results.append({
                    "title":   title,
                    "url":     url,
                    "source":  "LibreTexts",
                    "license": "CC BY"
                })

            if len(results) >= max_results:
                break

        print(f"[LibreTexts] Found {len(results)} result(s) for '{query}'")

    except Exception as e:
        print(f"[LibreTexts] Requests scrape failed: {e}")

    return results


def _search_libretexts_selenium(keywords: list, max_results: int = 3) -> list:
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.common.by import By
    from webdriver_manager.chrome import ChromeDriverManager
    import time

    query = " ".join(keywords)
    encoded = urllib.parse.urlencode({"search": query})
    results = []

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
        url_to_fetch = f"{SEARCH_URL}?{encoded}"
        print(f"[LibreTexts Selenium] Fetching: {url_to_fetch}")
        driver.get(url_to_fetch)
        time.sleep(5)  # extra second for JS to settle

        all_anchors = driver.find_elements(By.TAG_NAME, "a")
        print(f"[LibreTexts Selenium] Total anchors on page: {len(all_anchors)}")

        for a in all_anchors:
            href  = a.get_attribute("href") or ""
            title = a.text.strip()

            # Debug first 20 links
            if len(results) == 0:
                print(f"[LibreTexts Selenium] Sample link: {href[:80]} | '{title[:40]}'")

            if not href or not title or len(title) < 5:
                continue
            if not _is_libretexts_content(href):
                continue

            url = href.rstrip("/")
            if url not in [r["url"] for r in results]:
                results.append({
                    "title":   title,
                    "url":     url,
                    "source":  "LibreTexts",
                    "license": "CC BY"
                })

            if len(results) >= max_results:
                break

        print(f"[LibreTexts Selenium] Found {len(results)} result(s)")

    except Exception as e:
        print(f"[LibreTexts Selenium] Failed: {e}")
    finally:
        driver.quit()

    return results


def search_libretexts(keywords: list, max_results: int = 3) -> list:
    results = _search_libretexts_requests(keywords, max_results)
    if not results:
        print("[LibreTexts] Requests returned nothing — trying Selenium")
        results = _search_libretexts_selenium(keywords, max_results)
    return results