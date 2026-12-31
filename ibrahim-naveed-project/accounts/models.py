from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models

phone_validator = RegexValidator(
    regex=r'^\+?[0-9\-\s]{7,20}$',
    message='Enter a valid phone number (7 to 20 digits, spaces, hyphens, or +).',
)


class User(AbstractUser):
    """Custom user model with explicit role support for Candidate, Recruiter, and Admin."""

    class Role(models.TextChoices):
        ADMIN = 'ADMIN', 'Admin'
        RECRUITER = 'RECRUITER', 'Recruiter'
        CANDIDATE = 'CANDIDATE', 'Candidate'

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CANDIDATE,
    )
    email = models.EmailField(unique=True)
    phone = models.CharField(
        max_length=20,
        blank=True,
        validators=[phone_validator],
    )

    class Meta:
        ordering = ('username',)

    def __str__(self):
        return f'{self.username} ({self.get_role_display()})'

    @property
    def is_recruiter(self):
        return self.role == self.Role.RECRUITER

    @property
    def is_candidate(self):
        return self.role == self.Role.CANDIDATE

    @property
    def is_platform_admin(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def display_name(self):
        full_name = self.get_full_name().strip()
        return full_name or self.username

    def save(self, *args, **kwargs):
        # Superusers created via createsuperuser must always have ADMIN role.
        if self.is_superuser:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)
