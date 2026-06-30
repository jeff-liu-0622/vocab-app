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
            "chinese_meaning": None,
            "phonetic": None,
            "source_url": url,
        }

    soup = BeautifulSoup(res.text, "html.parser")

    headword_el = soup.select_one(".hw.dhw")
    pos_el = soup.select_one(".pos.dpos")
    phonetic_el = soup.select_one(".ipa.dipa")
    def_blocks = soup.select(".def-block.ddef_block")
    translations = []
    seen_translations = set()

    def is_example_translation(el) -> bool:
        return bool(
            el.find_parent(class_="examp")
            or el.find_parent(class_="dexamp")
        )

    for def_block in def_blocks:
        translation_el = def_block.select_one(".ddef_h .trans.dtrans.dtrans-se")

        if translation_el and is_example_translation(translation_el):
            translation_el = None

        if translation_el is None:
            for candidate_el in def_block.select(".def-body .trans.dtrans.dtrans-se"):
                if not is_example_translation(candidate_el):
                    translation_el = candidate_el
                    break

        if translation_el is None:
            continue

        translation = translation_el.get_text(" ", strip=True)
        normalized_translation = " ".join(translation.split())
        if normalized_translation and normalized_translation not in seen_translations:
            translations.append(normalized_translation)
            seen_translations.add(normalized_translation)

        if len(translations) >= 5:
            break

    chinese_meaning = "\n".join(
        f"{index}. {translation}"
        for index, translation in enumerate(translations, start=1)
    )

    return {
        "word": headword_el.get_text(" ", strip=True) if headword_el else clean_word,
        "part_of_speech": pos_el.get_text(" ", strip=True) if pos_el else None,
        "chinese_meaning": chinese_meaning or None,
        "phonetic": phonetic_el.get_text(" ", strip=True) if phonetic_el else None,
        "source_url": url,
    }
