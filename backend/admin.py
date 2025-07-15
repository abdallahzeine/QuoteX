from django.contrib import admin
from .models import Company, UserPreferences

@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ['name', 'email', 'phone', 'city', 'country', 'is_active', 'created_at']
    list_filter = ['is_active', 'country', 'city', 'created_at']
    search_fields = ['name', 'email', 'tax_code', 'commercial_registration']
    ordering = ['-is_active', 'name']
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'email', 'phone', 'website', 'logo', 'is_active')
        }),
        ('Business Information', {
            'fields': ('tax_code', 'commercial_registration')
        }),
        ('Address Information', {
            'fields': ('street', 'building', 'area', 'city', 'post_code', 'add_no', 'country', 'short_address')
        }),
    )

@admin.register(UserPreferences)
class UserPreferencesAdmin(admin.ModelAdmin):
    list_display = ['user', 'updated_at']
    list_filter = ['created_at']
    search_fields = ['user__username', 'user__email']
    ordering = ['user__username']
    
    fieldsets = (
        ('User', {
            'fields': ('user',)
        }),
        ('API Configuration', {
            'fields': ('google_api_key',),
            'description': 'API keys for external services'
        }),
    )
    
    def get_readonly_fields(self, request, obj=None):
        # Make user field readonly when editing existing preferences
        if obj:
            return ['user']
        return []

# Register your models here.
