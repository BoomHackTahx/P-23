from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import get_settings
from app.db import Base

EMBEDDING_DIM = get_settings().embedding_dim


def now() -> datetime:
    return datetime.now(timezone.utc)


class Utilisateur(Base):
    __tablename__ = "utilisateurs"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    mot_de_passe_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="lecteur")  # admin | editeur | lecteur
    langue_interface: Mapped[str] = mapped_column(String(5), default="fr")
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Collection(Base):
    __tablename__ = "collections"

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(200), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    proprietaire_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    publique: Mapped[bool] = mapped_column(Boolean, default=False)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CollectionMembre(Base):
    """Droit de lecture d'un utilisateur sur une collection non publique."""

    __tablename__ = "collection_membres"
    __table_args__ = (UniqueConstraint("collection_id", "utilisateur_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    collection_id: Mapped[int] = mapped_column(ForeignKey("collections.id", ondelete="CASCADE"), index=True)
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    titre: Mapped[str] = mapped_column(String(500))
    source: Mapped[str] = mapped_column(String(50), default="upload")  # upload | url | dossier | connecteur
    url: Mapped[str | None] = mapped_column(Text)
    chemin_fichier: Mapped[str | None] = mapped_column(Text)
    type_fichier: Mapped[str] = mapped_column(String(20))
    langue: Mapped[str | None] = mapped_column(String(10), index=True)
    auteur: Mapped[str | None] = mapped_column(String(255))
    categorie: Mapped[str | None] = mapped_column(String(100), index=True)
    date_creation: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    date_indexation: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hash: Mapped[str] = mapped_column(String(64), index=True)
    statut: Mapped[str] = mapped_column(String(20), default="en_attente")  # en_attente | en_cours | indexe | erreur
    erreur: Mapped[str | None] = mapped_column(Text)
    nb_passages: Mapped[int] = mapped_column(Integer, default=0)
    collection_id: Mapped[int] = mapped_column(ForeignKey("collections.id", ondelete="CASCADE"), index=True)
    cree_par_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    __table_args__ = (UniqueConstraint("collection_id", "hash", name="uq_document_collection_hash"),)

    passages: Mapped[list["Passage"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )
    collection: Mapped[Collection] = relationship()


class Passage(Base):
    __tablename__ = "passages"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    texte: Mapped[str] = mapped_column(Text)
    langue: Mapped[str | None] = mapped_column(String(10), index=True)
    embedding = mapped_column(Vector(EMBEDDING_DIM))
    nb_tokens: Mapped[int] = mapped_column(Integer)
    # Index lexical multilingue (config 'simple' : pas de stemming propre à une langue)
    tsv = mapped_column(TSVECTOR, Computed("to_tsvector('simple', texte)", persisted=True))

    document: Mapped[Document] = relationship(back_populates="passages")


class RequeteLog(Base):
    __tablename__ = "requetes_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    utilisateur_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id", ondelete="SET NULL"))
    texte: Mapped[str] = mapped_column(Text)
    langue_detectee: Mapped[str | None] = mapped_column(String(10))
    mode: Mapped[str] = mapped_column(String(20))
    filtres: Mapped[dict | None] = mapped_column(JSON)
    nb_resultats: Mapped[int] = mapped_column(Integer)
    latence_ms: Mapped[float] = mapped_column(Float)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(primary_key=True)
    requete_id: Mapped[int] = mapped_column(ForeignKey("requetes_log.id", ondelete="CASCADE"), index=True)
    passage_id: Mapped[int] = mapped_column(ForeignKey("passages.id", ondelete="CASCADE"))
    note: Mapped[int] = mapped_column(SmallInteger)  # +1 / -1
    commentaire: Mapped[str | None] = mapped_column(Text)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CleApi(Base):
    __tablename__ = "cles_api"

    id: Mapped[int] = mapped_column(primary_key=True)
    utilisateur_id: Mapped[int] = mapped_column(ForeignKey("utilisateurs.id", ondelete="CASCADE"), index=True)
    nom: Mapped[str] = mapped_column(String(100))
    prefixe: Mapped[str] = mapped_column(String(12), index=True)
    cle_hachee: Mapped[str] = mapped_column(String(64), unique=True)
    quota: Mapped[int] = mapped_column(Integer, default=10000)  # requêtes / jour
    expiration: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoquee: Mapped[bool] = mapped_column(Boolean, default=False)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
