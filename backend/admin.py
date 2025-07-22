from django.contrib import admin
from .models import Company, UserPreferences


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'phone', 'city', 'is_active', 'created_at')
    list_filter = ('is_active', 'created_at', 'city')
    search_fields = ('name', 'email', 'phone', 'city')
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'email', 'phone', 'website', 'logo')
        }),
        ('Business Information', {
            'fields': ('tax_code', 'commercial_registration', 'terms')
        }),
        ('Address Information', {
            'fields': ('street', 'building', 'area', 'post_code', 'add_no', 'country', 'city', 'short_address')
        }),
        ('Status', {
            'fields': ('is_active',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        })
    )


@admin.register(UserPreferences)
class UserPreferencesAdmin(admin.ModelAdmin):
    list_display = ('id', 'created_at', 'updated_at')
    readonly_fields = ('id', 'created_at', 'updated_at')
    fieldsets = (
        ('API Configuration', {
            'fields': ('google_api_key',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        })
    )
    
    def has_add_permission(self, request):
        """Only allow one global preferences instance."""
        return not UserPreferences.objects.exists()
    
    def has_delete_permission(self, request, obj=None):
        """Prevent deletion of the global preferences instance."""
        return False
