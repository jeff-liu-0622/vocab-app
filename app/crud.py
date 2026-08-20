import random
from datetime import datetime, timedelta, timezone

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

    if chapter.words or chapter.expressions:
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


def get_words_for_export(db: Session):
    return (
        db.query(models.Word)
        .options(joinedload(models.Word.chapters).joinedload(models.Chapter.book))
        .order_by(models.Word.id.asc())
        .all()
    )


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


def create_expression(db: Session, expression_data: schemas.ExpressionCreate):
    data = expression_data.model_dump()
    chapter_id = data.pop("chapter_id", None)
    chapter = get_chapter(db, chapter_id) if chapter_id is not None else None

    data["expression"] = data["expression"].strip()
    data["prompt_text"] = data["prompt_text"].strip()
    data["answer"] = data["answer"].strip()
    db_expression = models.Expression(**data)

    if chapter is not None:
        db_expression.chapters.append(chapter)

    db.add(db_expression)
    db.commit()
    db.refresh(db_expression)
    return db_expression


def get_expression(db: Session, expression_id: int):
    return (
        db.query(models.Expression)
        .options(joinedload(models.Expression.chapters).joinedload(models.Chapter.book))
        .filter(models.Expression.id == expression_id)
        .first()
    )


def get_expressions(db: Session):
    return (
        db.query(models.Expression)
        .options(joinedload(models.Expression.chapters).joinedload(models.Chapter.book))
        .order_by(models.Expression.id.desc())
        .all()
    )


def update_expression(db: Session, expression_id: int, expression_data: schemas.ExpressionCreate):
    expression = get_expression(db, expression_id)

    if expression is None:
        return None

    data = expression_data.model_dump()
    chapter_id = data.pop("chapter_id", None)
    chapter = get_chapter(db, chapter_id) if chapter_id is not None else None

    for key, value in data.items():
        setattr(expression, key, value.strip() if isinstance(value, str) else value)

    expression.chapters.clear()
    if chapter is not None:
        expression.chapters.append(chapter)

    db.commit()
    db.refresh(expression)
    return expression


def delete_expression(db: Session, expression_id: int):
    expression = get_expression(db, expression_id)

    if expression is None:
        return None

    db.delete(expression)
    db.commit()
    return expression


def get_expressions_by_chapter(db: Session, chapter_id: int):
    chapter = get_chapter(db, chapter_id)
    if chapter is None:
        return None
    return chapter.expressions


def get_expression_review_items_by_chapter(db: Session, chapter_id: int, count: int):
    chapter = get_chapter(db, chapter_id)

    if chapter is None:
        return None

    if count <= 0:
        return []

    expressions = (
        db.query(models.Expression)
        .join(models.expression_chapters)
        .filter(models.expression_chapters.c.chapter_id == chapter_id)
        .all()
    )
    max_count = min(count, len(expressions))
    weak_items = [item for item in expressions if item.familiarity <= 2]
    review_items = [item for item in expressions if item.familiarity > 2]

    weak_count = min(round(max_count * 0.7), len(weak_items))
    review_count = min(max_count - weak_count, len(review_items))
    selected_items = []

    if weak_count > 0:
        selected_items.extend(random.sample(weak_items, weak_count))

    if review_count > 0:
        selected_items.extend(random.sample(review_items, review_count))

    if len(selected_items) < max_count:
        selected_ids = {item.id for item in selected_items}
        remaining_items = [item for item in expressions if item.id not in selected_ids]
        remaining_count = min(max_count - len(selected_items), len(remaining_items))
        selected_items.extend(random.sample(remaining_items, remaining_count))

    random.shuffle(selected_items)
    return selected_items


def get_random_review_words(db: Session, count: int):
    if count <= 0:
        return []

    words = db.query(models.Word).all()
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


def get_pure_random_review_words(db: Session, count: int):
    if count <= 0:
        return []

    words = db.query(models.Word).all()
    max_count = min(count, len(words))

    if max_count <= 0:
        return []

    selected_words = random.sample(words, max_count)
    random.shuffle(selected_words)
    return selected_words


def get_mixed_review_words_by_chapters(
    db: Session,
    chapter_ratios: list[tuple[int, int]],
    total_count: int,
):
    valid_sources = [
        (chapter_id, ratio)
        for chapter_id, ratio in chapter_ratios
        if ratio > 0 and get_chapter(db, chapter_id) is not None
    ]

    if total_count <= 0 or not valid_sources:
        return [], {}, []

    total_ratio = sum(ratio for _, ratio in valid_sources)
    allocations = []
    allocated_count = 0

    for chapter_id, ratio in valid_sources:
        raw_count = total_count * ratio / total_ratio
        base_count = int(raw_count)
        allocated_count += base_count
        allocations.append({
            "chapter_id": chapter_id,
            "ratio": ratio,
            "requested_count": base_count,
            "remainder": raw_count - base_count,
            "actual_count": 0,
        })

    remaining_count = total_count - allocated_count
    for allocation in sorted(allocations, key=lambda item: item["remainder"], reverse=True):
        if remaining_count <= 0:
            break
        allocation["requested_count"] += 1
        remaining_count -= 1

    selected_words = []
    selected_word_ids = set()
    word_id_to_chapter_id = {}

    for allocation in allocations:
        words = get_review_words_by_chapter(
            db,
            allocation["chapter_id"],
            allocation["requested_count"],
        ) or []
        for word in words:
            if word.id in selected_word_ids:
                continue
            selected_words.append(word)
            selected_word_ids.add(word.id)
            word_id_to_chapter_id[word.id] = allocation["chapter_id"]
            allocation["actual_count"] += 1

    if len(selected_words) < total_count:
        for allocation in allocations:
            remaining_slots = total_count - len(selected_words)
            if remaining_slots <= 0:
                break

            chapter_words = get_words_by_chapter(db, allocation["chapter_id"]) or []
            candidates = [
                word
                for word in chapter_words
                if word.id not in selected_word_ids
            ]
            random.shuffle(candidates)
            for word in candidates[:remaining_slots]:
                if len(selected_words) >= total_count:
                    break
                selected_words.append(word)
                selected_word_ids.add(word.id)
                word_id_to_chapter_id[word.id] = allocation["chapter_id"]
                allocation["actual_count"] += 1

    random.shuffle(selected_words)
    return selected_words, word_id_to_chapter_id, allocations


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
    chapter_id: int | None,
    total_count: int,
    selected_word_ids: str,
    mode: str = "single",
    chapter_mix: str | None = None,
):
    review_session = models.ReviewSession(
        chapter_id=chapter_id,
        mode=mode,
        total_count=total_count,
        correct_count=0,
        wrong_count=0,
        selected_word_ids=selected_word_ids,
        chapter_mix=chapter_mix,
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
        .options(
            joinedload(models.ReviewLog.word),
            joinedload(models.ReviewLog.chapter).joinedload(models.Chapter.book),
        )
        .filter(models.ReviewLog.session_id == session_id)
        .order_by(models.ReviewLog.reviewed_at.asc(), models.ReviewLog.id.asc())
        .all()
    )


def _as_naive_datetime(value):
    if value is None:
        return None

    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None

    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)

    return value


def _accuracy(correct_count: int, question_count: int) -> float:
    if question_count <= 0:
        return 0.0
    return round(correct_count / question_count * 100, 1)


def get_review_stats(db: Session):
    sessions = (
        db.query(models.ReviewSession)
        .options(joinedload(models.ReviewSession.chapter).joinedload(models.Chapter.book))
        .all()
    )
    logs = (
        db.query(models.ReviewLog)
        .options(
            joinedload(models.ReviewLog.word),
            joinedload(models.ReviewLog.chapter).joinedload(models.Chapter.book),
        )
        .all()
    )

    total_questions = len(logs)
    total_correct = sum(1 for log in logs if log.is_correct)
    total_wrong = total_questions - total_correct

    cutoff = datetime.utcnow() - timedelta(days=7)
    recent_sessions = [
        session
        for session in sessions
        if (started_at := _as_naive_datetime(session.started_at)) is not None
        and started_at >= cutoff
    ]
    recent_logs = [
        log
        for log in logs
        if (reviewed_at := _as_naive_datetime(log.reviewed_at)) is not None
        and reviewed_at >= cutoff
    ]
    recent_questions = len(recent_logs)
    recent_correct = sum(1 for log in recent_logs if log.is_correct)
    recent_wrong = recent_questions - recent_correct

    chapter_stats_by_id = {}
    for session in sessions:
        chapter = session.chapter
        if chapter is None:
            continue

        chapter_stats_by_id.setdefault(chapter.id, {
            "chapter_id": chapter.id,
            "book_name": chapter.book.name if chapter.book else "未分類",
            "chapter_name": chapter.name,
            "session_count": 0,
            "question_count": 0,
            "correct_count": 0,
            "wrong_count": 0,
            "accuracy": 0.0,
            "_session_ids": set(),
        })
        chapter_stats_by_id[chapter.id]["_session_ids"].add(session.id)

    for log in logs:
        chapter = log.chapter
        if chapter is None:
            continue

        stats = chapter_stats_by_id.setdefault(chapter.id, {
            "chapter_id": chapter.id,
            "book_name": chapter.book.name if chapter.book else "未分類",
            "chapter_name": chapter.name,
            "session_count": 0,
            "question_count": 0,
            "correct_count": 0,
            "wrong_count": 0,
            "accuracy": 0.0,
            "_session_ids": set(),
        })
        if log.session_id is not None:
            stats["_session_ids"].add(log.session_id)
        stats["question_count"] += 1
        if log.is_correct:
            stats["correct_count"] += 1
        else:
            stats["wrong_count"] += 1

    chapter_stats = []
    for stats in chapter_stats_by_id.values():
        stats["session_count"] = len(stats.pop("_session_ids"))
        stats["accuracy"] = _accuracy(stats["correct_count"], stats["question_count"])
        chapter_stats.append(stats)
    chapter_stats.sort(key=lambda item: (item["book_name"], item["chapter_name"]))

    word_stats_by_id = {}
    for log in logs:
        word = log.word
        if word is None:
            continue

        stats = word_stats_by_id.setdefault(word.id, {
            "word_id": word.id,
            "word": word.word,
            "chinese_meaning": word.chinese_meaning,
            "book_name": "未分類",
            "chapter_name": "未分類",
            "wrong_count": 0,
            "correct_count": 0,
            "accuracy": 0.0,
        })

        if log.chapter is not None:
            stats["book_name"] = log.chapter.book.name if log.chapter.book else "未分類"
            stats["chapter_name"] = log.chapter.name

        if log.is_correct:
            stats["correct_count"] += 1
        else:
            stats["wrong_count"] += 1

    word_stats = []
    for stats in word_stats_by_id.values():
        question_count = stats["correct_count"] + stats["wrong_count"]
        stats["accuracy"] = _accuracy(stats["correct_count"], question_count)
        word_stats.append(stats)

    most_wrong_words = sorted(
        word_stats,
        key=lambda item: (-item["wrong_count"], item["accuracy"], item["word"]),
    )[:10]

    recent_10_sessions = []
    sorted_sessions = sorted(
        sessions,
        key=lambda session: _as_naive_datetime(session.started_at) or datetime.min,
        reverse=True,
    )[:10]
    for session in sorted_sessions:
        book_name, chapter_name = get_review_session_labels(session)
        recent_10_sessions.append({
            "id": session.id,
            "started_at": session.started_at,
            "completed_at": session.completed_at,
            "book_name": book_name,
            "chapter_name": chapter_name,
            "total_count": session.total_count or 0,
            "correct_count": session.correct_count or 0,
            "wrong_count": session.wrong_count or 0,
            "accuracy": _accuracy(session.correct_count or 0, session.total_count or 0),
        })

    return {
        "overview": {
            "total_sessions": len(sessions),
            "total_questions": total_questions,
            "total_correct": total_correct,
            "total_wrong": total_wrong,
            "overall_accuracy": _accuracy(total_correct, total_questions),
        },
        "recent": {
            "recent_sessions": len(recent_sessions),
            "recent_questions": recent_questions,
            "recent_correct": recent_correct,
            "recent_wrong": recent_wrong,
            "recent_accuracy": _accuracy(recent_correct, recent_questions),
        },
        "chapter_stats": chapter_stats,
        "most_wrong_words": most_wrong_words,
        "recent_sessions": recent_10_sessions,
    }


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


def get_review_session_labels(session: models.ReviewSession):
    if session.mode == "random_weighted":
        return "智慧隨機測驗", "智慧隨機測驗"
    if session.mode == "random_pure":
        return "純隨機測驗", "純隨機測驗"
    if session.mode == "random":
        return "隨機測驗", "隨機測驗"
    if session.mode == "mixed":
        return "混合章節", "混合章節"

    book_name = (
        session.chapter.book.name
        if session.chapter is not None and session.chapter.book is not None
        else "未分類"
    )
    chapter_name = session.chapter.name if session.chapter is not None else "未分類"
    return book_name, chapter_name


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
