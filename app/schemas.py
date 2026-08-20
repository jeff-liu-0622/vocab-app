from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class BookCreate(BaseModel):
    name: str


class BookRead(BaseModel):
    id: int
    name: str

    class Config:
        from_attributes = True


class ChapterCreate(BaseModel):
    name: str
    book_id: int


class ChapterRead(BaseModel):
    id: int
    name: str
    book_id: int

    class Config:
        from_attributes = True


class WordCreate(BaseModel):
    word: str
    part_of_speech: Optional[str] = None
    chinese_meaning: Optional[str] = None
    phonetic: Optional[str] = None
    source_url: Optional[str] = None
    familiarity: float = 0.0
    chapter_id: Optional[int] = None


class WordRead(BaseModel):
    id: int
    word: str
    part_of_speech: Optional[str]
    chinese_meaning: Optional[str]
    phonetic: Optional[str]
    source_url: Optional[str]
    familiarity: float
    correct_count: int
    wrong_count: int
    created_at: datetime
    chapters: list[ChapterRead] = []

    class Config:
        from_attributes = True


class ExpressionCreate(BaseModel):
    expression: str
    prompt_text: str
    answer: str
    chinese_meaning: Optional[str] = None
    note: Optional[str] = None
    familiarity: float = 0.0
    chapter_id: Optional[int] = None


class ExpressionRead(BaseModel):
    id: int
    expression: str
    prompt_text: str
    answer: str
    chinese_meaning: Optional[str]
    note: Optional[str]
    familiarity: float
    correct_count: int
    wrong_count: int
    created_at: datetime
    chapters: list[ChapterRead] = []

    class Config:
        from_attributes = True


class ReviewAnswer(BaseModel):
    word_id: int
    is_correct: bool


class ReviewLogRead(BaseModel):
    id: int
    session_id: Optional[int]
    word_id: int
    chapter_id: int
    user_answer: Optional[str]
    correct_answer: Optional[str]
    is_correct: bool
    reviewed_at: datetime

    class Config:
        from_attributes = True


class ReviewSessionRead(BaseModel):
    id: int
    chapter_id: Optional[int]
    mode: str
    started_at: datetime
    completed_at: Optional[datetime]
    total_count: int
    correct_count: int
    wrong_count: int
    selected_word_ids: Optional[str]
    chapter_mix: Optional[str]

    class Config:
        from_attributes = True


class MixedReviewSource(BaseModel):
    chapter_id: int
    ratio: int


class MixedReviewRequest(BaseModel):
    total_count: int
    sources: list[MixedReviewSource]

class ChapterStats(BaseModel):
    chapter_id: int
    chapter_name: str
    book_name: str
    word_count: int
    average_familiarity: float
    weak_word_count: int
    weak_ratio: float
