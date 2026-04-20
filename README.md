# OER Class Search

A tool that takes a GSU course code or name, looks up its official title, and automatically finds the most relevant open educational resource (OER) link from [Galileo OER](https://oer.galileo.usg.edu) for that course. Available as both a command-line script (`classTest.py`) and a Flask web app (`app.py`).

---

## How It Works

1. The user enters a course code (e.g. `BIOL 3500K` or `itec 1001`).
2. The script looks up the official course name from `classes.txt`.
3. It searches Galileo OER using that course name.
4. Using Selenium, it navigates up to three levels deep through search results and collection pages to find the most relevant external resource link (e.g. an `alg.manifoldapp.org` textbook).
5. The link is returned to the user.

---

## Requirements

- Python 3.13+
- Google Chrome installed
- The following Python packages:

```
pip install flask selenium webdriver-manager
```

---

## Project Structure

```
project/
├── app.py            # Flask web app
├── classTest.py      # Command-line version
├── classes.txt       # Course code → course name mappings
└── templates/
    └── index.html    # Frontend for the web app
```

---

## Running the Command-Line Version

Make sure `classTest.py` and `classes.txt` are in the same folder, then run:

```
python classTest.py
```

You'll be prompted to enter a class:

```
Enter a class: biol 3500k
  Official course name: Ecology with Laboratory
  Top result: https://alg.manifoldapp.org/projects/introduction-to-environmental-science
```

---

## Running the Web App

```
python app.py
```

Then open your browser to `http://127.0.0.1:5000`.

---

## classes.txt Format

Each line should follow this format:

```
•  COURSE 1234 - Official Course Name
```

Category headers (lines without ` - `) are ignored automatically.

---

## Notes

- **Honors variants** (e.g. `ITEC 1001H`) are treated the same as the base course (`ITEC 1001`) — both return the same result.
- Searches take **20–60 seconds** due to Selenium loading real browser pages. This is expected.
- If no match is found, the tool returns a direct Galileo search URL so you can look manually.
- The scraper uses an **early exit** once a page scores 3+ keyword matches, which speeds up common searches.
