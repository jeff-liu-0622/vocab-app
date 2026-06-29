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
    definition: Optional[str] = None
    chinese_meaning: Optional[str] = None
    example: Optional[str] = None
    phonetic: Optional[str] = None
    source_url: Optional[str] = None
    familiarity: int = 0
    chapter_id: Optional[int] = None


class WordRead(BaseModel):
    id: int
    word: str
    part_of_speech: Optional[str]
    definition: Optional[str]
    chinese_meaning: Optional[str]
    example: Optional[str]
    phonetic: Optional[str]
    source_url: Optional[str]
    familiarity: int
    correct_count: int
    wrong_count: int
    created_at: datetime
    chapters: list[ChapterRead] = []

    class Config:
        from_attributes = True

class ReviewAnswer(BaseModel):
    word_id: int
    is_correct: bool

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