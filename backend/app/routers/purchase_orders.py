"""Purchase Order CRUD routes synced with SQL storage and ChromaDB RAG index."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.deps import get_db, get_rag_store
from app.models import POLineItem, PurchaseOrder
from app.schemas import PurchaseOrderCreate, PurchaseOrderOut
from app.services.rag_store import ChromaRAGStore

router = APIRouter(prefix="/api/v1/purchase-orders", tags=["Purchase Orders"])


@router.get("", response_model=list[PurchaseOrderOut])
def list_purchase_orders(db: Session = Depends(get_db)) -> list[PurchaseOrderOut]:
    """List all purchase orders with their line items."""
    stmt = select(PurchaseOrder).order_by(desc(PurchaseOrder.id))
    orders = db.execute(stmt).scalars().all()
    return [PurchaseOrderOut.model_validate(po) for po in orders]


@router.get("/{po_id}", response_model=PurchaseOrderOut)
def get_purchase_order(po_id: int, db: Session = Depends(get_db)) -> PurchaseOrderOut:
    """Retrieve a single purchase order by numeric ID."""
    po = db.get(PurchaseOrder, po_id)
    if po is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Purchase order {po_id} not found.",
        )
    return PurchaseOrderOut.model_validate(po)


@router.post("", response_model=PurchaseOrderOut, status_code=status.HTTP_201_CREATED)
def create_purchase_order(
    payload: PurchaseOrderCreate,
    db: Session = Depends(get_db),
    rag: ChromaRAGStore = Depends(get_rag_store),
) -> PurchaseOrderOut:
    """Create a new purchase order and index it in ChromaDB for RAG matching."""
    existing = db.execute(
        select(PurchaseOrder).where(
            func.lower(PurchaseOrder.po_number) == payload.po_number.strip().lower()
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Purchase order '{payload.po_number}' already exists.",
        )

    line_models: list[POLineItem] = []
    computed_subtotal = 0.0
    for item in payload.line_items:
        line_total = (
            round(item.line_total, 2)
            if item.line_total is not None
            else round(item.quantity * item.unit_price, 2)
        )
        computed_subtotal += line_total
        line_models.append(
            POLineItem(
                sku=item.sku,
                description=item.description,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=line_total,
            )
        )

    subtotal = round(computed_subtotal, 2)
    if payload.tax_amount is not None:
        tax_amount = round(payload.tax_amount, 2)
    elif payload.tax_rate is not None:
        tax_amount = round(subtotal * payload.tax_rate, 2)
    else:
        tax_amount = round(subtotal * 0.08, 2)

    total_amount = round(subtotal + tax_amount, 2)

    po = PurchaseOrder(
        po_number=payload.po_number.strip(),
        vendor_name=payload.vendor_name.strip(),
        vendor_tax_id=payload.vendor_tax_id,
        currency=payload.currency.upper(),
        issue_date=payload.issue_date,
        expected_delivery_date=payload.expected_delivery_date,
        subtotal=subtotal,
        tax_amount=tax_amount,
        total_amount=total_amount,
        status=payload.status,
        notes=payload.notes,
        line_items=line_models,
    )
    db.add(po)
    db.commit()
    db.refresh(po)
    rag.upsert_purchase_order(po)
    return PurchaseOrderOut.model_validate(po)


@router.delete("/{po_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_purchase_order(
    po_id: int,
    db: Session = Depends(get_db),
    rag: ChromaRAGStore = Depends(get_rag_store),
) -> None:
    """Delete a purchase order and remove it from ChromaDB."""
    po = db.get(PurchaseOrder, po_id)
    if po is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Purchase order {po_id} not found.",
        )
    po_number = po.po_number
    db.delete(po)
    db.commit()
    rag.delete_purchase_order(po_number)
