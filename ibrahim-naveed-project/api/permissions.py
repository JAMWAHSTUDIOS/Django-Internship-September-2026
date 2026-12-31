from rest_framework.permissions import BasePermission


class IsRecruiter(BasePermission):
    """Allow access only to authenticated recruiter users."""

    message = 'Only recruiter accounts can perform this action.'

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_recruiter)


class IsCandidate(BasePermission):
    """Allow access only to authenticated candidate users."""

    message = 'Only candidate accounts can perform this action.'

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_candidate)


class IsCompanyOwner(BasePermission):
    """Object-level permission verifying the recruiter owns the target company."""

    message = 'You do not own this company resource.'

    def has_object_permission(self, request, view, obj):
        user = request.user
        if not (user and user.is_authenticated and user.is_recruiter):
            return False
        if hasattr(obj, 'owner_id'):
            return obj.owner_id == user.pk
        if hasattr(obj, 'company'):
            return obj.company.owner_id == user.pk
        if hasattr(obj, 'job'):
            return obj.job.company.owner_id == user.pk
        if hasattr(obj, 'application'):
            return obj.application.job.company.owner_id == user.pk
        return False


class IsApplicationParticipant(BasePermission):
    """Allow access to the applying candidate or the hiring company's recruiter."""

    message = 'You do not have permission to access this application.'

    def has_object_permission(self, request, view, obj):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if obj.candidate.user_id == user.pk:
            return True
        return bool(user.is_recruiter and obj.job.company.owner_id == user.pk)
