from sqlalchemy import func
from sqlalchemy.orm import Session

from . import models, schemas


def create_book(db: Session, book_data: schemas.BookCreate):
    db_book = models.Book(**book_data.model_dump())
    db.add(db_book)
    db.commit()
    db.refresh(db_book)
    return db_book


def get_books(db: Session):
    return db.query(models.Book).order_by(models.Book.id.asc()).all()


def get_book(db: Session, book_id: int):
    return db.query(models.Book).filter(models.Book.id == book_id).first()


def update_book(db: Session, book_id: int, book_data: schemas.BookCreate):
    book = get_book(db, book_id)

    if book is None:
        return None

    book.name = book_data.name
    db.commit()
    db.refresh(book)
    return book


def delete_book_if_empty(db: Session, book_id: int):
    book = get_book(db, book_id)

    if book is None:
        return None, "not_found"

    if book.chapters:
        return None, "not_empty"

    db.delete(book)
    db.commit()
    return book, None


def create_chapter(db: Session, chapter_data: schemas.ChapterCreate):
    db_chapter = models.Chapter(**chapter_data.model_dump())
    db.add(db_chapter)
    db.commit()
    db.refresh(db_chapter)
    return db_chapter


def get_chapters(db: Session):
    return db.query(models.Chapter).order_by(models.Chapter.id.asc()).all()


def get_chapter(db: Session, chapter_id: int):
    return db.query(models.Chapter).filter(models.Chapter.id == chapter_id).first()


def update_chapter(db: Session, chapter_id: int, chapter_data: schemas.ChapterCreate):
    chapter = get_chapter(db, chapter_id)

    if chapter is None:
        return None

    chapter.name = chapter_data.name
    chapter.book_id = chapter_data.book_id
    db.commit()
    db.refresh(chapter)
    return chapter


def delete_chapter_if_empty(db: Session, chapter_id: int):
    chapter = get_chapter(db, chapter_id)

    if chapter is None:
        return None, "not_found"

    if chapter.words:
        return None, "not_empty"

    db.delete(chapter)
    db.commit()
    return chapter, None


def get_word_by_text(db: Session, word_text: str):
    clean_word = word_text.strip().lower()

    return (
        db.query(models.Word)
        .filter(func.lower(models.Word.word) == clean_word)
        .first()
    )


def add_word_to_chapter(db: Session, word: models.Word, chapter: models.Chapter):
    if chapter not in word.chapters:
        word.chapters.append(chapter)
        db.commit()
        db.refresh(word)

    return word


def create_word(db: Session, word_data: schemas.WordCreate):
    data = word_data.model_dump()
    chapter_id = data.pop("chapter_id", None)
    chapter = get_chapter(db, chapter_id) if chapter_id is not None else None

    existing_word = get_word_by_text(db, data["word"])
    if existing_word is not None:
        for field, value in data.items():
            if value and not getattr(existing_word, field):
                setattr(existing_word, field, value)

        if chapter is not None:
            add_word_to_chapter(db, existing_word, chapter)
        else:
            db.commit()
            db.refresh(existing_word)

        return existing_word

    db_word = models.Word(**data)

    if chapter is not None:
        db_word.chapters.append(chapter)

    db.add(db_word)
    db.commit()
    db.refresh(db_word)
    return db_word


def get_words(db: Session):
    return db.query(models.Word).order_by(models.Word.id.desc()).all()


def get_word(db: Session, word_id: int):
    return db.query(models.Word).filter(models.Word.id == word_id).first()


def get_words_by_chapter(db: Session, chapter_id: int):
    chapter = get_chapter(db, chapter_id)
    if chapter is None:
        return None
    return chapter.words


def get_review_words_by_chapter(db: Session, chapter_id: int, count: int):
    chapter = get_chapter(db, chapter_id)

    if chapter is None:
        return None

    return (
        db.query(models.Word)
        .join(models.word_chapters)
        .filter(models.word_chapters.c.chapter_id == chapter_id)
        .order_by(models.Word.familiarity.asc(), models.Word.wrong_count.desc())
        .limit(count)
        .all()
    )


def update_review_result(db: Session, word_id: int, is_correct: bool):
    word = get_word(db, word_id)

    if word is None:
        return None

    if is_correct:
        word.correct_count += 1
        word.familiarity = min(word.familiarity + 1, 5)
    else:
        word.wrong_count += 1
        word.familiarity = max(word.familiarity - 1, 0)

    db.commit()
    db.refresh(word)
    return word


def get_mixed_review_words(db: Session, request: schemas.MixedReviewRequest):
    total_ratio = sum(source.ratio for source in request.sources)

    if total_ratio <= 0:
        return []

    selected_words = []
    used_word_ids = set()

    for source in request.sources:
        chapter = get_chapter(db, source.chapter_id)

        if chapter is None:
            continue

        count = round(request.total_count * source.ratio / total_ratio)

        words = (
            db.query(models.Word)
            .join(models.word_chapters)
            .filter(models.word_chapters.c.chapter_id == source.chapter_id)
            .filter(~models.Word.id.in_(used_word_ids))
            .order_by(models.Word.familiarity.asc(), models.Word.wrong_count.desc())
            .limit(count)
            .all()
        )

        selected_words.extend(words)
        used_word_ids.update(word.id for word in words)

    if len(selected_words) < request.total_count:
        remaining_count = request.total_count - len(selected_words)
        chapter_ids = [source.chapter_id for source in request.sources]

        extra_words = (
            db.query(models.Word)
            .join(models.word_chapters)
            .filter(models.word_chapters.c.chapter_id.in_(chapter_ids))
            .filter(~models.Word.id.in_(used_word_ids))
            .order_by(models.Word.familiarity.asc(), models.Word.wrong_count.desc())
            .limit(remaining_count)
            .all()
        )

        selected_words.extend(extra_words)

    return selected_words[:request.total_count]


def get_chapter_stats(db: Session):
    chapters = db.query(models.Chapter).order_by(models.Chapter.id.asc()).all()
    results = []

    for chapter in chapters:
        words = chapter.words
        word_count = len(words)

        if word_count == 0:
            average_familiarity = 0.0
            weak_word_count = 0
            weak_ratio = 0.0
        else:
            total_familiarity = sum(word.familiarity for word in words)
            average_familiarity = total_familiarity / word_count
            weak_word_count = sum(1 for word in words if word.familiarity <= 2)
            weak_ratio = weak_word_count / word_count

        results.append({
            "chapter_id": chapter.id,
            "chapter_name": chapter.name,
            "book_name": chapter.book.name,
            "word_count": word_count,
            "average_familiarity": round(average_familiarity, 2),
            "weak_word_count": weak_word_count,
            "weak_ratio": round(weak_ratio, 2),
        })

    return results


def update_word(db: Session, word_id: int, word_data: schemas.WordCreate):
    word = get_word(db, word_id)

    if word is None:
        return None

    data = word_data.model_dump()
    chapter_id = data.pop("chapter_id", None)

    for field, value in data.items():
        setattr(word, field, value)

    if chapter_id is not None:
        chapter = get_chapter(db, chapter_id)
        if chapter is not None and chapter not in word.chapters:
            word.chapters.append(chapter)

    db.commit()
    db.refresh(word)
    return word


def delete_word(db: Session, word_id: int):
    word = get_word(db, word_id)

    if word is None:
        return None

    db.delete(word)
    db.commit()
    return word
