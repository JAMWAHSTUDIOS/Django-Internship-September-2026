from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
    UserCreationForm,
)

from accounts.models import User
from core.mixins import BootstrapFormMixin


class SignupForm(BootstrapFormMixin, UserCreationForm):
    """Registration form allowing users to join as a Candidate or Recruiter."""

    ROLE_CHOICES = (
        (User.Role.CANDIDATE, 'Candidate (Looking for jobs)'),
        (User.Role.RECRUITER, 'Recruiter (Hiring for a company)'),
    )

    role = forms.ChoiceField(
        choices=ROLE_CHOICES,
        initial=User.Role.CANDIDATE,
        label='Account type',
    )
    first_name = forms.CharField(max_length=150, required=True, label='First name')
    last_name = forms.CharField(max_length=150, required=True, label='Last name')

    class Meta:
        model = User
        fields = (
            'username',
            'email',
            'first_name',
            'last_name',
            'phone',
            'role',
            'password1',
            'password2',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'autocomplete': 'username',
            'placeholder': 'e.g. ibrahim_naveed',
        })
        self.fields['email'].widget.attrs.update({
            'autocomplete': 'email',
            'placeholder': 'you@company.com',
        })
        self.fields['first_name'].widget.attrs.update({'autocomplete': 'given-name'})
        self.fields['last_name'].widget.attrs.update({'autocomplete': 'family-name'})
        self.fields['phone'].widget.attrs.update({
            'autocomplete': 'tel',
            'placeholder': '+92 300 1234567',
        })
        self.fields['password1'].widget.attrs.update({'autocomplete': 'new-password'})
        self.fields['password2'].widget.attrs.update({'autocomplete': 'new-password'})
        self.fields['password1'].help_text = (
            'Use at least 8 characters with letters and numbers.'
        )

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email address already exists.')
        return email

    def clean_role(self):
        role = self.cleaned_data['role']
        if role not in {User.Role.CANDIDATE, User.Role.RECRUITER}:
            raise forms.ValidationError('Invalid account type selected.')
        return role


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    """Login form with Bootstrap styling and autocomplete hints."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'autocomplete': 'username',
            'placeholder': 'Username',
        })
        self.fields['password'].widget.attrs.update({
            'autocomplete': 'current-password',
            'placeholder': 'Password',
        })


class AccountProfileForm(BootstrapFormMixin, forms.ModelForm):
    """Form for editing basic user account details."""

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'phone')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Another account already uses this email address.')
        return email


class HireTrackPasswordChangeForm(BootstrapFormMixin, PasswordChangeForm):
    """Password change form styled with Bootstrap classes."""


class HireTrackPasswordResetForm(BootstrapFormMixin, PasswordResetForm):
    """Password reset request form styled with Bootstrap classes."""


class HireTrackSetPasswordForm(BootstrapFormMixin, SetPasswordForm):
    """Password reset confirmation form styled with Bootstrap classes."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['new_password1'].help_text = (
            'Use at least 8 characters with letters and numbers.'
        )
