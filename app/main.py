from sqlalchemy.orm import Session
from fastapi import FastAPI, Depends, HTTPException, Request, Form
from fastapi.responses import RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from .dictionary import lookup_cambridge
import csv
from datetime import datetime
import io
import json
import re
import shutil
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlencode
from . import models, schemas, crud
from .database import engine, get_db

models.Base.metadata.create_all(bind=engine)

app = FastAPI()
templates = Jinja2Templates(directory="app/templates")
DB_PATH = Path("vocab.db")
BACKUP_DIR = Path("backups")


def parse_word_ids(word_ids: str) -> list[int]:
    ids = []
    seen_ids = set()

    for raw_id in word_ids.split(","):
        clean_id = raw_id.strip()
        if clean_id.isdigit():
            word_id = int(clean_id)
            if word_id not in seen_ids:
                ids.append(word_id)
                seen_ids.add(word_id)

    return ids


def clamp_familiarity(value: float) -> float:
    return round(max(0.0, min(float(value), 5.0)), 1)


def parse_batch_words(words_text: str, default_familiarity: float) -> list[tuple[str, float]]:
    default_familiarity = clamp_familiarity(default_familiarity)
    parsed_words = []

    for line in words_text.splitlines():
        clean_line = line.strip()
        if not clean_line:
            continue

        match = re.match(r"^(?P<word>.+?)(?:,|\s+)\s*(?P<familiarity>-?\d+(?:\.\d+)?)\s*$", clean_line)
        if match:
            word = match.group("word").strip().rstrip(",").strip()
            if word:
                parsed_words.append((
                    word,
                    clamp_familiarity(float(match.group("familiarity"))),
                ))
            continue

        for raw_word in clean_line.split(","):
            word = raw_word.strip()
            if word:
                parsed_words.append((word, default_familiarity))

    return parsed_words


def build_word_create_from_form(
    word: str,
    part_of_speech: str,
    chinese_meaning: str,
    phonetic: str,
    source_url: str,
    familiarity: float,
    chapter_id: int,
) -> schemas.WordCreate:
    return schemas.WordCreate(
        word=word.strip(),
        part_of_speech=part_of_speech,
        chinese_meaning=chinese_meaning,
        phonetic=phonetic,
        source_url=source_url,
        familiarity=clamp_familiarity(familiarity),
        chapter_id=chapter_id,
    )

@app.get("/")
def home(
    request: Request,
    selected_chapter_id: Optional[int] = None,
    error: Optional[str] = None,
    management_error: Optional[str] = None,
    added: Optional[int] = None,
    skipped: Optional[int] = None,
    failed: Optional[str] = None,
    backup_success: Optional[int] = None,
    backup_error: Optional[str] = None,
    db: Session = Depends(get_db)
):
    words = crud.get_words(db)
    books = crud.get_books(db)
    chapters = crud.get_chapters(db)
    stats = crud.get_chapter_stats(db)

    return templates.TemplateResponse(
        name="index.html",
        request=request,
        context={
            "words": words,
            "books": books,
            "chapters": chapters,
            "stats": stats,
            "selected_chapter_id": selected_chapter_id,
            "error": error,
            "management_error": management_error,
            "added": added,
            "skipped": skipped,
            "failed": failed,
            "backup_success": backup_success,
            "backup_error": backup_error,
        }
    )


@app.get("/library")
def library_page(
    request: Request,
    management_error: Optional[str] = None,
    db: Session = Depends(get_db)
):
    books = crud.get_books(db)

    return templates.TemplateResponse(
        name="library.html",
        request=request,
        context={
            "books": books,
            "management_error": management_error,
        }
    )


@app.get("/expressions")
def expression_library_page(
    request: Request,
    db: Session = Depends(get_db)
):
    return templates.TemplateResponse(
        name="expression_library.html",
        request=request,
        context={
            "books": crud.get_books(db),
            "expressions": crud.get_expressions(db),
        }
    )


@app.get("/expressions/new")
def new_expression_page(
    request: Request,
    db: Session = Depends(get_db)
):
    return templates.TemplateResponse(
        name="add_expression.html",
        request=request,
        context={
            "books": crud.get_books(db),
            "chapters": crud.get_chapters(db),
        }
    )


@app.post("/expressions/create")
def create_expression_from_web(
    expression: str = Form(...),
    prompt_text: str = Form(...),
    answer: str = Form(...),
    chinese_meaning: str = Form(""),
    note: str = Form(""),
    familiarity: float = Form(0.0),
    chapter_id: int = Form(...),
    db: Session = Depends(get_db)
):
    if crud.get_chapter(db, chapter_id) is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    expression_data = schemas.ExpressionCreate(
        expression=expression,
        prompt_text=prompt_text,
        answer=answer,
        chinese_meaning=chinese_meaning,
        note=note,
        familiarity=clamp_familiarity(familiarity),
        chapter_id=chapter_id,
    )
    crud.create_expression(db, expression_data)
    return RedirectResponse(url="/expressions", status_code=303)


@app.get("/expressions/{expression_id}/edit")
def edit_expression_page(
    request: Request,
    expression_id: int,
    db: Session = Depends(get_db)
):
    expression = crud.get_expression(db, expression_id)
    if expression is None:
        raise HTTPException(status_code=404, detail="Expression not found")

    return templates.TemplateResponse(
        name="edit_expression.html",
        request=request,
        context={
            "expression": expression,
            "books": crud.get_books(db),
            "chapters": crud.get_chapters(db),
        }
    )


@app.post("/expressions/{expression_id}/update")
def update_expression_from_web(
    expression_id: int,
    expression: str = Form(...),
    prompt_text: str = Form(...),
    answer: str = Form(...),
    chinese_meaning: str = Form(""),
    note: str = Form(""),
    familiarity: float = Form(0.0),
    chapter_id: int = Form(...),
    db: Session = Depends(get_db)
):
    if crud.get_chapter(db, chapter_id) is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    expression_data = schemas.ExpressionCreate(
        expression=expression,
        prompt_text=prompt_text,
        answer=answer,
        chinese_meaning=chinese_meaning,
        note=note,
        familiarity=clamp_familiarity(familiarity),
        chapter_id=chapter_id,
    )
    updated_expression = crud.update_expression(db, expression_id, expression_data)
    if updated_expression is None:
        raise HTTPException(status_code=404, detail="Expression not found")

    return RedirectResponse(url="/expressions", status_code=303)


@app.post("/expressions/{expression_id}/delete")
def delete_expression_from_web(
    expression_id: int,
    db: Session = Depends(get_db)
):
    expression = crud.delete_expression(db, expression_id)
    if expression is None:
        raise HTTPException(status_code=404, detail="Expression not found")

    return RedirectResponse(url="/expressions", status_code=303)


@app.get("/expression-quiz-setup")
def expression_quiz_setup_page(
    request: Request,
    error: Optional[str] = None,
    db: Session = Depends(get_db)
):
    return templates.TemplateResponse(
        name="expression_quiz_setup.html",
        request=request,
        context={
            "books": crud.get_books(db),
            "chapters": crud.get_chapters(db),
            "error": error,
        }
    )


@app.get("/expression-quiz-page")
def expression_quiz_page(
    request: Request,
    chapter_id: int,
    count: int = 10,
    expression_ids: str = "",
    current_index: int = 0,
    done: int = 0,
    correct: int = 0,
    wrong: int = 0,
    db: Session = Depends(get_db)
):
    chapter = crud.get_chapter(db, chapter_id)
    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    selected_expression_ids = parse_word_ids(expression_ids)
    if not selected_expression_ids:
        review_items = crud.get_expression_review_items_by_chapter(db, chapter_id, count)
        if review_items is None:
            raise HTTPException(status_code=404, detail="Chapter not found")

        if not review_items:
            return templates.TemplateResponse(
                name="expression_quiz.html",
                request=request,
                context={
                    "chapter": chapter,
                    "expression": None,
                    "count": count,
                    "expression_ids": "",
                    "current_index": 0,
                    "current": 0,
                    "total": 0,
                    "done": done,
                    "correct": correct,
                    "wrong": wrong,
                    "show_answer": False,
                    "user_answer": "",
                }
            )

        selected_expression_ids = [item.id for item in review_items]
        query = {
            "chapter_id": chapter_id,
            "count": len(selected_expression_ids),
            "expression_ids": ",".join(str(item_id) for item_id in selected_expression_ids),
            "current_index": 0,
            "done": 0,
            "correct": 0,
            "wrong": 0,
        }
        return RedirectResponse(url=f"/expression-quiz-page?{urlencode(query)}", status_code=303)

    total = len(selected_expression_ids)
    if current_index >= total:
        query = {
            "chapter_id": chapter_id,
            "count": total,
            "done": done,
            "correct": correct,
            "wrong": wrong,
        }
        return RedirectResponse(url=f"/expression-quiz-result?{urlencode(query)}", status_code=303)

    expression = crud.get_expression(db, selected_expression_ids[current_index])
    return templates.TemplateResponse(
        name="expression_quiz.html",
        request=request,
        context={
            "chapter": chapter,
            "expression": expression,
            "count": count,
            "expression_ids": ",".join(str(item_id) for item_id in selected_expression_ids),
            "current_index": current_index,
            "current": current_index + 1,
            "total": total,
            "done": done,
            "correct": correct,
            "wrong": wrong,
            "show_answer": False,
            "user_answer": "",
        }
    )


@app.post("/expression-quiz/check")
def check_expression_answer(
    request: Request,
    expression_id: int = Form(...),
    chapter_id: int = Form(...),
    count: int = Form(10),
    expression_ids: str = Form(...),
    current_index: int = Form(0),
    done: int = Form(0),
    correct: int = Form(0),
    wrong: int = Form(0),
    user_answer: str = Form(...),
    db: Session = Depends(get_db)
):
    expression = crud.get_expression(db, expression_id)
    chapter = crud.get_chapter(db, chapter_id)
    selected_expression_ids = parse_word_ids(expression_ids)

    if expression is None or chapter is None:
        raise HTTPException(status_code=404, detail="Expression or chapter not found")

    return templates.TemplateResponse(
        name="expression_quiz.html",
        request=request,
        context={
            "chapter": chapter,
            "expression": expression,
            "count": count,
            "expression_ids": expression_ids,
            "current_index": current_index,
            "current": current_index + 1,
            "total": len(selected_expression_ids),
            "done": done,
            "correct": correct,
            "wrong": wrong,
            "show_answer": True,
            "user_answer": user_answer,
        }
    )


@app.post("/expression-quiz/grade")
def grade_expression_answer(
    expression_id: int = Form(...),
    chapter_id: int = Form(...),
    count: int = Form(10),
    expression_ids: str = Form(...),
    current_index: int = Form(0),
    done: int = Form(0),
    correct: int = Form(0),
    wrong: int = Form(0),
    is_correct: bool = Form(...),
    db: Session = Depends(get_db)
):
    expression = crud.get_expression(db, expression_id)
    if expression is None:
        raise HTTPException(status_code=404, detail="Expression not found")

    done += 1
    if is_correct:
        correct += 1
        expression.correct_count += 1
        expression.familiarity = clamp_familiarity((expression.familiarity or 0.0) + 0.5)
    else:
        wrong += 1
        expression.wrong_count += 1
        expression.familiarity = clamp_familiarity((expression.familiarity or 0.0) - 0.7)

    db.commit()
    next_index = max(current_index, 0) + 1
    selected_expression_ids = parse_word_ids(expression_ids)

    query = {
        "chapter_id": chapter_id,
        "count": count,
        "done": done,
        "correct": correct,
        "wrong": wrong,
    }
    if next_index >= len(selected_expression_ids):
        return RedirectResponse(url=f"/expression-quiz-result?{urlencode(query)}", status_code=303)

    query.update({
        "expression_ids": expression_ids,
        "current_index": next_index,
    })
    return RedirectResponse(url=f"/expression-quiz-page?{urlencode(query)}", status_code=303)


@app.get("/expression-quiz-result")
def expression_quiz_result_page(
    request: Request,
    chapter_id: int,
    count: int = 10,
    done: int = 0,
    correct: int = 0,
    wrong: int = 0,
    db: Session = Depends(get_db)
):
    chapter = crud.get_chapter(db, chapter_id)
    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    return templates.TemplateResponse(
        name="expression_quiz_result.html",
        request=request,
        context={
            "chapter": chapter,
            "count": count,
            "done": done,
            "correct": correct,
            "wrong": wrong,
        }
    )


@app.post("/backup-db")
def backup_database():
    if not DB_PATH.exists():
        return RedirectResponse(
            url="/?backup_error=db_not_found",
            status_code=303,
        )

    BACKUP_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = BACKUP_DIR / f"vocab_backup_{timestamp}.db"
    shutil.copy2(DB_PATH, backup_path)

    return RedirectResponse(url="/?backup_success=1", status_code=303)


@app.get("/export-words.csv")
def export_words_csv(db: Session = Depends(get_db)):
    words = crud.get_words_for_export(db)
    output = io.StringIO()
    writer = csv.DictWriter(
        output,
        fieldnames=[
            "id",
            "word",
            "chinese_meaning",
            "part_of_speech",
            "phonetic",
            "familiarity",
            "correct_count",
            "wrong_count",
            "book_names",
            "chapter_names",
            "source_url",
            "created_at",
        ],
    )
    writer.writeheader()

    for word in words:
        chapters = word.chapters or []
        book_names = []
        chapter_names = []

        for chapter in chapters:
            if chapter.book and chapter.book.name not in book_names:
                book_names.append(chapter.book.name)
            if chapter.name not in chapter_names:
                chapter_names.append(chapter.name)

        writer.writerow({
            "id": word.id,
            "word": word.word,
            "chinese_meaning": word.chinese_meaning or "",
            "part_of_speech": word.part_of_speech or "",
            "phonetic": word.phonetic or "",
            "familiarity": word.familiarity if word.familiarity is not None else "",
            "correct_count": word.correct_count,
            "wrong_count": word.wrong_count,
            "book_names": ";".join(book_names),
            "chapter_names": ";".join(chapter_names),
            "source_url": word.source_url or "",
            "created_at": word.created_at,
        })

    return Response(
        content=output.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="vocab_words.csv"',
        },
    )


@app.get("/review-logs")
def review_logs_page(
    request: Request
):
    return RedirectResponse(url="/review-sessions", status_code=303)


@app.get("/review-sessions")
def review_sessions_page(
    request: Request,
    db: Session = Depends(get_db)
):
    review_sessions = crud.get_recent_review_sessions(db, limit=50)

    return templates.TemplateResponse(
        name="review_sessions.html",
        request=request,
        context={
            "review_sessions": review_sessions,
        }
    )


@app.get("/review-sessions/{session_id}")
def review_session_detail_page(
    request: Request,
    session_id: int,
    db: Session = Depends(get_db)
):
    review_session = crud.get_review_session(db, session_id)

    if review_session is None:
        raise HTTPException(status_code=404, detail="Review session not found")

    review_logs = crud.get_review_logs_by_session(db, session_id)

    return templates.TemplateResponse(
        name="review_session_detail.html",
        request=request,
        context={
            "review_session": review_session,
            "review_logs": review_logs,
        }
    )


@app.get("/review-stats")
def review_stats_page(
    request: Request,
    db: Session = Depends(get_db)
):
    stats = crud.get_review_stats(db)

    return templates.TemplateResponse(
        name="review_stats.html",
        request=request,
        context={
            "stats": stats,
        }
    )


@app.get("/mixed-quiz-setup")
def mixed_quiz_setup_page(
    request: Request,
    error: Optional[str] = None,
    db: Session = Depends(get_db)
):
    books = crud.get_books(db)

    return templates.TemplateResponse(
        name="mixed_quiz_setup.html",
        request=request,
        context={
            "books": books,
            "error": error,
        }
    )


@app.get("/random-quiz-setup")
def random_quiz_setup_page(
    request: Request,
    error: Optional[str] = None,
):
    return templates.TemplateResponse(
        name="random_quiz_setup.html",
        request=request,
        context={
            "error": error,
        }
    )


@app.post("/random-quiz-start")
def random_quiz_start(
    total_count: int = Form(20),
    random_mode: str = Form("weighted"),
    db: Session = Depends(get_db)
):
    total_count = max(total_count, 1)
    if random_mode not in {"weighted", "pure"}:
        random_mode = "weighted"

    if random_mode == "pure":
        selected_words = crud.get_pure_random_review_words(db, total_count)
        session_mode = "random_pure"
    else:
        selected_words = crud.get_random_review_words(db, total_count)
        session_mode = "random_weighted"

    if not selected_words:
        return RedirectResponse(
            url="/random-quiz-setup?error=no_words",
            status_code=303,
        )

    selected_words = [word for word in selected_words if word.chapters]
    if not selected_words:
        return RedirectResponse(
            url="/random-quiz-setup?error=no_chapter",
            status_code=303,
        )

    selected_word_ids = [word.id for word in selected_words]
    selected_word_ids_text = ",".join(str(word_id) for word_id in selected_word_ids)
    word_id_to_chapter_id = {}

    for word in selected_words:
        if word.chapters:
            word_id_to_chapter_id[word.id] = word.chapters[0].id

    if not word_id_to_chapter_id:
        return RedirectResponse(
            url="/random-quiz-setup?error=no_chapter",
            status_code=303,
        )

    chapter_mix = {
        "word_id_to_chapter_id": {
            str(word_id): chapter_id
            for word_id, chapter_id in word_id_to_chapter_id.items()
        },
    }
    review_session = crud.create_review_session(
        db=db,
        chapter_id=None,
        total_count=len(selected_word_ids),
        selected_word_ids=selected_word_ids_text,
        mode=session_mode,
        chapter_mix=json.dumps(chapter_mix, ensure_ascii=False),
    )
    first_chapter_id = next(
        (
            word_id_to_chapter_id[word_id]
            for word_id in selected_word_ids
            if word_id in word_id_to_chapter_id
        ),
        None,
    )
    if first_chapter_id is None:
        return RedirectResponse(
            url="/random-quiz-setup?error=no_chapter",
            status_code=303,
        )
    query = {
        "chapter_id": first_chapter_id,
        "count": len(selected_word_ids),
        "word_ids": selected_word_ids_text,
        "session_id": review_session.id,
        "current_index": 0,
        "done": 0,
        "correct": 0,
        "wrong": 0,
    }

    return RedirectResponse(url=f"/quiz-page?{urlencode(query)}", status_code=303)


@app.post("/mixed-quiz-start")
async def mixed_quiz_start(
    request: Request,
    db: Session = Depends(get_db)
):
    form = await request.form()
    selected_chapter_ids = []

    for key, value in form.items():
        if not key.startswith("weight_"):
            continue

        try:
            chapter_id = int(key.removeprefix("weight_"))
        except ValueError:
            continue

        try:
            weight = int(float(value or 0))
        except ValueError:
            weight = 0

        if weight > 0:
            selected_chapter_ids.append((chapter_id, weight))

    try:
        total_count = int(form.get("total_count", 20))
    except ValueError:
        total_count = 20
    total_count = max(total_count, 1)

    if not selected_chapter_ids:
        return RedirectResponse(
            url="/mixed-quiz-setup?error=no_valid_chapter",
            status_code=303,
        )

    selected_words, word_id_to_chapter_id, allocations = crud.get_mixed_review_words_by_chapters(
        db,
        selected_chapter_ids,
        total_count,
    )

    if not selected_words:
        return RedirectResponse(
            url="/mixed-quiz-setup?error=no_words",
            status_code=303,
        )

    selected_word_ids = [word.id for word in selected_words]
    selected_word_ids_text = ",".join(str(word_id) for word_id in selected_word_ids)

    for chapter_id, _ratio in selected_chapter_ids:
        crud.apply_unselected_decay(
            db,
            chapter_id,
            selected_word_ids,
            decay_amount=0.1,
        )

    chapter_mix = {
        "sources": allocations,
        "word_id_to_chapter_id": {
            str(word_id): chapter_id
            for word_id, chapter_id in word_id_to_chapter_id.items()
        },
    }
    review_session = crud.create_review_session(
        db=db,
        chapter_id=None,
        total_count=len(selected_word_ids),
        selected_word_ids=selected_word_ids_text,
        mode="mixed",
        chapter_mix=json.dumps(chapter_mix, ensure_ascii=False),
    )
    first_chapter_id = word_id_to_chapter_id.get(selected_word_ids[0], selected_chapter_ids[0][0])
    query = {
        "chapter_id": first_chapter_id,
        "count": len(selected_word_ids),
        "word_ids": selected_word_ids_text,
        "session_id": review_session.id,
        "current_index": 0,
        "done": 0,
        "correct": 0,
        "wrong": 0,
    }

    return RedirectResponse(url=f"/quiz-page?{urlencode(query)}", status_code=303)


@app.post("/books", response_model=schemas.BookRead)
def create_book(book: schemas.BookCreate, db: Session = Depends(get_db)):
    return crud.create_book(db, book)


@app.get("/books", response_model=list[schemas.BookRead])
def read_books(db: Session = Depends(get_db)):
    return crud.get_books(db)


@app.post("/chapters", response_model=schemas.ChapterRead)
def create_chapter(chapter: schemas.ChapterCreate, db: Session = Depends(get_db)):
    db_book = crud.get_book(db, chapter.book_id)

    if db_book is None:
        raise HTTPException(status_code=404, detail="Book not found")

    return crud.create_chapter(db, chapter)


@app.get("/chapters", response_model=list[schemas.ChapterRead])
def read_chapters(db: Session = Depends(get_db)):
    return crud.get_chapters(db)


@app.post("/words", response_model=schemas.WordRead)
def create_word(word: schemas.WordCreate, db: Session = Depends(get_db)):
    if word.chapter_id is not None:
        db_chapter = crud.get_chapter(db, word.chapter_id)
        if db_chapter is None:
            raise HTTPException(status_code=404, detail="Chapter not found")

    return crud.create_word(db, word)


@app.get("/words", response_model=list[schemas.WordRead])
def read_words(db: Session = Depends(get_db)):
    return crud.get_words(db)


@app.get("/words/{word_id}", response_model=schemas.WordRead)
def read_word(word_id: int, db: Session = Depends(get_db)):
    db_word = crud.get_word(db, word_id)

    if db_word is None:
        raise HTTPException(status_code=404, detail="Word not found")

    return db_word


@app.get("/chapters/{chapter_id}/words", response_model=list[schemas.WordRead])
def read_words_by_chapter(chapter_id: int, db: Session = Depends(get_db)):
    words = crud.get_words_by_chapter(db, chapter_id)

    if words is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    return words

@app.get("/review", response_model=list[schemas.WordRead])
def get_review_words(
    chapter_id: int,
    count: int = 10,
    db: Session = Depends(get_db)
):
    words = crud.get_review_words_by_chapter(db, chapter_id, count)

    if words is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    return words


@app.post("/review/answer", response_model=schemas.WordRead)
def submit_review_answer(
    answer: schemas.ReviewAnswer,
    db: Session = Depends(get_db)
):
    word = crud.update_review_result(
        db,
        answer.word_id,
        answer.is_correct
    )

    if word is None:
        raise HTTPException(status_code=404, detail="Word not found")

    return word

@app.post("/review/mixed", response_model=list[schemas.WordRead])
def get_mixed_review_words(
    request: schemas.MixedReviewRequest,
    db: Session = Depends(get_db)
):
    words = crud.get_mixed_review_words(db, request)
    return words
@app.get("/stats/chapters", response_model=list[schemas.ChapterStats])
def read_chapter_stats(db: Session = Depends(get_db)):
    return crud.get_chapter_stats(db)

@app.post("/web/words")
def create_word_from_web(
    word: str = Form(...),
    chinese_meaning: str = Form(""),
    part_of_speech: str = Form(""),
    phonetic: str = Form(""),
    chapter_id: int = Form(...),
    familiarity: float = Form(0.0),
    db: Session = Depends(get_db)
):
    word_data = schemas.WordCreate(
        word=word,
        chinese_meaning=chinese_meaning,
        part_of_speech=part_of_speech,
        phonetic=phonetic,
        source_url="",
        familiarity=familiarity,
        chapter_id=chapter_id,
    )

    crud.create_word(db, word_data)

    return RedirectResponse(url="/", status_code=303)

@app.post("/web/books")
def create_book_from_web(
    name: str = Form(...),
    db: Session = Depends(get_db)
):
    book_data = schemas.BookCreate(name=name)
    crud.create_book(db, book_data)

    return RedirectResponse(url="/", status_code=303)


@app.get("/books/{book_id}/edit")
def edit_book_page(
    request: Request,
    book_id: int,
    redirect_to: str = "/",
    db: Session = Depends(get_db)
):
    book = crud.get_book(db, book_id)

    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")

    return templates.TemplateResponse(
        name="edit_book.html",
        request=request,
        context={
            "book": book,
            "redirect_to": redirect_to,
        }
    )


@app.post("/web/books/update")
def update_book_from_web(
    book_id: int = Form(...),
    name: str = Form(...),
    redirect_to: str = Form("/"),
    db: Session = Depends(get_db)
):
    book_data = schemas.BookCreate(name=name)
    updated_book = crud.update_book(db, book_id, book_data)

    if updated_book is None:
        raise HTTPException(status_code=404, detail="Book not found")

    if redirect_to not in {"/", "/library"}:
        redirect_to = "/"

    return RedirectResponse(url=redirect_to, status_code=303)


@app.post("/web/books/delete")
def delete_book_from_web(
    book_id: int = Form(...),
    redirect_to: str = Form("/"),
    db: Session = Depends(get_db)
):
    deleted_book, delete_error = crud.delete_book_if_empty(db, book_id)

    if delete_error == "not_found":
        raise HTTPException(status_code=404, detail="Book not found")

    if redirect_to not in {"/", "/library"}:
        redirect_to = "/"

    if delete_error == "not_empty":
        return RedirectResponse(
            url=f"{redirect_to}?management_error=book_not_empty",
            status_code=303
        )

    return RedirectResponse(url=redirect_to, status_code=303)


@app.post("/web/chapters")
def create_chapter_from_web(
    name: str = Form(...),
    book_id: int = Form(...),
    db: Session = Depends(get_db)
):
    chapter_data = schemas.ChapterCreate(
        name=name,
        book_id=book_id
    )

    crud.create_chapter(db, chapter_data)

    return RedirectResponse(url="/", status_code=303)


@app.get("/chapters/{chapter_id}/edit")
def edit_chapter_page(
    request: Request,
    chapter_id: int,
    redirect_to: str = "/",
    db: Session = Depends(get_db)
):
    chapter = crud.get_chapter(db, chapter_id)
    books = crud.get_books(db)

    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    return templates.TemplateResponse(
        name="edit_chapter.html",
        request=request,
        context={
            "chapter": chapter,
            "books": books,
            "redirect_to": redirect_to,
        }
    )


@app.post("/web/chapters/update")
def update_chapter_from_web(
    chapter_id: int = Form(...),
    name: str = Form(...),
    book_id: int = Form(...),
    redirect_to: str = Form("/"),
    db: Session = Depends(get_db)
):
    book = crud.get_book(db, book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")

    chapter_data = schemas.ChapterCreate(name=name, book_id=book_id)
    updated_chapter = crud.update_chapter(db, chapter_id, chapter_data)

    if updated_chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    if redirect_to not in {"/", "/library"}:
        redirect_to = "/"

    return RedirectResponse(url=redirect_to, status_code=303)


@app.post("/web/chapters/delete")
def delete_chapter_from_web(
    chapter_id: int = Form(...),
    redirect_to: str = Form("/"),
    db: Session = Depends(get_db)
):
    deleted_chapter, delete_error = crud.delete_chapter_if_empty(db, chapter_id)

    if delete_error == "not_found":
        raise HTTPException(status_code=404, detail="Chapter not found")

    if redirect_to not in {"/", "/library"}:
        redirect_to = "/"

    if delete_error == "not_empty":
        return RedirectResponse(
            url=f"{redirect_to}?management_error=chapter_not_empty",
            status_code=303
        )

    return RedirectResponse(url=redirect_to, status_code=303)


@app.post("/web/quick-add-preview")
def quick_add_word_preview(
    request: Request,
    word: str = Form(...),
    chapter_id: int = Form(...),
    familiarity: float = Form(0.0),
    db: Session = Depends(get_db)
):
    chapter = crud.get_chapter(db, chapter_id)
    chapters = crud.get_chapters(db)

    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    data = lookup_cambridge(word)
    data["familiarity"] = clamp_familiarity(familiarity)
    data["chapter_id"] = chapter_id

    return templates.TemplateResponse(
        name="quick_add_preview.html",
        request=request,
        context={
            "data": data,
            "chapter": chapter,
            "chapters": chapters,
        }
    )


@app.post("/web/quick-add-confirm")
def quick_add_word_confirm(
    word: str = Form(...),
    part_of_speech: str = Form(""),
    chinese_meaning: str = Form(""),
    phonetic: str = Form(""),
    source_url: str = Form(""),
    familiarity: float = Form(0.0),
    chapter_id: int = Form(...),
    db: Session = Depends(get_db)
):
    chapter = crud.get_chapter(db, chapter_id)

    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    word_data = build_word_create_from_form(
        word=word,
        part_of_speech=part_of_speech,
        chinese_meaning=chinese_meaning,
        phonetic=phonetic,
        source_url=source_url,
        familiarity=familiarity,
        chapter_id=chapter_id,
    )

    crud.create_word(db, word_data)

    return RedirectResponse(
        url=f"/?selected_chapter_id={chapter_id}&added=1&skipped=0",
        status_code=303
    )


@app.post("/web/quick-add-word")
def quick_add_word_from_web(
    word: str = Form(...),
    chapter_id: int = Form(...),
    familiarity: float = Form(0.0),
    db: Session = Depends(get_db)
):
    chapter = crud.get_chapter(db, chapter_id)

    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    data = lookup_cambridge(word)

    if not data["chinese_meaning"]:
        return RedirectResponse(
            url=f"/?selected_chapter_id={chapter_id}&error=word_not_found",
            status_code=303
        )

    word_data = schemas.WordCreate(
        word=data["word"],
        part_of_speech=data["part_of_speech"],
        chinese_meaning=data["chinese_meaning"],
        phonetic=data["phonetic"],
        source_url=data["source_url"],
        familiarity=familiarity,
        chapter_id=chapter_id,
    )

    crud.create_word(db, word_data)

    return RedirectResponse(
        url=f"/?selected_chapter_id={chapter_id}",
        status_code=303
    )
@app.delete("/words/{word_id}")
def delete_word(word_id: int, db: Session = Depends(get_db)):
    word = crud.delete_word(db, word_id)

    if word is None:
        raise HTTPException(status_code=404, detail="Word not found")

    return {"message": "Word deleted successfully"}
@app.post("/web/words/delete")
def delete_word_from_web(
    word_id: int = Form(...),
    redirect_to: str = Form("/"),
    db: Session = Depends(get_db)
):
    word = crud.delete_word(db, word_id)

    if word is None:
        raise HTTPException(status_code=404, detail="Word not found")

    if redirect_to not in {"/", "/library"}:
        redirect_to = "/"

    return RedirectResponse(url=redirect_to, status_code=303)


@app.post("/web/batch-add-preview")
def batch_add_words_preview(
    request: Request,
    words_text: str = Form(...),
    chapter_id: int = Form(...),
    familiarity: float = Form(0.0),
    db: Session = Depends(get_db)
):
    chapter = crud.get_chapter(db, chapter_id)
    chapters = crud.get_chapters(db)

    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    rows = []
    for raw_word, word_familiarity in parse_batch_words(words_text, familiarity):
        data = lookup_cambridge(raw_word)
        has_lookup_data = bool(data["chinese_meaning"])
        data["familiarity"] = word_familiarity
        data["chapter_id"] = chapter_id
        data["include"] = has_lookup_data
        rows.append(data)

    return templates.TemplateResponse(
        name="batch_add_preview.html",
        request=request,
        context={
            "rows": rows,
            "chapter": chapter,
            "chapters": chapters,
        }
    )


@app.post("/web/batch-add-confirm")
def batch_add_words_confirm(
    include_row: list[int] = Form(default=[]),
    word: list[str] = Form(default=[]),
    part_of_speech: list[str] = Form(default=[]),
    chinese_meaning: list[str] = Form(default=[]),
    phonetic: list[str] = Form(default=[]),
    source_url: list[str] = Form(default=[]),
    familiarity: list[float] = Form(default=[]),
    chapter_id: list[int] = Form(default=[]),
    db: Session = Depends(get_db)
):
    added_count = 0
    skipped_count = 0
    failed_words = []
    selected_chapter_id = chapter_id[0] if chapter_id else None

    for row_index in include_row:
        if row_index < 0 or row_index >= len(word):
            continue

        clean_word = word[row_index].strip()
        if not clean_word:
            failed_words.append(f"row-{row_index + 1}")
            continue

        row_chapter_id = chapter_id[row_index] if row_index < len(chapter_id) else None
        chapter = crud.get_chapter(db, row_chapter_id) if row_chapter_id is not None else None
        if chapter is None:
            failed_words.append(clean_word)
            continue

        selected_chapter_id = row_chapter_id
        existing_word = crud.get_word_by_text(db, clean_word)
        if existing_word is not None:
            crud.add_word_to_chapter(db, existing_word, chapter)
            skipped_count += 1
            continue

        word_data = build_word_create_from_form(
            word=clean_word,
            part_of_speech=part_of_speech[row_index] if row_index < len(part_of_speech) else "",
            chinese_meaning=chinese_meaning[row_index] if row_index < len(chinese_meaning) else "",
            phonetic=phonetic[row_index] if row_index < len(phonetic) else "",
            source_url=source_url[row_index] if row_index < len(source_url) else "",
            familiarity=familiarity[row_index] if row_index < len(familiarity) else 0,
            chapter_id=row_chapter_id,
        )

        crud.create_word(db, word_data)
        added_count += 1

    failed_text = quote(",".join(failed_words))
    if selected_chapter_id is not None:
        url = (
            f"/?selected_chapter_id={selected_chapter_id}"
            f"&added={added_count}"
            f"&skipped={skipped_count}"
            f"&failed={failed_text}"
        )
    else:
        url = (
            f"/?added={added_count}"
            f"&skipped={skipped_count}"
            f"&failed={failed_text}"
        )

    return RedirectResponse(url=url, status_code=303)


@app.post("/web/batch-add-words")
def batch_add_words_from_web(
    words_text: str = Form(...),
    chapter_id: int = Form(...),
    familiarity: float = Form(0.0),
    db: Session = Depends(get_db)
):
    chapter = crud.get_chapter(db, chapter_id)

    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    parsed_words = parse_batch_words(words_text, familiarity)

    added_count = 0
    skipped_count = 0
    failed_words = []

    for raw_word, word_familiarity in parsed_words:
        existing_word = crud.get_word_by_text(db, raw_word)

        if existing_word is not None:
            crud.add_word_to_chapter(db, existing_word, chapter)
            skipped_count += 1
            continue

        data = lookup_cambridge(raw_word)

        if not data["chinese_meaning"]:
            failed_words.append(raw_word)
            continue

        word_data = schemas.WordCreate(
            word=data["word"],
            part_of_speech=data["part_of_speech"],
            chinese_meaning=data["chinese_meaning"],
            phonetic=data["phonetic"],
            source_url=data["source_url"],
            familiarity=word_familiarity,
            chapter_id=chapter_id,
        )

        crud.create_word(db, word_data)
        added_count += 1

    failed_text = quote(",".join(failed_words))

    return RedirectResponse(
        url=(
            f"/?selected_chapter_id={chapter_id}"
            f"&added={added_count}"
            f"&skipped={skipped_count}"
            f"&failed={failed_text}"
        ),
        status_code=303
    )
@app.get("/words/{word_id}/edit")
def edit_word_page(
    request: Request,
    word_id: int,
    db: Session = Depends(get_db)
):
    word = crud.get_word(db, word_id)
    chapters = crud.get_chapters(db)

    if word is None:
        raise HTTPException(status_code=404, detail="Word not found")

    return templates.TemplateResponse(
        name="edit_word.html",
        request=request,
        context={
            "word": word,
            "chapters": chapters,
        }
    )
@app.post("/web/words/update")
def update_word_from_web(
    word_id: int = Form(...),
    word: str = Form(...),
    chinese_meaning: str = Form(""),
    part_of_speech: str = Form(""),
    phonetic: str = Form(""),
    source_url: str = Form(""),
    chapter_id: int = Form(...),
    familiarity: float = Form(0.0),
    db: Session = Depends(get_db)
):
    word_data = schemas.WordCreate(
        word=word,
        chinese_meaning=chinese_meaning,
        part_of_speech=part_of_speech,
        phonetic=phonetic,
        source_url=source_url,
        familiarity=familiarity,
        chapter_id=chapter_id,
    )

    updated_word = crud.update_word(db, word_id, word_data)

    if updated_word is None:
        raise HTTPException(status_code=404, detail="Word not found")

    return RedirectResponse(url="/", status_code=303)
@app.get("/quiz-page")
def quiz_page(
    request: Request,
    chapter_id: int,
    count: int = 10,
    word_ids: str = "",
    session_id: Optional[int] = None,
    current_index: int = 0,
    done: int = 0,
    correct: int = 0,
    wrong: int = 0,
    db: Session = Depends(get_db)
):
    chapter = crud.get_chapter(db, chapter_id)

    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    review_session = crud.get_review_session(db, session_id) if session_id is not None else None
    word_id_to_chapter_id = {}
    if review_session and review_session.chapter_mix:
        try:
            chapter_mix = json.loads(review_session.chapter_mix)
            word_id_to_chapter_id = chapter_mix.get("word_id_to_chapter_id", {})
        except json.JSONDecodeError:
            word_id_to_chapter_id = {}

    selected_word_ids = parse_word_ids(word_ids)
    is_new_quiz_session = done == 0 and not selected_word_ids and session_id is None

    if not selected_word_ids:
        if review_session is not None:
            selected_word_ids = parse_word_ids(review_session.selected_word_ids or "")

        if not selected_word_ids:
            review_words = crud.get_review_words_by_chapter(db, chapter_id, count)
            if review_words is None:
                raise HTTPException(status_code=404, detail="Chapter not found")
            selected_word_ids = parse_word_ids(
                ",".join(str(word.id) for word in review_words)
            )

        if is_new_quiz_session and selected_word_ids:
            selected_word_ids_text = ",".join(str(word_id) for word_id in selected_word_ids)
            review_session = crud.create_review_session(
                db=db,
                chapter_id=chapter_id,
                total_count=len(selected_word_ids),
                selected_word_ids=selected_word_ids_text,
            )
            crud.apply_unselected_decay(db, chapter_id, selected_word_ids)
            query = {
                "chapter_id": chapter_id,
                "count": count,
                "word_ids": selected_word_ids_text,
                "session_id": review_session.id,
                "current_index": 0,
                "done": 0,
                "correct": 0,
                "wrong": 0,
            }
            return RedirectResponse(url=f"/quiz-page?{urlencode(query)}", status_code=303)

    total = len(selected_word_ids)
    current_index = max(current_index, 0)

    if total > 0 and current_index >= total:
        return templates.TemplateResponse(
            name="quiz_result.html",
            request=request,
            context={
                "chapter": chapter,
                "count": count,
                "total": total,
                "done": done,
                "correct": correct,
                "wrong": wrong,
                "word_ids": ",".join(str(word_id) for word_id in selected_word_ids),
                "session_id": session_id,
                "session_mode": review_session.mode if review_session else "single",
            }
        )

    word = None
    if total > 0:
        word = crud.get_word(db, selected_word_ids[current_index])
        if word is not None:
            source_chapter_id = word_id_to_chapter_id.get(str(word.id), chapter_id)
            source_chapter = crud.get_chapter(db, int(source_chapter_id))
            if source_chapter is not None:
                chapter = source_chapter

    return templates.TemplateResponse(
        name="quiz.html",
        request=request,
        context={
            "word": word,
            "chapter": chapter,
            "count": count,
            "total": total,
            "current_index": current_index,
            "current": current_index + 1,
            "word_ids": ",".join(str(word_id) for word_id in selected_word_ids),
            "session_id": session_id,
            "done": done,
            "correct": correct,
            "wrong": wrong,
            "show_answer": False,
            "user_answer": "",
        }
    )


@app.post("/web/quiz/check")
def check_quiz_answer(
    request: Request,
    word_id: int = Form(...),
    chapter_id: int = Form(...),
    count: int = Form(10),
    word_ids: str = Form(...),
    session_id: Optional[int] = Form(None),
    current_index: int = Form(0),
    done: int = Form(0),
    correct: int = Form(0),
    wrong: int = Form(0),
    user_answer: str = Form(...),
    db: Session = Depends(get_db)
):
    word = crud.get_word(db, word_id)
    chapter = crud.get_chapter(db, chapter_id)
    selected_word_ids = parse_word_ids(word_ids)

    if word is None or chapter is None:
        raise HTTPException(status_code=404, detail="Word or chapter not found")

    return templates.TemplateResponse(
        name="quiz.html",
        request=request,
        context={
            "word": word,
            "chapter": chapter,
            "count": count,
            "total": len(selected_word_ids),
            "current_index": max(current_index, 0),
            "current": max(current_index, 0) + 1,
            "word_ids": word_ids,
            "session_id": session_id,
            "done": done,
            "correct": correct,
            "wrong": wrong,
            "show_answer": True,
            "user_answer": user_answer,
        }
    )


@app.post("/web/quiz/grade")
def grade_quiz_answer(
    word_id: int = Form(...),
    chapter_id: int = Form(...),
    count: int = Form(10),
    word_ids: str = Form(...),
    session_id: Optional[int] = Form(None),
    current_index: int = Form(0),
    done: int = Form(0),
    correct: int = Form(0),
    wrong: int = Form(0),
    user_answer: str = Form(""),
    is_correct: bool = Form(...),
    db: Session = Depends(get_db)
):
    chapter = crud.get_chapter(db, chapter_id)
    word = crud.get_word(db, word_id)
    selected_word_ids = parse_word_ids(word_ids)

    if word is None:
        raise HTTPException(status_code=404, detail="Word not found")

    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    word = crud.update_review_result(db, word_id, is_correct)

    crud.create_review_log(
        db=db,
        word_id=word.id,
        chapter_id=chapter.id,
        user_answer=user_answer,
        correct_answer=word.chinese_meaning or "",
        is_correct=is_correct,
        session_id=session_id,
    )

    done += 1
    if is_correct:
        correct += 1
    else:
        wrong += 1

    next_index = max(current_index, 0) + 1
    query = {
        "chapter_id": chapter_id,
        "count": count,
        "word_ids": word_ids,
        "current_index": next_index,
        "done": done,
        "correct": correct,
        "wrong": wrong,
    }
    if session_id is not None:
        query["session_id"] = session_id

    if next_index >= len(selected_word_ids):
        if session_id is not None:
            crud.complete_review_session(db, session_id, correct, wrong)
        return RedirectResponse(
            url=f"/quiz-result?{urlencode(query)}",
            status_code=303
        )

    return RedirectResponse(
        url=f"/quiz-page?{urlencode(query)}",
        status_code=303
    )


@app.get("/quiz-result")
def quiz_result_page(
    request: Request,
    chapter_id: int,
    count: int = 10,
    word_ids: str = "",
    session_id: Optional[int] = None,
    done: int = 0,
    correct: int = 0,
    wrong: int = 0,
    db: Session = Depends(get_db)
):
    chapter = crud.get_chapter(db, chapter_id)

    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    selected_word_ids = parse_word_ids(word_ids)
    review_session = crud.get_review_session(db, session_id) if session_id is not None else None

    return templates.TemplateResponse(
        name="quiz_result.html",
        request=request,
        context={
            "chapter": chapter,
            "count": count,
            "total": len(selected_word_ids),
            "done": done,
            "correct": correct,
            "wrong": wrong,
            "word_ids": word_ids,
            "session_id": session_id,
            "session_mode": review_session.mode if review_session else "single",
        }
    )
