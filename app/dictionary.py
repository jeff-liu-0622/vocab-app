import requests
from bs4 import BeautifulSoup


def lookup_cambridge(word: str) -> dict:
    clean_word = word.strip().lower()

    url = (
        "https://dictionary.cambridge.org/dictionary/"
        f"english-chinese-traditional/{clean_word}"
    )

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
    }

    try:
        res = requests.get(url, headers=headers, timeout=10)
        res.raise_for_status()
    except requests.RequestException:
        return {
            "word": clean_word,
            "part_of_speech": None,
            "definition": None,
            "chinese_meaning": None,
            "example": None,
            "phonetic": None,
            "source_url": url,
        }

    soup = BeautifulSoup(res.text, "html.parser")

    headword_el = soup.select_one(".hw.dhw")
    pos_el = soup.select_one(".pos.dpos")
    phonetic_el = soup.select_one(".ipa.dipa")
    definition_el = soup.select_one(".def.ddef_d.db")
    translation_el = soup.select_one(".trans.dtrans.dtrans-se")
    example_el = soup.select_one(".examp.dexamp")

    return {
        "word": headword_el.get_text(" ", strip=True) if headword_el else clean_word,
        "part_of_speech": pos_el.get_text(" ", strip=True) if pos_el else None,
        "definition": definition_el.get_text(" ", strip=True) if definition_el else None,
        "chinese_meaning": translation_el.get_text(" ", strip=True) if translation_el else None,
        "example": example_el.get_text(" ", strip=True) if example_el else None,
        "phonetic": phonetic_el.get_text(" ", strip=True) if phonetic_el else None,
        "source_url": url,
    }