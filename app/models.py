from sqlalchemy import Boolean, Column, Float, Integer, String, Text, DateTime, ForeignKey, Table
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from .database import Base


word_chapters = Table(
    "word_chapters",
    Base.metadata,
    Column("word_id", Integer, ForeignKey("words.id"), primary_key=True),
    Column("chapter_id", Integer, ForeignKey("chapters.id"), primary_key=True),
)


expression_chapters = Table(
    "expression_chapters",
    Base.metadata,
    Column("expression_id", Integer, ForeignKey("expressions.id"), primary_key=True),
    Column("chapter_id", Integer, ForeignKey("chapters.id"), primary_key=True),
)


class Word(Base):
    __tablename__ = "words"

    id = Column(Integer, primary_key=True, index=True)
    word = Column(String, nullable=False, index=True)
    part_of_speech = Column(String, nullable=True)
    chinese_meaning = Column(Text, nullable=True)
    phonetic = Column(String, nullable=True)
    source_url = Column(Text, nullable=True)
    familiarity = Column(Float, default=0.0)
    correct_count = Column(Integer, default=0)
    wrong_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    chapters = relationship(
        "Chapter",
        secondary=word_chapters,
        back_populates="words",
    )
    review_logs = relationship("ReviewLog", back_populates="word")


class Expression(Base):
    __tablename__ = "expressions"

    id = Column(Integer, primary_key=True, index=True)
    expression = Column(String, nullable=False, index=True)
    prompt_text = Column(Text, nullable=False)
    answer = Column(String, nullable=False)
    chinese_meaning = Column(Text, nullable=True)
    note = Column(Text, nullable=True)
    familiarity = Column(Float, default=0.0)
    correct_count = Column(Integer, default=0)
    wrong_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    chapters = relationship(
        "Chapter",
        secondary=expression_chapters,
        back_populates="expressions",
    )


class Book(Base):
    __tablename__ = "books"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True)

    chapters = relationship("Chapter", back_populates="book")


class Chapter(Base):
    __tablename__ = "chapters"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)

    book_id = Column(Integer, ForeignKey("books.id"), nullable=False)
    book = relationship("Book", back_populates="chapters")

    words = relationship(
        "Word",
        secondary=word_chapters,
        back_populates="chapters",
    )
    expressions = relationship(
        "Expression",
        secondary=expression_chapters,
        back_populates="chapters",
    )
    review_logs = relationship("ReviewLog", back_populates="chapter")
    review_sessions = relationship("ReviewSession", back_populates="chapter")


class ReviewSession(Base):
    __tablename__ = "review_sessions"

    id = Column(Integer, primary_key=True, index=True)
    chapter_id = Column(Integer, ForeignKey("chapters.id"), nullable=True)
    mode = Column(String, default="single")
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)
    total_count = Column(Integer, default=0)
    correct_count = Column(Integer, default=0)
    wrong_count = Column(Integer, default=0)
    selected_word_ids = Column(Text, nullable=True)
    chapter_mix = Column(Text, nullable=True)

    chapter = relationship("Chapter", back_populates="review_sessions")
    logs = relationship("ReviewLog", back_populates="session")


class ReviewLog(Base):
    __tablename__ = "review_logs"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("review_sessions.id"), nullable=True)
    word_id = Column(Integer, ForeignKey("words.id"), nullable=False)
    chapter_id = Column(Integer, ForeignKey("chapters.id"), nullable=False)
    user_answer = Column(Text, nullable=True)
    correct_answer = Column(Text, nullable=True)
    is_correct = Column(Boolean, nullable=False)
    reviewed_at = Column(DateTime(timezone=True), server_default=func.now())

    word = relationship("Word", back_populates="review_logs")
    chapter = relationship("Chapter", back_populates="review_logs")
    session = relationship("ReviewSession", back_populates="logs")
