from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Table
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from .database import Base


word_chapters = Table(
    "word_chapters",
    Base.metadata,
    Column("word_id", Integer, ForeignKey("words.id"), primary_key=True),
    Column("chapter_id", Integer, ForeignKey("chapters.id"), primary_key=True),
)


class Word(Base):
    __tablename__ = "words"

    id = Column(Integer, primary_key=True, index=True)
    word = Column(String, nullable=False, index=True)
    part_of_speech = Column(String, nullable=True)
    definition = Column(Text, nullable=True)
    chinese_meaning = Column(Text, nullable=True)
    example = Column(Text, nullable=True)
    phonetic = Column(String, nullable=True)
    source_url = Column(Text, nullable=True)
    familiarity = Column(Integer, default=0)
    correct_count = Column(Integer, default=0)
    wrong_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    chapters = relationship(
        "Chapter",
        secondary=word_chapters,
        back_populates="words",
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