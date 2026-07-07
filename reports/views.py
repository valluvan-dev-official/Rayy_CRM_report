from drf_spectacular.utils import extend_schema
from rest_framework.views import APIView

from core.responses import envelope
from reports.serializers import (
    AccountSerializer,
    ContactSerializer,
    CrmDashboardSerializer,
    DealSerializer,
    InvoiceSerializer,
    LeadSerializer,
    ProductSerializer,
    SalesDashboardSerializer,
    TaskSerializer,
    UserSerializer,
)
from reports.services.dashboard_service import DashboardService
from reports.services.report_service import ReportService


class BaseReportView(APIView):
    """
    Shared base for every /api/reports/* module endpoint. Contains zero
    business logic — it delegates entirely to ReportService and wraps the
    result in the standard response envelope.
    """

    throttle_scope = "reports"
    service_method_name: str = ""
    output_serializer_class = None

    def get(self, request, *args, **kwargs):
        service = ReportService()
        records, cached = getattr(service, self.service_method_name)()
        serializer = self.output_serializer_class(records, many=True)
        return envelope(serializer.data, cached=cached)


class LeadsView(BaseReportView):
    service_method_name = "get_leads"
    output_serializer_class = LeadSerializer

    @extend_schema(responses=LeadSerializer(many=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class ContactsView(BaseReportView):
    service_method_name = "get_contacts"
    output_serializer_class = ContactSerializer

    @extend_schema(responses=ContactSerializer(many=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class DealsView(BaseReportView):
    service_method_name = "get_deals"
    output_serializer_class = DealSerializer

    @extend_schema(responses=DealSerializer(many=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class AccountsView(BaseReportView):
    service_method_name = "get_accounts"
    output_serializer_class = AccountSerializer

    @extend_schema(responses=AccountSerializer(many=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class UsersView(BaseReportView):
    service_method_name = "get_users"
    output_serializer_class = UserSerializer

    @extend_schema(responses=UserSerializer(many=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class ProductsView(BaseReportView):
    service_method_name = "get_products"
    output_serializer_class = ProductSerializer

    @extend_schema(responses=ProductSerializer(many=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class TasksView(BaseReportView):
    service_method_name = "get_tasks"
    output_serializer_class = TaskSerializer

    @extend_schema(responses=TaskSerializer(many=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class InvoicesView(BaseReportView):
    service_method_name = "get_invoices"
    output_serializer_class = InvoiceSerializer

    @extend_schema(responses=InvoiceSerializer(many=True))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class SalesDashboardView(APIView):
    throttle_scope = "reports"

    @extend_schema(responses=SalesDashboardSerializer)
    def get(self, request, *args, **kwargs):
        dashboard, cached = DashboardService().get_sales_dashboard()
        serializer = SalesDashboardSerializer(dashboard)
        return envelope(serializer.data, cached=cached, count=1)


class CrmDashboardView(APIView):
    throttle_scope = "reports"

    @extend_schema(responses=CrmDashboardSerializer)
    def get(self, request, *args, **kwargs):
        dashboard, cached = DashboardService().get_crm_dashboard()
        serializer = CrmDashboardSerializer(dashboard)
        return envelope(serializer.data, cached=cached, count=1)
