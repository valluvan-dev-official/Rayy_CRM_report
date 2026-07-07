from django.urls import path

from reports.views import (
    AccountsView,
    ContactsView,
    CrmDashboardView,
    DealsView,
    InvoicesView,
    LeadsView,
    ProductsView,
    SalesDashboardView,
    TasksView,
    UsersView,
)

urlpatterns = [
    path("leads", LeadsView.as_view(), name="report-leads"),
    path("contacts", ContactsView.as_view(), name="report-contacts"),
    path("deals", DealsView.as_view(), name="report-deals"),
    path("accounts", AccountsView.as_view(), name="report-accounts"),
    path("users", UsersView.as_view(), name="report-users"),
    path("products", ProductsView.as_view(), name="report-products"),
    path("tasks", TasksView.as_view(), name="report-tasks"),
    path("invoices", InvoicesView.as_view(), name="report-invoices"),
    path("dashboard/sales", SalesDashboardView.as_view(), name="report-dashboard-sales"),
    path("dashboard/crm", CrmDashboardView.as_view(), name="report-dashboard-crm"),
]
