"""ChromaDB vector store for RAG over purchase orders, accounting policies, and invoices."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import chromadb
import numpy as np
from chromadb.api import ClientAPI
from chromadb.api.types import Embeddable, EmbeddingFunction, Embeddings, Metadata

from app.schemas import RAGSearchHit

if TYPE_CHECKING:
    from app.models import PurchaseOrder


_TOKEN_RE = re.compile(r"[a-z0-9]+")


class DeterministicSemanticEmbedding(EmbeddingFunction[Embeddable]):
    """Lightweight deterministic 384-dim embedding function for offline-safe ChromaDB RAG."""

    DIMENSIONS = 384

    def __init__(self) -> None:
        pass

    @staticmethod
    def name() -> str:
        """Return unique identifier for this embedding function."""
        return "deterministic_semantic_384"

    def get_config(self) -> dict[str, Any]:
        """Return serializable embedding configuration."""
        return {"dimensions": self.DIMENSIONS}

    @classmethod
    def build_from_config(cls, config: dict[str, Any]) -> DeterministicSemanticEmbedding:
        """Reconstruct embedding function from saved ChromaDB configuration."""
        return cls()

    def __call__(self, input: Embeddable) -> Embeddings:  # noqa: A002
        vectors: Embeddings = []
        for item in input:
            text = item if isinstance(item, str) else str(item)
            vec = [0.0] * self.DIMENSIONS
            lowered = text.lower()
            tokens = _TOKEN_RE.findall(lowered)

            # Word unigrams and bigrams
            features: list[tuple[str, float]] = [(tok, 1.5) for tok in tokens]
            for i in range(len(tokens) - 1):
                features.append((f"{tokens[i]}_{tokens[i + 1]}", 1.2))

            # Character trigrams for vendor name / PO number fuzzy resilience
            compact = re.sub(r"\s+", " ", lowered).strip()
            for i in range(max(0, len(compact) - 2)):
                features.append((f"c3:{compact[i : i + 3]}", 0.4))

            for feat, weight in features:
                digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
                idx = int.from_bytes(digest[:4], "little") % self.DIMENSIONS
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += sign * weight

            arr = np.asarray(vec, dtype=np.float32)
            norm = float(np.linalg.norm(arr))
            if norm > 0.0:
                arr = arr / norm
            vectors.append(arr)
        return vectors


class ChromaRAGStore:
    """Manages ChromaDB collections for PO lookup, accounting policies, and invoice history."""

    PO_COLLECTION = "purchase_orders"
    POLICY_COLLECTION = "vendor_policies"
    INVOICE_COLLECTION = "processed_invoices"

    def __init__(self, persist_dir: str | None = None, *, in_memory: bool = False) -> None:
        self._embedding_fn = DeterministicSemanticEmbedding()
        self._client: ClientAPI
        if in_memory or not persist_dir:
            self._client = chromadb.EphemeralClient()
        else:
            Path(persist_dir).mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=persist_dir)

        self._collections = {
            self.PO_COLLECTION: self._client.get_or_create_collection(
                name=self.PO_COLLECTION,
                embedding_function=self._embedding_fn,
                metadata={"hnsw:space": "cosine"},
            ),
            self.POLICY_COLLECTION: self._client.get_or_create_collection(
                name=self.POLICY_COLLECTION,
                embedding_function=self._embedding_fn,
                metadata={"hnsw:space": "cosine"},
            ),
            self.INVOICE_COLLECTION: self._client.get_or_create_collection(
                name=self.INVOICE_COLLECTION,
                embedding_function=self._embedding_fn,
                metadata={"hnsw:space": "cosine"},
            ),
        }

    def upsert_purchase_order(self, po: PurchaseOrder) -> None:
        """Index or update a Purchase Order document in ChromaDB."""
        items_text = "; ".join(
            f"{item.sku or 'NO-SKU'} {item.description} (qty={item.quantity}, unit={item.unit_price:.2f}, total={item.line_total:.2f})"
            for item in po.line_items
        )
        doc = (
            f"Purchase Order {po.po_number} | Vendor: {po.vendor_name} | "
            f"Issue Date: {po.issue_date} | Currency: {po.currency} | "
            f"Subtotal: {po.subtotal:.2f} | Tax: {po.tax_amount:.2f} | Total: {po.total_amount:.2f} | "
            f"Items: {items_text}"
        )
        metadata: dict[str, str | int | float | bool] = {
            "po_id": po.id,
            "po_number": po.po_number,
            "vendor_name": po.vendor_name,
            "total_amount": float(po.total_amount),
            "currency": po.currency,
            "status": po.status,
        }
        self._collections[self.PO_COLLECTION].upsert(
            ids=[f"po-{po.po_number}"],
            documents=[doc],
            metadatas=[metadata],
        )

    def delete_purchase_order(self, po_number: str) -> None:
        """Remove a Purchase Order from ChromaDB if it exists."""
        self._collections[self.PO_COLLECTION].delete(ids=[f"po-{po_number}"])

    def seed_policies(self, policies: list[dict[str, str]]) -> None:
        """Upsert standard accounting & discrepancy validation policies into ChromaDB."""
        if not policies:
            return
        ids = [p["id"] for p in policies]
        documents = [f"{p['title']}: {p['rule']}" for p in policies]
        metadatas: list[Metadata] = [
            {"policy_id": p["id"], "title": p["title"], "category": p["category"]}
            for p in policies
        ]
        self._collections[self.POLICY_COLLECTION].upsert(
            ids=ids,
            documents=documents,
            metadatas=metadatas,
        )

    def upsert_invoice_summary(
        self,
        *,
        invoice_id: str,
        vendor_name: str,
        invoice_number: str,
        po_number: str,
        total_amount: float | None,
        status: str,
        summary: str,
    ) -> None:
        """Index a processed invoice into ChromaDB for duplicate & anomaly search."""
        total_str = f"{total_amount:.2f}" if total_amount is not None else "unknown"
        doc = (
            f"Invoice {invoice_number} from {vendor_name} | PO: {po_number} | "
            f"Total: {total_str} | Status: {status} | {summary}"
        )
        metadata: dict[str, str | int | float | bool] = {
            "invoice_id": invoice_id,
            "vendor_name": vendor_name,
            "invoice_number": invoice_number,
            "po_number": po_number,
            "status": status,
        }
        self._collections[self.INVOICE_COLLECTION].upsert(
            ids=[f"inv-{invoice_id}"],
            documents=[doc],
            metadatas=[metadata],
        )

    def search(self, collection_name: str, query: str, top_k: int = 3) -> list[RAGSearchHit]:
        """Run semantic vector search against one of the ChromaDB collections."""
        collection = self._collections.get(collection_name)
        if collection is None:
            raise ValueError(f"Unknown ChromaDB collection: {collection_name}")

        total_docs = collection.count()
        if total_docs == 0:
            return []

        n_results = min(top_k, total_docs)
        raw = collection.query(query_texts=[query], n_results=n_results)

        ids_list = raw.get("ids") or [[]]
        docs_list = raw.get("documents") or [[]]
        metas_list = raw.get("metadatas") or [[]]
        dists_list = raw.get("distances") or [[]]

        hits: list[RAGSearchHit] = []
        for idx, doc_id in enumerate(ids_list[0]):
            doc = docs_list[0][idx] if idx < len(docs_list[0]) else ""
            raw_meta = metas_list[0][idx] if idx < len(metas_list[0]) and metas_list[0][idx] else {}
            meta = cast(dict[str, str | int | float | bool], dict(raw_meta))
            dist = (
                float(dists_list[0][idx])
                if dists_list and dists_list[0] and idx < len(dists_list[0])
                else None
            )
            hits.append(RAGSearchHit(id=doc_id, document=doc, metadata=meta, distance=dist))
        return hits

    def collection_counts(self) -> dict[str, int]:
        """Return document counts for all managed ChromaDB collections."""
        return {name: col.count() for name, col in self._collections.items()}
