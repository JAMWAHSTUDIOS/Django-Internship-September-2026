from django.contrib import admin

from core.models import (
    Application,
    ApplicationStatusHistory,
    CandidateProfile,
    Company,
    InterviewSlot,
    JobPost,
    Resume,
    SavedJob,
)


@admin.action(description='Mark selected companies as verified')
def mark_companies_verified(modeladmin, request, queryset):
    queryset.update(is_verified=True)


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'industry', 'size', 'location', 'is_verified', 'created_at')
    list_filter = ('is_verified', 'size', 'industry')
    search_fields = ('name', 'location', 'owner__username', 'owner__email')
    prepopulated_fields = {'slug': ('name',)}
    autocomplete_fields = ('owner',)
    actions = (mark_companies_verified,)
    date_hierarchy = 'created_at'


@admin.register(JobPost)
class JobPostAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'company',
        'job_type',
        'work_mode',
        'experience_level',
        'status',
        'deadline',
        'created_at',
    )
    list_filter = ('status', 'job_type', 'work_mode', 'experience_level')
    search_fields = ('title', 'company__name', 'location', 'skills_required')
    prepopulated_fields = {'slug': ('title',)}
    autocomplete_fields = ('company',)
    date_hierarchy = 'created_at'


@admin.register(CandidateProfile)
class CandidateProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'headline', 'location', 'experience_years', 'updated_at')
    search_fields = ('user__username', 'user__email', 'headline', 'skills', 'location')
    autocomplete_fields = ('user', 'current_resume')


@admin.register(Resume)
class ResumeAdmin(admin.ModelAdmin):
    list_display = ('filename', 'profile', 'size', 'uploaded_at')
    search_fields = ('filename', 'profile__user__username')
    exclude = ('data',)
    readonly_fields = ('size', 'uploaded_at')
    autocomplete_fields = ('profile',)
    date_hierarchy = 'uploaded_at'

    def get_queryset(self, request):
        return super().get_queryset(request).defer('data')


class ApplicationStatusHistoryInline(admin.TabularInline):
    model = ApplicationStatusHistory
    extra = 0
    can_delete = False
    readonly_fields = ('from_status', 'to_status', 'changed_by', 'note', 'changed_at')

    def has_add_permission(self, request, obj=None):
        return False


class InterviewSlotInline(admin.TabularInline):
    model = InterviewSlot
    extra = 0
    readonly_fields = ('created_at',)


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ('id', 'job', 'candidate', 'status', 'applied_at', 'updated_at')
    list_filter = ('status', 'job__company')
    search_fields = (
        'job__title',
        'job__company__name',
        'candidate__user__username',
        'candidate__user__email',
    )
    autocomplete_fields = ('job', 'candidate', 'resume')
    inlines = (ApplicationStatusHistoryInline, InterviewSlotInline)
    date_hierarchy = 'applied_at'


@admin.register(ApplicationStatusHistory)
class ApplicationStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ('application', 'from_status', 'to_status', 'changed_by', 'changed_at')
    list_filter = ('to_status',)
    search_fields = ('application__job__title', 'application__candidate__user__username')
    readonly_fields = ('application', 'from_status', 'to_status', 'changed_by', 'note', 'changed_at')


@admin.register(InterviewSlot)
class InterviewSlotAdmin(admin.ModelAdmin):
    list_display = (
        'application',
        'starts_at',
        'duration_minutes',
        'mode',
        'status',
        'candidate_confirmed',
    )
    list_filter = ('status', 'mode', 'candidate_confirmed')
    search_fields = (
        'application__job__title',
        'application__candidate__user__username',
        'location',
    )
    autocomplete_fields = ('application', 'scheduled_by')
    date_hierarchy = 'starts_at'


@admin.register(SavedJob)
class SavedJobAdmin(admin.ModelAdmin):
    list_display = ('candidate', 'job', 'saved_at')
    search_fields = ('candidate__user__username', 'job__title')
    autocomplete_fields = ('candidate', 'job')
