from collections import Counter
from dataclasses import asdict

from reports.dto.dashboard import CrmDashboardDTO, SalesDashboardDTO
from reports.services.report_service import ReportService


class DashboardService:
    """Aggregates normalized report data into summary dashboards for BI consumption."""

    def __init__(self, report_service: ReportService | None = None):
        self._report_service = report_service or ReportService()

    def get_sales_dashboard(self) -> tuple[dict, bool]:
        deals, cached = self._report_service.get_deals()

        total_amount = 0.0
        amount_by_stage: Counter = Counter()
        won_deals = 0
        lost_deals = 0

        for deal in deals:
            amount = deal.get("amount") or 0
            stage = deal.get("stage") or "Unknown"
            total_amount += amount
            amount_by_stage[stage] += amount

            stage_lower = stage.lower()
            if "won" in stage_lower:
                won_deals += 1
            elif "lost" in stage_lower:
                lost_deals += 1

        dto = SalesDashboardDTO(
            total_deals=len(deals),
            total_amount=round(total_amount, 2),
            open_deals=len(deals) - won_deals - lost_deals,
            won_deals=won_deals,
            lost_deals=lost_deals,
            amount_by_stage=dict(amount_by_stage),
        )
        return asdict(dto), cached

    def get_crm_dashboard(self) -> tuple[dict, bool]:
        leads, leads_cached = self._report_service.get_leads()
        contacts, contacts_cached = self._report_service.get_contacts()
        accounts, accounts_cached = self._report_service.get_accounts()

        leads_by_status: Counter = Counter()
        for lead in leads:
            leads_by_status[lead.get("status") or "Unknown"] += 1

        dto = CrmDashboardDTO(
            total_leads=len(leads),
            total_contacts=len(contacts),
            total_accounts=len(accounts),
            leads_by_status=dict(leads_by_status),
        )
        all_cached = leads_cached and contacts_cached and accounts_cached
        return asdict(dto), all_cached
