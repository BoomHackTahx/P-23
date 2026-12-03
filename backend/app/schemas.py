from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Role = Literal["admin", "editeur", "lecteur"]


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Role
    email: str


class UserIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    role: Role = "lecteur"
    langue_interface: str = "fr"


class UserUpdate(BaseModel):
    role: Role | None = None
    actif: bool | None = None
    password: str | None = Field(default=None, min_length=8)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    role: str
    langue_interface: str
    actif: bool
    cree_le: datetime


class CollectionIn(BaseModel):
    nom: str = Field(min_length=1, max_length=200)
    description: str | None = None
    publique: bool = False


class CollectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nom: str
    description: str | None
    publique: bool
    proprietaire_id: int | None
    nb_documents: int = 0


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    titre: str
    source: str
    url: str | None
    type_fichier: str
    langue: str | None
    auteur: str | None
    categorie: str | None
    date_creation: datetime | None
    date_indexation: datetime | None
    statut: str
    erreur: str | None
    nb_passages: int
    collection_id: int
    cree_le: datetime


class DocumentUrlIn(BaseModel):
    url: str
    collection_id: int | None = None
    categorie: str | None = None


class SearchFiltersIn(BaseModel):
    langues: list[str] | None = None
    categories: list[str] | None = None
    sources: list[str] | None = None
    types_fichier: list[str] | None = None
    collection_ids: list[int] | None = None
    date_min: datetime | None = None
    date_max: datetime | None = None


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    mode: Literal["semantic", "lexical", "hybrid"] = "hybrid"
    filters: SearchFiltersIn = SearchFiltersIn()
    top_k: int = Field(default=10, ge=1, le=50)
    rerank: bool | None = None
    group_by_document: bool = True


class SearchResult(BaseModel):
    passage_id: int
    document_id: int
    titre: str
    extrait: str
    langue: str | None
    type_fichier: str
    categorie: str | None
    source: str
    url: str | None
    lien: str
    score: float
    rang_semantique: int | None
    rang_lexical: int | None
    score_rerank: float | None


class SearchOut(BaseModel):
    requete_id: int
    query: str
    langue_detectee: str | None
    mode: str
    latence_ms: float
    correction: str | None
    resultats: list[SearchResult]
    facettes: dict


class FeedbackIn(BaseModel):
    requete_id: int
    passage_id: int
    note: Literal[1, -1]
    commentaire: str | None = Field(default=None, max_length=2000)


class ApiKeyIn(BaseModel):
    nom: str = Field(min_length=1, max_length=100)
    quota: int = Field(default=10000, ge=1)
    expiration: datetime | None = None


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nom: str
    prefixe: str
    quota: int
    expiration: datetime | None
    revoquee: bool
    cree_le: datetime


class ApiKeyCreated(ApiKeyOut):
    cle: str


class ReindexIn(BaseModel):
    document_ids: list[int] | None = None
    collection_id: int | None = None
    only_errors: bool = False


class MemberIn(BaseModel):
    utilisateur_id: int
