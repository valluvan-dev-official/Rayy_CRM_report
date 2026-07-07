from django.contrib import admin

from warehouse.models import (
    CrmAccount,
    CrmActivity,
    CrmContact,
    CrmDeal,
    CrmInvoice,
    CrmLead,
    CrmModule,
    CrmProduct,
    CrmTask,
    CrmUser,
)


class SyncedRecordAdmin(admin.ModelAdmin):
    list_filter = ("is_deleted",)
    readonly_fields = ("synced_at", "created_at", "updated_at", "raw_payload")
    search_fields = ("zoho_id",)


@admin.register(CrmLead)
class CrmLeadAdmin(SyncedRecordAdmin):
    list_display = ("zoho_id", "name", "status", "owner_name", "is_deleted", "source_modified_at")


@admin.register(CrmContact)
class CrmContactAdmin(SyncedRecordAdmin):
    list_display = ("zoho_id", "name", "account_name", "owner_name", "is_deleted", "source_modified_at")


@admin.register(CrmDeal)
class CrmDealAdmin(SyncedRecordAdmin):
    list_display = ("zoho_id", "name", "stage", "amount", "is_deleted", "source_modified_at")


@admin.register(CrmAccount)
class CrmAccountAdmin(SyncedRecordAdmin):
    list_display = ("zoho_id", "name", "industry", "is_deleted", "source_modified_at")


@admin.register(CrmProduct)
class CrmProductAdmin(SyncedRecordAdmin):
    list_display = ("zoho_id", "name", "category", "price", "is_deleted")


@admin.register(CrmUser)
class CrmUserAdmin(SyncedRecordAdmin):
    list_display = ("zoho_id", "name", "role", "status", "is_deleted")


@admin.register(CrmTask)
class CrmTaskAdmin(SyncedRecordAdmin):
    list_display = ("zoho_id", "subject", "status", "due_date", "is_deleted")


@admin.register(CrmInvoice)
class CrmInvoiceAdmin(SyncedRecordAdmin):
    list_display = ("zoho_id", "subject", "amount", "status", "is_deleted")


@admin.register(CrmActivity)
class CrmActivityAdmin(SyncedRecordAdmin):
    list_display = ("zoho_id", "subject", "activity_type", "status", "is_deleted")


@admin.register(CrmModule)
class CrmModuleAdmin(admin.ModelAdmin):
    list_display = ("module_name", "api_name", "label", "synced_at")
    readonly_fields = ("synced_at",)
