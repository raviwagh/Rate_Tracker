from dataclasses import dataclass
from typing import Optional
from datetime import date

@dataclass
class HistoryRecord:
    record_id: str
    record_date: date
    category: Optional[str]
    company: Optional[str]
    sku: str
    rate: float
    comment: Optional[str] = None

@dataclass
class BatchRecord:
    batch_id: str
    sku: str
    quantity: float
    exp_date: Optional[date] = None