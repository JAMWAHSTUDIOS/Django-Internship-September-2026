from django import template

from core.models import Application, InterviewSlot, JobPost
from core.services import ALLOWED_TRANSITIONS

register = template.Library()

STATUS_BADGE_MAP = {
    Application.Status.APPLIED: 'ht-badge-applied',
    Application.Status.SHORTLISTED: 'ht-badge-shortlisted',
    Application.Status.INTERVIEW: 'ht-badge-interview',
    Application.Status.HIRED: 'ht-badge-hired',
    Application.Status.REJECTED: 'ht-badge-rejected',
    JobPost.Status.DRAFT: 'ht-badge-draft',
    JobPost.Status.OPEN: 'ht-badge-open',
    JobPost.Status.CLOSED: 'ht-badge-closed',
    InterviewSlot.Status.SCHEDULED: 'ht-badge-applied',
    InterviewSlot.Status.COMPLETED: 'ht-badge-hired',
    InterviewSlot.Status.CANCELLED: 'ht-badge-rejected',
}


@register.simple_tag(takes_context=True)
def url_replace(context, **kwargs):
    """Preserve current GET parameters while updating pagination or filter keys."""
    request = context['request']
    query = request.GET.copy()
    for key, value in kwargs.items():
        if value is None or value == '':
            query.pop(key, None)
        else:
            query[key] = str(value)
    return query.urlencode()


@register.filter
def status_badge_class(status):
    """Map application, job, or interview status to its CSS badge class."""
    return STATUS_BADGE_MAP.get(status, 'ht-badge-draft')


@register.filter
def next_transitions(status):
    """Return allowed (value, label) pairs for an application's next status."""
    codes = ALLOWED_TRANSITIONS.get(status, ())
    return [(code, Application.Status(code).label) for code in codes]
