from sqlalchemy.orm import Session
from fastapi import FastAPI, Depends, HTTPException, Request, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from .dictionary import lookup_cambridge
from typing import Optional
from urllib.parse import quote
from . import models, schemas, crud
from .database import engine, get_db

models.Base.metadata.create_all(bind=engine)

app = FastAPI()
templates = Jinja2Templates(directory="app/templates")

@app.get("/")
def home(
    request: Request,
    selected_chapter_id: Optional[int] = None,
    error: Optional[str] = None,
    added: Optional[int] = None,
    skipped: Optional[int] = None,
    failed: Optional[str] = None,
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
            "added": added,
            "skipped": skipped,
            "failed": failed,
        }
    )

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
    definition: str = Form(""),
    example: str = Form(""),
    phonetic: str = Form(""),
    chapter_id: int = Form(...),
    familiarity: int = Form(0),
    db: Session = Depends(get_db)
):
    word_data = schemas.WordCreate(
        word=word,
        chinese_meaning=chinese_meaning,
        part_of_speech=part_of_speech,
        definition=definition,
        example=example,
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

@app.post("/web/quick-add-word")
def quick_add_word_from_web(
    word: str = Form(...),
    chapter_id: int = Form(...),
    familiarity: int = Form(0),
    db: Session = Depends(get_db)
):
    chapter = crud.get_chapter(db, chapter_id)

    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    data = lookup_cambridge(word)

    # 如果查不到主要資料，就不要存進資料庫
    if not data["definition"] and not data["chinese_meaning"]:
        return RedirectResponse(
            url=f"/?selected_chapter_id={chapter_id}&error=word_not_found",
            status_code=303
        )

    word_data = schemas.WordCreate(
        word=data["word"],
        part_of_speech=data["part_of_speech"],
        definition=data["definition"],
        chinese_meaning=data["chinese_meaning"],
        example=data["example"],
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
    db: Session = Depends(get_db)
):
    word = crud.delete_word(db, word_id)

    if word is None:
        raise HTTPException(status_code=404, detail="Word not found")

    return RedirectResponse(url="/", status_code=303)
@app.post("/web/batch-add-words")
def batch_add_words_from_web(
    words_text: str = Form(...),
    chapter_id: int = Form(...),
    familiarity: int = Form(0),
    db: Session = Depends(get_db)
):
    chapter = crud.get_chapter(db, chapter_id)

    if chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    raw_words = []
    for line in words_text.replace(",", "\n").splitlines():
        clean = line.strip()
        if clean:
            raw_words.append(clean)

    added_count = 0
    skipped_count = 0
    failed_words = []

    for raw_word in raw_words:
        existing_word = crud.get_word_by_text(db, raw_word)

        if existing_word is not None:
            crud.add_word_to_chapter(db, existing_word, chapter)
            skipped_count += 1
            continue

        data = lookup_cambridge(raw_word)

        if not data["definition"] and not data["chinese_meaning"]:
            failed_words.append(raw_word)
            continue

        word_data = schemas.WordCreate(
            word=data["word"],
            part_of_speech=data["part_of_speech"],
            definition=data["definition"],
            chinese_meaning=data["chinese_meaning"],
            example=data["example"],
            phonetic=data["phonetic"],
            source_url=data["source_url"],
            familiarity=familiarity,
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
    definition: str = Form(""),
    example: str = Form(""),
    phonetic: str = Form(""),
    source_url: str = Form(""),
    chapter_id: int = Form(...),
    familiarity: int = Form(0),
    db: Session = Depends(get_db)
):
    word_data = schemas.WordCreate(
        word=word,
        chinese_meaning=chinese_meaning,
        part_of_speech=part_of_speech,
        definition=definition,
        example=example,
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
    db: Session = Depends(get_db)
):
    words = crud.get_review_words_by_chapter(db, chapter_id, count)
    chapter = crud.get_chapter(db, chapter_id)

    if words is None or chapter is None:
        raise HTTPException(status_code=404, detail="Chapter not found")

    return templates.TemplateResponse(
        name="quiz.html",
        request=request,
        context={
            "words": words,
            "chapter": chapter,
            "count": count,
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
    user_answer: str = Form(...),
    db: Session = Depends(get_db)
):
    word = crud.get_word(db, word_id)
    chapter = crud.get_chapter(db, chapter_id)

    if word is None or chapter is None:
        raise HTTPException(status_code=404, detail="Word or chapter not found")

    return templates.TemplateResponse(
        name="quiz.html",
        request=request,
        context={
            "words": [word],
            "chapter": chapter,
            "count": count,
            "show_answer": True,
            "user_answer": user_answer,
        }
    )


@app.post("/web/quiz/grade")
def grade_quiz_answer(
    word_id: int = Form(...),
    chapter_id: int = Form(...),
    count: int = Form(10),
    is_correct: bool = Form(...),
    db: Session = Depends(get_db)
):
    word = crud.update_review_result(db, word_id, is_correct)

    if word is None:
        raise HTTPException(status_code=404, detail="Word not found")

    return RedirectResponse(
        url=f"/quiz-page?chapter_id={chapter_id}&count={count}",
        status_code=303
    )
