from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import Document


def get_documents(
    db: Session,
    owner_id: UUID,
    skip: int = 0,
    limit: int = 100,
) -> list[Document]:
    statement = (
        select(Document)
        .where(Document.owner_id == owner_id)
        .offset(skip)
        .limit(limit)
        .order_by(Document.created_at.desc(), Document.id.desc())
    )
    return list(db.scalars(statement).all())


def get_document_by_id(db: Session, owner_id: UUID, doc_id: UUID) -> Document | None:
    statement = select(Document).where(Document.id == doc_id, Document.owner_id == owner_id)
    return db.scalar(statement)


def create_document(
    db: Session,
    owner_id: UUID,
    name: str,
    file_path: str,
    mime_type: str | None = None,
) -> Document:
    document = Document(
        owner_id=owner_id,
        name=name,
        file_path=file_path,
        mime_type=mime_type,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def delete_document(db: Session, document: Document) -> None:
    db.delete(document)
    db.commit()
