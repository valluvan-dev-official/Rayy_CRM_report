from dataclasses import dataclass

from reports.dto._util import lookup_name


@dataclass(frozen=True)
class ProductDTO:
    id: str
    name: str
    category: str | None
    price: float | None
    owner: str | None
    created_at: str | None
    updated_at: str | None


def normalize_product(raw: dict) -> ProductDTO:
    return ProductDTO(
        id=str(raw.get("id")),
        name=raw.get("Product_Name") or "",
        category=raw.get("Product_Category"),
        price=raw.get("Unit_Price"),
        owner=lookup_name(raw, "Owner"),
        created_at=raw.get("Created_Time"),
        updated_at=raw.get("Modified_Time"),
    )
