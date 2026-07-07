from dataclasses import dataclass, field


@dataclass(frozen=True)
class SalesDashboardDTO:
    total_deals: int
    total_amount: float
    open_deals: int
    won_deals: int
    lost_deals: int
    amount_by_stage: dict = field(default_factory=dict)


@dataclass(frozen=True)
class CrmDashboardDTO:
    total_leads: int
    total_contacts: int
    total_accounts: int
    leads_by_status: dict = field(default_factory=dict)
