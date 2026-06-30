import random
from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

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

    if count <= 0:
        return []

    words = (
        db.query(models.Word)
        .join(models.word_chapters)
        .filter(models.word_chapters.c.chapter_id == chapter_id)
        .all()
    )

    max_count = min(count, len(words))
    weak_words = [word for word in words if word.familiarity <= 2]
    review_words = [word for word in words if word.familiarity > 2]

    weak_count = min(round(max_count * 0.7), len(weak_words))
    review_count = min(max_count - weak_count, len(review_words))
    selected_words = []

    if weak_count > 0:
        selected_words.extend(random.sample(weak_words, weak_count))

    if review_count > 0:
        selected_words.extend(random.sample(review_words, review_count))

    if len(selected_words) < max_count:
        selected_ids = {word.id for word in selected_words}
        remaining_words = [word for word in words if word.id not in selected_ids]
        remaining_count = min(max_count - len(selected_words), len(remaining_words))
        selected_words.extend(random.sample(remaining_words, remaining_count))

    random.shuffle(selected_words)
    return selected_words


def update_review_result(db: Session, word_id: int, is_correct: bool):
    word = get_word(db, word_id)

    if word is None:
        return None

    if is_correct:
        word.correct_count += 1
        word.familiarity = round(min((word.familiarity or 0.0) + 0.5, 5.0), 1)
    else:
        word.wrong_count += 1
        word.familiarity = round(max((word.familiarity or 0.0) - 0.7, 0.0), 1)

    db.commit()
    db.refresh(word)
    return word


def apply_unselected_decay(
    db: Session,
    chapter_id: int,
    selected_word_ids: list[int],
    decay_amount: float = 0.3,
):
    selected_ids = set(selected_word_ids)
    words = (
        db.query(models.Word)
        .join(models.word_chapters)
        .filter(models.word_chapters.c.chapter_id == chapter_id)
        .all()
    )

    for word in words:
        if word.id not in selected_ids:
            word.familiarity = round(
                max((word.familiarity or 0.0) - decay_amount, 0.0),
                1,
            )

    db.commit()


def create_review_session(
    db: Session,
    chapter_id: int,
    total_count: int,
    selected_word_ids: str,
):
    review_session = models.ReviewSession(
        chapter_id=chapter_id,
        total_count=total_count,
        correct_count=0,
        wrong_count=0,
        selected_word_ids=selected_word_ids,
    )
    db.add(review_session)
    db.commit()
    db.refresh(review_session)
    return review_session


def complete_review_session(
    db: Session,
    session_id: int,
    correct_count: int,
    wrong_count: int,
):
    review_session = get_review_session(db, session_id)

    if review_session is None:
        return None

    review_session.completed_at = datetime.now(timezone.utc)
    review_session.correct_count = correct_count
    review_session.wrong_count = wrong_count
    db.commit()
    db.refresh(review_session)
    return review_session


def create_review_log(
    db: Session,
    word_id: int,
    chapter_id: int,
    user_answer: str,
    correct_answer: str,
    is_correct: bool,
    session_id: int | None = None,
):
    review_log = models.ReviewLog(
        session_id=session_id,
        word_id=word_id,
        chapter_id=chapter_id,
        user_answer=user_answer,
        correct_answer=correct_answer,
        is_correct=is_correct,
    )
    db.add(review_log)
    db.commit()
    db.refresh(review_log)
    return review_log


def get_recent_review_sessions(db: Session, limit: int = 50):
    return (
        db.query(models.ReviewSession)
        .options(joinedload(models.ReviewSession.chapter).joinedload(models.Chapter.book))
        .order_by(models.ReviewSession.started_at.desc(), models.ReviewSession.id.desc())
        .limit(limit)
        .all()
    )


def get_review_session(db: Session, session_id: int):
    return (
        db.query(models.ReviewSession)
        .options(joinedload(models.ReviewSession.chapter).joinedload(models.Chapter.book))
        .filter(models.ReviewSession.id == session_id)
        .first()
    )


def get_review_logs_by_session(db: Session, session_id: int):
    return (
        db.query(models.ReviewLog)
        .options(joinedload(models.ReviewLog.word))
        .filter(models.ReviewLog.session_id == session_id)
        .order_by(models.ReviewLog.reviewed_at.asc(), models.ReviewLog.id.asc())
        .all()
    )


def get_recent_review_logs(db: Session, limit: int = 50):
    return (
        db.query(models.ReviewLog)
        .options(
            joinedload(models.ReviewLog.word),
            joinedload(models.ReviewLog.chapter).joinedload(models.Chapter.book),
        )
        .order_by(models.ReviewLog.reviewed_at.desc(), models.ReviewLog.id.desc())
        .limit(limit)
        .all()
    )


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
