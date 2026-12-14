from django.contrib import admin
from .models import Application, ApplicationNote, BulkUploadBatch, BulkResumeItem


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("id", "job", "candidate", "status", "ats_score", "predicted_category", "is_bulk_imported", "applied_at")
    list_filter = ("status", "is_bulk_imported", "predicted_category")
    search_fields = ("job__title", "candidate__username", "candidate__email")


@admin.register(ApplicationNote)
class ApplicationNoteAdmin(admin.ModelAdmin):
    list_display = ("application", "author", "is_activity", "created_at")


@admin.register(BulkUploadBatch)
class BulkUploadBatchAdmin(admin.ModelAdmin):
    list_display = ("id", "job", "recruiter", "total_files", "successful_files", "failed_files", "duplicate_files", "status", "created_at")


@admin.register(BulkResumeItem)
class BulkResumeItemAdmin(admin.ModelAdmin):
    list_display = ("original_filename", "batch", "processing_status", "processed_at")
    list_filter = ("processing_status",)
