from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.db import models


class SyncedRecordBase(models.Model):
    """
    Shared audit spine for every warehouse table. `zoho_id` + `source_modified_at`
    are what the sync engine relies on for idempotent upserts and incremental
    watermarks; `raw_payload` retains the original Zoho record so normalization
    changes can be reprocessed later without re-fetching from Zoho.

    Relationship fields on concrete models (`owner_id`, `account_id`, ...) are
    plain indexed CharFields referencing another table's `zoho_id` rather than
    a Django ForeignKey — a Deal can sync before its parent Account during an
    incremental run, and a hard FK constraint would reject that valid, later-
    reconciled state. Referential integrity is checked by the data-quality
    job instead.
    """

    zoho_id = models.CharField(max_length=50, unique=True, db_index=True)
    source_created_at = models.DateTimeField(null=True, blank=True)
    source_modified_at = models.DateTimeField(null=True, blank=True, db_index=True)
    synced_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    source_system = models.CharField(max_length=20, default="zoho")
    version = models.PositiveIntegerField(default=1)
    raw_payload = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        indexes = [
            models.Index(fields=["is_deleted", "source_modified_at"]),
        ]


class CrmLead(SyncedRecordBase):
    name = models.CharField(max_length=255)
    email = models.CharField(max_length=255, null=True, blank=True)
    phone = models.CharField(max_length=50, null=True, blank=True)
    company = models.CharField(max_length=255, null=True, blank=True)
    owner_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    owner_name = models.CharField(max_length=255, null=True, blank=True)
    status = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    search_vector = SearchVectorField(null=True, blank=True)

    class Meta(SyncedRecordBase.Meta):
        db_table = "crm_leads"
        indexes = SyncedRecordBase.Meta.indexes + [
            GinIndex(fields=["search_vector"], name="crm_leads_search_gin")
        ]

    def __str__(self):
        return f"CrmLead({self.zoho_id}, {self.name})"


class CrmContact(SyncedRecordBase):
    name = models.CharField(max_length=255)
    email = models.CharField(max_length=255, null=True, blank=True)
    phone = models.CharField(max_length=50, null=True, blank=True)
    account_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    account_name = models.CharField(max_length=255, null=True, blank=True)
    owner_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    owner_name = models.CharField(max_length=255, null=True, blank=True)
    search_vector = SearchVectorField(null=True, blank=True)

    class Meta(SyncedRecordBase.Meta):
        db_table = "crm_contacts"
        indexes = SyncedRecordBase.Meta.indexes + [
            GinIndex(fields=["search_vector"], name="crm_contacts_search_gin")
        ]

    def __str__(self):
        return f"CrmContact({self.zoho_id}, {self.name})"


class CrmDeal(SyncedRecordBase):
    name = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    stage = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    closing_date = models.DateField(null=True, blank=True)
    account_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    account_name = models.CharField(max_length=255, null=True, blank=True)
    owner_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    owner_name = models.CharField(max_length=255, null=True, blank=True)
    search_vector = SearchVectorField(null=True, blank=True)

    class Meta(SyncedRecordBase.Meta):
        db_table = "crm_deals"
        indexes = SyncedRecordBase.Meta.indexes + [
            GinIndex(fields=["search_vector"], name="crm_deals_search_gin")
        ]

    def __str__(self):
        return f"CrmDeal({self.zoho_id}, {self.name})"


class CrmAccount(SyncedRecordBase):
    name = models.CharField(max_length=255)
    industry = models.CharField(max_length=100, null=True, blank=True)
    phone = models.CharField(max_length=50, null=True, blank=True)
    website = models.CharField(max_length=255, null=True, blank=True)
    owner_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    owner_name = models.CharField(max_length=255, null=True, blank=True)
    search_vector = SearchVectorField(null=True, blank=True)

    class Meta(SyncedRecordBase.Meta):
        db_table = "crm_accounts"
        indexes = SyncedRecordBase.Meta.indexes + [
            GinIndex(fields=["search_vector"], name="crm_accounts_search_gin")
        ]

    def __str__(self):
        return f"CrmAccount({self.zoho_id}, {self.name})"


class CrmProduct(SyncedRecordBase):
    name = models.CharField(max_length=255)
    category = models.CharField(max_length=100, null=True, blank=True)
    price = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    owner_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    owner_name = models.CharField(max_length=255, null=True, blank=True)

    class Meta(SyncedRecordBase.Meta):
        db_table = "crm_products"

    def __str__(self):
        return f"CrmProduct({self.zoho_id}, {self.name})"


class CrmUser(SyncedRecordBase):
    name = models.CharField(max_length=255)
    email = models.CharField(max_length=255, null=True, blank=True)
    role = models.CharField(max_length=100, null=True, blank=True)
    status = models.CharField(max_length=50, null=True, blank=True)

    class Meta(SyncedRecordBase.Meta):
        db_table = "crm_users"

    def __str__(self):
        return f"CrmUser({self.zoho_id}, {self.name})"


class CrmTask(SyncedRecordBase):
    subject = models.CharField(max_length=255)
    status = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    due_date = models.DateField(null=True, blank=True)
    priority = models.CharField(max_length=50, null=True, blank=True)
    owner_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    owner_name = models.CharField(max_length=255, null=True, blank=True)

    class Meta(SyncedRecordBase.Meta):
        db_table = "crm_tasks"

    def __str__(self):
        return f"CrmTask({self.zoho_id}, {self.subject})"


class CrmInvoice(SyncedRecordBase):
    subject = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    account_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    account_name = models.CharField(max_length=255, null=True, blank=True)
    owner_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    owner_name = models.CharField(max_length=255, null=True, blank=True)

    class Meta(SyncedRecordBase.Meta):
        db_table = "crm_invoices"

    def __str__(self):
        return f"CrmInvoice({self.zoho_id}, {self.subject})"


class CrmActivity(SyncedRecordBase):
    subject = models.CharField(max_length=255, null=True, blank=True)
    activity_type = models.CharField(max_length=50, null=True, blank=True)
    status = models.CharField(max_length=100, null=True, blank=True)
    owner_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    owner_name = models.CharField(max_length=255, null=True, blank=True)
    related_to_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    related_to_name = models.CharField(max_length=255, null=True, blank=True)

    class Meta(SyncedRecordBase.Meta):
        db_table = "crm_activities"

    def __str__(self):
        return f"CrmActivity({self.zoho_id}, {self.subject})"


class CrmModule(models.Model):
    """
    Persisted mirror of Zoho module + field metadata. Today this only lives in
    the Redis metadata cache (see tasks/sync_tasks.py sync_metadata/sync_fields);
    persisting it lets data-quality schema-drift checks run without depending
    on cache freshness.
    """

    module_name = models.CharField(max_length=100, unique=True)
    api_name = models.CharField(max_length=100, blank=True, default="")
    label = models.CharField(max_length=255, blank=True, default="")
    fields = models.JSONField(default=list)
    synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "crm_modules"

    def __str__(self):
        return f"CrmModule({self.module_name})"
