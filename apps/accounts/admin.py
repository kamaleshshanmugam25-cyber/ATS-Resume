from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "role", "company", "is_active")
    list_filter = ("role", "is_active", "is_staff")
    fieldsets = BaseUserAdmin.fieldsets + (
        ("ATS Profile", {"fields": ("role", "phone", "company", "headline", "location", "bio", "profile_image", "default_resume")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("ATS Profile", {"fields": ("email", "role", "phone", "company")}),
    )
